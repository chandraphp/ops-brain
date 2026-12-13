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
