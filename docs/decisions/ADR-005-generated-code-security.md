# ADR-005: Generated Adapter Isolation

## Status

Accepted; implementation deferred until declarative adapters are stable.

## Decision

Generated Python is an exceptional fallback. It is not executed in the application process. It must pass static validation, contract fixtures, sandbox execution, security review, and explicit promotion approval.

## Consequences

- No unrestricted subprocess, import, filesystem, network, or credential access is allowed.
- Live credentials are injected only after policy authorization.
- Failed validation prevents registration and activation.
