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

## How to add a gap

1. Open a GitHub issue on **bedrock-core** describing the missing capability.
2. Add a row here with P0/P1 priority and link the issue.
3. Implement only the minimum workaround to unblock ops-brain.
4. When bedrock-core ships the fix, update Status and version columns.

**Do not implement framework capabilities inside ops-brain.**
