"""
Basic investigation example.

Run with:  python3 docs/examples/basic_investigation.py
"""
import asyncio
from ops_brain.app import OpsApp
from ops_brain.adapters import MarkdownAdapter, JsonAdapter

async def main():
    async with OpsApp() as app:
        # Structured RCA
        report = app.investigate("What caused the checkout errors?")
        print("=== JSON output ===")
        print(JsonAdapter().render(report))
        print("\n=== Markdown output ===")
        print(MarkdownAdapter().render(report))
        print("\n=== Observability ===")
        print(app._rca.observability_summary())

asyncio.run(main())
