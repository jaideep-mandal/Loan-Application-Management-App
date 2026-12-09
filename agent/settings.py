"""Phase 3 configuration; reuses the Phase 2 settings and observability bootstrap."""
from __future__ import annotations

import os

from rag import settings as rag_settings

PHASE = 3
SUMMARY_THRESHOLD = 2000


# Phase 3 traces go to their own LangSmith project (override with LANGCHAIN_PROJECT_P3).
os.environ["LANGCHAIN_PROJECT"] = os.getenv("LANGCHAIN_PROJECT_P3", "AI-Readiness-POC-01-P3")
os.environ["LANGSMITH_PROJECT"] = os.environ["LANGCHAIN_PROJECT"]


def api_base_url() -> str:
    return os.getenv("API_BASE_URL", "http://localhost:8000/api/v1").rstrip("/")


def setup_observability():
    """JSON logging + OTel (shared with Phase 2); idempotent. Returns a structlog logger."""
    return rag_settings.setup_observability()
