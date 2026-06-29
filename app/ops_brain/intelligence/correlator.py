from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .detectors import Anomaly
from .normalizer import NormalizedEvent


@dataclass
class IncidentCandidate:
    """A group of correlated anomalies that likely share a root cause.

    This is the input to RCAAgent.investigate() when triggered automatically
    rather than by a user question.
    """
    candidate_id:   str
    anomalies:      List[Anomaly]
    correlation_signals: List[str]      # why these were grouped together
    representative_query: str           # what to ask the RCA agent

    @property
    def events(self) -> List[NormalizedEvent]:
        seen: set[str] = set()
        result = []
        for a in self.anomalies:
            for e in a.events:
                key = f"{e.timestamp}:{e.host}:{e.message}"
                if key not in seen:
                    seen.add(key)
                    result.append(e)
        return result

    @property
    def services(self) -> List[str]:
        return list({e.service for e in self.events})

    @property
    def severity(self) -> str:
        from .normalizer import EventSeverity
        severities = [a.severity for a in self.anomalies]
        if EventSeverity.CRITICAL in severities: return "critical"
        if EventSeverity.HIGH     in severities: return "high"
        return "medium"


class IncidentCorrelator:
    """Groups anomalies into IncidentCandidates using multiple correlation signals.

    Correlation signals (applied in order):
    1. Time proximity  — anomalies within the same time window
    2. Service graph   — known service dependencies (checkout → payment → auth)
    3. Trace/request ID — explicit causal link via distributed tracing
    4. Error signature  — similar error messages across services
    """

    # Known service dependency graph — upstream → downstream
    _SERVICE_GRAPH: Dict[str, List[str]] = {
        "checkout-service": ["payment-service", "cache-layer", "auth-service"],
        "payment-service":  ["auth-service", "database"],
        "auth-service":     ["database", "cache-layer"],
        "cdn-edge":         ["checkout-service"],
    }

    def __init__(self, time_window_seconds: int = 300):
        self.time_window_seconds = time_window_seconds

    def correlate(self, anomalies: List[Anomaly]) -> List[IncidentCandidate]:
        if not anomalies:
            return []

        groups: List[List[Anomaly]] = []

        for anomaly in anomalies:
            placed = False
            for group in groups:
                if self._should_group(anomaly, group):
                    group.append(anomaly)
                    placed = True
                    break
            if not placed:
                groups.append([anomaly])

        candidates = []
        for i, group in enumerate(groups):
            signals = self._explain_grouping(group)
            candidates.append(IncidentCandidate(
                candidate_id=f"INC-{i+1:03d}",
                anomalies=group,
                correlation_signals=signals,
                representative_query=self._build_query(group),
            ))

        # Sort by severity then anomaly score
        candidates.sort(key=lambda c: (c.severity, -max(a.score for a in c.anomalies)))
        return candidates

    def _should_group(self, anomaly: Anomaly, group: List[Anomaly]) -> bool:
        for member in group:
            if self._time_proximate(anomaly, member):
                return True
            if self._service_related(anomaly, member):
                return True
            if self._trace_correlated(anomaly, member):
                return True
            if self._signature_similar(anomaly, member):
                return True
        return False

    def _time_proximate(self, a: Anomaly, b: Anomaly) -> bool:
        try:
            from datetime import datetime
            ta = datetime.fromisoformat(a.timestamp.replace("Z", "+00:00")) if a.timestamp else None
            tb = datetime.fromisoformat(b.timestamp.replace("Z", "+00:00")) if b.timestamp else None
            if ta and tb:
                return abs((ta - tb).total_seconds()) <= self.time_window_seconds
        except (ValueError, AttributeError):
            pass
        # Fall back to string prefix comparison (same minute)
        return bool(a.timestamp and b.timestamp and a.timestamp[:16] == b.timestamp[:16])

    def _service_related(self, a: Anomaly, b: Anomaly) -> bool:
        for svc_a in a.services:
            deps = self._SERVICE_GRAPH.get(svc_a, [])
            if any(s in deps for s in b.services):
                return True
        return False

    @staticmethod
    def _trace_correlated(a: Anomaly, b: Anomaly) -> bool:
        trace_ids_a = {e.trace_id for e in a.events if e.trace_id}
        trace_ids_b = {e.trace_id for e in b.events if e.trace_id}
        return bool(trace_ids_a & trace_ids_b)

    @staticmethod
    def _signature_similar(a: Anomaly, b: Anomaly) -> bool:
        def keywords(anomaly: Anomaly) -> set:
            text = anomaly.description.lower()
            return {w for w in re.findall(r"[a-z]{4,}", text)
                    if w not in {"with", "that", "this", "from", "error", "rate"}}
        return len(keywords(a) & keywords(b)) >= 2

    def _explain_grouping(self, group: List[Anomaly]) -> List[str]:
        signals = []
        services = list({s for a in group for s in a.services})
        if len(services) > 1:
            signals.append(f"Multiple services affected: {', '.join(services)}")
        timestamps = [a.timestamp[:16] for a in group if a.timestamp]
        if len(set(timestamps)) <= 2:
            signals.append(f"Time window: {min(timestamps)} – {max(timestamps)}")
        types = list({a.anomaly_type for a in group})
        if types:
            signals.append(f"Anomaly types: {', '.join(types)}")
        return signals or ["Grouped by time proximity"]

    @staticmethod
    def _build_query(group: List[Anomaly]) -> str:
        services = list({s for a in group for s in a.services})
        descriptions = [a.description for a in group[:2]]
        svc_str = " and ".join(services[:3]) if services else "unknown services"
        detail  = descriptions[0] if descriptions else ""
        return f"What caused the incident affecting {svc_str}? {detail}".strip()
