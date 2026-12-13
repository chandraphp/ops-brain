from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional

from bedrock_core import Document

from ..observability import CostAccounting, PipelineTracer, TokenUsage
from ..prompts import (
    PromptRegistry,
    SkillRegistry,
    get_registry,
    get_skill_registry,
)
from ..rag import CitationEngine, SplunkRetriever
from .confidence import ConfidenceScorer
from .models import Evidence, IncidentReport, ServiceImpact, Severity
from .recommender import RecommendationEngine
from .timeline import TimelineBuilder

_SERVICE_PATTERNS = [
    (re.compile(r"checkout|cart|order",   re.I), "checkout-service"),
    (re.compile(r"payment|pay",           re.I), "payment-service"),
    (re.compile(r"auth|login|session",    re.I), "auth-service"),
    (re.compile(r"cache|redis",           re.I), "cache-layer"),
    (re.compile(r"cdn|edge|akamai",       re.I), "cdn-edge"),
    (re.compile(r"db|database|postgres",  re.I), "database"),
    (re.compile(r"kafka|queue|broker",    re.I), "message-broker"),
]


class RCAAgent:
    """Sprint 6: wired with PipelineTracer, CostAccounting, and PromptRegistry."""

    def __init__(
        self,
        retriever: SplunkRetriever,
        agent: Any,
        tracer:   Optional[PipelineTracer]   = None,
        ledger:   Optional[CostAccounting]   = None,
        registry: Optional[PromptRegistry]   = None,
        skill_registry: Optional[SkillRegistry] = None,
    ):
        self._retriever   = retriever
        self._agent       = agent
        self._timeline    = TimelineBuilder()
        self._confidence  = ConfidenceScorer()
        self._recommender = RecommendationEngine()
        self._citations   = CitationEngine()
        self._tracer      = tracer   or PipelineTracer()
        self._ledger      = ledger   or CostAccounting()
        self._registry    = registry or get_registry()
        self._skill_registry = skill_registry or get_skill_registry()

    def investigate(
        self,
        question: str,
        top_k: int = 8,
        execution_context: Any | None = None,
    ) -> IncidentReport:
        skill = self._skill_registry.get("rca_hypothesis", "latest")
        m = self._tracer.new_investigation(question)
        m.prompt_version = skill.full_id
        start_total = time.perf_counter()

        # Stage 1: retrieve
        with self._tracer.stage(m, "retrieval") as sm:
            docs = self._retriever.retrieve(question, top_k=top_k)
            sm.tokens_in = sum(len(d.content.split()) for d in docs)
            m.retrieval_hits = len(docs)

        # Stage 2: timeline
        with self._tracer.stage(m, "timeline"):
            timeline_events = self._timeline.build(docs)
            timeline_text   = self._timeline.format(timeline_events)

        # Stage 3: confidence
        with self._tracer.stage(m, "confidence"):
            confidence = self._confidence.score(docs)

        # Stage 4: LLM
        evidence_block = self._citations.build_prompt(question, docs)
        prompt_text = skill.render(
            timeline=timeline_text,
            evidence=evidence_block,
            question=question,
        )
        with self._tracer.stage(m, "llm", tokens_in=len(prompt_text.split())) as sm:
            ask_kwargs = {"execution_context": execution_context} if execution_context is not None else {}
            result = self._agent.ask(prompt_text, **ask_kwargs)
            raw      = result.output
            cost_info = result.cost()
            usage    = result.metrics().get("tokens", {})
            sm.tokens_out = usage.get("completion_tokens", len(raw.split()))
            m.model_id = getattr(self._agent, "_runtime", None) and "mock" or "mock"

        # Stage 5: parse
        with self._tracer.stage(m, "parse"):
            parsed = self._parse_llm_output(raw, docs)

        # Stage 6: recommendations
        with self._tracer.stage(m, "recommendations"):
            recs = self._recommender.generate(docs)

        # Finalise metrics
        m.total_latency_ms  = (time.perf_counter() - start_total) * 1000
        m.citation_count    = len(docs)
        m.confidence        = float(confidence)
        m.estimated_cost_usd = cost_info.get("usd", 0.0)
        m.tokens_in         = sum(s.tokens_in  for s in m.stages)
        m.tokens_out        = sum(s.tokens_out for s in m.stages)
        m.total_tokens      = m.tokens_in + m.tokens_out

        self._tracer.finish(m)
        self._ledger.record(TokenUsage(
            model=m.model_id,
            tokens_in=m.tokens_in,
            tokens_out=m.tokens_out,
        ))

        return IncidentReport(
            incident_summary=parsed["incident_summary"],
            root_cause=parsed["root_cause"],
            confidence=confidence,
            timeline=timeline_events,
            affected_services=self._extract_services(docs, parsed.get("affected_services", [])),
            supporting_evidence=[
                Evidence(content=d.content, source=d.source, score=d.score,
                         timestamp=d.metadata.get("_time"))
                for d in docs
            ],
            recommended_actions=recs,
            unknowns=parsed.get("unknowns", []),
            query=question,
        )

    def _parse_llm_output(self, raw: str, docs: List[Document]) -> Dict[str, Any]:
        import json
        cleaned = re.sub(r"```(?:json)?|```", "", raw).strip()
        try:
            return json.loads(cleaned)
        except (json.JSONDecodeError, ValueError):
            return {
                "incident_summary": "Investigation summary unavailable",
                "root_cause": "Unknown: LLM did not return valid JSON",
                "affected_services": [],
                "unknowns": ["Root cause is unknown because the LLM did not return valid JSON"],
            }

    @staticmethod
    def _extract_services(docs: List[Document], llm_services: List[str]) -> List[ServiceImpact]:
        seen: Dict[str, ServiceImpact] = {}
        for svc in llm_services:
            if svc not in seen:
                seen[svc] = ServiceImpact(service=svc, impact="Identified by LLM", severity=Severity.UNKNOWN)
        for doc in docs:
            text = doc.content + " " + doc.metadata.get("message", "")
            for pattern, svc_name in _SERVICE_PATTERNS:
                if pattern.search(text) and svc_name not in seen:
                    level    = doc.metadata.get("level", "INFO")
                    severity = (Severity.CRITICAL if level == "ERROR"
                                else Severity.MEDIUM if level == "WARN" else Severity.LOW)
                    seen[svc_name] = ServiceImpact(
                        service=svc_name,
                        impact=doc.metadata.get("message", doc.content[:80]),
                        severity=severity,
                        first_seen=doc.metadata.get("_time"),
                    )
        return list(seen.values())

    def observability_summary(self) -> dict:
        return {**self._tracer.summary(), **self._ledger.report()}
