# Investigation Pipeline

## Adapter-backed evidence integration

`OpsApp.collect_evidence()` is the separate capability-driven collection path.
It resolves an adapter through `AdapterRegistry`, executes a bounded read-only
query, verifies tenant identity on each canonical record, converts records to
`bedrock_core.Document`, and deduplicates source evidence.

The existing `OpsApp.scan()` raw-event pipeline remains unchanged. It does not
depend on live adapters or vendor-specific query logic.

Canonical evidence enters the existing investigation environment as Documents
with metadata for tenant, source, adapter version, source record, timestamps,
trace ID, content hash, and query reference.

## Live transport security gate

Live HTTP execution is disabled. Ordinary `execute()` and `execute_live()` both
reject the default `UrllibTransport` until connection-pinning, safe redirect
handling, credential destination binding, and pinned-IP certificate validation
are implemented and tested. This is a release-blocking security gate, not a
mock-only limitation.
Recorded fixtures may use an injected mock transport.

## Scope resolution

Before querying data, determine:

- Incident time window
- Candidate services
- Tenant scope
- Available capabilities
- Customer-impact fields
- Maximum evidence volume
- AI and observability budgets

## Evidence collection

Start with the smallest useful evidence set:

- Narrow time range
- Candidate service filters
- Aggregated counts and latency
- Representative errors
- Existing trace IDs

Expand only after a deterministic finding or unresolved contradiction justifies additional retrieval.

## Deterministic analysis

Python must calculate:

- Error counts and rates
- Baseline deviations
- Latency comparisons
- Time-window overlaps
- Event grouping
- Trace correlations
- Timeline ordering
- Evidence deduplication

Every result must preserve denominator, units, filters, and time window.

## Hypothesis contract

Hypotheses include:

- Hypothesis ID
- Description
- Supporting evidence
- Contradicting evidence
- Missing evidence
- Confidence category
- Recommended verification

Allowed confidence categories:

- Supported
- Plausible
- Weakly supported
- Unsupported
- Contradicted

A model-generated percentage is not a confirmed-cause confidence score.

## Evidence status

Every report separates:

- Confirmed observations
- Calculated findings
- Correlations
- Hypotheses
- Unknowns
- Limitations
- Budget exhaustion

When root cause is not established:

```text
Root cause: Not established
Confirmed observations: ...
Possible explanations: ...
Missing evidence: ...
Recommended next checks: ...
```

This is a successful investigation outcome, not a failed investigation.
