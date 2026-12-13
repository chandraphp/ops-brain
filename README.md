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

## SRE dashboard

Start the mock API and open `http://127.0.0.1:8000/dashboard`:

```bash
pip install -e ".[api]"
NB_MOCK_MODE=true BEDROCK_PROVIDER=mock \
python3 -m uvicorn ops_brain.api:app --host 127.0.0.1 --port 8000
```

The dashboard includes sample incidents, service health, activity charts,
severity counts, and data-source state. It is demo data only; it does not
represent tenant data or a live production investigation.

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
