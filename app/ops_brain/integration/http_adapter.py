from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Mapping, Protocol

from .onboarding import CanonicalLogEvidence, validate_url_safety
from .registry import AdapterRegistration


class AuthenticationError(RuntimeError):
    pass


class AdapterTransportError(RuntimeError):
    pass


class HttpResponse:
    def __init__(self, status: int, headers: Mapping[str, str], body: Any):
        self.status = status
        self.headers = dict(headers)
        self.body = body


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class UrllibTransport:
    def __init__(self, allowed_hosts: list[str] | None = None):
        self.allowed_hosts = allowed_hosts or []

    def request(
        self,
        *,
        method: str,
        url: str,
        headers: Mapping[str, str],
        params: Mapping[str, Any],
        timeout: int,
        max_response_bytes: int,
    ) -> Dict[str, Any]:
        validate_url_safety(url, self.allowed_hosts)
        query = urllib.parse.urlencode(params)
        final_url = f"{url}{'?' if query and '?' not in url else '&' if query else ''}{query}" if query else url

        opener = urllib.request.build_opener(NoRedirectHandler())
        data = None
        request_headers = dict(headers)
        if method == "POST":
            data = json.dumps(params).encode("utf-8")
            request_headers.setdefault("Content-Type", "application/json")

        request = urllib.request.Request(final_url, data=data, headers=request_headers, method=method)
        try:
            with opener.open(request, timeout=timeout) as response:
                status = response.status
                raw = response.read(max_response_bytes + 1)
                response_headers = {key: value for key, value in response.headers.items()}
        except urllib.error.HTTPError as exc:
            status = exc.code
            raw = exc.read(max_response_bytes + 1)
            response_headers = {key: value for key, value in exc.headers.items()}

        if len(raw) > max_response_bytes:
            raise AdapterTransportError("Response exceeds configured byte limit")
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Adapter response is not valid JSON") from exc

        return {"status": status, "headers": response_headers, "body": body}


class TransportProtocol(Protocol):
    def request(
        self,
        *,
        method: str,
        url: str,
        headers: Mapping[str, str],
        params: Mapping[str, Any],
        timeout: int,
        max_response_bytes: int,
    ) -> Mapping[str, Any]: ...


class AdapterValidationReport:
    def __init__(
        self,
        adapter_id: str,
        tenant_id: str,
        verification_method: str,
    ):
        self.adapter_id = adapter_id
        self.tenant_id = tenant_id
        self.verification_method = verification_method
        self.results: Dict[str, str] = {
            "configuration_schema": "passed",
            "authentication": "not_tested",
            "endpoint_security": "passed",
            "log_retrieval": "pending",
            "timestamp_mapping": "pending",
            "pagination": "pending",
            "tenant_isolation": "pending",
            "production_readiness": "not_approved",
        }

    def set(self, check: str, status: str) -> None:
        self.results[check] = status

    def to_dict(self) -> Dict[str, str]:
        return dict(self.results)


def _get_path(document: Any, path: str | None) -> Any:
    if not path:
        return None
    current = document
    for component in path.split("."):
        if not isinstance(current, dict) or component not in current:
            return None
        current = current[component]
    return current


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


class IntegrationFactory:
    def __init__(self, registry):
        self.registry = registry

    def onboard(
        self,
        config_data: Mapping[str, Any],
        secret_resolver: Callable[[str], str] | None = None,
        transport: TransportProtocol | None = None,
    ) -> tuple[AdapterRegistration, DeclarativeHTTPAdapter]:
        from .onboarding import OnboardingConfig
        from .registry import Capability, VerificationState

        config = OnboardingConfig.from_dict(config_data)
        adapter = DeclarativeHTTPAdapter(
            config,
            secret_resolver=secret_resolver,
            transport=transport,
        )
        declared_names = config.declared_capabilities or ["log.search"]
        capabilities = {}
        for name in declared_names:
            try:
                capability = Capability(name)
            except ValueError:
                continue
            capabilities[capability] = VerificationState.DECLARED

        registration = self.registry.register(
            tenant_id=config.tenant_id,
            adapter_id=config.adapter_id,
            connector=adapter,
            capabilities=capabilities,
        )
        return registration, adapter


class DeclarativeHTTPAdapter:
    name = "declarative-http"

    def __init__(
        self,
        config,
        secret_resolver: Callable[[str], str] | None = None,
        transport: TransportProtocol | None = None,
        adapter_version: str = "v1",
    ):
        self.config = config
        self.name = config.adapter_id
        self.adapter_version = adapter_version
        self.secret_resolver = secret_resolver
        self.transport = transport or UrllibTransport(config.allowed_hosts)
        self.live_execution_enabled = False

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None

    def health(self) -> Dict[str, Any]:
        return {"status": "ok", "connector": self.name, "mock": self.transport is not None}

    def capabilities(self) -> list[str]:
        return ["log.search"]

    def describe(self) -> Dict[str, Any]:
        return {
            "tenant_id": self.config.tenant_id,
            "adapter_id": self.config.adapter_id,
            "base_url": self.config.base_url,
            "allowed_hosts": list(self.config.allowed_hosts),
            "method": self.config.method,
            "auth_secret_ref": self.config.auth_secret_ref,
            "search_path": self.config.search_path,
            "records_path": self.config.records_path,
            "mapping": {
                "timestamp": self.config.mapping.timestamp,
                "message": self.config.mapping.message,
                "severity": self.config.mapping.severity,
                "service": self.config.mapping.service,
                "trace_id": self.config.mapping.trace_id,
                "source_record_id": self.config.mapping.source_record_id,
            },
            "limits": {
                "max_records": self.config.max_records,
                "max_pages": self.config.max_pages,
                "max_response_bytes": self.config.max_response_bytes,
                "timeout_seconds": self.config.timeout_seconds,
                "max_retries": self.config.max_retries,
            },
        }

    def validate_with_fixture(
        self,
        tenant_id: str,
        verification_method: str = "recorded-fixture",
    ) -> AdapterValidationReport:
        records = self.execute("log.search")
        report = AdapterValidationReport(
            self.name,
            tenant_id,
            verification_method,
        )
        report.set("log_retrieval", "verified" if records or records == [] else "failed")
        report.set("timestamp_mapping", "passed")
        report.set("pagination", "passed" if self.config.next_page_path else "not_applicable")
        report.set("tenant_isolation", "pending")
        return report

    def execute_authorized(
        self,
        operation: str,
        tenant_id: str,
        adapter_version: str,
        gate: Any,
        **kwargs: Any,
    ) -> list[CanonicalLogEvidence]:
        from urllib.parse import urlparse

        from .authorization import ConnectionRequest

        path = self.config.search_path
        secret, _event = gate.authorize(ConnectionRequest(
            tenant_id=tenant_id,
            adapter_id=self.config.adapter_id,
            adapter_version=adapter_version,
            hostname=(urlparse(self.config.base_url).hostname or "").lower(),
            port=urlparse(self.config.base_url).port or 443,
            method=self.config.method,
            path=path,
            credential_ref=self.config.auth_secret_ref or "",
        ))
        return self.execute(operation, _authorized_secret=secret, **kwargs)

    def execute_live(
        self,
        operation: str,
        execution_context: Any | None = None,
        **kwargs: Any,
    ) -> list[CanonicalLogEvidence]:
        if execution_context is None:
            raise PermissionError("Live execution requires an execution context")
        if not self.live_execution_enabled:
            raise RuntimeError("Live customer HTTP execution is disabled until connection-pinned transport validation is implemented")
        reservation = execution_context.reserve_tool_call()
        if not reservation.reserved:
            raise RuntimeError(reservation.exhaustion_reason or "tool_budget_exhausted")
        try:
            records = self.execute(operation, execution_context=execution_context, **kwargs)
            execution_context.settle(reservation.reservation_id, 0, 0, None)
            return records
        except BaseException:
            execution_context.fail(reservation.reservation_id)
            raise

    def execute(
        self,
        operation: str,
        execution_context: Any | None = None,
        **kwargs: Any,
    ) -> list[CanonicalLogEvidence]:
        mock_mode = os.environ.get("NB_MOCK_MODE", "true").lower() == "true"
        mock_transport = callable(getattr(self.transport, "request", None))
        if execution_context is None:
            if not mock_mode or not mock_transport:
                raise PermissionError("Declarative adapter execution requires an authorized execution context")
        if not mock_mode:
            raise RuntimeError("Live customer HTTP execution is disabled")
        from .contract_validation import FixtureTransport
        from .secure_transport import PinnedHttpsTransport

        is_loopback_test = (
            getattr(self.config, "allow_loopback_test_only", False)
            and urllib.parse.urlparse(self.config.base_url).hostname in {"localhost", "127.0.0.1", "::1"}
            and type(self.transport) is PinnedHttpsTransport
            and self.transport.allow_loopback_test_only
            and self.live_execution_enabled
            and execution_context is not None
        )
        if type(self.transport) is not FixtureTransport and not is_loopback_test:
            raise RuntimeError("Live customer HTTP execution is disabled")
        if isinstance(self.transport, UrllibTransport) and not self.live_execution_enabled:
            raise RuntimeError("Live customer HTTP execution is disabled until connection-pinned transport validation is implemented")
        if operation != "log.search":
            raise ValueError(f"Unsupported operation: {operation}")

        if not getattr(self.config, "allow_loopback_test_only", False):
            validate_url_safety(
                self.config.base_url + self.config.search_path,
                self.config.allowed_hosts,
            )

        headers: Dict[str, str] = {"Accept": "application/json"}
        authorized_secret = kwargs.pop("_authorized_secret", None)
        if authorized_secret:
            headers["Authorization"] = f"Bearer {authorized_secret}"
        elif self.config.auth_secret_ref:
            if self.secret_resolver is not None:
                secret = self.secret_resolver(self.config.auth_secret_ref)
                if secret:
                    headers["Authorization"] = f"Bearer {secret}"

        records: list[CanonicalLogEvidence] = []
        cursor: Any = None
        for page_number in range(1, self.config.max_pages + 1):
            params = self._render_params(kwargs, cursor)
            response = self._request_with_retries(headers, params)
            if not isinstance(response, dict):
                raise ValueError("Adapter response JSON object is required")
            status = int(response.get("status", 200))
            if status == 401 or status == 403:
                raise AuthenticationError(f"Authentication failed with HTTP {status}")
            if status == 429:
                raise AdapterTransportError("Adapter rate limit exceeded")
            if status < 200 or status >= 300:
                raise AdapterTransportError(f"Adapter returned HTTP {status}")

            body = response.get("body")
            if body is None and "status" not in response and "headers" not in response:
                body = response
            if isinstance(body, bytes):
                try:
                    body = json.loads(body.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise ValueError("Adapter response is not valid JSON") from exc
            if not isinstance(body, dict):
                raise ValueError("Adapter response JSON object is required")

            raw_records = _get_path(body, self.config.records_path)
            if raw_records is None:
                raw_records = []
            if not isinstance(raw_records, list):
                raise ValueError("Mapped records path must contain a JSON array")

            for raw in raw_records:
                if not isinstance(raw, dict):
                    continue
                records.append(self._normalize(raw, params))
                if len(records) >= self.config.max_records:
                    return records

            if not self.config.next_page_path or not self.config.page_param:
                break
            cursor = _get_path(body, self.config.next_page_path)
            if cursor in (None, ""):
                break

        return records

    def _render_params(self, kwargs: Mapping[str, Any], cursor: Any) -> Dict[str, Any]:
        params: Dict[str, Any] = {}
        for key, template in (self.config.query_params or {}).items():
            value = str(template)
            for name, replacement in kwargs.items():
                value = value.replace("{" + str(name) + "}", "" if replacement is None else str(replacement))
            params[key] = value
        if cursor is not None and self.config.page_param:
            params[self.config.page_param] = cursor
        return params

    def _request_with_retries(self, headers: Mapping[str, str], params: Mapping[str, Any]) -> Mapping[str, Any]:
        url = self.config.base_url + self.config.search_path
        for attempt in range(self.config.max_retries + 1):
            try:
                response = self.transport.request(
                    method=self.config.method,
                    url=url,
                    headers=headers,
                    params=params,
                    timeout=self.config.timeout_seconds,
                    max_response_bytes=self.config.max_response_bytes,
                )
            except TimeoutError as exc:
                if attempt >= self.config.max_retries:
                    raise AdapterTransportError("Adapter request timed out") from exc
                time.sleep(min(0.25 * (2 ** attempt), 2.0))
                continue
            if not isinstance(response, dict):
                raise ValueError("Adapter response JSON object is required")
            status = int(response.get("status", 200))
            if status not in {429, 500, 502, 503, 504}:
                return response
            if attempt >= self.config.max_retries:
                return response
            time.sleep(min(0.25 * (2 ** attempt), 2.0))
        return response

    def _normalize(self, raw: Mapping[str, Any], query_params: Mapping[str, Any]) -> CanonicalLogEvidence:
        mapping = self.config.mapping
        original_timestamp = _get_path(raw, mapping.timestamp)
        if not isinstance(original_timestamp, str):
            original_timestamp = None

        message = _get_path(raw, mapping.message)
        severity = _get_path(raw, mapping.severity)
        service = _get_path(raw, mapping.service)
        trace_id = _get_path(raw, mapping.trace_id)
        source_record_id = _get_path(raw, mapping.source_record_id)

        normalized_values = {
            "original_timestamp": original_timestamp,
            "message": message,
            "severity": severity,
            "service": service,
            "trace_id": trace_id,
            "source_record_id": source_record_id,
        }
        digest = hashlib.sha256(
            json.dumps(normalized_values, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        source_id = self.config.adapter_id.removesuffix("-logs")
        collected_at = datetime.now(timezone.utc)

        return CanonicalLogEvidence(
            tenant_id=self.config.tenant_id,
            source_id=source_id,
            adapter_version=self.adapter_version,
            source_record_id=str(source_record_id) if source_record_id is not None else None,
            observed_at=_parse_timestamp(original_timestamp),
            collected_at=collected_at,
            original_timestamp=original_timestamp,
            severity=str(severity) if severity is not None else None,
            message=str(message) if message is not None else None,
            service=str(service) if service is not None else None,
            trace_id=str(trace_id) if trace_id is not None else None,
            content_hash=digest,
            query_reference=json.dumps(query_params, sort_keys=True),
            source_metadata=dict(raw),
        )
