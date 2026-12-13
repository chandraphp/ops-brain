# Current-State Architecture

This document distinguishes implemented behavior from documentation-only or unverified claims.

## Repository structure

### bedrock-core

Verified from code and tests:

- Python >=3.10 package at `src/bedrock_core`
- `App`, `Agent`, `Runtime`, `Capability`, `Adapter`, `ExecutionResult`, and `LifecycleApp`
- Mock, Ollama, Anthropic, and OpenAI providers
- Ollama timeout forwarding and native JSON format support
- Connector lifecycle registration and startup/shutdown hooks
- Retriever, Workflow, Stage, EventBus, and observability abstractions
- 43 tests pass in the current workspace

Still missing or partial:

- No generic `ModelRouter`, execution-budget enforcer, tool registry, capability registry, or structured-output validator
- No generic cost budget or data/query budget abstraction
- No policy enforcement component
- Provider pricing is adapter-specific and cannot be assumed to equal billed cost

### ops-brain

Verified from code and tests:

- Python >=3.10 modular package at `app/ops_brain`
- `OpsApp` entry points: `ask`, `investigate`, `scan`, and `evaluate`
- Event normalization, anomaly detection, correlation, RAG retrieval, RCA, and report generation
- Splunk connector with mock and optional SDK paths
- Offline synthetic checkout fixtures and Ollama model support
- Versioned prompt registry and internal RCA skill registry
- In-memory and SQLite tenant report stores
- Mock-only tenant context and fail-closed non-mock tenant routes
- Offline Zammad draft rendering
- Static dashboard with stored reports integrated for recent investigations
- 109 tests pass in the current workspace

Still missing or partial:

- No customer onboarding schema or Integration Factory
- No declarative HTTP adapter
- No capability verification registry
- No canonical `LogEvent`, `MetricSeries`, `TraceSpan`, or evidence contract beyond application-level dictionaries
- No deterministic metric aggregation and baseline service in the investigation pipeline
- No real OIDC verification or organization membership
- No MCP tool authorization or tenant tool registry
- No enforced model, tool, retrieval, or query budgets
- No external ticket submission workflow
- No live dashboard provider calculations

## Verified execution paths

- `OpsApp.scan()` normalizes events, detects anomalies, correlates candidates, indexes evidence, and invokes `RCAAgent`.
- `RCAAgent` retrieves evidence, constructs a timeline, scores retrieved evidence, calls the model, parses JSON, extracts services, and assembles an `IncidentReport`.
- `ZammadAdapter.render()` maps services and severity into an offline draft and rejects unknown severity or routing conflicts.
- `/scan` stores report data in the active tenant report store.
- Non-mock API identity routes fail closed until OIDC identity is configured.

## Known limitations

- Mock mode is unauthenticated and must not be treated as tenant-safe.
- SQLite storage is local persistence, not a production isolation strategy.
- Dashboard source and portfolio KPIs are demonstrative and are not live evidence.
- Ollama 2B and 4B prompts can fall back to unknown output on the full scenario.
- The existing correlation signal may be added to unknowns only when the report has no unknowns.
- A 65% retrieval/evidence score is not root-cause confidence.
