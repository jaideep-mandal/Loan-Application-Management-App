"""Streamlit chat UI for the loan application RAG assistant.

Run from the project root: streamlit run rag/chatbot.py --server.port 8502
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

from rag import offline  # noqa: E402
from rag.rag_chain import answer_question, build_components  # noqa: E402

st.set_page_config(page_title="Loan Application Assistant", page_icon="🏦", layout="wide")
st.title("🏦 Loan Application Assistant")
st.caption(
    "Ask questions about our loan application process, eligibility, and documentation requirements."
)

SAMPLE_QUESTIONS = offline.suggested_questions()

st.session_state.setdefault("messages", [])
st.session_state.setdefault("pending_question", None)

if "retriever" not in st.session_state:
    try:
        with st.spinner("Loading knowledge base..."):
            retriever, generator = build_components()
        st.session_state.retriever = retriever
        st.session_state.generator = generator
        st.session_state.offline_reason = None
    except Exception as exc:
        st.session_state.retriever = None
        st.session_state.generator = None
        st.session_state.offline_reason = str(exc)

if st.session_state.get("offline_reason"):
    st.warning(
        "📴 **Offline mode** — AI answers are unavailable "
        f"({st.session_state.offline_reason}). Replying with saved answers and current application data. "
        "Pick one of the suggested questions for best results."
    )


def render_sources(sources, label):
    with st.expander(label):
        for i, src in enumerate(sources, 1):
            st.text(f"Source {i}: {src}...")


def ask(q: str) -> None:
    st.session_state.pending_question = q


def on_pick() -> None:
    picked = st.session_state.get("quick_find")
    if picked:
        ask(picked)
    st.session_state.quick_find = None


messages = st.session_state.messages
for i, message in enumerate(messages):
    with st.chat_message(message["role"]):
        if message.get("offline"):
            st.caption("📴 Offline answer (saved answers + current application data)")
        st.markdown(message["content"])
        if message["role"] == "assistant" and message.get("sources"):
            render_sources(message["sources"], "📄 Source Excerpts")
        if message.get("choices") and i == len(messages) - 1:
            st.write("**Choose one of these questions:**")
            for j, choice in enumerate(message["choices"]):
                st.button(choice, key=f"choice_{i}_{j}", on_click=ask, args=(choice,))

with st.sidebar:
    st.header("Sample Questions")
    for q in SAMPLE_QUESTIONS:
        st.button(q, key=f"side_{q}", on_click=ask, args=(q,))
    if st.button("Clear conversation"):
        st.session_state.messages = []
        st.rerun()

st.selectbox(
    "🔎 Start typing to find a question",
    options=offline.question_bank(),
    index=None,
    accept_new_options=False,
    placeholder="e.g. documents home loan, credit score, EMI…",
    key="quick_find",
    on_change=on_pick,
)

typed = st.chat_input("Ask about loan application process...")
question = typed or st.session_state.pending_question
st.session_state.pending_question = None

if question:
    with st.spinner("Searching knowledge base..."):
        if st.session_state.retriever is None:
            result = offline.answer_offline(question)
        else:
            result = answer_question(
                question,
                None,
                st.session_state.retriever,
                generator=st.session_state.generator,
                offline_fallback=True,
            )

    is_offline = result.get("mode") == "offline"
    choices = []
    if is_offline:
        no_match = result["answer"] == offline.NO_MATCH
        fell_back = st.session_state.retriever is not None
        if no_match:
            choices = offline.match_questions(question, 3) or offline.suggested_questions()
        elif fell_back:
            choices = offline.suggested_questions()
    messages.append({"role": "user", "content": question})
    messages.append(
        {
            "role": "assistant",
            "content": result["answer"],
            "sources": result["source_documents"],
            "offline": is_offline,
            "choices": choices,
        }
    )
    st.rerun()
