from __future__ import annotations

import pytest


def test_startup_does_not_retrieve_external_events_without_context(monkeypatch):
    import asyncio
    from ops_brain.app import OpsApp

    monkeypatch.setenv("NB_MOCK_MODE", "true")
    app = OpsApp()

    async def run():
        await app.startup()

    asyncio.run(run())

    assert app._retriever.document_count == 0


def test_direct_adapter_execute_requires_authorization_context_in_production(monkeypatch):
    from ops_brain.integration import DeclarativeHTTPAdapter, OnboardingConfig

    monkeypatch.setenv("NB_MOCK_MODE", "false")
    config = OnboardingConfig.from_dict({
        "tenant_id": "tenant-a",
        "adapter_id": "provider-a",
        "base_url": "https://logs.provider-a.example",
        "allowed_hosts": ["logs.provider-a.example"],
    })
    adapter = DeclarativeHTTPAdapter(config, transport=object())

    with pytest.raises(PermissionError, match="execution context"):
        adapter.execute("log.search")


def test_failed_model_call_preserves_unknown_cost_and_releases_reservation():
    from bedrock_core import BudgetLedger, ExecutionBudget

    ledger = BudgetLedger(ExecutionBudget(max_model_calls=1))
    reservation = ledger.reserve("tenant-a", "investigation", model_calls=1, estimated_cost=None)

    ledger.fail(reservation.reservation_id, actual_input_tokens=12, actual_output_tokens=4, actual_cost=None)

    remaining = ledger.remaining("tenant-a")
    assert remaining.model_calls == 0
    assert ledger.usage_status("tenant-a")["unknown_model_cost"] is True


def test_retry_preserves_failed_attempt_usage():
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.investigation.retry import retry_with_execution_context

    class RetryResponse:
        status_code = 503

    context = ExecutionContext("tenant-a", "retry", ExecutionBudget(max_tool_calls=2))

    with pytest.raises(RuntimeError):
        retry_with_execution_context(
            lambda: RetryResponse(),
            context,
            max_retries=1,
        )

    status = context.ledger.usage_status("tenant-a")
    assert status["tool_calls"] == 2
    assert status["exhausted"] is True


def test_sqlite_approval_store_persists_hash_tenant_environment_and_expiry():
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

    persisted = store.get("tenant-a", record.approval_id)
    assert persisted is not None
    assert persisted.code_hash == "hash-one"
    assert persisted.environment == "offline"
    assert persisted.approved_capabilities == ["log.search"]


def test_sqlite_approval_store_rejects_cross_tenant_and_hash_change():
    from ops_brain.integration.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(":memory:")
    record = store.propose("tenant-a", "provider-a", "offline", "hash-one", ["log.search"], "v1", "2100-01-01T00:00:00Z")

    assert store.get("tenant-b", record.approval_id) is None
    with pytest.raises(PermissionError, match="hash"):
        store.validate(record.approval_id, tenant_id="tenant-a", code_hash="hash-two")
