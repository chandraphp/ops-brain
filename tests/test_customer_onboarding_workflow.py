from __future__ import annotations

import json
from pathlib import Path


FIXTURES = Path(__file__).parent / "fixtures" / "declarative_providers"


def customer_spec(name, tenant, adapter_id, records_path, mapping, host):
    return {
        "tenant_id": tenant,
        "adapter_id": adapter_id,
        "provider": name,
        "protocol": "http",
        "response_format": "json",
        "http": {
            "base_url": f"https://{host}",
            "allowed_hosts": [host],
            "method": "GET",
            "search_path": "/logs/search",
        },
        "authentication": {"type": "bearer", "secret_ref": f"{tenant}/{adapter_id}/token"},
        "required_capabilities": ["log.search", "log.time_filter", "trace.lookup"],
        "sample_responses": [{"mapping": {"records_path": records_path, **mapping}}],
    }


def test_three_customer_workflow_onboards_validates_collects_and_reports(monkeypatch):
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.app import OpsApp

    monkeymonkey = monkeypatch

    monkeymonkey.setenv("NB_MOCK_MODE", "true")
    monkeymonkey.setenv("BEDROCK_PROVIDER", "mock")

    app = OpsApp()
    context_a = ExecutionContext("tenant-a", "investigation-a", ExecutionBudget(max_model_calls=2, max_tool_calls=4))
    context_b = ExecutionContext("tenant-b", "investigation-b", ExecutionBudget(max_model_calls=2, max_tool_calls=4))
    context_c = ExecutionContext("tenant-c", "investigation-c", ExecutionBudget(max_model_calls=2, max_tool_calls=4))

    customers = [
        (
            customer_spec("conventional", "tenant-a", "provider-a", "events", {
                "timestamp": "event_time", "message": "message", "service": "app", "trace_id": "trace_id", "source_record_id": "id",
            }, "logs.provider-a.example"),
            json.loads((FIXTURES / "provider_a.json").read_text()),
            context_a,
        ),
        (
            {**customer_spec("nested", "tenant-b", "provider-b", "response.items", {
                "timestamp": "meta.createdAt", "message": "payload.text", "service": "payload.application", "source_record_id": "meta.uid",
            }, "logs.provider-b.example"), "required_capabilities": ["log.search", "log.time_filter"]},
            json.loads((FIXTURES / "provider_b.json").read_text()),
            context_b,
        ),
        (
            customer_spec("incomplete", "tenant-c", "provider-c", "items", {
                "timestamp": "event_time", "message": "text",
            }, "logs.provider-c.example"),
            {"status": 200, "headers": {"content-type": "application/json"}, "body": {"items": [{"text": "partial"}]}},
            context_c,
        ),
    ]

    results = []
    for spec, fixture, context in customers:
        result = app.customer_onboarding_workflow(
            tenant_id=spec["tenant_id"],
            spec=spec,
            fixture=fixture,
            investigation_question="Why did checkout fail?",
            execution_context=context,
        )
        results.append(result)

    assert results[0]["validation_report"].status == "validated"
    assert results[1]["validation_report"].status == "validated"
    assert results[2]["validation_report"].status == "partially_validated"
    assert results[0]["offline_approval"] == "approval_eligible"
    assert results[1]["offline_approval"] == "approval_eligible"
    assert results[2]["offline_approval"] == "approval_required"
    assert results[0]["report"] is not None
    assert results[1]["report"] is not None
    assert results[2]["report"] is not None
    assert all(item["tenant_id"] in {"tenant-a", "tenant-b", "tenant-c"} for item in results)


def test_customer_workflow_rejects_cross_tenant_context(monkeypatch):
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.app import OpsApp

    monkeypatch.setenv("NB_MOCK_MODE", "true")

    app = OpsApp()
    context = ExecutionContext("tenant-b", "investigation-b", ExecutionBudget())
    spec = {
        "tenant_id": "tenant-a",
        "adapter_id": "provider-a",
        "protocol": "http",
        "response_format": "json",
        "http": {"base_url": "https://logs.provider-a.example", "allowed_hosts": ["logs.provider-a.example"], "method": "GET", "search_path": "/logs"},
        "required_capabilities": ["log.search"],
    }

    try:
        app.customer_onboarding_workflow(
            tenant_id="tenant-a",
            spec=spec,
            fixture={"status": 200, "body": {"events": []}},
            investigation_question="What happened?",
            execution_context=context,
        )
    except PermissionError:
        pass
    else:
        raise AssertionError("cross-tenant workflow context was accepted")
