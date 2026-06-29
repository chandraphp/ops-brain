from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


# USD per token — placeholder rates, update from provider pricing pages
_RATES: Dict[str, Dict[str, float]] = {
    "claude-sonnet-4-6": {"in": 3.0 / 1_000_000, "out": 15.0  / 1_000_000},
    "gpt-4o-mini":       {"in": 0.15/ 1_000_000, "out": 0.6   / 1_000_000},
    "mock":              {"in": 0.0,               "out": 0.0},
    "ollama":            {"in": 0.0,               "out": 0.0},   # local = free
    "default":           {"in": 3.0 / 1_000_000,  "out": 15.0  / 1_000_000},
}


@dataclass
class TokenUsage:
    model:        str
    tokens_in:    int
    tokens_out:   int
    cache_hits:   int   = 0

    @property
    def total(self) -> int:
        return self.tokens_in + self.tokens_out

    @property
    def estimated_cost_usd(self) -> float:
        rates = _RATES.get(self.model, _RATES["default"])
        return (self.tokens_in * rates["in"]) + (self.tokens_out * rates["out"])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model":               self.model,
            "tokens_in":           self.tokens_in,
            "tokens_out":          self.tokens_out,
            "total_tokens":        self.total,
            "cache_hits":          self.cache_hits,
            "estimated_cost_usd":  round(self.estimated_cost_usd, 6),
        }


class CostAccounting:
    """Rolling token and cost ledger across all investigations."""

    def __init__(self) -> None:
        self._ledger: List[TokenUsage] = []

    def record(self, usage: TokenUsage) -> None:
        self._ledger.append(usage)

    def total_tokens(self) -> int:
        return sum(u.total for u in self._ledger)

    def total_cost_usd(self) -> float:
        return round(sum(u.estimated_cost_usd for u in self._ledger), 6)

    def avg_cost_per_investigation(self) -> float:
        if not self._ledger:
            return 0.0
        return round(self.total_cost_usd() / len(self._ledger), 6)

    def report(self) -> Dict[str, Any]:
        by_model: Dict[str, Dict[str, Any]] = {}
        for u in self._ledger:
            m = by_model.setdefault(u.model, {"count": 0, "tokens": 0, "cost_usd": 0.0})
            m["count"]    += 1
            m["tokens"]   += u.total
            m["cost_usd"] += u.estimated_cost_usd
        return {
            "investigations":             len(self._ledger),
            "total_tokens":               self.total_tokens(),
            "total_cost_usd":             self.total_cost_usd(),
            "avg_cost_per_investigation": self.avg_cost_per_investigation(),
            "by_model":                   by_model,
        }
