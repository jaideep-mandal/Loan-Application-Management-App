"""Shared wrapper for agent nodes: OTel span, LangSmith sub-trace, structured logs, message trail."""
from __future__ import annotations

import functools
import time

import structlog
from langsmith import traceable
from opentelemetry import trace

from multi_agent import settings

logger = structlog.get_logger("multi_agent")
tracer = trace.get_tracer("multi-agent")


def agent_node(name: str):
    """Decorate `fn(state) -> (updates: dict, message: str, span_attrs: dict)` as a graph node.

    The node returns the full state (`{**state, **updates}`) with `current_agent` set and one message appended.
    An unexpected exception becomes an entry in `errors` so the graph ends gracefully instead of crashing.
    """

    def decorator(fn):
        @traceable(name=name, run_type="chain", tags=["phase-5", name])
        @functools.wraps(fn)
        def node(state: dict) -> dict:
            log = logger.bind(poc_id="POC-01", phase=settings.PHASE, agent=name,
                              application_id=state.get("application_id"))
            start = time.time()
            with tracer.start_as_current_span(f"agent.{name}.activate") as span:
                span.set_attribute("agent.name", name)
                span.set_attribute("agent.application_id", str(state.get("application_id")))
                try:
                    updates, message, attrs = fn(state)
                except Exception as exc:
                    log.error("agent_failed", error_type=type(exc).__name__, error=str(exc), status="error")
                    updates = {"errors": list(state.get("errors", [])) + [f"{name} failed: {exc}"]}
                    message, attrs = f"Failed: {exc}", {}
                duration_ms = int((time.time() - start) * 1000)
                for key, value in attrs.items():
                    span.set_attribute(f"agent.{key}", value)
                span.set_attribute("agent.duration_ms", duration_ms)
                log.info("agent_completed", duration_ms=duration_ms, status="error" if "errors" in updates
                         and updates["errors"] != state.get("errors", []) else "success", **attrs)
            return {
                **state,
                **updates,
                "current_agent": name,
                "messages": list(state.get("messages", [])) + [{"agent": name, "message": message}],
            }

        return node

    return decorator
