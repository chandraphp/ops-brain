from __future__ import annotations

import json
import os
import ssl
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest


CERT_DIR = None


def start_https_server(certfile, keyfile, handler):
    server = HTTPServer(("127.0.0.1", 0), handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certfile, keyfile)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def generate_certificate(directory, hostname="localhost", key_name="server"):
    certfile = os.path.join(directory, f"{key_name}.crt")
    keyfile = os.path.join(directory, f"{key_name}.key")
    subprocess.run([
        "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
        "-keyout", keyfile, "-out", certfile, "-days", "1",
        "-subj", f"/CN={hostname}",
        "-addext", f"subjectAltName=DNS:{hostname}",
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return certfile, keyfile


class ApiHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "https://attacker.example/data")
            self.end_headers()
            return
        if self.path == "/slow":
            time.sleep(0.2)
            self.send_response(200)
            self.end_headers()
            return
        body = json.dumps({"events": [{"event_time": "2026-12-13T10:00:00Z", "message": "timeout"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def test_local_https_server_requires_trusted_certificate():
    with tempfile.TemporaryDirectory() as directory:
        certfile, keyfile = generate_certificate(directory, "localhost")
        server, _thread = start_https_server(certfile, keyfile, ApiHandler)
        port = server.server_port

        try:
            untrusted = ssl.create_default_context()
            untrusted.check_hostname = True
            untrusted.verify_mode = ssl.CERT_REQUIRED
            untrusted = ssl.create_default_context()
            untrusted.check_hostname = True
            untrusted.verify_mode = ssl.CERT_REQUIRED
            with pytest.raises(ssl.SSLCertVerificationError):
                connection = __import__("http.client").client.HTTPSConnection("localhost", port, context=untrusted, timeout=2)
                connection.request("GET", "/logs")
                connection.getresponse()
        finally:
            server.shutdown()
            server.server_close()


def test_pinned_transport_rejects_redirect_and_private_destination():
    from ops_brain.integration.secure_transport import PinnedHttpsTransport

    transport = PinnedHttpsTransport(
        allowed_hosts=["localhost"],
        resolver=lambda hostname, port: [("93.184.216.34", port)],
        connection_factory=lambda hostname, ip, port, timeout: {
            "status": 302,
            "headers": {"location": "https://attacker.example/data"},
            "body": {},
        },
    )

    with pytest.raises(PermissionError, match="redirect"):
        transport.request(
            method="GET",
            url="https://localhost/redirect",
            headers={"Authorization": "Bearer fixture"},
            params={},
            timeout=2,
            max_response_bytes=100000,
        )

    private = PinnedHttpsTransport(
        allowed_hosts=["localhost"],
        resolver=lambda hostname, port: [("127.0.0.1", port)],
    )
    with pytest.raises(ValueError, match="prohibited"):
        private.request(
            method="GET",
            url="https://localhost/logs",
            headers={},
            params={},
            timeout=2,
            max_response_bytes=100000,
        )


def test_jwks_cache_rotates_and_rejects_unknown_key():
    from ops_brain.tenant.jwks import JWKSVerifier

    old_key = {"kid": "old", "kty": "RSA", "n": "old", "e": "AQAB"}
    new_key = {"kid": "new", "kty": "RSA", "n": "new", "e": "AQAB"}

    verifier = JWKSVerifier(
        jwks_endpoint="https://issuer.example/.well-known/jwks.json",
        fetch=lambda: {"keys": [old_key]},
        ttl_seconds=1,
        clock=lambda: 100.0,
    )

    assert verifier.find_key("old")["kid"] == "old"
    with pytest.raises(PermissionError, match="unknown"):
        verifier.find_key("missing")

    verifier.refresh({"keys": [new_key]})
    assert verifier.find_key("new")["kid"] == "new"


def test_jwks_endpoint_failure_is_fail_closed():
    from ops_brain.tenant.jwks import JWKSVerifier

    verifier = JWKSVerifier(
        jwks_endpoint="https://issuer.example/.well-known/jwks.json",
        fetch=lambda: (_ for _ in ()).throw(RuntimeError("jwks unavailable")),
    )

    with pytest.raises(PermissionError, match="JWKS"):
        verifier.find_key("old")


def test_verified_identity_is_bound_to_connection_authorization():
    from ops_brain.tenant.identity import OIDCIdentityConfig, OIDCIdentityVerifier
    from ops_brain.integration.authorization import (
        AuthorizationGate,
        ConnectionPolicy,
        ConnectionRequest,
        InMemorySecretResolver,
    )

    config = OIDCIdentityConfig("https://issuer.example", "ops-brain")
    claims = {
        "iss": "https://issuer.example",
        "aud": "ops-brain",
        "exp": 4102444800,
        "sub": "user-a",
        "tenant_id": "tenant-a",
        "organizations": ["tenant-a"],
    }
    identity = OIDCIdentityVerifier(config, lambda token: claims).verify("Bearer signed-token")

    gate = AuthorizationGate(
        policies={"tenant-a": {"provider-a": ConnectionPolicy(
            tenant_id=identity.tenant_id,
            adapter_id="provider-a",
            adapter_version="v1",
            hostname="logs.provider-a.example",
            port=443,
            allowed_methods=["GET"],
            allowed_paths=["/logs/search"],
            credential_ref="tenant-a/provider-a/token",
            operation="read-only",
            expires_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc).replace(year=2100),
        )}},
        secret_resolver=InMemorySecretResolver({"tenant-a/provider-a/token": "fixture-secret"}),
    )

    secret, event = gate.authorize(ConnectionRequest(
        tenant_id=identity.tenant_id,
        adapter_id="provider-a",
        adapter_version="v1",
        hostname="logs.provider-a.example",
        port=443,
        method="GET",
        path="/logs/search",
        credential_ref="tenant-a/provider-a/token",
    ))

    assert secret == "fixture-secret"
    assert event.allowed is True
