# Incident Investigation Operations

## Start conditions

An investigation requires:

- Tenant context
- Time window
- Incident question or trigger
- At least one resolved candidate service or explicit unknown scope
- Available capability plan
- AI and observability budgets

## Evidence collection

Use narrow, service-scoped queries before broad searches. Preserve query, source, timestamp, adapter version, and collection metadata.

## Report rules

A report must distinguish:

- Confirmed findings
- Calculated findings
- Correlations
- Hypotheses
- Missing evidence
- Unknown root cause
- Investigation limitations

A correlation is not a confirmed cause.

## Unknown outcome

Unknown root cause is a valid result. It must include missing evidence and recommended verification actions.

## External actions

Ticket drafts require review. Ticket submission, infrastructure changes, and rollback actions require explicit approval and exact-payload validation.
