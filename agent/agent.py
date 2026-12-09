"""Loan assistant agent: a tool-calling (ReAct-style) agent with an offline rule-based fallback."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any

import structlog
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langsmith import traceable
from opentelemetry import trace

from agent import settings
from agent.offline_router import compose_answer, plan_tools
from agent.prompts import LOAN_AGENT_SYSTEM_PROMPT
from agent.tools import ALL_TOOLS

logger = structlog.get_logger("agent")
tracer = trace.get_tracer("agent")

TOOLS = ALL_TOOLS
MAX_ITERATIONS = 8


@dataclass
class ToolAction:
    """Mirrors LangChain's AgentAction so steps read as (action.tool, observation)."""

    tool: str
    tool_input: Any
    log: str = ""


def _text(message) -> str:
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    return "".join(
        block.get("text", "") if isinstance(block, dict) else str(block) for block in content
    )


@dataclass
class LoanAgentExecutor:
    """Executor exposing `tools` and `invoke({"input": ...})` -> {"output", "intermediate_steps", "mode"}."""

    tools: list = field(default_factory=lambda: list(TOOLS))
    graph: Any = None
    offline_reason: str | None = None

    @property
    def online(self) -> bool:
        return self.graph is not None

    def _tool_by_name(self, name: str):
        return next(t for t in self.tools if t.name == name)

    def invoke(self, inputs: dict, config: dict | None = None) -> dict:
        question = inputs["input"]
        if self.online:
            try:
                return self._invoke_online(question, config)
            except Exception as exc:
                logger.error("agent_llm_error", error_type=type(exc).__name__, error=str(exc))
                return self._invoke_offline(question, reason=type(exc).__name__)
        return self._invoke_offline(question, reason=self.offline_reason or "no_llm")

    def _invoke_online(self, question: str, config: dict | None) -> dict:
        start = time.time()
        cfg = dict(config or {})
        cfg["recursion_limit"] = 2 * MAX_ITERATIONS + 1
        state = self.graph.invoke({"messages": [HumanMessage(content=question)]}, config=cfg)
        steps, observations = [], {}
        messages = state["messages"]
        for msg in messages:
            if isinstance(msg, ToolMessage):
                observations[msg.tool_call_id] = _text(msg)
        step_no = 0
        for msg in messages:
            if isinstance(msg, AIMessage):
                step_no += 1
                with tracer.start_as_current_span("agent.reasoning") as span:
                    span.set_attribute("agent.step", step_no)
                    span.set_attribute("agent.thought", _text(msg)[:500])
                    span.set_attribute("agent.tool_calls", len(msg.tool_calls))
                for call in msg.tool_calls:
                    steps.append(
                        (ToolAction(call["name"], call["args"]), observations.get(call["id"], ""))
                    )
        output = next((_text(m) for m in reversed(messages) if isinstance(m, AIMessage) and _text(m)), "")
        logger.info(
            "agent_answered",
            poc_id="POC-01",
            phase=settings.PHASE,
            mode="online",
            tools_used=[a.tool for a, _ in steps],
            duration_ms=int((time.time() - start) * 1000),
        )
        return {"input": question, "output": output, "intermediate_steps": steps, "mode": "online"}

    def _invoke_offline(self, question: str, reason: str) -> dict:
        start = time.time()
        logger.warning("agent_offline_mode", reason=reason)
        steps, results = [], []
        for name, args in plan_tools(question):
            with tracer.start_as_current_span("agent.reasoning") as span:
                span.set_attribute("agent.step", len(steps) + 1)
                span.set_attribute("agent.thought", f"offline router selected {name}")
            observation = self._tool_by_name(name).invoke(args)
            steps.append((ToolAction(name, args), observation))
            results.append((name, observation))
        logger.info(
            "agent_answered",
            poc_id="POC-01",
            phase=settings.PHASE,
            mode="offline",
            tools_used=[a.tool for a, _ in steps],
            duration_ms=int((time.time() - start) * 1000),
        )
        return {
            "input": question,
            "output": compose_answer(results),
            "intermediate_steps": steps,
            "mode": "offline",
            "offline_reason": reason,
        }


def build_agent() -> LoanAgentExecutor:
    """Build the agent. Without GOOGLE_API_KEY it runs in offline (rule-based) mode."""
    settings.setup_observability()
    if not os.getenv("GOOGLE_API_KEY"):
        return LoanAgentExecutor(offline_reason="GOOGLE_API_KEY is not set")
    try:
        from langchain.agents import create_agent
        from langchain_google_genai import ChatGoogleGenerativeAI

        llm = ChatGoogleGenerativeAI(
            model=settings.rag_settings.llm_model(),
            google_api_key=os.environ["GOOGLE_API_KEY"],
            temperature=0,
            timeout=30,
            max_retries=1,
        )
        graph = create_agent(llm, TOOLS, system_prompt=LOAN_AGENT_SYSTEM_PROMPT, name="loan_agent")
        return LoanAgentExecutor(graph=graph)
    except Exception as exc:
        logger.error("agent_build_failed", error_type=type(exc).__name__, error=str(exc))
        return LoanAgentExecutor(offline_reason=type(exc).__name__)


@traceable(
    name="loan_agent_query",
    tags=["phase-3", "agent"],
    metadata={"poc_id": "POC-01", "phase": 3},
)
def run_agent(query: str, executor: LoanAgentExecutor) -> dict:
    with tracer.start_as_current_span("agent.run") as span:
        span.set_attribute("agent.query", query)
        result = executor.invoke(
            {"input": query}, config={"metadata": {"poc_id": "POC-01", "phase": 3}}
        )
        span.set_attribute("agent.mode", result.get("mode", ""))
        return result
