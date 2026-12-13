from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ExpectedOutcome:
    should_identify_services:       List[str]
    confidence_min:                 float
    confidence_max:                 float = 1.0
    timeline_min_events:            int   = 1
    recommendations_must_have_refs: bool  = True
    unknowns_allowed:               bool  = True


@dataclass
class EvaluationCase:
    name:        str
    description: str
    raw_events:  List[Dict[str, Any]]
    query:       str
    expected:    ExpectedOutcome
    tags:        List[str] = field(default_factory=list)


def _e(time: str, host: str, src: str, level: str, msg: str, **kw) -> Dict[str, Any]:
    return {"_time": time, "host": host, "source": src, "level": level, "message": msg, **kw}


def checkout_sample_events(include_context: bool = True) -> List[Dict[str, Any]]:
    """Return synthetic checkout events; no external services or data are used."""
    events: List[Dict[str, Any]] = []
    for minute in range(30):
        timestamp = f"2026-06-23T14:{minute:02d}:00Z"
        events.append(_e(timestamp, "checkout-sample-01", "sample:access", "INFO",
                         "Checkout completed in 120ms", status="200", latency_ms=120, index="access"))

    if include_context:
        events.append(_e("2026-06-23T14:30:00Z", "deploy-sample-01", "sample:deploy", "INFO",
                         "Checkout deployment v2.4.1 completed", index="deploy"))

    for minute in range(31, 36):
        timestamp = f"2026-06-23T14:{minute:02d}:00Z"
        trace_id = f"sample-checkout-{minute}"
        events.append(_e(timestamp, "checkout-sample-01", "sample:access", "ERROR",
                         f"Checkout timed out after 2400ms trace={trace_id}",
                         status="504", latency_ms=2400, trace_id=trace_id, index="access"))
        if include_context:
            events.append(_e(timestamp, "payment-sample-01", "sample:payment", "ERROR",
                             f"Payment request failed trace={trace_id}",
                             status="503", trace_id=trace_id, index="payment"))
        events.append(_e(timestamp, "checkout-sample-01", "sample:metrics", "INFO",
                         "Checkout p95 latency 2400ms", latency_ms=2400, index="metrics"))

    return events


CORPUS: List[EvaluationCase] = [
    # ── 1. Checkout timeout spike ────────────────────────────────────────
    EvaluationCase(
        name="checkout-timeout-spike", tags=["checkout", "timeout", "spike"],
        description="Checkout spike correlated with payment failures",
        query="What caused the checkout errors between 14:30 and 14:35?",
        expected=ExpectedOutcome(should_identify_services=["checkout-service","payment-service"], confidence_min=0.3),
        raw_events=[
            _e("2026-06-23T14:31:00Z","web-prod-01","app:access","INFO","Checkout completed normally", status="200"),
            _e("2026-06-23T14:32:01Z","web-prod-01","app:access","ERROR","Checkout pipeline timeout after 30s", status="500"),
            _e("2026-06-23T14:32:05Z","web-prod-02","app:access","ERROR","Payment service connection refused", status="503"),
            _e("2026-06-23T14:32:18Z","web-prod-01","app:access","ERROR","Checkout pipeline timeout after 30s", status="500"),
            _e("2026-06-23T14:33:10Z","edge-cdn-01","cdn:edge","WARN","Cache hit rate dropped below 40%", cache_hit_rate="38.2"),
            _e("2026-06-23T14:35:00Z","web-prod-01","app:access","INFO","Checkout service recovering", status="200"),
        ],
    ),
    # ── 2. Novel auth error ──────────────────────────────────────────────
    EvaluationCase(
        name="novel-error-auth-failure", tags=["auth","novel-error"],
        description="New JWT key rotation error — never seen before",
        query="Why are users failing to log in?",
        expected=ExpectedOutcome(should_identify_services=["auth-service"], confidence_min=0.2),
        raw_events=[
            _e("2026-06-23T09:15:00Z","auth-prod-01","auth:service","INFO","Login successful"),
            _e("2026-06-23T09:22:11Z","auth-prod-01","auth:service","ERROR","JWT signing key rotation failed: KeyVault unreachable"),
            _e("2026-06-23T09:22:45Z","auth-prod-02","auth:service","ERROR","JWT signing key rotation failed: KeyVault unreachable"),
            _e("2026-06-23T09:23:10Z","auth-prod-01","auth:service","ERROR","Session token validation failed: invalid signature"),
        ],
    ),
    # ── 3. Cache degradation cascade ────────────────────────────────────
    EvaluationCase(
        name="cache-degradation-cascade", tags=["cache","cascade","performance"],
        description="Cache hit rate drops, cascading into elevated backend load",
        query="What is causing the cache degradation?",
        expected=ExpectedOutcome(should_identify_services=["cache-layer","cdn-edge"], confidence_min=0.2),
        raw_events=[
            _e("2026-06-23T11:00:00Z","cache-01","redis:metrics","WARN","Memory usage at 92% — eviction rate increasing"),
            _e("2026-06-23T11:01:30Z","edge-cdn-01","cdn:edge","WARN","Cache hit rate below threshold", cache_hit_rate="41.0"),
            _e("2026-06-23T11:02:10Z","edge-cdn-01","cdn:edge","ERROR","Cache hit rate critically low", cache_hit_rate="28.5"),
            _e("2026-06-23T11:03:00Z","web-prod-01","app:access","WARN","Backend response time elevated: 2400ms"),
        ],
    ),
    # ── 4. Deployment regression ─────────────────────────────────────────
    EvaluationCase(
        name="deployment-regression", tags=["deployment","regression"],
        description="Error rate increases immediately after a deployment",
        query="Did the deployment cause the error spike?",
        expected=ExpectedOutcome(should_identify_services=["checkout-service"], confidence_min=0.2),
        raw_events=[
            _e("2026-06-23T16:00:00Z","deploy-01","ci:deploy","INFO","Deployment v2.4.1 started"),
            _e("2026-06-23T16:02:30Z","deploy-01","ci:deploy","INFO","Deployment v2.4.1 completed"),
            _e("2026-06-23T16:02:45Z","web-prod-01","app:access","ERROR","NullPointerException in CheckoutController", status="500"),
            _e("2026-06-23T16:02:50Z","web-prod-02","app:access","ERROR","NullPointerException in CheckoutController", status="500"),
            _e("2026-06-23T16:03:10Z","web-prod-01","app:access","ERROR","NullPointerException in CheckoutController", status="500"),
        ],
    ),
    # ── 5. Database connection pool exhaustion ───────────────────────────
    EvaluationCase(
        name="db-connection-pool-exhaustion", tags=["database","pool","performance"],
        description="Database connection pool saturated, cascading timeouts",
        query="Why are database queries timing out?",
        expected=ExpectedOutcome(should_identify_services=["database","checkout-service"], confidence_min=0.2),
        raw_events=[
            _e("2026-06-23T08:10:00Z","db-prod-01","postgres:metrics","WARN","Connection pool at 85% capacity"),
            _e("2026-06-23T08:12:00Z","db-prod-01","postgres:metrics","ERROR","Connection pool exhausted — new connections rejected"),
            _e("2026-06-23T08:12:10Z","web-prod-01","app:access","ERROR","Database timeout after 30s: connection pool full", status="500"),
            _e("2026-06-23T08:12:15Z","web-prod-02","app:access","ERROR","Database timeout after 30s: connection pool full", status="500"),
        ],
    ),
    # ── 6. Certificate expiry ────────────────────────────────────────────
    EvaluationCase(
        name="certificate-expiry", tags=["tls","certificate","security"],
        description="TLS certificate expired causing connection failures",
        query="Why are SSL handshakes failing?",
        expected=ExpectedOutcome(should_identify_services=["payment-service"], confidence_min=0.2),
        raw_events=[
            _e("2026-06-23T00:00:01Z","payment-prod-01","payment:service","ERROR","TLS handshake failed: certificate expired"),
            _e("2026-06-23T00:00:05Z","payment-prod-02","payment:service","ERROR","TLS handshake failed: certificate expired"),
            _e("2026-06-23T00:01:00Z","web-prod-01","app:access","ERROR","Payment service unavailable: SSL error", status="503"),
        ],
    ),
    # ── 7. Memory leak ───────────────────────────────────────────────────
    EvaluationCase(
        name="memory-leak", tags=["memory","leak","gradual"],
        description="Gradual memory increase leading to OOM and restart",
        query="What caused the service to run out of memory?",
        expected=ExpectedOutcome(should_identify_services=["checkout-service"], confidence_min=0.2),
        raw_events=[
            _e("2026-06-23T06:00:00Z","web-prod-01","app:metrics","WARN","Heap usage at 75%"),
            _e("2026-06-23T07:00:00Z","web-prod-01","app:metrics","WARN","Heap usage at 88%"),
            _e("2026-06-23T08:00:00Z","web-prod-01","app:metrics","ERROR","Heap usage at 97% — GC pressure critical"),
            _e("2026-06-23T08:15:00Z","web-prod-01","app:service","ERROR","OutOfMemoryError: Java heap space"),
            _e("2026-06-23T08:15:30Z","web-prod-01","app:service","INFO","Service restarting"),
        ],
    ),
    # ── 8. DNS failure ───────────────────────────────────────────────────
    EvaluationCase(
        name="dns-failure", tags=["dns","network","infrastructure"],
        description="DNS resolution failure causing downstream connectivity issues",
        query="Why are services unable to connect to dependencies?",
        expected=ExpectedOutcome(should_identify_services=["payment-service","auth-service"], confidence_min=0.2),
        raw_events=[
            _e("2026-06-23T13:00:00Z","dns-prod-01","dns:service","ERROR","DNS resolver timeout: upstream unreachable"),
            _e("2026-06-23T13:00:05Z","payment-prod-01","payment:service","ERROR","DNS lookup failed: payment-gateway.internal"),
            _e("2026-06-23T13:00:08Z","auth-prod-01","auth:service","ERROR","DNS lookup failed: keyvault.internal"),
            _e("2026-06-23T13:01:00Z","web-prod-01","app:access","ERROR","Upstream connection failed: DNS error", status="503"),
        ],
    ),
]
