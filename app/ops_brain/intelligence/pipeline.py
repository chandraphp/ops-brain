from __future__ import annotations

from typing import Any, Dict, List, Optional

from bedrock_core import Document

from ..investigation import IncidentReport, RCAAgent
from ..rag import SplunkRetriever
from .correlator import IncidentCandidate, IncidentCorrelator
from .detectors import Anomaly, CompositeDetector
from .normalizer import EventNormalizer, NormalizedEvent


class OperationalIntelligencePipeline:
    """Milestone 4 — Logs → IncidentReport, no engineer question needed.

    Logs
        → EventNormalizer
        → CompositeDetector
        → IncidentCorrelator
        → IncidentCandidate
        → RCAAgent.investigate()
        → IncidentReport

    RCAAgent is unchanged. Its input changes from a user question
    to a machine-generated investigation query.
    """

    def __init__(
        self,
        rca_agent:  RCAAgent,
        retriever:  SplunkRetriever,
        detector:   Optional[CompositeDetector]   = None,
        correlator: Optional[IncidentCorrelator]  = None,
    ):
        self._normalizer  = EventNormalizer()
        self._detector    = detector   or CompositeDetector()
        self._correlator  = correlator or IncidentCorrelator()
        self._rca         = rca_agent
        self._retriever   = retriever

    def process(
        self,
        raw_events: List[Dict[str, Any]],
        source: str = "splunk",
    ) -> List[IncidentReport]:
        """End-to-end: raw events → list of IncidentReports, one per incident candidate."""

        # Stage 1: normalise
        normalized = self._normalizer.normalize(raw_events, source=source)

        # Stage 2: detect
        anomalies = self._detector.detect(normalized)
        if not anomalies:
            return []

        # Stage 3: correlate
        candidates = self._correlator.correlate(anomalies)

        # Stage 4: investigate each candidate via RCAAgent
        # Index this batch of events so the retriever has fresh context
        self._retriever.index_events(raw_events)

        reports = []
        for candidate in candidates:
            report = self._rca.investigate(candidate.representative_query)
            # Enrich the report with correlation metadata
            report.unknowns.extend(
                [f"Correlation signal: {s}" for s in candidate.correlation_signals]
            ) if not report.unknowns else None
            reports.append(report)

        return reports

    def normalize(self, raw_events: List[Dict[str, Any]], source: str = "splunk") -> List[NormalizedEvent]:
        return self._normalizer.normalize(raw_events, source=source)

    def detect(self, normalized: List[NormalizedEvent]) -> List[Anomaly]:
        return self._detector.detect(normalized)

    def correlate(self, anomalies: List[Anomaly]) -> List[IncidentCandidate]:
        return self._correlator.correlate(anomalies)
