from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List

from bedrock_core import Connector, ConnectorConfig, ConnectorError


@dataclass
class SplunkConfig(ConnectorConfig):
    """Splunk-specific configuration — subclasses bedrock-core ConnectorConfig."""
    mock:        bool = field(default_factory=lambda: os.environ.get("NB_MOCK_MODE", "true").lower() == "true")
    host:        str = field(default_factory=lambda: os.environ.get("SPLUNK_HOST", "localhost"))
    port:        int = field(default_factory=lambda: int(os.environ.get("SPLUNK_PORT", "8089")))
    username:    str = field(default_factory=lambda: os.environ.get("SPLUNK_USERNAME", "admin"))
    password:    str = field(default_factory=lambda: os.environ.get("SPLUNK_PASSWORD", ""))
    index:       str = field(default_factory=lambda: os.environ.get("SPLUNK_INDEX", "sre_pilot"))
    timeout:     int = field(default_factory=lambda: int(os.environ.get("SPLUNK_TIMEOUT", "30")))
    max_results: int = field(default_factory=lambda: int(os.environ.get("SPLUNK_MAX_RESULTS", "500")))

    def validated_max_results(self) -> int:
        return min(max(self.max_results, 1), 500)


class SplunkConnector(Connector):
    """Connects ops-brain to a Splunk instance.

    Subclasses bedrock-core's Connector — provides start/stop/health/execute
    lifecycle that the framework can manage via LifecycleApp.

    mock=True (default via ConnectorConfig): returns synthetic events,
    no Splunk needed. mock=False: requires pip install "ops-brain[splunk]".
    """

    name = "splunk"

    def __init__(self, config: SplunkConfig | None = None):
        self.config = config or SplunkConfig()
        self._client: Any = None
        self._healthy = False

    # ── Lifecycle ────────────────────────────────────────────────────────

    async def start(self) -> None:
        if self.config.mock:
            self._healthy = True
            return
        try:
            import splunklib.client as splunk_client  # type: ignore
            self._client = splunk_client.connect(
                host=self.config.host,
                port=self.config.port,
                username=self.config.username,
                password=self.config.password,
            )
            self._healthy = True
        except ImportError as exc:
            raise ImportError(
                'Real Splunk mode requires: pip install "ops-brain[splunk]"'
            ) from exc
        except Exception as exc:
            raise ConnectorError("splunk", "start", str(exc)) from exc

    async def stop(self) -> None:
        self._client = None
        self._healthy = False

    def health(self) -> Dict[str, Any]:
        return {
            "status":    "ok" if self._healthy else "unavailable",
            "connector": self.name,
            "mock":      self.config.mock,
            "host":      self.config.host,
        }

    def capabilities(self) -> List[str]:
        return ["search"]

    def execute(self, operation: str, **kwargs: Any) -> Any:
        if operation == "search":
            return self.search(**kwargs)
        raise ValueError(
            f"SplunkConnector does not support operation '{operation}'. "
            f"Supported: {self.capabilities()}"
        )

    # ── Domain operations ────────────────────────────────────────────────

    def build_search(self, query: str) -> str:
        limit = self.config.validated_max_results()
        clean_query = query.strip()
        if "index=" not in clean_query:
            clean_query = f'index="{self.config.index}" {clean_query}'.strip()
        return f"search {clean_query} | head {limit}"

    def search(self, query: str, earliest: str = "-1h", latest: str = "now") -> List[Dict[str, Any]]:
        if self.config.mock:
            return self._mock_events(query)
        try:
            import splunklib.results as results  # type: ignore
            job = self._client.jobs.create(
                self.build_search(query),
                earliest_time=earliest,
                latest_time=latest,
                exec_mode="blocking",
                count=self.config.validated_max_results(),
            )
            rows = results.JSONResultsReader(job.results(output_mode="json"))
            return [dict(row) for row in rows][:self.config.validated_max_results()]
        except Exception as exc:
            raise ConnectorError("splunk", "search", str(exc)) from exc

    @staticmethod
    def _mock_events(query: str) -> List[Dict[str, Any]]:
        return [
            {
                "_time": "2026-06-23T14:32:01.000+00:00",
                "host": "web-prod-01", "source": "app:access",
                "level": "ERROR", "status": "500",
                "message": "Checkout pipeline timeout after 30s",
            },
            {
                "_time": "2026-06-23T14:32:05.000+00:00",
                "host": "web-prod-02", "source": "app:access",
                "level": "ERROR", "status": "503",
                "message": "Payment service connection refused",
            },
            {
                "_time": "2026-06-23T14:33:10.000+00:00",
                "host": "edge-cdn-01", "source": "cdn:edge",
                "level": "WARN", "cache_hit_rate": "38.2",
                "message": "Cache hit rate dropped below 40%",
            },
        ]
