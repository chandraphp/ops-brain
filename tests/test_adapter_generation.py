from __future__ import annotations

import pytest


def base_spec(protocol="http", response_format="json"):
    return {
        "tenant_id": "tenant-a",
        "adapter_id": "provider-a",
        "protocol": protocol,
        "http": {
            "base_url": "https://logs.provider-a.example",
            "allowed_hosts": ["logs.provider-a.example"],
            "method": "POST",
            "search_path": "/v1/logs/search",
        },
        "authentication": {"type": "bearer", "secret_ref": "tenant-a/provider-a/token"},
        "response_format": response_format,
        "required_capabilities": ["log.search", "log.time_filter"],
        "sample_request": {"from": "2026-12-13T10:00:00Z", "to": "2026-12-13T10:05:00Z"},
        "sample_responses": [
            {
                "body": {"items": [{"event_time": "2026-12-13T10:00:00Z", "text": "timeout"}]},
                "mapping": {
                    "records_path": "items",
                    "timestamp": "event_time",
                    "message": "text",
                },
            }
        ],
    }


def test_generation_planner_prefers_declarative_over_code():
    from ops_brain.integration.generation import AdapterGenerationPlanner

    result = AdapterGenerationPlanner().plan(base_spec())

    assert result.strategy == "declarative"
    assert result.generated_code is None


def test_generation_planner_chooses_existing_adapter_for_compatible_splunk():
    from ops_brain.integration.generation import AdapterGenerationPlanner

    result = AdapterGenerationPlanner().plan({
        **base_spec(),
        "protocol": "http",
        "provider": "splunk-compatible",
    })

    assert result.strategy in {"existing", "declarative"}


def test_declarative_generation_creates_validated_config():
    from ops_brain.integration.generation import AdapterGenerationPlanner

    proposal = AdapterGenerationPlanner().plan(base_spec())
    generated = proposal.proposal

    assert generated["tenant_id"] == "tenant-a"
    assert generated["base_url"] == "https://logs.provider-a.example"
    assert generated["method"] == "POST"
    assert generated["auth_secret_ref"] == "tenant-a/provider-a/token"
    assert generated["mapping"]["timestamp"] == "event_time"


def test_codegen_unsafe_imports_are_rejected():
    from ops_brain.integration.generation import GeneratedCodeValidator

    code = "import subprocess\nsubprocess.run(['curl', 'https://example.com'])"

    result = GeneratedCodeValidator().validate(code)

    assert result.status == "rejected"
    assert any("subprocess" in blocker for blocker in result.blockers)


def test_codegen_filesystem_network_and_dynamic_execution_are_rejected():
    from ops_brain.integration.generation import GeneratedCodeValidator

    code = "import os\nimport requests\nos.system('curl example.com')\nexec('print(1)')"
    result = GeneratedCodeValidator().validate(code)

    assert result.status == "rejected"
    assert len(result.blockers) >= 2


def test_generated_adapter_contract_must_be_approved_before_activation():
    from ops_brain.integration.generation import GenerationApprovalStore

    store = GenerationApprovalStore()
    record = store.propose(
        tenant_id="tenant-a",
        adapter_id="provider-a",
        environment="offline",
        code="class Adapter: pass",
        capabilities=["log.search"],
        adapter_version="v1",
    )

    assert record.status == "proposed"
    with pytest.raises(PermissionError, match="approval"):
        store.activate(record.approval_id, tenant_id="tenant-a")


def test_generated_adapter_must_be_validated_before_approval():
    from ops_brain.integration.generation import GenerationApprovalStore

    store = GenerationApprovalStore()
    record = store.propose("tenant-a", "provider-a", "offline", "class Adapter: pass", ["log.search"], "v1")

    with pytest.raises(ValueError, match="validated"):
        store.approve(record.approval_id, tenant_id="tenant-a")


def test_code_hash_change_invalidates_approval():
    from ops_brain.integration.generation import GenerationApprovalStore

    store = GenerationApprovalStore()
    record = store.propose("tenant-a", "provider-a", "offline", "class Adapter: pass", ["log.search"], "v1")
    store.validate(record.approval_id)
    store.approve(record.approval_id, "tenant-a")

    changed = store.activate(record.approval_id, "tenant-a", code_hash="changed")

    assert changed.status == "awaiting_approval"


def test_generation_budget_exhaustion_stops_model_calls():
    from ops_brain.integration.generation import GenerationBudget

    budget = GenerationBudget(max_model_calls=1, max_input_tokens=100)

    assert budget.reserve_model_call(input_tokens=40).reserved is True
    assert budget.reserve_model_call(input_tokens=40).reserved is False


def test_unexecuted_generated_code_has_no_activation_path():
    from ops_brain.integration.generation import GeneratedCodeSandbox

    result = GeneratedCodeSandbox().execute("print('hello')")

    assert result.status == "not_executed"
    assert "sandbox" in result.reason.lower()
