"""Summarization chain used to compress long API responses before they reach the agent."""
from __future__ import annotations

import os
import re
import time

import structlog
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from opentelemetry import trace

from agent import settings

logger = structlog.get_logger("agent.summarizer")
tracer = trace.get_tracer("agent-summarizer")

SUMMARIZE_PROMPT = """Summarize the following data from a loan application system concisely.
Keep key facts: IDs, statuses, amounts, and counts. Remove redundant information.
Data: {text}
Summary:"""

MAX_FALLBACK_CHARS = 1200


def _extractive_summary(text: str) -> str:
    """Deterministic fallback: drop duplicate lines and cap the length."""
    seen, kept = set(), []
    for line in re.split(r"(?<=[.\n])\s+", text):
        key = line.strip()
        if key and key not in seen:
            seen.add(key)
            kept.append(key)
    summary = " ".join(kept)
    if len(summary) > MAX_FALLBACK_CHARS:
        summary = summary[:MAX_FALLBACK_CHARS].rstrip() + " … [truncated]"
    return summary


def _llm_summary(text: str) -> str:
    from langchain_google_genai import ChatGoogleGenerativeAI

    llm = ChatGoogleGenerativeAI(
        model=settings.rag_settings.llm_model(),
        google_api_key=os.environ["GOOGLE_API_KEY"],
        temperature=0,
        timeout=20,
        max_retries=1,
    )
    chain = PromptTemplate.from_template(SUMMARIZE_PROMPT) | llm | StrOutputParser()
    return chain.invoke({"text": text})


def summarize_text(text: str) -> str:
    """Summarize long text; falls back to extractive compression without an LLM."""
    start = time.time()
    with tracer.start_as_current_span("agent.summarize") as span:
        input_length = len(text)
        span.set_attribute("summarize.input_length", input_length)
        method = "llm"
        try:
            if not os.getenv("GOOGLE_API_KEY"):
                raise RuntimeError("GOOGLE_API_KEY not set")
            summary = _llm_summary(text)
            if not summary.strip():
                raise ValueError("empty summary")
        except Exception as exc:
            method = "extractive"
            logger.warning("summarize_llm_unavailable", error_type=type(exc).__name__)
            summary = _extractive_summary(text)
        output_length = len(summary)
        span.set_attribute("summarize.output_length", output_length)
        span.set_attribute("summarize.method", method)
        span.set_attribute(
            "summarize.compression_ratio", round(output_length / max(input_length, 1), 2)
        )
        logger.info(
            "summarization_complete",
            poc_id="POC-01",
            phase=settings.PHASE,
            method=method,
            input_length=input_length,
            output_length=output_length,
            duration_ms=int((time.time() - start) * 1000),
        )
        return summary
