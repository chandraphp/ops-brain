from __future__ import annotations

import os
from dataclasses import dataclass, field

from bedrock_core import LLMConfig

from .connectors.splunk.connector import SplunkConfig


@dataclass
class AppConfig:
    splunk: SplunkConfig = field(default_factory=SplunkConfig)
    llm:    LLMConfig    = field(default_factory=LLMConfig)
    log_level: str       = field(default_factory=lambda: os.environ.get("LOG_LEVEL", "INFO"))


def load_config() -> AppConfig:
    return AppConfig()
