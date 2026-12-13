# ADR-001: Preserve Framework and Application Boundaries

## Status

Accepted.

## Decision

`bedrock-core` remains a domain-neutral AI runtime. Generic execution, budgets, policy, tool, capability, registry, and validation infrastructure may live there only when it has no SRE or incident semantics.

`ops-brain` owns SRE investigation, integration onboarding, adapter implementations, canonical operational contracts, report construction, approval, and ticket workflows.

## Consequences

- bedrock-core must not import incident, checkout, payment, Splunk, or Zammad concepts.
- Integration Factory code starts in ops-brain.
- Reusable domain-neutral infrastructure is promoted into bedrock-core only after a concrete reuse case.
