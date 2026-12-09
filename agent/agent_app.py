"""Streamlit UI for the Phase 3 loan agent.

Run from the project root: streamlit run agent/agent_app.py --server.port 8503
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

from agent.agent import build_agent, run_agent  # noqa: E402

st.set_page_config(page_title="Loan Agent", page_icon="🤖", layout="wide")
st.title("🤖 Loan Application Agent")
st.caption("Combines live application data (Phase 1 API) with the policy manual (Phase 2 RAG).")

SAMPLES = [
    "What is the status of application 1?",
    "How many applications are under review?",
    "What is the current pipeline status?",
    "What documents are needed for a home loan?",
    "What is the status of application 1 and what documents are needed for a home loan?",
    "What is the credit score of applicant 1?",
]

st.session_state.setdefault("agent_messages", [])
st.session_state.setdefault("agent_pending", None)

if "executor" not in st.session_state:
    with st.spinner("Starting agent..."):
        st.session_state.executor = build_agent()
executor = st.session_state.executor

if not executor.online:
    st.warning(
        f"📴 **Offline mode** ({executor.offline_reason}). Questions are routed to the same tools by "
        "rules instead of Gemini; live data and saved policy answers still work."
    )


def ask(q: str) -> None:
    st.session_state.agent_pending = q


def render_steps(steps) -> None:
    with st.expander(f"🔧 Tools used ({len(steps)})"):
        for action, observation in steps:
            st.markdown(f"**{action.tool}** — `{action.tool_input}`")
            st.text(observation[:600])


messages = st.session_state.agent_messages
for message in messages:
    with st.chat_message(message["role"]):
        if message.get("mode") == "offline":
            st.caption("📴 Offline answer (rule-based tool routing)")
        st.markdown(message["content"])
        if message.get("steps"):
            render_steps(message["steps"])

with st.sidebar:
    st.header("Sample Questions")
    for q in SAMPLES:
        st.button(q, key=f"sample_{q}", on_click=ask, args=(q,))
    if st.button("Clear conversation"):
        st.session_state.agent_messages = []
        st.rerun()

question = st.chat_input("Ask about an application, the pipeline, or loan policy...") or st.session_state.agent_pending
st.session_state.agent_pending = None

if question:
    with st.spinner("Thinking..."):
        result = run_agent(question, executor)
    messages.append({"role": "user", "content": question})
    messages.append(
        {
            "role": "assistant",
            "content": result["output"] or "I couldn't produce an answer. Please rephrase your question.",
            "steps": result["intermediate_steps"],
            "mode": result.get("mode"),
        }
    )
    st.rerun()
