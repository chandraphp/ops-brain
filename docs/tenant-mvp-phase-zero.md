# Tenant-Isolated Loki MVP: Phase 0

**Status:** Proposed; product-owner decisions are still required.

This document starts the tenant-isolated Loki MVP planning in ops-brain. It
does not claim that the current application is tenant-safe, and it does not
replace the v1.1 adoption roadmap. The existing roadmap places general
multi-tenant support in v2; approving this pilot requires an explicit scope
decision before implementation proceeds.

## Proposed Pilot Scope

- One design-partner organization and one service, `checkout`.
- Loki is the first log source; the initial signal is elevated error-log volume.
- An operator receives a cited investigation and can review or dismiss it.
- No automatic remediation, broad Splunk replacement, billing, or multi-region
  support in the pilot.
- The pilot remains unavailable to additional organizations until isolation
  tests, data handling, and incident response are reviewed.

These are working assumptions, not approved customer commitments.

## Proposed Data Flow

```text
Operator browser
  -> OIDC identity provider
  -> ops-brain API (validated user and organization membership)
  -> tenant-scoped job and persistence
  -> Loki connector or customer-side outbound collector
  -> normalized, bounded telemetry
  -> deterministic detector
  -> tenant-filtered runbook retrieval
  -> approved model provider for cited investigation text
  -> operator review and audit event
```

The API must derive the tenant from validated identity and server-side
membership. A caller-supplied tenant ID is a selector to authorize, never proof
of membership. Every asynchronous job, record, cache key, retrieval operation,
and audit event must carry the validated tenant context.

## Threats and Required Controls

| Threat | Current exposure / failure mode | Required pilot control |
|---|---|---|
| Cross-tenant report access | API reports currently live in a process-global dictionary with no tenant identity or authentication. | Authenticate requests, authorize tenant membership, and scope every read/write in the persistence layer. Add negative cross-tenant tests for API, jobs, cache, and retrieval. |
| Unauthenticated API access | REST routes currently have no authentication dependency. | Require verified OIDC identity for customer routes. Keep health checks minimal and expose no report or integration data. |
| SSRF through Loki URL | A configurable remote endpoint could target internal metadata, control-plane, or unrelated private hosts. | Prefer a customer-side outbound collector. If the service queries Loki, enforce an administrator-approved host allowlist, block unsafe address ranges after DNS resolution, and revalidate redirects and resolved addresses. |
| Credential exposure | Connector secrets are configured through environment variables in the current deployment example. | Store tenant secrets in a managed secret store, encrypt at rest with managed keys, redact logs/errors, restrict access, and support rotation and revocation. |
| Sensitive log/model leakage | Logs may contain credentials, personal data, or customer content. | Minimize and redact before persistence or model calls. Default to not sending raw log lines to an LLM; document provider retention and obtain customer approval for any exception. |
| RAG prompt injection | Runbooks and retrieved incidents are untrusted content. | Preserve source ACLs in retrieval, label retrieved content as data, test malicious instructions, cite source IDs, and require human review. |
| Cost or resource exhaustion | Unbounded queries and repeated investigations can consume customer and model resources. | Bound time ranges, result counts, context size, per-tenant concurrency, request rate, and model spend. Add cancellation and timeout behavior. |
| Support/operator misuse | Privileged access could expose tenant logs or credentials. | Audit privileged access, use time-limited break-glass authorization, and avoid routine support access to raw customer data. |
| Data retained after offboarding | In-memory report storage will not provide clear retention or deletion semantics once persistence is added. | Define retention, export, deletion, backup expiry, and deletion verification before storing pilot customer data. |

## Proposed Safe Defaults

1. Use OIDC for user authentication and server-side organization membership for
   tenant authorization; do not trust a tenant header by itself.
2. Keep the product API private until authentication is enforced. The current
   Compose/API setup is for local development, not customer deployment.
3. Prefer an outbound customer-side collector for private Loki installations.
   Do not ask customers to expose Loki to the public internet.
4. Persist normalized aggregates and evidence references, not unredacted raw
   logs, unless the pilot owner explicitly approves a documented exception.
5. Do not send raw logs to a model provider by default. LLM output is advisory;
   no automated action receives production credentials.
6. Start with tenant IDs on every persisted row and enforce tenant scoping in
   repositories. Evaluate database row-level security as defense in depth and
   test it with the production connection-pooling model before relying on it.

## Decisions Required Before Phase 1

| Decision | Recommended default | Owner / status |
|---|---|---|
| Pilot organization and service | One design partner, checkout service | Product owner: open |
| Loki connectivity | Outbound customer-side collector; no public Loki endpoint | Product/security: open |
| Identity provider and roles | OIDC; organization admin and operator roles | Product owner: open |
| Data sent to model provider | No raw logs; only redacted, bounded evidence after approval | Customer/security: open |
| Retention and deletion | Short, documented pilot retention; purge primary and derived records on request | Customer/legal: open |
| Region and data residency | Single explicitly selected region for pilot | Product/legal: open |
| Alert class and success criteria | Error-log rate; set precision, recall, delay, and alert-volume targets from replay data | SRE/product: open |
| Notification destination | Human-reviewed dashboard/API first; choose one destination after pilot feedback | Product owner: open |

## Phase 0 Exit Gate

Do not begin tenant or ingestion implementation until the product owner and
security reviewer approve the pilot scope, connectivity model, identity and
roles, model-data policy, retention/deletion policy, region, and measurable
detection targets. Then update the v1.1/v2 roadmap explicitly so this pilot
does not silently contradict the current adoption priorities.

## Current Implementation Gaps

- `ops_brain.api.routes` now uses a tenant-scoped report repository. Local mode
  supports an in-memory store or SQLite persistence, but production OIDC
  identity and organization membership verification are not implemented yet.
- The API exposes investigate, scan, and report routes. Mock mode uses a
  server-configured local tenant; customer-facing routes still require the
  production OIDC tenant resolver before deployment.
- The current deployment docs and Compose file are developer examples, not a
  hardened multi-tenant deployment.
- The app has no Loki connector today. The existing Splunk connector and RAG
  implementation must not be assumed to provide Loki or tenant isolation.