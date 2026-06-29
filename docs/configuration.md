# Configuration

All configuration is via environment variables. See `.env.example` for the
full reference. No configuration file format is required.

## LLM provider

| Variable | Default | Description |
|---|---|---|
| `BEDROCK_PROVIDER` | `mock` | `mock` · `ollama` · `anthropic` · `openai` |
| `BEDROCK_MODEL` | _(provider default)_ | Model name, e.g. `qwen2.5:9b` |
| `BEDROCK_API_KEY` | — | Required for `anthropic` and `openai` |

## Splunk

| Variable | Default | Description |
|---|---|---|
| `NB_MOCK_MODE` | `true` | `false` to connect to a real Splunk instance |
| `SPLUNK_HOST` | `localhost` | Splunk REST API host |
| `SPLUNK_PORT` | `8089` | Splunk REST API port |
| `SPLUNK_USERNAME` | `admin` | Splunk username |
| `SPLUNK_PASSWORD` | — | Splunk password |
| `SPLUNK_INDEX` | `main` | Default index to search |

## Integrations

| Variable | Description |
|---|---|
| `JIRA_URL` | Jira base URL, e.g. `https://org.atlassian.net` |
| `JIRA_USER` | Jira account email |
| `JIRA_TOKEN` | Jira API token |
| `TEAMS_WEBHOOK_URL` | Teams incoming webhook URL |
| `SLACK_WEBHOOK_URL` | Slack incoming webhook URL |
