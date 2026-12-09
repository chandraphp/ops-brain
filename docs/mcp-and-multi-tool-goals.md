# MCP and Multi-Tool RCA Goals

**Status:** Approved target architecture; implementation gated by Phase 0 decisions

## Goal

Tenants should be able to connect the tools they already use and ask ops-brain
for a root-cause investigation. The system should retrieve only tenant-authorized
evidence, correlate it, produce a cited incident report, and explicitly record
uncertainty when evidence is insufficient.

This is not an autonomous remediation system. The first operating target is:

```text
tenant-scoped tools -> normalized evidence -> reproducible RCA
  -> cited report -> explicit unknowns -> optional human approval
```

## Ownership Boundary

### ops-brain owns

- Tenant identity consumption and tenant scoping
- MCP gateway configuration and tool discovery
- Provider-specific MCP servers and connectors
- Secret resolution and credential binding
- Tool allowlists and argument validation
- Evidence normalization and tenant-scoped storage
- Incident and evidence schemas
- Anomaly detection and incident correlation
- SRE prompts and RCA workflows
- Cited incident reports and explicit unknowns
- Approval and remediation policy

### bedrock-core owns

- Runtime stage and workflow primitives
- Async and synchronous execution
- Cancellation, deadlines, retries, and concurrency limits
- Tool execution abstractions
- Policy decision primitives
- Event emission and observability export
- Provider, adapter, capability, and connector contracts
- Prompt templates and structured output primitives
- Evaluation and replay infrastructure

MCP is a transport and tool-discovery mechanism. It must not become the RCA
engine, tenant identity model, or domain-specific incident schema.

## Target Architecture

```text
Tenant
  -> API / MCP Client
  -> Tool Broker
       -> tenant authorization and policy
       -> credential resolution
       -> MCP: metrics / logs / traces
       -> MCP: Kubernetes / deployment
       -> MCP: ticket / change-management
       -> tenant Terraform catalog
       -> MCP: runbooks
  -> Evidence Store
       -> tenant-scoped normalized evidence
  -> ops-brain RCA Workflow
       -> retrieve and correlate evidence
       -> calculate anomalies and confidence
       -> generate cited incident report
  -> Human review / approval
```

Example MCP operations should expose safe application verbs, not vendor-native
arbitrary commands:

- `observability.search_logs`
- `observability.query_metrics`
- `observability.get_trace`
- `kubernetes.get_workload`
- `changes.get_deployments`
- `tickets.search_incidents`
- `runbooks.search`
- `kubernetes.get_events`
- `kubernetes.get_logs`
- `kubernetes.get_rollout_status`
- `infrastructure.plan_tenant_module`
- `infrastructure.get_provisioning_status`

Callers must not submit arbitrary SPL, Datadog queries, Kubernetes commands,
Terraform code, vendor SDK expressions, or shell commands directly.
Infrastructure calls must select an approved module and tenant-scoped parameters;
Terraform state and apply operations must use a restricted provisioner role.

## Tenant Isolation Requirements

Every tool configuration and invocation must carry:

- Server-derived tenant ID
- Authorized tool ID
- Tool-specific scope and allowed resource names
- Requested time range
- Correlation ID
- Caller identity and role
- Audit event ID
- Kubernetes namespace or dedicated cluster scope
- Terraform state boundary and module version

The model must not receive:

- Tenant credentials
- Secret values
- Credentials for tools outside the tenant's allowlist
- Evidence owned by another tenant
- Raw identity or authorization decisions

## Evidence Contract

Every normalized evidence item should include:

- Tenant ID
- Tool/provider ID
- Source ID
- Observation time
- Service and environment
- Resource or host identifiers
- Metric, log, trace, deployment, or ticket type
- Payload/reference limited to the approved scope
- Evidence ID and correlation ID

An investigation is not complete merely because the model produces prose.
The report must link conclusions to evidence IDs and mark unknowns explicitly.

## Investigation Workflow

P0 workflow stages:

1. Validate tenant and investigation request.
2. Resolve authorized tools.
3. Retrieve bounded metrics, logs, traces, deployments, and tickets.
4. Normalize observations into typed evidence.
5. Detect anomalies and correlate time, service, host, and change signals.
6. Identify candidate causes ordered by supporting evidence.
7. Record unavailable sources, alternative explanations, and unknowns.
   Continue with healthy evidence instead of cancelling for optional source failure.
8. Render the incident report with citations.
9. Request approval before any external side effect.

## Required bedrock-core Primitives

- Async stage and workflow execution
- Typed tool discovery and invocation
- Tool argument and result schema validation
- Policy allow/deny/approval decisions
- Deadlines and cancellation propagation
- Per-tool retry and concurrency policies
- Partial-result handling
- Tool and policy lifecycle events
- OpenTelemetry event export
- Streaming structured output
- Evaluation and replay support

## Required ops-brain Components

- Tenant-scoped tool registry
- MCP transport implementation
- Credential broker integration
- Provider-specific MCP servers
- Evidence normalizer
- Tenant-scoped evidence store
- Tenant Kubernetes namespace and Terraform state provisioning
- RCA workflow and report contract
- Policy-gated approval workflow
- Audit event writer
- Deterministic mock MCP servers for tests

## Provider Pilot Order

1. Mock MCP servers: logs, metrics, traces, deployments, tickets
2. Splunk: live bounded search and normalized log evidence
3. Loki/Prometheus/Tempo: vendor-neutral metrics, logs, and traces
4. Datadog: SaaS metric/log/trace and monitor integration
5. Kubernetes and change sources: workload/deployment context
6. Jira/ServiceNow: ticket and change evidence

Provider order can change, but the normalized evidence contract and tenant
boundary must exist before provider expansion.

## Exit Gates

### MCP pilot complete when

- A tenant can enable and disable tools.
- Tool credentials are never exposed to the model or API responses.
- Arbitrary vendor queries are rejected.
- Every tool call is bounded and audited.
- Tenant A cannot retrieve Tenant B evidence.
- The workflow can continue with partial evidence.
- An unavailable or denied source is recorded explicitly instead of silently canceling it.
- A second independent application has exercised the shared runtime primitives.

### RCA pilot complete when

- An anomaly produces a timeline and cited evidence.
- Unknown or insufficient evidence stays unknown.
- Metrics, logs, traces, deployments, and tickets can be correlated.
- The report is reproducible from stored evidence and configuration.
- No remediation action runs without approval.

## Explicitly Deferred

- Autonomous remediation
- Arbitrary model-generated vendor queries
- Cross-tenant tool sharing
- Public MCP server credential storage
- Arbitrary Kubernetes or Terraform execution
- Fine-tuned models
- Multi-agent orchestration until the single-workflow contract is proven
