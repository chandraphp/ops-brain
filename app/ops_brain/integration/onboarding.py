from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Mapping
from urllib.parse import urlparse


class OnboardingValidationError(ValueError):
    pass


def validate_url_safety(url: str, allowed_hosts: list[str] | None = None) -> None:
    parsed = urlparse(url)
    if parsed.scheme.lower() != "https":
        raise ValueError("HTTPS is required")
    if not parsed.hostname:
        raise ValueError("URL hostname is required")
    if parsed.username or parsed.password:
        raise ValueError("User credentials are not allowed in URLs")

    host = parsed.hostname.lower().rstrip(".")
    allowlist = {item.lower().rstrip(".") for item in (allowed_hosts or [])}
    if allowlist and host not in allowlist:
        raise ValueError("Hostname is not in the endpoint allowlist")

    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None

    addresses: set[ipaddress.IPv4Address | ipaddress.IPv6Address] = set()
    if literal is not None:
        addresses.add(literal)
    else:
        first_resolution: set[ipaddress.IPv4Address | ipaddress.IPv6Address] = set()
        second_resolution: set[ipaddress.IPv4Address | ipaddress.IPv6Address] = set()
        try:
            for result in socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM):
                resolved = result[4][0]
                if isinstance(resolved, str):
                    first_resolution.add(ipaddress.ip_address(resolved.split("%")[0]))
            for result in socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM):
                resolved = result[4][0]
                if isinstance(resolved, str):
                    second_resolution.add(ipaddress.ip_address(resolved.split("%")[0]))
        except socket.gaierror:
            # This is safe for configuration and controlled transports; the live
            # transport repeats validation after DNS resolution.
            first_resolution = set()
            second_resolution = set()
        if first_resolution and second_resolution and first_resolution != second_resolution:
            raise ValueError("DNS resolution changed between validation checks")
        addresses = first_resolution or second_resolution

    for address in addresses:
        if (
            address.is_loopback
            or address.is_private
            or address.is_link_local
            or address.is_reserved
            or address.is_unspecified
            or address.is_multicast
        ):
            raise ValueError("Private, loopback, link-local, and metadata addresses are prohibited")


@dataclass(frozen=True)
class FieldMapping:
    timestamp: str | None = None
    message: str | None = None
    severity: str | None = None
    service: str | None = None
    trace_id: str | None = None
    source_record_id: str | None = None


@dataclass(frozen=True)
class OnboardingConfig:
    tenant_id: str
    adapter_id: str
    base_url: str
    allowed_hosts: list[str]
    method: str = "GET"
    auth_secret_ref: str | None = None
    search_path: str = "/"
    query_params: Mapping[str, str] | None = None
    records_path: str = "results"
    next_page_path: str | None = None
    page_param: str | None = None
    mapping: FieldMapping = FieldMapping()
    max_records: int = 500
    max_pages: int = 10
    max_response_bytes: int = 2_000_000
    timeout_seconds: int = 15
    max_retries: int = 2
    declared_capabilities: list[str] | None = None
    allow_loopback_test_only: bool = False

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "OnboardingConfig":
        required = ("tenant_id", "adapter_id", "base_url", "allowed_hosts")
        missing = [key for key in required if not data.get(key)]
        if missing:
            raise OnboardingValidationError(f"Missing required fields: {missing}")

        tenant_id = str(data["tenant_id"]).strip()
        adapter_id = str(data["adapter_id"]).strip()
        base_url = str(data["base_url"]).rstrip("/")
        allowed_hosts = [str(host).lower().rstrip(".") for host in data["allowed_hosts"]]
        if not tenant_id or not adapter_id:
            raise OnboardingValidationError("Tenant and adapter IDs must be non-empty")

        method = str(data.get("method", "GET")).upper()
        if method not in {"GET", "POST"}:
            raise OnboardingValidationError("Method must be GET or POST")

        max_records = int(data.get("max_records", 500))
        max_pages = int(data.get("max_pages", 10))
        max_response_bytes = int(data.get("max_response_bytes", 2_000_000))
        timeout_seconds = int(data.get("timeout_seconds", 15))
        max_retries = int(data.get("max_retries", 2))
        if max_records < 1 or max_records > 10_000:
            raise OnboardingValidationError("max_records must be between 1 and 10000")
        if max_pages < 1 or max_pages > 100:
            raise OnboardingValidationError("max_pages must be between 1 and 100")
        if max_response_bytes < 1 or max_response_bytes > 50_000_000:
            raise OnboardingValidationError("max_response_bytes is outside the allowed range")
        if timeout_seconds < 1 or timeout_seconds > 300:
            raise OnboardingValidationError("timeout_seconds must be between 1 and 300")
        if max_retries < 0 or max_retries > 5:
            raise OnboardingValidationError("max_retries must be between 0 and 5")

        allow_loopback_test_only = data.get("allow_loopback_test_only") is True
        if allow_loopback_test_only:
            parsed_host = urlparse(base_url).hostname or ""
            if parsed_host not in {"localhost", "127.0.0.1", "::1"}:
                raise OnboardingValidationError("Test-only loopback policy is restricted to localhost")
        try:
            if not allow_loopback_test_only:
                validate_url_safety(base_url, allowed_hosts)
        except ValueError as exc:
            raise OnboardingValidationError(str(exc)) from exc

        mapping_data = data.get("mapping", {})
        mapping = FieldMapping(
            timestamp=mapping_data.get("timestamp"),
            message=mapping_data.get("message"),
            severity=mapping_data.get("severity"),
            service=mapping_data.get("service"),
            trace_id=mapping_data.get("trace_id"),
            source_record_id=mapping_data.get("source_record_id"),
        )

        return cls(
            tenant_id=tenant_id,
            adapter_id=adapter_id,
            base_url=base_url,
            allowed_hosts=allowed_hosts,
            method=method,
            auth_secret_ref=data.get("auth_secret_ref"),
            search_path=str(data.get("search_path", "/")),
            query_params=data.get("query_params"),
            records_path=str(data.get("records_path", "results")),
            next_page_path=data.get("next_page_path"),
            page_param=data.get("page_param"),
            mapping=mapping,
            max_records=max_records,
            max_pages=max_pages,
            max_response_bytes=max_response_bytes,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            declared_capabilities=[str(item) for item in data.get("declared_capabilities", [])],
            allow_loopback_test_only=allow_loopback_test_only,
        )


@dataclass(frozen=True)
class CanonicalLogEvidence:
    tenant_id: str
    source_id: str
    adapter_version: str
    source_record_id: str | None
    observed_at: datetime | None
    collected_at: datetime
    original_timestamp: str | None
    severity: str | None
    message: str | None
    service: str | None
    trace_id: str | None
    content_hash: str
    query_reference: str | None
    source_metadata: Dict[str, Any]
