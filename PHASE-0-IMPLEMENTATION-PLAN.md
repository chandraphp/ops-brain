# Phase 0 Implementation Plan

## Objective

Establish a verified baseline and replace documentation-only assumptions with executable architecture contracts.

## Repository findings

- bedrock-core: generic runtime, providers, lifecycle, retrievers, workflow and observability foundations; 43 tests pass.
- ops-brain: existing investigation pipeline, report storage, tenant API boundaries, mock dashboard, Zammad draft mapper and skill registry; 109 tests pass.
- Existing mock tenant context and SQLite storage are development capabilities, not production isolation.
- Existing LLM cost and provider usage tracking are not yet execution budgets.
- No customer onboarding, adapter registry, declarative HTTP adapter, canonical metric/trace contracts, or budget-aware query planner exists.

## Phase 0 exit criteria

- Architecture documents exist and are repository-grounded.
- Test baselines are recorded.
- Known gaps are prioritized.
- Working APIs and constraints are identified.
- The next phase has one smallest viable implementation target.

## First implementation after Phase 0

Begin Phase 1 with domain-neutral contracts and a tenant-scoped mock adapter registry.

The smallest slice:

1. Add an ops-brain canonical capability and adapter contract.
2. Implement a mock log adapter passing the shared contract suite.
3. Add tenant-scoped adapter configuration registration.
4. Add capability verification records with verified, declared, and unknown states.
5. Keep `OpsApp.scan()` unchanged behind an adapter lookup that defaults to existing behavior.

Do not begin declarative HTTP code, generated Python, OIDC, or external writes in this slice.
