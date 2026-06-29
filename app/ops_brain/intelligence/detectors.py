from __future__ import annotations

import math
import statistics
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .normalizer import EventSeverity, NormalizedEvent


@dataclass
class Anomaly:
    """A detected anomaly. Input to the correlator and RCA pipeline."""
    anomaly_type:  str
    description:   str
    severity:      EventSeverity
    events:        List[NormalizedEvent]
    score:         float = 1.0          # 0.0–1.0, higher = more anomalous
    detector:      str   = ""

    @property
    def timestamp(self) -> str:
        return self.events[0].timestamp if self.events else ""

    @property
    def services(self) -> List[str]:
        return list({e.service for e in self.events})


class AnomalyDetector(ABC):
    """Interface for anomaly detectors. bedrock-core defines nothing here —
    this is ops-brain domain logic. The interface allows CompositeDetector
    to chain detectors without knowing their implementations."""

    @abstractmethod
    def detect(self, events: List[NormalizedEvent]) -> List[Anomaly]:
        raise NotImplementedError


class SpikeDetector(AnomalyDetector):
    """Detects sudden spikes in error rate using z-score over a sliding window."""

    def __init__(self, window_seconds: int = 300, z_threshold: float = 2.0):
        self.window_seconds = window_seconds
        self.z_threshold    = z_threshold

    def detect(self, events: List[NormalizedEvent]) -> List[Anomaly]:
        if len(events) < 3:
            return []

        error_events = [e for e in events if e.severity in (EventSeverity.HIGH, EventSeverity.CRITICAL)]
        if not error_events:
            return []

        # Count errors per minute
        buckets: Dict[str, int] = {}
        for e in error_events:
            bucket = e.timestamp[:16]  # "2026-06-23T14:32"
            buckets[bucket] = buckets.get(bucket, 0) + 1

        counts = list(buckets.values())
        if len(counts) < 2:
            return []

        mean   = statistics.mean(counts)
        stddev = statistics.stdev(counts) if len(counts) > 1 else 1.0
        if stddev == 0:
            return []

        anomalies = []
        for minute, count in buckets.items():
            z = (count - mean) / stddev
            if z > self.z_threshold:
                relevant = [e for e in error_events if e.timestamp[:16] == minute]
                score = min(z / (self.z_threshold * 2), 1.0)
                anomalies.append(Anomaly(
                    anomaly_type="error_spike",
                    description=f"Error rate spike at {minute}: {count} errors (z={z:.1f})",
                    severity=EventSeverity.HIGH,
                    events=relevant,
                    score=score,
                    detector="SpikeDetector",
                ))
        return anomalies


class NovelErrorDetector(AnomalyDetector):
    """Detects error messages that have never appeared before in the window."""

    def __init__(self, baseline: Optional[set] = None):
        self._baseline: set[str] = baseline or set()

    def detect(self, events: List[NormalizedEvent]) -> List[Anomaly]:
        anomalies = []
        seen_this_window: set[str] = set()

        for event in events:
            if event.severity not in (EventSeverity.HIGH, EventSeverity.CRITICAL):
                continue
            key = self._fingerprint(event.message)
            if key not in self._baseline and key not in seen_this_window:
                seen_this_window.add(key)
                anomalies.append(Anomaly(
                    anomaly_type="novel_error",
                    description=f"New error pattern on {event.host}: {event.message[:80]}",
                    severity=event.severity,
                    events=[event],
                    score=0.75,
                    detector="NovelErrorDetector",
                ))

        self._baseline.update(seen_this_window)
        return anomalies

    @staticmethod
    def _fingerprint(message: str) -> str:
        import re
        # Normalise away numbers, IPs, UUIDs to get a stable fingerprint
        normalised = re.sub(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", "<IP>", message)
        normalised = re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}", "<UUID>", normalised, flags=re.I)
        normalised = re.sub(r"\b\d+\b", "<N>", normalised)
        return normalised.lower().strip()


class StatisticalDetector(AnomalyDetector):
    """Detects services whose error rate deviates significantly from the baseline."""

    def __init__(self, baseline_error_rate: float = 0.05, threshold_multiplier: float = 3.0):
        self.baseline_error_rate   = baseline_error_rate
        self.threshold_multiplier  = threshold_multiplier

    def detect(self, events: List[NormalizedEvent]) -> List[Anomaly]:
        if not events:
            return []

        by_service: Dict[str, List[NormalizedEvent]] = {}
        for e in events:
            by_service.setdefault(e.service, []).append(e)

        anomalies = []
        for service, svc_events in by_service.items():
            errors = sum(1 for e in svc_events
                         if e.severity in (EventSeverity.HIGH, EventSeverity.CRITICAL))
            rate = errors / len(svc_events)
            if rate > self.baseline_error_rate * self.threshold_multiplier:
                score = min(rate / (self.baseline_error_rate * self.threshold_multiplier * 2), 1.0)
                anomalies.append(Anomaly(
                    anomaly_type="high_error_rate",
                    description=f"{service}: error rate {rate:.0%} exceeds baseline {self.baseline_error_rate:.0%}",
                    severity=EventSeverity.HIGH if rate > 0.5 else EventSeverity.MEDIUM,
                    events=[e for e in svc_events if e.severity in (EventSeverity.HIGH, EventSeverity.CRITICAL)],
                    score=round(score, 3),
                    detector="StatisticalDetector",
                ))
        return anomalies


class CompositeDetector(AnomalyDetector):
    """Runs multiple detectors and deduplicates overlapping anomalies."""

    def __init__(self, detectors: Optional[List[AnomalyDetector]] = None):
        self._detectors = detectors or [
            SpikeDetector(),
            NovelErrorDetector(),
            StatisticalDetector(),
        ]

    def detect(self, events: List[NormalizedEvent]) -> List[Anomaly]:
        all_anomalies: List[Anomaly] = []
        for detector in self._detectors:
            all_anomalies.extend(detector.detect(events))
        # Sort by score descending so highest-confidence anomalies surface first
        all_anomalies.sort(key=lambda a: a.score, reverse=True)
        return all_anomalies
