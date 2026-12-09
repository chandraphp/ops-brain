# MCP Pilot Phase 1 Implementation Plan

**Status:** Proposed
**Scope:** ops-brain application, with bedrock-core gap evidence
**Precondition:** Tenant MVP Phase 0 decisions approved

## Goal

Build a deterministic, tenant-scoped multi-tool investigation pilot before
connecting additional SaaS providers or implementing autonomous remediation.

The pilot must prove that ops-brain can retrieve bounded evidence from several
mock tools, correlate it, and produce a cited report with explicit unknowns.

## Phase 1 Deliverables

### 1. Tenant and tool registry

Implement an application-owned tenant/tool registry with:

- Server-derived tenant identity
- Tenant/user roles
- Enabled tool IDs
- Tool-specific resource scopes
- Secret references, never secret values
- Audit metadata

This slice must be blocked until the Phase 0 OIDC, tenant, retention, and
region decisions are approved.

### 2. Mock MCP servers

Add deterministic local mock servers for:

- logs
- metrics
- traces
- deployments
- tickets
- runbooks

Every mock server exposes safe application verbs, never arbitrary vendor queries.

### 3. MCP gateway

Add an ops-brain gateway that:

- Discovers tools and their typed schemas
- Validates tenant authorization
- Validates bounded time ranges and result counts
- Resolves credentials through a server-side secret reference
- Executes read-only tool operations
- Records audit events
- Returns normalized evidence or typed failures

### 4. Evidence normalizer

Normalize all provider observations into one application-owned evidence model.

Required fields:

- tenant ID
- tool/provider ID
- source ID
- observation time
- service and environment
- host/resource identifiers
- evidence type
- evidence ID and correlation ID
- limited payload/reference data

### 5. Investigation workflow

Implement:

1. Validate tenant and request.
2. Resolve authorized tools.
3. Retrieve evidence in parallel with deadlines.
4. Normalize and deduplicate evidence.
5. Detect an anomaly.
6. Correlate time, service, host, and deployment signals.
7. Produce timeline, candidate causes, confidence, unknowns, and evidence links.
8. Stop before external side effects.

## Test Scenarios

### Scenario A: Deployment-caused latency spike

Inputs:

- Metrics show elevated latency.
- Logs show checkout exceptions after deployment.
- Traces show payment service delay.
- Deployment data records a checkout release.
- Ticket data contains no conflicting change.

Expected result:

- Candidate cause references deployment and trace evidence.
- Confidence is limited to evidence quality.
- No unsupported root cause is invented.

### Scenario B: Unexplained latency spike

Inputs:

- Metrics show elevated latency.
- Logs and traces are missing or inconclusive.
- No deployment correlates with the spike.

Expected result:

- Report explicitly lists unknowns.
- No candidate cause is asserted without evidence.

### Scenario C: Tenant isolation

Inputs:

- Tenant A and Tenant B use different mock tools and evidence stores.

Expected result:

- Tenant A cannot retrieve Tenant B evidence or tool configuration.
- Cross-tenant access attempts produce audit events.

### Scenario D: Partial failure

Inputs:

- One tool times out or denies access.

Expected result:

- Investigation continues with available evidence.
- Missing sources are recorded explicitly.
- Typed provider errors are returned internally.

## Exit Criteria

- All mock tool calls use bounded operations.
- Arbitrary vendor queries are rejected.
- Credentials never appear in results or logs.
- Cross-tenant denial tests pass.
- Both RCA scenarios produce reproducible reports.
- Partial tool failure is safe and observable.
- Replay produces identical evidence ordering and report conclusions.

## bedrock-core Gap Output

The implementation will record concrete gaps only after the mock pilot exposes
shared runtime needs. Likely candidates:

- async workflow execution
- typed tool invocation
- policy allow/deny/approval decisions
- concurrent fan-out with partial results
- tool and policy events

None should be added to bedrock-core public API until independent evidence and
ADR-007 review exist.
