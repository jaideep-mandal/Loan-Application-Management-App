"""Phase 5 configuration; reuses Phase 3 settings and routes traces to the Phase 5 LangSmith project."""
from __future__ import annotations

import os

from agent import settings as agent_settings  # noqa: F401  (loads .env and shared observability)
from mcp_server import mcp_app as _mcp_app  # noqa: F401  (import now: it sets the Phase 4 project)

PHASE = 5

# Must come after the agent import, which sets the Phase 3 project name.
os.environ["LANGCHAIN_PROJECT"] = os.getenv("LANGCHAIN_PROJECT_P5", "AI-Readiness-POC-01-P5")
os.environ["LANGSMITH_PROJECT"] = os.environ["LANGCHAIN_PROJECT"]

# Underwriting assumptions from the spec.
ANNUAL_INTEREST_RATE = 0.12
EXISTING_OBLIGATIONS_RATIO = 0.10
EMI_AFFORDABILITY_LIMIT = 0.50


def setup_observability():
    return agent_settings.setup_observability()
