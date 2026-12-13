from __future__ import annotations

import json
from pathlib import Path

import pytest


FIXTURES = Path(__file__).parent / "fixtures" / "declarative_providers"


def test_end_to_end_controlled_investigation_persists_for_verified_tenant(monkeypatch):
    import asyncio
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.app import OpsApp
    from ops_brain.integration import (
        AuthorizationGate,
        ConnectionPolicy,
        ConnectionRequest,
        InMemorySecretResolver,
    )
    from ops_brain.tenant.store import SQLiteTenantReportStore

    monkeypatch.setenv("NB_MOCK_MODE", "true")
    monkeypatch.setenv("BEDROCK_PROVIDER", "mock")

    tenant_id = "tenant-a"
    context = ExecutionContext(tenant_id, "controlled-investigation", ExecutionBudget(max_model_calls=2, max_tool_calls=4))
    policy = ConnectionPolicy(
        tenant_id=tenant_id,
        adapter_id="provider-a",
        adapter_version="v1",
        hostname="logs.provider-a.example",
        port=443,
        allowed_methods=["GET"],
        allowed_paths=["/logs/search"],
        credential_ref="tenant-a/provider-a/token",
        operation="read-only",
        expires_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc).replace(year=2100),
    )

    gate = AuthorizationGate(
        policies={tenant_id: {"provider-a": policy}},
        secret_resolver=InMemorySecretResolver({"tenant-a/provider-a/token": "fixture-secret"}),
    )
    secret, audit = gate.authorize(ConnectionRequest(
        tenant_id=tenant_id,
        adapter_id="provider-a",
        adapter_version="v1",
        hostname="logs.provider-a.example",
        port=443,
        method="GET",
        path="/logs/search",
        credential_ref="tenant-a/provider-a/token",
    ))

    adapter_reservation = context.reserve_tool_call()
    assert secret == "fixture-secret"
    assert audit.allowed is True
    assert adapter_reservation.reserved is True

    async def run():
        async with OpsApp() as app:
            result = app.customer_onboarding_workflow(
                tenant_id=tenant_id,
                spec={
                    "tenant_id": tenant_id,
                    "adapter_id": "provider-a",
                    "protocol": "http",
                    "response_format": "json",
                    "http": {
                        "base_url": "https://logs.provider-a.example",
                        "allowed_hosts": ["logs.provider-a.example"],
                        "method": "GET",
                        "search_path": "/logs/search",
                    },
                    "authentication": {"secret_ref": "tenant-a/provider-a/token"},
                    "required_capabilities": ["log.search", "log.time_filter", "trace.lookup"],
                    "sample_responses": [{"mapping": {
                        "records_path": "events",
                        "timestamp": "event_time",
                        "message": "message",
                        "service": "app",
                        "trace_id": "trace_id",
                        "source_record_id": "id",
                    }}],
                },
                fixture=json.loads((FIXTURES / "provider_a.json").read_text()),
                investigation_question="Why did checkout fail?",
                execution_context=context,
            )
            return result

    result = asyncio.run(run())
    report = result["report"]
    assert report is not None
    assert report.supporting_evidence

    store = SQLiteTenantReportStore(":memory:")
    report_id = "controlled-report-1"
    store.put(tenant_id, report_id, report.to_dict())

    persisted = store.get(tenant_id, report_id)
    assert persisted is not None
    assert persisted["tenant_id"] == tenant_id
    assert persisted["investigation_id"] == "controlled-investigation"
    assert store.get("tenant-b", report_id) is None


def test_controlled_workflow_rejects_before_transport_for_invalid_destination():
    from ops_brain.integration.authorization import (
        AuthorizationGate,
        ConnectionPolicy,
        ConnectionRequest,
        InMemorySecretResolver,
    )

    gate = AuthorizationGate(
        policies={"tenant-a": {"provider-a": ConnectionPolicy(
            tenant_id="tenant-a",
            adapter_id="provider-a",
            adapter_version="v1",
            hostname="logs.provider-a.example",
            port=443,
            allowed_methods=["GET"],
            allowed_paths=["/logs/search"],
            credential_ref="tenant-a/provider-a/token",
            operation="read-only",
            expires_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc).replace(year=2100),
        )}},
        secret_resolver=InMemorySecretResolver({"tenant-a/provider-a/token": "fixture-secret"}),
    )

    with pytest.raises(PermissionError):
        gate.authorize(ConnectionRequest(
            tenant_id="tenant-a",
            adapter_id="provider-a",
            adapter_version="v1",
            hostname="attacker.example",
            port=443,
            method="GET",
            path="/logs/search",
            credential_ref="tenant-a/provider-a/token",
        ))


def test_controlled_workflow_requires_verified_identity_and_budget():
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.investigation.orchestrator import InvestigationOrchestrator

    context = ExecutionContext("tenant-a", "controlled", ExecutionBudget(max_model_calls=0, max_tool_calls=0))
    orchestrator = InvestigationOrchestrator.create("tenant-a", execution_context=context)

    result = orchestrator.investigate_without_model(
        collected_evidence=[{"source": "provider-a:v1:a:2026Z"}],
        deterministic_findings=["Checkout 504 observed"],
    )

    assert result["execution_status"] == "partial"
    assert result["budget_status"] == "budget_exhausted"
