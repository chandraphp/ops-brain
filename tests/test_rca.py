"""Sprint 3 RCA Agent tests — all exit criteria verified."""

import asyncio, json, os
import pytest

os.environ.setdefault("NB_MOCK_MODE", "true")
os.environ.setdefault("BEDROCK_PROVIDER", "mock")


def test_confidence_bounds():
    from ops_brain.investigation import Confidence
    assert Confidence(0.0).label == "Low"
    assert Confidence(0.5).label == "Medium"
    assert Confidence(0.91).label == "High"
    with pytest.raises(ValueError): Confidence(1.1)
    with pytest.raises(ValueError): Confidence(-0.1)


def test_incident_report_serialises_to_json():
    from ops_brain.investigation import (
        Confidence, Evidence, IncidentReport, Recommendation, ServiceImpact, Severity, TimelineEvent,
    )
    report = IncidentReport(
        incident_summary="Checkout errors spiked at 14:32",
        root_cause="Payment service connection refused",
        confidence=Confidence(0.82),
        timeline=[TimelineEvent("2026-06-23T14:32:01Z", "web-prod-01", "Checkout timeout", "ERROR")],
        affected_services=[ServiceImpact("checkout-service", "Timeouts", Severity.HIGH)],
        supporting_evidence=[Evidence("Timeout at 14:32", "splunk:main:web-01", 0.91)],
        recommended_actions=[Recommendation("Verify payment service", "Connection refused", 1)],
        unknowns=["Root cause of payment service failure unknown"],
        query="What happened at 14:32?",
    )
    data = json.loads(report.to_json())
    assert data["confidence"] == 0.82
    assert data["confidence_label"] == "High"
    assert data["unknowns"] != []


def test_incident_report_empty_unknowns_is_list():
    from ops_brain.investigation import Confidence, IncidentReport
    report = IncidentReport("summary", "root cause", Confidence(0.5))
    assert isinstance(report.unknowns, list)
    assert report.to_dict()["unknowns"] == []


def test_timeline_is_chronologically_ordered():
    from bedrock_core import Document
    from ops_brain.investigation import TimelineBuilder
    docs = [
        Document("m", "s:b", metadata={"_time": "2026-06-23T14:33Z", "host": "b", "level": "ERROR", "message": "Second"}),
        Document("m", "s:a", metadata={"_time": "2026-06-23T14:31Z", "host": "a", "level": "WARN",  "message": "First"}),
        Document("m", "s:c", metadata={"_time": "2026-06-23T14:35Z", "host": "c", "level": "INFO",  "message": "Third"}),
    ]
    events = TimelineBuilder().build(docs)
    ts = [e.timestamp for e in events]
    assert ts == sorted(ts)


def test_timeline_annotates_timeout():
    from bedrock_core import Document
    from ops_brain.investigation import TimelineBuilder
    docs = [Document("x", "s:w", metadata={"_time": "2026-06-23T14:32Z", "host": "w",
                                            "level": "ERROR", "message": "Checkout pipeline timeout after 30s"})]
    fmt = TimelineBuilder().format(TimelineBuilder().build(docs))
    assert "Timeout detected" in fmt


def test_confidence_zero_for_no_evidence():
    from ops_brain.investigation import ConfidenceScorer
    assert ConfidenceScorer().score([]) == 0.0


def test_confidence_increases_with_evidence():
    from bedrock_core import Document
    from ops_brain.investigation import ConfidenceScorer
    scorer = ConfidenceScorer()
    few  = [Document("m", f"s:h{i}", score=0.8, metadata={"_time": "2026Z", "host": f"h{i}"}) for i in range(2)]
    many = [Document("m", f"s:h{i}", score=0.8, metadata={"_time": "2026Z", "host": f"h{i}"}) for i in range(8)]
    assert scorer.score(many) > scorer.score(few)


def test_every_recommendation_has_evidence_ref():
    from bedrock_core import Document
    from ops_brain.investigation import RecommendationEngine
    docs = [Document("Checkout timeout 500", "splunk:main:web-01", score=0.9,
                     metadata={"host": "web-01", "message": "Checkout pipeline timeout"})]
    recs = RecommendationEngine().generate(docs)
    assert all(len(r.evidence_refs) > 0 for r in recs)


def test_no_evidence_returns_fallback_recommendation():
    from ops_brain.investigation import RecommendationEngine
    recs = RecommendationEngine().generate([])
    assert len(recs) == 1 and "collect" in recs[0].action.lower()


def test_investigate_returns_incident_report():
    from ops_brain.app import OpsApp
    from ops_brain.investigation import IncidentReport
    report = asyncio.run(_investigate())
    assert isinstance(report, IncidentReport)


def test_every_evidence_source_non_empty():
    report = asyncio.run(_investigate())
    assert all(ev.source for ev in report.supporting_evidence)


def test_confidence_in_bounds():
    report = asyncio.run(_investigate())
    assert 0.0 <= float(report.confidence) <= 1.0


def test_report_serialises_end_to_end():
    report = asyncio.run(_investigate())
    data = json.loads(report.to_json())
    required = {"incident_summary", "root_cause", "confidence", "timeline",
                "supporting_evidence", "recommended_actions", "unknowns"}
    assert required.issubset(data.keys())


async def _investigate():
    from ops_brain.app import OpsApp
    async with OpsApp() as app:
        return app.investigate("What caused the checkout errors?")
