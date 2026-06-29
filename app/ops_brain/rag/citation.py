from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List

from bedrock_core import Document


@dataclass
class CitedResponse:
    """An LLM answer annotated with the source documents that support it."""
    answer: str
    documents: List[Document]
    cited_sources: List[str] = field(default_factory=list)

    def format(self) -> str:
        lines = [self.answer, ""]
        if self.cited_sources:
            lines.append("**Sources**")
            for src in self.cited_sources:
                lines.append(f"  • {src}")
        return "\n".join(lines)

    def __repr__(self) -> str:
        return f"CitedResponse(sources={len(self.cited_sources)}, answer={self.answer[:80]!r}...)"


class CitationEngine:
    """Builds grounded prompts and extracts citations from LLM answers.

    Resolves GAP-003 partially: prompts are now structured and reusable
    within ops-brain. Full PromptRegistry (versioned, parameterized) is
    still planned for bedrock-core v0.3.
    """

    RCA_PROMPT_TEMPLATE = """\
You are an expert SRE assistant performing root cause analysis.

## Retrieved Evidence
{evidence}

## Question
{question}

## Instructions
- Answer using ONLY the evidence provided above.
- Cite sources using [N] notation matching the evidence numbers.
- If the evidence is insufficient, say so explicitly.
- Structure your response as:
  **Summary**: one sentence
  **Timeline**: key events in order
  **Likely Root Cause**: your assessment with confidence (e.g. "High / Medium / Low")
  **Supporting Evidence**: cite specific [N] references
  **Recommended Actions**: concrete next steps
"""

    def build_prompt(self, question: str, documents: List[Document]) -> str:
        if not documents:
            evidence = "(no relevant evidence found — answer based on general SRE knowledge)"
        else:
            parts = [f"[{i+1}] {doc.source}\n{doc.content}" for i, doc in enumerate(documents)]
            evidence = "\n\n".join(parts)

        return self.RCA_PROMPT_TEMPLATE.format(evidence=evidence, question=question)

    def parse_response(self, raw_answer: str, documents: List[Document]) -> CitedResponse:
        """Extract citation references [N] from the LLM answer and map to sources."""
        cited_indices = {int(m) - 1 for m in re.findall(r"\[(\d+)\]", raw_answer)}
        cited_sources = [
            documents[i].source
            for i in sorted(cited_indices)
            if 0 <= i < len(documents)
        ]
        return CitedResponse(
            answer=raw_answer,
            documents=documents,
            cited_sources=cited_sources,
        )
