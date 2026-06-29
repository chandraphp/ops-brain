from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Dict, Generator, List, Optional


@dataclass
class StageMetric:
    """Timing and token data for one pipeline stage."""
    stage:            str
    latency_ms:       float
    tokens_in:        int   = 0
    tokens_out:       int   = 0
    error:            Optional[str] = None


@dataclass
class InvestigationMetrics:
    """All observable signals for one investigation call.

    Exported via OpenTelemetry so Prometheus, Grafana, Datadog, etc.
    can scrape them without code changes.
    """
    investigation_id:    str
    query:               str
    total_latency_ms:    float              = 0.0
    stages:              List[StageMetric]  = field(default_factory=list)
    tokens_in:           int                = 0
    tokens_out:          int                = 0
    total_tokens:        int                = 0
    estimated_cost_usd:  float              = 0.0
    citation_count:      int                = 0
    confidence:          float              = 0.0
    retrieval_hits:      int                = 0
    prompt_version:      str                = "unknown"
    model_id:            str                = "unknown"
    error:               Optional[str]      = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "investigation_id":   self.investigation_id,
            "query":              self.query[:80],
            "total_latency_ms":   round(self.total_latency_ms, 2),
            "tokens_in":          self.tokens_in,
            "tokens_out":         self.tokens_out,
            "total_tokens":       self.total_tokens,
            "estimated_cost_usd": round(self.estimated_cost_usd, 6),
            "citation_count":     self.citation_count,
            "confidence":         round(self.confidence, 3),
            "retrieval_hits":     self.retrieval_hits,
            "prompt_version":     self.prompt_version,
            "model_id":           self.model_id,
            "stages": [
                {"stage": s.stage, "latency_ms": round(s.latency_ms, 2),
                 "tokens_in": s.tokens_in, "tokens_out": s.tokens_out}
                for s in self.stages
            ],
        }
