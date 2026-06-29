from __future__ import annotations

import json
import os
import urllib.request
from typing import Any, Dict

from ..investigation.models import IncidentReport
from .base import ReportAdapter


class TeamsAdapter(ReportAdapter):
    """Renders IncidentReport as a Microsoft Teams Adaptive Card payload."""

    def render(self, report: IncidentReport, **kwargs: Any) -> Dict[str, Any]:
        conf = report.confidence
        colour = "attention" if float(conf) < 0.5 else "warning" if float(conf) < 0.8 else "good"

        facts = [{"title": "Confidence", "value": f"{float(conf):.0%} ({conf.label})"}]
        if report.affected_services:
            facts.append({"title": "Affected Services",
                          "value": ", ".join(s.service for s in report.affected_services[:3])})
        if report.timeline:
            facts.append({"title": "First Event", "value": report.timeline[0].timestamp})

        actions_text = "\n".join(
            f"• {r.action}"
            for r in sorted(report.recommended_actions, key=lambda x: x.priority)[:3]
        ) or "No recommendations generated"

        return {
            "type": "message",
            "attachments": [{
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard",
                    "version": "1.4",
                    "body": [
                        {"type": "TextBlock", "size": "Large", "weight": "Bolder",
                         "text": "🔴 ops-brain Incident Alert", "color": colour},
                        {"type": "TextBlock", "text": report.incident_summary, "wrap": True},
                        {"type": "FactSet", "facts": facts},
                        {"type": "TextBlock", "text": "Root Cause", "weight": "Bolder"},
                        {"type": "TextBlock", "text": report.root_cause, "wrap": True},
                        {"type": "TextBlock", "text": "Recommended Actions", "weight": "Bolder"},
                        {"type": "TextBlock", "text": actions_text, "wrap": True},
                    ],
                }
            }]
        }

    def post(self, report: IncidentReport, webhook_url: str = "") -> bool:
        """Post to a Teams incoming webhook. Returns True on success."""
        webhook_url = webhook_url or os.environ.get("TEAMS_WEBHOOK_URL", "")
        if not webhook_url:
            raise RuntimeError("Teams integration requires TEAMS_WEBHOOK_URL env var.")
        payload = json.dumps(self.render(report)).encode()
        req = urllib.request.Request(
            webhook_url, data=payload,
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status == 200


class SlackAdapter(ReportAdapter):
    """Renders IncidentReport as a Slack Block Kit payload."""

    def render(self, report: IncidentReport, **kwargs: Any) -> Dict[str, Any]:
        conf      = report.confidence
        emoji     = "🔴" if float(conf) < 0.5 else "🟡" if float(conf) < 0.8 else "🟢"
        services  = ", ".join(s.service for s in report.affected_services[:3]) or "unknown"
        actions   = "\n".join(
            f"• {r.action}"
            for r in sorted(report.recommended_actions, key=lambda x: x.priority)[:3]
        ) or "_No recommendations generated_"

        return {
            "blocks": [
                {"type": "header", "text": {
                    "type": "plain_text", "text": f"{emoji} ops-brain Incident Alert"}},
                {"type": "section", "text": {
                    "type": "mrkdwn",
                    "text": f"*{report.incident_summary}*\n"
                            f"Confidence: `{float(conf):.0%} ({conf.label})`  |  "
                            f"Services: `{services}`"}},
                {"type": "divider"},
                {"type": "section", "fields": [
                    {"type": "mrkdwn", "text": f"*Root Cause*\n{report.root_cause[:300]}"},
                    {"type": "mrkdwn", "text": f"*Recommended Actions*\n{actions}"},
                ]},
                {"type": "context", "elements": [
                    {"type": "mrkdwn",
                     "text": f"Generated: {report.generated_at} | Query: _{report.query}_"}
                ]},
            ]
        }

    def post(self, report: IncidentReport, webhook_url: str = "") -> bool:
        webhook_url = webhook_url or os.environ.get("SLACK_WEBHOOK_URL", "")
        if not webhook_url:
            raise RuntimeError("Slack integration requires SLACK_WEBHOOK_URL env var.")
        payload = json.dumps(self.render(report)).encode()
        req = urllib.request.Request(
            webhook_url, data=payload,
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status == 200
