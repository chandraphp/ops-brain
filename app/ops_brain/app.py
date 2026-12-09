from __future__ import annotations

from typing import Any, Dict, List

from bedrock_core import LifecycleApp

from .config import AppConfig, load_config
from .connectors.splunk import SplunkConnector
from .evaluation import CORPUS, EvaluationCase, EvaluationHarness
from .intelligence import OperationalIntelligencePipeline
from .investigation import IncidentReport, RCAAgent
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
        self._agent = self._bedrock.agent(
            provider=llm.provider,
            **({"model": llm.model} if llm.model else {}),
        )

        self._retriever  = SplunkRetriever()
        self._citations  = CitationEngine()
        self._rca        = RCAAgent(self._retriever, self._agent)
        self._pipeline   = OperationalIntelligencePipeline(self._rca, self._retriever)
        self._evaluator  = EvaluationHarness()

    async def startup(self) -> None:
        await self._bedrock.startup()
        events = self.splunk.search("level=ERROR", earliest="-1h")
        self._retriever.index_events(events)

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

    def ask(self, question: str, top_k: int = 5) -> CitedResponse:
        """Sprint 2: RAG-backed Q&A."""
        docs   = self._retriever.retrieve(question, top_k=top_k)
        prompt = self._citations.build_prompt(question, docs)
        result = self._agent.ask(prompt)
        return self._citations.parse_response(result.output, docs)

    def investigate(self, question: str, top_k: int = 8) -> IncidentReport:
        """Sprint 3: structured RCA from a user question."""
        return self._rca.investigate(question, top_k=top_k)

    def scan(self, raw_events: List[Dict[str, Any]], source: str = "splunk") -> List[IncidentReport]:
        """Sprint 4: automatic investigation from raw events — no user question.

        Logs → Normalize → Detect → Correlate → Investigate → [IncidentReport]
        """
        return self._pipeline.process(raw_events, source=source)

    def scan_splunk(self, service: str | None = None, earliest: str = "-15m") -> List[Dict[str, Any]]:
        """Fetch bounded live events using a server-controlled SPL template."""
        if service:
            safe_service = service.replace("\\", "\\\\").replace('"', '\\"')
            query = f'service="{safe_service}"'
        else:
            query = "*"
        return self.splunk.search(query, earliest=earliest, latest="now")

    def index_runbook(self, name: str, text: str) -> None:
        self._retriever.index_runbook(name, text)

    def evaluate(self, cases: List[EvaluationCase] | None = None) -> str:
        """Run the evaluation harness against the corpus or a custom case list."""
        cases = cases or CORPUS
        reports = [self.investigate(c.query) for c in cases]
        results = self._evaluator.run_all(cases, reports)
        return self._evaluator.summary(results)
