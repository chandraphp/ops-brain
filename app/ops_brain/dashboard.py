from __future__ import annotations

from typing import Any, Dict, List


SEVERITY_COUNTS = {
    "critical": 3,
    "high": 7,
    "medium": 12,
    "low": 18,
}

INCIDENTS: List[Dict[str, Any]] = [
    {
        "id": "OPS-1048",
        "title": "Checkout latency exceeds baseline",
        "service": "checkout",
        "severity": "critical",
        "status": "investigating",
        "owner": "Payments On-call",
        "started_at": "2026-12-13T13:42:00Z",
        "age_minutes": 18,
        "confidence": 0.91,
        "source": "Splunk",
    },
    {
        "id": "OPS-1047",
        "title": "Payment webhook delivery failures",
        "service": "payments",
        "severity": "high",
        "status": "mitigating",
        "owner": "Commerce Platform",
        "started_at": "2026-12-13T13:26:00Z",
        "age_minutes": 34,
        "confidence": 0.84,
        "source": "Datadog",
    },
    {
        "id": "OPS-1046",
        "title": "Database connection pool saturation",
        "service": "postgres-primary",
        "severity": "high",
        "status": "resolved",
        "owner": "Data Platform",
        "started_at": "2026-12-13T12:18:00Z",
        "age_minutes": 102,
        "confidence": 0.88,
        "source": "Prometheus",
    },
    {
        "id": "OPS-1045",
        "title": "DNS resolution errors in staging",
        "service": "auth",
        "severity": "medium",
        "status": "monitoring",
        "owner": "Identity Platform",
        "started_at": "2026-12-13T11:51:00Z",
        "age_minutes": 129,
        "confidence": 0.72,
        "source": "Loki",
    },
    {
        "id": "OPS-1044",
        "title": "Certificate expiry warning",
        "service": "gateway",
        "severity": "low",
        "status": "resolved",
        "owner": "Edge Operations",
        "started_at": "2026-12-13T09:20:00Z",
        "age_minutes": 280,
        "confidence": 0.96,
        "source": "Kubernetes",
    },
]


def dashboard_summary() -> Dict[str, Any]:
    return {
        "open_incidents": 3,
        "mttr_minutes": 24,
        "services_monitored": 38,
        "evidence_sources": 6,
        "investigations_today": 128,
        "auto_correlation_rate": 87,
        "availability": 99.96,
        "severity_counts": SEVERITY_COUNTS,
    }


def dashboard_incidents() -> Dict[str, Any]:
    return {"incidents": INCIDENTS, "count": len(INCIDENTS)}


def dashboard_activity() -> Dict[str, Any]:
    labels = [f"{hour:02d}:00" for hour in range(24)]
    return {
        "labels": labels,
        "error_rate": [0.8, 0.7, 0.9, 0.6, 0.7, 1.1, 1.4, 1.2, 1.8, 2.4, 2.1, 2.8,
                       3.6, 3.2, 4.8, 5.4, 4.2, 3.8, 3.1, 2.7, 2.9, 2.2, 1.7, 1.9],
        "latency_ms": [82, 78, 84, 76, 80, 91, 108, 96, 126, 148, 132, 156,
                       212, 184, 286, 324, 248, 202, 176, 154, 149, 138, 120, 118],
    }
