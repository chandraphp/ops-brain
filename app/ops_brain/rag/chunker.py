from __future__ import annotations

from typing import Any, Dict, List

from bedrock_core import Document


class Chunker:
    """Splits raw text or Splunk events into Document chunks.

    Keeps chunks small enough to fit many per prompt context window,
    large enough to preserve enough context for the LLM to reason about.
    """

    def __init__(self, max_chars: int = 400, overlap: int = 50):
        self.max_chars = max_chars
        self.overlap = overlap

    def chunk_text(self, text: str, source: str, metadata: Dict[str, Any] | None = None) -> List[Document]:
        """Split arbitrary text into overlapping chunks."""
        metadata = metadata or {}
        if len(text) <= self.max_chars:
            return [Document(content=text, source=source, metadata=metadata)]

        chunks = []
        start = 0
        while start < len(text):
            end = start + self.max_chars
            chunk = text[start:end]
            chunks.append(Document(content=chunk, source=source, metadata={**metadata, "chunk_start": start}))
            start += self.max_chars - self.overlap

        return chunks

    def chunk_splunk_events(
        self, events: List[Dict[str, Any]], index: str = "main", source: str = "splunk"
    ) -> List[Document]:
        """Convert events into Documents, one per event.

        Splunk events are typically short enough that one event = one Document.
        The source field encodes provenance for citation.
        """
        docs = []
        for event in events:
            time    = event.get("_time", "unknown")
            host    = event.get("host", "unknown")
            level   = event.get("level", "INFO")
            message = event.get("message", "")
            status  = event.get("status", "")

            content = f"[{time}] {host} {level}"
            if status:
                content += f" HTTP/{status}"
            content += f": {message}"

            citation = f"{source}:{event.get('index', index)}:{host}:{time}"
            docs.append(Document(
                content=content,
                source=citation,
                metadata={"host": host, "level": level, "time": time, **event},
            ))
        return docs

    def chunk_runbook(self, text: str, name: str) -> List[Document]:
        """Split a runbook into chunks, preserving section boundaries where possible."""
        # Split on markdown headers or double newlines first
        import re
        sections = re.split(r"\n#{1,3} |\n\n", text)
        docs = []
        for i, section in enumerate(sections):
            section = section.strip()
            if not section:
                continue
            for chunk in self.chunk_text(section, source=f"runbook:{name}:section-{i}"):
                docs.append(chunk)
        return docs
