from __future__ import annotations

import json
from typing import Any

from ..investigation.models import IncidentReport
from .base import ReportAdapter


class JsonAdapter(ReportAdapter):
    def render(self, report: IncidentReport, indent: int = 2, **kwargs: Any) -> str:
        return report.to_json(indent=indent)


class MarkdownAdapter(ReportAdapter):
    """Renders an IncidentReport as GitHub-flavoured Markdown."""

    def render(self, report: IncidentReport, **kwargs: Any) -> str:
        conf = report.confidence
        lines = [
            f"# Incident Report",
            f"",
            f"**Confidence:** {float(conf):.0%} ({conf.label})",
            f"",
            f"## Summary",
            f"{report.incident_summary}",
            f"",
            f"## Root Cause",
            f"{report.root_cause}",
            f"",
        ]

        if report.timeline:
            lines += ["## Timeline", ""]
            for e in report.timeline:
                lines.append(f"- `{e.timestamp}` **[{e.level}]** `{e.host}`: {e.message}")
            lines.append("")

        if report.affected_services:
            lines += ["## Affected Services", ""]
            for s in report.affected_services:
                lines.append(f"- **{s.service}** ({s.severity.value}): {s.impact}")
            lines.append("")

        if report.supporting_evidence:
            lines += ["## Supporting Evidence", ""]
            for i, ev in enumerate(report.supporting_evidence, 1):
                lines.append(f"{i}. `{ev.source}` (relevance: {ev.score:.2f})")
                lines.append(f"   > {ev.content[:120]}")
            lines.append("")

        if report.recommended_actions:
            lines += ["## Recommended Actions", ""]
            for r in sorted(report.recommended_actions, key=lambda x: x.priority):
                lines.append(f"{r.priority}. **{r.action}**")
                lines.append(f"   *{r.rationale}*")
                if r.evidence_refs:
                    lines.append(f"   Sources: {', '.join(r.evidence_refs[:2])}")
            lines.append("")

        if report.unknowns:
            lines += ["## Unknowns", ""]
            for u in report.unknowns:
                lines.append(f"- {u}")
            lines.append("")

        lines.append(f"*Generated: {report.generated_at}*")
        return "\n".join(lines)


class HtmlAdapter(ReportAdapter):
    """Renders an IncidentReport as a self-contained HTML fragment."""

    def render(self, report: IncidentReport, **kwargs: Any) -> str:
        md = MarkdownAdapter().render(report)
        # Convert very basic Markdown to HTML inline — no external deps
        import re
        html = md
        html = re.sub(r"^# (.+)$",   r"<h1>\1</h1>",   html, flags=re.M)
        html = re.sub(r"^## (.+)$",  r"<h2>\1</h2>",   html, flags=re.M)
        html = re.sub(r"^### (.+)$", r"<h3>\1</h3>",   html, flags=re.M)
        html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html)
        html = re.sub(r"\*(.+?)\*",     r"<em>\1</em>",         html)
        html = re.sub(r"`(.+?)`",       r"<code>\1</code>",      html)
        html = re.sub(r"^- (.+)$",      r"<li>\1</li>",          html, flags=re.M)
        html = re.sub(r"(<li>.*</li>\n?)+", lambda m: f"<ul>{m.group(0)}</ul>", html)
        html = html.replace("\n\n", "</p><p>")
        return f"<div class='ops-brain-report'><p>{html}</p></div>"
