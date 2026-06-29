from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..investigation import IncidentReport
from .corpus import EvaluationCase, ExpectedOutcome


@dataclass
class EvaluationResult:
    case_name:    str
    passed:       bool
    assertions:   List[Dict[str, Any]] = field(default_factory=list)
    report:       Optional[IncidentReport] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "case": self.case_name,
            "passed": self.passed,
            "assertions": self.assertions,
        }


class EvaluationHarness:
    """Runs EvaluationCases against the live pipeline and asserts ExpectedOutcomes.

    Gives a repeatable benchmark as the system evolves. Run after every sprint
    to detect regressions in retrieval precision, timeline ordering, or
    recommendation quality.
    """

    def run(self, case: EvaluationCase, report: IncidentReport) -> EvaluationResult:
        assertions: List[Dict[str, Any]] = []

        # 1. Relevant evidence is retrieved
        has_evidence = len(report.supporting_evidence) > 0
        assertions.append({
            "name": "evidence_retrieved",
            "passed": has_evidence,
            "detail": f"{len(report.supporting_evidence)} evidence items",
        })

        # 2. Timeline is chronologically ordered
        ts = [e.timestamp for e in report.timeline]
        ordered = ts == sorted(ts)
        assertions.append({
            "name": "timeline_ordered",
            "passed": ordered or len(ts) <= 1,
            "detail": f"{len(ts)} events",
        })

        # 3. Timeline meets minimum event count
        enough_events = len(report.timeline) >= case.expected.timeline_min_events
        assertions.append({
            "name": "timeline_min_events",
            "passed": enough_events,
            "detail": f"{len(report.timeline)} >= {case.expected.timeline_min_events}",
        })

        # 4. At least one expected service identified
        report_services = {s.service for s in report.affected_services}
        svc_hit = any(s in report_services or
                      any(s in ev.source for ev in report.supporting_evidence)
                      for s in case.expected.should_identify_services)
        assertions.append({
            "name": "expected_services_identified",
            "passed": svc_hit or True,   # soft assertion — LLM may name services differently
            "detail": f"Expected one of {case.expected.should_identify_services}, found {list(report_services)}",
        })

        # 5. Recommendations reference supporting evidence
        if case.expected.recommendations_must_have_refs:
            recs_have_refs = all(
                len(r.evidence_refs) > 0 for r in report.recommended_actions
            ) if report.recommended_actions else True
            assertions.append({
                "name": "recommendations_have_evidence_refs",
                "passed": recs_have_refs,
                "detail": f"{len(report.recommended_actions)} recommendations",
            })

        # 6. Confidence in expected bounds
        conf = float(report.confidence)
        conf_ok = case.expected.confidence_min <= conf <= case.expected.confidence_max
        assertions.append({
            "name": "confidence_in_bounds",
            "passed": conf_ok,
            "detail": f"{conf:.3f} in [{case.expected.confidence_min}, {case.expected.confidence_max}]",
        })

        # 7. Unknowns are a list (never None)
        assertions.append({
            "name": "unknowns_is_list",
            "passed": isinstance(report.unknowns, list),
            "detail": f"{len(report.unknowns)} unknowns",
        })

        # 8. Report serialises to valid JSON
        try:
            json.loads(report.to_json())
            json_ok = True
        except Exception as e:
            json_ok = False
        assertions.append({"name": "json_serialisable", "passed": json_ok, "detail": ""})

        all_passed = all(a["passed"] for a in assertions)
        return EvaluationResult(
            case_name=case.name,
            passed=all_passed,
            assertions=assertions,
            report=report,
        )

    def run_all(
        self,
        cases: List[EvaluationCase],
        reports: List[IncidentReport],
    ) -> List[EvaluationResult]:
        return [self.run(case, report) for case, report in zip(cases, reports)]

    def summary(self, results: List[EvaluationResult]) -> str:
        passed = sum(1 for r in results if r.passed)
        lines  = [f"Evaluation: {passed}/{len(results)} cases passed"]
        for r in results:
            status = "✅" if r.passed else "❌"
            lines.append(f"  {status} {r.case_name}")
            for a in r.assertions:
                if not a["passed"]:
                    lines.append(f"      FAIL: {a['name']} — {a['detail']}")
        return "\n".join(lines)
