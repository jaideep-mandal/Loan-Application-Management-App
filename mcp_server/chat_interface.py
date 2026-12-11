"""Streamlit chat interface for the loan assistant, backed by the MCP server.

Run from the project root: streamlit run mcp_server/chat_interface.py --server.port 8504
"""
from __future__ import annotations

import os
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import structlog  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage  # noqa: E402
from langsmith import traceable  # noqa: E402
from langsmith.run_helpers import get_current_run_tree  # noqa: E402
from opentelemetry import trace  # noqa: E402

from agent.agent import ToolAction, _text  # noqa: E402
from mcp_server import settings  # noqa: E402
from mcp_server.chat_router import ChatState, handle  # noqa: E402
from mcp_server.mcp_client import build_langchain_tools, call_mcp_tool  # noqa: E402

logger = structlog.get_logger("mcp.chat")
tracer = trace.get_tracer("mcp-chat")

MCP_TOOLS = build_langchain_tools()
MAX_ITERATIONS = 8
HISTORY_TURNS = 10

CHAT_SYSTEM_PROMPT = """You are a professional Loan Management Assistant for a banking system.
Help loan officers manage loan applications through natural language, using the available tools.

TOOLS:
- submit_loan_application, get_application_details, update_application_status,
  list_applications_by_filter, get_dashboard_summary, upload_document_metadata.

RULES:
- Use tools to perform real operations and report the actual data; never invent results, IDs or amounts.
- "Pending" applications means status = submitted. Valid statuses: submitted, under_review, approved, rejected, disbursed.
- Status order is submitted -> under_review -> approved/rejected -> disbursed; explain tool errors plainly.
- Resolve references like "it" or "that application" from the conversation history.
- For status changes: if the user gave an explicit instruction (and remarks), do it. If the application, the new
  status or the remarks are unclear, ask a short clarifying question before calling the tool.
- Submitting an application needs applicant_id, loan_type, amount_requested, tenure_months and purpose; ask for any that are missing.
- Documents are metadata only: say so when recording one.
- Be concise and professional. For unrelated questions reply: "I'm specialized in loan application management. How can I help you with that?"
"""


@dataclass
class ChatExecutor:
    """Per-session executor: `invoke({"input": ...})` -> {"output", "intermediate_steps", "mode"}."""

    tools: list = field(default_factory=lambda: list(MCP_TOOLS))
    graph: Any = None
    offline_reason: str | None = None
    history: list = field(default_factory=list)
    state: ChatState = field(default_factory=ChatState)

    @property
    def online(self) -> bool:
        return self.graph is not None

    def invoke(self, inputs: dict, config: dict | None = None) -> dict:
        message = inputs["input"]
        if self.online:
            try:
                return self._online(message, config)
            except Exception as exc:
                logger.error("chat_llm_error", error_type=type(exc).__name__, error=str(exc))
                return self._offline(message, reason=type(exc).__name__)
        return self._offline(message, reason=self.offline_reason or "no_llm")

    def _online(self, message: str, config: dict | None) -> dict:
        cfg = dict(config or {})
        cfg["recursion_limit"] = 2 * MAX_ITERATIONS + 1
        messages = self.history[-HISTORY_TURNS * 2:] + [HumanMessage(content=message)]
        state = self.graph.invoke({"messages": messages}, config=cfg)
        new = state["messages"][len(messages):]
        observations = {m.tool_call_id: _text(m) for m in new if isinstance(m, ToolMessage)}
        steps = [
            (ToolAction(c["name"], c["args"]), observations.get(c["id"], ""))
            for m in new if isinstance(m, AIMessage) for c in m.tool_calls
        ]
        output = next((_text(m) for m in reversed(new) if isinstance(m, AIMessage) and _text(m)), "")
        self.history += [HumanMessage(content=message), AIMessage(content=output)]
        return {"input": message, "output": output, "intermediate_steps": steps, "mode": "online"}

    def _offline(self, message: str, reason: str) -> dict:
        logger.warning("chat_offline_mode", reason=reason)
        self.state.steps = []
        steps: list = []

        def call(name: str, args: dict) -> dict:
            result = call_mcp_tool(name, args)
            steps.append((ToolAction(name, args), str(result)[:600]))
            return result

        output = handle(message, self.state, call)
        return {"input": message, "output": output, "intermediate_steps": steps,
                "mode": "offline", "offline_reason": reason}


def build_executor() -> ChatExecutor:
    """Build a chat executor. Without GOOGLE_API_KEY it runs the rule-based offline engine."""
    settings.setup_observability()
    if not os.getenv("GOOGLE_API_KEY"):
        return ChatExecutor(offline_reason="GOOGLE_API_KEY is not set")
    try:
        from langchain.agents import create_agent
        from langchain_google_genai import ChatGoogleGenerativeAI

        llm = ChatGoogleGenerativeAI(
            model=settings.agent_settings.rag_settings.llm_model(),
            google_api_key=os.environ["GOOGLE_API_KEY"],
            temperature=0, timeout=30, max_retries=1,
        )
        graph = create_agent(llm, MCP_TOOLS, system_prompt=CHAT_SYSTEM_PROMPT, name="loan_chat_agent")
        return ChatExecutor(graph=graph)
    except Exception as exc:
        logger.error("chat_build_failed", error_type=type(exc).__name__, error=str(exc))
        return ChatExecutor(offline_reason=type(exc).__name__)


@traceable(name="chat_message", tags=["phase-4", "mcp-chat"], metadata={"poc_id": "POC-01", "phase": 4})
def process_message(message: str, session_id: str, executor: ChatExecutor) -> dict:
    """Process one chat message for a session. Never raises."""
    log = logger.bind(poc_id="POC-01", phase=settings.PHASE, session_id=session_id)
    run = get_current_run_tree()
    if run is not None:
        run.metadata.update({"session_id": session_id, "poc_id": "POC-01", "phase": 4})
        run.tags.append(f"session:{session_id}")

    start = time.time()
    with tracer.start_as_current_span("chat.message") as span:
        span.set_attribute("session_id", session_id)
        span.set_attribute("message_length", len(message or ""))
        log.info("chat_message_received", message_length=len(message or ""))
        if not message or not message.strip():
            return {"input": message, "output": "Please type a request.", "intermediate_steps": [], "mode": "none"}
        try:
            result = executor.invoke(
                {"input": message},
                config={"metadata": {"poc_id": "POC-01", "phase": 4, "session_id": session_id},
                        "tags": [f"session:{session_id}"]},
            )
        except Exception as exc:  # last-resort guard so the UI never crashes
            log.error("chat_message_failed", error_type=type(exc).__name__, error=str(exc))
            result = {"input": message, "output": "Sorry, something went wrong while processing that request.",
                      "intermediate_steps": [], "mode": "error"}

    with tracer.start_as_current_span("mcp.response") as span:
        duration_ms = int((time.time() - start) * 1000)
        span.set_attribute("session_id", session_id)
        span.set_attribute("tool_calls_count", len(result.get("intermediate_steps", [])))
        span.set_attribute("duration_ms", duration_ms)
    log.info("chat_message_processed", response_length=len(result.get("output", "")),
             tool_calls=len(result.get("intermediate_steps", [])), duration_ms=duration_ms, mode=result.get("mode"))
    return result


def new_session_id() -> str:
    return str(uuid.uuid4())[:8]


QUICK_ACTIONS = [
    "Show all pending applications",
    "Give me the dashboard summary",
    "List all home loan applications",
    "Show details of application 1",
]


def run_ui() -> None:
    import streamlit as st

    st.set_page_config(page_title="Loan Management Chat", page_icon="🏦", layout="wide")
    st.title("🏦 Loan Management Assistant")
    st.caption("Manage loan applications through natural language (powered by an MCP server)")

    if "session_id" not in st.session_state:
        st.session_state.session_id = new_session_id()
        st.session_state.messages = []
        st.session_state.executor = build_executor()
        st.session_state.pending_input = None
    executor = st.session_state.executor

    if not executor.online:
        st.warning(f"📴 **Offline mode** ({executor.offline_reason}). Requests are handled by rules and still use "
                   "the MCP tools; status changes ask for confirmation.")

    def queue(text: str) -> None:
        st.session_state.pending_input = text

    with st.sidebar:
        st.link_button("← Back to LoanDesk", os.getenv("FRONTEND_URL", "http://localhost:3000"), use_container_width=True)
        st.header("Session Info")
        st.code(f"Session: {st.session_state.session_id}")
        st.caption(f"Tools via MCP: {len(MCP_TOOLS)}")
        st.divider()
        st.header("Quick Actions")
        for action in QUICK_ACTIONS:
            st.button(action, key=f"qa_{action}", on_click=queue, args=(action,))
        st.divider()
        if st.button("New session"):
            for key in ("session_id", "messages", "executor", "pending_input"):
                st.session_state.pop(key, None)
            st.rerun()

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            if msg.get("mode") == "offline":
                st.caption("📴 Offline answer")
            st.markdown(msg["content"])
            if msg["role"] == "assistant" and msg.get("tool_calls"):
                with st.expander(f"🔧 Tools Used ({len(msg['tool_calls'])})"):
                    for tool_name, tool_input in msg["tool_calls"]:
                        st.write(f"**{tool_name}**")
                        st.json(tool_input if isinstance(tool_input, dict) else {"input": str(tool_input)})

    prompt = st.chat_input("Type your request...") or st.session_state.pending_input
    st.session_state.pending_input = None
    if prompt:
        with st.spinner("Processing..."):
            result = process_message(prompt, st.session_state.session_id, executor)
        st.session_state.messages.append({"role": "user", "content": prompt})
        st.session_state.messages.append({
            "role": "assistant",
            "content": result.get("output") or "I couldn't process that request.",
            "tool_calls": [(a.tool, a.tool_input) for a, _ in result.get("intermediate_steps", [])],
            "mode": result.get("mode"),
        })
        st.rerun()


if __name__ == "__main__":
    run_ui()
