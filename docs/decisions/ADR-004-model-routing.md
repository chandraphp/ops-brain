# ADR-004: Deterministic-First Model Routing

## Status

Accepted.

## Decision

Deterministic code handles schema validation, calculations, ordering, authorization, evidence deduplication, and budget enforcement.

Model routing escalates only for tasks that require language or unfamiliar-schema reasoning, under bounded retries and cost ceilings.

## Consequences

- Small local models may handle bounded extraction or formatting tasks.
- Full RCA hypotheses require evidence validation and unknown handling.
- Repeated identical model prompts are not retried indefinitely.
