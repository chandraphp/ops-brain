from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass(frozen=True)
class Skill:
    """A versioned Ollama task with deterministic inputs and an explicit contract."""

    skill_id: str
    version: str
    purpose: str
    input_keys: List[str]
    output_contract: str
    instructions: str
    supported_models: List[str] = field(default_factory=lambda: ["*"])

    @property
    def full_id(self) -> str:
        return f"{self.skill_id}@{self.version}"

    def render(self, **kwargs: Any) -> str:
        missing = [key for key in self.input_keys if key not in kwargs]
        if missing:
            raise ValueError(f"Skill '{self.full_id}' missing inputs: {missing}")

        sections = [
            f"Skill: {self.full_id}",
            f"Purpose: {self.purpose}",
            "Instructions:\n" + self.instructions,
            "Output contract:\n" + self.output_contract,
        ]
        for key in self.input_keys:
            value = kwargs[key]
            sections.append(f"## {key}\n{value}")
        return "\n\n".join(sections)


class SkillRegistry:
    """Registry of internal tasks Ollama can perform in an RCA workflow."""

    def __init__(self) -> None:
        self._skills: Dict[str, Dict[str, Skill]] = {}

    def register(self, skill: Skill) -> None:
        self._skills.setdefault(skill.skill_id, {})[skill.version] = skill

    def get(self, skill_id: str, version: str = "latest") -> Skill:
        if skill_id not in self._skills:
            raise KeyError(f"No skill registered with id '{skill_id}'")
        versions = self._skills[skill_id]
        if version == "latest":
            version = max(versions)
        if version not in versions:
            raise KeyError(f"Skill '{skill_id}' has no version '{version}'")
        return versions[version]

    def list_skills(self) -> List[Skill]:
        return [
            skill
            for versions in self._skills.values()
            for skill in versions.values()
        ]


_DEFAULT_SKILL_REGISTRY = SkillRegistry()

_DEFAULT_SKILL_REGISTRY.register(Skill(
    skill_id="evidence_extract",
    version="v1",
    purpose="Extract only citations, timestamps, services, and claims supported by supplied evidence",
    input_keys=["evidence", "question"],
    instructions=(
        "Use only the supplied evidence. Do not infer a missing source, timestamp, service, or cause. "
        "Copy source identifiers exactly."
    ),
    output_contract=(
        'Return JSON with "claims" (array of evidence-backed claims), "services" (array), and '
        '"missing_sources" (array). Every claim must include source_refs and timestamp.'
    ),
))

_DEFAULT_SKILL_REGISTRY.register(Skill(
    skill_id="timeline_synth",
    version="v1",
    purpose="Build an ordered incident timeline from evidence",
    input_keys=["evidence", "question"],
    instructions=(
        "Sort events chronologically. Preserve source references and severity. "
        "Do not fill gaps. Mark uncertain ordering in unknowns."
    ),
    output_contract=(
        'Return JSON with "timeline" (ordered timestamp, host, message, level, source items) '
        'and "unknowns" (array).'
    ),
))

_DEFAULT_SKILL_REGISTRY.register(Skill(
    skill_id="rca_hypothesis",
    version="v1",
    purpose="Generate an evidence-bounded RCA hypothesis",
    input_keys=["timeline", "evidence", "question"],
    instructions=(
        "Answer only from the timeline and evidence. State a hypothesis, not a fact, when proof is absent. "
        "Use the unknown fields for missing deployment, payment, database, network, or dependency evidence. "
        "Do not claim a deployment caused the incident without direct temporal and configuration evidence."
    ),
    output_contract=(
        'Return JSON with "incident_summary", "root_cause", "affected_services", "confidence_basis", '
        'and "unknowns". Unknown or ambiguous fields must use an explicit unknown value.'
    ),
))

_DEFAULT_SKILL_REGISTRY.register(Skill(
    skill_id="unknown_check",
    version="v1",
    purpose="Identify unsupported conclusions and missing evidence before reporting",
    input_keys=["draft_report", "evidence"],
    instructions=(
        "Compare every root-cause claim and recommendation with supplied evidence. "
        "Reject invented services, severities, timestamps, correlations, and side-effect approvals."
    ),
    output_contract=(
        'Return JSON with "accepted" (boolean), "unsupported_claims" (array), '
        '"missing_evidence" (array), and "required_unknowns" (array).'
    ),
))

_DEFAULT_SKILL_REGISTRY.register(Skill(
    skill_id="recommendation_plan",
    version="v1",
    purpose="Produce safe, reversible investigation actions with evidence references",
    input_keys=["evidence", "question", "unknowns"],
    instructions=(
        "Prefer read-only checks and human-approved actions. Do not suggest credential changes, restarts, "
        "rollbacks, ticket updates, or infrastructure mutations unless explicitly approved."
    ),
    output_contract=(
        'Return JSON with "actions" (action, rationale, evidence_refs, approval_required, side_effect) items.'
    ),
))

_DEFAULT_SKILL_REGISTRY.register(Skill(
    skill_id="draft_review",
    version="v1",
    purpose="Determine whether an incident report is safe for an internal draft",
    input_keys=["report", "routing_rules"],
    instructions=(
        "Check affected services, severity, routing, customer, and unknowns against the routing rules. "
        "Block draft creation if severity is unknown or the report lacks a routable service."
    ),
    output_contract=(
        'Return JSON with "can_draft" (boolean), "group", "priority", "blockers" (array), and "review_required" (boolean).'
    ),
))


def get_skill_registry() -> SkillRegistry:
    return _DEFAULT_SKILL_REGISTRY
