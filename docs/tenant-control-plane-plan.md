# Tenant Control Plane and Data Plane Plan

**Status:** Proposed
**Scope:** ops-brain SaaS infrastructure
**Precondition:** Phase 0 product/security decisions approved

## Goal

Provision one isolated tenant footprint at onboarding and enforce the same
isolation across application data, Kubernetes, Terraform, MCP, queues, caches,
secrets, object storage, audit logs, backups, and deletion.

## Platform Layers

### Control plane

- OIDC authentication and organization membership
- Tenant registry
- Tool registry
- Credential reference registry
- Terraform provisioning catalog
- MCP gateway registration
- Policy and role management
- Billing and quotas
- Audit search and support approval
- Tenant offboarding

### Tenant data plane

- Kubernetes namespace or dedicated cluster
- Tenant evidence database/schema
- Tenant cache and queue namespace
- Tenant object storage prefix/bucket policy
- Tenant secret scope
- Tenant MCP deployments
- Tenant audit stream
- Tenant backup and retention policy

## Phase 1: Tenant foundation

Required implementation:

1. OIDC authentication dependency.
2. Server-derived tenant and role context.
3. Persistent organization, member, role, and tool configuration tables.
4. Tenant-scoped repositories and row-level security.
5. Tenant-scoped report and investigation storage.
6. Tenant-scoped cache and queue keys.
7. Secret references in a managed secret store.
8. Audit events for every read, write, tool call, and provisioning action.

Exit gate:

- No API route accepts tenant identity as proof.
- Cross-tenant API tests pass.
- Database and cache isolation tests pass.
- Credential and audit data cannot cross tenants.

## Phase 2: Kubernetes tenant footprint

Required implementation:

1. One namespace per tenant on the shared cluster.
2. Tenant service accounts and workload identities.
3. NetworkPolicies denying cross-tenant traffic.
4. ResourceQuota and LimitRange resources.
5. Pod Security Admission.
6. Tenant-specific secrets and ConfigMaps.
7. Tenant-specific MCP Deployments.
8. Tenant worker and evidence services.
9. Tenant labels and audit annotations on every workload.

The control plane must not receive cluster-admin credentials. Provisioning must
use a restricted runner role that is allowed to operate only approved modules.

Exit gate:

- Tenant A network traffic cannot reach Tenant B workloads.
- Tenant A service accounts cannot read Tenant B secrets or namespaces.
- Tenant quota exhaustion is isolated to one tenant.
- Tenant workloads are labeled and auditable.

## Phase 3: Terraform catalog and state

Required implementation:

1. Approved Terraform module catalog.
2. One isolated state boundary per tenant.
3. Separate state locking and IAM role.
4. Customer-managed encryption key or key policy.
5. State versioning and retention.
6. Plan/result audit records.
7. Approval workflow for infrastructure changes.
8. Tenant-scoped outputs and secret handling.

No tenant can submit arbitrary modules or Terraform providers. Only catalog
modules and approved parameters are accepted.

Exit gate:

- Tenant A cannot read or lock Tenant B state.
- State encryption and IAM policies are verified.
- Plan and apply results are auditable.
- Offboarding removes or revokes the tenant state boundary.

## Phase 4: MCP isolation

Required implementation:

1. Tenant tool registry.
2. Tenant-scoped secret references.
3. Shared gateway with strict tenant policy.
4. Tenant-specific MCP deployments for sensitive provider integrations.
5. Safe operation allowlist.
6. Circuit breakers and per-tool health state.
7. Partial-result evidence normalization.
8. Replay and audit support.

Safe MCP operations include bounded reads of logs, metrics, traces, deployments,
tickets, runbooks, and approved workload status.

Forbidden operations include arbitrary vendor queries, shell access, Secret
retrieval, RBAC changes, namespace changes, cluster-admin access, and
cross-tenant resource discovery.

Exit gate:

- MCP tool configuration cannot cross tenants.
- Credentials cannot be returned or logged.
- An unavailable server produces partial evidence and explicit unknowns.
- Tenant tools can be disabled independently.

## Phase 5: Enterprise isolation tier

Offer dedicated infrastructure for customers requiring stronger isolation:

- Dedicated Kubernetes cluster or virtual cluster
- Dedicated cloud account/project/subscription
- Dedicated database and evidence store
- Dedicated Terraform state and encryption key
- Dedicated MCP deployments
- Dedicated backup and restoration process
- Dedicated support and audit export

## Decommissioning

Tenant deletion must:

1. Disable and revoke tool credentials.
2. Stop queued and scheduled work.
3. Remove MCP registrations.
4. Delete evidence, reports, caches, objects, and audit data according to policy.
5. Destroy or revoke tenant infrastructure through approved Terraform modules.
6. Delete or revoke Kubernetes resources and identities.
7. Delete or expire Terraform state.
8. Record deletion verification in the audit system.

## Security Verification

Automation must cover:

- Cross-tenant API denial
- Database row isolation
- Cache and queue isolation
- Object and secret isolation
- Terraform state isolation
- Kubernetes network policy
- Kubernetes RBAC and service-account impersonation
- MCP provider and resource isolation
- Backup and restore isolation
- Replay and deletion isolation
