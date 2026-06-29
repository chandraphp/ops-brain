from __future__ import annotations

import re
from typing import List

from bedrock_core import Document

from .models import TimelineEvent

_TRANSITIONS = [
    (re.compile(r"deploy|release|rollout|push|update", re.I),  "Deployment activity"),
    (re.compile(r"timeout|timed.?out",                 re.I),  "Timeout detected"),
    (re.compile(r"connection.refused|conn.refused",    re.I),  "Connection failure"),
    (re.compile(r"circuit.?breaker",                   re.I),  "Circuit breaker event"),
    (re.compile(r"latency|slow|degraded",              re.I),  "Performance degradation"),
    (re.compile(r"recover|restored|healthy",           re.I),  "Recovery signal"),
    (re.compile(r"cache.hit|cache.miss|hit.rate",      re.I),  "Cache event"),
    (re.compile(r"error rate|5[0-9]{2}",               re.I),  "Error spike"),
]


class TimelineBuilder:
    """Reconstructs a chronological timeline from retrieved Documents."""

    def build(self, documents: List[Document]) -> List[TimelineEvent]:
        events: List[TimelineEvent] = []
        for doc in documents:
            meta = doc.metadata
            ts = meta.get("_time") or meta.get("time") or self._ts(doc.content)
            if not ts:
                continue
            events.append(TimelineEvent(
                timestamp=ts,
                host=meta.get("host", self._host(doc.source)),
                message=meta.get("message") or self._msg(doc.content),
                level=meta.get("level", "INFO"),
                source=doc.source,
            ))
        events.sort(key=lambda e: e.timestamp)
        return events

    def format(self, events: List[TimelineEvent]) -> str:
        if not events:
            return "(no timeline events extracted)"
        lines = []
        for e in events:
            note = next((lbl for pat, lbl in _TRANSITIONS if pat.search(e.message)), "")
            suffix = f"  ← {note}" if note else ""
            lines.append(f"{e.timestamp}  [{e.level:5s}]  {e.host}: {e.message}{suffix}")
        return "\n".join(lines)

    @staticmethod
    def _ts(content: str) -> str:
        m = re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", content)
        return (m.group(0) + "Z") if m else ""

    @staticmethod
    def _host(source: str) -> str:
        p = source.split(":")
        return p[2] if len(p) > 2 else source

    @staticmethod
    def _msg(content: str) -> str:
        m = re.sub(r"^\[.*?\]\s+\S+\s+(ERROR|WARN|INFO|DEBUG)(\s+HTTP/\d+)?:\s*", "", content)
        return m.strip() or content[:120]
