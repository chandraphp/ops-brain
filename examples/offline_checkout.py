"""Run the synthetic checkout scenarios without network access or credentials."""

import argparse
import json

from bedrock_core import LLMConfig

from ops_brain.adapters.zammad import ZammadAdapter
from ops_brain.app import OpsApp
from ops_brain.config import AppConfig
from ops_brain.evaluation.corpus import checkout_sample_events
from ops_brain.investigation import Severity


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incomplete", action="store_true", help="omit deployment and payment events")
    parser.add_argument("--events-only", action="store_true", help="print a scan request as JSON")
    args = parser.parse_args()

    events = checkout_sample_events(include_context=not args.incomplete)
    if args.events_only:
        print(json.dumps({"events": events, "source": "sample"}))
        return

    app = OpsApp(config=AppConfig(llm=LLMConfig()))
    reports = app.scan(events, source="sample")
    adapter = ZammadAdapter(
        service_groups={"checkout-service": "SRE", "payment-service": "SRE"},
        severity_priorities={
            Severity.LOW: "1 low",
            Severity.MEDIUM: "2 normal",
            Severity.HIGH: "3 high",
            Severity.CRITICAL: "3 high",
        },
        customer="sample@example.invalid",
    )
    results = []
    for report in reports:
        try:
            draft = adapter.render(report).to_dict()
            draft_error = None
        except ValueError as error:
            draft = None
            draft_error = str(error)
        results.append({"report": report.to_dict(), "zammad_draft": draft, "draft_error": draft_error})

    print(json.dumps({
        "scenario": "incomplete" if args.incomplete else "checkout-degradation",
        "synthetic": True,
        "event_count": len(events),
        "reports": results,
    }, indent=2))


if __name__ == "__main__":
    main()
