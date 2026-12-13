from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping


_TIMESTAMP_NAMES = ("timestamp", "time", "created", "createdat", "eventtime", "occurred", "updated")
_MESSAGE_NAMES = ("message", "text", "description", "detail", "msg")
_SEVERITY_NAMES = ("severity", "level", "priority", "status")
_SERVICE_NAMES = ("service", "application", "app", "component", "host")
_TRACE_NAMES = ("trace", "traceid", "traceidentifier", "correlation", "requestid")
_SOURCE_ID_NAMES = ("id", "uid", "recordid", "eventid", "sourceid")
_SENSITIVE_NAMES = ("authorization", "password", "secret", "token", "api_key", "apikey", "credential")


@dataclass(frozen=True)
class MappingProposal:
    canonical_field: str
    candidate_path: str | None
    detection_method: str
    sample_coverage: str
    ambiguity_status: str
    validation_status: str
    required: bool = False


@dataclass(frozen=True)
class SchemaDiscoveryResult:
    mapping_proposals: list[MappingProposal]
    records_path: str | None
    redacted_sample: Any
    issues: list[str]


@dataclass(frozen=True)
class IntegrationQualityReport:
    required_field_coverage: tuple[int, int]
    optional_field_coverage: tuple[int, int]
    timestamp_valid_count: tuple[int, int]
    provenance_complete_count: tuple[int, int]
    verified_capabilities: tuple[int, int]
    pagination_validated: bool
    error_handling_validated: bool

    @staticmethod
    def _percentage(numerator: int, denominator: int) -> float:
        if denominator == 0:
            return 0.0
        return round(numerator * 100.0 / denominator, 2)

    def to_dict(self) -> dict[str, Any]:
        def metric(value: tuple[int, int]) -> dict[str, Any]:
            return {
                "numerator": value[0],
                "denominator": value[1],
                "percentage": self._percentage(value[0], value[1]),
            }

        return {
            "required_field_coverage": metric(self.required_field_coverage),
            "optional_field_coverage": metric(self.optional_field_coverage),
            "timestamp_validity": metric(self.timestamp_valid_count),
            "provenance_completeness": metric(self.provenance_complete_count),
            "capability_verification": metric(self.verified_capabilities),
            "pagination_validation": "passed" if self.pagination_validated else "failed",
            "error_handling_validation": "passed" if self.error_handling_validated else "failed",
        }


@dataclass(frozen=True)
class AdapterTemplate:
    tenant_id: str
    template_id: str
    protocol: str
    response_structure: str
    field_mappings: dict[str, str]
    pagination_strategy: str
    required_capabilities: list[str]
    validation_version: str


class AdapterTemplateRegistry:
    def __init__(self) -> None:
        self._templates: dict[str, dict[str, AdapterTemplate]] = {}

    def register(self, template: AdapterTemplate) -> None:
        self._templates.setdefault(template.tenant_id, {})[template.template_id] = template

    def match(
        self,
        tenant_id: str,
        response_structure: str,
        field_mappings: Mapping[str, str],
    ) -> AdapterTemplate | None:
        matches = []
        for template in self._templates.get(tenant_id, {}).values():
            if template.response_structure != response_structure:
                continue
            if template.field_mappings == dict(field_mappings):
                matches.append(template)
        if not matches:
            return None
        return sorted(matches, key=lambda template: template.template_id)[0]


class SchemaDiscovery:
    """Deterministic JSON schema discovery with explicit ambiguity and limits."""

    def __init__(
        self,
        max_json_depth: int = 8,
        max_records: int = 100,
        max_sample_size: int = 2_000_000,
    ):
        self.max_json_depth = max_json_depth
        self.max_records = max_records
        self.max_sample_size = max_sample_size

    def discover(self, fixture: Mapping[str, Any]) -> SchemaDiscoveryResult:
        redacted = self._redact(fixture, 0)
        issue_limit = None
        if len(str(fixture)) > self.max_sample_size:
            issue_limit = "Sample exceeds maximum size"

        records_path, records = self._find_records(redacted)
        proposals: list[MappingProposal] = []

        proposals.append(self._find_field(
            canonical_field="records_path",
            names=("events", "items", "records", "results"),
            records_path=records_path,
            records=records,
            required=True,
        ))

        field_names = self._field_names(records)
        proposals.append(self._proposal_for_names("timestamp", _TIMESTAMP_NAMES, field_names, records, records_path, True))
        proposals.append(self._proposal_for_names("message", _MESSAGE_NAMES, field_names, records, records_path, True))
        proposals.append(self._proposal_for_names("severity", _SEVERITY_NAMES, field_names, records, records_path, False))
        proposals.append(self._proposal_for_names("service", _SERVICE_NAMES, field_names, records, records_path, False))
        proposals.append(self._proposal_for_names("trace_id", _TRACE_NAMES, field_names, records, records_path, False))
        proposals.append(self._proposal_for_names("source_record_id", _SOURCE_ID_NAMES, field_names, records, records_path, False))

        issues = []
        if issue_limit:
            issues.append(issue_limit)
        for proposal in proposals:
            if proposal.required and proposal.candidate_path is None:
                issues.append(f"Missing required mapping: {proposal.canonical_field}")

        return SchemaDiscoveryResult(
            mapping_proposals=proposals,
            records_path=records_path,
            redacted_sample=redacted,
            issues=issues,
        )

    def _find_records(self, document: Any) -> tuple[str | None, list[dict[str, Any]]]:
        candidates: list[tuple[str, list[dict[str, Any]]]] = []

        def walk(value: Any, path: str, depth: int) -> None:
            if depth > self.max_json_depth:
                return
            if isinstance(value, dict):
                for key, child in value.items():
                    child_path = f"{path}.{key}" if path else key
                    if isinstance(child, list) and child:
                        dict_records = [item for item in child[:self.max_records] if isinstance(item, dict)]
                        if dict_records:
                            candidates.append((child_path, dict_records))
                    walk(child, child_path, depth + 1)
            elif isinstance(value, list):
                for index, child in enumerate(value[:self.max_records]):
                    walk(child, f"{path}[]", depth + 1)

        walk(document, "", 0)
        if not candidates:
            return None, []

        candidates.sort(key=lambda item: (len(item[1]), item[0]), reverse=True)
        chosen_path, chosen_records = candidates[0]
        if len(chosen_path) >= 2:
            chosen_path = chosen_path
        return chosen_path, chosen_records

    def _field_names(self, records: Iterable[dict[str, Any]]) -> list[str]:
        names: list[str] = []

        def walk(record: Any, prefix: str = "") -> None:
            if isinstance(record, dict):
                for key, value in record.items():
                    path = f"{prefix}.{key}" if prefix else key
                    names.append(path)
                    if isinstance(value, dict):
                        walk(value, path)

        for record in records:
            walk(record)
        return names

    def _normalized_name(self, path: str) -> str:
        leaf = path.rsplit(".", 1)[-1].lower()
        normalized = "".join(character for character in leaf if character.isalnum())
        return normalized

    def _proposal_for_names(
        self,
        canonical_field: str,
        aliases: tuple[str, ...],
        field_names: list[str],
        records: list[dict[str, Any]],
        records_path: str | None,
        required: bool,
    ) -> MappingProposal:
        candidates = []
        for path in field_names:
            normalized = self._normalized_name(path)
            if normalized in aliases:
                candidates.append(path)

        unique = list(dict.fromkeys(candidates))
        if len(unique) == 1:
            candidate_path = unique[0]
            full_path = f"{records_path}[].{candidate_path}" if records_path else candidate_path
            return MappingProposal(
                canonical_field=canonical_field,
                candidate_path=full_path,
                detection_method="field-name-alias",
                sample_coverage=f"matched 1 of {len(field_names)} observed fields",
                ambiguity_status="unambiguous",
                validation_status="pending",
                required=required,
            )

        if len(unique) > 1:
            candidate_path = unique[0]
            full_path = f"{records_path}[].{candidate_path}" if records_path else candidate_path
            return MappingProposal(
                canonical_field=canonical_field,
                candidate_path=full_path,
                detection_method="multiple-field-name-aliases",
                sample_coverage=f"matched {len(unique)} of {len(field_names)} observed fields",
                ambiguity_status="ambiguous",
                validation_status="pending",
                required=required,
            )

        return MappingProposal(
            canonical_field=canonical_field,
            candidate_path=None,
            detection_method="field-name-alias",
            sample_coverage="matched 0 observed fields",
            ambiguity_status="missing",
            validation_status="pending",
            required=required,
        )

    def _find_field(
        self,
        canonical_field: str,
        names: tuple[str, ...],
        records_path: str | None,
        records: list[dict[str, Any]],
        required: bool,
    ) -> MappingProposal:
        if records_path:
            return MappingProposal(
                canonical_field=canonical_field,
                candidate_path=records_path,
                detection_method="array-discovery",
                sample_coverage=f"{len(records)} records",
                ambiguity_status="unambiguous",
                validation_status="pending",
                required=required,
            )
        return MappingProposal(
            canonical_field=canonical_field,
            candidate_path=None,
            detection_method="array-discovery",
            sample_coverage="0 records",
            ambiguity_status="missing",
            validation_status="pending",
            required=required,
        )

    def _redact(self, value: Any, depth: int) -> Any:
        if depth > self.max_json_depth:
            return "[DEPTH_LIMIT]"
        if isinstance(value, dict):
            return {
                key: "[REDACTED]" if any(name in str(key).lower() for name in _SENSITIVE_NAMES)
                else self._redact(child, depth + 1)
                for key, child in value.items()
            }
        if isinstance(value, list):
            return [self._redact(child, depth + 1) for child in value[:self.max_records]]
        return value
