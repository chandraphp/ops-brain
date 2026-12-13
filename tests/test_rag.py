"""Sprint 2 RAG tests — all offline, no embeddings API, no Splunk."""

import os
import pytest

os.environ.setdefault("NB_MOCK_MODE", "true")
os.environ.setdefault("BEDROCK_PROVIDER", "mock")


# ── Chunker ─────────────────────────────────────────────────────────────────

def test_chunker_splits_long_text():
    from ops_brain.rag import Chunker
    chunker = Chunker(max_chars=50, overlap=10)
    docs = chunker.chunk_text("a" * 200, source="test:doc")
    assert len(docs) > 1
    assert all(len(d.content) <= 50 for d in docs)
    assert all(d.source == "test:doc" for d in docs)


def test_chunker_short_text_is_single_chunk():
    from ops_brain.rag import Chunker
    docs = Chunker().chunk_text("short text", source="test:short")
    assert len(docs) == 1


def test_chunker_splunk_events():
    from ops_brain.rag import Chunker
    events = [
        {"_time": "2026-06-23T14:32:01Z", "host": "web-prod-01",
         "level": "ERROR", "message": "Checkout timeout", "status": "500"},
    ]
    docs = Chunker().chunk_splunk_events(events)
    assert len(docs) == 1
    assert "Checkout timeout" in docs[0].content
    assert "splunk:" in docs[0].source


# ── VectorStore ──────────────────────────────────────────────────────────────

def test_vector_store_search_returns_relevant_docs():
    from bedrock_core import Document
    from ops_brain.rag import VectorStore

    store = VectorStore()
    store.add([
        Document(content="checkout pipeline timeout error", source="splunk:main:web-01"),
        Document(content="database connection refused", source="splunk:main:db-01"),
        Document(content="cache hit rate below threshold", source="splunk:cdn"),
    ])

    results = store.search("checkout timeout", top_k=1)
    assert len(results) == 1
    assert "checkout" in results[0].content.lower()


def test_vector_store_empty_returns_empty():
    from ops_brain.rag import VectorStore
    assert VectorStore().search("anything") == []


# ── SplunkRetriever ──────────────────────────────────────────────────────────

def test_splunk_retriever_indexes_and_retrieves():
    from ops_brain.rag import SplunkRetriever

    retriever = SplunkRetriever()
    retriever.index_events([
        {"_time": "2026-06-23T14:32Z", "host": "web-prod-01",
         "level": "ERROR", "message": "Checkout pipeline timeout after 30s"},
        {"_time": "2026-06-23T14:33Z", "host": "edge-cdn-01",
         "level": "WARN",  "message": "Cache hit rate dropped below 40%"},
    ])

    results = retriever.retrieve("checkout timeout")
    assert len(results) >= 1
    assert any("checkout" in d.content.lower() or "timeout" in d.content.lower() for d in results)


def test_splunk_retriever_indexes_runbook():
    from ops_brain.rag import SplunkRetriever

    retriever = SplunkRetriever()
    retriever.index_runbook("checkout-timeout", "## Checkout Timeout\nRestart the checkout service.")
    assert retriever.document_count > 0


# ── CitationEngine ───────────────────────────────────────────────────────────

def test_citation_engine_builds_prompt_with_evidence():
    from bedrock_core import Document
    from ops_brain.rag import CitationEngine

    engine = CitationEngine()
    docs = [Document(content="Checkout timeout at 14:32", source="splunk:main:web-01")]
    prompt = engine.build_prompt("What caused the timeout?", docs)

    assert "[1]" in prompt
    assert "splunk:main:web-01" in prompt
    assert "What caused the timeout?" in prompt


def test_citation_engine_parses_cited_sources():
    from bedrock_core import Document
    from ops_brain.rag import CitationEngine

    engine = CitationEngine()
    docs = [
        Document(content="Checkout timeout", source="splunk:main:web-01"),
        Document(content="Cache miss spike", source="splunk:cdn:edge-01"),
    ]
    response = engine.parse_response("Root cause was a checkout timeout [1] correlated with cache issues [2].", docs)

    assert "splunk:main:web-01" in response.cited_sources
    assert "splunk:cdn:edge-01" in response.cited_sources


# ── End-to-end RAG pipeline ──────────────────────────────────────────────────

def test_opsapp_ask_returns_cited_response():
    import asyncio
    from ops_brain.app import OpsApp

    async def run():
        async with OpsApp() as app:
            response = app.ask("What caused the checkout errors?")
            return response

    resp = asyncio.run(run())
    assert resp.answer
    assert hasattr(resp, "cited_sources")
    assert hasattr(resp, "documents")


def test_opsapp_health_includes_indexed_documents():
    import asyncio
    from ops_brain.app import OpsApp

    async def run():
        async with OpsApp() as app:
            return app.health()

    h = asyncio.run(run())
    assert "indexed_documents" in h
    assert h["indexed_documents"] >= 0
