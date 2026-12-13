from __future__ import annotations

from typing import Any, Dict, List


class MockLogAdapter:
    """Tenant-independent implementation; tenant configuration wraps this adapter."""

    name = "mock-log"
    adapter_version = "v1"

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None

    def health(self) -> Dict[str, Any]:
        return {"status": "ok", "connector": self.name, "mock": True}

    def capabilities(self) -> List[str]:
        return ["log.search"]

    def execute(self, operation: str, **kwargs: Any) -> List[Dict[str, Any]]:
        if operation != "log.search":
            raise ValueError(f"Unsupported mock log operation: {operation}")

        service = kwargs.get("service")
        earliest = kwargs.get("earliest")
        latest = kwargs.get("latest")
        return [
            {
                "timestamp": "2026-12-13T10:00:00Z",
                "service": service or "checkout-service",
                "severity": "error",
                "message": "Payment request timed out",
                "trace_id": "phase1-mock-trace",
                "earliest": earliest,
                "latest": latest,
            }
        ]
