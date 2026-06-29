from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class PromptTemplate:
    """A versioned, parameterized prompt asset.

    Every IncidentReport records the prompt_id + version used,
    making investigations reproducible across releases.
    """
    prompt_id:         str
    version:           str
    purpose:           str
    template:          str
    variables:         List[str]          = field(default_factory=list)
    supported_models:  List[str]          = field(default_factory=lambda: ["*"])
    eval_score:        Optional[float]    = None
    notes:             str                = ""

    def render(self, **kwargs: Any) -> str:
        missing = [v for v in self.variables if v not in kwargs]
        if missing:
            raise ValueError(f"Prompt '{self.prompt_id}' missing variables: {missing}")
        return self.template.format(**kwargs)

    @property
    def full_id(self) -> str:
        return f"{self.prompt_id}@{self.version}"


class PromptRegistry:
    """Resolves GAP-003: versioned prompt management.

    Registered prompts are immutable once added. To update a prompt,
    register a new version — the old one remains accessible.
    """

    def __init__(self) -> None:
        self._store: Dict[str, Dict[str, PromptTemplate]] = {}

    def register(self, prompt: PromptTemplate) -> None:
        self._store.setdefault(prompt.prompt_id, {})[prompt.version] = prompt

    def get(self, prompt_id: str, version: str = "latest") -> PromptTemplate:
        if prompt_id not in self._store:
            raise KeyError(f"No prompt registered with id '{prompt_id}'")
        versions = self._store[prompt_id]
        if version == "latest":
            version = max(versions.keys())
        if version not in versions:
            raise KeyError(f"Prompt '{prompt_id}' has no version '{version}'")
        return versions[version]

    def list_prompts(self) -> List[Dict[str, Any]]:
        result = []
        for pid, versions in self._store.items():
            for v, pt in versions.items():
                result.append({
                    "prompt_id": pid, "version": v,
                    "purpose": pt.purpose, "eval_score": pt.eval_score,
                })
        return result


# ── Default registry with built-in prompts ────────────────────────────────────

_DEFAULT_REGISTRY = PromptRegistry()

_DEFAULT_REGISTRY.register(PromptTemplate(
    prompt_id="rca_investigation",
    version="v1",
    purpose="Root cause analysis from retrieved evidence",
    variables=["timeline", "evidence", "question"],
    supported_models=["*"],
    eval_score=None,
    notes="v1 — initial release",
    template="""\
You are an expert SRE performing root cause analysis.

## Timeline
{timeline}

## Retrieved Evidence
{evidence}

## Question
{question}

## Instructions
Answer ONLY from the evidence above. Be concise.
Return exactly this JSON (no markdown, no preamble):
{{
  "incident_summary": "one sentence describing what happened",
  "root_cause": "most likely root cause with brief justification",
  "affected_services": ["service1", "service2"],
  "unknowns": ["thing we cannot determine from available evidence"]
}}
""",
))

_DEFAULT_REGISTRY.register(PromptTemplate(
    prompt_id="rag_qa",
    version="v1",
    purpose="Evidence-backed Q&A with citations",
    variables=["evidence", "question"],
    supported_models=["*"],
    notes="v1 — initial release",
    template="""\
You are an expert SRE assistant. Here are the most recent error events:

{evidence}

Question: {question}

Answer using ONLY the evidence provided above. Cite sources using [N] notation.
If the evidence is insufficient, say so explicitly.
""",
))


def get_registry() -> PromptRegistry:
    return _DEFAULT_REGISTRY
