# Architecture Assessment

**Date:** 2026-12-09
**Status:** Assessment complete; implementation not started

## Executive Summary

The two-repository direction is legitimate:

- **bedrock-core** owns domain-neutral runtime primitives.
- **ops-brain** owns SRE workflows, providers, evidence, and incident behavior.
- MCP is a sensible tenant tool integration transport.
- Partial results and explicit unknowns are stronger defaults than autonomous conclusions.
- Kubernetes and Terraform can provide tenant infrastructure isolation.

The current implementation is a strong local integration prototype, not yet a
multi-tenant SaaS platform. The most important current gap is tenant isolation:
authentication, persistence, MCP credentials, Kubernetes, Terraform state,
evidence, queues, caches, and audit data are not tenant-safe yet.

## What Is Sound

### 1. Runtime/application separation

bedrock-core should remain unaware of Splunk, Loki, Datadog, Kubernetes,
Terraform, incidents, tenants, and MCP SaaS concerns. ops-brain is the correct
owner of all of those concepts.

### 2. Evidence-based RCA

A report should cite observed evidence and mark unknowns. It should not infer a
root cause solely from model prose. This is essential for production trust.

### 3. Provider abstraction

Splunk currently demonstrates a domain-specific Connector boundary. Additional
providers should implement the same application pattern rather than entering
bedrock-core as vendor-specific public APIs.

### 4. P0 runtime hardening

Retries, cancellation, deadlines, stage execution, event emission, and export
attributes provide useful foundations for multi-tool workflows.

### 5. MCP boundary

MCP is appropriate for tool discovery and typed invocation. MCP must not own
authentication, tenant identity, RCA policy, or incident schemas.

## What Is Not Ready

### 1. Tenant isolation

The existing REST report store is process-global and has no tenant identity.
Authentication and authorization are absent. Reports, async jobs, caches,
retrieval results, queues, and audit events cannot be considered tenant-safe.

### 2. Secret and credential isolation

Tenant provider credentials must not be stored in application environment
variables or shared volumes. They require a managed secret store, per-tenant
bindings, rotation, and revocation.

### 3. Persistent evidence

The current report and retriever behavior is not a durable tenant evidence
system. Production needs an evidence store with retention, deletion, backup,
restore, source metadata, and tenant ownership.

### 4. MCP failure handling

An unavailable MCP server must not stop all investigation. The runtime needs
partial-result aggregation, retries, health state, replay, and explicit source
availability metadata.

### 5. Kubernetes isolation

Namespaces are a starting point, not a complete tenant security boundary.
Network policies, service accounts, secrets, resource quotas, pod security,
workload identity, audit access, and tenant-scoped operators are also required.

### 6. Terraform state isolation

Terraform state can contain sensitive values and topology. State must never be
shared across tenants. Every tenant needs an isolated backend, encryption key,
IAM role, lock, audit trail, and controlled module catalog.

## Recommended Deployment Model

Use a control plane and tenant data planes.

```text
Control plane
  -> OIDC identity and organization membership
  -> tenant registry and tool registry
  -> policy engine
  -> Terraform provisioner
  -> MCP gateway
  -> audit and operations

Tenant data plane
  -> tenant namespace or dedicated cluster
  -> tenant service accounts and secrets
  -> tenant evidence database
  -> tenant queue and cache
  -> tenant object storage
  -> tenant MCP deployments
  -> tenant Kubernetes and Terraform state
```

### MVP isolation

For the first SaaS pilot:

- Shared cluster and shared stateless control-plane services
- Dedicated Kubernetes namespace per tenant
- Dedicated database/schema per tenant
- Tenant-specific object-store prefixes
- Tenant-specific cache and queue namespaces
- Separate Terraform state backend prefix or bucket
- Separate encryption key or key policy per tenant
- Tenant-specific managed secret reference
- NetworkPolicies denying cross-tenant traffic
- Dedicated service account and workload identity per tenant
- Shared MCP gateway only for stateless operations
- Tenant-specific MCP deployments for sensitive provider integrations

### Enterprise isolation

Move customers requiring higher isolation to:

- Dedicated Kubernetes cluster or virtual cluster
- Dedicated cloud account/project/subscription
- Dedicated database and evidence store
- Dedicated Terraform state backend and encryption key
- Dedicated MCP deployments
- Dedicated backup, retention, support, and audit configuration

## MCP Server Availability Policy

The investigation policy should distinguish:

- **Healthy:** tool returns complete evidence.
- **Degraded:** tool returns partial evidence or stale approved cache.
- **Unavailable:** tool does not respond; source is marked unknown.
- **Denied:** tenant policy or tool authorization rejects the call.
- **Replay pending:** the request is queued for later collection.
- **Fatal:** tenant authorization or system safety policy fails.

An unavailable optional source must not cancel the complete workflow. Evidence
from healthy tools should continue to be evaluated. The final report must state
what sources were unavailable and what conclusions therefore remain unknown.

## Kubernetes Operations

MCP operations should expose approved read-only functions:

- deployment status
- pod and workload health
- container log retrieval
- Kubernetes events
- resource usage
- rollout history
- replica status
- recent service conditions

Do not expose:

- arbitrary kubectl commands
- pod exec or shell access
- Secret retrieval
- namespace or RBAC mutation
- cluster-admin operations
- cross-namespace discovery

## Terraform Catalog

Tenants should select approved infrastructure modules, not submit arbitrary
Terraform code.

Recommended modules:

- tenant namespace
- tenant MCP deployment
- tenant evidence database
- tenant queue and cache
- tenant object storage
- tenant secret bindings
- tenant network policy
- tenant backup schedule
- provider integration

Every module run requires:

- server-derived tenant ID
- approved module version
- plan artifact
- operator or tenant approval as required
- isolated state backend
- tenant IAM role
- encrypted backend
- audit event
- plan/result retention

No app process should have broad cross-tenant Terraform or Kubernetes rights.

## Security and Isolation Exit Gate

The system is not tenant-safe until automated tests prove:

- cross-tenant API reads and writes are denied
- cross-tenant report, evidence, cache, queue, and audit access are denied
- tenant secrets cannot be read or used outside their tenant
- Terraform state cannot be read or locked across tenants
- Kubernetes NetworkPolicies deny cross-tenant traffic
- Kubernetes service accounts cannot impersonate other tenants
- MCP tool allowlists block unauthorized providers and resources
- unavailable tools produce partial reports and explicit unknowns
- replay and deletion work without cross-tenant effects
- backup restore is isolated by tenant
- support access is audited and time-limited

## Final Architecture Assessment

**Verdict:** Legitimate and technically coherent.

**Not yet legitimate for production:** tenant identity, persistence, MCP secret
binding, tenant Kubernetes infrastructure, Terraform state isolation, audit,
retention, deletion, and cross-tenant negative testing.

The next product milestone should be a tenant isolation foundation with mock MCP
partial failure, before provider expansion or more AI feature work.
