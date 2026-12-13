# Security Runbook

## Identity failure

Fail closed in non-mock mode. Never accept a tenant ID from a body or header as identity proof.

## Credential incident

1. Stop the affected tenant's adapter execution.
2. Revoke or rotate the credential through the secret manager.
3. Review prompt, log, trace, and report exports for leakage.
4. Reissue the adapter only after verification.

## SSRF suspicion

1. Deny live discovery.
2. Preserve the request metadata and redacted configuration.
3. Review the resolved DNS and IP targets.
4. Update endpoint policy and test suites.

## Cross-tenant access attempt

1. Reject at the authorization boundary.
2. Emit an audit record with subject and requested resource metadata.
3. Do not return existence, evidence, or tenant information.
4. Investigate authorization configuration before re-enabling access.

## Unauthorized ticket submission attempt

1. Block the external write.
2. Preserve the exact proposed payload.
3. Require a fresh approval for any changed payload.
4. Audit requester, reviewer, tenant, and denial reason.
