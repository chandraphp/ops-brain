# P0 Release-Gate Verification

## Status

Production live integration is not approved.

## Verified controls

### Startup retrieval

- `OpsApp.startup()` no longer retrieves and indexes Splunk events.
- Regression: `tests/test_p0_readiness.py::test_startup_does_not_retrieve_external_events_without_context`
- Status: Passed

### API execution context

- `/investigate`, `/scan`, and `/splunk/scan` create tenant-scoped `ExecutionContext` values.
- File: `app/ops_brain/api/routes.py`
- Regression: P0 route and tenant API tests
- Status: Passed for mock context propagation

### Direct adapter execution

- Non-mock declarative execution is disabled. Mock-mode direct execution is
  restricted to in-memory fixture transport or explicitly enabled pinned
  loopback-only HTTPS with an execution context.
- Fixture-only direct execution does not pass through the registry approval
  boundary; it is intended for offline validation and onboarding only.
- Files: `app/ops_brain/integration/http_adapter.py`, `approval_store.py`
- Status: Verified for the tested offline and loopback paths; production is disabled.

### Failed and retry accounting

- Budget ledger has `fail()` and preserves unknown cost.
- Retry helper fails or settles each reservation attempt.
- Files: `bedrock-core/src/bedrock_core/budget.py`, `app/ops_brain/investigation/retry.py`
- Status: Implemented and covered by mock tests; real-provider usage is not verified.

### Tenant report isolation

- SQLite and in-memory stores use tenant ID keys.
- Cross-tenant report tests pass.
- File: `app/ops_brain/tenant/store.py`
- Status: Implemented for local storage; production database isolation is not verified.

### Approval persistence

- Supported registry activation is limited to declarative HTTP configurations
  and in-memory fixture transports. Canonical JSON includes the tenant, adapter,
  configuration, and adapter version; its SHA-256 digest is computed by the
  platform. SQLite stores immutable artifact versions and validator-generated
  contract evidence, including timestamp, status, capabilities and validator
  version. The legacy hash and validation boolean arguments are not used as
  authorization evidence.
- Activation checks the computed artifact, persisted validation, approval,
  tenant, adapter, environment, version, capabilities, expiration, and status.
  Execution rechecks SQLite without a cached authorization, verifies the same
  canonical artifact and approval metadata, and executes a configuration and
  fixture snapshot. Revoked, expired, changed, or missing approvals disable the
  registration. Approval and validation history are retained in SQLite tables
  protected against ordinary updates and deletes by triggers.
- Activation is restricted to `NB_MOCK_MODE=true` and `environment=offline`.
  Production activation is disabled, including when a production approval exists.
- SQLite takes a write transaction before reading and consuming the approval;
  the in-memory registry transition occurs within that transaction. The
  registry restores its previous state if the transition or commit raises.
  Same-registry and separate-store concurrency tests allow only one winner.
- This is a local process/SQLite mechanism, not distributed atomicity. A crash
  discards the in-memory registry; the persistent approval may require recovery.
  Revocation prevents admissions after the next authorization read; an operation
  admitted before revocation may finish. Production in-flight cancellation has
  not been designed or verified.
- The three previous expected-failure tests now pass on the supported offline
  path. Fixture validation does not establish fixture provenance, production
  provider behavior, or independent approver identity. SQLite trigger history
  is not tamper-proof against database administrators. Arbitrary Python
  connectors are not eligible for this approval path.
- P0 production release remains open. Offline approval must not be treated as
  production authorization.

## Security release gates

| Gate | Status |
|---|---|
| Verified tenant identity | Partially verified |
| Exact destination authorization | Partially verified |
| Secret resolution | Mock/environment implementation only |
| Pinned HTTPS transport | Controlled tests passed |
| Adapter approval activation | Offline fixture checks passed; production disabled |
| Cross-tenant report access | Passed |
| Cross-tenant credential access | Passed |
| Cross-tenant approval access | Passed |
| Budget exhaustion | Passed mock tests |
| Retry accounting | Passed mock tests |
| Real provider failed usage | Not tested |
| Distributed budget enforcement | Not implemented |
| Production secret management | Not implemented |

## Test evidence

Final verification on 2026-12-13:

- Ops-brain: `python3 -m pytest -q -p no:cacheprovider`: 266 passed,
  1 Starlette deprecation warning; no expected failures.
- Approval regression file: 38 passed. Coverage includes artifact and validation
  tampering, tenant isolation, expiry, revocation after and during activation,
  concurrent activation, immutable version and audit records, direct live-call
  blocking, and rollback before and after the registry transition.
- Bedrock-core: `python3 -m pytest -q -p no:cacheprovider`: 56 passed.
- Ops-brain `python3 -m ruff check .`: failed, 37 findings outside the
  touched approval and regression files. Ruff on the touched files passed.
- Ops-brain `python3 -m mypy app`: failed, 9 errors in
  `observability/tracer.py` and `investigation/rca.py`. Mypy on the six
  touched application modules passed.
- Bedrock-core `python3 -m ruff check .` and `python3 -m mypy src`: passed.
- `git diff --check`: passed in both repositories. This checks tracked diffs;
  many ops-brain files, including the approval files and this report, are
  currently untracked and are not covered by that command.

## Controlled-pilot gate conclusion

The startup, API context, failed usage, retry, tenant report, and local approval persistence boundaries have executable tests.

The controlled pilot remains blocked by production authorization, trusted
fixture provenance, and real-provider usage reconciliation.

## Production gate conclusion

Production live integration is not approved.

Remaining production blockers:

1. Production adapter activation, authenticated approval and validation provenance, and a production in-flight revocation policy.
2. Real provider authorization and credential management.
3. Real adapter-call and provider-cost usage reconciliation.
4. Durable distributed budget ledger.
5. Production tenant and secret isolation.
6. Verified production OIDC/JWKS deployment.
