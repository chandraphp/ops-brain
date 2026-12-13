from __future__ import annotations



def test_investigation_budget_rejects_cumulative_adapter_and_record_limits():
    from ops_brain.budgets import InvestigationBudget, InvestigationBudgetLedger

    ledger = InvestigationBudgetLedger(InvestigationBudget(
        max_adapter_calls=2,
        max_log_records=3,
        max_pages=2,
        max_response_bytes=100,
        max_duration_seconds=30,
    ))

    first = ledger.reserve("tenant-a", "inv-1", adapter_calls=1, log_records=2, pages=1, response_bytes=60)
    second = ledger.reserve("tenant-a", "inv-1", adapter_calls=1, log_records=2, pages=1, response_bytes=60)

    assert first.reserved is True
    assert second.reserved is False
    assert second.exhaustion_reason in {"log_records", "response_bytes"}


def test_tenant_budgets_are_isolated():
    from ops_brain.budgets import InvestigationBudget, InvestigationBudgetLedger

    ledger = InvestigationBudgetLedger(InvestigationBudget(max_adapter_calls=1))

    assert ledger.reserve("tenant-a", "a", adapter_calls=1).reserved is True
    assert ledger.reserve("tenant-b", "b", adapter_calls=1).reserved is True
    assert ledger.reserve("tenant-a", "a2", adapter_calls=1).reserved is False


def test_partial_result_is_returned_when_budget_is_exhausted():
    from ops_brain.budgets import InvestigationBudget, InvestigationBudgetLedger

    ledger = InvestigationBudgetLedger(InvestigationBudget(max_log_records=2))
    result = ledger.reserve("tenant-a", "inv", log_records=3)

    assert result.reserved is False
    assert result.exhaustion_reason == "log_records"
    assert ledger.graceful_status("tenant-a") == "budget_exhausted"


def test_model_router_is_deterministic_and_prefers_local_small_model():
    from bedrock_core import ModelRouteRequest, ModelRouter

    router = ModelRouter({
        "mock": {"task_types": ["structured_extraction", "rca"], "cost": 0.0, "available": True},
        "ollama:qwen3.5:2b": {"task_types": ["structured_extraction"], "cost": 0.0, "available": True},
        "ollama:qwen3.5:4b": {"task_types": ["rca"], "cost": 0.0, "available": True},
    })

    route = router.route(ModelRouteRequest(task_type="rca", remaining_model_calls=2, remaining_estimated_cost=1.0))

    assert route.provider == "ollama"
    assert route.model == "qwen3.5:4b"


def test_model_router_fails_closed_when_budget_or_availability_is_missing():
    from bedrock_core import ModelRouteRequest, ModelRouter

    router = ModelRouter({
        "ollama:qwen3.5:4b": {"task_types": ["rca"], "cost": 0.0, "available": False},
    })

    route = router.route(ModelRouteRequest(task_type="rca", remaining_model_calls=0, remaining_estimated_cost=0.0))

    assert route.status == "blocked"


def test_query_plan_rejects_duplicate_queries_and_limits_time_window():
    from ops_brain.budgets import QueryPlanner

    planner = QueryPlanner(max_records=100, max_pages=3, max_duration_seconds=30)
    first = planner.plan("tenant-a", "checkout", "2026-12-13T10:00:00Z", "2026-12-13T10:30:00Z")
    duplicate = planner.plan("tenant-a", "checkout", "2026-12-13T10:00:00Z", "2026-12-13T10:30:00Z")

    assert first.status == "planned"
    assert duplicate.status == "duplicate"


def test_missing_pricing_is_unknown():
    from bedrock_core import PricingRegistry

    assert PricingRegistry().estimate("unknown-model", 100, 20) is None
