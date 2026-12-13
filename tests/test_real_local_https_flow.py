from __future__ import annotations

import json
import os
import ssl
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest


class CheckoutHTTPSHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/logs/search":
            self.send_response(404)
            self.end_headers()
            return
        body = json.dumps({
            "events": [
                {"event_time": "2026-12-13T10:00:00Z", "message": "Checkout timed out", "level": "error", "app": "checkout-service", "trace_id": "trace-1", "id": "evt-1"},
                {"event_time": "2026-12-13T10:01:00Z", "message": "Payment 503", "level": "error", "app": "payment-service", "trace_id": "trace-1", "id": "evt-2"},
            ]
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def generate_local_certificate(directory):
    certfile = os.path.join(directory, "server.crt")
    keyfile = os.path.join(directory, "server.key")
    subprocess.run([
        "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
        "-keyout", keyfile, "-out", certfile, "-days", "1",
        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return certfile, keyfile


def start_server(certfile, keyfile):
    server = HTTPServer(("127.0.0.1", 0), CheckoutHTTPSHandler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certfile, keyfile)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def test_real_local_https_request_returns_canonical_evidence():
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.integration import OnboardingConfig
    from ops_brain.integration.http_adapter import DeclarativeHTTPAdapter
    from ops_brain.integration.secure_transport import PinnedHttpsTransport
    from ops_brain.integration.authorization import (
        AuthorizationGate,
        ConnectionPolicy,
        ConnectionRequest,
        InMemorySecretResolver,
    )
    from ops_brain.investigation.evidence import EvidenceRCAService
    from ops_brain.tenant.store import SQLiteTenantReportStore
    from bedrock_core import App

    with tempfile.TemporaryDirectory() as directory:
        certfile, keyfile = generate_local_certificate(directory)
        server, thread = start_server(certfile, keyfile)
        port = server.server_port

        transport = PinnedHttpsTransport(
            allowed_hosts=["localhost"],
            resolver=lambda hostname, resolved_port: [("127.0.0.1", port)],
            allow_loopback_test_only=True,
            ca_file=certfile,
        )

        config = OnboardingConfig.from_dict({
            "tenant_id": "tenant-a",
            "adapter_id": "local-observability",
            "base_url": f"https://localhost:{port}",
            "allowed_hosts": ["localhost"],
            "allow_loopback_test_only": True,
            "method": "GET",
            "search_path": "/logs/search",
            "records_path": "events",
            "mapping": {
                "timestamp": "event_time",
                "message": "message",
                "severity": "level",
                "service": "app",
                "trace_id": "trace_id",
                "source_record_id": "id",
            },
        })

        adapter = DeclarativeHTTPAdapter(config, transport=transport)
        adapter.live_execution_enabled = True
        context = ExecutionContext("tenant-a", "controlled-live", ExecutionBudget(max_tool_calls=2))
        gate = AuthorizationGate(
            policies={"tenant-a": {"local-observability": ConnectionPolicy(
                tenant_id="tenant-a",
                adapter_id="local-observability",
                adapter_version="v1",
                hostname="localhost",
                port=port,
                allowed_methods=["GET"],
                allowed_paths=["/logs/search"],
                credential_ref="tenant-a/local-observability/token",
                operation="read-only",
                expires_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc).replace(year=2100),
            )}},
            secret_resolver=InMemorySecretResolver({"tenant-a/local-observability/token": "fixture-secret"}),
        )
        secret, audit = gate.authorize(ConnectionRequest(
            tenant_id="tenant-a",
            adapter_id="local-observability",
            adapter_version="v1",
            hostname="localhost",
            port=port,
            method="GET",
            path="/logs/search",
            credential_ref="tenant-a/local-observability/token",
        ))

        records = adapter.execute_live(
            "log.search",
            execution_context=context,
            service="checkout",
            _authorized_secret=secret,
        )

        assert audit.allowed is True
        assert len(records) == 2
        assert records[0].tenant_id == "tenant-a"
        assert context.remaining.tool_calls == 1

        report = EvidenceRCAService(App().agent(provider="mock")).investigate(
            "Why did checkout fail?",
            records,
        )
        report.tenant_id = "tenant-a"
        report.investigation_id = "controlled-live"

        store = SQLiteTenantReportStore(":memory:")
        store.put("tenant-a", "controlled-live-report", report.to_dict())
        assert store.get("tenant-a", "controlled-live-report") is not None
        assert store.get("tenant-b", "controlled-live-report") is None

        server.shutdown()
        server.server_close()


def test_real_local_https_live_execution_is_still_disabled_by_default():
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ops_brain.integration import OnboardingConfig
    from ops_brain.integration.http_adapter import DeclarativeHTTPAdapter

    config = OnboardingConfig.from_dict({
        "tenant_id": "tenant-a",
        "adapter_id": "local-observability",
        "base_url": "https://observability.example",
        "allowed_hosts": ["observability.example"],
        "search_path": "/logs/search",
    })
    adapter = DeclarativeHTTPAdapter(config)
    context = ExecutionContext("tenant-a", "controlled", ExecutionBudget())

    with pytest.raises(RuntimeError, match="disabled"):
        adapter.execute_live("log.search", execution_context=context)
