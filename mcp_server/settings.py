"""Phase 4 configuration; reuses Phase 2/3 settings and routes traces to the Phase 4 LangSmith project."""
from __future__ import annotations

import os

from agent import settings as agent_settings  # noqa: F401  (loads .env, backend path, Phase 3 env)

PHASE = 4

# Must come after the agent import, which sets the Phase 3 project name.
os.environ["LANGCHAIN_PROJECT"] = os.getenv("LANGCHAIN_PROJECT_P4", "AI-Readiness-POC-01-P4")
os.environ["LANGSMITH_PROJECT"] = os.environ["LANGCHAIN_PROJECT"]

MCP_HOST = os.getenv("MCP_HOST", "127.0.0.1")
MCP_PORT = int(os.getenv("MCP_PORT", "8080"))


def setup_observability():
    return agent_settings.setup_observability()
