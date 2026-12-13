# Adapter Validation

## Required validation stages

1. Schema validation
2. Secret-reference validation
3. Endpoint safety validation
4. Authentication contract test
5. Query construction test
6. Pagination and time-range test
7. Canonical normalization test
8. Timeout and retry test
9. Cross-tenant denial test
10. Sandbox execution for generated code

## Sample fixtures

Use recorded fixtures that contain:

- Normal events
- Empty results
- Malformed records
- Missing fields
- Mixed units
- Pagination
- Trace IDs
- Duplicate records
- Timestamp variants
- Rate-limit responses
- Oversized responses

Unknown source fields must remain unknown or preserved as source metadata. They must not be silently dropped or guessed.

## Offline generated adapter rule

Generated adapters remain offline proposals until static validation, contract
validation, hash-bound approval, and an explicit promotion environment are complete.
The current sandbox never launches a process and never executes generated code.
A proposed adapter cannot be activated merely because generated text exists.

## Promotion rule

Activation requires all applicable contract tests to pass. Live execution cannot promote an adapter based on mock or generated output alone.
