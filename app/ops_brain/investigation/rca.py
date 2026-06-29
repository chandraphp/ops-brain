from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from bedrock_core import Document

from .confidence import ConfidenceScorer
from .models import (
    Evidence, IncidentReport, Recommendation, ServiceImpact, Severity, TimelineEvent
)
from .timeline import TimelineBuilder, _infer_severity, _extract_service


_ANALYSIS_PROMPT = """\
You are a senior SRE performing a root cause analysis. Respond ONLY with valid JSON.
Do NOT include markdown, code fences, or any text outside the JSON object.

## Retrieved Evidence
{evidence}

## Incident Question
{question}

Return a JSON object with exactly these keys:
{{
  "incident_summary": "one sentence describing what happened",
  "root_cause": "most likely root cause based on the evidence",
  "severity": "critical|high|medium|low|unknown",
  "affected_services": ["list of affected service names"],
  "recommended_actions": [
    {{"action": "step 1", "rationale": "why", "evidence_sources": ["source1"]}},
    {{"action": "step 2", "rationale": "why", "evidence_sources": ["source2"]}}
  ],
  "unknowns": ["things that cannot be determined from the evidence"]
}}

Base EVERY field on the evidence provided. If evidence is insufficient, say so in unknowns.
"""


class RCAWorkflow:
    """Deterministic RCA pipeline.

    Each stage has a single responsibility:

        User Question
              │
        Retriever          (caller provides retrieved docs)
              │
        Evidence Set
              │
        TimelineBuilder    → ordered TimelineEvent list
              │
        ConfidenceScorer   → float [0, 1]
              │
        LLM Analysis       → structured JSON (single call)
              │
        Report Assembly    → IncidentReport
    """

    def __init__(self, agent: Any):
        self._agent     = agent
        self._timeline  = TimelineBuilder()
        self._scorer    = ConfidenceScorer()

    def investigate(self, query: str, documents: List[Document]) -> IncidentReport:
        """Run the full RCA pipeline and return a structured IncidentReport."""

        # Stage 1 — build evidence objects
        evidence = self._build_evidence(documents)

        # Stage 2 — reconstruct timeline
        timeline = self._timeline.build(documents)

        # Stage 3 — compute confidence before LLM call (based on retrieval alone)
        confidence = self._scorer.score(documents, query)

        # Stage 4 — single structured LLM call
        llm_result = self._call_llm(query, documents)

        # Stage 5 — infer severity from evidence if LLM didn't produce a valid value
        severity = self._parse_severity(llm_result.get("severity", "unknown"), documents)

        # Stage 6 — assemble affected services from LLM output + evidence
        affected = self._build_service_impacts(
            llm_result.get("affected_services", []),
            documents,
        )

        # Stage 7 — build grounded recommendations
        recommendations = self._build_recommendations(
            llm_result.get("recommended_actions", []),
            documents,
        )

        return IncidentReport(
            incident_summary    = llm_result.get("incident_summary", "Unable to determine — insufficient evidence."),
            root_cause          = llm_result.get("root_cause", "Unknown — see unknowns list."),
            confidence          = confidence,
            severity            = severity,
            timeline            = timeline,
            affected_services   = affected,
            supporting_evidence = evidence,
            recommended_actions = recommendations,
            unknowns            = llm_result.get("unknowns", []),
            query               = query,
        )

    # ── Private stages ───────────────────────────────────────────────────

    @staticmethod
    def _build_evidence(documents: List[Document]) -> List[Evidence]:
        return [
            Evidence(
                source    = doc.source,
                content   = doc.content,
                score     = doc.score,
                timestamp = str(doc.metadata.get("_time", "")),
            )
            for doc in documents
        ]

    def _call_llm(self, query: str, documents: List[Document]) -> Dict[str, Any]:
        """Call LLM with structured prompt; parse JSON response robustly."""
        if not documents:
            evidence_block = "(no evidence retrieved)"
        else:
            parts = [f"[{i+1}] {doc.source}\n{doc.content}" for i, doc in enumerate(documents)]
            evidence_block = "\n\n".join(parts)

        prompt = _ANALYSIS_PROMPT.format(evidence=evidence_block, question=query)
        result = self._agent.ask(prompt)

        return self._parse_json(result.output)

    @staticmethod
    def _parse_json(raw: str) -> Dict[str, Any]:
        """Extract JSON from LLM output robustly — handles markdown fences."""
        # Strip markdown fences if present
        clean = re.sub(r"```(?:json)?", "", raw).strip()
        # Find the first { ... } block
        match = re.search(r"\{.*\}", clean, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        # Return a safe fallback so the pipeline never crashes on bad LLM output
        return {
            "incident_summary":    "LLM response could not be parsed.",
            "root_cause":          "Unknown — LLM returned malformed JSON.",
            "severity":            "unknown",
            "affected_services":   [],
            "recommended_actions": [],
            "unknowns":            ["LLM output was not valid JSON; evidence may be insufficient."],
        }

    @staticmethod
    def _parse_severity(raw: str, documents: List[Document]) -> Severity:
        try:
            return Severity(raw.lower())
        except ValueError:
            # Infer from evidence if LLM gave an invalid value
            contents = " ".join(d.content for d in documents)
            return _infer_severity(contents)

    @staticmethod
    def _build_service_impacts(
        service_names: List[str],
        documents: List[Document],
    ) -> List[ServiceImpact]:
        # Build a map of service → relevant sources from the evidence
        source_map: Dict[str, List[str]] = {}
        for doc in documents:
            svc = _extract_service(doc.source)
            if svc:
                source_map.setdefault(svc, []).append(doc.source)

        impacts = []
        for name in service_names:
            sources = source_map.get(name, [])
            impacts.append(ServiceImpact(
                service=name,
                impact="Errors or degradation observed in retrieved evidence.",
                evidence_sources=sources[:3],  # cap at 3 per service
            ))
        return impacts

    @staticmethod
    def _build_recommendations(
        raw: List[Dict[str, Any]],
        documents: List[Document],
    ) -> List[Recommendation]:
        recs = []
        for i, item in enumerate(raw, 1):
            recs.append(Recommendation(
                action=item.get("action", ""),
                rationale=item.get("rationale", ""),
                evidence_sources=item.get("evidence_sources", []),
                priority=i,
            ))
        return recs
