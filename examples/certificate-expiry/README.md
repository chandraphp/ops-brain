# Certificate Expiry — Sample Dataset

A payment service outage caused by an expired TLS certificate, restored after 45 minutes.

**What happened:** At midnight, the internal payment gateway TLS certificate expired. Both payment nodes began failing TLS handshakes immediately. All checkout flows depending on payment were degraded for 45 minutes until the certificate was renewed and deployed.

## Run the investigation

```python
import asyncio, json
from ops_brain.app import OpsApp
from ops_brain.adapters import MarkdownAdapter

events = json.load(open("examples/certificate-expiry/events.json"))

async def main():
    async with OpsApp() as app:
        app._retriever.index_events(events)
        report = app.investigate("Why is the payment service failing SSL handshakes?")
        print(MarkdownAdapter().render(report))

asyncio.run(main())
```

## Expected findings

- **Root cause:** TLS certificate for `payment-gateway.internal` expired at 23:59:59
- **Affected services:** payment-service, checkout-service
- **Duration:** 45 minutes (00:00 to 00:45)
- **Key evidence:** Certificate CN and expiry timestamp present in error message
- **Confidence:** High (certificate expiry explicitly named in error, consistent across both nodes)

## Prevention runbook

Add this to the ops-brain runbook index to improve future RCA:

```python
app.index_runbook("certificate-renewal", """
# Certificate Renewal Runbook
## Symptoms
- TLS handshake failures mentioning 'certificate expired'
- Services failing SSL connections to internal endpoints

## Immediate actions
1. Confirm expiry: openssl s_client -connect <host>:<port> | openssl x509 -noout -dates
2. Request emergency renewal from PKI team
3. Deploy renewed cert to all affected nodes
4. Verify TLS handshake success post-renewal

## Prevention
- Certificate expiry alerts should fire 30 days before expiry
- Add all internal certs to certificate inventory
""")
```
