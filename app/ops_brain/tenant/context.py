from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping, Any

from fastapi import HTTPException, Request
HAS_FASTAPI = True


@dataclass(frozen=True)
class TenantContext:
    tenant_id: str
    subject: str


def get_tenant_context(
    request: Request = None,  # type: ignore[assignment]
) -> TenantContext:
    """Resolve tenant identity from server configuration.

    This local resolver is for mock/development mode only. Production identity
    must come from verified OIDC claims and server-side organization membership;
    client-provided tenant headers must never be used as proof.
    """
    if os.environ.get("NB_MOCK_MODE", "true").lower() == "true":
        tenant_id = os.environ.get("OPS_BRAIN_DEV_TENANT_ID")
        if tenant_id:
            return TenantContext(tenant_id=tenant_id, subject="local-development")
        return TenantContext(tenant_id="local", subject="mock-user")

    authorization = None
    if request is not None:
        authorization = request.headers.get("authorization")

    issuer = os.environ.get("OIDC_ISSUER")
    audience = os.environ.get("OIDC_AUDIENCE")
    jwks_endpoint = os.environ.get("OIDC_JWKS_ENDPOINT")
    jwks = os.environ.get("OIDC_JWKS_JSON")
    if not issuer or not audience or (not jwks_endpoint and not jwks):
        if HAS_FASTAPI:
            raise HTTPException(
                status_code=503,
                detail="OIDC tenant identity is not configured",
            )
        raise RuntimeError("OIDC tenant identity is not configured")

    try:
        import jwt

        jwks_verifier = None
        if jwks_endpoint:
            from .jwks import JWKSVerifier
            jwks_verifier = JWKSVerifier(jwks_endpoint=jwks_endpoint)

        jwks_data = __import__("json").loads(jwks) if jwks else None

        def decode(token: str) -> Mapping[str, Any]:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if not isinstance(kid, str) or not kid:
                raise PermissionError("OIDC key ID is missing")
            if jwks_verifier is not None:
                key_data = dict(jwks_verifier.find_key(kid))
            else:
                signing_keys = (jwks_data or {}).get("keys", [])
                key_data = None
                for key in signing_keys:
                    if isinstance(key, dict) and key.get("kid") == kid:
                        key_data = dict(key)
                        break
            if key_data is None:
                raise PermissionError("OIDC signing key is unknown")
            key = jwt.PyJWK(key_data).key
            return jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                issuer=issuer,
                audience=audience,
            )

        from .identity import OIDCIdentityConfig, OIDCIdentityVerifier
        verifier = OIDCIdentityVerifier(
            OIDCIdentityConfig(
                issuer=issuer,
                audience=audience,
                tenant_claim=os.environ.get("OIDC_TENANT_CLAIM", "tenant_id"),
                organization_claim=os.environ.get("OIDC_ORGANIZATION_CLAIM", "organizations"),
            ),
            token_decoder=decode,
        )
        return verifier.verify(authorization)
    except Exception as exc:
        if HAS_FASTAPI:
            raise HTTPException(status_code=401, detail="OIDC token validation failed") from exc
        raise RuntimeError("OIDC token validation failed") from exc
