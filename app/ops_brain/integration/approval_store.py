from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable


@dataclass(frozen=True)
class ApprovalRecord:
    approval_id: str
    tenant_id: str
    adapter_id: str
    environment: str
    code_hash: str
    approved_capabilities: list[str]
    adapter_version: str
    expires_at: str
    status: str = "proposed"


class SQLiteApprovalStore:
    """Persistent exact-hash approval records for tenant adapters."""

    def __init__(self, database: str | Path):
        self.database = str(database)
        self._lock = threading.RLock()
        if self.database != ":memory:":
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        with self._lock:
            if self.database == ":memory:":
                if not hasattr(self, "_memory_connection"):
                    self._memory_connection = sqlite3.connect(":memory:", check_same_thread=False)
                return self._memory_connection
            return sqlite3.connect(self.database)

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS adapter_approvals (
                    approval_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    adapter_id TEXT NOT NULL,
                    environment TEXT NOT NULL,
                    code_hash TEXT NOT NULL,
                    approved_capabilities TEXT NOT NULL,
                    adapter_version TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    status TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS adapter_contract_validations (
                    tenant_id TEXT NOT NULL,
                    adapter_id TEXT NOT NULL,
                    artifact_hash TEXT NOT NULL,
                    adapter_version TEXT NOT NULL,
                    validated_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    verified_capabilities TEXT NOT NULL,
                    validation_version TEXT NOT NULL,
                    PRIMARY KEY (tenant_id, adapter_id, artifact_hash, adapter_version)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS adapter_artifacts (
                    tenant_id TEXT NOT NULL,
                    adapter_id TEXT NOT NULL,
                    adapter_version TEXT NOT NULL,
                    artifact_hash TEXT NOT NULL,
                    canonical_json TEXT NOT NULL,
                    PRIMARY KEY (tenant_id, adapter_id, adapter_version)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS adapter_approval_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL,
                    approval_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    occurred_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS adapter_validation_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL,
                    adapter_id TEXT NOT NULL,
                    artifact_hash TEXT NOT NULL,
                    adapter_version TEXT NOT NULL,
                    validated_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    verified_capabilities TEXT NOT NULL,
                    validation_version TEXT NOT NULL
                )
            """)
            for table in ("adapter_artifacts", "adapter_approval_events", "adapter_validation_events"):
                for operation in ("UPDATE", "DELETE"):
                    connection.execute(f"""
                        CREATE TRIGGER IF NOT EXISTS {table}_no_{operation.lower()}
                        BEFORE {operation} ON {table}
                        BEGIN SELECT RAISE(ABORT, 'immutable audit or artifact record'); END
                    """)

    @staticmethod
    def _record_event(connection, tenant_id: str, approval_id: str, event_type: str) -> None:
        connection.execute(
            "INSERT INTO adapter_approval_events (tenant_id, approval_id, event_type, occurred_at) VALUES (?, ?, ?, ?)",
            (tenant_id, approval_id, event_type, datetime.now(timezone.utc).isoformat()),
        )

    @staticmethod
    def canonical_artifact(config, adapter_version: str) -> tuple[str, str]:
        from .onboarding import OnboardingConfig

        if type(config) is not OnboardingConfig or not adapter_version or adapter_version == "unknown":
            raise PermissionError("Unsupported adapter artifact or version")
        canonical = json.dumps(
            {"config": asdict(config), "adapter_version": adapter_version},
            sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False,
        )
        return canonical, hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def validate_artifact(self, config, adapter_version: str, capabilities: Iterable[str], fixture):
        from .contract_validation import AdapterContractValidator
        from .generation import GenerationProposal
        from .onboarding import OnboardingConfig

        canonical, artifact_hash = self.canonical_artifact(config, adapter_version)
        artifact = json.loads(canonical)
        snapshot = OnboardingConfig.from_dict(artifact["config"])
        if self.canonical_artifact(snapshot, adapter_version)[0] != canonical:
            raise PermissionError("Adapter configuration is not canonical")
        required = sorted(set(capabilities))
        spec = {"tenant_id": snapshot.tenant_id, "adapter_id": snapshot.adapter_id,
                "required_capabilities": required}
        report = AdapterContractValidator().validate(
            spec, GenerationProposal(strategy="declarative", proposal=artifact["config"]), fixture,
        )
        if report.tenant_id != snapshot.tenant_id or report.adapter_id != snapshot.adapter_id:
            raise PermissionError("Contract validation identity mismatch")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT artifact_hash, canonical_json FROM adapter_artifacts WHERE tenant_id = ? AND adapter_id = ? AND adapter_version = ?",
                (snapshot.tenant_id, snapshot.adapter_id, adapter_version),
            ).fetchone()
            if existing is not None and existing != (artifact_hash, canonical):
                raise PermissionError("Artifact version is immutable")
            connection.execute(
                "INSERT OR IGNORE INTO adapter_artifacts VALUES (?, ?, ?, ?, ?)",
                (snapshot.tenant_id, snapshot.adapter_id, adapter_version, artifact_hash, canonical),
            )
            validation = (snapshot.tenant_id, snapshot.adapter_id, artifact_hash, adapter_version,
                          datetime.now(timezone.utc).isoformat(), report.status,
                          json.dumps(report.verified_capabilities, sort_keys=True), "fixture-validator-v1")
            connection.execute("INSERT INTO adapter_validation_events (tenant_id, adapter_id, artifact_hash, adapter_version, validated_at, status, verified_capabilities, validation_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", validation)
            connection.execute("""
                INSERT INTO adapter_contract_validations VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (tenant_id, adapter_id, artifact_hash, adapter_version)
                DO UPDATE SET validated_at=excluded.validated_at, status=excluded.status,
                    verified_capabilities=excluded.verified_capabilities,
                    validation_version=excluded.validation_version
            """, validation)
        return artifact_hash, report

    def propose(
        self,
        tenant_id: str,
        adapter_id: str,
        environment: str,
        code_hash: str,
        approved_capabilities: Iterable[str],
        adapter_version: str,
        expires_at: str,
    ) -> ApprovalRecord:
        import uuid

        record = ApprovalRecord(
            approval_id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            adapter_id=adapter_id,
            environment=environment,
            code_hash=code_hash,
            approved_capabilities=list(approved_capabilities),
            adapter_version=adapter_version,
            expires_at=expires_at,
        )
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO adapter_approvals
                (approval_id, tenant_id, adapter_id, environment, code_hash,
                 approved_capabilities, adapter_version, expires_at, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                record.approval_id,
                tenant_id,
                adapter_id,
                environment,
                code_hash,
                json.dumps(record.approved_capabilities),
                adapter_version,
                expires_at,
                "proposed",
            ))
            self._record_event(connection, tenant_id, record.approval_id, "proposed")
        return ApprovalRecord(**{**record.__dict__, "status": "proposed"})

    def get(self, tenant_id: str, approval_id: str) -> ApprovalRecord | None:
        with self._lock, self._connect() as connection:
            row = connection.execute("""
                SELECT approval_id, tenant_id, adapter_id, environment, code_hash,
                       approved_capabilities, adapter_version, expires_at, status
                FROM adapter_approvals
                WHERE tenant_id = ? AND approval_id = ?
            """, (tenant_id, approval_id)).fetchone()
        if row is None:
            return None
        return ApprovalRecord(
            approval_id=row[0], tenant_id=row[1], adapter_id=row[2], environment=row[3],
            code_hash=row[4], approved_capabilities=json.loads(row[5]) if row[5] else [], adapter_version=row[6],
            expires_at=row[7], status=row[8],
        )

    def approve(self, approval_id: str, tenant_id: str) -> ApprovalRecord:
        with self._lock, self._connect() as connection:
            cursor = connection.execute("UPDATE adapter_approvals SET status = 'approved' WHERE approval_id = ? AND tenant_id = ? AND status IN ('proposed', 'validated')", (approval_id, tenant_id))
            if cursor.rowcount != 1:
                raise PermissionError("Approval cannot be approved")
            self._record_event(connection, tenant_id, approval_id, "approved")
        record = self.get(tenant_id, approval_id)
        assert record is not None
        return record

    def revoke(self, approval_id: str, tenant_id: str) -> ApprovalRecord:
        with self._lock, self._connect() as connection:
            cursor = connection.execute("UPDATE adapter_approvals SET status = 'revoked' WHERE approval_id = ? AND tenant_id = ?", (approval_id, tenant_id))
            if cursor.rowcount != 1:
                raise PermissionError("Approval not found")
            self._record_event(connection, tenant_id, approval_id, "revoked")
        record = self.get(tenant_id, approval_id)
        assert record is not None
        return record

    @staticmethod
    def approval_fingerprint(record: ApprovalRecord) -> str:
        encoded = json.dumps(asdict(record), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    def authorize_execution(
        self, approval_id: str, tenant_id: str, adapter_id: str, environment: str,
        adapter_version: str, canonical: str, capabilities: Iterable[str], fingerprint: str,
    ) -> None:
        artifact_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        with self._lock, self._connect() as connection:
            row = connection.execute("""
                SELECT a.status, a.expires_at, a.approved_capabilities,
                       f.canonical_json, v.status, v.verified_capabilities, v.validation_version
                FROM adapter_approvals a
                JOIN adapter_artifacts f ON f.tenant_id = a.tenant_id
                    AND f.adapter_id = a.adapter_id AND f.adapter_version = a.adapter_version
                    AND f.artifact_hash = a.code_hash
                JOIN adapter_contract_validations v ON v.tenant_id = a.tenant_id
                    AND v.adapter_id = a.adapter_id AND v.adapter_version = a.adapter_version
                    AND v.artifact_hash = a.code_hash
                WHERE a.approval_id = ? AND a.tenant_id = ? AND a.adapter_id = ?
                    AND a.environment = ? AND a.adapter_version = ? AND a.code_hash = ?
            """, (approval_id, tenant_id, adapter_id, environment, adapter_version, artifact_hash)).fetchone()
        try:
            expires = datetime.fromisoformat(row[1].replace("Z", "+00:00")) if row else None
            requested = set(capabilities)
            current = ApprovalRecord(
                approval_id, tenant_id, adapter_id, environment, artifact_hash,
                json.loads(row[2]), adapter_version, row[1], row[0],
            ) if row else None
            valid = (row is not None and row[0] == "activated" and row[3] == canonical
                     and row[4] == "validated" and row[6] == "fixture-validator-v1"
                     and current is not None and self.approval_fingerprint(current) == fingerprint
                     and expires is not None and expires.tzinfo is not None
                     and expires > datetime.now(timezone.utc)
                     and requested.issubset(json.loads(row[2]))
                     and requested.issubset(json.loads(row[5])))
        except (TypeError, ValueError):
            valid = False
        if not valid:
            raise PermissionError("Adapter approval, artifact, or validation is no longer valid")

    def activate(
        self,
        approval_id: str,
        tenant_id: str,
        environment: str,
        artifact_hash: str,
        contract_validation_passed: bool,
        approved_capabilities: Iterable[str] | None = None,
        adapter_id: str | None = None,
        adapter_version: str | None = None,
        on_activate: Callable[[], None] | None = None,
    ) -> ApprovalRecord:
        with self._lock:
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                row = connection.execute("SELECT approval_id, tenant_id, adapter_id, environment, code_hash, approved_capabilities, adapter_version, expires_at, status FROM adapter_approvals WHERE tenant_id = ? AND approval_id = ?", (tenant_id, approval_id)).fetchone()
                if row is None:
                    raise PermissionError("Approval not found")
                record = ApprovalRecord(
                    approval_id=row[0], tenant_id=row[1], adapter_id=row[2],
                    environment=row[3], code_hash=row[4],
                    approved_capabilities=json.loads(row[5]), adapter_version=row[6],
                    expires_at=row[7], status=row[8],
                )
                if record.status == "revoked":
                    raise PermissionError("Approval is revoked")
                if record.status != "approved":
                    raise PermissionError("Approval is not approved")
                if record.environment != environment:
                    raise PermissionError("Approval environment mismatch")
                if record.code_hash != artifact_hash:
                    raise PermissionError("Approval artifact hash mismatch")
                if adapter_id is not None and record.adapter_id != adapter_id:
                    raise PermissionError("Approval adapter mismatch")
                if adapter_version is not None and record.adapter_version != adapter_version:
                    raise PermissionError("Approval adapter version mismatch")
                try:
                    expires = datetime.fromisoformat(record.expires_at.replace("Z", "+00:00"))
                except ValueError as exc:
                    raise PermissionError("Approval expiry is invalid") from exc
                if expires.tzinfo is None or expires.astimezone(timezone.utc) <= datetime.now(timezone.utc):
                    raise PermissionError("Approval is expired or has invalid timezone")
                if approved_capabilities is not None and set(approved_capabilities) - set(record.approved_capabilities):
                    raise PermissionError("Unauthorized capability in activation")
                artifact = connection.execute("""
                    SELECT artifact_hash, canonical_json FROM adapter_artifacts
                    WHERE tenant_id = ? AND adapter_id = ? AND adapter_version = ?
                """, (tenant_id, record.adapter_id, record.adapter_version)).fetchone()
                if (artifact is None or artifact[0] != record.code_hash
                        or hashlib.sha256(artifact[1].encode("utf-8")).hexdigest() != record.code_hash):
                    raise PermissionError("Persisted artifact does not match approval")
                validation = connection.execute("""
                    SELECT status, verified_capabilities, validation_version FROM adapter_contract_validations
                    WHERE tenant_id = ? AND adapter_id = ? AND artifact_hash = ? AND adapter_version = ?
                """, (tenant_id, record.adapter_id, record.code_hash, record.adapter_version)).fetchone()
                if validation is None or validation[0] != "validated" or validation[2] != "fixture-validator-v1" or (
                    approved_capabilities is not None
                    and not set(approved_capabilities).issubset(json.loads(validation[1]))
                ):
                    raise PermissionError("Persisted contract validation is required")
                if on_activate is None:
                    raise PermissionError("Registry activation is required")
                cursor = connection.execute("""
                    UPDATE adapter_approvals
                    SET status = 'activated'
                    WHERE approval_id = ? AND tenant_id = ? AND status = 'approved'
                      AND code_hash = ? AND environment = ?
                """, (approval_id, tenant_id, artifact_hash, environment))
                if cursor.rowcount != 1:
                    raise PermissionError("Approval activation changed or is already active")
                self._record_event(connection, tenant_id, approval_id, "activated")
                on_activate()
            return ApprovalRecord(**{**record.__dict__, "status": "activated"})

    def validate(self, approval_id: str, tenant_id: str, code_hash: str) -> ApprovalRecord:
        record = self.get(tenant_id, approval_id)
        if record is None:
            raise PermissionError("Approval not found")
        if record.code_hash != code_hash:
            raise PermissionError("Approval hash mismatch")
        with self._lock, self._connect() as connection:
            cursor = connection.execute("UPDATE adapter_approvals SET status = 'validated' WHERE approval_id = ? AND tenant_id = ? AND code_hash = ? AND status = 'proposed'", (approval_id, tenant_id, code_hash))
            if cursor.rowcount != 1:
                raise PermissionError("Approval cannot be validated")
            self._record_event(connection, tenant_id, approval_id, "validated")
        return ApprovalRecord(**{**record.__dict__, "status": "validated"})
