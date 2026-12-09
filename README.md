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
