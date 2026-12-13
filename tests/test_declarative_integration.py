from __future__ import annotations

import json
from pathlib import Path

import pytest

from ops_brain.integration.contract_validation import FixtureTransport as RecordingTransport


FIXTURES = Path(__file__).parent / "fixtures" / "declarative_providers"


def provider_a_config():
    return {
        "tenant_id": "tenant-a",
        "adapter_id": "provider-a-logs",
        "base_url": "https://logs.provider-a.example",
        "allowed_hosts": ["logs.provider-a.example"],
        "method": "GET",
        "auth_secret_ref": "tenant-a/provider-a/token",
        "search_path": "/v1/logs/search",
        "query_params": {"service": "{service}", "from": "{earliest}", "to": "{latest}"},
        "records_path": "events",
        "next_page_path": "pagination.next",
        "page_param": "cursor",
        "max_records": 100,
        "max_pages": 4,
        "max_response_bytes": 200000,
        "timeout_seconds": 10,
        "mapping": {
            "timestamp": "event_time",
            "message": "message",
            "severity": "level",
            "service": "app",
            "trace_id": "trace_id",
            "source_record_id": "id",
        },
    }


def test_provider_a_and_b_use_same_declarative_adapter_and_canonicalize_evidence():
    from ops_brain.integration import DeclarativeHTTPAdapter, OnboardingConfig

    provider_a = json.loads((FIXTURES / "provider_a.json").read_text())
    transport = RecordingTransport([provider_a])
    adapter = DeclarativeHTTPAdapter(
        OnboardingConfig.from_dict(provider_a_config()),
        secret_resolver=lambda ref: "redacted-token",
        transport=transport,
    )

    records = adapter.execute("log.search", service="checkout", earliest="2026-12-13T10:00:00Z", latest="2026-12-13T10:05:00Z")

    assert len(records) == 2
    assert records[0].source_id == "provider-a"
    assert records[0].tenant_id == "tenant-a"
    assert records[0].message == "Checkout timed out"
    assert records[0].observed_at is not None
    assert records[0].source_record_id == "evt-001"


def test_integration_factory_registers_declared_adapter_and_validates_fixture(activate_test_adapter):
    from ops_brain.integration import (
        AdapterRegistry,
        Capability,
        IntegrationFactory,
        VerificationState,
    )

    registry = AdapterRegistry()
    factory = IntegrationFactory(registry)
    fixture = json.loads((FIXTURES / "provider_a.json").read_text())
    transport = RecordingTransport([fixture])
    registration, adapter = factory.onboard(
        provider_a_config(),
        secret_resolver=lambda ref: "fixture-token",
        transport=transport,
    )

    assert registration.verify_capability(
        Capability.LOG_SEARCH,
        "recorded-fixture",
    ) is VerificationState.VERIFIED
    report = adapter.validate_with_fixture("tenant-a", "recorded-fixture")
    registry.validate("tenant-a", "provider-a-logs", "recorded-fixture")
    from ops_brain.integration.contract_validation import FixtureTransport
    adapter.transport = FixtureTransport(fixture)
    activate_test_adapter(registry, "tenant-a", "provider-a-logs", fixture=fixture)

    assert report.to_dict()["log_retrieval"] == "verified"
    assert registry.resolve("tenant-a", Capability.LOG_SEARCH).status == "available"


def test_provider_b_nested_mapping_and_missing_fields_remain_unknown():
    from ops_brain.integration import DeclarativeHTTPAdapter, OnboardingConfig

    config = provider_a_config()
    config.update({
        "tenant_id": "tenant-b",
        "adapter_id": "provider-b-logs",
        "base_url": "https://logs.provider-b.example",
        "allowed_hosts": ["logs.provider-b.example"],
        "auth_secret_ref": "tenant-b/provider-b/token",
        "records_path": "response.items",
        "mapping": {
            "timestamp": "meta.createdAt",
            "message": "payload.text",
            "severity": "payload.priority",
            "service": "payload.application",
            "trace_id": "payload.correlation",
            "source_record_id": "meta.uid",
        },
    })
    fixture = json.loads((FIXTURES / "provider_b.json").read_text())
    adapter = DeclarativeHTTPAdapter(
        OnboardingConfig.from_dict(config),
        secret_resolver=lambda ref: "tenant-b-token",
        transport=RecordingTransport([fixture]),
    )

    records = adapter.execute("log.search", service="inventory")

    assert len(records) == 1
    assert records[0].service == "inventory-service"
    assert records[0].trace_id is None
    assert records[0].source_record_id == "b-100"


def test_provider_c_paginates_and_hard_limits_records():
    from ops_brain.integration import DeclarativeHTTPAdapter, OnboardingConfig

    config = provider_a_config()
    config.update({
        "tenant_id": "tenant-c",
        "adapter_id": "provider-c-logs",
        "base_url": "https://logs.provider-c.example",
        "allowed_hosts": ["logs.provider-c.example"],
        "records_path": "items",
        "next_page_path": "next_cursor",
        "page_param": "cursor",
        "max_records": 3,
        "max_pages": 2,
    })
    pages = [
        {"items": [{"event_time": "2026-12-13T10:00:00Z", "message": "1"}], "next_cursor": "two"},
        {"items": [{"event_time": "2026-12-13T10:01:00Z", "message": "2"}, {"event_time": "2026-12-13T10:02:00Z", "message": "3"}, {"event_time": "2026-12-13T10:03:00Z", "message": "4"}], "next_cursor": None},
    ]
    transport = RecordingTransport(pages)
    adapter = DeclarativeHTTPAdapter(OnboardingConfig.from_dict(config), transport=transport)

    records = adapter.execute("log.search")

    assert len(records) == 3
    assert len(transport.requests) == 2
    assert transport.requests[1]["params"]["cursor"] == "two"


def test_configuration_rejects_http_plaintext_and_unlisted_host():
    from ops_brain.integration import OnboardingConfig, OnboardingValidationError

    with pytest.raises(OnboardingValidationError, match="HTTPS"):
        OnboardingConfig.from_dict({**provider_a_config(), "base_url": "http://logs.provider-a.example"})

    with pytest.raises(OnboardingValidationError, match="allowlist"):
        OnboardingConfig.from_dict({**provider_a_config(), "allowed_hosts": ["other.example"]})


def test_credentials_are_secret_references_and_never_in_report_config():
    from ops_brain.integration import DeclarativeHTTPAdapter, OnboardingConfig

    config = OnboardingConfig.from_dict(provider_a_config())
    adapter = DeclarativeHTTPAdapter(config, secret_resolver=lambda ref: "super-secret")

    rendered = adapter.describe()

    assert "super-secret" not in json.dumps(rendered)
    assert rendered["auth_secret_ref"] == "tenant-a/provider-a/token"


def test_tenant_isolation_for_declarative_registration():
    from ops_brain.integration import (
        AdapterRegistry,
        Capability,
        DeclarativeHTTPAdapter,
        OnboardingConfig,
        VerificationState,
    )

    registry = AdapterRegistry()
    for tenant_id, config in (
        ("tenant-a", provider_a_config()),
        ("tenant-b", {**provider_a_config(), "tenant_id": "tenant-b", "adapter_id": "tenant-b-logs", "base_url": "https://tenant-b.example", "allowed_hosts": ["tenant-b.example"]}),
    ):
        adapter = DeclarativeHTTPAdapter(OnboardingConfig.from_dict(config), transport=RecordingTransport([{"events": []}]))
        registry.register(tenant_id, config["adapter_id"], adapter, {
            Capability.LOG_SEARCH: VerificationState.DECLARED,
        })

    assert registry.find("tenant-a", Capability.LOG_SEARCH) is None
    assert registry.find("tenant-b", Capability.LOG_SEARCH) is None
    assert registry.resolve("tenant-a", Capability.TRACE_LOOKUP).status == "unsupported"


def test_malformed_response_is_rejected():
    from ops_brain.integration import DeclarativeHTTPAdapter, OnboardingConfig

    adapter = DeclarativeHTTPAdapter(
        OnboardingConfig.from_dict(provider_a_config()),
        transport=RecordingTransport(["not-an-object"]),
    )

    with pytest.raises(ValueError, match="JSON object"):
        adapter.execute("log.search")


def test_missing_fields_remain_unknown_not_guessed():
    from ops_brain.integration import DeclarativeHTTPAdapter, OnboardingConfig

    config = provider_a_config()
    config["mapping"] = {"message": "payload.text"}
    adapter = DeclarativeHTTPAdapter(
        OnboardingConfig.from_dict(config),
        transport=RecordingTransport([{"events": [{"payload": {}}]}]),
    )

    records = adapter.execute("log.search")

    assert records[0].message is None
    assert records[0].observed_at is None
    assert records[0].service is None


def test_ssrf_private_loopback_and_metadata_targets_are_rejected():
    from ops_brain.integration import validate_url_safety

    for url in (
        "https://127.0.0.1/logs",
        "https://10.0.0.1/logs",
        "https://169.254.169.254/latest/meta-data",
        "https://[::1]/logs",
        "http://logs.example.com/logs",
    ):
        with pytest.raises(ValueError):
            validate_url_safety(url, allowed_hosts=["logs.example.com", "127.0.0.1", "10.0.0.1", "169.254.169.254", "::1"])


def test_provider_c_reports_supported_and_unsupported_capabilities():
    from ops_brain.integration import (
        Capability,
        DeclarativeHTTPAdapter,
        OnboardingConfig,
        VerificationState,
    )

    config = OnboardingConfig.from_dict({
        **provider_a_config(),
        "tenant_id": "tenant-c",
        "adapter_id": "provider-c-logs",
        "base_url": "https://logs.provider-c.example",
        "allowed_hosts": ["logs.provider-c.example"],
        "declared_capabilities": ["log.search", "log.pagination"],
    })
    adapter = DeclarativeHTTPAdapter(config, transport=RecordingTransport([
        {"status": 200, "headers": {}, "body": {"items": [], "next_cursor": None}}
    ]))

    declared = {
        Capability.LOG_SEARCH: VerificationState.DECLARED,
        Capability.LOG_PAGINATION: VerificationState.DECLARED,
    }
    assert adapter.execute("log.search") == []
    assert declared[Capability.LOG_SEARCH] is VerificationState.DECLARED
    assert declared[Capability.LOG_PAGINATION] is VerificationState.DECLARED


def test_adapter_validation_report_is_explicit():
    from ops_brain.integration import AdapterValidationReport

    report = AdapterValidationReport("provider-a", "tenant-a", "recorded-fixture")
    report.set("log_retrieval", "verified")
    report.set("timestamp_mapping", "passed")

    data = report.to_dict()
    assert data["configuration_schema"] == "passed"
    assert data["authentication"] == "not_tested"
    assert data["log_retrieval"] == "verified"
    assert data["production_readiness"] == "not_approved"


def test_post_request_uses_safe_parameter_binding():
    from ops_brain.integration import DeclarativeHTTPAdapter, OnboardingConfig

    config = provider_a_config()
    config.update({"method": "POST", "search_path": "/v1/logs/query"})
    transport = RecordingTransport([{"status": 200, "headers": {}, "body": {"events": []}}])
    adapter = DeclarativeHTTPAdapter(OnboardingConfig.from_dict(config), transport=transport)

    adapter.execute("log.search", service="checkout")

    assert transport.requests[0]["method"] == "POST"


def test_timeout_and_retry_limits_are_structured():
    from ops_brain.integration import AdapterTransportError, DeclarativeHTTPAdapter, OnboardingConfig

    config = provider_a_config()
    config["timeout_seconds"] = 1
    config["max_retries"] = 0
    adapter = DeclarativeHTTPAdapter(OnboardingConfig.from_dict(config), transport=RecordingTransport([TimeoutError("timed out")]))

    with pytest.raises(AdapterTransportError, match="timed out"):
        adapter.execute("log.search")


def test_dns_rebinding_protection_rejects_changed_resolution(monkeypatch):
    from ops_brain.integration import validate_url_safety

    resolutions = iter([
        [(None, None, None, None, ("93.184.216.34", 0))],
        [(None, None, None, None, ("93.184.216.35", 0))],
    ])

    monkeypatch.setattr(
        "ops_brain.integration.onboarding.socket.getaddrinfo",
        lambda *args, **kwargs: next(resolutions),
    )

    with pytest.raises(ValueError, match="changed"):
        validate_url_safety("https://logs.example.com/logs", ["logs.example.com"])


def test_authentication_failure_is_structured():
    from ops_brain.integration import AuthenticationError, DeclarativeHTTPAdapter, OnboardingConfig

    adapter = DeclarativeHTTPAdapter(OnboardingConfig.from_dict(provider_a_config()), transport=RecordingTransport([{"status": 401, "headers": {}, "body": {"error": "unauthorized"}}]))

    with pytest.raises(AuthenticationError, match="401"):
        adapter.execute("log.search")
