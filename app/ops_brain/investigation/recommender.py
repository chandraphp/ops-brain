from __future__ import annotations

import re
from typing import List

from bedrock_core import Document

from .models import Recommendation

# Evidence-grounded recommendation rules.
# Each rule: (pattern, action, rationale, priority)
_RULES: list[tuple] = [
    (re.compile(r"timeout",              re.I),
     "Check upstream service response times and connection pool saturation",
     "Timeout errors indicate downstream latency or resource exhaustion",
     1),
    (re.compile(r"connection.refused",   re.I),
     "Verify the target service is running and its port is reachable",
     "Connection refused means the service is down or not listening",
     1),
    (re.compile(r"circuit.?breaker",     re.I),
     "Review circuit breaker thresholds and recent error rate trends",
     "Open circuit breakers indicate sustained failure in a dependency",
     2),
    (re.compile(r"cache.hit.rate|cache.miss", re.I),
     "Inspect cache eviction policy, TTL configuration, and memory pressure",
     "Low cache hit rate increases backend load and latency",
     2),
    (re.compile(r"deploy|release|rollout", re.I),
     "Compare error rates before and after the most recent deployment",
     "Temporal correlation with a deployment is a strong causality signal",
     1),
    (re.compile(r"latency|slow",         re.I),
     "Profile the slowest database queries and external API calls",
     "Latency spikes often originate in I/O-bound operations",
     2),
    (re.compile(r"5[0-9]{2}",            re.I),
     "Review application logs for stack traces matching the error window",
     "HTTP 5xx responses indicate server-side failures worth tracing",
     1),
]

_DEFAULT = Recommendation(
    action="Collect additional logs and metrics covering the incident window",
    rationale="Insufficient evidence to generate specific recommendations",
    priority=3,
    evidence_refs=[],
)


class RecommendationEngine:
    """Produces evidence-grounded recommendations from retrieved documents.

    Every recommendation cites the source documents that triggered it.
    If no pattern matches, an explicit 'collect more evidence' recommendation
    is returned rather than silence.
    """

    def generate(self, documents: List[Document]) -> List[Recommendation]:
        seen_actions: set[str] = set()
        recs: List[Recommendation] = []

        for doc in documents:
            text = doc.content + " " + doc.metadata.get("message", "")
            for pattern, action, rationale, priority in _RULES:
                if pattern.search(text) and action not in seen_actions:
                    seen_actions.add(action)
                    recs.append(Recommendation(
                        action=action,
                        rationale=rationale,
                        priority=priority,
                        evidence_refs=[doc.source],
                    ))

        if not recs:
            return [_DEFAULT]

        recs.sort(key=lambda r: r.priority)
        return recs
