from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from threading import RLock
from typing import Any, Dict, Mapping, Protocol

from .approval_store import SQLiteApprovalStore


class Capability(str, Enum):
    LOG_SEARCH = "log.search"
    LOG_TIME_FILTER = "log.time_filter"
    LOG_STRUCTURED_FILTER = "log.structured_filter"
    LOG_AGGREGATION = "log.aggregation"
    LOG_PAGINATION = "log.pagination"
    METRIC_QUERY = "metric.query"
    METRIC_TIME_FILTER = "metric.time_filter"
    METRIC_DIMENSIONS = "metric.dimensions"
    TRACE_LOOKUP = "trace.lookup"
    TRACE_SERVICE_FILTER = "trace.service_filter"
    SERVICE_DISCOVERY = "service.discovery"
    HEALTH_CHECK = "health.check"
    TICKET_READ = "ticket.read"
    TICKET_DRAFT = "ticket.draft"
    TICKET_SUBMIT = "ticket.submit"


class VerificationState(str, Enum):
    VERIFIED = "verified"
    DECLARED = "declared"
    UNKNOWN = "unknown"


class AdapterLifecycle(str, Enum):
    REGISTERED = "registered"
    VALIDATED = "validated"
    ACTIVE = "active"
    DISABLED = "disabled"


class ConnectorProtocol(Protocol):
    name: str
    adapter_version: str

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    def health(self) -> Dict[str, Any]: ...

    def capabilities(self) -> list[str]: ...

    def execute(self, operation: str, **kwargs: Any) -> Any: ...


@dataclass(frozen=True)
class CapabilityDeclaration:
    capability: Capability
    verification: VerificationState
    verification_method: str | None = None
    verified_at: datetime | None = None


@dataclass
class AdapterRegistration:
    tenant_id: str
    adapter_id: str
    connector: ConnectorProtocol
    capabilities: Dict[Capability, CapabilityDeclaration]
    lifecycle: AdapterLifecycle = AdapterLifecycle.REGISTERED
    registered_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    validated_at: datetime | None = None
    adapter_version: str = "unknown"
    _lock: Any = field(default_factory=RLock, repr=False, compare=False)
    _approval_store: SQLiteApprovalStore | None = field(default=None, repr=False, compare=False)
    _approval_id: str | None = field(default=None, repr=False, compare=False)
    _approval_hash: str | None = field(default=None, repr=False, compare=False)
    _approval_environment: str | None = field(default=None, repr=False, compare=False)
    _approval_fingerprint: str | None = field(default=None, repr=False, compare=False)

    def verify_capability(
        self,
        capability: Capability,
        verification_method: str,
    ) -> VerificationState:
        declaration = self.capabilities.get(capability)
        if declaration is None:
            return VerificationState.UNKNOWN
        now = datetime.now(timezone.utc)
        self.capabilities[capability] = CapabilityDeclaration(
            capability=capability,
            verification=VerificationState.VERIFIED,
            verification_method=verification_method,
            verified_at=now,
        )
        return VerificationState.VERIFIED

    def execute(self, operation: str, **kwargs: Any) -> Any:
        with self._lock:
            if self.lifecycle is not AdapterLifecycle.ACTIVE:
                raise RuntimeError(f"Adapter '{self.adapter_id}' is not active")
            try:
                from .http_adapter import DeclarativeHTTPAdapter
                from .contract_validation import FixtureTransport
                from .onboarding import OnboardingConfig

                connector = self.connector
                transport = getattr(connector, "transport", None)
                if (type(connector) is not DeclarativeHTTPAdapter
                    or type(transport) is not FixtureTransport
                        or self._approval_store is None or self._approval_id is None
                    or self._approval_fingerprint is None
                        or self._approval_environment != "offline"
                        or os.environ.get("NB_MOCK_MODE", "").lower() != "true"):
                    raise PermissionError("Adapter execution is not authorized")
                canonical, artifact_hash = self._approval_store.canonical_artifact(
                    connector.config, self.adapter_version,
                )
                if artifact_hash != self._approval_hash:
                    raise PermissionError("Adapter artifact has changed")
                self._approval_store.authorize_execution(
                    self._approval_id, self.tenant_id, self.adapter_id,
                    self._approval_environment, self.adapter_version, canonical,
                    [capability.value for capability in self.capabilities], self._approval_fingerprint,
                )
                config = OnboardingConfig.from_dict(json.loads(canonical)["config"])
                adapter = DeclarativeHTTPAdapter(
                    config, secret_resolver=lambda reference: "fixture-token",
                    transport=FixtureTransport(json.loads(json.dumps(transport.fixture))),
                    adapter_version=self.adapter_version,
                )
            except (PermissionError, TypeError, ValueError, KeyError):
                self.lifecycle = AdapterLifecycle.DISABLED
                raise PermissionError("Adapter approval is no longer valid")
            return adapter.execute(operation, **kwargs)


@dataclass(frozen=True)
class CapabilityResolution:
    capability: Capability
    status: str
    adapter: AdapterRegistration | None = None


class AdapterRegistry:
    """Tenant-scoped, capability-first adapter registry."""

    def __init__(self) -> None:
        self._registrations: Dict[str, Dict[str, AdapterRegistration]] = {}
        self._lock = RLock()

    def register(
        self,
        tenant_id: str,
        adapter_id: str,
        connector: ConnectorProtocol,
        capabilities: Mapping[Capability, VerificationState],
        adapter_version: str | None = None,
    ) -> AdapterRegistration:
        tenant_adapters = self._registrations.setdefault(tenant_id, {})
        if adapter_id in tenant_adapters:
            raise ValueError(
                f"Adapter '{adapter_id}' is already registered for tenant '{tenant_id}'"
            )

        declarations: Dict[Capability, CapabilityDeclaration] = {}
        for capability, verification in capabilities.items():
            declarations[capability] = CapabilityDeclaration(
                capability=capability,
                verification=verification,
            )

        version_value = adapter_version or getattr(connector, "adapter_version", "unknown")
        version = str(version_value)
        registration = AdapterRegistration(
            tenant_id=tenant_id,
            adapter_id=adapter_id,
            connector=connector,
            capabilities=declarations,
            adapter_version=version,
        )
        tenant_adapters[adapter_id] = registration
        return registration

    def get(self, tenant_id: str, adapter_id: str) -> AdapterRegistration:
        tenant_adapters = self._registrations.get(tenant_id, {})
        if adapter_id not in tenant_adapters:
            raise KeyError(f"Adapter '{adapter_id}' not found for tenant '{tenant_id}'")
        return tenant_adapters[adapter_id]

    def validate(
        self,
        tenant_id: str,
        adapter_id: str,
        verification_method: str,
    ) -> AdapterRegistration:
        registration = self.get(tenant_id, adapter_id)
        if registration.lifecycle is AdapterLifecycle.DISABLED:
            raise ValueError(f"Adapter '{adapter_id}' is disabled")

        now = datetime.now(timezone.utc)
        for capability, declaration in registration.capabilities.items():
            if declaration.verification is VerificationState.VERIFIED:
                registration.capabilities[capability] = CapabilityDeclaration(
                    capability=capability,
                    verification=VerificationState.VERIFIED,
                    verification_method=verification_method,
                    verified_at=now,
                )
        registration.validated_at = now
        registration.lifecycle = AdapterLifecycle.VALIDATED
        return registration

    def activate(
        self,
        tenant_id: str,
        adapter_id: str,
        environment: str | None = None,
        artifact_hash: str | None = None,
        approval_store: Any | None = None,
        approval_id: str | None = None,
        contract_validation_passed: bool = False,
    ) -> AdapterRegistration:
        with self._lock:
            registration = self.get(tenant_id, adapter_id)
            with registration._lock:
                return self._activate(tenant_id, adapter_id, environment, artifact_hash, approval_store, approval_id, contract_validation_passed)

    def _activate(self, tenant_id: str, adapter_id: str, environment: str | None,
                  artifact_hash: str | None, approval_store: Any | None,
                  approval_id: str | None, contract_validation_passed: bool) -> AdapterRegistration:
        registration = self.get(tenant_id, adapter_id)
        if registration.lifecycle not in (AdapterLifecycle.REGISTERED, AdapterLifecycle.VALIDATED):
            raise ValueError(f"Adapter '{adapter_id}' cannot be activated from {registration.lifecycle.value}")
        if approval_store is not None:
            if not isinstance(approval_store, SQLiteApprovalStore) or approval_store.database == ":memory:":
                raise PermissionError("Persistent SQLite approval is required")
            if approval_id is None:
                raise PermissionError("Approval ID is required")
            if environment is None:
                raise PermissionError("Approval environment is required")
            if os.environ.get("NB_MOCK_MODE", "").lower() != "true":
                raise PermissionError("Adapter activation requires explicit development mock mode")
            if environment != "offline":
                raise PermissionError("Production adapter activation is not enabled")
            from .http_adapter import DeclarativeHTTPAdapter
            from .contract_validation import FixtureTransport

            connector = registration.connector
            if not isinstance(connector, DeclarativeHTTPAdapter) or type(connector) is not DeclarativeHTTPAdapter:
                raise PermissionError("Unsupported adapter artifact")
            transport = connector.transport
            if type(transport) is not FixtureTransport:
                raise PermissionError("Only offline fixture transports can be activated")
            if (connector.config.tenant_id != tenant_id
                    or connector.config.adapter_id != adapter_id):
                raise PermissionError("Adapter artifact identity mismatch")
            canonical, calculated_hash = approval_store.canonical_artifact(
                connector.config, registration.adapter_version,
            )
            capabilities = [capability.value for capability in registration.capabilities]
            previous = registration.lifecycle
            try:
                def transition() -> None:
                    current, _ = approval_store.canonical_artifact(
                        connector.config, registration.adapter_version,
                    )
                    if (registration.connector is not connector or connector.transport is not transport
                            or current != canonical):
                        raise PermissionError("Adapter artifact changed during activation")
                    registration.lifecycle = AdapterLifecycle.ACTIVE

                record = approval_store.activate(
                    approval_id,
                    tenant_id=tenant_id,
                    environment=environment,
                    artifact_hash=calculated_hash,
                    contract_validation_passed=contract_validation_passed,
                    approved_capabilities=capabilities,
                    adapter_id=adapter_id,
                    adapter_version=registration.adapter_version,
                    on_activate=transition,
                )
                registration._approval_store = approval_store
                registration._approval_id = approval_id
                registration._approval_hash = calculated_hash
                registration._approval_environment = environment
                registration._approval_fingerprint = approval_store.approval_fingerprint(record)
            except BaseException:
                registration.lifecycle = previous
                raise
        else:
            raise PermissionError("Persistent approval is required")
        return registration

    def disable(self, tenant_id: str, adapter_id: str) -> AdapterRegistration:
        with self._lock:
            registration = self.get(tenant_id, adapter_id)
            with registration._lock:
                registration.lifecycle = AdapterLifecycle.DISABLED
            return registration

    def find(
        self,
        tenant_id: str,
        capability: Capability,
        include_declared: bool = False,
    ) -> AdapterRegistration | None:
        with self._lock:
            return self._find(tenant_id, capability, include_declared)

    def _find(self, tenant_id: str, capability: Capability, include_declared: bool) -> AdapterRegistration | None:
        matches: list[AdapterRegistration] = []
        for registration in self._registrations.get(tenant_id, {}).values():
            if registration.lifecycle is not AdapterLifecycle.ACTIVE:
                continue
            declaration = registration.capabilities.get(capability)
            if declaration is None:
                continue
            if declaration.verification is VerificationState.VERIFIED:
                matches.append(registration)
            elif include_declared and declaration.verification is VerificationState.DECLARED:
                matches.append(registration)

        if not matches:
            return None
        return sorted(matches, key=lambda item: item.adapter_id)[0]

    def resolve(
        self,
        tenant_id: str,
        capability: Capability,
        include_declared: bool = False,
    ) -> CapabilityResolution:
        adapter = self.find(tenant_id, capability, include_declared=include_declared)
        if adapter is None:
            return CapabilityResolution(
                capability=capability,
                status="unsupported",
                adapter=None,
            )
        return CapabilityResolution(
            capability=capability,
            status="available",
            adapter=adapter,
        )

    def list_for_tenant(self, tenant_id: str) -> list[AdapterRegistration]:
        return list(self._registrations.get(tenant_id, {}).values())
