# Connection Authorization

## Scope

Credential-bearing requests require a deterministic authorization decision before secret resolution.

The policy binds:

- Tenant identity
- Adapter ID and version
- Approved hostname
- Approved port
- Allowed HTTP methods
- Allowed API paths
- Credential reference
- Operation classification
- Expiration timestamp

## Execution sequence

1. Validate the tenant and adapter identity.
2. Check authorization expiration.
3. Match hostname, port, method, path, and credential reference.
4. Resolve the secret only after every check passes.
5. Attach the credential only to the authorized destination.
6. Emit a redacted audit event.

## Denials

Requests fail closed for:

- Missing or expired authorization
- Cross-tenant access
- Destination mismatch
- Unauthorized adapter version
- Unauthorized method or path
- Unauthorized credential reference
- Redirect responses
- DNS or TLS validation failures

## Secret handling

Secret values must not appear in policies, prompts, reports, audit records, logs, or exceptions.

The in-memory resolver is test-only. A production secret manager may implement the same resolver protocol.

## Audit record

Audit events contain tenant, adapter, destination, operation, decision, timestamp, and reason. Secret values are never represented in the audit model.
