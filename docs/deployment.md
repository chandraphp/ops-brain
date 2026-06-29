# Deployment

## Quick Start (mock mode — no credentials needed)

```bash
git clone https://github.com/chandraphp/ops-brain.git
cd ops-brain
pip install -e ".[api]"
uvicorn "ops_brain.api:get_app()" --factory --port 8000
```

Then:
```bash
curl -X POST http://localhost:8000/investigate \
  -H "Content-Type: application/json" \
  -d '{"question": "What caused the checkout errors?"}'
```

## Docker

```bash
cp .env.example .env    # edit values as needed
docker compose up -d
```

## With a real LLM provider

```bash
BEDROCK_PROVIDER=anthropic BEDROCK_API_KEY=sk-... uvicorn ...
# or for local inference:
BEDROCK_PROVIDER=ollama BEDROCK_MODEL=qwen2.5:9b uvicorn ...
```

## With real Splunk

```bash
NB_MOCK_MODE=false \
SPLUNK_HOST=splunk.your-org.com \
SPLUNK_USERNAME=admin \
SPLUNK_PASSWORD=... \
uvicorn ...
```

## Health checks

- `GET /health` — connector status and indexed document count
- Docker HEALTHCHECK polls `/health` every 30s
