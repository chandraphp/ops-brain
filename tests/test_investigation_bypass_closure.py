from __future__ import annotations

import pytest


def test_mock_opsapp_entry_points_accept_explicit_execution_context(monkeypatch):
    import asyncio
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.app import OpsApp

    monkeypatch.setenv("NB_MOCK_MODE", "true")
    monkeypatch.setenv("BEDROCK_PROVIDER", "mock")

    async def run():
        async with OpsApp() as app:
            context = ExecutionContext("tenant-a", "investigation-1", ExecutionBudget())
            app.investigate("What happened?", tenant_id="tenant-a", execution_context=context)
            app.scan([{
                "_time": "2026-12-13T10:00:00Z",
                "host": "checkout-01",
                "source": "app",
                "level": "ERROR",
                "status": "503",
                "message": "Payment timeout",
            }], tenant_id="tenant-a", execution_context=context)
            app.scan_splunk(
                tenant_id="tenant-a",
                execution_context=context,
                earliest="-15m",
            )

    asyncio.run(run())


def test_opsapp_investigate_rejects_missing_context_in_production(monkeypatch):
    from ops_brain.app import OpsApp

    monkeypatch.setenv("NB_MOCK_MODE", "false")

    app = OpsApp()
    with pytest.raises(PermissionError, match="execution context"):
        app.investigate("What happened?", tenant_id="tenant-a")


def test_opsapp_scan_rejects_missing_context_in_production(monkeypatch):
    from ops_brain.app import OpsApp

    monkeypatch.setenv("NB_MOCK_MODE", "false")

    app = OpsApp()
    with pytest.raises(PermissionError, match="execution context"):
        app.scan([], tenant_id="tenant-a")


def test_opsapp_ask_rejects_missing_context_in_production(monkeypatch):
    from ops_brain.app import OpsApp

    monkeypatch.setenv("NB_MOCK_MODE", "false")

    app = OpsApp()
    with pytest.raises(PermissionError, match="execution context"):
        app.ask("What happened?", tenant_id="tenant-a")


def test_opsapp_splunk_scan_rejects_missing_context_in_production(monkeypatch):
    from ops_brain.app import OpsApp

    monkeypatch.setenv("NB_MOCK_MODE", "false")

    app = OpsApp()
    with pytest.raises(PermissionError, match="execution context"):
        app.scan_splunk(tenant_id="tenant-a")


def test_pipeline_passes_shared_context_to_rca(monkeypatch):
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.intelligence.pipeline import OperationalIntelligencePipeline

    monkeypatch.setenv("NB_MOCK_MODE", "true")

    class RecordingRCA:
        def __init__(self):
            self.context = None

        def investigate(self, question, execution_context=None):
            from ops_brain.investigation import Confidence, IncidentReport
            self.context = execution_context
            return IncidentReport("summary", "unknown", Confidence(0.1))

    rca = RecordingRCA()
    pipeline = OperationalIntelligencePipeline(rca, None)
    context = ExecutionContext("tenant-a", "investigation-1", ExecutionBudget())

    pipeline.process(
        [{
            "_time": "2026-12-13T10:00:00Z",
            "host": "checkout-01",
            "source": "app",
            "level": "ERROR",
            "message": "Payment timeout",
        }],
        tenant_id="tenant-a",
        execution_context=context,
    )

    assert rca.context is context


def test_direct_declarative_adapter_execution_requires_authorized_context():
    from ops_brain.integration import DeclarativeHTTPAdapter, OnboardingConfig

    config = OnboardingConfig.from_dict({
        "tenant_id": "tenant-a",
        "adapter_id": "provider-a",
        "base_url": "https://logs.provider-a.example",
        "allowed_hosts": ["logs.provider-a.example"],
        "auth_secret_ref": "tenant-a/provider-a/token",
    })
    adapter = DeclarativeHTTPAdapter(config, transport=object())

    with pytest.raises(PermissionError, match="authorized execution context"):
        adapter.execute("log.search")
