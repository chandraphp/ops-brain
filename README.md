# ops-brain

> Production SRE AI application built on [bedrock-core](https://github.com/chandraphp/bedrock-core).

[![CI](https://github.com/chandraphp/ops-brain/actions/workflows/ci.yml/badge.svg)](https://github.com/chandraphp/ops-brain/actions)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10+-blue)](pyproject.toml)
[![Status](https://img.shields.io/badge/status-alpha-orange)](CHANGELOG.md)

ops-brain is a reference SRE application that demonstrates how bedrock-core's
public API can support real operational workloads — Splunk log ingestion,
AI-assisted root cause analysis, anomaly detection, and incident correlation.

It is intentionally domain-specific. Everything generic (LLM abstraction,
lifecycle management, configuration, connectors SDK) stays in bedrock-core.
Everything SRE-specific lives here.

---

## Quick Start (no Splunk, no API key)

```bash
git clone https://github.com/chandraphp/ops-brain.git
cd ops-brain
pip install -e ".[dev]"
ops-brain "What errors occurred in the last hour?"
```

Runs entirely in mock mode by default — synthetic Splunk events, mock LLM
response, no external dependencies.

## Architecture and implementation plans

The repository's architecture baseline and planned evolution are documented in:

- [Architecture documentation index](docs/architecture/README.md)
- [Phase 0 implementation plan](PHASE-0-IMPLEMENTATION-PLAN.md)
- [Current-state audit](docs/architecture/current-state.md)
- [Gap analysis](docs/architecture/gap-analysis.md)
- [Target architecture](docs/architecture/target-state.md)
- [Implementation phases](docs/architecture/implementation-plan.md)

The plan separates generic execution in bedrock-core from customer integration
and evidence investigation in ops-brain. It begins with capability contracts and
mock adapters, then declarative HTTP adapters, investigation integration,
budgets, generated-code sandboxing, security foundations, and real integrations.

## Phase 1 capability registry

`OpsApp.integration_registry` provides a tenant-scoped, deterministic adapter
registry. It supports log, metric, trace, service, health, and ticket capability
names. Registration and capability matching do not invoke an LLM. The
`MockLogAdapter` demonstrates an adapter contract without network access:

```python
from ops_brain.integration import AdapterRegistry, Capability, MockLogAdapter, VerificationState

registry = AdapterRegistry()
registry.register("tenant-a", "logs-a", MockLogAdapter(), {
    Capability.LOG_SEARCH: VerificationState.VERIFIED,
})
registry.validate("tenant-a", "logs-a", "mock-contract")
registry.activate("tenant-a", "logs-a")
match = registry.resolve("tenant-a", Capability.LOG_SEARCH)
unsupported = registry.resolve("tenant-a", Capability.TRACE_LOOKUP)
```

Adapter lookup is tenant-scoped. Active adapters are selected deterministically
by adapter ID. Declared capabilities are not selected unless explicitly included.

## Phase 2 declarative adapters

A customer-specific HTTP log source can be onboarded through configuration:

```python
from ops_brain.integration import AdapterRegistry, IntegrationFactory

registry = AdapterRegistry()
factory = IntegrationFactory(registry)
registration, adapter = factory.onboard({
    "tenant_id": "tenant-a",
    "adapter_id": "provider-a-logs",
    "base_url": "https://logs.provider-a.example",
    "allowed_hosts": ["logs.provider-a.example"],
    "auth_secret_ref": "tenant-a/provider-a/token",
    "search_path": "/v1/logs/search",
    "records_path": "events",
    "mapping": {
        "timestamp": "event_time",
        "message": "message",
        "severity": "level",
        "service": "app",
        "trace_id": "trace_id",
        "source_record_id": "id",
    },
})
```

The adapter requires recorded fixtures or a mock transport for verification.
It does not generate Python, invoke an LLM, or permit live external writes.
Source fields missing from a response remain unknown. HTTPS, endpoint allowlists,
private-address rejection, response limits, retries, and tenant-scoped secret
references are enforced.

## Connection authorization

Credential-bearing declarative HTTP execution uses `AuthorizationGate` before
secret resolution. Policies bind tenant, adapter, destination, method, path,
credential reference, and expiration. Denials are audited without secret values.
The in-memory resolver is for tests and mock mode only.

## Offline checkout scenarios

```bash
python3 examples/offline_checkout.py
python3 examples/offline_checkout.py --incomplete
```

The first scenario has 30 minutes of synthetic baseline activity, a deployment,
checkout latency and payment errors linked by sample trace IDs. The second
omits deployment and payment events. Both use a fresh, mock-only application
without starting a connector. Output includes source-referenced reports and,
when routing is possible, an offline Zammad draft. The mock model returns a
placeholder, not an RCA: the root cause remains unknown. The sample does not
establish that the deployment caused the errors. Draft priorities are example
mappings, not validated operational severity.

To submit either synthetic scenario to the locally running mock API:

```bash
python3 examples/offline_checkout.py --events-only | \
  curl -sS -X POST http://127.0.0.1:8000/scan \
    -H 'Content-Type: application/json' --data-binary @-
```

Add `--incomplete` to emit the incomplete scenario. The API's mock connector
also indexes its own synthetic events at startup, and its in-memory retriever
is shared across scans; the standalone example uses a fresh retriever instead.

### Use local Ollama for the offline scenario

```bash
BEDROCK_PROVIDER=ollama \
BEDROCK_MODEL=qwen3.5:2b \
BEDROCK_TIMEOUT=300 \
python3 examples/offline_checkout.py
```

Ollama must already be running locally. This scenario is synthetic and does not
prove the deployment caused the incident. Ollama can produce a root-cause
hypothesis, but unknown severity or missing evidence must remain in review and
must not create a Zammad draft.

## SRE dashboard

Start the mock API and open `http://127.0.0.1:8000/dashboard`:

```bash
pip install -e ".[api]"
NB_MOCK_MODE=true BEDROCK_PROVIDER=mock \
python3 -m uvicorn ops_brain.api:app --host 127.0.0.1 --port 8000
```

The dashboard's recent investigations table displays stored reports from the
local tenant context, including reports submitted through `/scan`. Service
health, activity charts, severity counts, and data-source state are fixed
sample data; they do not represent live provider health or real incidents.
The incident links open the corresponding stored report as JSON.

The API's local tenant identity is for mock mode only and does not authenticate
users. In non-mock mode, incident and Splunk API routes return 503 until
verified OIDC identity and organization membership are implemented. Do not
expose the mock API or its data to untrusted users.

## Local report storage

For local mock-mode testing, set `OPS_BRAIN_DEV_TENANT_ID` to select the
server's fixed development tenant and `OPS_BRAIN_REPORT_DB` to a SQLite file
path. Without a database path, reports are kept in process memory and are
lost on restart. SQLite persistence is intended for local development; it
does not provide production tenant isolation or user authentication.

## Zammad ticket drafts

`ZammadAdapter` creates an offline draft from an `IncidentReport` using
explicit service-to-group and severity-to-priority mappings and a configured
customer. It selects the highest affected-service severity and rejects missing
or conflicting groups and unknown severity. It does not call Zammad or create
tickets; the draft and its title can contain sensitive incident information.
Ticket submission, credential handling, approval, deduplication, and tenant
authorization remain to be implemented and validated.

A separate local Zammad pilot was started on `127.0.0.1:18080` using the
official Compose stack without Elasticsearch. Its initial web page loaded and
unauthenticated ticket API reads and writes returned 403; a manually created
sample ticket was reported. Authenticated API creation, automatic routing,
priority mapping, and tenant isolation have not yet been verified. This is a
local synthetic-data pilot, not a production deployment.

## Use a local LLM (Ollama)

```bash
ollama pull qwen2.5:9b
export BEDROCK_PROVIDER=ollama
export BEDROCK_MODEL=qwen2.5:9b
ops-brain "What caused the spike in error rate at 14:32?"
```

## Use a real Splunk instance

```bash
pip install -e ".[splunk]"
export NB_MOCK_MODE=false
export SPLUNK_HOST=your-splunk-host
export SPLUNK_USERNAME=admin
export SPLUNK_PASSWORD=...
ops-brain "Summarise the last hour of errors"
```

---

## Architecture

```
ops-brain
    OpsApp
        SplunkConnector  ←  domain logic (SRE-specific)
        LifecycleApp     ←  bedrock-core (framework)
            Agent
                ChatCapability
                    MockProvider | OllamaProvider | AnthropicProvider
```

All AI infrastructure flows through bedrock-core's public API.
ops-brain never imports bedrock-core internals — this is enforced by
the `test_bedrock_core_is_the_only_ai_dependency` test and the
cross-repo CI gate in bedrock-core.

---

## Framework gaps

Every missing bedrock-core capability is logged in
[docs/framework-gap-log.md](docs/framework-gap-log.md) before any workaround
is implemented. Gaps drive bedrock-core's sprint priorities.

### Current open gaps

| Gap | Description | Target |
|---|---|---|
| GAP-003 | No `PromptRegistry` — prompts are inline strings | bedrock-core v0.3 |
| GAP-004 | No `Retriever` abstraction — naive full-context injection | bedrock-core v0.4 |

---

## Known limitations (v0.1.0-alpha)

- **No RAG yet** — logs are injected into the prompt directly; token limits
  will apply at scale. GAP-004 tracks this.
- **No prompt versioning** — prompts are inline strings. GAP-003 tracks this.
- **Single connector** — only Splunk is implemented. Dynatrace, Jira, Teams,
  and Slack are planned for later sprints.
- **Mock LLM by default** — responses are deterministic placeholders.
  Swap provider via `BEDROCK_PROVIDER` env var.

---

## Roadmap

Tenant-isolated Loki planning is tracked in
[docs/tenant-mvp-phase-zero.md](docs/tenant-mvp-phase-zero.md). It requires
phase-0 product and security decisions before implementation.

The target for tenant tools and evidence-driven RCA is documented in
[MCP and Multi-Tool RCA Goals](docs/mcp-and-multi-tool-goals.md).

| Sprint | Focus |
|---|---|
| ✅ 1 | Bootstrap: Splunk connector, lifecycle, bedrock-core integration |
| ⏳ 2 | RAG over logs and runbooks (requires bedrock-core Retriever) |
| ⏳ 3 | LLM-powered Root Cause Analysis |
| ⏳ 4 | Anomaly detection and incident correlation |
| ⏳ 5 | ChatOps: Jira, Microsoft Teams, Slack |
| ⏳ 6 | Evaluation and production hardening |

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

**Rule:** if a capability is missing from bedrock-core, log it in
[docs/framework-gap-log.md](docs/framework-gap-log.md) and open an issue
on bedrock-core before implementing a workaround here.

---

## License

Apache-2.0
