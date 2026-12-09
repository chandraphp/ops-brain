"""
ops-brain integration tests.

All tests run in mock mode (NB_MOCK_MODE=true, BEDROCK_PROVIDER=mock).
No Splunk instance, no API keys, no network required.
"""

import os

os.environ.setdefault("NB_MOCK_MODE", "true")
os.environ.setdefault("BEDROCK_PROVIDER", "mock")


def test_app_starts_in_mock_mode():
    from ops_brain.app import OpsApp

    app = OpsApp()
    assert app.config.splunk.mock is True
    assert app.config.llm.provider == "mock"


def test_ask_returns_a_response():
    import asyncio
    from ops_brain.app import OpsApp
    from ops_brain.investigation import IncidentReport

    async def run():
        async with OpsApp() as app:
            return app.investigate("What errors occurred in the last hour?")

    report = asyncio.run(run())
    assert isinstance(report, IncidentReport)
    assert report.incident_summary


def test_splunk_connector_mock_returns_events():
    from ops_brain.connectors.splunk import SplunkConnector
    from ops_brain.config import SplunkConfig

    connector = SplunkConnector(SplunkConfig(mock=True))
    events = connector.search("index=main level=ERROR")

    assert len(events) > 0
    assert all("message" in e for e in events)
    assert all("_time" in e for e in events)


def test_splunk_config_uses_pilot_index_and_bounded_defaults():
    from ops_brain.connectors.splunk.connector import SplunkConfig

    config = SplunkConfig(
        mock=True,
        index="sre_pilot",
        max_results=25,
        timeout=12,
    )
    assert config.index == "sre_pilot"
    assert config.max_results == 25
    assert config.timeout == 12


def test_splunk_connector_builds_fixed_index_search():
    from ops_brain.connectors.splunk.connector import SplunkConfig, SplunkConnector

    connector = SplunkConnector(SplunkConfig(mock=True, index="sre_pilot", max_results=25))
    query = connector.build_search("service=checkout")
    assert query == 'search index="sre_pilot" service=checkout | head 25'


def test_splunk_connector_rejects_oversized_result_limit():
    from ops_brain.connectors.splunk.connector import SplunkConfig

    config = SplunkConfig(mock=True, max_results=5000)
    assert config.validated_max_results() == 500


def test_splunk_scan_returns_mock_events():
    import asyncio
    from ops_brain.app import OpsApp

    async def run():
        async with OpsApp() as app:
            return app.scan_splunk(service="checkout", earliest="-15m")

    events = asyncio.run(run())
    assert len(events) > 0


def test_rest_api_splunk_scan_route():
    from fastapi.testclient import TestClient
    from ops_brain.api import get_app

    client = TestClient(get_app())
    response = client.post("/splunk/scan", json={"service": "checkout", "earliest": "-15m"})
    assert response.status_code == 200
    data = response.json()
    assert data["count"] <= 500
    assert data["index"] == "main" or data["index"] == "sre_pilot"


def test_bedrock_core_is_the_only_ai_dependency():
    """ADR-005 guard: ops-brain must not import langchain, openai,
    anthropic, or any other AI library directly. All AI flows through
    bedrock-core."""
    import importlib
    import pkgutil
    import ops_brain

    forbidden = {"langchain", "openai", "anthropic", "transformers", "torch"}

    def all_imports(pkg):
        imports = set()
        for importer, modname, _ in pkgutil.walk_packages(
            path=pkg.__path__, prefix=pkg.__name__ + ".", onerror=lambda x: None
        ):
            try:
                mod = importlib.import_module(modname)
                imports.update(
                    name.split(".")[0]
                    for name in (getattr(mod, "__dict__", {}) or {})
                )
            except Exception:
                pass
        return imports

    leaked = forbidden & all_imports(ops_brain)
    assert not leaked, (
        f"ops-brain imports AI libraries directly: {leaked}. "
        "All AI capabilities must flow through bedrock-core (ADR-005)."
    )
