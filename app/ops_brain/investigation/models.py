from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

import bedrock_core as _bc
import ops_brain as _ob


class Confidence(float):
    """A float in [0, 1] — derived from evidence, never hard-coded."""

    def __new__(cls, value: float) -> "Confidence":
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"Confidence must be in [0, 1], got {value}")
        return super().__new__(cls, value)

    @property
    def label(self) -> str:
        if self >= 0.8:
            return "High"
        if self >= 0.5:
            return "Medium"
        return "Low"

    def __repr__(self) -> str:
        return f"Confidence({float(self):.2f} / {self.label})"


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH     = "high"
    MEDIUM   = "medium"
    LOW      = "low"
    UNKNOWN  = "unknown"


@dataclass
class Evidence:
    content:   str
    source:    str
    score:     float
    timestamp: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {"content": self.content, "source": self.source,
                "score": round(self.score, 3), "timestamp": self.timestamp}


@dataclass
class TimelineEvent:
    timestamp: str
    host:      str
    message:   str
    level:     str = "INFO"
    source:    str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"timestamp": self.timestamp, "host": self.host,
                "message": self.message, "level": self.level, "source": self.source}


@dataclass
class ServiceImpact:
    service:    str
    impact:     str
    severity:   Severity = Severity.UNKNOWN
    first_seen: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {"service": self.service, "impact": self.impact,
                "severity": self.severity.value, "first_seen": self.first_seen}


@dataclass
class Recommendation:
    action:        str
    rationale:     str
    priority:      int = 1
    evidence_refs: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {"action": self.action, "rationale": self.rationale,
                "priority": self.priority, "evidence_refs": self.evidence_refs}


@dataclass
class IncidentReport:
    """Structured investigation output — the contract for all downstream consumers.

    Every unknown is represented explicitly. Nothing is omitted or hallucinated.
    Serializable to JSON for Jira, Teams, APIs, and evaluation pipelines.
    """
    incident_summary:     str
    root_cause:           str
    confidence:           Confidence
    timeline:             List[TimelineEvent]    = field(default_factory=list)
    affected_services:    List[ServiceImpact]    = field(default_factory=list)
    supporting_evidence:  List[Evidence]         = field(default_factory=list)
    recommended_actions:  List[Recommendation]   = field(default_factory=list)
    unknowns:             List[str]              = field(default_factory=list)
    generated_at:         str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat() + "Z")
    query:                str = ""
    budget_status:        str = "within_budget"
    cost_status:          str = "known"
    tenant_id:            str = "unknown"
    investigation_id:     str = "unknown"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "incident_summary":    self.incident_summary,
            "root_cause":          self.root_cause,
            "confidence":          float(self.confidence),
            "confidence_label":    self.confidence.label,
            "timeline":            [e.to_dict() for e in self.timeline],
            "affected_services":   [s.to_dict() for s in self.affected_services],
            "supporting_evidence": [e.to_dict() for e in self.supporting_evidence],
            "recommended_actions": [r.to_dict() for r in self.recommended_actions],
            "unknowns":            self.unknowns,
            "generated_at":        self.generated_at,
            "query":               self.query,
            "budget_status":       self.budget_status,
            "cost_status":         self.cost_status,
            "tenant_id":           self.tenant_id,
            "investigation_id":    self.investigation_id,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def __repr__(self) -> str:
        return (f"IncidentReport(confidence={self.confidence!r}, "
                f"timeline={len(self.timeline)}, evidence={len(self.supporting_evidence)})")


# ── ReportMetadata ────────────────────────────────────────────────────────────

@dataclass
class ReportMetadata:
    """Provenance for every IncidentReport — makes reports reproducible and comparable."""
    report_id:         str
    created_at:        str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    app_version:       str = field(default_factory=lambda: _ob.__version__)
    framework_version: str = field(default_factory=lambda: _bc.__version__)
    model_id:          str = "unknown"
    prompt_version:    str = "v1"
    eval_dataset:      str = "v1"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":         self.report_id,
            "created_at":        self.created_at,
            "app_version":       self.app_version,
            "framework_version": self.framework_version,
            "model_id":          self.model_id,
            "prompt_version":    self.prompt_version,
            "eval_dataset":      self.eval_dataset,
        }
