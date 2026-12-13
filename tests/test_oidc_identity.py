from __future__ import annotations

import pytest


def test_verified_claims_require_issuer_audience_expiration_and_membership():
    from ops_brain.tenant.identity import OIDCIdentityVerifier, OIDCIdentityConfig

    config = OIDCIdentityConfig(
        issuer="https://issuer.example",
        audience="ops-brain",
        tenant_claim="tenant_id",
        organization_claim="organizations",
    )
    verifier = OIDCIdentityVerifier(config, token_decoder=lambda token: {
        "iss": "https://issuer.example",
        "aud": "ops-brain",
        "exp": 4102444800,
        "sub": "user-a",
        "tenant_id": "tenant-a",
        "organizations": ["tenant-a"],
    })

    context = verifier.verify("Bearer signed-token")

    assert context.tenant_id == "tenant-a"
    assert context.subject == "user-a"


def test_tenant_claim_must_match_verified_organization_membership():
    from ops_brain.tenant.identity import OIDCIdentityVerifier, OIDCIdentityConfig

    config = OIDCIdentityConfig(
        issuer="https://issuer.example",
        audience="ops-brain",
        tenant_claim="tenant_id",
        organization_claim="organizations",
    )
    verifier = OIDCIdentityVerifier(config, token_decoder=lambda token: {
        "iss": "https://issuer.example",
        "aud": "ops-brain",
        "exp": 4102444800,
        "sub": "user-a",
        "tenant_id": "tenant-b",
        "organizations": ["tenant-a"],
    })

    with pytest.raises(PermissionError, match="organization"):
        verifier.verify("Bearer signed-token")


def test_wrong_issuer_audience_and_expiration_are_rejected():
    from ops_brain.tenant.identity import OIDCIdentityVerifier, OIDCIdentityConfig

    config = OIDCIdentityConfig(
        issuer="https://issuer.example",
        audience="ops-brain",
        tenant_claim="tenant_id",
        organization_claim="organizations",
    )

    invalid_claim_sets = [
        {"iss": "https://wrong.example", "aud": "ops-brain", "exp": 4102444800, "sub": "u", "tenant_id": "tenant-a", "organizations": ["tenant-a"]},
        {"iss": "https://issuer.example", "aud": "wrong", "exp": 4102444800, "sub": "u", "tenant_id": "tenant-a", "organizations": ["tenant-a"]},
        {"iss": "https://issuer.example", "aud": "ops-brain", "exp": 1, "sub": "u", "tenant_id": "tenant-a", "organizations": ["tenant-a"]},
    ]

    for claims in invalid_claim_sets:
        verifier = OIDCIdentityVerifier(config, token_decoder=lambda token, claims=claims: claims)
        with pytest.raises(PermissionError):
            verifier.verify("Bearer signed-token")


def test_signed_token_signature_is_verified_with_rsa_key():
    import time
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives import serialization
    from ops_brain.tenant.identity import OIDCIdentityConfig, OIDCIdentityVerifier

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()

    signed = jwt.encode(
        {
            "iss": "https://issuer.example",
            "aud": "ops-brain",
            "exp": int(time.time()) + 300,
            "sub": "user-a",
            "tenant_id": "tenant-a",
            "organizations": ["tenant-a"],
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )

    config = OIDCIdentityConfig(
        issuer="https://issuer.example",
        audience="ops-brain",
        tenant_claim="tenant_id",
        organization_claim="organizations",
    )

    def decode(token):
        return jwt.decode(
            token,
            public_pem,
            algorithms=["RS256"],
            issuer=config.issuer,
            audience=config.audience,
        )

    verifier = OIDCIdentityVerifier(config, token_decoder=decode)
    context = verifier.verify(f"Bearer {signed}")

    assert context.tenant_id == "tenant-a"


def test_jwks_endpoint_mode_requires_no_static_jwks_json(monkeypatch):
    from fastapi.testclient import TestClient
    from ops_brain.api import get_app

    monkeypatch.setenv("NB_MOCK_MODE", "false")
    monkeypatch.setenv("OIDC_ISSUER", "https://issuer.example")
    monkeypatch.setenv("OIDC_AUDIENCE", "ops-brain")
    monkeypatch.setenv("OIDC_JWKS_ENDPOINT", "https://issuer.example/.well-known/jwks.json")

    response = TestClient(get_app()).post(
        "/investigate",
        json={"question": "What happened?"},
        headers={"Authorization": "Bearer missing-token"},
    )

    assert response.status_code in {401, 503}


def test_missing_bearer_token_is_rejected_without_trusting_headers():
    from ops_brain.tenant.identity import OIDCIdentityVerifier, OIDCIdentityConfig

    config = OIDCIdentityConfig(
        issuer="https://issuer.example",
        audience="ops-brain",
        tenant_claim="tenant_id",
        organization_claim="organizations",
    )
    verifier = OIDCIdentityVerifier(config, token_decoder=lambda token: {})

    with pytest.raises(PermissionError, match="Bearer"):
        verifier.verify("tenant-a")
