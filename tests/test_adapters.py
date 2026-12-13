"""Sprint 5 — Output adapter tests. All offline, no webhooks, no Jira."""

import json, os
import pytest

os.environ.setdefault("NB_MOCK_MODE", "true")
os.environ.setdefault("BEDROCK_PROVIDER", "mock")

from ops_brain.investigation import Confidence, Evidence, IncidentReport, Recommendation, ServiceImpact, Severity, TimelineEvent


def _report() -> IncidentReport:
    return IncidentReport(
        incident_summary="Checkout service experienced a timeout spike at 14:32",
        root_cause="Payment service connection refused due to certificate expiry",
        confidence=Confidence(0.82),
        timeline=[
            TimelineEvent("2026-06-23T14:31:00Z", "web-prod-01", "Normal traffic", "INFO"),
            TimelineEvent("2026-06-23T14:32:01Z", "web-prod-01", "Checkout timeout", "ERROR"),
        ],
        affected_services=[ServiceImpact("checkout-service", "Timeouts", Severity.HIGH)],
        supporting_evidence=[Evidence("Checkout timeout at 14:32", "splunk:main:web-01", 0.91)],
        recommended_actions=[
            Recommendation("Verify payment service TLS cert", "Certificate may be expired", 1,
                           evidence_refs=["splunk:main:web-01"])
        ],
        unknowns=["Root cause of certificate failure unknown"],
        query="What caused the checkout errors?",
    )


# ── JSON ─────────────────────────────────────────────────────────────────────

def test_json_adapter_produces_valid_json():
    from ops_brain.adapters import JsonAdapter
    output = JsonAdapter().render(_report())
    data = json.loads(output)
    assert data["incident_summary"]
    assert "confidence" in data


# ── Markdown ─────────────────────────────────────────────────────────────────

def test_markdown_adapter_includes_all_sections():
    from ops_brain.adapters import MarkdownAdapter
    md = MarkdownAdapter().render(_report())
    for section in ["Summary", "Root Cause", "Timeline", "Affected Services",
                    "Supporting Evidence", "Recommended Actions", "Unknowns"]:
        assert section in md, f"Missing section: {section}"


def test_markdown_adapter_includes_confidence():
    from ops_brain.adapters import MarkdownAdapter
    md = MarkdownAdapter().render(_report())
    assert "82%" in md or "High" in md


# ── HTML ─────────────────────────────────────────────────────────────────────

def test_html_adapter_wraps_in_div():
    from ops_brain.adapters import HtmlAdapter
    html = HtmlAdapter().render(_report())
    assert "<div class='ops-brain-report'>" in html
    assert "<h1>" in html


# ── Jira ─────────────────────────────────────────────────────────────────────

def test_jira_adapter_maps_severity_to_priority():
    from ops_brain.adapters import JiraAdapter
    ticket = JiraAdapter().render(_report())
    assert ticket.priority == "High"   # Severity.HIGH → "High"


def test_jira_ticket_summary_prefixed():
    from ops_brain.adapters import JiraAdapter
    ticket = JiraAdapter().render(_report())
    assert ticket.summary.startswith("[ops-brain]")


def test_jira_ticket_serialises_to_dict():
    from ops_brain.adapters import JiraAdapter
    ticket = JiraAdapter().render(_report())
    d = ticket.to_dict()
    assert "fields" in d
    assert "summary" in d["fields"]
    assert "priority" in d["fields"]


def test_jira_create_without_credentials_raises():
    from ops_brain.adapters import JiraAdapter
    ticket = JiraAdapter().render(_report())
    import os
    for var in ["JIRA_URL", "JIRA_USER", "JIRA_TOKEN"]:
        os.environ.pop(var, None)
    with pytest.raises(RuntimeError, match="JIRA_URL"):
        JiraAdapter().create_ticket(ticket)


def test_zammad_draft_uses_configured_group_and_priority():
    from ops_brain.adapters.zammad import ZammadAdapter

    adapter = ZammadAdapter(
        service_groups={"checkout-service": "SRE"},
        severity_priorities={Severity.HIGH: "3 high"},
        customer="pilot@example.invalid",
    )
    ticket = adapter.render(_report()).to_dict()

    assert ticket["group"] == "SRE"
    assert ticket["priority"] == "3 high"
    assert ticket["customer"] == "pilot@example.invalid"
    assert ticket["article"]["internal"] is True


def test_zammad_draft_uses_highest_affected_severity():
    from ops_brain.adapters.zammad import ZammadAdapter

    report = _report()
    report.affected_services.append(ServiceImpact("payment-service", "Unavailable", Severity.CRITICAL))
    adapter = ZammadAdapter(
        service_groups={"checkout-service": "SRE", "payment-service": "SRE"},
        severity_priorities={Severity.HIGH: "2 normal", Severity.CRITICAL: "3 high"},
        customer="pilot@example.invalid",
    )

    assert adapter.render(report).to_dict()["priority"] == "3 high"


def test_zammad_draft_rejects_unmapped_or_conflicting_groups():
    from ops_brain.adapters.zammad import ZammadAdapter

    report = _report()
    report.affected_services.append(ServiceImpact("payment-service", "Unavailable", Severity.HIGH))
    adapter = ZammadAdapter(
        service_groups={"checkout-service": "SRE", "payment-service": "Payments"},
        severity_priorities={Severity.HIGH: "3 high"},
        customer="pilot@example.invalid",
    )

    with pytest.raises(ValueError, match="group"):
        adapter.render(report)
    del adapter.service_groups["payment-service"]
    with pytest.raises(ValueError, match="group"):
        adapter.render(report)


def test_zammad_draft_rejects_unknown_severity():
    from ops_brain.adapters.zammad import ZammadAdapter

    report = _report()
    report.affected_services[0].severity = Severity.UNKNOWN
    adapter = ZammadAdapter(
        service_groups={"checkout-service": "SRE"},
        severity_priorities={Severity.HIGH: "3 high"},
        customer="pilot@example.invalid",
    )

    with pytest.raises(ValueError, match="severity"):
        adapter.render(report)


def test_zammad_draft_requires_explicit_priority_and_customer():
    from ops_brain.adapters import ZammadAdapter

    adapter = ZammadAdapter(
        service_groups={"checkout-service": "SRE"},
        severity_priorities={},
        customer="pilot@example.invalid",
    )
    with pytest.raises(ValueError, match="priority"):
        adapter.render(_report())

    adapter.customer = ""
    with pytest.raises(ValueError, match="customer"):
        adapter.render(_report())


def test_zammad_draft_requires_affected_service():
    from ops_brain.adapters import ZammadAdapter

    report = _report()
    report.affected_services = []
    adapter = ZammadAdapter({}, {}, customer="pilot@example.invalid")
    with pytest.raises(ValueError, match="group"):
        adapter.render(report)


# ── Teams ─────────────────────────────────────────────────────────────────────

def test_teams_adapter_produces_adaptive_card():
    from ops_brain.adapters import TeamsAdapter
    payload = TeamsAdapter().render(_report())
    assert payload["type"] == "message"
    card = payload["attachments"][0]["content"]
    assert card["type"] == "AdaptiveCard"
    assert any("ops-brain" in str(b) for b in card["body"])


def test_teams_adapter_post_without_webhook_raises():
    from ops_brain.adapters import TeamsAdapter
    os.environ.pop("TEAMS_WEBHOOK_URL", None)
    with pytest.raises(RuntimeError, match="TEAMS_WEBHOOK_URL"):
        TeamsAdapter().post(_report())


# ── Slack ─────────────────────────────────────────────────────────────────────

def test_slack_adapter_produces_block_kit():
    from ops_brain.adapters import SlackAdapter
    payload = SlackAdapter().render(_report())
    assert "blocks" in payload
    assert any(b.get("type") == "header" for b in payload["blocks"])


def test_slack_adapter_post_without_webhook_raises():
    from ops_brain.adapters import SlackAdapter
    os.environ.pop("SLACK_WEBHOOK_URL", None)
    with pytest.raises(RuntimeError, match="SLACK_WEBHOOK_URL"):
        SlackAdapter().post(_report())


# ── Adapters are independent of each other ────────────────────────────────────

def test_all_adapters_consume_same_report():
    """Every adapter must accept the same IncidentReport without modification."""
    from ops_brain.adapters import HtmlAdapter, JsonAdapter, JiraAdapter, MarkdownAdapter, SlackAdapter, TeamsAdapter
    r = _report()
    assert JsonAdapter().render(r)
    assert MarkdownAdapter().render(r)
    assert HtmlAdapter().render(r)
    assert JiraAdapter().render(r)
    assert TeamsAdapter().render(r)
    assert SlackAdapter().render(r)


# ── Evaluation corpus expansion ───────────────────────────────────────────────

def test_corpus_has_eight_cases():
    from ops_brain.evaluation import CORPUS
    assert len(CORPUS) == 8, f"Expected 8 cases, got {len(CORPUS)}"


def test_corpus_all_cases_have_required_fields():
    from ops_brain.evaluation import CORPUS
    for case in CORPUS:
        assert case.name
        assert case.query
        assert case.raw_events
        assert case.expected.confidence_min >= 0.0
        assert len(case.expected.should_identify_services) >= 1


def test_rest_api_health_route():
    """Smoke-test the API routes without running a server."""
    from fastapi.testclient import TestClient
    from ops_brain.api import get_app
    client = TestClient(get_app())
    resp = client.get("/health")
    assert resp.status_code == 200


def test_rest_api_investigate_route():
    from fastapi.testclient import TestClient
    from ops_brain.api import get_app, _report_store
    _report_store.clear()
    client = TestClient(get_app())
    resp = client.post("/investigate", json={"question": "What happened?"})
    assert resp.status_code == 200
    data = resp.json()
    assert "incident_summary" in data
    assert "report_id" in data


def test_rest_api_get_incident_by_id():
    from fastapi.testclient import TestClient
    from ops_brain.api import get_app, _report_store
    _report_store.clear()
    client = TestClient(get_app())
    post = client.post("/investigate", json={"question": "What happened?"})
    rid  = post.json()["report_id"]
    get  = client.get(f"/incident/{rid}")
    assert get.status_code == 200
    assert get.json()["report_id"] == rid


def test_rest_api_404_for_unknown_report():
    from fastapi.testclient import TestClient
    from ops_brain.api import get_app
    client = TestClient(get_app())
    resp = client.get("/incident/does-not-exist")
    assert resp.status_code == 404
