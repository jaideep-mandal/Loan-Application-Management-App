"""Streamlit chat interface for the loan assistant, backed by the MCP server.

Run from the project root: streamlit run mcp_server/chat_interface.py --server.port 8504
"""
from __future__ import annotations

import os
import re
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import structlog  # noqa: E402
import requests  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage  # noqa: E402
from langsmith import traceable  # noqa: E402
from langsmith.run_helpers import get_current_run_tree  # noqa: E402
from opentelemetry import trace  # noqa: E402

from agent import settings as agent_settings  # noqa: E402
from agent.agent import ToolAction, _text  # noqa: E402
from mcp_server import prompt_library, settings  # noqa: E402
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
        if self.state.pending:
            if prompt_library.is_confirmation_reply(message):
                return self._library(message, None)
            self.state.pending = None  # the user moved on; the earlier confirmation lapses
        if (hit := prompt_library.match(message)) and hit[0].kind != prompt_library.AI:
            return self._library(message, hit)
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

    def _recording_call(self, steps: list):
        self.state.steps = []

        def call(name: str, args: dict) -> dict:
            result = call_mcp_tool(name, args)
            steps.append((ToolAction(name, args), str(result)[:600]))
            return result
        return call

    def _library(self, message: str, hit) -> dict:
        """Answer from the prompt library (or a pending confirmation) without calling the LLM."""
        steps: list = []
        call = self._recording_call(steps)
        if hit is None:
            output, kind = handle(message, self.state, call), "confirmation"
        else:
            entry, m = hit
            output, kind = prompt_library.answer(entry, m, message, self.state, call), entry.kind
        logger.info("chat_library_answer", kind=kind, tool_calls=len(steps))
        self.history += [HumanMessage(content=message), AIMessage(content=output)]
        return {"input": message, "output": output, "intermediate_steps": steps, "mode": "library"}

    def _offline(self, message: str, reason: str) -> dict:
        logger.warning("chat_offline_mode", reason=reason)
        steps: list = []
        call = self._recording_call(steps)
        hit = prompt_library.match(message)
        if hit and hit[0].kind == prompt_library.AI:
            ids = re.findall(r"\d+", message)[:2]
            prompts = [f"Show details of application {n}" for n in ids] or ["Give me the dashboard summary"]
            output = ("This request needs the AI model, which is unavailable right now. Here is the data it would use:"
                      "\n\n" + "\n\n".join(handle(p, self.state, call) for p in prompts))
        else:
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


DEFAULT_TITLE = "New chat"
TITLE_MAX = 40


def make_title(message: str) -> str:
    """Short chat name from the first user message, e.g. 'Show all pending applications'."""
    text = " ".join((message or "").split()).rstrip(" ?!.,;:")
    if not text:
        return DEFAULT_TITLE
    text = text[0].upper() + text[1:]
    if len(text) > TITLE_MAX:
        text = text[:TITLE_MAX].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return text


@dataclass
class ChatSession:
    id: str
    executor: ChatExecutor
    title: str = DEFAULT_TITLE
    messages: list = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    titled: bool = False  # True once named from a message or renamed by the user


class SessionStore:
    """Chat sessions kept for the life of the chat server, so they survive page reloads and navigation."""

    def __init__(self, executor_factory=None) -> None:
        self._factory = executor_factory or build_executor
        self._sessions: dict[str, ChatSession] = {}
        self._lock = threading.RLock()
        self.active_id: str | None = None

    def create(self) -> ChatSession:
        session = ChatSession(id=new_session_id(), executor=self._factory())
        with self._lock:
            self._sessions[session.id] = session
            self.active_id = session.id
        return session

    def new_chat(self) -> ChatSession:
        """Open a fresh chat, reusing an existing empty one instead of piling up blank 'New chat' entries."""
        with self._lock:
            session = self._latest_empty() or self.create()
            self.active_id = session.id
        return session

    def get(self, session_id: str | None) -> ChatSession | None:
        return self._sessions.get(session_id) if session_id else None

    def current(self, requested_id: str | None = None) -> ChatSession:
        """The requested session if it exists, else the last active one, else a new one."""
        with self._lock:  # tabs loading at the same time must not each create a blank chat
            session = self.get(requested_id) or self.get(self.active_id) or self._latest_empty() or self.create()
            self.active_id = session.id
        return session

    def _latest_empty(self) -> ChatSession | None:
        return next((s for s in self.list() if not s.messages), None)

    def list(self) -> list[ChatSession]:
        return sorted(self._sessions.values(), key=lambda s: s.updated_at, reverse=True)

    def record(self, session: ChatSession, prompt: str, reply: dict) -> None:
        if not session.titled:
            session.title, session.titled = make_title(prompt), True
        session.messages += [{"role": "user", "content": prompt}, reply]
        session.updated_at = time.time()

    def rename(self, session_id: str, title: str) -> None:
        session = self.get(session_id)
        if session and title.strip():
            session.title, session.titled = title.strip()[:60], True

    def delete(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)
            if self.active_id == session_id:
                remaining = self.list()
                self.active_id = remaining[0].id if remaining else None


@dataclass
class ChatUser:
    email: str
    name: str
    role: str
    token: str


def verify_token(token: str) -> ChatUser | None:
    """Ask the API who the token belongs to; None when it is invalid, expired or from before an API restart."""
    try:
        response = requests.get(f"{agent_settings.api_base_url()}/auth/me",
                                headers={"Authorization": f"Bearer {token}"}, timeout=5)
    except requests.RequestException:
        return None
    if response.status_code != 200:
        return None
    me = response.json()
    return ChatUser(email=me["email"], name=me["name"], role=me["role"], token=token)


class AuthTickets:
    """Sign-ins handed over from LoanDesk. The JWT stays on the server; the URL only carries a random ticket.

    Lives in the chat server process, so restarting the project signs everyone out of the chat too.
    """

    def __init__(self, verify=verify_token) -> None:
        self._verify = verify
        self._tickets: dict[str, ChatUser] = {}

    def sign_in(self, token: str) -> str | None:
        user = self._verify(token)
        if user is None:
            return None
        ticket = uuid.uuid4().hex
        self._tickets[ticket] = user
        return ticket

    def user(self, ticket: str | None) -> ChatUser | None:
        """The ticket's user, re-checked with the API so a restarted or signed-out API ends the chat session."""
        user = self._tickets.get(ticket) if ticket else None
        if user and self._verify(user.token) is None:
            self._tickets.pop(ticket, None)
            return None
        return user

    def sign_out(self, ticket: str | None) -> None:
        self._tickets.pop(ticket or "", None)


class UserChats:
    """Each signed-in user gets their own chat list."""

    def __init__(self, executor_factory=None) -> None:
        self._factory = executor_factory
        self._stores: dict[str, SessionStore] = {}
        self._lock = threading.Lock()

    def for_user(self, email: str) -> SessionStore:
        with self._lock:
            return self._stores.setdefault(email, SessionStore(self._factory))


QUICK_ACTIONS = [
    "Show all pending applications",
    "Give me the dashboard summary",
    "List all home loan applications",
    "Show details of application 1",
]

# Suggested as the user types. Picking a library prompt answers it without the LLM unless it is an AI prompt.
PROMPT_BANK = list(dict.fromkeys(QUICK_ACTIONS + prompt_library.prompts()))
APPLICATION_TEMPLATES = prompt_library.templates()
EXAMPLE_TEMPLATES = {e.text for e in prompt_library.LIBRARY if "{n}" in e.text and e.kind != prompt_library.ACTION}
MAX_SUGGESTIONS = 4


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9_]+", text.lower()) if len(w) > 1 or w.isdigit()}


def suggest_prompts(typed: str, limit: int = MAX_SUGGESTIONS) -> list[str]:
    """Saved prompts that best match partially typed text; the default quick actions when nothing is typed."""
    typed = " ".join((typed or "").split())
    if not typed:
        return QUICK_ACTIONS[:limit]
    lowered = typed.lower()
    query = _words(typed)
    number = re.search(r"\d+", typed)
    if typed.isdigit():  # a bare application number: offer its actions, safest first
        return [t.format(n=typed) for t in APPLICATION_TEMPLATES][:limit]
    candidates = list(PROMPT_BANK)
    if number:
        candidates = [t.format(n=number.group()) for t in APPLICATION_TEMPLATES] + candidates
    else:  # show read-only per-application prompts as examples; data changes wait for a number
        candidates += [t.format(n=1) for t in APPLICATION_TEMPLATES if t in EXAMPLE_TEMPLATES]
    last = lowered.split()[-1]  # may be half typed, so it also matches words it begins
    scored = []
    for order, prompt in enumerate(candidates):
        text = prompt.lower()
        target = _words(prompt)
        hits = len(query & target) + (last not in target and any(w.startswith(last) for w in target))
        overlap = hits / len(query) if query else 0.0
        score = overlap + 0.6 * (lowered in text) + 0.4 * text.startswith(lowered)
        score += 0.3 * SequenceMatcher(None, lowered, text).ratio()
        if hits or lowered in text:
            scored.append((-score, order, prompt))
    scored.sort()
    return list(dict.fromkeys(p for _, _, p in scored))[:limit]


def _relative(ts: float) -> str:
    minutes = int((time.time() - ts) // 60)
    if minutes < 1:
        return "just now"
    if minutes < 60:
        return f"{minutes} min ago"
    return f"{minutes // 60} h ago"


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


# Watches Streamlit's chat box (which has no per-keystroke events) and reports what is typed, debounced.
# `data.clear` changes when a suggestion is sent, which empties the half-typed draft.
TYPING_WATCHER_JS = """
export default function ({ data, setStateValue }) {
  const w = window;
  const send = (value) => {
    if (value !== w.__chatTyped) { w.__chatTyped = value; setStateValue("typed", value); }
  };
  let area = null, timer = null;
  const onInput = (e) => { clearTimeout(timer); timer = setTimeout(() => send(e.target.value), 250); };
  const attach = () => {
    const found = document.querySelector('[data-testid="stChatInputTextArea"]');
    if (found && found !== area) {
      area?.removeEventListener("input", onInput);
      area = found;
      area.addEventListener("input", onInput);
    }
    if (area && area.value === "" && w.__chatTyped) send("");  // the box empties itself after sending
  };
  attach();
  if (area && data?.clear && data.clear !== w.__chatCleared) {
    w.__chatCleared = data.clear;
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(area, "");
    area.dispatchEvent(new Event("input", { bubbles: true }));
  }
  const observer = new MutationObserver(attach);
  observer.observe(document.body, { childList: true, subtree: true });
  return () => { observer.disconnect(); area?.removeEventListener("input", onInput); clearTimeout(timer); };
}
"""

# Sends the browser to `data.url` in the same tab (used for sign-in and sign-out).
REDIRECT_JS = """
export default function ({ data }) {
  if (data?.url) window.location.replace(data.url);
}
"""

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
SIDEBAR_CSS = """
<style>
a.ld-nav { display: block; text-align: center; padding: .45rem .75rem; border-radius: .5rem; text-decoration: none;
  border: 1px solid rgba(128,128,128,.35); color: inherit !important; font-size: .9rem; margin-bottom: .25rem; }
a.ld-nav:hover { border-color: #4f46e5; color: #4f46e5 !important; }
/* Compact sidebar so more fits above the fold on a laptop screen. */
[data-testid="stSidebarHeader"] { height: 2.5rem; padding-top: .5rem; padding-bottom: 0; }
[data-testid="stSidebarUserContent"] { padding-bottom: 0 !important; }
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] { gap: .6rem; }
/* Account footer stays pinned to the bottom of the sidebar, so Sign out never needs scrolling. */
[data-testid="stLayoutWrapper"]:has(> .st-key-ld_account) { position: sticky; bottom: 0; z-index: 5; }
.st-key-ld_account { background: #eef4f7;
  margin-top: .25rem; padding: .6rem 0 .75rem; border-top: 1px solid rgba(128,128,128,.25); }
</style>
"""


def run_ui() -> None:
    import streamlit as st

    st.set_page_config(page_title="Loan Management Chat", page_icon="🏦", layout="wide")

    @st.cache_resource
    def get_auth() -> AuthTickets:  # sign-ins and chats live until the chat server stops
        return AuthTickets()

    @st.cache_resource
    def get_chats() -> UserChats:
        return UserChats()

    @st.cache_resource
    def typing_watcher():
        from streamlit.components.v2 import component

        return component("loandesk_typing_watcher", js=TYPING_WATCHER_JS)

    @st.cache_resource
    def redirector():
        from streamlit.components.v2 import component

        return component("loandesk_redirect", js=REDIRECT_JS)

    def redirect(url: str, message: str) -> None:
        st.info(message)
        redirector()(key="redirect", data={"url": url})
        st.stop()

    auth = get_auth()
    if st.session_state.pop("signing_out", False):  # also clears LoanDesk's stored sign-in
        redirect(f"{FRONTEND_URL}/login?logout=1", "Signing you out…")
    if token := st.query_params.get("token"):  # arriving from LoanDesk: swap the JWT for a ticket
        del st.query_params["token"]
        if ticket := auth.sign_in(token):
            st.query_params["a"] = ticket
    ticket = st.query_params.get("a")
    user = auth.user(ticket)
    if user is None:
        redirect(f"{FRONTEND_URL}/login?next=chat", "Please sign in to LoanDesk to use the assistant. Redirecting…")

    store = get_chats().for_user(user.email)
    session = store.current(st.query_params.get("s"))
    if st.query_params.get("s") != session.id:
        st.query_params["s"] = session.id
    st.session_state.setdefault("pending_input", None)
    st.session_state.setdefault("clear_draft", 0)

    def queue(text: str) -> None:
        st.session_state.pending_input = text
        st.session_state.clear_draft += 1

    @st.fragment
    def quick_actions() -> None:
        # A fragment, so typing reruns only this panel and never interrupts an answer being generated.
        typed = typing_watcher()(key="typing", data={"clear": st.session_state.clear_draft},
                                 on_typed_change=lambda: None).typed or ""
        suggestions = suggest_prompts(typed)
        st.subheader("Suggested prompts" if typed.strip() else "Quick actions")
        if typed.strip() and not suggestions:
            st.caption("No saved prompt matches yet. Press Enter to ask it anyway.")
        for action in suggestions:
            if st.button(action, key=f"qa_{action}", use_container_width=True):
                queue(action)
                st.rerun()

    def open_session(session_id: str) -> None:
        store.active_id = session_id
        st.query_params["s"] = session_id

    def new_chat() -> None:
        open_session(store.new_chat().id)

    def delete_chat(session_id: str) -> None:
        store.delete(session_id)
        open_session(store.current().id)

    def rename_chat(session_id: str) -> None:
        store.rename(session_id, st.session_state.get(f"rename_{session_id}", ""))

    def sign_out() -> None:
        auth.sign_out(ticket)
        st.session_state.signing_out = True

    with st.sidebar:
        st.markdown(SIDEBAR_CSS + f'<a class="ld-nav" href="{FRONTEND_URL}/dashboard" target="_self">'
                    "← Back to LoanDesk</a>", unsafe_allow_html=True)
        st.button("➕ New chat", on_click=new_chat, use_container_width=True, type="secondary")
        st.subheader("Chats")
        for item in store.list():
            st.button(
                f"💬 {item.title}",
                key=f"open_{item.id}",
                on_click=open_session,
                args=(item.id,),
                use_container_width=True,
                type="primary" if item.id == session.id else "tertiary",
                help=f"Last active {_relative(item.updated_at)} · {_plural(len(item.messages) // 2, 'question')}",
            )
        with st.expander("Manage this chat"):
            st.text_input("Rename", value=session.title, key=f"rename_{session.id}",
                          on_change=rename_chat, args=(session.id,))
            st.button("🗑️ Delete chat", on_click=delete_chat, args=(session.id,), use_container_width=True)
        st.divider()
        quick_actions()
        st.caption(f"Tools via MCP: {len(MCP_TOOLS)} · Chats are kept until the app is stopped")
        with st.container(key="ld_account"):
            st.caption(f"Signed in as **{user.name}**", help=user.email)
            st.button("↪ Sign out", on_click=sign_out, use_container_width=True)

    executor = session.executor
    st.title("🏦 Loan Management Assistant")
    st.caption(f"**{session.title}** · Manage loan applications through natural language (powered by an MCP server)")

    if not executor.online:
        st.warning(f"📴 **Offline mode** ({executor.offline_reason}). Requests are handled by rules and still use "
                   "the MCP tools; status changes ask for confirmation.")

    for msg in session.messages:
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
            result = process_message(prompt, session.id, executor)
        store.record(session, prompt, {
            "role": "assistant",
            "content": result.get("output") or "I couldn't process that request.",
            "tool_calls": [(a.tool, a.tool_input) for a, _ in result.get("intermediate_steps", [])],
            "mode": result.get("mode"),
        })
        st.rerun()


if __name__ == "__main__":
    run_ui()
