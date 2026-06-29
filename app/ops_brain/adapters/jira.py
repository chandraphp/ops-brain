from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Dict, Optional

from ..investigation.models import IncidentReport, Severity
from .base import ReportAdapter


_SEVERITY_TO_PRIORITY = {
    Severity.CRITICAL: "Highest",
    Severity.HIGH:     "High",
    Severity.MEDIUM:   "Medium",
    Severity.LOW:      "Low",
    Severity.UNKNOWN:  "Medium",
}


@dataclass
class JiraTicket:
    """Deterministic mapping from IncidentReport to Jira fields.

    No AI involved. Every field comes from the IncidentReport contract.
    """
    summary:     str
    description: str
    priority:    str
    labels:      list
    components:  list

    def to_dict(self) -> Dict[str, Any]:
        return {
            "fields": {
                "summary":     self.summary,
                "description": {"type": "doc", "version": 1, "content": [
                    {"type": "paragraph", "content": [{"type": "text", "text": self.description}]}
                ]},
                "priority":    {"name": self.priority},
                "labels":      self.labels,
                "components":  [{"name": c} for c in self.components],
            }
        }


class JiraAdapter(ReportAdapter):
    """Maps IncidentReport → JiraTicket. Ticket creation is separate from the engine."""

    def render(self, report: IncidentReport, **kwargs: Any) -> JiraTicket:
        severity = (report.affected_services[0].severity
                    if report.affected_services else Severity.UNKNOWN)
        priority = _SEVERITY_TO_PRIORITY.get(severity, "Medium")

        evidence_lines = "\n".join(
            f"• [{ev.source}] {ev.content[:100]}"
            for ev in report.supporting_evidence[:5]
        )
        rec_lines = "\n".join(
            f"{r.priority}. {r.action}" for r in
            sorted(report.recommended_actions, key=lambda x: x.priority)[:5]
        )
        timeline_lines = "\n".join(
            f"• {e.timestamp} [{e.level}] {e.host}: {e.message}"
            for e in report.timeline[:10]
        )

        description = (
            f"Root Cause\n{report.root_cause}\n\n"
            f"Confidence: {float(report.confidence):.0%} ({report.confidence.label})\n\n"
            f"Timeline\n{timeline_lines or 'No timeline available'}\n\n"
            f"Supporting Evidence\n{evidence_lines or 'No evidence retrieved'}\n\n"
            f"Recommended Actions\n{rec_lines or 'No recommendations generated'}\n\n"
            f"Unknowns\n" + ("\n".join(f"• {u}" for u in report.unknowns) or "None")
        )

        services = [s.service for s in report.affected_services]
        return JiraTicket(
            summary=f"[ops-brain] {report.incident_summary[:120]}",
            description=description,
            priority=priority,
            labels=["ops-brain", "auto-generated"],
            components=services[:3],
        )

    def create_ticket(self, ticket: JiraTicket, project_key: str = "OPS") -> Dict[str, Any]:
        """Create the ticket via Jira REST API.

        Requires: JIRA_URL, JIRA_USER, JIRA_TOKEN env vars.
        Returns the created issue key and URL, or raises on failure.
        """
        import json, urllib.request

        url   = os.environ.get("JIRA_URL", "")
        user  = os.environ.get("JIRA_USER", "")
        token = os.environ.get("JIRA_TOKEN", "")

        if not all([url, user, token]):
            raise RuntimeError(
                "Jira integration requires JIRA_URL, JIRA_USER, JIRA_TOKEN env vars."
            )

        payload = ticket.to_dict()
        payload["fields"]["project"] = {"key": project_key}

        import base64
        creds = base64.b64encode(f"{user}:{token}".encode()).decode()
        req = urllib.request.Request(
            f"{url}/rest/api/3/issue",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Basic {creds}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read())
        return {"key": body.get("key"), "url": f"{url}/browse/{body.get('key')}"}
