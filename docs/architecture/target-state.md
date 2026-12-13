# Target-State Architecture

## Principal boundaries

```text
bedrock-core
  Runtime
  Agent
  ExecutionBudget
  StructuredOutputValidator
  ToolRegistry
  ModelRouter
  CostAccountant
  PolicyEnforcement

ops-brain
  CustomerOnboarding
  IntegrationFactory
  AdapterRegistry
  InvestigationPlanner
  EvidenceCollector
  EvidenceNormalizer
  TimelineBuilder
  CorrelationEngine
  HypothesisEngine
  EvidenceValidator
  RCAReportBuilder
  ApprovalWorkflow
  InvestigationDashboard
```

A modular monolith is the target until independent deployment boundaries are justified.

## Capability-first integration

Adapters are selected and reused by capabilities, not by vendor preference. An investigation asks for capabilities such as:

- Search logs
- Filter by time and service
- Aggregate metrics
- Resolve trace IDs
- Retrieve deployment events
- Read or draft tickets

Capabilities must be `verified`, `declared`, or `unknown`. Untested capabilities are never represented as supported.

## Adapter strategy

1. Existing validated adapter reuse
2. Declarative configuration over an approved HTTP transport
3. Verified source-to-canonical field mapping
4. Isolated generated code only as a final fallback

No generated code executes in the application process by default.

## Canonical evidence

Vendor-specific records enter the system through adapters and become canonical evidence. Canonical records preserve:

- Tenant ID
- Source ID and adapter version
- Original source record reference or content hash
- Observation time and collection time
- Original timestamp metadata
- Units and metric type
- Query reference
- Redaction status

## Investigation workflow

```text
Incident Trigger
  -> Scope Resolution
  -> Capability Lookup
  -> Investigation Plan
  -> Evidence Collection
  -> Normalization
  -> Deterministic Analysis
  -> Correlation
  -> Hypothesis Generation
  -> Evidence Validation
  -> Report
  -> Human Review
  -> Optional Ticket Draft or Approved Submission
```

LLM calls may produce hypotheses and report prose. They do not calculate statistics, permissions, budgets, timestamps, or deduplicate evidence.

## Budget model

Every investigation receives separate AI and observability budgets. The runtime returns partial evidence and an explicit budget status when limits are reached.

Tenants may receive stricter overrides, never overrides above centrally configured maxima.

## Security model

- Verified OIDC is authoritative for tenant and organization context.
- Secret values are referenced, never embedded in prompts or generated configurations.
- Live discovery and writes require explicit policy decisions.
- Read-only credentials are the default.
- External writes require exact-payload approval and idempotency keys.
- Cross-tenant cache and storage access is denied even during mock testing.

## Tenant isolation

Tenant isolation covers reports, adapter definitions, capabilities, credentials, evidence, traces, model results, cache entries, audit data, and approvals. The production isolation mechanism must be documented and tested, not assumed from application filters.
