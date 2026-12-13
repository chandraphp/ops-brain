from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from .context import TenantContext


class OIDCIdentityError(PermissionError):
    pass


@dataclass(frozen=True)
class OIDCIdentityConfig:
    issuer: str
    audience: str
    tenant_claim: str = "tenant_id"
    organization_claim: str = "organizations"


class OIDCIdentityVerifier:
    """Validate OIDC claims before constructing trusted tenant context."""

    def __init__(
        self,
        config: OIDCIdentityConfig,
        token_decoder: Callable[[str], Mapping[str, Any]],
    ):
        self.config = config
        self.token_decoder = token_decoder

    def verify(self, authorization: str | None) -> TenantContext:
        if not authorization or not authorization.startswith("Bearer "):
            raise OIDCIdentityError("Authorization header must use a Bearer token")
        token = authorization.removeprefix("Bearer ").strip()
        if not token:
            raise OIDCIdentityError("Bearer token is empty")

        claims = self.token_decoder(token)
        issuer = claims.get("iss")
        if issuer != self.config.issuer:
            raise OIDCIdentityError("OIDC issuer mismatch")

        audience = claims.get("aud")
        audiences = audience if isinstance(audience, list) else [audience]
        if self.config.audience not in audiences:
            raise OIDCIdentityError("OIDC audience mismatch")

        expiration = claims.get("exp")
        if not isinstance(expiration, (int, float)):
            raise OIDCIdentityError("OIDC expiration is missing")
        if expiration <= time.time():
            raise OIDCIdentityError("OIDC token expired")

        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject:
            raise OIDCIdentityError("OIDC subject is missing")

        tenant_id = claims.get(self.config.tenant_claim)
        if not isinstance(tenant_id, str) or not tenant_id:
            raise OIDCIdentityError("OIDC tenant claim is missing")

        organizations = claims.get(self.config.organization_claim, [])
        if isinstance(organizations, str):
            organizations = [organizations]
        if tenant_id not in organizations:
            raise OIDCIdentityError("Tenant is not in verified organization membership")

        return TenantContext(tenant_id=tenant_id, subject=subject)
