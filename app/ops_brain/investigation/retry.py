from __future__ import annotations

import time
from typing import Callable, Iterable, TypeVar


T = TypeVar("T")


class RetryBudgetExhausted(RuntimeError):
    pass


def retry_with_execution_context(
    operation: Callable[[], T],
    execution_context,
    max_retries: int = 2,
    retry_statuses: Iterable[int] = (429, 500, 502, 503, 504),
) -> T:
    """Retry an operation while reserving one tool call per attempt."""
    for attempt in range(max_retries + 1):
        reservation = execution_context.reserve_tool_call()
        if not reservation.reserved:
            raise RetryBudgetExhausted(reservation.exhaustion_reason or "tool_calls_exhausted")

        try:
            result = operation()
            status = getattr(result, "status_code", None)
            if status in set(retry_statuses):
                if attempt < max_retries:
                    execution_context.ledger.fail(
                        reservation.reservation_id,
                        actual_input_tokens=0,
                        actual_output_tokens=0,
                        actual_cost=None,
                    )
                    time.sleep(0.25 * (2 ** attempt))
                    continue
                execution_context.ledger.fail(
                    reservation.reservation_id,
                    actual_input_tokens=0,
                    actual_output_tokens=0,
                    actual_cost=None,
                )
                raise RetryBudgetExhausted("retry_limit_reached")
            execution_context.settle(
                reservation.reservation_id,
                actual_input_tokens=0,
                actual_output_tokens=0,
                actual_cost=None,
            )
            return result
        except BaseException:
            execution_context.fail(reservation.reservation_id)
            raise

    raise RetryBudgetExhausted("retry_limit_reached")
