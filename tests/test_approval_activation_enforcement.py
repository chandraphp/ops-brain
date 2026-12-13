from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest


@pytest.fixture(autouse=True)
def development_mode(monkeypatch):
    monkeypatch.setenv("NB_MOCK_MODE", "true")


class MockConnector:
    name = "mock-provider"
    adapter_version = "v1"

    def execute(self, operation, **kwargs):
        return []


def validated_connector(store, tenant_id="tenant-a", adapter_id="provider-a"):
    from ops_brain.integration.contract_validation import FixtureTransport
    from ops_brain.integration.http_adapter import DeclarativeHTTPAdapter
    from ops_brain.integration.onboarding import OnboardingConfig

    config = OnboardingConfig.from_dict({
        "tenant_id": tenant_id, "adapter_id": adapter_id,
        "base_url": "https://logs.example.com", "allowed_hosts": ["logs.example.com"],
        "records_path": "items", "mapping": {"message": "message"},
        "declared_capabilities": ["log.search"],
    })
    fixture = {"status": 200, "body": {"items": [{"message": "fixture event"}]}}
    artifact_hash, report = store.validate_artifact(config, "v1", ["log.search"], fixture)
    assert report.status == "validated"
    return DeclarativeHTTPAdapter(config, transport=FixtureTransport(fixture)), artifact_hash


def test_validated_artifact_activates_and_executes(tmp_path):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    registry.activate("tenant-a", "provider-a", environment="offline", approval_store=store, approval_id=record.approval_id)
    assert registration.execute("log.search")[0].message == "fixture event"


def test_registry_activation_requires_persisted_approval():
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState

    registry = AdapterRegistry()
    registry.register("tenant-a", "provider-a", MockConnector(), {
        Capability.LOG_SEARCH: VerificationState.VERIFIED,
    })

    with pytest.raises(PermissionError, match="approval"):
        registry.activate("tenant-a", "provider-a")

    with pytest.raises(PermissionError, match="approval"):
        registry.activate("tenant-a", "provider-a", environment="offline", artifact_hash="hash-one")


def test_registry_activation_rejects_wrong_tenant_environment_hash_and_scope():
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(":memory:")
    record = store.propose(
        tenant_id="tenant-a",
        adapter_id="provider-a",
        environment="offline",
        code_hash="hash-one",
        approved_capabilities=["log.search"],
        adapter_version="v1",
        expires_at="2100-01-01T00:00:00Z",
    )

    with pytest.raises(PermissionError):
        store.validate(record.approval_id, tenant_id="tenant-b", code_hash="hash-one")
    with pytest.raises(PermissionError):
        store.validate(record.approval_id, tenant_id="tenant-a", code_hash="hash-two")


def test_expired_revoked_and_failed_contract_approvals_are_rejected():
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(":memory:")
    expired = store.propose("tenant-a", "provider-a", "offline", "hash", ["log.search"], "v1", "2000-01-01T00:00:00Z")
    revoked = store.propose("tenant-a", "provider-b", "offline", "hash", ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(expired.approval_id, "tenant-a")
    store.approve(revoked.approval_id, "tenant-a")

    with pytest.raises(PermissionError, match="expired"):
        store.activate(expired.approval_id, tenant_id="tenant-a", environment="offline", artifact_hash="hash", contract_validation_passed=True)
    store.revoke(revoked.approval_id, tenant_id="tenant-a")
    with pytest.raises(PermissionError, match="revoked"):
        store.activate(revoked.approval_id, tenant_id="tenant-a", environment="offline", artifact_hash="hash", contract_validation_passed=True)


def test_contract_validation_is_required_before_activation():
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(":memory:")
    _, artifact_hash = validated_connector(store)
    with store._connect() as connection:
        connection.execute("DELETE FROM adapter_contract_validations")
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")

    with pytest.raises(PermissionError, match="contract"):
        store.activate(record.approval_id, tenant_id="tenant-a", environment="offline", artifact_hash=artifact_hash, contract_validation_passed=True)


def test_store_activation_requires_registry_transition():
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(":memory:")
    _, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")

    with pytest.raises(PermissionError, match="Registry activation"):
        store.activate(record.approval_id, tenant_id="tenant-a", environment="offline", artifact_hash=artifact_hash, contract_validation_passed=True)
    assert store.get("tenant-a", record.approval_id).status == "approved"


def test_wrong_adapter_does_not_consume_approval(tmp_path):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "other", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {
        Capability.LOG_SEARCH: VerificationState.VERIFIED,
    })

    with pytest.raises(PermissionError):
        registry.activate("tenant-a", "provider-a", "offline", None, store, record.approval_id)
    assert store.get("tenant-a", record.approval_id).status == "approved"
    assert registration.lifecycle.value == "registered"


def test_revoked_approval_cannot_be_revalidated_or_approved():
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(":memory:")
    record = store.propose("tenant-a", "provider-a", "offline", "hash", ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.revoke(record.approval_id, "tenant-a")
    with pytest.raises(PermissionError):
        store.validate(record.approval_id, "tenant-a", "hash")
    with pytest.raises(PermissionError):
        store.approve(record.approval_id, "tenant-a")
    assert store.get("tenant-a", record.approval_id).status == "revoked"


@pytest.mark.parametrize("case", ["tenant", "environment", "hash", "version", "capability", "expiry", "revoked", "contract", "production"])
def test_registry_rejects_invalid_approval_without_consuming_it(tmp_path, case):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    if case == "contract":
        with store._connect() as connection:
            connection.execute("DELETE FROM adapter_contract_validations")
    record = store.propose(
        "tenant-b" if case == "tenant" else "tenant-a", "provider-a",
        "other" if case == "environment" else "offline",
        "different" if case == "hash" else artifact_hash,
        [] if case == "capability" else ["log.search"],
        "v2" if case == "version" else "v1",
        "2000-01-01T00:00:00Z" if case == "expiry" else "2100-01-01T00:00:00Z",
    )
    store.approve(record.approval_id, record.tenant_id)
    if case == "revoked":
        store.revoke(record.approval_id, record.tenant_id)
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {
        Capability.LOG_SEARCH: VerificationState.VERIFIED,
    })
    with pytest.raises(PermissionError):
        registry.activate("tenant-a", "provider-a", "production" if case == "production" else "offline", None, store, record.approval_id, True)
    assert registration.lifecycle.value == "registered"
    assert store.get(record.tenant_id, record.approval_id).status == ("revoked" if case == "revoked" else "approved")


@pytest.mark.parametrize("after_transition", [False, True])
def test_registry_rolls_back_if_transition_fails(tmp_path, monkeypatch, after_transition):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    activate = store.activate

    def fail_after_transition(*args, **kwargs):
        transition = kwargs["on_activate"]
        def fail():
            if after_transition:
                transition()
            raise RuntimeError("injected failure")
        kwargs["on_activate"] = fail
        return activate(*args, **kwargs)

    monkeypatch.setattr(store, "activate", fail_after_transition)
    with pytest.raises(RuntimeError, match="injected"):
        registry.activate("tenant-a", "provider-a", "offline", None, store, record.approval_id)
    assert registration.lifecycle.value == "registered"
    assert store.get("tenant-a", record.approval_id).status == "approved"
    with store._connect() as connection:
        events = connection.execute("SELECT event_type FROM adapter_approval_events WHERE approval_id = ? ORDER BY event_id", (record.approval_id,)).fetchall()
    assert events == [("proposed",), ("approved",)]


def test_concurrent_registry_activation_has_one_winner(tmp_path):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})

    def activate(_):
        try:
            registry.activate("tenant-a", "provider-a", "offline", None, store, record.approval_id)
            return True
        except (PermissionError, ValueError):
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(activate, range(4))).count(True) == 1
    assert registration.lifecycle.value == "active"
    assert store.get("tenant-a", record.approval_id).status == "activated"


def test_concurrent_registries_cannot_consume_same_approval(tmp_path):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    database = tmp_path / "approvals.db"
    stores = [SQLiteApprovalStore(database), SQLiteApprovalStore(database)]
    connector, artifact_hash = validated_connector(stores[0])
    record = stores[0].propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    stores[0].approve(record.approval_id, "tenant-a")
    registries = [AdapterRegistry(), AdapterRegistry()]
    for registry in registries:
        registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})

    def activate(index):
        try:
            registries[index].activate("tenant-a", "provider-a", "offline", None, stores[index], record.approval_id)
            return True
        except PermissionError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(activate, range(2))).count(True) == 1
    assert sum(registry.get("tenant-a", "provider-a").lifecycle.value == "active" for registry in registries) == 1


def test_production_approval_still_cannot_activate(tmp_path, monkeypatch):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    monkeypatch.setenv("NB_MOCK_MODE", "true")
    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "production", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    with pytest.raises(PermissionError):
        registry.activate("tenant-a", "provider-a", "production", "hash", store, record.approval_id, True)
    assert registration.lifecycle.value == "registered"
    assert store.get("tenant-a", record.approval_id).status == "approved"


def test_offline_approval_cannot_activate_outside_mock_mode(tmp_path, monkeypatch):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    monkeypatch.setenv("NB_MOCK_MODE", "false")
    with pytest.raises(PermissionError):
        registry.activate("tenant-a", "provider-a", "offline", "hash", store, record.approval_id, True)
    assert registration.lifecycle.value == "registered"
    assert store.get("tenant-a", record.approval_id).status == "approved"


def test_modified_artifact_cannot_reuse_old_hash(tmp_path):
    from dataclasses import replace
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    connector.config = replace(connector.config, search_path="/modified")
    registry = AdapterRegistry()
    registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    with pytest.raises(PermissionError):
        registry.activate("tenant-a", "provider-a", "offline", artifact_hash, store, record.approval_id, True)
    assert store.get("tenant-a", record.approval_id).status == "approved"


def test_unvalidated_contract_cannot_be_asserted_by_caller(tmp_path):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    with store._connect() as connection:
        connection.execute("DELETE FROM adapter_contract_validations")
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    with pytest.raises(PermissionError):
        registry.activate("tenant-a", "provider-a", "offline", artifact_hash, store, record.approval_id, True)


def test_revoking_active_approval_stops_execution(tmp_path):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    registry.activate("tenant-a", "provider-a", "offline", None, store, record.approval_id)
    store.revoke(record.approval_id, "tenant-a")
    with pytest.raises((PermissionError, RuntimeError)):
        registration.execute("log.search")


def test_expired_active_approval_stops_execution(tmp_path):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    registry.activate("tenant-a", "provider-a", "offline", None, store, record.approval_id)
    with store._connect() as connection:
        connection.execute("UPDATE adapter_approvals SET expires_at = ? WHERE approval_id = ?", ("2000-01-01T00:00:00Z", record.approval_id))
    with pytest.raises(PermissionError):
        registration.execute("log.search")


def test_artifact_change_during_activation_rolls_back(tmp_path, monkeypatch):
    from dataclasses import replace
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    activate = store.activate

    def modify_during_transition(*args, **kwargs):
        transition = kwargs["on_activate"]
        def modify():
            connector.config = replace(connector.config, search_path="/modified")
            transition()
        kwargs["on_activate"] = modify
        return activate(*args, **kwargs)

    monkeypatch.setattr(store, "activate", modify_during_transition)
    with pytest.raises(PermissionError):
        registry.activate("tenant-a", "provider-a", "offline", None, store, record.approval_id)
    assert registration.lifecycle.value == "registered"
    assert store.get("tenant-a", record.approval_id).status == "approved"


def test_modified_active_artifact_stops_execution(tmp_path):
    from dataclasses import replace
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    registry.activate("tenant-a", "provider-a", "offline", None, store, record.approval_id)
    connector.config = replace(connector.config, search_path="/modified")
    with pytest.raises(PermissionError):
        registration.execute("log.search")
    assert registration.lifecycle.value == "disabled"


def test_cross_tenant_artifact_and_version_reuse_rejected(tmp_path):
    from dataclasses import replace
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    connector.config = replace(connector.config, tenant_id="tenant-b")
    registry = AdapterRegistry()
    registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    with pytest.raises(PermissionError):
        registry.activate("tenant-a", "provider-a", "offline", None, store, record.approval_id)
    connector.config = replace(connector.config, tenant_id="tenant-a", search_path="/modified")
    with pytest.raises(PermissionError, match="immutable"):
        store.validate_artifact(connector.config, "v1", ["log.search"], {"body": {"items": [{"message": "event"}]}})


def test_revocation_history_and_failed_transition_are_audited(tmp_path):
    import sqlite3
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    registry.activate("tenant-a", "provider-a", "offline", None, store, record.approval_id)
    store.revoke(record.approval_id, "tenant-a")
    with store._connect() as connection:
        events = connection.execute("SELECT event_type FROM adapter_approval_events WHERE approval_id = ? ORDER BY event_id", (record.approval_id,)).fetchall()
        validation = connection.execute("SELECT tenant_id, adapter_id, artifact_hash, adapter_version, status, validation_version FROM adapter_validation_events").fetchone()
    assert events == [("proposed",), ("approved",), ("activated",), ("revoked",)]
    assert validation == ("tenant-a", "provider-a", artifact_hash, "v1", "validated", "fixture-validator-v1")
    for table in ("adapter_artifacts", "adapter_approval_events", "adapter_validation_events"):
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            with store._connect() as connection:
                connection.execute(f"DELETE FROM {table}")


def test_changed_active_approval_is_rejected(tmp_path):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    registry.activate("tenant-a", "provider-a", "offline", None, store, record.approval_id)
    with store._connect() as connection:
        connection.execute("UPDATE adapter_approvals SET expires_at = ? WHERE approval_id = ?", ("2200-01-01T00:00:00Z", record.approval_id))
    with pytest.raises(PermissionError):
        registration.execute("log.search")


def test_changed_validation_evidence_disables_active_adapter(tmp_path):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    registry.activate("tenant-a", "provider-a", "offline", None, store, record.approval_id)
    with store._connect() as connection:
        connection.execute("UPDATE adapter_contract_validations SET validation_version = ?", ("untrusted",))
    with pytest.raises(PermissionError):
        registration.execute("log.search")
    assert registration.lifecycle.value == "disabled"


def test_revocation_during_activation_blocks_future_execution(tmp_path, monkeypatch):
    from threading import Event
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    database = tmp_path / "approvals.db"
    store = SQLiteApprovalStore(database)
    revoker = SQLiteApprovalStore(database)
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    activate = store.activate
    transition_started = Event()
    revocation_started = Event()
    proceed = Event()

    def wait_during_transition(*args, **kwargs):
        transition = kwargs["on_activate"]
        def wait():
            transition_started.set()
            assert proceed.wait(5)
            transition()
        kwargs["on_activate"] = wait
        return activate(*args, **kwargs)

    def revoke():
        revocation_started.set()
        revoker.revoke(record.approval_id, "tenant-a")

    monkeypatch.setattr(store, "activate", wait_during_transition)
    with ThreadPoolExecutor(max_workers=2) as pool:
        activation = pool.submit(registry.activate, "tenant-a", "provider-a", "offline", None, store, record.approval_id)
        try:
            assert transition_started.wait(5)
            revocation = pool.submit(revoke)
            assert revocation_started.wait(5)
        finally:
            proceed.set()
        activation.result(timeout=5)
        revocation.result(timeout=5)
    with pytest.raises(PermissionError):
        registration.execute("log.search")
    assert store.get("tenant-a", record.approval_id).status == "revoked"


def test_non_mock_direct_http_execution_is_disabled(tmp_path, monkeypatch):
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, _ = validated_connector(store)
    monkeypatch.setenv("NB_MOCK_MODE", "false")
    connector.live_execution_enabled = True
    with pytest.raises(RuntimeError, match="disabled"):
        connector.execute("log.search", execution_context=object())
    assert connector.transport.requests == []


def test_active_adapter_rejects_replaced_transport(tmp_path):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    class NetworkTransport:
        def request(self, **kwargs):
            raise AssertionError("network transport must not run")

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, artifact_hash = validated_connector(store)
    record = store.propose("tenant-a", "provider-a", "offline", artifact_hash, ["log.search"], "v1", "2100-01-01T00:00:00Z")
    store.approve(record.approval_id, "tenant-a")
    registry = AdapterRegistry()
    registration = registry.register("tenant-a", "provider-a", connector, {Capability.LOG_SEARCH: VerificationState.VERIFIED})
    registry.activate("tenant-a", "provider-a", "offline", None, store, record.approval_id)
    connector.transport = NetworkTransport()
    with pytest.raises(PermissionError):
        registration.execute("log.search")
    assert registration.lifecycle.value == "disabled"


def test_direct_mock_http_rejects_arbitrary_network_transport(tmp_path):
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    class NetworkTransport:
        def request(self, **kwargs):
            raise AssertionError("network transport must not run")

    store = SQLiteApprovalStore(tmp_path / "approvals.db")
    connector, _ = validated_connector(store)
    connector.transport = NetworkTransport()
    with pytest.raises(RuntimeError, match="disabled"):
        connector.execute("log.search")


def test_loopback_test_transport_rejects_public_resolution():
    from ops_brain.integration.secure_transport import PinnedHttpsTransport

    transport = PinnedHttpsTransport(
        allowed_hosts=["localhost"],
        resolver=lambda hostname, port: [("93.184.216.34", port)],
        allow_loopback_test_only=True,
    )
    with pytest.raises(ValueError, match="loopback"):
        transport.request(method="GET", url="https://localhost/logs", headers={}, params={}, timeout=1, max_response_bytes=1024)
