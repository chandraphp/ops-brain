from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Protocol


class SecretResolutionError(PermissionError):
    pass


class AuthorizationError(PermissionError):
    pass


class SecretResolver(Protocol):
    def resolve(self, tenant_id: str, credential_ref: str) -> str: ...


class EnvironmentSecretResolver:
    """Local environment-backed resolver for explicitly prefixed tenant secrets."""

    def __init__(self, prefix: str = "OPSBRAIN_SECRET_"):
        self.prefix = prefix

    def resolve(self, tenant_id: str, credential_ref: str) -> str:
        ref_tenant = credential_ref.split("/", 1)[0]
        if ref_tenant != tenant_id:
            raise SecretResolutionError("cross-tenant secret resolution is denied")
        suffix = credential_ref.upper().replace("-", "_").replace("/", "_").replace(".", "_")
        env_name = f"{self.prefix}{suffix}"
        secret = os.environ.get(env_name)
        if not secret:
            raise SecretResolutionError("Credential reference is unavailable")
        return secret


class InMemorySecretResolver:
    """Test and mock-only resolver. Never persists or returns cross-tenant secrets."""

    def __init__(self, secrets: Mapping[str, str] | None = None):
        self._secrets = dict(secrets or {})

    def resolve(self, tenant_id: str, credential_ref: str) -> str:
        prefix = credential_ref.split("/", 1)[0]
        if prefix != tenant_id:
            raise SecretResolutionError("cross-tenant secret resolution is denied")
        try:
            return self._secrets[credential_ref]
        except KeyError as exc:
            raise SecretResolutionError("Credential reference is unavailable") from exc


@dataclass(frozen=True)
class ConnectionPolicy:
    tenant_id: str
    adapter_id: str
    adapter_version: str
    hostname: str
    port: int
    allowed_methods: list[str]
    allowed_paths: list[str]
    credential_ref: str
    operation: str
    expires_at: datetime


@dataclass(frozen=True)
class ConnectionRequest:
    tenant_id: str
    adapter_id: str
    adapter_version: str
    hostname: str
    port: int
    method: str
    path: str
    credential_ref: str


@dataclass(frozen=True)
class AuditEvent:
    tenant_id: str
    adapter_id: str
    destination: str
    operation: str
    allowed: bool
    timestamp: datetime
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "adapter_id": self.adapter_id,
            "destination": self.destination,
            "operation": self.operation,
            "allowed": self.allowed,
            "timestamp": self.timestamp.isoformat(),
            "reason": self.reason,
        }


class AuthorizationGate:
    """Deterministic exact-destination and credential authorization gate."""

    def __init__(
        self,
        policies: Mapping[str, Mapping[str, ConnectionPolicy]],
        secret_resolver: SecretResolver,
        audit_sink: Callable[[AuditEvent], None] | None = None,
    ):
        self.policies = policies
        self.secret_resolver = secret_resolver
        self.audit_sink = audit_sink

    def authorize(self, request: ConnectionRequest) -> tuple[str, AuditEvent]:
        policy = self.policies.get(request.tenant_id, {}).get(request.adapter_id)
        if policy is None:
            for policy_tenant_id, tenant_policies in self.policies.items():
                if request.adapter_id in tenant_policies:
                    self._deny(request, "tenant mismatch")
                    raise AuthorizationError("tenant mismatch for adapter authorization")
            event = self._deny(request, "missing authorization")
            raise AuthorizationError("Missing connection authorization")

        if policy.expires_at.astimezone(timezone.utc) <= datetime.now(timezone.utc):
            event = self._deny(request, "authorization expired")
            raise AuthorizationError("Connection authorization has expired")

        mismatches = []
        if policy.tenant_id != request.tenant_id:
            mismatches.append("tenant")
        if policy.adapter_id != request.adapter_id:
            mismatches.append("adapter")
        if policy.adapter_version != request.adapter_version:
            mismatches.append("adapter version")
        if policy.hostname.lower().rstrip(".") != request.hostname.lower().rstrip("."):
            mismatches.append("destination hostname")
        if policy.port != request.port:
            mismatches.append("destination port")
        if request.method.upper() not in {method.upper() for method in policy.allowed_methods}:
            mismatches.append("HTTP method")
        if request.path not in policy.allowed_paths:
            mismatches.append("API path")
        if policy.credential_ref != request.credential_ref:
            mismatches.append("credential reference")

        if mismatches:
            reason = "authorization mismatch: " + ", ".join(mismatches)
            self._deny(request, reason)
            raise AuthorizationError(reason)

        try:
            secret = self.secret_resolver.resolve(request.tenant_id, request.credential_ref)
        except PermissionError:
            self._deny(request, "credential resolution denied")
            raise

        event = AuditEvent(
            tenant_id=request.tenant_id,
            adapter_id=request.adapter_id,
            destination=f"{request.hostname}:{request.port}",
            operation=f"{request.method.upper()} {request.path}",
            allowed=True,
            timestamp=datetime.now(timezone.utc),
            reason="authorized",
        )
        if self.audit_sink:
            self.audit_sink(event)
        return secret, event

    def _deny(self, request: ConnectionRequest, reason: str) -> AuditEvent:
        event = AuditEvent(
            tenant_id=request.tenant_id,
            adapter_id=request.adapter_id,
            destination=f"{request.hostname}:{request.port}",
            operation=f"{request.method.upper()} {request.path}",
            allowed=False,
            timestamp=datetime.now(timezone.utc),
            reason=reason,
        )
        if self.audit_sink:
            self.audit_sink(event)
        return event
