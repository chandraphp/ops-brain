from __future__ import annotations

import os
import uuid
from typing import Any, Iterable, Mapping

from bedrock_core import ExecutionBudget, ExecutionContext

from .evidence import EvidenceValidationResult


class InvestigationOrchestrator:
    """Single investigation execution boundary for tenant, evidence, and budgets."""

    def __init__(
        self,
        tenant_id: str,
        execution_context: ExecutionContext,
        investigation_id: str,
    ):
        self.tenant_id = tenant_id
        self.investigation_id = investigation_id
        self.execution_context = execution_context

    @classmethod
    def create(
        cls,
        tenant_id: str,
        execution_context: ExecutionContext | None = None,
        budget: ExecutionBudget | None = None,
        investigation_id: str | None = None,
    ) -> "InvestigationOrchestrator":
        mock_mode = os.environ.get("NB_MOCK_MODE", "true").lower() == "true"
        if execution_context is None:
            if not mock_mode:
                raise PermissionError("An execution context is required in production mode")
            execution_context = ExecutionContext(
                tenant_id=tenant_id,
                operation_id=investigation_id or str(uuid.uuid4()),
                budget=budget or ExecutionBudget(),
            )

        if execution_context.tenant_id != tenant_id:
            raise ValueError("Execution context tenant does not match investigation tenant")

        return cls(
            tenant_id=tenant_id,
            execution_context=execution_context,
            investigation_id=investigation_id or execution_context.operation_id,
        )

    def reserve_adapter(self):
        return self.execution_context.ledger.reserve(
            self.tenant_id,
            self.investigation_id,
            tool_calls=1,
        )

    def reserve_model(self):
        return self.execution_context.reserve_model_call()

    def cancel(self, reservation_id: str) -> None:
        self.execution_context.cancel(reservation_id)

    def validate_evidence_references(
        self,
        tenant_id: str,
        evidence: Iterable[Mapping[str, Any]],
        report_sources: Iterable[str],
    ) -> EvidenceValidationResult:
        if tenant_id != self.tenant_id:
            return EvidenceValidationResult(
                status="invalid",
                unknowns=["Cross-tenant investigation context"],
            )

        valid_sources = {
            str(item.get("source"))
            for item in evidence
            if item.get("tenant_id", tenant_id) == tenant_id
        }
        unknowns = []
        for source in report_sources:
            if source not in valid_sources:
                unknowns.append(f"Unverified or cross-tenant evidence reference: {source}")
        if unknowns:
            return EvidenceValidationResult(status="invalid", unknowns=unknowns)
        return EvidenceValidationResult(status="valid")

    def investigate_without_model(
        self,
        collected_evidence: Iterable[Mapping[str, Any]],
        deterministic_findings: Iterable[str],
    ) -> dict[str, Any]:
        evidence = list(collected_evidence)
        findings = list(deterministic_findings)
        remaining = self.execution_context.remaining
        budget_status = (
            "budget_exhausted"
            if remaining.model_calls <= 0
            or remaining.tool_calls <= 0
            or remaining.input_tokens <= 0
            or remaining.output_tokens <= 0
            else "within_budget"
        )
        return {
            "tenant_id": self.tenant_id,
            "investigation_id": self.investigation_id,
            "execution_status": "complete" if budget_status == "within_budget" else "partial",
            "budget_status": budget_status,
            "confirmed_observations": findings,
            "possible_hypotheses": [],
            "missing_evidence": (
                ["Model investigation unavailable: model-call budget exhausted"]
                if budget_status == "budget_exhausted"
                else ["No additional evidence requested"]
            ),
            "evidence": list(evidence),
            "unknown_cost_components": ["model_cost"] if budget_status == "budget_exhausted" else [],
        }
