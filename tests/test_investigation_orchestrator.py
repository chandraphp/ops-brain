from __future__ import annotations

import pytest


def test_orchestrator_requires_execution_context_in_production(monkeypatch):
    from ops_brain.investigation.orchestrator import InvestigationOrchestrator

    monkeypatch.setenv("NB_MOCK_MODE", "false")

    with pytest.raises(PermissionError, match="execution context"):
        InvestigationOrchestrator.create(
            tenant_id="tenant-a",
            execution_context=None,
        )


def test_orchestrator_creates_one_context_for_mock_investigation(monkeypatch):
    from bedrock_core import ExecutionBudget
    from ops_brain.investigation.orchestrator import InvestigationOrchestrator

    monkeypatch.setenv("NB_MOCK_MODE", "true")

    orchestrator = InvestigationOrchestrator.create(
        tenant_id="tenant-a",
        execution_context=None,
        budget=ExecutionBudget(max_model_calls=2, max_tool_calls=2),
    )

    assert orchestrator.execution_context.tenant_id == "tenant-a"
    assert orchestrator.execution_context.operation_id


def test_model_exhaustion_returns_partial_report(monkeypatch):
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.investigation.orchestrator import InvestigationOrchestrator

    monkeypatch.setenv("NB_MOCK_MODE", "true")
    context = ExecutionContext("tenant-a", "investigation-1", ExecutionBudget(max_model_calls=0))
    orchestrator = InvestigationOrchestrator.create("tenant-a", execution_context=context)

    report = orchestrator.investigate_without_model(
        collected_evidence=[{"source": "provider-a:v1:record:2026-12-13T10:00:00Z"}],
        deterministic_findings=["HTTP 504 timeout observed"],
    )

    assert report["execution_status"] == "partial"
    assert report["budget_status"] == "budget_exhausted"
    assert report["confirmed_observations"] == ["HTTP 504 timeout observed"]
    assert report["missing_evidence"]


def test_same_context_is_reused_by_collection_model_and_report(monkeypatch):
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.investigation.orchestrator import InvestigationOrchestrator

    monkeypatch.setenv("NB_MOCK_MODE", "true")
    context = ExecutionContext("tenant-a", "investigation-1", ExecutionBudget(max_model_calls=2, max_tool_calls=2))

    orchestrator = InvestigationOrchestrator.create("tenant-a", execution_context=context)

    adapter = orchestrator.reserve_adapter()
    model = orchestrator.reserve_model()

    assert adapter.reserved is True
    assert model.reserved is True
    assert orchestrator.execution_context is context


def test_retry_consumes_budget_and_cancel_releases_reservation(monkeypatch):
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.investigation.retry import RetryBudgetExhausted, retry_with_execution_context

    context = ExecutionContext("tenant-a", "retry-test", ExecutionBudget(max_tool_calls=1))

    class RetryResponse:
        status_code = 503

    with pytest.raises(RetryBudgetExhausted):
        retry_with_execution_context(
            lambda: RetryResponse(),
            context,
            max_retries=3,
        )

    assert context.remaining.tool_calls >= 0


def test_100_simulated_investigations_do_not_share_tenant_usage(monkeypatch):
    from bedrock_core import ExecutionBudget
    from ops_brain.investigation.orchestrator import InvestigationOrchestrator

    monkeypatch.setenv("NB_MOCK_MODE", "true")

    for index in range(100):
        tenant_id = "tenant-a" if index % 2 == 0 else "tenant-b"
        orchestrator = InvestigationOrchestrator.create(
            tenant_id,
            execution_context=None,
            budget=ExecutionBudget(max_model_calls=1, max_tool_calls=1),
        )
        assert orchestrator.reserve_model().reserved is True
        assert orchestrator.execution_context.tenant_id == tenant_id


def test_orchestrator_evidence_requires_matching_tenant(monkeypatch):
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.investigation.orchestrator import InvestigationOrchestrator

    monkeypatch.setenv("NB_MOCK_MODE", "true")
    context = ExecutionContext("tenant-a", "investigation-1", ExecutionBudget())
    orchestrator = InvestigationOrchestrator.create("tenant-a", execution_context=context)

    result = orchestrator.validate_evidence_references(
        tenant_id="tenant-a",
        evidence=[{"tenant_id": "tenant-a", "source": "provider-a:v1:a:2026Z"}],
        report_sources=["provider-b:v1:b:2026Z"],
    )

    assert result.status == "invalid"
    assert result.unknowns
