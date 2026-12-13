# Open-Source Observability Integration Assessment

**Date:** 2026-12-13
**Status:** API and source review; local tool integration not yet validated

## Recommendation

Start a local, synthetic-data pilot with Loki for logs and Prometheus for
metrics. Add an OpenTelemetry Collector for ingestion and either Tempo or
Jaeger for traces once log and metric retrieval is reliable. Grafana is an
optional operator interface, not an ops-brain data source. Evaluate OpenSearch
only if full-text search or existing customer deployments justify the added
operational cost. Keep Splunk as a separate existing provider.

All integrations belong in ops-brain; bedrock-core stays provider-neutral.
MCP is an optional application-level transport, not a prerequisite for the
first connector or a replacement for authorization.

## Evidence And Limitations

- Official API documentation was reviewed on 2026-12-13; no new backend was
  installed or started. Docker's local daemon was unavailable during review.
- A previous local Splunk integration returned 100 rows; that does not verify
  other providers, complete pagination, access isolation, or this session's
  service availability.
- The dashboard currently displays synthetic sample data. Its labels and
  counts are not evidence of live provider health or real incident reports.
- Test the chosen version, image architecture, license and resource use for
  each deployment; an API review is not an operational certification.

## Candidate Matrix

| Tool | Role and integration surface | Assessment and caveat |
|---|---|---|
| [Grafana Loki](https://grafana.com/docs/loki/latest/reference/loki-http-api/) | Log storage and LogQL range query: `/loki/api/v1/query_range` | First log pilot. Preserve timestamps, labels and source references; guard query range, size and tenant identity. |
| [Prometheus](https://prometheus.io/docs/prometheus/latest/querying/api/) | Metrics collection and PromQL range query: `/api/v1/query_range` | First metrics pilot. Preserve time series, units, warnings and limits. Do not treat labels alone as tenant authorization. |
| [OpenTelemetry Collector](https://opentelemetry.io/docs/collector/) | Receive, process and export logs, metrics and traces | Pilot ingestion component; it is not a query backend. Review component maturity, redaction, buffering and retry per selected distribution. |
| [Grafana Tempo](https://grafana.com/docs/tempo/latest/api_docs/) | Trace storage, trace-by-ID and search | Preferred trace pilot with the Loki/Grafana stack. Test sampling, partial traces and non-deterministic search ordering. |
| [Jaeger](https://www.jaegertracing.io/docs/latest/apis/) | Alternative trace backend with OTLP ingestion and versioned query API | Compare with Tempo rather than deploying both by default. Use documented v3 APIs, not the internal UI API. |
| [Fluent Bit](https://docs.fluentbit.io/manual/about/what-is-fluent-bit) | Log/telemetry collection and forwarding | Alternative edge collector, not searchable storage. Add only when its collection or deployment features are needed. |
| [OpenSearch](https://docs.opensearch.org/latest/api-reference/search-apis/search/) | Indexed log search and aggregations | Evaluate for full-text search or customer compatibility. Respect shard failures, `timed_out` and partial-result flags; apply index-level authorization. |

## Integration And Security Gate

The current local tenant resolver accepts a development tenant setting in mock
mode only; the API is not protected by verified OIDC and organization
membership. Non-mock report and Splunk API routes fail closed. The
SQLite report store is a local development mechanism, not a production
security boundary. Do not expose customer telemetry or enable multi-tenant
deployment until authenticated identity, least privilege and tenant-scoped
storage and queries have independent negative tests.

Loki's `X-Scope-OrgID` selects a tenant; it is not user authentication.
Use an authenticated, authorized gateway that strips incoming tenant headers
and injects exactly one verified tenant scope. Disable cross-tenant querying
for this pilot. Never use a client-supplied tenant ID as proof of membership.
See [Loki authentication](https://grafana.com/docs/loki/latest/operations/authentication/)
and [multi-tenancy](https://grafana.com/docs/loki/latest/operations/multi-tenancy/).
Equivalent authorization, TLS, endpoint allowlisting and SSRF controls are
required for every provider and for any customer-hosted MCP server.

The existing Splunk `build_search()` accepts a supplied `index=` and the
configured timeout is not applied in `search()`; its SDK results reader also
does not explicitly paginate. Do not describe this path as enforced tenant
isolation, a guaranteed timeout, or complete result retrieval. Add regression
tests and fix it before exposing provider access to untrusted clients.

## Phased Implementation

1. **Safety baseline:** resolve Phase 0 identity, roles, data-handling and
   retention decisions; fail closed outside explicit local development. Repair
   Splunk query scope, bounded execution, error sanitization and pagination.
2. **Synthetic local stack:** pin compatible images; use loopback-only ports,
   two synthetic tenant identities and no customer data. Run Loki, Prometheus
   and a collector; add Tempo or Jaeger in a separate trace profile.
3. **Application-owned connectors:** introduce read-only, server-controlled
   log and metric query templates with bounded time, result size and timeout.
   Normalize evidence with source, service, observed time and completeness.
   Handle provider warnings, missing data and partial failures explicitly.
4. **RCA and dashboard:** correlate synthetic evidence by service/time and,
   where present, trace ID. Link conclusions to evidence; show unavailable
   sources and unknowns. Keep demo panels labeled as synthetic until replaced
   by authorized data.
5. **Resilience and trace pilot:** simulate one unavailable source, recover it,
   and verify other results survive. Add trace retrieval and compare Tempo with
   Jaeger. Record concrete runtime gaps before promoting bedrock-core APIs.
6. **Production gate:** approved tenant isolation design, managed credentials,
   audit, quotas, retention/deletion, backup/restore, authenticated tenant
   query enforcement, security review and reproducible cross-tenant tests.

## Pilot Acceptance Checks

- Ingest known synthetic log and metric samples; retrieve them through the
  connector and compare timestamps, labels, units and source IDs to the input.
- Test no results, bad credentials, unauthorized tenant, malformed response,
  rate limit, timeout, provider unavailable and partial responses.
- Verify tenant A cannot query tenant B, including spoofed tenant headers,
  provider requests, cache, evidence, replay and report reads.
- Stop one optional backend and confirm healthy sources appear with an explicit
  unavailable source and unknowns. No false claim of complete evidence.
- Record selected versions, configuration, commands, number of samples,
  elapsed ingestion-to-query times and results. Set numerical latency and
  reliability targets with the pilot owner before calling a gate passed.
- Restart the local stack and test expected persistence without deleting or
  resetting existing user volumes.

## Runtime Findings

An earlier bedrock-core runtime probe with two stages returned one stage result
after the first failed; it also showed an exception marker in exported
attributes and a string workflow error. Generated failure events and the export
helper have since been changed to omit exception messages, with regression
tests. Result errors and caller-supplied event data can still contain sensitive
text. The P0 and P1 runtime verification sequence is documented in bedrock-core's
`docs/p1-async-tool-runtime-plan.md`. It does not establish a need for a new
public MCP API.