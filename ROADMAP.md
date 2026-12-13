# Roadmap

## ✅ v1.0.0 — Complete

Full investigation engine with RAG, structured RCA, operational intelligence,
output adapters, REST API, AI observability, and evaluation harness.
See [RELEASE.md](RELEASE.md) for the full capability list.

## v1.1 — Live data and persistence (next)

Focus: make the platform usable without needing a live Splunk instance or
manual queries. Priority order set by user feedback from v1.0 adoption.

Tool evaluation and acceptance gates: [Observability Integration Assessment](docs/observability-integration-assessment.md).
Documented APIs are candidates, not live integration or security validation.

| Feature | Rationale |
|---|---|
| Scheduled investigations | Proactive scanning without manual trigger |
| Alert enrichment | Enrich PagerDuty/OpsGenie alerts automatically |
| Datadog connector | Second SaaS data source proves provider substitution |
| Loki/Prometheus/Tempo pilot | Vendor-neutral local logs, metrics, and traces |
| SRE dashboard | Dark operations console with live-style KPIs, activity, incidents, services, and sources |
| Persistent report store | `GET /incident/{id}` survives restarts |
| Partial-result resilience | Missing providers produce evidence gaps, not investigation cancellation |
| Historical similarity | "Have we seen this before?" reduces MTTR |

## v1.2 — Tenant isolation foundation

| Feature | Rationale |
|---|---|
| OIDC authentication | Verify user identity before customer routes |
| Server-derived tenant identity | ✅ Local foundation: server-configured tenant context; OIDC verification remains |
| Persistent tenant-scoped reports | ✅ SQLite and in-memory tenant repositories; PostgreSQL adapter remains |
| Tenant row and retrieval isolation | Database, cache, queue, and RAG retrieval use tenant context |
| Secret and credential binding | Provider credentials are tenant-scoped and rotatable |
| Cross-tenant denial tests | CI proves API, report, evidence, and retrieval isolation |
| Retention, export, and deletion | Tenant offboarding has deterministic primary and derived-data handling |

See [Tenant MVP Phase 0](docs/tenant-mvp-phase-zero.md).

## v1.3 — Intelligence depth

| Feature | Rationale |
|---|---|
| Service topology awareness | Graph-based correlation (beyond the static dependency map) |
| Better correlation strategies | Causal inference, not just time proximity |
| Investigation detail views | Connect report detail and RCA evidence views to the dashboard |
| PromptRegistry persistence | Prompt versions survive across deployments |

## v2.0 — Tenant MCP operational platform

Immediate implementation plan: [MCP Pilot Phase 1](docs/mcp-pilot-phase-1-plan.md).

| Feature | Rationale |
|---|---|
| Server-derived tenant identity | Prevent cross-tenant tool and evidence access |
| Tenant tool registry | Tenants enable only approved observability and workflow tools |
| MCP tool gateway | Standard tool discovery, invocation, auditing, and credential binding |
| Normalized multi-tool evidence | Correlate metrics, logs, traces, deployments, tickets, and runbooks |
| Cited multi-source RCA | Link every conclusion to tenant-scoped evidence and explicit unknowns |
| Human-in-the-loop approval | Required before any external side effect |
| Partial evidence and replay | Unavailable tools never silently cancel the investigation |
| Kubernetes read-only MCP | Approved workload, pod, log, event, and rollout operations only |
| Terraform tenant catalog | Approved infrastructure modules with isolated state and IAM |
| Safe remediation suggestions | Policy-gated, auditable, reversible-only proposals |

See [MCP and Multi-Tool RCA Goals](docs/mcp-and-multi-tool-goals.md) and
[Tenant Control Plane Plan](docs/tenant-control-plane-plan.md).

## What we will not build (deliberately)

- Autonomous remediation without human approval
- Fine-tuned or domain-specific models (ops-brain is model-agnostic by design)
- Arbitrary Kubernetes commands or tenant Terraform modules
- Autonomous or cross-tenant remediation

## Adoption criteria (before v1.1 scope is finalised)

Before deciding what v1.1 contains:
- Can another engineer install ops-brain in under 15 minutes?
- Can they reproduce an investigation from the sample data?
- Can they understand why the RCA reached its conclusions?
- Can they write a new connector without modifying bedrock-core?

Answers to these questions — not feature requests — set v1.1 priorities.
