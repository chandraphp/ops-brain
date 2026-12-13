# Onboarding Operations

## Supported onboarding inputs

- Tenant and organization identifiers
- Provider and protocol description
- API endpoint reference
- Authentication secret reference
- API specification or OpenAPI document
- Sample responses
- Field descriptions
- Query-language description
- Existing dashboard exports
- Customer-provided adapter code

All inputs are untrusted.

## Onboarding sequence

1. Validate onboarding schema and tenant context.
2. Reject raw credential values and unusable secret references.
3. Select an existing compatible adapter.
4. If none exists, validate a declarative configuration or propose field mappings.
5. Run contract tests against recorded fixtures.
6. Mark capabilities as declared or verified.
7. Require explicit policy approval for live discovery.
8. Register the adapter only after required validation succeeds.

## Live discovery controls

Live discovery must be disabled by default and requires:

- Read-only credentials
- Endpoint allowlist
- SSRF validation
- Timeouts and data limits
- Audit event
- Tenant authorization

## Promotion

An adapter remains sandboxed until validation and explicit human approval are complete.
