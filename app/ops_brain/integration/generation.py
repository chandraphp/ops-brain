from __future__ import annotations

import ast
import hashlib
import threading
import uuid
from dataclasses import dataclass
from typing import Any, Dict, Iterable, Mapping



@dataclass(frozen=True)
class GenerationProposal:
    strategy: str
    proposal: Dict[str, Any]
    generated_code: str | None = None
    rationale: str = ""


class AdapterGenerationPlanner:
    """Deterministic strategy selection; no model calls or live network access."""

    def plan(self, spec: Mapping[str, Any]) -> GenerationProposal:
        protocol = str(spec.get("protocol", "")).lower()
        provider = str(spec.get("provider", "")).lower()
        response_format = str(spec.get("response_format", "json")).lower()

        if provider in {"splunk", "splunk-compatible"}:
            return GenerationProposal(
                strategy="existing",
                proposal=self._declarative_config(spec),
                rationale="A compatible existing adapter protocol can satisfy this request",
            )

        if protocol in {"http", "https", "json-http", "rest"} and response_format == "json":
            return GenerationProposal(
                strategy="declarative",
                proposal=self._declarative_config(spec),
                rationale="HTTP JSON fields and sample responses support declarative mapping",
            )

        return GenerationProposal(
            strategy="code_proposal",
            proposal={"status": "unsupported_declaratively", "spec": dict(spec)},
            generated_code=None,
            rationale="The protocol cannot be represented safely by the declarative transport",
        )

    @staticmethod
    def _declarative_config(spec: Mapping[str, Any]) -> Dict[str, Any]:
        http = spec.get("http", {})
        auth = spec.get("authentication", {})
        responses = spec.get("sample_responses", [])
        first = responses[0] if responses else {}
        mapping = first.get("mapping", {}) if isinstance(first, dict) else {}

        discovered_mapping = {}
        discovered_records_path = None
        sample_fixture = spec.get("sample_fixture")
        if isinstance(sample_fixture, dict):
            from .schema_discovery import SchemaDiscovery

            discovery = SchemaDiscovery().discover(sample_fixture)
            discovered_records_path = discovery.records_path
            for proposal in discovery.mapping_proposals:
                if proposal.ambiguity_status == "unambiguous" and proposal.canonical_field != "records_path":
                    path = proposal.candidate_path or ""
                    leaf = path.rsplit("[].", 1)[-1] if "[]." in path else path
                    discovered_mapping[proposal.canonical_field] = leaf

        records_path = mapping.get("records_path", discovered_records_path or "items")
        return {
            "tenant_id": spec.get("tenant_id", "unknown"),
            "adapter_id": spec.get("adapter_id", "generated-adapter"),
            "base_url": http.get("base_url", ""),
            "allowed_hosts": list(http.get("allowed_hosts", [])),
            "method": str(http.get("method", "GET")).upper(),
            "auth_secret_ref": auth.get("secret_ref"),
            "search_path": http.get("search_path", "/"),
            "query_params": spec.get("query_params", {}),
            "records_path": records_path,
            "mapping": {
                "timestamp": mapping.get("timestamp", discovered_mapping.get("timestamp")),
                "message": mapping.get("message", discovered_mapping.get("message")),
                "severity": mapping.get("severity", discovered_mapping.get("severity")),
                "service": mapping.get("service", discovered_mapping.get("service")),
                "trace_id": mapping.get("trace_id", discovered_mapping.get("trace_id")),
                "source_record_id": mapping.get("source_record_id", discovered_mapping.get("source_record_id")),
            },
            "declared_capabilities": list(spec.get("required_capabilities", ["log.search"])),
        }


@dataclass(frozen=True)
class CodeValidationResult:
    status: str
    blockers: list[str]


class GeneratedCodeValidator:
    """Static-only generated-code validator. It never imports or executes code."""

    _blocked_import_roots = {"subprocess", "socket", "requests", "urllib", "http", "os", "sys"}
    _blocked_calls = {"exec", "eval", "compile", "open", "system", "Popen", "run", "send"}

    def validate(self, code: str) -> CodeValidationResult:
        blockers: list[str] = []
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return CodeValidationResult("rejected", [f"Syntax error: {exc.msg}"])

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] in self._blocked_import_roots:
                        blockers.append(f"blocked import: {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                root = (node.module or "").split(".")[0]
                if root in self._blocked_import_roots:
                    blockers.append(f"blocked import: {node.module}")
            elif isinstance(node, ast.Call):
                name = None
                if isinstance(node.func, ast.Name):
                    name = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    name = node.func.attr
                if name in self._blocked_calls:
                    blockers.append(f"blocked call: {name}")

        if "subprocess" in code:
            blockers.append("blocked import: subprocess")

        if blockers:
            return CodeValidationResult("rejected", list(dict.fromkeys(blockers)))
        return CodeValidationResult("validated", [])


@dataclass(frozen=True)
class ApprovalRecord:
    approval_id: str
    tenant_id: str
    adapter_id: str
    environment: str
    code_hash: str
    capabilities: list[str]
    adapter_version: str
    status: str
    validated: bool = False


class GenerationApprovalStore:
    """In-memory approval lifecycle for offline adapter proposals."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: Dict[str, ApprovalRecord] = {}

    def propose(
        self,
        tenant_id: str,
        adapter_id: str,
        environment: str,
        code: str,
        capabilities: Iterable[str],
        adapter_version: str,
    ) -> ApprovalRecord:
        approval_id = str(uuid.uuid4())
        code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
        record = ApprovalRecord(
            approval_id=approval_id,
            tenant_id=tenant_id,
            adapter_id=adapter_id,
            environment=environment,
            code_hash=code_hash,
            capabilities=list(capabilities),
            adapter_version=adapter_version,
            status="proposed",
        )
        with self._lock:
            self._records[approval_id] = record
        return record

    def validate(self, approval_id: str) -> ApprovalRecord:
        with self._lock:
            record = self._records[approval_id]
            record = ApprovalRecord(
                **{**record.__dict__, "status": "validated", "validated": True}
            )
            self._records[approval_id] = record
            return record

    def approve(self, approval_id: str, tenant_id: str) -> ApprovalRecord:
        with self._lock:
            record = self._records[approval_id]
            if record.tenant_id != tenant_id:
                raise PermissionError("Cross-tenant approval is denied")
            if not record.validated:
                raise ValueError("Approval requires a validated adapter")
            record = ApprovalRecord(
                **{**record.__dict__, "status": "approved"}
            )
            self._records[approval_id] = record
            return record

    def activate(
        self,
        approval_id: str,
        tenant_id: str,
        code_hash: str | None = None,
        activation_environment: str = "offline",
    ) -> ApprovalRecord:
        with self._lock:
            record = self._records[approval_id]
            if record.tenant_id != tenant_id:
                raise PermissionError("Cross-tenant activation is denied")
            if activation_environment != "offline":
                raise PermissionError("Production activation is not available in Phase 5A")
            if record.status not in {"approved"}:
                raise PermissionError("Activation requires approval")
            if code_hash is not None and code_hash != record.code_hash:
                record = ApprovalRecord(
                    **{**record.__dict__, "status": "awaiting_approval", "validated": False}
                )
                self._records[approval_id] = record
                return record
            record = ApprovalRecord(**{**record.__dict__, "status": "activated"})
            self._records[approval_id] = record
            return record


@dataclass(frozen=True)
class GenerationReservation:
    reserved: bool
    exhaustion_reason: str | None = None


class GenerationBudget:
    def __init__(self, max_model_calls: int = 4, max_input_tokens: int = 5000):
        self.max_model_calls = max_model_calls
        self.max_input_tokens = max_input_tokens
        self.model_calls = 0
        self.input_tokens = 0

    def reserve_model_call(self, input_tokens: int = 0) -> GenerationReservation:
        if self.model_calls + 1 > self.max_model_calls:
            return GenerationReservation(False, "model_calls")
        if self.input_tokens + input_tokens > self.max_input_tokens:
            return GenerationReservation(False, "input_tokens")
        self.model_calls += 1
        self.input_tokens += input_tokens
        return GenerationReservation(True)


@dataclass(frozen=True)
class SandboxResult:
    status: str
    reason: str


class GeneratedCodeSandbox:
    """No-op offline safety gate. It never launches a subprocess or executes code."""

    def execute(self, code: str) -> SandboxResult:
        return SandboxResult(
            status="not_executed",
            reason="No secure offline sandbox runtime is configured",
        )
