from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")


@pytest.fixture
def running_api():
    """Skip unless the Phase 1 API is reachable and the agent can authenticate against it."""
    from agent import tools

    try:
        resp = requests.get(
            f"{tools.settings.api_base_url()}/dashboard/summary",
            headers=tools._get_headers(refresh=True),
            timeout=3,
        )
    except requests.exceptions.RequestException:
        pytest.skip("Phase 1 API not running")
    if resp.status_code != 200:
        pytest.skip("Phase 1 API reachable but agent credentials are not configured (AGENT_EMAIL/AGENT_PASSWORD)")


@pytest.fixture
def live_llm():
    if not os.getenv("GOOGLE_API_KEY"):
        pytest.skip("GOOGLE_API_KEY not set")
