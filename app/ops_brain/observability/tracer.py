from __future__ import annotations

import logging
import time
import uuid
from contextlib import contextmanager
from typing import Any, Generator, List, Optional

from .metrics import InvestigationMetrics, StageMetric

logger = logging.getLogger("ops_brain.observability")

# Optional OpenTelemetry — degrades gracefully if not installed
try:
    from opentelemetry import metrics as otel_metrics
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import ConsoleMetricExporter, PeriodicExportingMetricReader
    _HAS_OTEL = True
except ImportError:
    _HAS_OTEL = False


class PipelineTracer:
    """Instruments every stage of the investigation pipeline.

    Works without OpenTelemetry installed (logs to structured JSON).
    When OpenTelemetry is installed, also exports to any configured backend
    (Prometheus, Jaeger, Datadog, etc.) via the standard SDK.
    """

    def __init__(self, export_to_otel: bool = False):
        self._export = export_to_otel and _HAS_OTEL
        self._meter  = self._init_otel() if self._export else None
        self._history: List[InvestigationMetrics] = []

    def _init_otel(self):
        if not _HAS_OTEL:
            return None
        reader   = PeriodicExportingMetricReader(ConsoleMetricExporter())
        provider = MeterProvider(metric_readers=[reader])
        return provider.get_meter("ops-brain")

    def new_investigation(self, query: str) -> InvestigationMetrics:
        return InvestigationMetrics(
            investigation_id=str(uuid.uuid4())[:8],
            query=query,
        )

    @contextmanager
    def stage(
        self,
        metrics: InvestigationMetrics,
        name: str,
        tokens_in: int = 0,
    ) -> Generator[StageMetric, None, None]:
        """Context manager that times a pipeline stage."""
        sm = StageMetric(stage=name, latency_ms=0.0, tokens_in=tokens_in)
        start = time.perf_counter()
        try:
            yield sm
        except Exception as exc:
            sm.error = str(exc)
            raise
        finally:
            sm.latency_ms = (time.perf_counter() - start) * 1000
            metrics.stages.append(sm)

    def finish(self, metrics: InvestigationMetrics) -> InvestigationMetrics:
        """Finalise metrics, emit logs, export to OTel if configured."""
        metrics.total_latency_ms = sum(s.latency_ms for s in metrics.stages)
        metrics.tokens_in        = sum(s.tokens_in  for s in metrics.stages)
        metrics.tokens_out       = sum(s.tokens_out for s in metrics.stages)
        metrics.total_tokens     = metrics.tokens_in + metrics.tokens_out

        self._history.append(metrics)
        logger.info("investigation_complete", extra=metrics.to_dict())

        if self._meter:
            self._export_otel(metrics)

        return metrics

    def _export_otel(self, m: InvestigationMetrics) -> None:
        try:
            self._meter.create_histogram("ops_brain.investigation.latency_ms").record(
                m.total_latency_ms, {"model": m.model_id})
            self._meter.create_counter("ops_brain.investigation.tokens").add(
                m.total_tokens, {"model": m.model_id})
            self._meter.create_histogram("ops_brain.investigation.confidence").record(
                m.confidence)
        except Exception:
            pass   # never fail the investigation due to telemetry errors

    @property
    def history(self) -> List[InvestigationMetrics]:
        return list(self._history)

    def summary(self) -> dict:
        if not self._history:
            return {"investigations": 0}
        latencies = [m.total_latency_ms for m in self._history]
        costs     = [m.estimated_cost_usd for m in self._history]
        tokens    = [m.total_tokens for m in self._history]
        return {
            "investigations":         len(self._history),
            "avg_latency_ms":         round(sum(latencies) / len(latencies), 1),
            "total_tokens":           sum(tokens),
            "total_cost_usd":         round(sum(costs), 6),
            "avg_confidence":         round(sum(m.confidence for m in self._history) / len(self._history), 3),
        }
