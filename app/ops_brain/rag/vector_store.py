from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Optional

from bedrock_core import Document


EmbeddingFn = Callable[[str], List[float]]


def _tfidf_embedding(text: str, vocab_size: int = 128) -> List[float]:
    """Deterministic pseudo-embedding using character trigram hashing.

    No ML model, no network. Good enough for mock mode and offline tests.
    In production, swap for a real embedding function (see VectorStore.from_openai).
    """
    vec = [0.0] * vocab_size
    text = text.lower()
    for i in range(len(text) - 2):
        trigram = text[i:i+3]
        idx = hash(trigram) % vocab_size
        vec[idx] += 1.0
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def _cosine(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na  = math.sqrt(sum(x * x for x in a)) or 1e-9
    nb  = math.sqrt(sum(x * x for x in b)) or 1e-9
    return dot / (na * nb)


class VectorStore:
    """In-memory vector store. Pluggable embedding function.

    Default uses a deterministic trigram hash — no model, no API key.
    Swap embedding_fn for a real encoder (OpenAI, sentence-transformers,
    Ollama embeddings) for production use.

    Phase 3+: replace with a persistent store (ChromaDB, pgvector, Qdrant).
    """

    def __init__(self, embedding_fn: Optional[EmbeddingFn] = None):
        self._embed = embedding_fn or _tfidf_embedding
        self._store: List[Dict[str, Any]] = []

    def add(self, documents: List[Document]) -> "VectorStore":
        for doc in documents:
            self._store.append({
                "doc":       doc,
                "embedding": self._embed(doc.content),
            })
        return self

    def search(self, query: str, top_k: int = 5) -> List[Document]:
        if not self._store:
            return []
        q_emb = self._embed(query)
        scored = [
            Document(
                content=item["doc"].content,
                source=item["doc"].source,
                score=_cosine(q_emb, item["embedding"]),
                metadata=item["doc"].metadata,
            )
            for item in self._store
        ]
        scored.sort(key=lambda d: d.score, reverse=True)
        return scored[:top_k]

    def __len__(self) -> int:
        return len(self._store)

    @classmethod
    def from_openai(cls, api_key: str, model: str = "text-embedding-3-small") -> "VectorStore":
        """Factory: build a VectorStore backed by OpenAI embeddings.

        Requires: pip install openai
        """
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ImportError("pip install openai to use OpenAI embeddings") from exc

        client = OpenAI(api_key=api_key)

        def openai_embed(text: str) -> List[float]:
            return client.embeddings.create(input=text, model=model).data[0].embedding

        return cls(embedding_fn=openai_embed)

    @classmethod
    def from_ollama(cls, model: str = "nomic-embed-text", host: str = "http://localhost:11434") -> "VectorStore":
        """Factory: build a VectorStore backed by Ollama embeddings (local, free).

        Pull the model first:  ollama pull nomic-embed-text
        """
        import json, urllib.request

        def ollama_embed(text: str) -> List[float]:
            payload = json.dumps({"model": model, "prompt": text}).encode()
            req = urllib.request.Request(
                f"{host}/api/embeddings", data=payload,
                headers={"Content-Type": "application/json"}, method="POST"
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read())["embedding"]

        return cls(embedding_fn=ollama_embed)
