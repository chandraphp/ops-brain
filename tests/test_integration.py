"""
ops-brain integration tests.

All tests run in mock mode (NB_MOCK_MODE=true, BEDROCK_PROVIDER=mock).
No Splunk instance, no API keys, no network required.
"""

import os
import pytest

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
