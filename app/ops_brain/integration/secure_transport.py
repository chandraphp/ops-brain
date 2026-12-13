from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
from typing import Callable, Dict, Iterable, Mapping
from urllib.parse import urlencode, urlparse


ConnectionFactory = Callable[[str, str, int, int], Mapping[str, object]]
Resolver = Callable[[str, int], list[tuple[str, int]]]


class PinnedHttpsConnection(http.client.HTTPSConnection):
    """TLS connection pinned to an already validated IP address."""

    def __init__(
        self,
        hostname: str,
        pinned_ip: str,
        port: int,
        timeout: int,
        ca_file: str | None = None,
    ):
        super().__init__(host=hostname, port=port, timeout=timeout)
        self.pinned_ip = pinned_ip
        self.tls_hostname = hostname
        self.ca_file = ca_file

    def verify_hostname_or_raise(self, hostname: str) -> None:
        if hostname.lower().rstrip(".") != self.tls_hostname.lower().rstrip("."):
            raise ssl.SSLCertVerificationError(1, "TLS certificate hostname mismatch")

    def connect(self) -> None:
        sock = socket.create_connection((self.pinned_ip, self.port), timeout=self.timeout)
        context = ssl.create_default_context(cafile=self.ca_file)
        context.check_hostname = True
        context.verify_mode = ssl.CERT_REQUIRED
        self.sock = context.wrap_socket(sock, server_hostname=self.tls_hostname)


class PinnedHttpsTransport:
    """HTTPS transport that validates and pins the connection destination."""

    def __init__(
        self,
        allowed_hosts: Iterable[str],
        resolver: Resolver | None = None,
        connection_factory: ConnectionFactory | None = None,
        allow_loopback_test_only: bool = False,
        ca_file: str | None = None,
    ):
        self.allowed_hosts = {host.lower().rstrip(".") for host in allowed_hosts}
        self.resolver = resolver or self._resolve
        self.connection_factory = connection_factory
        self.allow_loopback_test_only = allow_loopback_test_only
        self.ca_file = ca_file

    @staticmethod
    def _resolve(hostname: str, port: int) -> list[tuple[str, int]]:
        answers = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
        resolved: set[tuple[str, int]] = set()
        for answer in answers:
            host = answer[4][0]
            resolved_port = answer[4][1]
            if isinstance(host, str) and isinstance(resolved_port, int):
                resolved.add((host, resolved_port))
        return list(resolved)

    @staticmethod
    def _is_prohibited(address: str) -> bool:
        ip = ipaddress.ip_address(address)
        return (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_unspecified
            or ip.is_multicast
        )

    def request(
        self,
        *,
        method: str,
        url: str,
        headers: Mapping[str, str],
        params: Mapping[str, object],
        timeout: int,
        max_response_bytes: int,
    ) -> Dict[str, object]:
        parsed = urlparse(url)
        if parsed.scheme.lower() != "https":
            raise ValueError("HTTPS is required")
        hostname = (parsed.hostname or "").lower().rstrip(".")
        if not hostname:
            raise ValueError("Hostname is required")
        if hostname not in self.allowed_hosts:
            raise ValueError("Hostname is not in the endpoint allowlist")

        port = parsed.port or 443
        first = self.resolver(hostname, port)
        second = self.resolver(hostname, port)
        if not first:
            raise ValueError("DNS resolution returned no destination")

        first_set = {(ip, resolved_port) for ip, resolved_port in first}
        second_set = {(ip, resolved_port) for ip, resolved_port in second}
        if first_set != second_set:
            raise ValueError("DNS resolution changed between validation checks")

        if len(first_set) != 1:
            raise ValueError("DNS rebinding protection requires a single validated destination")

        pinned_ip, pinned_port = next(iter(first_set))
        if self.allow_loopback_test_only and not ipaddress.ip_address(pinned_ip).is_loopback:
            raise ValueError("Test-only transport requires a loopback destination")
        if self._is_prohibited(pinned_ip) and not (
            self.allow_loopback_test_only
            and pinned_ip in {"127.0.0.1", "::1", "0:0:0:0:0:0:0:1"}
        ):
            raise ValueError("Destination IP is in a prohibited range")

        if self.connection_factory is not None:
            mock_response = dict(self.connection_factory(hostname, pinned_ip, pinned_port, timeout))
            status_value = mock_response.get("status", 200)
            status = int(status_value) if isinstance(status_value, (int, str)) else 200
            if 300 <= status < 400:
                raise PermissionError("HTTP redirect is prohibited for credential-bearing requests")
            return mock_response

        connection = PinnedHttpsConnection(hostname, pinned_ip, pinned_port, timeout, ca_file=self.ca_file)
        path = parsed.path or "/"
        query = urlencode(params)
        if query:
            path = f"{path}?{query}"

        request_headers = dict(headers)
        request_headers.setdefault("Host", hostname)
        connection.request(method, path, headers=request_headers)
        http_response = connection.getresponse()
        if 300 <= http_response.status < 400:
            connection.close()
            raise PermissionError("HTTP redirect is prohibited for credential-bearing requests")
        body = http_response.read(max_response_bytes + 1)
        connection.close()

        if len(body) > max_response_bytes:
            raise ValueError("Response exceeds configured byte limit")

        content_type = http_response.headers.get("content-type", "")
        if "application/json" in content_type.lower():
            import json
            parsed_body = json.loads(body.decode("utf-8"))
        else:
            parsed_body = body

        return {
            "status": http_response.status,
            "headers": dict(http_response.headers.items()),
            "body": parsed_body,
        }
