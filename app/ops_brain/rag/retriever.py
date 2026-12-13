from __future__ import annotations

from typing import Any, Dict, List, Optional

from bedrock_core import Document, Retriever

from .chunker import Chunker
from .vector_store import VectorStore


class SplunkRetriever(Retriever):
    """Retrieves relevant Splunk events and runbook sections for a given query.

    This is ops-brain's concrete implementation of bedrock-core's Retriever.
    The framework defines the interface; this class provides SRE-specific logic.

    Usage:
        retriever = SplunkRetriever()
        retriever.index_events(splunk_connector.search("index=main level=ERROR"))
        retriever.index_runbook("checkout-timeout runbook", runbook_text)

        docs = retriever.retrieve("checkout pipeline timeout")
        # → [Document(source="splunk:main:web-prod-01:...", score=0.91, ...), ...]
    """

    def __init__(self, vector_store: Optional[VectorStore] = None):
        self._store  = vector_store or VectorStore()   # default: trigram hash, no API key
        self._chunker = Chunker(max_chars=400, overlap=50)
        self._indexed_count = 0

    def index_events(
        self, events: List[Dict[str, Any]], index: str = "main", source: str = "splunk"
    ) -> "SplunkRetriever":
        """Chunk and index a list of events with their source."""
        docs = self._chunker.chunk_splunk_events(events, index=index, source=source)
        self._store.add(docs)
        self._indexed_count += len(docs)
        return self

    def index_runbook(self, name: str, text: str) -> "SplunkRetriever":
        """Chunk and index a runbook or knowledge article."""
        docs = self._chunker.chunk_runbook(text, name=name)
        self._store.add(docs)
        self._indexed_count += len(docs)
        return self

    def retrieve(self, query: str, *, top_k: int = 5, **kwargs: Any) -> List[Document]:
        return self._store.search(query, top_k=top_k)

    @property
    def document_count(self) -> int:
        return len(self._store)
