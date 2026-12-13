# ADR-002: Capability-First Declarative Adapters

## Status

Accepted.

## Decision

Adapters are selected and reused according to verified capabilities. Declarative adapters take priority over generated code.

Generated code is permitted only after existing and declarative adapter strategies are exhausted, and remains sandboxed and approval-gated.

## Consequences

- Vendor fields are never exposed directly to the investigation engine.
- Adapter selection is tenant-scoped and capability-aware.
- Untested capabilities remain unknown.
- Live execution and promotion require explicit authorization.
