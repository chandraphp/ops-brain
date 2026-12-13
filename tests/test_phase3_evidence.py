from __future__ import annotations

import pytest


class FixtureLogAdapter:
    name = "fixture-provider"
    adapter_version = "v1"

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    def health(self):
        return {"status": "ok", "connector": self.name}

    def capabilities(self):
        return ["log.search"]

    def execute(self, operation, **kwargs):
        if operation != "log.search":
            raise ValueError(operation)
        return kwargs["evidence"]


def evidence(source, tenant="tenant-a", service="checkout-service", timestamp="2026-12-13T10:00:00Z", trace="trace-1", message="Checkout timed out", record_id="rec-1"):
    from ops_brain.integration import CanonicalLogEvidence
    from datetime import datetime, timezone

    parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    return CanonicalLogEvidence(
        tenant_id=tenant,
        source_id=source,
        adapter_version="v1",
        source_record_id=record_id,
        observed_at=parsed,
        collected_at=datetime.now(timezone.utc),
        original_timestamp=timestamp,
        severity="error",
        message=message,
        service=service,
        trace_id=trace,
        content_hash=f"hash-{record_id}",
        query_reference="fixture-query",
        source_metadata={"source": source},
    )


def test_collector_resolves_capability_and_builds_tenant_documents(activate_test_adapter, make_test_adapter):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.investigation.evidence import EvidenceCollector

    registry = AdapterRegistry()
    registry.register("tenant-a", "logs-a", make_test_adapter("tenant-a", "logs-a"), {
        Capability.LOG_SEARCH: VerificationState.VERIFIED,
    })
    registry.validate("tenant-a", "logs-a", "fixture")
    activate_test_adapter(registry, "tenant-a", "logs-a")

    records = [evidence("provider-a")]
    collector = EvidenceCollector(registry)
    result = collector.collect(
        tenant_id="tenant-a",
        required_capabilities=[Capability.LOG_SEARCH],
        query={"evidence": records},
    )

    assert result.status == "collected"
    assert len(result.documents) == 1
    assert result.documents[0].metadata["tenant_id"] == "tenant-a"
    assert result.documents[0].metadata["source_record_id"] == "rec-1"


def test_collector_rejects_cross_tenant_adapter_input():
    from types import SimpleNamespace
    from ops_brain.integration import Capability
    from ops_brain.investigation.evidence import EvidenceCollector

    registry = SimpleNamespace(resolve=lambda tenant, capability: SimpleNamespace(
        status="available", adapter=FixtureLogAdapter(),
    ))

    records = [evidence("provider-a", tenant="tenant-b")]
    result = EvidenceCollector(registry).collect(
        tenant_id="tenant-a",
        required_capabilities=[Capability.LOG_SEARCH],
        query={"evidence": records},
    )

    assert result.status == "missing"
    assert result.documents == []
    assert any("Tenant mismatch" in unknown for unknown in result.unknowns)


def test_duplicate_and_conflicting_evidence_are_detected():
    from ops_brain.investigation.evidence import correlate_evidence

    a = evidence("provider-a", record_id="same", message="Checkout 504")
    b = evidence("provider-a", record_id="same", message="Checkout 504")
    c = evidence("provider-a", record_id="other", message="Payment 503")

    result = correlate_evidence([a, b, c], time_window_seconds=300)

    assert result.duplicates == 1
    assert len(result.unique_evidence) == 2
    assert result.conflicts == []


def test_missing_and_unsupported_capabilities_are_explicit():
    from ops_brain.integration import AdapterRegistry, Capability
    from ops_brain.investigation.evidence import EvidenceCollector

    collector = EvidenceCollector(AdapterRegistry())
    missing = collector.collect(
        tenant_id="tenant-a",
        required_capabilities=[Capability.TRACE_LOOKUP],
        query={},
    )

    assert missing.status == "unsupported"
    assert missing.unknowns
    assert missing.documents == []


def test_two_providers_reconstruct_equivalent_timeline():
    from ops_brain.investigation.evidence import TimelineEvidenceBuilder

    provider_a = evidence("provider-a", timestamp="2026-12-13T10:00:00Z", record_id="a")
    provider_b = evidence("provider-b", timestamp="2026-12-13T10:00:00Z", record_id="b")

    builder = TimelineEvidenceBuilder()
    timeline_a = builder.build([provider_a])
    timeline_b = builder.build([provider_b])

    assert [(event.timestamp, event.service, event.message) for event in timeline_a] == [
        ("2026-12-13T10:00:00Z", "checkout-service", "Checkout timed out")
    ]
    assert [(event.timestamp, event.service, event.message) for event in timeline_b] == [
        ("2026-12-13T10:00:00Z", "checkout-service", "Checkout timed out")
    ]


def test_opsapp_exposes_adapter_backed_evidence_collection(monkeypatch):
    from ops_brain.app import OpsApp
    from ops_brain.integration import Capability

    monkeypatch.setenv("NB_MOCK_MODE", "true")
    monkeypatch.setenv("BEDROCK_PROVIDER", "mock")

    app = OpsApp()
    result = app.collect_evidence(
        tenant_id="tenant-a",
        required_capabilities=[Capability.LOG_SEARCH],
        query={},
    )

    assert result.status == "unsupported"
    assert result.tenant_id == "tenant-a"


def test_pinned_transport_resolves_rejects_and_preserves_original_hostname(monkeypatch):
    from ops_brain.integration.secure_transport import PinnedHttpsTransport

    calls = {}

    transport = PinnedHttpsTransport(
        allowed_hosts=["logs.provider-a.example"],
        connection_factory=lambda hostname, ip, port, timeout: (
            calls.update({"connection": (hostname, ip, port, timeout)})
            or {"status": 200, "headers": {}, "body": {"events": []}}
        ),
        resolver=lambda hostname, port: [("93.184.216.34", 443)],
    )

    response = transport.request(
        method="GET",
        url="https://logs.provider-a.example/v1/logs",
        headers={"Authorization": "Bearer secret"},
        params={"service": "checkout"},
        timeout=5,
        max_response_bytes=100000,
    )

    assert response["status"] == 200
    assert calls["connection"] == ("logs.provider-a.example", "93.184.216.34", 443, 5)

    with pytest.raises(ValueError, match="prohibited"):
        PinnedHttpsTransport(
            allowed_hosts=["logs.provider-a.example"],
            resolver=lambda hostname, port: [("127.0.0.1", 443)],
        ).request(
            method="GET",
            url="https://logs.provider-a.example/v1/logs",
            headers={},
            params={},
            timeout=5,
            max_response_bytes=100000,
        )


def test_pinned_transport_revalidates_after_rebinding(monkeypatch):
    from ops_brain.integration.secure_transport import PinnedHttpsTransport

    resolutions = iter([
        [("93.184.216.34", 443)],
        [("93.184.216.35", 443)],
    ])

    transport = PinnedHttpsTransport(
        allowed_hosts=["logs.provider-a.example"],
        resolver=lambda hostname, port: next(resolutions),
    )

    with pytest.raises(ValueError, match="resolution changed"):
        transport.request(
            method="GET",
            url="https://logs.provider-a.example/v1/logs",
            headers={},
            params={},
            timeout=5,
            max_response_bytes=100000,
        )


def test_canonical_evidence_enters_existing_rca_agent(monkeypatch):
    from bedrock_core import App
    from ops_brain.investigation.evidence import EvidenceRCAService

    monkeypatch.setenv("BEDROCK_PROVIDER", "mock")
    records = [
        evidence("provider-a", timestamp="2026-12-13T10:00:00Z", record_id="a"),
        evidence("provider-b", timestamp="2026-12-13T10:01:00Z", record_id="b", message="Payment 503", service="payment-service"),
    ]

    agent = App().agent(provider="mock")
    service = EvidenceRCAService(agent)
    report = service.investigate("Why did checkout fail?", records)

    assert report.incident_summary
    assert report.supporting_evidence
    assert all(evidence.source for evidence in report.supporting_evidence)


def test_two_provider_records_share_the_same_evidence_backed_report_contract(monkeypatch):
    from bedrock_core import App
    from ops_brain.investigation.evidence import EvidenceRCAService

    monkeypatch.setenv("BEDROCK_PROVIDER", "mock")
    agent = App().agent(provider="mock")

    provider_a = evidence("provider-a", record_id="a", service="checkout-service", message="Checkout 504")
    provider_b = evidence("provider-b", record_id="b", service="checkout-service", message="Checkout 504")

    report_a = EvidenceRCAService(agent).investigate("Checkout incident", [provider_a])
    report_b = EvidenceRCAService(agent).investigate("Checkout incident", [provider_b])

    assert len(report_a.timeline) == len(report_b.timeline)
    assert report_a.timeline[0].timestamp == report_b.timeline[0].timestamp
    assert report_a.supporting_evidence
    assert report_b.supporting_evidence


def test_report_evidence_validation_rejects_missing_and_cross_tenant_refs():
    from ops_brain.investigation.evidence import validate_report_evidence

    record = evidence("provider-a", tenant="tenant-a", record_id="a")
    result = validate_report_evidence(
        tenant_id="tenant-a",
        evidence=[record],
        report_sources=["provider-a:v1:a:2026-12-13T10:00:00Z"],
    )
    assert result.status == "valid"

    invalid = validate_report_evidence(
        tenant_id="tenant-a",
        evidence=[record],
        report_sources=["provider-b:v1:b:missing"],
    )
    assert invalid.status == "invalid"
    assert invalid.unknowns


def test_evidence_collector_reserves_adapter_call_before_execution(activate_test_adapter, make_test_adapter):
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState
    from ops_brain.investigation.evidence import EvidenceCollector

    registry = AdapterRegistry()
    registry.register("tenant-a", "logs-a", make_test_adapter("tenant-a", "logs-a"), {
        Capability.LOG_SEARCH: VerificationState.VERIFIED,
    })
    activate_test_adapter(registry, "tenant-a", "logs-a")
    context = ExecutionContext("tenant-a", "investigation-budget", ExecutionBudget(max_tool_calls=1))

    result = EvidenceCollector(registry).collect(
        tenant_id="tenant-a",
        required_capabilities=[Capability.LOG_SEARCH],
        query={"evidence": [evidence("provider-a")]},
        execution_context=context,
    )

    assert result.status == "collected"
    assert context.summary["remaining"].tool_calls == 0


def test_live_http_execution_is_disabled_until_pinning_is_implemented():
    from ops_brain.integration import DeclarativeHTTPAdapter, OnboardingConfig

    config = OnboardingConfig.from_dict({
        "tenant_id": "tenant-a",
        "adapter_id": "provider-a",
        "base_url": "https://logs.provider-a.example",
        "allowed_hosts": ["logs.provider-a.example"],
    })

    adapter = DeclarativeHTTPAdapter(config)
    assert adapter.live_execution_enabled is False
    with pytest.raises(RuntimeError, match="Live customer HTTP execution is disabled"):
        adapter.execute("log.search")
    with pytest.raises(PermissionError, match="execution context"):
        adapter.execute_live("log.search")
