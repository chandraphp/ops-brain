from __future__ import annotations

import ssl
from datetime import datetime, timedelta, timezone

import pytest


def policy(**overrides):
    from ops_brain.integration.authorization import ConnectionPolicy

    data = {
        "tenant_id": "tenant-a",
        "adapter_id": "provider-a",
        "adapter_version": "v1",
        "hostname": "logs.provider-a.example",
        "port": 443,
        "allowed_methods": ["GET"],
        "allowed_paths": ["/v1/logs/search"],
        "credential_ref": "tenant-a/provider-a/token",
        "operation": "read-only",
        "expires_at": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    data.update(overrides)
    return ConnectionPolicy(**data)


def request(**overrides):
    from ops_brain.integration.authorization import ConnectionRequest

    data = {
        "tenant_id": "tenant-a",
        "adapter_id": "provider-a",
        "adapter_version": "v1",
        "hostname": "logs.provider-a.example",
        "port": 443,
        "method": "GET",
        "path": "/v1/logs/search",
        "credential_ref": "tenant-a/provider-a/token",
    }
    data.update(overrides)
    return ConnectionRequest(**data)


def test_authorized_request_resolves_secret_and_records_audit():
    from ops_brain.integration.authorization import (
        AuditEvent,
        AuthorizationGate,
        InMemorySecretResolver,
    )

    secrets = InMemorySecretResolver({"tenant-a/provider-a/token": "fixture-secret"})
    audit = []
    gate = AuthorizationGate(
        policies={"tenant-a": {"provider-a": policy()}},
        secret_resolver=secrets,
        audit_sink=audit.append,
    )

    secret, event = gate.authorize(request())

    assert secret == "fixture-secret"
    assert isinstance(event, AuditEvent)
    assert event.allowed is True
    assert "fixture-secret" not in repr(event.to_dict())


def test_expired_authorization_is_denied_before_secret_resolution():
    from ops_brain.integration.authorization import AuthorizationGate, InMemorySecretResolver

    expired = policy(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
    secrets = InMemorySecretResolver({"tenant-a/provider-a/token": "fixture-secret"})
    gate = AuthorizationGate(
        policies={"tenant-a": {"provider-a": expired}},
        secret_resolver=secrets,
    )

    with pytest.raises(PermissionError, match="expired"):
        gate.authorize(request())


def test_cross_tenant_request_is_denied():
    from ops_brain.integration.authorization import AuthorizationGate, InMemorySecretResolver

    gate = AuthorizationGate(
        policies={"tenant-a": {"provider-a": policy()}},
        secret_resolver=InMemorySecretResolver({"tenant-a/provider-a/token": "fixture-secret"}),
    )

    with pytest.raises(PermissionError, match="tenant"):
        gate.authorize(request(tenant_id="tenant-b"))


def test_destination_method_path_and_credential_mismatch_are_denied():
    from ops_brain.integration.authorization import AuthorizationGate, InMemorySecretResolver

    gate = AuthorizationGate(
        policies={"tenant-a": {"provider-a": policy()}},
        secret_resolver=InMemorySecretResolver({"tenant-a/provider-a/token": "fixture-secret"}),
    )

    mismatches = [
        request(hostname="other.example"),
        request(port=8443),
        request(method="POST"),
        request(path="/admin"),
        request(credential_ref="tenant-a/provider-b/token"),
    ]
    for mismatch in mismatches:
        with pytest.raises(PermissionError):
            gate.authorize(mismatch)


def test_secret_resolver_prevents_cross_tenant_resolution():
    from ops_brain.integration.authorization import InMemorySecretResolver

    resolver = InMemorySecretResolver({"tenant-a/provider-a/token": "tenant-a-secret"})

    assert resolver.resolve("tenant-a", "tenant-a/provider-a/token") == "tenant-a-secret"
    with pytest.raises(PermissionError, match="cross-tenant"):
        resolver.resolve("tenant-b", "tenant-a/provider-a/token")


def test_audit_redacts_secret_values_and_records_destination():
    from ops_brain.integration.authorization import AuditEvent

    event = AuditEvent(
        tenant_id="tenant-a",
        adapter_id="provider-a",
        destination="logs.provider-a.example:443",
        operation="GET /v1/logs/search",
        allowed=True,
        timestamp=datetime.now(timezone.utc),
        reason="authorized",
    )

    data = event.to_dict()
    assert "fixture-secret" not in str(data)
    assert data["destination"] == "logs.provider-a.example:443"


def test_environment_secret_resolver_requires_matching_tenant_prefix(monkeypatch):
    from ops_brain.integration.authorization import EnvironmentSecretResolver, SecretResolutionError

    monkeypatch.setenv("OPSBRAIN_SECRET_TENANT_A_PROVIDER_A_TOKEN", "fixture-secret")
    resolver = EnvironmentSecretResolver()

    assert resolver.resolve("tenant-a", "tenant-a/provider-a/token") == "fixture-secret"
    with pytest.raises(SecretResolutionError, match="cross-tenant"):
        resolver.resolve("tenant-b", "tenant-a/provider-a/token")


def test_redirect_response_is_rejected_before_credentials_follow_redirect():
    from ops_brain.integration.secure_transport import PinnedHttpsTransport

    transport = PinnedHttpsTransport(
        allowed_hosts=["logs.provider-a.example"],
        resolver=lambda hostname, port: [("93.184.216.34", 443)],
        connection_factory=lambda hostname, ip, port, timeout: {
            "status": 302,
            "headers": {"location": "https://attacker.example/data"},
            "body": {},
        },
    )

    with pytest.raises(PermissionError, match="redirect"):
        transport.request(
            method="GET",
            url="https://logs.provider-a.example/v1/logs/search",
            headers={"Authorization": "Bearer fixture-secret"},
            params={},
            timeout=5,
            max_response_bytes=100000,
        )


def test_declarative_adapter_uses_authorization_before_request():
    from ops_brain.integration import (
        AuthorizationGate,
        DeclarativeHTTPAdapter,
        InMemorySecretResolver,
        OnboardingConfig,
    )

    config = OnboardingConfig.from_dict({
        "tenant_id": "tenant-a",
        "adapter_id": "provider-a",
        "base_url": "https://logs.provider-a.example",
        "allowed_hosts": ["logs.provider-a.example"],
        "search_path": "/v1/logs/search",
        "auth_secret_ref": "tenant-a/provider-a/token",
        "mapping": {},
    })

    from ops_brain.integration.contract_validation import FixtureTransport
    transport = FixtureTransport({"status": 200, "headers": {}, "body": {"events": []}})
    adapter = DeclarativeHTTPAdapter(config, transport=transport)
    gate = AuthorizationGate(
        policies={"tenant-a": {"provider-a": policy()}},
        secret_resolver=InMemorySecretResolver({"tenant-a/provider-a/token": "fixture-secret"}),
    )

    records = adapter.execute_authorized(
        "log.search",
        tenant_id="tenant-a",
        adapter_version="v1",
        gate=gate,
    )

    assert records == []
    assert transport.requests[0]["headers"]["Authorization"] == "Bearer fixture-secret"


def test_pinned_transport_tls_mismatch_is_not_converted_to_success(monkeypatch):
    from ops_brain.integration.secure_transport import PinnedHttpsConnection

    connection = PinnedHttpsConnection("logs.provider-a.example", "93.184.216.34", 443, 5)

    with pytest.raises(ssl.SSLCertVerificationError):
        connection.verify_hostname_or_raise("other.example")
