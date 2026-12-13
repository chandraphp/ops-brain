from fastapi.testclient import TestClient


def test_dashboard_page_is_available():
    from ops_brain.api import get_app

    response = TestClient(get_app()).get("/dashboard")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "ops-brain" in response.text.lower()


def test_dashboard_summary_api_returns_mock_metrics():
    from ops_brain.api import get_app

    response = TestClient(get_app()).get("/api/dashboard/summary")
    assert response.status_code == 200

    data = response.json()
    assert data["open_incidents"] >= 1
    assert data["mttr_minutes"] > 0
    assert data["services_monitored"] >= 1
    assert len(data["severity_counts"]) == 4


def test_dashboard_incidents_api_returns_reports():
    from ops_brain.api import get_app

    response = TestClient(get_app()).get("/api/dashboard/incidents")
    assert response.status_code == 200

    data = response.json()
    assert data["count"] >= 4
    assert all("status" in incident for incident in data["incidents"])
    assert all("severity" in incident for incident in data["incidents"])


def test_dashboard_activity_api_returns_timeline():
    from ops_brain.api import get_app

    response = TestClient(get_app()).get("/api/dashboard/activity")
    assert response.status_code == 200

    data = response.json()
    assert len(data["labels"]) == 24
    assert len(data["error_rate"]) == 24
    assert len(data["latency_ms"]) == 24


def test_sample_scan_is_available_as_a_stored_report(monkeypatch):
    from ops_brain.api import get_app
    from ops_brain.evaluation.corpus import checkout_sample_events
    from ops_brain.tenant import InMemoryTenantReportStore

    monkeypatch.setenv("NB_MOCK_MODE", "true")
    monkeypatch.setenv("BEDROCK_PROVIDER", "mock")
    client = TestClient(get_app(report_store=InMemoryTenantReportStore()))
    response = client.post("/scan", json={"events": checkout_sample_events(), "source": "sample"})
    assert response.status_code == 200
    reports = response.json()["reports"]
    assert reports
    assert any(evidence["source"].startswith("sample:")
               for report in reports for evidence in report["supporting_evidence"])
    listing = client.get("/incidents").json()["incidents"]
    assert reports[0]["report_id"] in listing
    stored = client.get(f"/incident/{reports[0]['report_id']}")
    assert stored.status_code == 200
    assert stored.json()["root_cause"].startswith("Unknown:")
