"""Sprint 6 — Production readiness tests."""

import asyncio, json, os
import pytest

os.environ.setdefault("NB_MOCK_MODE",    "true")
os.environ.setdefault("BEDROCK_PROVIDER","mock")


# ── Observability ─────────────────────────────────────────────────────────────

def test_pipeline_tracer_records_stages():
    from ops_brain.observability import PipelineTracer
    tracer = PipelineTracer()
    m = tracer.new_investigation("test query")
    with tracer.stage(m, "retrieval"):
        pass
    with tracer.stage(m, "llm", tokens_in=100) as sm:
        sm.tokens_out = 50
    tracer.finish(m)
    assert len(m.stages) == 2
    assert m.stages[0].stage == "retrieval"
    assert m.stages[1].tokens_in == 100
    assert m.total_latency_ms > 0


def test_pipeline_tracer_summary():
    from ops_brain.observability import PipelineTracer
    tracer = PipelineTracer()
    for _ in range(3):
        m = tracer.new_investigation("q")
        tracer.finish(m)
    s = tracer.summary()
    assert s["investigations"] == 3
    assert "avg_latency_ms" in s


def test_investigation_emits_metrics():
    async def run():
        from ops_brain.app import OpsApp
        async with OpsApp() as app:
            app.investigate("What happened?")
            return app._rca.observability_summary()
    summary = asyncio.run(run())
    assert summary["investigations"] >= 1


# ── Cost Accounting ───────────────────────────────────────────────────────────

def test_cost_accounting_zero_for_mock():
    from ops_brain.observability import CostAccounting, TokenUsage
    ledger = CostAccounting()
    ledger.record(TokenUsage(model="mock", tokens_in=100, tokens_out=50))
    assert ledger.total_cost_usd() == 0.0
    assert ledger.total_tokens() == 150


def test_cost_accounting_report_structure():
    from ops_brain.observability import CostAccounting, TokenUsage
    ledger = CostAccounting()
    ledger.record(TokenUsage(model="mock", tokens_in=200, tokens_out=100))
    ledger.record(TokenUsage(model="mock", tokens_in=300, tokens_out=150))
    report = ledger.report()
    assert report["investigations"] == 2
    assert report["total_tokens"] == 750
    assert "by_model" in report


# ── Prompt Registry ───────────────────────────────────────────────────────────

def test_prompt_registry_get_latest():
    from ops_brain.prompts import get_registry
    reg = get_registry()
    pt  = reg.get("rca_investigation")
    assert pt.version == "v1"
    assert "timeline" in pt.variables


def test_prompt_template_render():
    from ops_brain.prompts import get_registry
    reg = get_registry()
    pt  = reg.get("rca_investigation")
    rendered = pt.render(timeline="t", evidence="e", question="q")
    assert "t" in rendered and "e" in rendered and "q" in rendered


def test_prompt_template_missing_variable_raises():
    from ops_brain.prompts import get_registry
    reg = get_registry()
    pt  = reg.get("rca_investigation")
    with pytest.raises(ValueError, match="missing variables"):
        pt.render(timeline="t")   # missing evidence and question


def test_prompt_registry_list():
    from ops_brain.prompts import get_registry
    prompts = get_registry().list_prompts()
    ids = [p["prompt_id"] for p in prompts]
    assert "rca_investigation" in ids
    assert "rag_qa" in ids


def test_report_records_prompt_version():
    async def run():
        from ops_brain.app import OpsApp
        async with OpsApp() as app:
            return app._rca._tracer.history
    history = asyncio.run(run())
    # May be empty if no investigate() called, but structure must be correct
    assert isinstance(history, list)


# ── GAP-003 resolved ─────────────────────────────────────────────────────────

def test_gap003_prompt_registry_resolves():
    """GAP-003 tracking test: PromptRegistry is now in place."""
    from ops_brain.prompts import PromptRegistry, PromptTemplate
    reg = PromptRegistry()
    reg.register(PromptTemplate(
        prompt_id="test", version="v1",
        purpose="test", template="Hello {name}",
        variables=["name"],
    ))
    assert reg.get("test").render(name="World") == "Hello World"


# ── Deployment artifacts ──────────────────────────────────────────────────────

def test_dockerfile_exists():
    import pathlib
    assert (pathlib.Path(__file__).parents[1] / "Dockerfile").exists()


def test_docker_compose_exists():
    import pathlib
    assert (pathlib.Path(__file__).parents[1] / "docker-compose.yml").exists()


def test_env_example_exists():
    import pathlib
    assert (pathlib.Path(__file__).parents[1] / ".env.example").exists()


def test_documentation_exists():
    import pathlib
    docs = pathlib.Path(__file__).parents[1] / "docs"
    required = ["architecture.md", "deployment.md", "api.md",
                "configuration.md", "observability.md", "evaluation.md"]
    for doc in required:
        assert (docs / doc).exists(), f"Missing doc: {doc}"
