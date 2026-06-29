"""
ops-brain v1.0.0 — End-to-end demonstration

Demonstrates the complete workflow:
  Load events → POST /scan → IncidentReport → Jira payload
  → Markdown report → Observability metrics → Evaluation

Run with:
    NB_MOCK_MODE=true BEDROCK_PROVIDER=mock python3 examples/demo.py
"""

import asyncio
import json
from pathlib import Path

HERE = Path(__file__).parent


async def main():
    from ops_brain.app import OpsApp
    from ops_brain.adapters import JiraAdapter, MarkdownAdapter, JsonAdapter
    from ops_brain.evaluation import CORPUS

    print("=" * 60)
    print("ops-brain v1.0.0 — End-to-end demonstration")
    print("=" * 60)

    async with OpsApp() as app:

        # ── 1. Load sample events ────────────────────────────────────
        events = json.loads((HERE / "checkout-outage" / "events.json").read_text())
        print(f"\n[1] Loaded {len(events)} sample events from checkout-outage/")

        # ── 2. Automatic scan ────────────────────────────────────────
        print("\n[2] Running automatic scan (no question needed)...")
        reports = app.scan(events)
        print(f"    → {len(reports)} incident candidate(s) detected")

        # ── 3. Structured RCA ────────────────────────────────────────
        print("\n[3] Running structured investigation...")
        app._retriever.index_events(events)
        report = app.investigate("What caused the checkout errors at 14:32?")

        print(f"    → Confidence:  {float(report.confidence):.0%} ({report.confidence.label})")
        print(f"    → Timeline:    {len(report.timeline)} events")
        print(f"    → Evidence:    {len(report.supporting_evidence)} sources")
        print(f"    → Affected:    {[s.service for s in report.affected_services]}")
        print(f"    → Actions:     {len(report.recommended_actions)} recommendations")
        if report.unknowns:
            print(f"    → Unknowns:    {report.unknowns[0][:60]}...")

        # ── 4. Output adapters ───────────────────────────────────────
        print("\n[4] Rendering output adapters...")

        md = MarkdownAdapter().render(report)
        print(f"    → Markdown:    {len(md)} chars")

        jira_ticket = JiraAdapter().render(report)
        print(f"    → Jira ticket: priority={jira_ticket.priority}, "
              f"components={jira_ticket.components}")

        json_out = json.loads(JsonAdapter().render(report))
        print(f"    → JSON keys:   {list(json_out.keys())}")

        # ── 5. Observability metrics ─────────────────────────────────
        print("\n[5] Observability summary...")
        obs = app._rca.observability_summary()
        print(f"    → Investigations: {obs.get('investigations', 0)}")
        print(f"    → Avg latency:    {obs.get('avg_latency_ms', 0):.1f}ms")
        print(f"    → Total tokens:   {obs.get('total_tokens', 0)}")
        print(f"    → Total cost:     ${obs.get('total_cost_usd', 0.0):.6f}")

        # ── 6. Evaluation corpus ─────────────────────────────────────
        print("\n[6] Running evaluation corpus (8 scenarios)...")
        summary = app.evaluate()
        for line in summary.split("\n"):
            print(f"    {line}")

        # ── 7. Full JSON report ──────────────────────────────────────
        print("\n[7] Full IncidentReport (JSON):")
        print(json.dumps(report.to_dict(), indent=2)[:800] + "\n    ...")

    print("\n" + "=" * 60)
    print("Demonstration complete.")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
