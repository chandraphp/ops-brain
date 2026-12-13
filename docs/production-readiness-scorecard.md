# Production Readiness Scorecard

## Audit scope

This is a repository-grounded readiness audit, not a production authorization.
It does not enable live customer execution.

## Current test evidence

- ops-brain: 222 tests pass in the current workspace.
- bedrock-core: 56 tests pass in the current workspace.
- One existing Starlette deprecation warning remains in ops-brain tests.
- Controlled HTTPS/JWKS tests pass locally.
- No live third-party observability endpoint was contacted.

## End-to-end call graph

1. API tenant resolution: `app/ops_brain/tenant/context.py`
2. Adapter and capability lookup: `app/ops_brain/integration/registry.py`
3. Declarative HTTP configuration: `app/ops_brain/integration/onboarding.py`
4. Connection authorization: `app/ops_brain/integration/authorization.py`
5. Pinned transport: `app/ops_brain/integration/secure_transport.py`
6. Evidence normalization: `app/ops_brain/investigation/evidence.py`
7. RCA: `app/ops_brain/investigation/rca_agent.py`
8. Report persistence: `app/ops_brain/tenant/store.py`
9. Execution budget: `bedrock-core/src/bedrock_core/budget.py`

These components exist, but they are not enforced by one mandatory production investigation orchestrator in every API entry point.

## Scorecard

| Requirement | Implementation | Test evidence | Status | Risk | Required remediation |
|---|---|---|---|---|---|
| Verified OIDC identity | PyJWT claim validation with issuer, audience, expiry, subject, tenant, organization checks | Signed JWT and tenant API tests | Partially tested | JWKS endpoint security and JWKS cache integration need deployed validation | Implement JWKS endpoint allowlist/SSRF controls and validated JWKS deployment tests |
| Tenant isolation | Tenant-keyed in-memory and SQLite report stores; tenant context dependency | Cross-tenant API/store tests | Partially tested | Mock identity and local SQLite do not establish production isolation | Add verified identity, durable tenant schema, database isolation, and cross-tenant authorization |
| Credential storage | In-memory and environment secret resolvers | Cross-tenant and redaction tests | Partial/mock | Environment variables are not a production customer secret store | Integrate an approved secret manager; add rotation and audit |
| Destination authorization | Tenant, adapter, host, port, path, method, credential, and expiry policy | Authorization unit tests | Partially tested | Authorization policy is not automatically linked to every direct adapter call | Require authorization context in all live adapter entry points |
| SSRF and pinned transport | Host allowlist, private-IP rejection, DNS double-check, pinned IP, redirect block | Local connection-factory and local HTTPS tests | Partial | Live HTTP pooling/reuse, exact rebinding behavior, and proxy behavior are not proven | Use a production HTTP transport with pinned-connection support and deployed integration tests |
| JWKS retrieval | Cache, TTL, RSA/RS256 allowlist, KID selection | Controlled cache tests | Partially tested | HTTP JWKS endpoint lacks explicit endpoint allowlist and SSRF validation | Add safe JWKS endpoint policy, discovery, failure, and rotation tests |
| Live adapter execution | Declarative HTTP adapter; live execution remains disabled | Local HTTPS test | Partially tested | Real providers are not exercised; one test loopback exception exists | Keep live disabled until production authorization and provider contract are available |
| Evidence provenance | Canonical evidence includes source, timestamp, adapter, source ID, hash, query | Evidence and contract tests | Implemented for fixtures | Real schema and source identity behavior is not validated | Add real provider contract validation and source-ID stability tests |
| Investigation conclusion | Timeline, correlation, unknown fallback, evidence references | Synthetic and unknown tests | Partial | Retrieval confidence is not root-cause confidence; local models can produce unstructured output | Add deterministic evidence validation and hypothesis statuses; require human confirmation |
| RCA evidence references | RCA supporting evidence is built from documents | Evidence validation tests | Partial | Some report paths do not set tenant/investigation metadata consistently | Centralize report metadata and reject every unverified source reference |
| Execution budget | Thread-safe in-process ledger; model, tool, token, duration, and cost fields | Budget/concurrency tests | Partially tested | Process-local and non-durable; provider usage is not reconciled for exceptions | Persist/integrate budget storage and settle actual provider usage |
| Tool and retry accounting | Tool reservations and retry helper preserve failed attempts; unknown cost remains unknown | P0 retry and budget tests | Implemented for in-process mock execution | Final retry settlement and provider usage are not reconciled with real providers | Implement provider-reported usage and retry settlement in the real adapter transport |
| Adapter-call accounting | Evidence collector and live declarative adapter paths reserve/settle tool calls | P0 evidence and live local HTTPS tests | Implemented for supported mock/declarative paths | Direct application-defined connectors can still bypass unless they adopt the protocol | Mandate execution context in every production adapter implementation |
| Model-call accounting | Runtime reserves model calls and failed calls preserve unknown cost | P0 budget tests and Runtime tests | Implemented for in-process mock execution | Provider-reported actual cost and token usage are not reconciled on every failure | Add provider-specific failed-call settlement and persistent accounting |
| Partial reports | Orchestrator and unknown handling exist | Orchestrator and unknown tests | Partial | Not every pipeline entry point adds budget/exhaustion/tenant metadata | Centralize partial-report assembly at the investigation boundary |
| Report persistence | In-memory and SQLite stores | Tenant/store/API tests | Partial | SQLite tenant filtering is application-level and process-local | Define production database isolation and encryption/retention policy |
| Approval persistence | SQLite approval lifecycle persists exact hash, tenant, environment, capabilities, version, expiry, and status | P0 SQLite approval tests | Implemented for local SQLite | State is process-local and SQLite is not production tenant-isolated storage | Replace with durable tenant-isolated approval storage and production migration |

## Execution-path classification

| Path | Status | Findings |
|---|---|---|
| `OpsApp.ask()` | Partially protected | Passes execution context to RCA/model, but direct retriever work has no separate budget reservation. Mock mode can auto-create context. |
| `OpsApp.investigate()` | Protected in direct calls | Requires tenant matching and passes context to RCA. Direct calls without context may use mock fallback. |
| `OpsApp.scan()` | Protected in direct calls | Requires shared context and forwards it to pipeline/RCA. Raw mock event path is not live evidence. |
| `OperationalIntelligencePipeline.process()` | Partial | Requires context and forwards it to RCA; retriever indexing is not adapter evidence and has no independent budget reservation. |
| `OpsApp.scan_splunk()` | Implemented for mock retrieval accounting | Reserves tool call and settles successful search or preserves failed unknown usage; live retrieval remains disabled. |
| `RCAAgent.investigate()` | Partial | Accepts optional context and Runtime reserves model calls, but direct callers can omit it. |
| `EvidenceCollector.collect()` | Implemented for in-process mock execution | Reserves adapter calls, filters tenant mismatch, and fails with unknown usage on exceptions. |
| Declarative `execute()` | Partial | Mock fixture transport may execute without context; live transport remains disabled; direct `execute_authorized()` exists. |
| `execute_live()` | Protected by gate | Requires context and live enablement, but production activation and transport approval are absent. |
| API `/investigate`, `/scan`, `/splunk/scan` | Implemented for mock context propagation | Routes pass tenant ID and a shared execution context; non-mock identity still fail-closes until verified OIDC/JWKS configuration. |
| Startup Splunk search | Remediated | `OpsApp.startup()` no longer searches or indexes mock/Splunk events; retrieval requires explicit investigation calls. |

## Cost accounting findings

- In-process ledger is thread-safe for one process, but no cross-process persistence.
- Reservations support model, input, output, tool, duration, and estimated cost.
- The provider cost field is estimated; unknown cost must remain unknown.
- Failed model calls now use `fail()` and preserve unknown cost rather than silently canceling incurred usage.
- Failed adapter and retry attempts preserve reservation usage and mark unknown provider cost where actual cost is unavailable.
- Retry attempts settle or fail each attempt under the shared execution context; real provider-reported usage is still not reconciled.
- Response bytes and provider-reported retrieved records are not settled by the actual declarative adapter call.
- `IncidentReport.cost_status` is a hardcoded field and does not derive from provider usage.
- `BudgetLedger.is_expired()` and duration accounting should be validated against concurrent active operations before production use.

## Investigation quality findings

- A confirmation is not deterministic: only retrieval evidence, timeline, and LLM JSON parsing exist.
- `confidence` is computed from retrieval quantity/diversity/quality/timestamp coverage, not causality confidence.
- The mock Ollama fallback can produce unknown results, which is safe but not real RCA accuracy.
- Correlation signals are temporal or service/trace/signature based; they do not establish confirmation.
- Evidence references in reports are mostly built from retrieved documents.
- Cross-tenant evidence is filtered in the evidence collector.
- Duplicate and conflicting evidence exists in controlled classes, but it is not complete in every report pipeline.
- The direct raw-event pipeline does not populate tenant/investigation fields until route-level metadata is added.

## Release blockers

### Controlled single-tenant pilot blockers

1. Wire a trusted tenant and execution context through every API investigation entry point.
2. Startup Splunk retrieval has been removed; explicit retrieval still requires provider usage reconciliation and authorization.
3. Add a production HTTP transport settlement model for retries, bytes, failures, and partial responses.
4. Require connection authorization and secret resolution for every live adapter call.
5. Persist budget and audit records with tenant attribution.
6. Validate one provider contract against a real authorized non-production account.

### Production multi-tenant blockers

1. Verified OIDC deployment with issuer, audience, JWKS, key rotation, and organization membership.
2. Durable tenant isolation in reports, adapters, credentials, evidence, approvals, and budgets.
3. Production secret manager with rotation and auditable access.
4. Distributed atomic budget reservations and cost reconciliation.
5. Pinned HTTPS transport tested against HTTP connection reuse and proxy behavior.
6. End-to-end evidence provenance and human root-cause confirmation policy.
7. Deployment approval and rollback controls.

### Deferred improvements

- Additional vendor adapters
- Autonomous generated adapter execution
- MCP tool expansion
- Dashboard redesign
- Advanced model routing
- Distributed observability cost accounting

## Minimum next step

Do not add another framework component. Implement one narrow, read-only authorized Splunk Cloud contract in a non-production environment only after:

1. A verified tenant identity dependency supplies the tenant and execution context.
2. `OpsApp.scan()`, `/scan`, `/investigate`, and `/splunk/scan` share that context.
3. Startup retrieval is removed from startup and explicit investigation paths require tenant context and execution context.
4. A real adapter call reserves tool/record/byte/duration budget and settles or reports usage on success/failure/retry.
5. SQLite/report storage is verified with cross-tenant denial and tenant/investigation metadata.
6. Retrieved evidence and the RCA report are reviewed for one known checkout incident.

## Final readiness conclusion

**Readiness for a controlled single-tenant mock fixture pilot: Improved, with startup retrieval and P0 accounting remediated.**

**Readiness for real read-only provider integration: Blocked.**

**Readiness for multi-tenant production: Blocked.**

The project has useful offline foundations and local HTTPS proof, but it does not yet demonstrate that every production execution path is tenant-aware, budget-accounted, fail-safe, and persisted under one shared context.
