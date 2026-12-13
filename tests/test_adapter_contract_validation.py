from __future__ import annotations

import pytest

import json
from pathlib import Path


FIXTURES = Path(__file__).parent / "fixtures" / "declarative_providers"


def spec(customer, tenant, adapter_id, records_path, mapping, host):
    return {
        "tenant_id": tenant,
        "adapter_id": adapter_id,
        "provider": customer,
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
        "query_params": {"service": "{service}"},
        "sample_responses": [{"mapping": {"records_path": records_path, **mapping}}],
    }


def test_three_customers_generate_validate_and_limit_capabilities():
    from ops_brain.integration import AdapterContractValidator, AdapterGenerationPlanner

    planner = AdapterGenerationPlanner()
    validator = AdapterContractValidator()

    customers = [
        (
            spec("conventional", "tenant-a", "provider-a", "events", {
                "timestamp": "event_time", "message": "message", "severity": "level",
                "service": "app", "trace_id": "trace_id", "source_record_id": "id",
            }, "logs.provider-a.example"),
            json.loads((FIXTURES / "provider_a.json").read_text()),
        ),
        (
            {**spec("nested", "tenant-b", "provider-b", "response.items", {
                "timestamp": "meta.createdAt", "message": "payload.text",
                "severity": "payload.priority", "service": "payload.application",
                "source_record_id": "meta.uid",
            }, "logs.provider-b.example"), "required_capabilities": ["log.search", "log.time_filter"]},
            json.loads((FIXTURES / "provider_b.json").read_text()),
        ),
        (
            spec("incomplete", "tenant-c", "provider-c", "items", {
                "timestamp": "event_time", "message": "text",
            }, "logs.provider-c.example"),
            {"status": 200, "headers": {"content-type": "application/json"}, "body": {"items": [{"text": "partial"}]}},
        ),
    ]

    reports = []
    for customer_spec, fixture in customers:
        proposal = planner.plan(customer_spec)
        report = validator.validate(customer_spec, proposal, fixture)
        reports.append(report)

    assert reports[0].status == "validated"
    assert reports[1].status == "validated"
    assert reports[2].status == "partially_validated"
    assert reports[0].verified_capabilities == ["log.search", "log.time_filter", "trace.lookup"]
    assert reports[1].verified_capabilities == ["log.search", "log.time_filter"]
    assert reports[2].verified_capabilities == ["log.search"]
    assert reports[2].failed_capabilities == ["log.time_filter", "trace.lookup"]
    assert reports[0].approval_eligible is True
    assert reports[1].approval_eligible is True
    assert reports[2].approval_eligible is False


def test_incorrect_mapping_and_invalid_timestamp_are_rejected():
    from ops_brain.integration import AdapterContractValidator, AdapterGenerationPlanner

    customer_spec = spec("conventional", "tenant-a", "provider-a", "events", {
        "timestamp": "missing_time", "message": "missing_message",
        "service": "missing_service",
    }, "logs.provider-a.example")
    proposal = AdapterGenerationPlanner().plan(customer_spec)
    fixture = json.loads((FIXTURES / "provider_a.json").read_text())

    report = AdapterContractValidator().validate(customer_spec, proposal, fixture)

    assert report.status in {"rejected", "partially_validated"}
    assert report.verified_capabilities == []
    assert report.failed_capabilities


def test_malformed_fixture_and_missing_records_are_rejected():
    from ops_brain.integration import AdapterContractValidator, AdapterGenerationPlanner

    customer_spec = spec("malformed", "tenant-a", "provider-a", "events", {
        "timestamp": "event_time", "message": "message",
    }, "logs.provider-a.example")
    proposal = AdapterGenerationPlanner().plan(customer_spec)

    malformed = AdapterContractValidator().validate(customer_spec, proposal, "not-json")
    missing = AdapterContractValidator().validate(customer_spec, proposal, {"status": 200, "body": {"wrong": []}})

    assert malformed.status == "rejected"
    assert "malformed" in " ".join(malformed.issues).lower()
    assert missing.status == "rejected"
    assert missing.issues


def test_offline_activation_is_not_production_activation():
    from ops_brain.integration.generation import GenerationApprovalStore

    store = GenerationApprovalStore()
    record = store.propose("tenant-a", "provider-a", "offline", "class Adapter: pass", ["log.search"], "v1")
    store.validate(record.approval_id)
    store.approve(record.approval_id, "tenant-a")

    offline = store.activate(record.approval_id, "tenant-a", activation_environment="offline")
    assert offline.status == "activated"

    record2 = store.propose("tenant-a", "provider-b", "offline", "class Adapter: pass", ["log.search"], "v1")
    store.validate(record2.approval_id)
    store.approve(record2.approval_id, "tenant-a")
    with pytest.raises(PermissionError, match="Production activation"):
        store.activate(record2.approval_id, "tenant-a", activation_environment="production")


def test_contract_validation_is_tenant_scoped_and_no_live_transport():
    from ops_brain.integration import AdapterContractValidator, AdapterGenerationPlanner

    customer_spec = spec("conventional", "tenant-a", "provider-a", "events", {
        "timestamp": "event_time", "message": "message",
    }, "logs.provider-a.example")
    proposal = AdapterGenerationPlanner().plan(customer_spec)
    fixture = json.loads((FIXTURES / "provider_a.json").read_text())

    report = AdapterContractValidator().validate(customer_spec, proposal, fixture)

    assert report.tenant_id == "tenant-a"
    assert report.live_network_used is False


def test_validation_changes_invalidate_approval_hash():
    from ops_brain.integration.generation import (
        AdapterGenerationPlanner,
        GenerationApprovalStore,
    )

    customer_spec = spec("conventional", "tenant-a", "provider-a", "events", {
        "timestamp": "event_time", "message": "message",
    }, "logs.provider-a.example")
    proposal = AdapterGenerationPlanner().plan(customer_spec)

    store = GenerationApprovalStore()
    record = store.propose(
        tenant_id="tenant-a",
        adapter_id="provider-a",
        environment="offline",
        code=json.dumps(proposal.proposal, sort_keys=True),
        capabilities=["log.search"],
        adapter_version="v1",
    )
    store.validate(record.approval_id)
    store.approve(record.approval_id, "tenant-a")

    changed = store.activate(
        record.approval_id,
        "tenant-a",
        code_hash="different-config-hash",
    )

    assert changed.status == "awaiting_approval"
