# Framework Gap Log

Every time ops-brain needs a capability that bedrock-core doesn't have,
it is logged here **before** any workaround is implemented.

| ID | Priority | Discovered | Description | Status | bedrock-core version |
|---|---|---|---|---|---|
| GAP-001 | P0 | 2026-06-23 | No `Connector` base class — SplunkConnector had no lifecycle, health-check, or retry from the framework | ✅ Resolved | v0.1.0 |
| GAP-002 | P0 | 2026-06-23 | No app lifecycle hooks — connectors initialised manually, no async startup/shutdown | ✅ Resolved | v0.1.0 |
| GAP-003 | P1 | 2026-06-23 | No `PromptRegistry` — prompts are inline strings, no versioning or templating | ⏳ Open | v0.3 target |
| GAP-004 | P1 | 2026-06-23 | No `Retriever` abstraction — naive full-context injection, will hit token limits at scale | ⏳ Open | v0.4 target |
| GAP-005 | P0 | 2026-06-23 | No unified configuration system — no hierarchy, validation, or secret management | ✅ Resolved | v0.1.0 |
| GAP-006 | P0 | 2026-12-09 | No typed async tool protocol for MCP or approved external tools | ⏳ Open | Evidence required |
| GAP-007 | P0 | 2026-12-09 | No policy/approval primitive for tool invocation and side effects | ⏳ Open | Evidence required |
| GAP-008 | P1 | 2026-12-09 | No tenant-scoped MCP tool registry or credential broker | ⏳ Open | ops-brain application scope |
| GAP-009 | P1 | 2026-12-09 | No normalized cross-tool evidence contract for logs, metrics, traces, changes, and tickets | ⏳ Open | ops-brain application scope |
| GAP-010 | P1 | 2026-12-09 | No cross-provider async fan-out with partial results and bounded concurrency | ⏳ Open | Evidence required |
| GAP-011 | P0 | 2026-12-09 | No authentication or verified server-derived tenant identity; local tenant context and SQLite store exist, OIDC remains open | ⏳ Partial | ops-brain application scope |
| GAP-012 | P0 | 2026-12-09 | No tenant-scoped persistent evidence, cache, queue, audit, or deletion lifecycle; report SQLite persistence is the first slice | ⏳ Partial | ops-brain application scope |
| GAP-013 | P0 | 2026-12-09 | No tenant Kubernetes namespace, RBAC, network-policy, quota, or secret provisioning | ⏳ Open | ops-brain/infra scope |
| GAP-014 | P0 | 2026-12-09 | No per-tenant Terraform state, IAM, encryption, lock, audit, or module catalog | ⏳ Open | ops-brain/infra scope |
| GAP-015 | P1 | 2026-12-09 | No tenant MCP credential broker or tenant-specific MCP deployment model | ⏳ Open | ops-brain application scope |
| GAP-016 | P1 | 2026-12-09 | No unavailable-source and partial-result report semantics | ⏳ Open | Evidence required |

## How to add a gap

1. Open a GitHub issue on **bedrock-core** describing the missing capability.
2. Add a row here with P0/P1 priority and link the issue.
3. Implement only the minimum workaround to unblock ops-brain.
4. When bedrock-core ships the fix, update Status and version columns.

**Do not implement framework capabilities inside ops-brain.**
