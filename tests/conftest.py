import pytest


@pytest.fixture
def make_test_adapter():
    from ops_brain.integration.contract_validation import FixtureTransport
    from ops_brain.integration.http_adapter import DeclarativeHTTPAdapter
    from ops_brain.integration.onboarding import OnboardingConfig

    def make(tenant_id, adapter_id):
        config = OnboardingConfig.from_dict({
            "tenant_id": tenant_id, "adapter_id": adapter_id,
            "base_url": "https://logs.example.com", "allowed_hosts": ["logs.example.com"],
            "records_path": "items",
            "mapping": {"message": "message", "service": "service", "timestamp": "timestamp", "source_record_id": "id"},
            "declared_capabilities": ["log.search"],
        })
        fixture = {"status": 200, "body": {"items": [{
            "message": "sample", "service": "checkout", "timestamp": "2026-12-13T10:00:00Z", "id": "rec-1",
        }]}}
        return DeclarativeHTTPAdapter(config, transport=FixtureTransport(fixture))

    return make


@pytest.fixture
def activate_test_adapter(tmp_path, monkeypatch):
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    monkeypatch.setenv("NB_MOCK_MODE", "true")
    store = SQLiteApprovalStore(tmp_path / "approvals.db")

    def activate(registry, tenant_id, adapter_id, fixture=None):
        registration = registry.get(tenant_id, adapter_id)
        if fixture is None:
            fixture = registration.connector.transport.fixture
        capabilities = [capability.value for capability in registration.capabilities]
        artifact_hash, report = store.validate_artifact(
            registration.connector.config, registration.adapter_version, capabilities, fixture,
        )
        assert report.status == "validated"
        record = store.propose(
            tenant_id, adapter_id, "offline", artifact_hash, capabilities,
            registration.adapter_version, "2100-01-01T00:00:00Z",
        )
        store.approve(record.approval_id, tenant_id)
        return registry.activate(
            tenant_id, adapter_id, "offline", None, store, record.approval_id,
        )

    return activate