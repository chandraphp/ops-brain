from fastapi.testclient import TestClient
import pytest


def test_api_report_isolated_by_server_tenant_context():
    from ops_brain.api import get_app
    from ops_brain.tenant import InMemoryTenantReportStore

    store = InMemoryTenantReportStore()
    api = get_app(report_store=store)

    def tenant_a():
        from ops_brain.tenant.context import TenantContext
        return TenantContext(tenant_id="tenant-a", subject="user-a")

    def tenant_b():
        from ops_brain.tenant.context import TenantContext
        return TenantContext(tenant_id="tenant-b", subject="user-b")

    api.dependency_overrides[__import__("ops_brain.tenant.context", fromlist=["get_tenant_context"]).get_tenant_context] = tenant_a
    tenant_a_client = TestClient(api)
    created = tenant_a_client.post("/investigate", json={"question": "What happened?"})
    assert created.status_code == 200
    report_id = created.json()["report_id"]

    api.dependency_overrides[__import__("ops_brain.tenant.context", fromlist=["get_tenant_context"]).get_tenant_context] = tenant_b
    tenant_b_client = TestClient(api)
    denied = tenant_b_client.get(f"/incident/{report_id}")
    assert denied.status_code == 404


def test_api_list_is_tenant_scoped():
    from ops_brain.api import get_app
    from ops_brain.tenant import InMemoryTenantReportStore

    store = InMemoryTenantReportStore()
    api = get_app(report_store=store)

    def tenant_a():
        from ops_brain.tenant.context import TenantContext
        return TenantContext(tenant_id="tenant-a", subject="user-a")

    api.dependency_overrides[__import__("ops_brain.tenant.context", fromlist=["get_tenant_context"]).get_tenant_context] = tenant_a
    client = TestClient(api)
    created = client.post("/investigate", json={"question": "What happened?"})
    assert created.status_code == 200

    listed = client.get("/incidents")
    assert listed.status_code == 200
    assert listed.json()["count"] == 1


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/incidents", None),
        ("GET", "/incident/example", None),
        ("POST", "/investigate", {"question": "What happened?"}),
        ("POST", "/scan", {"events": []}),
        ("POST", "/splunk/scan", {}),
    ],
)
def test_non_mock_api_rejects_development_tenant(monkeypatch, method, path, body):
    from ops_brain.api import get_app

    monkeypatch.setenv("NB_MOCK_MODE", "false")
    monkeypatch.setenv("OPS_BRAIN_DEV_TENANT_ID", "tenant-a")
    client = TestClient(get_app())

    response = client.request(method, path, json=body, headers={"X-Tenant-ID": "tenant-b"})

    assert response.status_code == 503
    assert response.json()["detail"] == "OIDC tenant identity is not configured"


def test_non_mock_missing_bearer_ignores_tenant_header(monkeypatch):
    from fastapi.testclient import TestClient
    from ops_brain.api import get_app

    monkeypatch.setenv("NB_MOCK_MODE", "false")
    monkeypatch.setenv("OIDC_ISSUER", "https://issuer.example")
    monkeypatch.setenv("OIDC_AUDIENCE", "ops-brain")
    monkeypatch.setenv("OIDC_JWKS_JSON", '{"keys": []}')

    response = TestClient(get_app()).post(
        "/investigate",
        json={"question": "What happened?"},
        headers={"X-Tenant-ID": "tenant-b"},
    )

    assert response.status_code == 401


def test_mock_tenant_context_uses_server_config(monkeypatch):
    from ops_brain.tenant.context import get_tenant_context

    monkeypatch.setenv("NB_MOCK_MODE", "true")
    monkeypatch.setenv("OPS_BRAIN_DEV_TENANT_ID", "tenant-a")

    assert get_tenant_context().tenant_id == "tenant-a"
