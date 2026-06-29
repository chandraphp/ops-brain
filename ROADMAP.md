# Roadmap

## ✅ v1.0.0 — Complete

Full investigation engine with RAG, structured RCA, operational intelligence,
output adapters, REST API, AI observability, and evaluation harness.
See [RELEASE.md](RELEASE.md) for the full capability list.

## v1.1 — Adoption (next)

Focus: make the platform usable without needing a live Splunk instance or
manual queries. Priority order set by user feedback from v1.0 adoption.

| Feature | Rationale |
|---|---|
| Scheduled investigations | Proactive scanning without manual trigger |
| Alert enrichment | Enrich PagerDuty/OpsGenie alerts automatically |
| Dynatrace connector | Second data source proves Connector interface generalises |
| Persistent report store | `GET /incident/{id}` survives restarts |
| Historical similarity | "Have we seen this before?" reduces MTTR |

## v1.2 — Intelligence depth

| Feature | Rationale |
|---|---|
| Service topology awareness | Graph-based correlation (beyond the static dependency map) |
| Better correlation strategies | Causal inference, not just time proximity |
| Investigation dashboard | Web UI for browsing and comparing reports |
| PromptRegistry persistence | Prompt versions survive across deployments |

## v2.0 — Operational platform

| Feature | Rationale |
|---|---|
| Multi-agent investigations | Parallel sub-investigations per service/layer |
| Human-in-the-loop approval | Required before any automated action |
| Safe remediation suggestions | Policy-gated, auditable, reversible only |

## What we will not build (deliberately)

- Autonomous remediation without human approval
- Fine-tuned or domain-specific models (ops-brain is model-agnostic by design)
- Kubernetes operators (out of scope for v1.x)
- Multi-tenant support (v2+ concern)

## Adoption criteria (before v1.1 scope is finalised)

Before deciding what v1.1 contains:
- Can another engineer install ops-brain in under 15 minutes?
- Can they reproduce an investigation from the sample data?
- Can they understand why the RCA reached its conclusions?
- Can they write a new connector without modifying bedrock-core?

Answers to these questions — not feature requests — set v1.1 priorities.
