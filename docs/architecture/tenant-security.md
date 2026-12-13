# Tenant Security Architecture

## Identity authority

Tenant identity must come from verified server-side identity. Request bodies and headers may not establish tenant ownership.

Production identity requirements:

- OIDC issuer validation
- Audience validation
- Signature verification
- Expiration validation
- Organization membership validation
- User or service subject validation

## Mock mode

Mock mode is development-only:

- Fixed tenant context may come from `OPS_BRAIN_DEV_TENANT_ID`
- Mock context is unauthenticated
- Mock mode must not be exposed to untrusted networks
- Non-mock routes fail closed when identity is unavailable

## Isolation boundaries

Isolation must cover:

- Report storage
- Adapter and capability records
- Credentials and secret references
- Evidence snapshots
- Investigation executions
- Model responses
- Prompt caches
- Tool registries
- Trace and cost records
- Approval records
- Dashboard API data

## Credential handling

- Store secret references, not raw values
- Resolve credentials at execution time only
- Use short-lived credentials where available
- Never include credentials in prompts, reports, logs, or generated source
- Apply the narrowest read or write capability for the selected operation

## External discovery

Live discovery is allowed only after policy approval. Network access must enforce:

- Explicit endpoint allowlist
- DNS and IP validation
- Loopback, link-local, metadata, and private-range rejection unless an audited trusted policy permits it
- TLS verification
- Timeouts
- Retry and rate limits
- Response size limits
- Audit logging

## Tool and side-effect policy

Every tool call must include:

- Authenticated identity
- Tenant
- Capability
- Target resource
- Operation
- Side-effect classification
- Authorization decision

Operation classes:

- Read-only
- Draft creation
- External write
- Destructive action

Draft creation and external writes are separate operations. External writes require exact-payload approval and idempotency keys.
