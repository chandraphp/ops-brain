from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..investigation.models import IncidentReport


class ReportAdapter(ABC):
    """Base for all output adapters. Every adapter consumes the same immutable report."""

    @abstractmethod
    def render(self, report: IncidentReport, **kwargs: Any) -> Any:
        """Transform the report into the adapter's output format."""
        raise NotImplementedError
