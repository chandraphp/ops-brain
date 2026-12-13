# Cost Optimization Architecture

## Independent budgets

The system tracks two independent cost domains:

- AI execution: model calls, tokens, reasoning, and provider cost
- Observability execution: query count, scanned range, API calls, transfer, and duration

A low-cost LLM investigation may still execute expensive observability searches.

## AI routing

Prefer deterministic execution for:

- Schema validation
- Field mapping
- Error and latency calculations
- Timestamp ordering
- Evidence deduplication
- Tenant authorization
- Query plan enforcement

Use models for:

- Unfamiliar schema interpretation
- Adapter mapping proposals
- Hypothesis generation
- Evidence-limited explanations
- Report formatting

## Progressive context

LLM context should grow in stages:

1. Incident metadata
2. Aggregated statistics
3. Representative evidence groups
4. Correlated traces
5. Selected source records
6. Additional evidence only after explicit justification

## Execution budget

An investigation budget may include:

- Maximum model calls
- Maximum input and output tokens
- Maximum tool calls
- Maximum log and trace records
- Maximum duration
- Maximum estimated cost
- Maximum observability query cost
- Tenant override ceiling

Budgets are enforced by runtime code, not prompt requests. Exhaustion returns partial evidence and an explicit status.

## Caching

Cache only deterministic artifacts and tenant-safe results:

- Validated adapter metadata
- Capability verification records
- Canonical field mappings
- Prompt components
- Query plans
- Immutable recorded fixtures

Do not share tenant credentials or tenant evidence in a shared cache namespace.

## Accounting

Record:

- Provider and model
- Input, output, and cached tokens when reported
- Estimated and billed cost separately
- Model call count
- Tool call count
- Query duration and result volume
- Tenant and investigation ID
- Budget status

Unknown or unavailable pricing must remain unknown; it must not be invented.

Phase 4 currently provides in-process atomic mock ledger primitives. Production
cross-process persistence, provider billing reconciliation, and observability
query cost ingestion remain separate deployment work.
