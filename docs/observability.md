# Observability

ops-brain instruments its own AI pipeline the same way it instruments production services.

## Metrics collected per investigation

| Metric | Stage | Purpose |
|---|---|---|
| `retrieval.latency_ms` | Retriever | Detect slow vector searches |
| `llm.latency_ms` | LLM | Model responsiveness |
| `total_latency_ms` | End-to-end | SLO tracking |
| `tokens_in` / `tokens_out` | LLM | Capacity planning |
| `estimated_cost_usd` | Accounting | Budgeting |
| `citation_count` | Citations | Evidence quality |
| `confidence` | Confidence scorer | Investigation quality distribution |
| `retrieval_hits` | Retriever | Index quality |

## Accessing metrics

```python
from ops_brain.app import OpsApp
import asyncio

async def main():
    async with OpsApp() as app:
        report = app.investigate("What happened?")
        print(app._rca.observability_summary())

asyncio.run(main())
```

## OpenTelemetry export

Install the OTel SDK and set `export_to_otel=True` on `PipelineTracer`
to export metrics to any OTel-compatible backend (Prometheus, Jaeger, Datadog):

```bash
pip install opentelemetry-sdk opentelemetry-exporter-otlp
```

```python
from ops_brain.observability import PipelineTracer
tracer = PipelineTracer(export_to_otel=True)
```
