# Deployment Regression — Sample Dataset

A classic deployment regression: errors begin within 15 seconds of a successful deploy, triggering an automatic rollback.

**What happened:** v2.4.1 deployed at 16:02:30. Within 15 seconds, `NullPointerException` errors appeared across both web nodes. The CI system detected >20% error rate and triggered automatic rollback to v2.4.0. Service restored at 16:05:15.

## Run the investigation

```python
import asyncio, json
from ops_brain.app import OpsApp
from ops_brain.adapters import MarkdownAdapter

events = json.load(open("examples/deployment-regression/events.json"))

async def main():
    async with OpsApp() as app:
        app._retriever.index_events(events)
        report = app.investigate("Did the deployment cause the errors?")
        print(MarkdownAdapter().render(report))

asyncio.run(main())
```

## Expected findings

- **Root cause:** NullPointerException introduced in v2.4.1 CheckoutController
- **Affected services:** checkout-service
- **Key signal:** 15-second gap between deployment completion and first error
- **Confidence:** High (direct temporal correlation, consistent error message, resolved by rollback)
