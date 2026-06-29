from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class EventSeverity(str, Enum):
    CRITICAL = "critical"
    HIGH     = "high"
    MEDIUM   = "medium"
    LOW      = "low"
    INFO     = "info"
    UNKNOWN  = "unknown"


_LEVEL_MAP = {
    "critical": EventSeverity.CRITICAL,
    "fatal":    EventSeverity.CRITICAL,
    "error":    EventSeverity.HIGH,
    "err":      EventSeverity.HIGH,
    "warn":     EventSeverity.MEDIUM,
    "warning":  EventSeverity.MEDIUM,
    "info":     EventSeverity.INFO,
    "debug":    EventSeverity.LOW,
}

_HTTP_SEVERITY = {
    "5": EventSeverity.HIGH,
    "4": EventSeverity.MEDIUM,
    "3": EventSeverity.LOW,
    "2": EventSeverity.INFO,
}


@dataclass
class NormalizedEvent:
    """Common schema for all events, regardless of source system.

    Splunk-specific field names stop here. Everything downstream
    (anomaly detectors, correlator, RCA) works with NormalizedEvents.
    """
    timestamp:   str
    service:     str
    host:        str
    severity:    EventSeverity
    message:     str
    environment: str            = "production"
    error_code:  Optional[str]  = None
    trace_id:    Optional[str]  = None
    source:      str            = ""
    raw:         Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp":   self.timestamp,
            "service":     self.service,
            "host":        self.host,
            "severity":    self.severity.value,
            "message":     self.message,
            "environment": self.environment,
            "error_code":  self.error_code,
            "trace_id":    self.trace_id,
            "source":      self.source,
        }


class EventNormalizer:
    """Translates raw Splunk events into NormalizedEvents.

    Splunk field names (sourcetype, _time, etc.) are an implementation
    detail of the Splunk connector. This class is the boundary where
    they disappear from the rest of the application.
    """

    def normalize(self, events: List[Dict[str, Any]], source: str = "splunk") -> List[NormalizedEvent]:
        return [self._normalize_one(e, source) for e in events]

    def _normalize_one(self, event: Dict[str, Any], source: str) -> NormalizedEvent:
        severity = self._severity(event)
        service  = self._infer_service(event)

        return NormalizedEvent(
            timestamp   = event.get("_time") or event.get("time", ""),
            service     = service,
            host        = event.get("host", "unknown"),
            severity    = severity,
            message     = event.get("message", ""),
            environment = event.get("environment", "production"),
            error_code  = event.get("status") or event.get("error_code"),
            trace_id    = event.get("trace_id") or event.get("request_id"),
            source      = f"{source}:{event.get('index', 'main')}:{event.get('host', 'unknown')}",
            raw         = event,
        )

    @staticmethod
    def _severity(event: Dict[str, Any]) -> EventSeverity:
        level = event.get("level", event.get("severity", "")).lower()
        if level in _LEVEL_MAP:
            return _LEVEL_MAP[level]
        status = str(event.get("status", ""))
        if status and status[0] in _HTTP_SEVERITY:
            return _HTTP_SEVERITY[status[0]]
        return EventSeverity.UNKNOWN

    @staticmethod
    def _infer_service(event: Dict[str, Any]) -> str:
        host = event.get("host", "")
        src  = event.get("source", event.get("sourcetype", ""))
        text = f"{host} {src}".lower()
        patterns = [
            (r"checkout|cart|order",  "checkout-service"),
            (r"payment|pay",          "payment-service"),
            (r"auth|login",           "auth-service"),
            (r"cache|redis",          "cache-layer"),
            (r"cdn|edge|akamai",      "cdn-edge"),
            (r"db|postgres|mysql",    "database"),
            (r"kafka|queue",          "message-broker"),
        ]
        for pat, svc in patterns:
            if re.search(pat, text):
                return svc
        return host or "unknown-service"
