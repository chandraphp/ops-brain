from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping

from ..investigation.models import IncidentReport, Severity
from .base import ReportAdapter


_SEVERITY_RANK = {
    Severity.LOW: 1,
    Severity.MEDIUM: 2,
    Severity.HIGH: 3,
    Severity.CRITICAL: 4,
}


@dataclass(frozen=True)
class ZammadTicketDraft:
    title: str
    group: str
    priority: str
    customer: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "group": self.group,
            "priority": self.priority,
            "customer": self.customer,
            "article": {
                "subject": self.title,
                "body": "Review the associated ops-brain investigation for evidence and unknowns.",
                "type": "note",
                "internal": True,
            },
        }


class ZammadAdapter(ReportAdapter):
    """Create a local ticket draft using explicitly configured routing rules."""

    def __init__(
        self,
        service_groups: Mapping[str, str],
        severity_priorities: Mapping[Severity, str],
        customer: str,
    ) -> None:
        self.service_groups = dict(service_groups)
        self.severity_priorities = dict(severity_priorities)
        self.customer = customer

    def render(self, report: IncidentReport, **kwargs: Any) -> ZammadTicketDraft:
        if not report.affected_services:
            raise ValueError("Cannot determine a group without an affected service")
        if not self.customer.strip():
            raise ValueError("A configured customer is required")

        groups = set()
        for impact in report.affected_services:
            group = self.service_groups.get(impact.service)
            if not group or not group.strip():
                raise ValueError("No group configured for an affected service")
            if impact.severity not in _SEVERITY_RANK:
                raise ValueError("Unknown incident severity requires review")
            groups.add(group)

        if len(groups) != 1:
            raise ValueError("Affected services map to conflicting groups")

        severity = max(
            (impact.severity for impact in report.affected_services),
            key=lambda value: _SEVERITY_RANK[value],
        )
        priority = self.severity_priorities.get(severity)
        if not priority or not priority.strip():
            raise ValueError("No priority configured for incident severity")

        return ZammadTicketDraft(
            title=f"[ops-brain] {report.incident_summary[:120]}",
            group=groups.pop(),
            priority=priority,
            customer=self.customer,
        )