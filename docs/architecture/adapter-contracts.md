# Adapter Contracts

## Adapter selection

An adapter request resolves by:

1. Tenant scope
2. Canonical capability
3. Protocol compatibility
4. Authentication compatibility
5. API version
6. Verified capability set
7. Schema mapping version

The registry must not reuse a tenant-specific credential or configuration in another tenant.

## Canonical capabilities

Capabilities are typed and tri-state:

- `verified`: evidence from a passing contract or live authorization test
- `declared`: supplied by configuration or documentation but not tested
- `unknown`: not present or not verifiable

Minimum capability names:

- `log.search`
- `log.time_filter`
- `log.structured_filter`
- `log.aggregation`
- `log.pagination`
- `metric.query`
- `metric.time_filter`
- `metric.dimensions`
- `trace.lookup`
- `trace.service_filter`
- `service.discovery`
- `health.check`
- `ticket.read`
- `ticket.draft`
- `ticket.submit`

## Canonical records

### LogEvent

- `tenant_id`
- `source_id`
- `adapter_version`
- `source_record_id`
- `observed_at`
- `collected_at`
- `service`
- `severity`
- `message`
- `trace_id`
- `source_metadata`
- `content_hash`
- `query_reference`

### MetricSeries

- `tenant_id`
- `source_id`
- `adapter_version`
- `metric_name`
- `metric_type`: counter, gauge, histogram, summary, distribution, or unknown
- `unit`
- `labels`
- `points`
- `observed_range`
- `query_reference`
- `content_hash`

### TraceSpan

- `tenant_id`
- `trace_id`
- `span_id`
- `parent_span_id`
- `service`
- `operation`
- `started_at`
- `duration`
- `status`
- `attributes`
- `source_reference`

## Declarative HTTP contract

A declarative adapter may define:

- Approved endpoint reference
- HTTP method
- Safe parameter binding
- Response record path
- Timestamp, message, severity, service, trace, and metric field mappings
- Maximum records, response bytes, timeout, and retries
- Pagination strategy
- Authentication secret reference

No raw secret value may exist in the declaration. No customer string may be concatenated into a query or URL path.

## Contract test suite

Every adapter must pass:

- Authentication handling
- Time-range filtering
- Structured filtering
- Pagination
- Response normalization
- Timestamp conversion
- Unit preservation
- Timeout and retry behavior
- Rate limiting
- Empty and malformed response behavior
- Source reference and content hash generation
- Cross-tenant configuration denial
