from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class InvestigationBudget:
    max_adapter_calls: int = 10
    max_log_records: int = 2000
    max_pages: int = 10
    max_response_bytes: int = 5_000_000
    max_duration_seconds: float = 180.0


@dataclass(frozen=True)
class InvestigationReservation:
    reserved: bool
    reservation_id: str
    exhaustion_reason: str | None = None


@dataclass
class InvestigationUsage:
    adapter_calls: int = 0
    log_records: int = 0
    pages: int = 0
    response_bytes: int = 0
    duration_seconds: float = 0.0


@dataclass(frozen=True)
class QueryPlan:
    status: str
    tenant_id: str
    service: str
    earliest: str
    latest: str
    max_records: int
    max_pages: int
    max_duration_seconds: float


class InvestigationBudgetLedger:
    """Thread-safe tenant cumulative budget ledger for investigation collection."""

    def __init__(
        self,
        budget: InvestigationBudget,
        monotonic=time.monotonic,
    ):
        self.budget = budget
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._usage: Dict[str, InvestigationUsage] = {}
        self._reservations: Dict[str, tuple[str, InvestigationUsage]] = {}
        self._exhausted: set[str] = set()
        self._sequence = 0

    def reserve(
        self,
        tenant_id: str,
        operation_id: str,
        adapter_calls: int = 0,
        log_records: int = 0,
        pages: int = 0,
        response_bytes: int = 0,
        duration_seconds: float = 0.0,
    ) -> InvestigationReservation:
        with self._lock:
            usage = self._usage.setdefault(tenant_id, InvestigationUsage())
            reason = None
            if usage.adapter_calls + adapter_calls > self.budget.max_adapter_calls:
                reason = "adapter_calls"
            elif usage.log_records + log_records > self.budget.max_log_records:
                reason = "log_records"
            elif usage.pages + pages > self.budget.max_pages:
                reason = "pages"
            elif usage.response_bytes + response_bytes > self.budget.max_response_bytes:
                reason = "response_bytes"
            elif usage.duration_seconds + duration_seconds > self.budget.max_duration_seconds:
                reason = "duration"
            if reason:
                self._exhausted.add(tenant_id)
                return InvestigationReservation(False, "", reason)

            usage.adapter_calls += adapter_calls
            usage.log_records += log_records
            usage.pages += pages
            usage.response_bytes += response_bytes
            usage.duration_seconds += duration_seconds

            self._sequence += 1
            reservation_id = f"{operation_id}-{self._sequence}"
            reserved_usage = InvestigationUsage(
                adapter_calls=adapter_calls,
                log_records=log_records,
                pages=pages,
                response_bytes=response_bytes,
                duration_seconds=duration_seconds,
            )
            self._reservations[reservation_id] = (tenant_id, reserved_usage)
            return InvestigationReservation(True, reservation_id)

    def cancel(self, reservation_id: str) -> None:
        with self._lock:
            if reservation_id not in self._reservations:
                return
            tenant_id, reserved = self._reservations.pop(reservation_id)
            usage = self._usage.setdefault(tenant_id, InvestigationUsage())
            usage.adapter_calls -= reserved.adapter_calls
            usage.log_records -= reserved.log_records
            usage.pages -= reserved.pages
            usage.response_bytes -= reserved.response_bytes
            usage.duration_seconds -= reserved.duration_seconds

    def graceful_status(self, tenant_id: str) -> str:
        with self._lock:
            usage = self._usage.setdefault(tenant_id, InvestigationUsage())
            if tenant_id in self._exhausted:
                return "budget_exhausted"
            if (
                usage.adapter_calls >= self.budget.max_adapter_calls
                or usage.log_records >= self.budget.max_log_records
                or usage.pages >= self.budget.max_pages
                or usage.response_bytes >= self.budget.max_response_bytes
                or usage.duration_seconds >= self.budget.max_duration_seconds
            ):
                return "budget_exhausted"
            return "within_budget"


class QueryPlanner:
    """Deterministic bounded query planning with duplicate suppression."""

    def __init__(
        self,
        max_records: int = 2000,
        max_pages: int = 10,
        max_duration_seconds: float = 180.0,
    ):
        self.max_records = max_records
        self.max_pages = max_pages
        self.max_duration_seconds = max_duration_seconds
        self._seen: Dict[str, set[str]] = {}

    def plan(
        self,
        tenant_id: str,
        service: str,
        earliest: str,
        latest: str,
    ) -> QueryPlan:
        tenant_queries = self._seen.setdefault(tenant_id, set())
        key = f"{service}|{earliest}|{latest}"
        if key in tenant_queries:
            return QueryPlan("duplicate", tenant_id, service, earliest, latest, 0, 0, 0.0)
        tenant_queries.add(key)
        return QueryPlan(
            "planned",
            tenant_id,
            service,
            earliest,
            latest,
            self.max_records,
            self.max_pages,
            self.max_duration_seconds,
        )
