from __future__ import annotations

from typing import Any, Dict, List, Mapping

from bedrock_core import LifecycleApp

from .config import AppConfig, load_config
from .connectors.splunk import SplunkConnector
from .evaluation import CORPUS, EvaluationCase, EvaluationHarness
from .intelligence import OperationalIntelligencePipeline
from .investigation import IncidentReport, RCAAgent
from .integration import AdapterRegistry, Capability
from .investigation.evidence import EvidenceCollector, EvidenceCollectionResult
from .investigation.orchestrator import InvestigationOrchestrator
from .onboarding_workflow import CustomerOnboardingWorkflow
from .rag import CitationEngine, CitedResponse, SplunkRetriever


class OpsApp:
    """Root application — Sprint 4.

    Three entry points:
      ask(question)        → CitedResponse    (RAG Q&A)
      investigate(question)→ IncidentReport   (structured RCA)
      scan(events)         → [IncidentReport] (automatic — no user question)

    RCAAgent is shared between investigate() and scan().
    """

    def __init__(self, config: AppConfig | None = None):
        self.config = config or load_config()

        self._bedrock = LifecycleApp()
        self.splunk   = SplunkConnector(self.config.splunk)
        self._bedrock.register_connector(self.splunk)

        llm = self.config.llm
        provider_kwargs = {"timeout": llm.timeout} if llm.provider == "ollama" else {}
        self._agent = self._bedrock.agent(
            provider=llm.provider,
            **provider_kwargs,
            **({"model": llm.model} if llm.model else {}),
        )

        self.integration_registry = AdapterRegistry()
        self.evidence_collector = EvidenceCollector(self.integration_registry)
        self._retriever  = SplunkRetriever()
        self._citations  = CitationEngine()
        self._rca        = RCAAgent(self._retriever, self._agent)
        self._pipeline   = OperationalIntelligencePipeline(self._rca, self._retriever)
        self._evaluator  = EvaluationHarness()

    async def startup(self) -> None:
        await self._bedrock.startup()

    async def shutdown(self) -> None:
        await self._bedrock.shutdown()

    async def __aenter__(self) -> "OpsApp":
        await self.startup()
        return self

    async def __aexit__(self, *_) -> None:
        await self.shutdown()

    def health(self) -> dict:
        return {
            **self._bedrock.connector_health(),
            "indexed_documents": self._retriever.document_count,
        }

    # ── Entry points ────────────────────────────────────────────────────

    def _require_execution_context(
        self,
        tenant_id: str,
        execution_context: Any | None,
    ) -> Any:
        mock_mode = self.config.llm.provider == "mock" or __import__("os").environ.get("NB_MOCK_MODE", "true").lower() == "true"
        if execution_context is None:
            if not mock_mode:
                raise PermissionError("A trusted execution context is required")
            return self.create_investigation(tenant_id).execution_context
        if getattr(execution_context, "tenant_id", None) != tenant_id:
            raise PermissionError("Execution context tenant mismatch")
        return execution_context

    def ask(
        self,
        question: str,
        top_k: int = 5,
        tenant_id: str | None = None,
        execution_context: Any | None = None,
    ) -> CitedResponse:
        """Sprint 2: RAG-backed Q&A."""
        context = self._require_execution_context(tenant_id or "local", execution_context)
        docs   = self._retriever.retrieve(question, top_k=top_k)
        prompt = self._citations.build_prompt(question, docs)
        result = self._agent.ask(prompt, execution_context=context)
        return self._citations.parse_response(result.output, docs)

    def investigate(
        self,
        question: str,
        top_k: int = 8,
        tenant_id: str | None = None,
        execution_context: Any | None = None,
    ) -> IncidentReport:
        """Sprint 3: structured RCA from a user question."""
        context = self._require_execution_context(tenant_id or "local", execution_context)
        return self._rca.investigate(question, top_k=top_k, execution_context=context)

    def scan(
        self,
        raw_events: List[Dict[str, Any]],
        source: str = "splunk",
        tenant_id: str | None = None,
        execution_context: Any | None = None,
    ) -> List[IncidentReport]:
        """Sprint 4: automatic investigation from raw events — no user question.

        Logs → Normalize → Detect → Correlate → Investigate → [IncidentReport]
        """
        context = self._require_execution_context(tenant_id or "local", execution_context)
        return self._pipeline.process(
            raw_events,
            source=source,
            tenant_id=tenant_id or "local",
            execution_context=context,
        )

    def customer_onboarding_workflow(
        self,
        tenant_id: str,
        spec: Mapping[str, Any],
        fixture: Mapping[str, Any] | str,
        investigation_question: str,
        execution_context: Any,
    ) -> Dict[str, Any]:
        return CustomerOnboardingWorkflow(self).run(
            tenant_id=tenant_id,
            spec=spec,
            fixture=fixture,
            investigation_question=investigation_question,
            execution_context=execution_context,
        )

    def create_investigation(
        self,
        tenant_id: str,
        execution_context: Any | None = None,
        budget: Any | None = None,
    ) -> InvestigationOrchestrator:
        """Create the mandatory investigation boundary for a tenant."""
        return InvestigationOrchestrator.create(
            tenant_id,
            execution_context=execution_context,
            budget=budget,
        )

    def collect_evidence(
        self,
        tenant_id: str,
        required_capabilities: List[Capability],
        query: Dict[str, Any] | None = None,
        execution_context: Any | None = None,
    ) -> EvidenceCollectionResult:
        """Collect canonical evidence through capability-selected tenant adapters."""
        return self.evidence_collector.collect(
            tenant_id=tenant_id,
            required_capabilities=required_capabilities,
            query=query or {},
            execution_context=execution_context,
        )

    def scan_splunk(
        self,
        service: str | None = None,
        earliest: str = "-15m",
        tenant_id: str | None = None,
        execution_context: Any | None = None,
    ) -> List[Dict[str, Any]]:
        """Fetch bounded live events using a server-controlled SPL template."""
        context = self._require_execution_context(tenant_id or "local", execution_context)
        reservation = context.ledger.reserve(
            tenant_id or "local",
            context.operation_id,
            tool_calls=1,
        )
        if not reservation.reserved:
            raise RuntimeError(reservation.exhaustion_reason or "adapter_budget_exhausted")
        try:
            if service:
                safe_service = service.replace("\\", "\\\\").replace('"', '\\"')
                query = f'service="{safe_service}"'
            else:
                query = "*"
            result = self.splunk.search(query, earliest=earliest, latest="now")
            context.settle(reservation.reservation_id, actual_input_tokens=0, actual_output_tokens=0, actual_cost=None)
            return result
        except BaseException:
            context.fail(reservation.reservation_id)
            raise

    def index_runbook(self, name: str, text: str) -> None:
        self._retriever.index_runbook(name, text)

    def evaluate(self, cases: List[EvaluationCase] | None = None) -> str:
        """Run the evaluation harness against the corpus or a custom case list."""
        cases = cases or CORPUS
        reports = [self.investigate(c.query) for c in cases]
        results = self._evaluator.run_all(cases, reports)
        return self._evaluator.summary(results)
