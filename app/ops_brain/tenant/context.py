from __future__ import annotations

import os
from dataclasses import dataclass

try:
    from fastapi import HTTPException
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False


@dataclass(frozen=True)
class TenantContext:
    tenant_id: str
    subject: str


def get_tenant_context() -> TenantContext:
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

    if HAS_FASTAPI:
        raise HTTPException(
            status_code=503,
            detail="OIDC tenant identity is not configured",
        )
    raise RuntimeError("OIDC tenant identity is not configured")
