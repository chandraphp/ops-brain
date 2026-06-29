# Evaluation

ops-brain ships an evaluation harness to benchmark investigation quality.

## Run the evaluation corpus

```python
import asyncio
from ops_brain.app import OpsApp

async def main():
    async with OpsApp() as app:
        print(app.evaluate())   # runs all 8 corpus cases

asyncio.run(main())
```

## Corpus cases

| Case | Tags |
|---|---|
| checkout-timeout-spike | checkout, timeout, spike |
| novel-error-auth-failure | auth, novel-error |
| cache-degradation-cascade | cache, cascade, performance |
| deployment-regression | deployment, regression |
| db-connection-pool-exhaustion | database, pool |
| certificate-expiry | tls, certificate |
| memory-leak | memory, leak |
| dns-failure | dns, network |

## Assertions per case (8 total)

1. Evidence is retrieved
2. Timeline is chronologically ordered
3. Timeline meets minimum event count
4. Expected services identified
5. Recommendations reference evidence
6. Confidence in expected bounds
7. Unknowns is a list (never None)
8. Report serialises to valid JSON

## Adding a case

Add an `EvaluationCase` to `ops_brain/evaluation/corpus.py` and run the harness.
A case should include: raw events, a query, and an `ExpectedOutcome`.
