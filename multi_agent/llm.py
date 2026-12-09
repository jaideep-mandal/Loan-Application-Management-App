"""Optional Gemini narration. Numbers and decisions are computed deterministically; the LLM only explains them."""
from __future__ import annotations

import os

import structlog

from multi_agent import settings

logger = structlog.get_logger("multi_agent.llm")


def narrate(prompt: str, temperature: float = 0.1) -> str | None:
    """Return Gemini's text for `prompt`, or None when there is no key or the call fails."""
    if not os.getenv("GOOGLE_API_KEY"):
        return None
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI

        llm = ChatGoogleGenerativeAI(
            model=settings.agent_settings.rag_settings.llm_model(),
            google_api_key=os.environ["GOOGLE_API_KEY"],
            temperature=temperature, timeout=30, max_retries=1,
        )
        content = llm.invoke(prompt).content
        if isinstance(content, list):
            content = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)
        return content.strip() or None
    except Exception as exc:
        logger.warning("narration_failed", error_type=type(exc).__name__, error=str(exc))
        return None
