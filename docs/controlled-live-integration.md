# Controlled Live Integration Readiness

## Implemented

- OIDC bearer identity dependency reads the FastAPI Request Authorization header.
- Issuer, audience, expiration, subject, tenant claim, and organization membership are validated.
- Tenant ID and organization membership must match.
- Missing or invalid bearer credentials fail closed.
- `X-Tenant-ID` is not accepted as identity proof.
- PyJWT with cryptographic keys verifies signed JWT signatures.
- Environment-based tenant secret resolution prevents cross-tenant credential references.
- Destination authorization binds tenant, adapter, hostname, port, method, path, credential, and expiry.
- Pinned HTTPS transport rejects private, loopback, metadata, redirect, DNS-change, and mismatched-hostname destinations.

## Phase 6.1 controlled validation

- A local self-signed HTTPS server is used only by recorded security tests.
- Test certificate hostname and certificate trust behavior are exercised locally.
- Redirect responses are rejected before credential-bearing follow-up.
- Private destination addresses are rejected.
- JWKS caches keys with TTL, allows RSA/RS256 keys, rejects unknown KIDs, and fails closed on retrieval failure.
- Verified identity claims are bound to exact connection authorization policy tests.

## Still Blocked

- JWKS is currently supplied through configuration rather than a validated JWKS discovery workflow.
- No approved secret manager is integrated.
- No durable tenant/approval/budget store is used.
- No controlled live HTTPS test server has been authorized and executed.
- Live declarative adapter execution remains disabled.
- No real observability provider endpoint is enabled.
- No tenant credential rotation workflow is implemented.

## Activation Rule

Live adapter execution requires:

1. Verified OIDC tenant context
2. Organization membership
3. Explicit connection authorization
4. Tenant-scoped secret reference
5. Pinned transport validation
6. Read-only operation classification
7. Bounded execution context
8. Audit and evidence persistence

Failure of any control is a fail-closed state.
