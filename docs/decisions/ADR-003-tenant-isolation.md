# ADR-003: Trusted Tenant Isolation

## Status

Accepted; production implementation pending.

## Decision

Tenant identity and organization membership must originate from verified server-side identity. Request data cannot establish tenant authority.

Mock tenant context is development-only. Non-mock routes fail closed until identity verification is implemented.

## Consequences

- Cross-tenant report and adapter access is denied even in tests.
- Production storage isolation must be enforced below or across application queries.
- SQLite and in-memory stores are not production isolation mechanisms.
