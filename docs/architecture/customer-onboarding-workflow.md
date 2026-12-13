# Customer Onboarding to RCA Workflow

## Scope

This offline workflow connects customer schema discovery, declarative integration, contract validation, evidence collection, and RCA report generation.

It uses no live credentials, no live network requests, and no generated Python execution.

## Workflow

```text
Trusted mock tenant context
  -> API specification
  -> Schema and strategy selection
  -> Generated declarative configuration
  -> Recorded-fixture contract validation
  -> Capability verification
  -> Offline registration and approval eligibility
  -> Canonical evidence collection
  -> Existing EvidenceRCAService and RCAAgent
  -> Evidence-backed report
  -> Usage and cost status
```

## Entry point

`OpsApp.customer_onboarding_workflow(...)` is the application-level vertical entry point.

It returns:

- Tenant ID
- Onboarding duration
- Integration strategy
- Validation report
- Verified capabilities
- Failed capabilities
- Offline approval status
- Investigation report
- Evidence references
- Usage summary

## Three-customer behavior

- Conventional JSON: complete validated capability set and eligible offline approval.
- Nested JSON: log and timestamp capabilities validated, with unsupported fields excluded.
- Partial JSON: only verified capabilities are reported and missing evidence remains explicit.

## Cost and provenance

The workflow records tenant, investigation ID, remaining model/tool budgets, and unknown cost components. Recorded fixtures do not provide external provider charges, so cost is not represented as zero.

## Production blockers

- Verified OIDC tenant identity
- Production tenant membership
- Secret management
- Durable report and approval storage
- Live connection authorization
- Live sandbox execution
- Provider billing reconciliation
