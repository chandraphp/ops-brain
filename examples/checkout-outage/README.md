# Checkout Outage — Sample Dataset

A realistic checkout service outage caused by payment service connection pool exhaustion.

**What happened:** At 14:32, checkout errors spiked. The payment service began refusing connections at 14:32:05. Root cause: all 50 payment service connections were in use, causing upstream checkout timeouts. CDN cache degradation was a secondary effect.

## Run the investigation

```python
import asyncio, json
from ops_brain.app import OpsApp
from ops_brain.adapters import MarkdownAdapter

events = json.load(open("examples/checkout-outage/events.json"))

async def main():
    async with OpsApp() as app:
        # Automatic scan — no question needed
        reports = app.scan(events)
        for report in reports:
            print(MarkdownAdapter().render(report))

asyncio.run(main())
```

## Expected findings

- **Root cause:** Payment service connection pool exhaustion
- **Affected services:** checkout-service, payment-service, cdn-edge
- **Timeline:** 14:31 (latency warning) → 14:32 (errors begin) → 14:35 (recovery)
- **Confidence:** Medium–High (multiple corroborating sources across two hosts)
