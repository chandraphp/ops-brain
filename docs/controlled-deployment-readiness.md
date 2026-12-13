# Controlled Deployment Readiness

## Implemented

- Verified OIDC claim context and organization membership
- Tenant-scoped report persistence
- Destination-bound connection authorization
- Pinned HTTPS transport primitives
- JWKS cache and key rotation primitives
- Execution-context budgets for model and adapter operations
- Canonical evidence and source references
- Existing RCA report generation
- Vertical fixture-backed onboarding and RCA workflow
- Tenant and investigation metadata on reports

## Controlled end-to-end test

A test-only workflow demonstrates:

1. Tenant identity context is supplied.
2. A read-only connection policy is authorized.
3. A credential reference resolves in mock mode.
4. A recorded adapter payload becomes canonical evidence.
5. The existing RCA service constructs a report.
6. The report is persisted under the verified tenant.
7. A different tenant cannot retrieve it.

## Remaining blockers

- Production OIDC JWKS endpoint discovery and rotation operations
- Production secret manager
- Durable process-independent budget ledger
- Real controlled HTTPS server deployment
- Real provider query execution
- Durable approval records
- Organization membership and deployment authorization
- Provider cost reconciliation

## Activation rule

Live execution remains disabled until identity, secret resolution, destination authorization, evidence persistence, and deployment approval are verified together. Mock success is not production readiness.
