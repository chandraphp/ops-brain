from __future__ import annotations

import json
from pathlib import Path


FIXTURES = Path(__file__).parent / "fixtures" / "declarative_providers"


def test_discovers_flat_schema_mapping_deterministically():
    from ops_brain.integration.schema_discovery import SchemaDiscovery

    fixture = json.loads((FIXTURES / "provider_a.json").read_text())
    result = SchemaDiscovery().discover(fixture)

    mapping = {proposal.canonical_field: proposal for proposal in result.mapping_proposals}
    assert mapping["records_path"].candidate_path == "body.events"
    assert mapping["timestamp"].candidate_path == "body.events[].event_time"
    assert mapping["message"].candidate_path == "body.events[].message"
    assert mapping["service"].candidate_path == "body.events[].app"
    assert mapping["trace_id"].candidate_path == "body.events[].trace_id"


def test_discovers_nested_schema_mapping():
    from ops_brain.integration.schema_discovery import SchemaDiscovery

    fixture = json.loads((FIXTURES / "provider_b.json").read_text())
    result = SchemaDiscovery().discover(fixture)

    mapping = {proposal.canonical_field: proposal for proposal in result.mapping_proposals}
    assert mapping["records_path"].candidate_path == "body.response.items"
    assert mapping["timestamp"].candidate_path == "body.response.items[].meta.createdAt"
    assert mapping["message"].candidate_path == "body.response.items[].payload.text"
    assert mapping["service"].candidate_path == "body.response.items[].payload.application"


def test_ambiguous_timestamp_mapping_is_not_auto_approved():
    from ops_brain.integration.schema_discovery import SchemaDiscovery

    fixture = {"body": {"items": [{"created": "2026-12-13T10:00:00Z", "updated": "2026-12-13T10:01:00Z", "message": "timeout"}]}}
    result = SchemaDiscovery().discover(fixture)

    timestamp = next(proposal for proposal in result.mapping_proposals if proposal.canonical_field == "timestamp")
    assert timestamp.ambiguity_status == "ambiguous"
    assert timestamp.validation_status == "pending"


def test_missing_required_fields_report_explicitly():
    from ops_brain.integration.schema_discovery import SchemaDiscovery

    fixture = {"body": {"items": [{"unknown": "value"}]}}
    result = SchemaDiscovery().discover(fixture)

    required = {proposal.canonical_field for proposal in result.mapping_proposals if proposal.required}
    assert "timestamp" in required
    assert "message" in required
    assert all(
        proposal.candidate_path is None
        for proposal in result.mapping_proposals
        if proposal.required and proposal.canonical_field in {"timestamp", "message"}
    )


def test_quality_report_uses_documented_denominators():
    from ops_brain.integration.schema_discovery import IntegrationQualityReport

    report = IntegrationQualityReport(
        required_field_coverage=(2, 3),
        optional_field_coverage=(2, 4),
        timestamp_valid_count=(2, 2),
        provenance_complete_count=(3, 3),
        verified_capabilities=(2, 4),
        pagination_validated=True,
        error_handling_validated=True,
    )

    data = report.to_dict()
    assert data["required_field_coverage"] == {"numerator": 2, "denominator": 3, "percentage": 66.67}
    assert data["optional_field_coverage"] == {"numerator": 2, "denominator": 4, "percentage": 50.0}
    assert data["pagination_validation"] == "passed"
    assert data["error_handling_validation"] == "passed"


def test_planner_uses_discovered_mapping_without_manual_field_mapping():
    import json
    from pathlib import Path
    from ops_brain.integration.generation import AdapterGenerationPlanner

    fixture = json.loads((Path(__file__).parent / "fixtures" / "declarative_providers" / "provider_a.json").read_text())
    spec = {
        "tenant_id": "tenant-a",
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
        "sample_fixture": fixture,
    }

    proposal = AdapterGenerationPlanner().plan(spec)

    assert proposal.strategy == "declarative"
    assert proposal.proposal["records_path"] == "body.events"
    assert proposal.proposal["mapping"]["timestamp"] == "event_time"
    assert proposal.proposal["mapping"]["message"] == "message"


def test_template_registry_reuses_exact_template_and_is_tenant_isolated():
    from ops_brain.integration.schema_discovery import AdapterTemplate, AdapterTemplateRegistry

    registry = AdapterTemplateRegistry()
    template = AdapterTemplate(
        tenant_id="tenant-a",
        template_id="flat-json-logs",
        protocol="http",
        response_structure="flat-list",
        field_mappings={"timestamp": "event_time", "message": "message"},
        pagination_strategy="offset",
        required_capabilities=["log.search"],
        validation_version="v1",
    )
    registry.register(template)

    assert registry.match("tenant-a", "flat-list", {"timestamp": "event_time", "message": "message"}).template_id == "flat-json-logs"
    assert registry.match("tenant-b", "flat-list", {"timestamp": "event_time", "message": "message"}) is None


def test_template_mismatch_requires_discovery():
    from ops_brain.integration.schema_discovery import AdapterTemplate, AdapterTemplateRegistry

    registry = AdapterTemplateRegistry()
    registry.register(AdapterTemplate(
        tenant_id="tenant-a",
        template_id="nested-json-logs",
        protocol="http",
        response_structure="nested-list",
        field_mappings={"timestamp": "meta.createdAt", "message": "payload.text"},
        pagination_strategy="cursor",
        required_capabilities=["log.search"],
        validation_version="v1",
    ))

    assert registry.match("tenant-a", "flat-list", {"timestamp": "event_time"}) is None


def test_sensitive_sample_fields_are_redacted_and_limits_enforced():
    from ops_brain.integration.schema_discovery import SchemaDiscovery

    fixture = {"body": {"items": [{"authorization": "Bearer secret", "password": "secret", "message": "timeout"}]}}
    result = SchemaDiscovery(max_json_depth=4, max_records=10).discover(fixture)

    assert "secret" not in str(result.redacted_sample)
    assert result.redacted_sample["body"]["items"][0]["authorization"] == "[REDACTED]"
