from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Iterable, List

from bedrock_core import Document, MockRetriever

from ..integration import AdapterRegistry, Capability
from ..integration.onboarding import CanonicalLogEvidence
from .rca_agent import RCAAgent


@dataclass(frozen=True)
class EvidenceQuality:
    state: str
    reason: str


@dataclass
class EvidenceValidationResult:
    status: str
    unknowns: List[str] = field(default_factory=list)


@dataclass
class EvidenceCollectionResult:
    status: str
    tenant_id: str
    documents: List[Document] = field(default_factory=list)
    unknowns: List[str] = field(default_factory=list)
    quality: EvidenceQuality = field(
        default_factory=lambda: EvidenceQuality("missing", "No evidence was collected")
    )


class EvidenceCollector:
    """Select adapters by capability and convert canonical evidence to Documents."""

    def __init__(
        self,
        registry: AdapterRegistry,
        max_records: int = 500,
        max_adapter_calls: int = 4,
    ):
        self.registry = registry
        self.max_records = max_records
        self.max_adapter_calls = max_adapter_calls

    def collect(
        self,
        *,
        tenant_id: str,
        required_capabilities: Iterable[Capability],
        query: dict[str, Any],
        execution_context: Any | None = None,
    ) -> EvidenceCollectionResult:
        documents: List[Document] = []
        unknowns: List[str] = []
        adapter_calls = 0

        for capability in required_capabilities:
            resolution = self.registry.resolve(tenant_id, capability)
            if resolution.status != "available":
                unknowns.append(f"Unsupported capability: {capability.value}")
                continue

            if adapter_calls >= self.max_adapter_calls:
                unknowns.append("Evidence collection stopped: adapter call limit reached")
                break

            adapter_calls += 1
            registration = resolution.adapter
            adapter_reservation = None
            if execution_context is not None:
                adapter_reservation = execution_context.reserve_adapter_call()
                if not adapter_reservation.reserved:
                    unknowns.append("Evidence collection stopped: adapter budget exhausted")
                    break
            if registration is None:
                unknowns.append(f"No adapter resolved for: {capability.value}")
                continue

            try:
                evidence = registration.execute(capability.value, **query)
                if execution_context is not None and adapter_reservation is not None:
                    execution_context.settle(adapter_reservation.reservation_id, 0, 0, None)
            except Exception:
                if execution_context is not None and adapter_reservation is not None:
                    execution_context.fail(adapter_reservation.reservation_id)
                raise
            for record in evidence:
                if not isinstance(record, CanonicalLogEvidence):
                    unknowns.append("Adapter returned an unsupported evidence type")
                    continue
                if record.tenant_id != tenant_id:
                    unknowns.append("Tenant mismatch: evidence was excluded")
                    continue
                documents.append(canonical_to_document(record))
                if len(documents) >= self.max_records:
                    unknowns.append("Evidence collection stopped: record limit reached")
                    break

        documents = deduplicate_documents(documents)
        if documents:
            return EvidenceCollectionResult(
                status="collected",
                tenant_id=tenant_id,
                documents=documents,
                unknowns=unknowns,
                quality=EvidenceQuality("verified_source", "Evidence came from a tenant-matched adapter"),
            )

        status = "unsupported" if unknowns and any("Unsupported" in item for item in unknowns) else "missing"
        return EvidenceCollectionResult(
            status=status,
            tenant_id=tenant_id,
            documents=[],
            unknowns=unknowns or ["No evidence was collected"],
        )


def canonical_to_document(record: CanonicalLogEvidence) -> Document:
    timestamp = record.original_timestamp or ""
    parts = [
        f"{timestamp} {record.service or 'unknown-service'}",
        f"{record.severity or 'unknown-severity'}",
        record.message or "missing message",
    ]
    if record.trace_id:
        parts.append(f"trace={record.trace_id}")

    source = (
        f"{record.source_id}:{record.adapter_version}:"
        f"{record.source_record_id or record.content_hash}:{timestamp}"
    )
    metadata = {
        "tenant_id": record.tenant_id,
        "source_id": record.source_id,
        "adapter_version": record.adapter_version,
        "source_record_id": record.source_record_id,
        "_time": timestamp,
        "observed_at": record.observed_at.isoformat() if record.observed_at else None,
        "collected_at": record.collected_at.isoformat(),
        "service": record.service,
        "severity": record.severity,
        "message": record.message,
        "trace_id": record.trace_id,
        "content_hash": record.content_hash,
        "query_reference": record.query_reference,
    }
    return Document(content=" | ".join(parts), source=source, score=1.0, metadata=metadata)


class EvidenceRCAService:
    """Adapter-backed evidence path that reuses the existing RCAAgent."""

    def __init__(self, agent: Any):
        self.agent = agent

    def investigate(self, question: str, evidence: Iterable[CanonicalLogEvidence]):
        retriever = MockRetriever()
        for record in evidence:
            retriever.add(canonical_to_document(record))
        rca = RCAAgent(retriever, self.agent)
        return rca.investigate(question)


def validate_report_evidence(
    *,
    tenant_id: str,
    evidence: Iterable[CanonicalLogEvidence],
    report_sources: Iterable[str],
) -> EvidenceValidationResult:
    valid_sources = {
        (
            f"{record.source_id}:{record.adapter_version}:"
            f"{record.source_record_id or record.content_hash}:"
            f"{record.original_timestamp or ''}"
        )
        for record in evidence
        if record.tenant_id == tenant_id
    }
    unknowns: List[str] = []
    for source in report_sources:
        if source not in valid_sources:
            unknowns.append(f"Unverified or cross-tenant evidence reference: {source}")
    if unknowns:
        return EvidenceValidationResult(status="invalid", unknowns=unknowns)
    return EvidenceValidationResult(status="valid")


def deduplicate_documents(documents: Iterable[Document]) -> List[Document]:
    unique: Dict[str, Document] = {}
    for document in documents:
        key = str(document.metadata.get("content_hash") or document.source)
        if key not in unique:
            unique[key] = document
    return list(unique.values())


@dataclass
class CorrelationResult:
    unique_evidence: List[CanonicalLogEvidence]
    duplicates: int
    conflicts: List[str]


def correlate_evidence(
    evidence: Iterable[CanonicalLogEvidence],
    time_window_seconds: int = 300,
) -> CorrelationResult:
    unique: Dict[str, CanonicalLogEvidence] = {}
    duplicates = 0
    conflicts: List[str] = []

    for record in evidence:
        key = record.source_record_id or record.content_hash
        identity = f"{record.source_id}:{key}"
        if identity in unique:
            duplicates += 1
            previous = unique[identity]
            if previous.message != record.message or previous.service != record.service:
                conflicts.append(f"Conflicting duplicate: {identity}")
            continue
        unique[identity] = record

    unique_records = list(unique.values())
    unique_records.sort(
        key=lambda item: item.observed_at or datetime.max.replace(tzinfo=item.collected_at.tzinfo)
    )
    return CorrelationResult(
        unique_evidence=unique_records,
        duplicates=duplicates,
        conflicts=conflicts,
    )


@dataclass(frozen=True)
class TimelineEvidenceEvent:
    timestamp: str
    service: str
    message: str
    severity: str
    source: str
    trace_id: str | None


class TimelineEvidenceBuilder:
    def build(self, evidence: Iterable[CanonicalLogEvidence]) -> List[TimelineEvidenceEvent]:
        events = [
            TimelineEvidenceEvent(
                timestamp=record.original_timestamp or "",
                service=record.service or "unknown-service",
                message=record.message or "missing message",
                severity=record.severity or "unknown",
                source=(
                    f"{record.source_id}:{record.adapter_version}:"
                    f"{record.source_record_id or record.content_hash}"
                ),
                trace_id=record.trace_id,
            )
            for record in evidence
            if record.original_timestamp
        ]
        events.sort(key=lambda event: event.timestamp)
        return events
