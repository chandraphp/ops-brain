# Gap Analysis

## Framework gaps

| Gap | Current state | Required state | Priority |
|---|---|---|---|
| Execution budgets | Ollama timeout is configured; no runtime budget object | Max calls, tokens, tools, duration, cost, and graceful degradation | P0 |
| Structured outputs | Best-effort JSON parsing | Typed schema validation, provider fallback, no silent malformed acceptance | P0 |
| Model routing | Provider selected from configuration | Capability- and task-based routing with bounded escalation | P1 |
| Tool registry | Not present | Typed tools with tenant, capability, side-effect, and audit metadata | P1 |
| Policy enforcement | None in generic runtime | Runtime policy gate for every tool/evidence operation | P0 |
| Cost tracking | Provider usage and estimated cost partially exist | Model, tool, query, data, and tenant-attributed totals | P1 |

## Integration gaps

| Gap | Current state | Required state | Priority |
|---|---|---|---|
| Adapter discovery | None | Permission-aware capability discovery | P0 |
| Declarative adapters | Splunk/S3-like code connectors only | Typed HTTP/declarative mappings | P0 |
| Adapter registry | Prompt and skill registries only | Tenant and capability registry | P0 |
| Field mapping | Vendor/native parsing in normalizer | Validated canonical mapping with unknown fields preserved | P0 |
| Live provider calls | Splunk connector exists; unverified production behavior | Contract and sandboxed read-only execution | P1 |
| Code generation | Not implemented | Generation only after declarative failure, isolated and approval-gated | P2 |

## Investigation gaps

| Gap | Current state | Required state | Priority |
|---|---|---|---|
| Canonical evidence | Dictionaries and `Document` objects | Typed log, metric, trace, evidence reference, and finding contracts | P0 |
| Deterministic analysis | Spike and error-rate detectors | Unit-safe counts, denominators, baselines, latency, and customer impact | P0 |
| Hypothesis model | Free-text report fields | Typed hypothesis status and validation evidence | P1 |
| Unknown handling | `unknowns` list and fallback parsing | Typed root-cause status and explicit missing evidence | P1 |
| Evidence validation | Basic retrieval and citation creation | Reference existence, time match, denominator, contradiction checks | P1 |

## Security gaps

| Gap | Current state | Required state | Priority |
|---|---|---|---|
| Tenant identity | Fixed mock tenant or fail-closed non-mock | Verified OIDC and organization membership | P0 |
| Isolation | Local app/store checks and test overrides | Trusted server context plus database isolation | P0 |
| Credentials | Environment/config patterns | Secret references, redaction, short-lived least privilege | P0 |
| SSRF protection | Not implemented | Endpoint allowlists and IP/DNS validation | P0 |
| Generated code | Not implemented | Isolated execution and promotion approval | P2 |
| Ticket writes | Offline draft only | Approval-bound idempotent external writes | P1 |

## Cost gaps

| Gap | Current state | Required state | Priority |
|---|---|---|---|
| Model cost | Partial provider usage/cost fields | Central tenant-attributed accounting | P1 |
| Query cost | None | Bounded time-range, cardinality, and provider estimate tracking | P1 |
| Context size | Raw/evidentiary retrieval | Progressive evidence construction and caching | P1 |
| Retries | Ad hoc | Explicit model/query retry and escalation limits | P1 |
