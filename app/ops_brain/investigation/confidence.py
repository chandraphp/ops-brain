from __future__ import annotations

from typing import List

from bedrock_core import Document

from .models import Confidence


class ConfidenceScorer:
    """Derives confidence from observable evidence properties.

    Never hard-codes a value. Score is a weighted combination of:
      - evidence quantity   (more documents = higher confidence)
      - source diversity    (multiple independent hosts = more trust)
      - retrieval quality   (average relevance score of retrieved docs)
      - timestamp coverage  (docs with timestamps anchor the timeline)
    """

    def score(self, documents: List[Document]) -> Confidence:
        if not documents:
            return Confidence(0.0)

        quantity  = self._quantity_score(len(documents))
        diversity = self._diversity_score(documents)
        quality   = self._quality_score(documents)
        temporal  = self._temporal_score(documents)

        raw = (
            quantity  * 0.25 +
            diversity * 0.25 +
            quality   * 0.35 +
            temporal  * 0.15
        )
        return Confidence(round(min(max(raw, 0.0), 1.0), 3))

    @staticmethod
    def _quantity_score(n: int) -> float:
        # Saturates at ~10 documents
        return min(n / 10.0, 1.0)

    @staticmethod
    def _diversity_score(docs: List[Document]) -> float:
        # Unique hosts / total docs
        hosts = {d.metadata.get("host", d.source) for d in docs}
        return min(len(hosts) / max(len(docs), 1), 1.0)

    @staticmethod
    def _quality_score(docs: List[Document]) -> float:
        scores = [d.score for d in docs if d.score > 0]
        return sum(scores) / len(scores) if scores else 0.0

    @staticmethod
    def _temporal_score(docs: List[Document]) -> float:
        with_ts = sum(1 for d in docs if d.metadata.get("_time") or d.metadata.get("time"))
        return with_ts / len(docs)
