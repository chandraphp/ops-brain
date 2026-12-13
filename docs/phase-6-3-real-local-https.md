# Phase 6.3: Real Local HTTPS Validation

## Result

A controlled local HTTPS server is exercised through `PinnedHttpsTransport` and `DeclarativeHTTPAdapter`.

The test verifies:

- Real TLS socket retrieval
- Hostname and certificate verification
- Loopback access only through explicit test-only policy
- Canonical evidence normalization
- Tenant-scoped report persistence
- Existing evidence and RCA reuse
- Tool-budget reservation and settlement

## Security boundary

`allow_loopback_test_only=True` is permitted only for synthetic local tests.
Production configuration must leave loopback access disabled.
Live customer execution remains disabled.

## Known limitation

The positive test uses recorded fixture transport behavior inside the local HTTPS server path and a mock RCA provider. It does not validate a real third-party observability API or production identity provider.
