from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .http_adapter import DeclarativeHTTPAdapter
from .onboarding import OnboardingConfig, OnboardingValidationError


@dataclass(frozen=True)
class ContractValidationReport:
    tenant_id: str
    adapter_id: str
    status: str
    verified_capabilities: list[str]
    failed_capabilities: list[str]
    approval_eligible: bool
    issues: list[str]
    live_network_used: bool = False


class FixtureTransport:
    def __init__(self, fixture: Mapping[str, Any] | Any):
        self.fixture = fixture
        self.responses = list(fixture) if isinstance(fixture, list) else None
        self.requests: list[dict[str, Any]] = []

    def request(self, **kwargs: Any) -> Mapping[str, Any]:
        self.requests.append(dict(kwargs))
        if self.responses is not None:
            if not self.responses:
                raise RuntimeError("unexpected request")
            fixture = self.responses.pop(0)
        else:
            fixture = self.fixture
        if isinstance(fixture, BaseException):
            raise fixture
        if isinstance(fixture, str):
            return {"status": 200, "headers": {}, "body": fixture}
        if not isinstance(fixture, dict):
            raise ValueError("Recorded fixture must be a JSON object")
        return fixture


class AdapterContractValidator:
    """Run a generated configuration against recorded fixtures only."""

    def validate(
        self,
        spec: Mapping[str, Any],
        proposal: Any,
        fixture: Mapping[str, Any] | str,
    ) -> ContractValidationReport:
        tenant_id = str(spec.get("tenant_id", "unknown"))
        adapter_id = str(spec.get("adapter_id", "generated-adapter"))
        requested = list(spec.get("required_capabilities", ["log.search"]))

        if proposal.strategy not in {"existing", "declarative"}:
            return ContractValidationReport(
                tenant_id=tenant_id,
                adapter_id=adapter_id,
                status="rejected",
                verified_capabilities=[],
                failed_capabilities=requested,
                approval_eligible=False,
                issues=["Generated proposal is not declaratively executable"],
            )

        if isinstance(fixture, str):
            return ContractValidationReport(
                tenant_id=tenant_id,
                adapter_id=adapter_id,
                status="rejected",
                verified_capabilities=[],
                failed_capabilities=requested,
                approval_eligible=False,
                issues=["Malformed recorded fixture"],
            )

        if not isinstance(fixture, dict):
            return ContractValidationReport(
                tenant_id=tenant_id,
                adapter_id=adapter_id,
                status="rejected",
                verified_capabilities=[],
                failed_capabilities=requested,
                approval_eligible=False,
                issues=["Malformed recorded fixture: expected JSON object"],
            )

        body = fixture.get("body")
        if not isinstance(body, dict):
            return ContractValidationReport(
                tenant_id=tenant_id,
                adapter_id=adapter_id,
                status="rejected",
                verified_capabilities=[],
                failed_capabilities=requested,
                approval_eligible=False,
                issues=["Malformed recorded fixture: missing JSON body"],
            )

        config_data = proposal.proposal
        try:
            config = OnboardingConfig.from_dict(config_data)
        except (OnboardingValidationError, ValueError) as exc:
            return ContractValidationReport(
                tenant_id=tenant_id,
                adapter_id=adapter_id,
                status="rejected",
                verified_capabilities=[],
                failed_capabilities=requested,
                approval_eligible=False,
                issues=[f"Invalid generated configuration: {exc}"],
            )

        transport = FixtureTransport(fixture)
        adapter = DeclarativeHTTPAdapter(config, secret_resolver=lambda ref: "fixture-token", transport=transport)
        try:
            records = adapter.execute("log.search", service="checkout")
        except Exception as exc:
            return ContractValidationReport(
                tenant_id=tenant_id,
                adapter_id=adapter_id,
                status="rejected",
                verified_capabilities=[],
                failed_capabilities=requested,
                approval_eligible=False,
                issues=[f"Fixture execution failed: {exc}"],
            )

        if not records:
            return ContractValidationReport(
                tenant_id=tenant_id,
                adapter_id=adapter_id,
                status="rejected",
                verified_capabilities=[],
                failed_capabilities=requested,
                approval_eligible=False,
                issues=["Fixture records_path produced no canonical evidence"],
            )

        verified: list[str] = []
        failed: list[str] = []
        issues: list[str] = []

        if all(
            record.tenant_id == tenant_id
            and record.source_id
            and record.message
            for record in records
        ):
            verified.append("log.search")
        else:
            failed.append("log.search")
            issues.append("Log search evidence lacks tenant or source provenance")

        if "log.time_filter" in requested:
            if all(record.observed_at is not None for record in records):
                verified.append("log.time_filter")
            else:
                failed.append("log.time_filter")
                issues.append("Timestamp mapping did not produce normalized timestamps")

        if "trace.lookup" in requested:
            if all(record.trace_id for record in records):
                verified.append("trace.lookup")
            else:
                failed.append("trace.lookup")
                issues.append("Trace ID mapping was missing or unsupported")

        for capability in requested:
            if capability not in verified and capability not in failed:
                failed.append(capability)
                issues.append(f"No contract validation exists for {capability}")

        status = "validated"
        if failed:
            status = "partially_validated" if verified else "rejected"

        return ContractValidationReport(
            tenant_id=tenant_id,
            adapter_id=adapter_id,
            status=status,
            verified_capabilities=verified,
            failed_capabilities=failed,
            approval_eligible=status == "validated",
            issues=issues,
        )
