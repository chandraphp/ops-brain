from __future__ import annotations

import pytest


class MockLogConnector:
    name = "mock-log-a"
    adapter_version = "v1"

    def capabilities(self):
        return ["log.search"]

    async def start(self):
        pass

    async def stop(self):
        pass

    def health(self):
        return {"status": "ok", "connector": self.name}

    def execute(self, operation, **kwargs):
        if operation == "log.search":
            return [{"message": "sample", "timestamp": "2026-12-13T10:00:00Z"}]
        raise ValueError(operation)


def test_register_match_activate_and_execute_tenant_scoped_adapter(activate_test_adapter, make_test_adapter):
    from ops_brain.integration import (
        AdapterLifecycle,
        AdapterRegistry,
        Capability,
        VerificationState,
    )

    registry = AdapterRegistry()
    registry.register(
        tenant_id="tenant-a",
        adapter_id="tenant-a-logs",
        connector=make_test_adapter("tenant-a", "tenant-a-logs"),
        capabilities={
            Capability.LOG_SEARCH: VerificationState.VERIFIED,
        },
    )
    registration = registry.validate("tenant-a", "tenant-a-logs", "recorded-contract")
    assert registration.lifecycle is AdapterLifecycle.VALIDATED
    activate_test_adapter(registry, "tenant-a", "tenant-a-logs")

    match = registry.find("tenant-a", Capability.LOG_SEARCH)
    assert match is not None
    assert match.adapter_id == "tenant-a-logs"
    assert match.execute("log.search")[0].message == "sample"


def test_adapter_registry_denies_cross_tenant_access():
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState

    registry = AdapterRegistry()
    registry.register(
        tenant_id="tenant-a",
        adapter_id="tenant-a-logs",
        connector=MockLogConnector(),
        capabilities={Capability.LOG_SEARCH: VerificationState.VERIFIED},
    )

    assert registry.find("tenant-b", Capability.LOG_SEARCH) is None
    with pytest.raises(KeyError, match="tenant-b"):
        registry.get("tenant-b", "tenant-a-logs")


def test_duplicate_registration_is_rejected():
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState

    registry = AdapterRegistry()
    args = dict(
        tenant_id="tenant-a",
        adapter_id="logs",
        connector=MockLogConnector(),
        capabilities={Capability.LOG_SEARCH: VerificationState.VERIFIED},
    )
    registry.register(**args)

    with pytest.raises(ValueError, match="already registered"):
        registry.register(**args)


def test_duplicate_supported_capability_is_deterministic(activate_test_adapter, make_test_adapter):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState

    registry = AdapterRegistry()
    registry.register("tenant-a", "logs-a", make_test_adapter("tenant-a", "logs-a"), {
        Capability.LOG_SEARCH: VerificationState.VERIFIED,
    })
    registry.register("tenant-a", "logs-b", make_test_adapter("tenant-a", "logs-b"), {
        Capability.LOG_SEARCH: VerificationState.VERIFIED,
    })
    activate_test_adapter(registry, "tenant-a", "logs-a")
    activate_test_adapter(registry, "tenant-a", "logs-b")

    match = registry.find("tenant-a", Capability.LOG_SEARCH)
    assert match is not None
    assert match.adapter_id == "logs-a"


def test_declared_and_verified_capability_matching(activate_test_adapter, make_test_adapter):
    from ops_brain.integration import AdapterRegistry, Capability, VerificationState

    registry = AdapterRegistry()
    registry.register("tenant-a", "declared", make_test_adapter("tenant-a", "declared"), {
        Capability.LOG_SEARCH: VerificationState.DECLARED,
    })
    activate_test_adapter(registry, "tenant-a", "declared")

    assert registry.find("tenant-a", Capability.LOG_SEARCH) is None
    assert registry.find(
        "tenant-a", Capability.LOG_SEARCH, include_declared=True
    ) is not None


def test_unsupported_capability_returns_explicit_result(activate_test_adapter, make_test_adapter):
    from ops_brain.integration import (
        AdapterRegistry,
        Capability,
        VerificationState,
    )

    registry = AdapterRegistry()
    registry.register("tenant-a", "logs", make_test_adapter("tenant-a", "logs"), {
        Capability.LOG_SEARCH: VerificationState.VERIFIED,
    })
    activate_test_adapter(registry, "tenant-a", "logs")

    resolution = registry.resolve("tenant-a", Capability.TRACE_LOOKUP)
    assert resolution.status == "unsupported"
    assert resolution.capability is Capability.TRACE_LOOKUP
    assert resolution.adapter is None


def test_disable_and_activation_lifecycle(activate_test_adapter, make_test_adapter):
    from ops_brain.integration import (
        AdapterLifecycle,
        AdapterRegistry,
        Capability,
        VerificationState,
    )

    registry = AdapterRegistry()
    registry.register("tenant-a", "logs", make_test_adapter("tenant-a", "logs"), {
        Capability.LOG_SEARCH: VerificationState.VERIFIED,
    })
    registry.validate("tenant-a", "logs", "unit-test")
    activate_test_adapter(registry, "tenant-a", "logs")
    assert registry.get("tenant-a", "logs").lifecycle is AdapterLifecycle.ACTIVE

    registry.disable("tenant-a", "logs")
    assert registry.get("tenant-a", "logs").lifecycle is AdapterLifecycle.DISABLED
    assert registry.find("tenant-a", Capability.LOG_SEARCH) is None


def test_working_mock_adapter_demonstration_for_two_tenants(activate_test_adapter, make_test_adapter):
    from ops_brain.integration import (
        AdapterRegistry,
        Capability,
        VerificationState,
    )

    registry = AdapterRegistry()
    registry.register("tenant-a", "logs-a", make_test_adapter("tenant-a", "logs-a"), {
        Capability.LOG_SEARCH: VerificationState.VERIFIED,
    })
    registry.register("tenant-b", "logs-b", make_test_adapter("tenant-b", "logs-b"), {
        Capability.LOG_SEARCH: VerificationState.VERIFIED,
    })
    registry.validate("tenant-a", "logs-a", "mock-contract")
    registry.validate("tenant-b", "logs-b", "mock-contract")
    activate_test_adapter(registry, "tenant-a", "logs-a")
    activate_test_adapter(registry, "tenant-b", "logs-b")

    tenant_a_match = registry.resolve("tenant-a", Capability.LOG_SEARCH)
    tenant_b_match = registry.resolve("tenant-b", Capability.LOG_SEARCH)
    assert tenant_a_match.status == "available"
    assert tenant_a_match.adapter.adapter_id == "logs-a"
    assert tenant_b_match.status == "available"
    assert tenant_b_match.adapter.adapter_id == "logs-b"

    tenant_a_logs = tenant_a_match.adapter.execute("log.search", service="checkout")
    assert tenant_a_logs[0].service == "checkout"
    assert registry.resolve("tenant-a", Capability.TRACE_LOOKUP).status == "unsupported"


def test_existing_scan_behavior_remains_available(monkeypatch):
    import asyncio
    from ops_brain.app import OpsApp

    monkeypatch.setenv("NB_MOCK_MODE", "true")
    monkeypatch.setenv("BEDROCK_PROVIDER", "mock")

    async def run():
        async with OpsApp() as app:
            return app.scan([
                {
                    "_time": "2026-12-13T10:00:00Z",
                    "host": "checkout-01",
                    "source": "app",
                    "level": "ERROR",
                    "status": "503",
                    "message": "Payment timeout",
                }
            ])

    reports = asyncio.run(run())
    assert isinstance(reports, list)
