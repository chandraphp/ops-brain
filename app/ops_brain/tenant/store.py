from __future__ import annotations

import json
import sqlite3
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List, Protocol


class TenantReportStore(Protocol):
    def put(self, tenant_id: str, report_id: str, report: Dict[str, Any]) -> None: ...

    def get(self, tenant_id: str, report_id: str) -> Dict[str, Any] | None: ...

    def list_ids(self, tenant_id: str) -> List[str]: ...

    def count(self, tenant_id: str) -> int: ...

    def delete(self, tenant_id: str, report_id: str) -> bool: ...

    def clear(self, tenant_id: str | None = None) -> None: ...


class InMemoryTenantReportStore:
    """Process-local tenant report store for tests and local development."""

    def __init__(self) -> None:
        self._reports: Dict[str, Dict[str, Dict[str, Any]]] = {}

    def put(self, tenant_id: str, report_id: str, report: Dict[str, Any]) -> None:
        tenant_reports = self._reports.setdefault(tenant_id, {})
        tenant_reports[report_id] = deepcopy(report)

    def get(self, tenant_id: str, report_id: str) -> Dict[str, Any] | None:
        report = self._reports.get(tenant_id, {}).get(report_id)
        return deepcopy(report) if report is not None else None

    def list_ids(self, tenant_id: str) -> List[str]:
        return list(self._reports.get(tenant_id, {}).keys())

    def count(self, tenant_id: str) -> int:
        return len(self._reports.get(tenant_id, {}))

    def delete(self, tenant_id: str, report_id: str) -> bool:
        tenant_reports = self._reports.get(tenant_id, {})
        if report_id not in tenant_reports:
            return False
        del tenant_reports[report_id]
        return True

    def clear(self, tenant_id: str | None = None) -> None:
        if tenant_id is None:
            self._reports.clear()
        else:
            self._reports.pop(tenant_id, None)


class SQLiteTenantReportStore:
    """Local persistent tenant report store; a PostgreSQL adapter can replace it."""

    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        self._memory_connection: sqlite3.Connection | None = None
        if self.database != ":memory:":
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        if self.database == ":memory:":
            self._memory_connection = sqlite3.connect(
                self.database,
                check_same_thread=False,
            )
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        return sqlite3.connect(self.database, check_same_thread=False)

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS tenant_reports (
                    tenant_id TEXT NOT NULL,
                    report_id TEXT NOT NULL,
                    report_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (tenant_id, report_id)
                )
            """)

    def put(self, tenant_id: str, report_id: str, report: Dict[str, Any]) -> None:
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO tenant_reports (tenant_id, report_id, report_json)
                VALUES (?, ?, ?)
                ON CONFLICT(tenant_id, report_id)
                DO UPDATE SET report_json = excluded.report_json,
                              updated_at = CURRENT_TIMESTAMP
            """, (tenant_id, report_id, json.dumps(report)))

    def get(self, tenant_id: str, report_id: str) -> Dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("""
                SELECT report_json
                FROM tenant_reports
                WHERE tenant_id = ? AND report_id = ?
            """, (tenant_id, report_id)).fetchone()
        return json.loads(row[0]) if row is not None else None

    def list_ids(self, tenant_id: str) -> List[str]:
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT report_id
                FROM tenant_reports
                WHERE tenant_id = ?
                ORDER BY updated_at ASC, report_id ASC
            """, (tenant_id,)).fetchall()
        return [row[0] for row in rows]

    def count(self, tenant_id: str) -> int:
        with self._connect() as connection:
            row = connection.execute("""
                SELECT COUNT(*) FROM tenant_reports WHERE tenant_id = ?
            """, (tenant_id,)).fetchone()
        return int(row[0]) if row is not None else 0

    def delete(self, tenant_id: str, report_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("""
                DELETE FROM tenant_reports
                WHERE tenant_id = ? AND report_id = ?
            """, (tenant_id, report_id))
        return cursor.rowcount > 0

    def clear(self, tenant_id: str | None = None) -> None:
        with self._connect() as connection:
            if tenant_id is None:
                connection.execute("DELETE FROM tenant_reports")
            else:
                connection.execute(
                    "DELETE FROM tenant_reports WHERE tenant_id = ?",
                    (tenant_id,),
                )
