# Architecture

ops-brain is a production SRE AI application built on [bedrock-core](https://github.com/chandraphp/bedrock-core).

## Four-layer design

```
┌────────────────────────────────────────────────┐
│ Presentation                                   │
│ REST API · CLI · TeamsAdapter · SlackAdapter   │
│ JiraAdapter · MarkdownAdapter · HtmlAdapter    │
└────────────────────────────────────────────────┘
                        │
┌────────────────────────────────────────────────┐
│ Investigation                                  │
│ RCAAgent → IncidentReport                      │
│ TimelineBuilder · ConfidenceScorer             │
│ RecommendationEngine · CitationEngine          │
└────────────────────────────────────────────────┘
                        │
┌────────────────────────────────────────────────┐
│ Operational Intelligence                       │
│ EventNormalizer → CompositeDetector            │
│ → IncidentCorrelator → IncidentCandidate       │
└────────────────────────────────────────────────┘
                        │
┌────────────────────────────────────────────────┐
│ Data Sources                                   │
│ SplunkConnector · SplunkRetriever · VectorStore│
└────────────────────────────────────────────────┘
```

## MCP and multi-tool design

MCP is the tenant tool-discovery and invocation transport. ops-brain owns
tenant authorization, credential resolution, normalized evidence, tool
allowlists, incident correlation, and approval policy.

```text
Tenant -> MCP gateway -> authorized tool servers -> evidence store
                                                    |
                                                    v
                                      bedrock-core workflow
                                                    |
                                                    v
                             cited IncidentReport + unknowns
```

MCP servers may wrap Splunk, Datadog, Loki, Prometheus, Tempo, Kubernetes,
change systems, ticket systems, or runbooks. They must expose safe application
verbs and never execute arbitrary user/vendor commands.

## Key design decisions

**bedrock-core is the AI runtime.** All LLM calls, lifecycle management,
configuration, and the Connector/Retriever/Adapter contracts live there.
ops-brain never imports provider-specific code — it only uses bedrock-core's
public API (see [ADR-005](https://github.com/chandraphp/bedrock-core/blob/main/docs/adr/ADR-005-framework-application-separation.md)).

**LLM is used only for summarisation.** Timeline, confidence, recommendations,
and evidence relationships are all computed deterministically. This makes the
system testable, explainable, and auditable.

**IncidentReport is the contract.** Every downstream consumer (Jira, Teams,
Slack, REST API, evaluation harness) consumes the same immutable object.
