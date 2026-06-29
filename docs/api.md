# REST API

Base URL: `http://localhost:8000`

## POST /investigate

Run an evidence-backed RCA investigation.

**Request:**
```json
{ "question": "What caused the checkout errors?", "top_k": 8 }
```

**Response:** `IncidentReport` JSON with a `report_id` field added.

## POST /scan

Automatic investigation from raw events — no user question needed.

**Request:**
```json
{
  "events": [
    {"_time": "2026-06-23T14:32:01Z", "host": "web-01",
     "level": "ERROR", "message": "Checkout timeout", "status": "500"}
  ],
  "source": "splunk"
}
```

**Response:** `{"reports": [...], "count": N}`

## GET /incident/{report_id}

Retrieve a previously generated report by ID.

## GET /incidents

List all report IDs stored in the current session.

## GET /health

```json
{
  "splunk": {"status": "ok", "connector": "splunk", "mock": true},
  "indexed_documents": 3
}
```

Full OpenAPI schema available at `/docs` (Swagger UI) and `/redoc` when the server is running.
