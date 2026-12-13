# Implementation Plan

## Phase 0: Audit and baseline

Status: Ready to execute and partially documented.

Deliverables:

- Current-state audit
- Gap analysis
- Target state
- Existing test baseline
- Architecture decisions

Acceptance:

- Verified code paths distinguish implementations from aspirations
- Existing test suite passes
- No feature is claimed complete beyond test evidence

## Phase 1: Contracts and registries

Status: Implemented in the current workspace.

Implemented:

- Capability enum for logs, metrics, traces, services, health, and tickets
- Capability verification states: verified, declared, and unknown
- Adapter lifecycle: registered, validated, active, and disabled
- Tenant-scoped adapter registry
- Deterministic adapter selection by adapter ID
- Explicit unsupported-capability resolution
- Mock log adapter and working two-tenant demonstration
- `OpsApp.integration_registry` compatibility surface

Remaining from the full Phase 1 acceptance scope:

- Shared contract tests should be expanded before a new production adapter is added
- Declarative HTTP onboarding is intentionally deferred to Phase 2

Scope:

- Add generic capability and adapter contracts
- Add tenant-scoped adapter configuration
- Add capability verification status
- Add canonical log, metric, trace, and evidence reference types
- Add mock adapters and shared contract tests

Primary repository: `ops-brain` initially, with domain-neutral reusable pieces promoted to `bedrock-core` when needed.

Acceptance:

- Existing Splunk mock workflow passes
- Tenant-specific configuration cannot cross tenants
- Unsupported capabilities remain unknown
- Contract tests cover auth, query, pagination, normalization, and errors

## Phase 2: Declarative Integration Factory

Status: Implemented as a fixture-first, no-code declarative log integration slice.

Implemented:

- Validated onboarding configuration with tenant, endpoint, host allowlist, secret reference, limits, and field mapping
- GET and POST declarative request support
- Safe query parameter rendering
- JSON response parsing and bounded pagination
- Canonical log evidence with source, timestamp, service, severity, trace, and content hash
- HTTPS and private-address SSRF checks with DNS re-resolution comparison
- Authentication, malformed-response, timeout, retry, and response-limit errors
- Adapter validation report
- Fixture-based capability promotion through `IntegrationFactory`

Not implemented in this phase:

- Live DNS/connection rebinding hardening beyond two DNS validations
- MCP integration
- Production OIDC
- Code generation or sandbox execution
- Vendor-specific adapters

Scope:

- Onboarding schema validation
- API documentation and sample-response ingestion
- Schema discovery and field mapping proposals
- Declarative HTTP transport
- SSRF and secret-reference validation
- Contract fixtures and adapter caching

Acceptance:

- An unfamiliar mock HTTP log provider is onboarded without Python code
- Source fields map to canonical evidence
- Invalid URLs and secrets fail closed
- Live probing requires explicit permission

## Phase 3: Investigation integration

Status: Implemented as a fixture-first evidence collection and integration slice.
A pinned-IP HTTPS transport primitive is implemented and tested. It resolves approved
hostnames twice, rejects prohibited IP ranges, connects to the validated IP, verifies
TLS against the original hostname, preserves the original Host header, and does not
follow redirects. Live customer credentials remain disabled until deployment-time
policy and approval gates are complete.

Implemented:

- Capability-driven evidence collector
- Tenant-matched canonical evidence filtering
- Canonical evidence to `Document` conversion
- Source record and content-hash deduplication
- Deterministic evidence correlation and conflict reporting
- Cross-provider timeline reconstruction
- Explicit unsupported and missing evidence status
- `OpsApp.collect_evidence()` compatibility surface
- Live transport release gate

Still required:

- Connection-pinned HTTPS transport
- Redirect validation and credential destination binding
- Canonical evidence indexing in `SplunkRetriever` or a provider-neutral retriever
- Evidence quality fields in final reports
- Multi-provider tests through the complete existing RCA pipeline
- Live credential injection and exact-destination authorization approval

Scope:

- Replace vendor assumptions in the investigation planner
- Introduce capability lookup
- Collect evidence through selected adapters
- Add canonical evidence normalization
- Preserve source references and original timestamps

Acceptance:

- Splunk and a declarative mock provider pass an equivalent checkout scenario
- Missing capabilities produce explicit limitations
- Existing report APIs remain backward compatible

## Phase 3.5: Production Connection Authorization

Status: Implemented for in-memory/mock policy and secret resolution.

Implemented:

- Tenant-, adapter-, destination-, method-, path-, and credential-bound policies
- Authorization expiration checks
- Cross-tenant secret resolution prevention
- Secret resolution after authorization
- Redacted audit events
- Redirect rejection
- TLS hostname mismatch validation primitive
- Declarative adapter authorized execution entry point

Remaining:

- Production secret manager implementation
- Verified organization identity integration
- Deployment policy persistence
- Exact-destination live credential injection test
- Controlled live provider contract test

## Phase 4: Budgets and cost controls

Status: Implemented at the deterministic contract level.

Implemented:

- Generic execution budget contract and atomic tenant ledger in bedrock-core
- Reserved, settled, cancelled, and concurrent budget accounting
- Monotonic duration limits and exhaustion reasons
- Unknown provider pricing without a false-zero estimate
- Deterministic model routing based on task, availability, cost, and remaining calls
- Runtime model-call blocking before adapter execution
- Tenant investigation adapter, record, page, byte, and duration budgets
- Duplicate and bounded query planning
- Graceful budget-exhausted status for partial investigations
- Report budget and cost status fields

Remaining:

- Production-wide ledger persistence and cross-process atomicity
- Actual provider billing and cached-token reporting
- Full investigation pipeline integration for every adapter call
- Query provider cost estimates
- Runtime reservation settlement for all model capabilities

Scope:

- Add execution and investigation budgets
- Track model, tool, query, retrieval, and duration usage
- Minimize progressive evidence context
- Implement retries and escalation limits
- Cache capability artifacts and provider-neutral plans

Acceptance:

- Exhausted budgets stop expensive work gracefully
- Reports include partial evidence and budget status
- Tenant totals are attributable and no secrets appear in traces

## Phase 4.6: Mandatory investigation orchestration

Status: Implemented with explicit mock context creation and production context requirement.

Implemented:

- Investigation orchestrator creates or validates a single tenant execution context
- Mock mode may create a local context explicitly for development
- Production mode rejects an omitted execution context
- Adapter and model reservations use the shared context
- Retry attempts consume tool-call reservations
- Partial investigation reports preserve deterministic findings and unknowns
- 100 deterministic tenant-separated simulated investigations are supported

Remaining:

- Wire `OpsApp.scan()`, `investigate()`, `ask()`, and adapter-backed execution to a single orchestrated context in every production entry point
- Reconcile retries by settlement or cancellation after provider usage is known
- Persist investigation IDs and budget summaries in report storage
- Add cross-adapter cumulative response-byte and duration accounting

## Phase 5A: Controlled Offline Adapter Generation

Status: Implemented as a proposal-and-validation-only offline workflow.

Phase 5A.1 contract validation is also implemented: generated configurations execute
against recorded fixtures, canonical evidence is checked, capabilities are promoted
only after successful checks, and approval eligibility is denied for partial or failed
validation. Offline activation and production activation are separate states.

Implemented:

- Deterministic existing/declarative/code-proposal strategy selection
- Declarative HTTP onboarding configuration generation
- Static generated-code rejection for unsafe imports and calls
- Hash-bound proposal lifecycle: proposed, validated, approved, activated
- Mock generation budget accounting
- No-op sandbox result that never executes or starts processes
- Offline synthetic and recorded-fixture tests

Not implemented:

- Live model-assisted generation
- Process sandboxing or OS isolation
- Generated-code execution
- Production adapter promotion
- Live endpoint validation

## Phase 5A.2: Automated Schema Discovery and Templates

Status: Implemented for deterministic offline JSON discovery.

Implemented:

- Flat and nested record collection discovery
- Timestamp, message, severity, service, trace, and source-ID aliases
- Ambiguous timestamp detection
- Missing required-field reporting
- Deterministic integration quality measurements with numerator/denominator
- Sensitive-field redaction
- JSON depth and record-count limits
- Tenant-scoped reusable template registry
- Exact template matching
- Planner integration with discovered mappings

Remaining:

- Provenance and pagination quality calculations are not yet connected to every contract report
- Template compatibility scoring is exact-match only
- LLM-assisted mapping is not implemented
- Live customer samples remain untested

## Phase 5B: Generated adapter sandbox

Scope:

- Generation is attempted only after declarative options fail
- Static validation, contract tests, sandbox execution, and approval promotion
- Restricted network and filesystem permissions
- Narrow credential injection

Acceptance:

- Failed validation prevents activation
- Generated code cannot retrieve unrelated secrets or network destinations
- Production promotion requires explicit approval

## Phase 6: Production security

Scope:

- OIDC verification
- Organization membership
- Tenant database isolation strategy
- Credential manager integration
- Prompt-injection and tool authorization controls
- Audit and approval records

Acceptance:

- Cross-tenant tests pass
- Non-mock routes fail closed without verified identity
- Unauthorized tool and ticket operations are denied

## Phase 7: Real protocol-compatible integrations

Scope:

- Add a minimal set based on verified customer demand
- Prefer OpenTelemetry, Loki/Prometheus, and HTTP protocols over bespoke vendors
- Use recorded fixtures and authorized live contract tests

## Phase 8: Controlled operational pilot

Scope:

- Tenant dashboard
- Live evidence collection
- Human report review
- Draft-only ticket workflow
- Cost and adapter health visibility
- Operational runbooks

Acceptance:

- No unattended external writes
- Every live KPI has a documented calculation
- Unknown and partial findings remain explicit

## Working rules

- Implement in one independently testable increment at a time
- Preserve existing public workflows
- Add focused tests before broad regression runs
- Do not introduce generated code, autonomous writes, or production identity assumptions before required policy gates exist
- Stop and ask for a decision only when the repository cannot safely infer authorization or tenant isolation semantics
