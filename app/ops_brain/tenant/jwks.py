from __future__ import annotations

import json
import time
import urllib.request
from typing import Callable, Mapping


class JWKSVerifier:
    """Fetch, cache, and select RSA signing keys without disabling verification."""

    def __init__(
        self,
        jwks_endpoint: str,
        fetch: Callable[[], Mapping[str, object]] | None = None,
        ttl_seconds: float = 3600.0,
        timeout_seconds: float = 10.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.jwks_endpoint = jwks_endpoint
        self._fetch = fetch or self._http_fetch
        self.ttl_seconds = ttl_seconds
        self.timeout_seconds = timeout_seconds
        self._clock = clock
        self._keys: dict[str, Mapping[str, object]] = {}
        self._expires_at = 0.0

    def _http_fetch(self) -> Mapping[str, object]:
        req = urllib.request.Request(self.jwks_endpoint, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as response:
                body = response.read(2_000_000)
            parsed = json.loads(body.decode("utf-8"))
            if not isinstance(parsed, dict) or not isinstance(parsed.get("keys"), list):
                raise PermissionError("JWKS response is malformed")
            return parsed
        except Exception as exc:
            raise PermissionError("JWKS retrieval failed") from exc

    def refresh(self, jwks: Mapping[str, object] | None = None) -> None:
        try:
            parsed = jwks if jwks is not None else self._fetch()
            keys = parsed.get("keys")
            if not isinstance(keys, list):
                raise PermissionError("JWKS response is malformed")

            allowed: dict[str, Mapping[str, object]] = {}
            for key in keys:
                if not isinstance(key, dict):
                    continue
                kid = key.get("kid")
                kty = key.get("kty")
                alg = key.get("alg")
                if isinstance(kid, str) and kty == "RSA" and (alg is None or alg == "RS256"):
                    allowed[kid] = key
            if not allowed:
                raise PermissionError("JWKS response contains no usable RSA keys")

            self._keys = allowed
            self._expires_at = self._clock() + self.ttl_seconds
        except PermissionError:
            raise
        except Exception as exc:
            raise PermissionError("JWKS retrieval failed") from exc

    def find_key(self, kid: str) -> Mapping[str, object]:
        if not kid:
            raise PermissionError("OIDC key ID is missing")
        if self._clock() >= self._expires_at:
            try:
                self.refresh()
            except PermissionError as exc:
                raise PermissionError("JWKS verification failed") from exc

        key = self._keys.get(kid)
        if key is None:
            try:
                self.refresh()
            except PermissionError as exc:
                raise PermissionError("JWKS verification failed") from exc
            key = self._keys.get(kid)
        if key is None:
            raise PermissionError("OIDC signing key is unknown")
        return key
