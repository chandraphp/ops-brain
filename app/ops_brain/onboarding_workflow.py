from __future__ import annotations

import time
from typing import Any, Dict, Mapping

from bedrock_core import ExecutionContext

from .integration import (
    AdapterContractValidator,
    AdapterGenerationPlanner,
    AdapterRegistry,
    Capability,
    IntegrationFactory,
)
from .integration.contract_validation import FixtureTransport
from .investigation.evidence import EvidenceRCAService


class CustomerOnboardingWorkflow:
    """One offline onboarding-to-RCA workflow using existing integration components."""

    def __init__(
        self,
        app: Any,
        registry: AdapterRegistry | None = None,
    ):
        self.app = app
        self.registry = registry or AdapterRegistry()

    def run(
        self,
        tenant_id: str,
        spec: Mapping[str, Any],
        fixture: Mapping[str, Any] | str,
        investigation_question: str,
        execution_context: ExecutionContext,
    ) -> Dict[str, Any]:
        if execution_context.tenant_id != tenant_id:
            raise PermissionError("Execution context tenant mismatch")

        started = time.perf_counter()
        planner = AdapterGenerationPlanner()
        proposal = planner.plan(spec)
        validator = AdapterContractValidator()
        validation_report = validator.validate(spec, proposal, fixture)

        offline_approval = (
            "approval_eligible"
            if validation_report.approval_eligible
            else "approval_required"
        )

        if proposal.strategy not in {"existing", "declarative"}:
            return {
                "tenant_id": tenant_id,
                "onboarding_duration_ms": (time.perf_counter() - started) * 1000,
                "strategy": proposal.strategy,
                "validation_report": validation_report,
                "verified_capabilities": validation_report.verified_capabilities,
                "failed_capabilities": validation_report.failed_capabilities,
                "offline_approval": "not_eligible",
                "report": None,
                "evidence_references": [],
                "usage": self._usage_summary(execution_context),
            }

        factory = IntegrationFactory(self.registry)
        registration, adapter = factory.onboard(
            proposal.proposal,
            transport=FixtureTransport(fixture),
        )

        for capability_name in validation_report.verified_capabilities:
            try:
                capability = Capability(capability_name)
            except ValueError:
                continue
            registration.verify_capability(capability, "recorded-fixture")

        registry_evidence = []
        evidence = adapter.execute("log.search", service="checkout", execution_context=execution_context)
        registry_evidence.extend(evidence)

        collected = []
        for record in evidence:
            if record.tenant_id != tenant_id:
                continue
            collected.append(record)

        report = EvidenceRCAService(self.app._agent).investigate(
            investigation_question,
            collected,
        )

        report.tenant_id = tenant_id
        report.investigation_id = execution_context.operation_id
        evidence_refs = [
            evidence_record.source
            for evidence_record in report.supporting_evidence
        ]

        return {
            "tenant_id": tenant_id,
            "onboarding_duration_ms": (time.perf_counter() - started) * 1000,
            "strategy": proposal.strategy,
            "validation_report": validation_report,
            "verified_capabilities": validation_report.verified_capabilities,
            "failed_capabilities": validation_report.failed_capabilities,
            "offline_approval": offline_approval,
            "report": report,
            "evidence_references": evidence_refs,
            "usage": self._usage_summary(execution_context),
        }

    @staticmethod
    def _usage_summary(execution_context: ExecutionContext) -> Dict[str, Any]:
        remaining = execution_context.remaining
        return {
            "tenant_id": execution_context.tenant_id,
            "investigation_id": execution_context.operation_id,
            "model_calls_remaining": remaining.model_calls,
            "tool_calls_remaining": remaining.tool_calls,
            "input_tokens_remaining": remaining.input_tokens,
            "output_tokens_remaining": remaining.output_tokens,
            "estimated_cost_remaining": remaining.estimated_cost_usd,
            "unknown_cost_components": [],
        }
