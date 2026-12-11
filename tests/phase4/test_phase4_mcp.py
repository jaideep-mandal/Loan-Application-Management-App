from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage

from mcp_server import chat_interface, mcp_app, prompt_library
from mcp_server.chat_interface import MCP_TOOLS, ChatExecutor, new_session_id, process_message
from mcp_server.chat_router import ChatState, _parse_submit, handle
from mcp_server.mcp_client import call_mcp_tool, list_mcp_tools

TOOL_NAMES = {
    "submit_loan_application", "get_application_details", "update_application_status",
    "list_applications_by_filter", "get_dashboard_summary", "upload_document_metadata",
}


@pytest.fixture
def offline_executor(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    return chat_interface.build_executor()


def test_server_exposes_six_tools():
    assert {t.name for t in list_mcp_tools()} == TOOL_NAMES
    assert {t.name for t in MCP_TOOLS} == TOOL_NAMES


def test_tools_have_descriptions_and_schemas():
    for t in list_mcp_tools():
        assert t.description
        assert t.input_schema.get("properties") is not None


def test_missing_application_returns_error_dict(running_api):
    res = mcp_app.get_application_details(application_id=999999)
    assert "error" in res


def test_unreachable_api_returns_error(monkeypatch):
    monkeypatch.setenv("API_BASE_URL", "http://127.0.0.1:1/api/v1")
    res = mcp_app.get_dashboard_summary()
    assert "error" in res


def test_protocol_error_is_returned_not_raised():
    assert "error" in call_mcp_tool("get_application_details", {})
    assert "error" in call_mcp_tool("no_such_tool", {})


def test_dashboard_via_mcp(running_api):
    res = call_mcp_tool("get_dashboard_summary", {})
    assert "error" not in res and "total_applications" in str(res)


def test_filter_via_mcp(running_api):
    res = call_mcp_tool("list_applications_by_filter", {"status": "submitted"})
    assert "error" not in res


def test_empty_message(offline_executor):
    out = process_message("   ", "s1", offline_executor)
    assert out["output"] and out["intermediate_steps"] == []


def test_session_id_format():
    sid = new_session_id()
    assert len(sid) == 8 and sid != new_session_id()


@pytest.mark.parametrize("message, title", [
    ("show all pending applications?", "Show all pending applications"),
    ("   ", "New chat"),
    ("Which home loans over fifty lakh are still waiting for a decision",
     "Which home loans over fifty lakh are…"),
])
def test_make_title(message, title):
    assert chat_interface.make_title(message) == title


def test_session_store_resumes_and_names_sessions():
    store = chat_interface.SessionStore(executor_factory=ChatExecutor)
    first = store.current()
    assert store.current() is first                       # returning without an id resumes the active chat
    assert store.current("unknown") is first              # stale id (e.g. after restart) falls back

    store.record(first, "give me the dashboard summary", {"role": "assistant", "content": "ok"})
    store.record(first, "now list home loans", {"role": "assistant", "content": "ok"})
    assert first.title == "Give me the dashboard summary"  # named from the first message only

    second = store.new_chat()
    assert store.new_chat() is second                     # an empty chat is reused, not duplicated
    assert store.current() is second and store.current(first.id) is first
    store.rename(second.id, "  Karan follow-up ")
    assert second.title == "Karan follow-up"

    store.delete(first.id)
    assert store.get(first.id) is None and store.current() is second


def test_concurrent_first_loads_share_one_chat():
    import time
    from concurrent.futures import ThreadPoolExecutor

    def slow_executor():  # widens the window in which unlocked loads would each create a chat
        time.sleep(0.05)
        return ChatExecutor()

    store = chat_interface.SessionStore(executor_factory=slow_executor)
    with ThreadPoolExecutor(8) as pool:
        sessions = list(pool.map(lambda _: store.current(), range(8)))
    assert len(store.list()) == 1 and all(s is sessions[0] for s in sessions)



def test_chat_sign_in_tickets():
    valid = {"good": chat_interface.ChatUser("priya@x.com", "Priya", "loan_officer", "good")}
    auth = chat_interface.AuthTickets(verify=valid.get)
    assert auth.sign_in("bad") is None
    ticket = auth.sign_in("good")
    assert ticket != "good" and auth.user(ticket).name == "Priya"   # the URL carries a ticket, not the JWT
    assert auth.user(None) is None and auth.user("unknown") is None

    valid.clear()                                                   # API restarted: token no longer accepted
    assert auth.user(ticket) is None

    valid["good"] = chat_interface.ChatUser("priya@x.com", "Priya", "loan_officer", "good")
    ticket = auth.sign_in("good")
    auth.sign_out(ticket)
    assert auth.user(ticket) is None


def test_each_user_has_their_own_chats():
    chats = chat_interface.UserChats(executor_factory=ChatExecutor)
    priya, karan = chats.for_user("priya@x.com"), chats.for_user("karan@x.com")
    assert chats.for_user("priya@x.com") is priya and priya is not karan
    assert priya.current().id != karan.current().id

@pytest.mark.parametrize("typed, first", [
    ("pend", "Show all pending applications"),
    ("dash", "Give me the dashboard summary"),
    ("rej", "Show all rejected applications"),         # half-typed last word
    ("12", "Show details of application 12"),          # bare number: safest action first
    ("approve 7", "Approve application 7"),
])
def test_suggest_prompts_follow_typing(typed, first):
    assert chat_interface.suggest_prompts(typed)[0] == first


def test_suggest_prompts_defaults_and_no_match():
    assert chat_interface.suggest_prompts("  ") == chat_interface.QUICK_ACTIONS
    assert chat_interface.suggest_prompts("xqzv") == []
    assert len(chat_interface.suggest_prompts("application")) == chat_interface.MAX_SUGGESTIONS


AI_PROMPTS = {e.text for e in prompt_library.LIBRARY if e.kind == prompt_library.AI}


def fake_tool(name, args):
    if name == "get_dashboard_summary":
        return {"total_applications": 4, "total_amount_requested": 1_000_000.0,
                "by_status": {"submitted": 1, "under_review": 1, "approved": 1, "rejected": 1, "disbursed": 0},
                "by_loan_type": {"personal": 2, "home": 1, "auto": 1}}
    if name == "list_applications_by_filter":
        items = [{"id": i, "loan_type": t, "amount_requested": a, "status": s, "submitted_at": d,
                  "applicant": {"name": f"Applicant {i}"}}
                 for i, t, a, s, d in [(1, "home", 600000, "submitted", "2026-01-05T10:00:00"),
                                       (2, "personal", 150000, "under_review", "2026-02-01T10:00:00")]]
        return {"items": items, "total_count": len(items), "page": 1, "limit": args.get("limit")}
    if name == "get_application_details":
        return {"id": args["application_id"], "loan_type": "home", "amount_requested": 600000, "status": "submitted"}
    return {"id": args.get("application_id", 9), "status": args.get("new_status", "submitted"), "message": "Done"}


class NoLLM:
    def invoke(self, *_a, **_k):
        raise AssertionError("the LLM must not be called for library prompts")


class EchoLLM:
    def __init__(self):
        self.calls = 0

    def invoke(self, payload, config=None):
        self.calls += 1
        return {"messages": payload["messages"] + [AIMessage(content="LLM answer")]}


@pytest.fixture
def library_executor(monkeypatch):
    monkeypatch.setattr(chat_interface, "call_mcp_tool", fake_tool)
    return ChatExecutor(graph=NoLLM())


LIBRARY_PROMPTS = [p for p in chat_interface.PROMPT_BANK if p not in AI_PROMPTS] + [
    t.format(n=3) for t in chat_interface.APPLICATION_TEMPLATES if t not in AI_PROMPTS]


@pytest.mark.parametrize("prompt", LIBRARY_PROMPTS)
def test_library_prompts_answer_without_llm(prompt, library_executor):
    out = library_executor.invoke({"input": prompt})
    assert out["mode"] == "library"
    assert out["output"] and "⚠️" not in out["output"]
    assert library_executor.history[-2].content == prompt  # kept as context for later LLM turns


@pytest.mark.parametrize("prompt", sorted(AI_PROMPTS) + ["Is application 3 a good loan to approve?"])
def test_ai_and_free_form_prompts_use_llm(prompt, monkeypatch):
    monkeypatch.setattr(chat_interface, "call_mcp_tool", fake_tool)
    llm = EchoLLM()
    out = ChatExecutor(graph=llm).invoke({"input": prompt.replace("{n}", "3")})
    assert llm.calls == 1 and out["mode"] == "online" and out["output"] == "LLM answer"


@pytest.mark.parametrize("prompt, tools", [
    ("Compare applications 1 and 2", ["get_application_details", "get_application_details"]),
    ("Summarise any concerns in the current pipeline", ["get_dashboard_summary"]),
])
def test_ai_prompt_without_llm_shows_its_data(prompt, tools, monkeypatch):
    monkeypatch.setattr(chat_interface, "call_mcp_tool", fake_tool)
    out = ChatExecutor(offline_reason="no_llm").invoke({"input": prompt})
    assert "AI model" in out["output"] and [a.tool for a, _ in out["intermediate_steps"]] == tools


@pytest.mark.parametrize("text, expected", [
    ("  how many applications are PENDING ?? ", "How many applications are pending?"),
    ("Approve application 42.", "Approve application {n}"),
    ("show the 3 largest applications", "Show the 5 largest applications"),
    ("How many rejected auto loans are there?", "How many approved home loans are there?"),
    ("how many applications are pending right now", None),
    ("approve application 4 because income verified", None),
])
def test_library_exact_match(text, expected):
    hit = prompt_library.match(text)
    assert (hit[0].text if hit else None) == expected


def test_library_data_answers_use_live_data(library_executor):
    assert "**1** application(s) are pending" in library_executor.invoke({"input": "How many applications are pending?"})["output"]
    assert "50%" in library_executor.invoke({"input": "What is the approval rate?"})["output"]
    largest = library_executor.invoke({"input": "Show the 2 largest applications"})["output"]
    assert largest.index("#1") < largest.index("#2")


def test_library_write_is_confirmed_without_llm(library_executor, monkeypatch):
    calls = []
    monkeypatch.setattr(chat_interface, "call_mcp_tool", lambda n, a: calls.append(n) or fake_tool(n, a))
    out = library_executor.invoke({"input": "Approve application 3"})
    assert "Please confirm" in out["output"] and calls == []
    out = library_executor.invoke({"input": "yes"})
    assert calls == ["update_application_status"] and out["mode"] == "library"


def test_pending_confirmation_lapses_when_user_moves_on(library_executor):
    library_executor.invoke({"input": "Reject application 3"})
    library_executor.invoke({"input": "Give me the dashboard summary"})
    assert library_executor.state.pending is None


def test_offline_executor_when_no_key(offline_executor):
    assert not offline_executor.online


def test_offline_dashboard_uses_mcp_tool(offline_executor, running_api):
    out = process_message("dashboard please", "s2", offline_executor)
    assert out["mode"] == "offline"
    assert [a.tool for a, _ in out["intermediate_steps"]] == ["get_dashboard_summary"]


def test_offline_filter_and_details(offline_executor, running_api):
    out = process_message("Show all pending applications", "s3", offline_executor)
    assert out["intermediate_steps"][0][0].tool == "list_applications_by_filter"
    out = process_message("Show details of application 1", "s3", offline_executor)
    assert out["intermediate_steps"][0][0].tool == "get_application_details"


def test_status_change_requires_confirmation_and_cancel(offline_executor, running_api):
    ex = offline_executor
    out = process_message("Show details of application 1", "s4", ex)
    out = process_message("Approve it", "s4", ex)
    assert out["intermediate_steps"] == []
    assert ex.state.pending is not None
    out = process_message("no", "s4", ex)
    assert ex.state.pending is None
    assert all(a.tool != "update_application_status" for a, _ in out["intermediate_steps"])


def test_confirmed_status_change_calls_tool():
    calls = []

    def call(name, args):
        calls.append((name, args))
        return {"id": 7, "status": args.get("new_status", "approved")}

    st = ChatState(last_application_id=7)
    handle("Approve it", st, call)
    assert calls == []
    handle("yes", st, call)
    assert calls and calls[0][0] == "update_application_status" and calls[0][1]["application_id"] == 7


def test_submit_parsing():
    msg = "submit a personal loan of 200000 for 24 months for applicant 1 for travel"
    fields = _parse_submit(msg, msg)
    assert fields.get("loan_type") == "personal"
    assert fields.get("amount_requested") == 200000
    assert fields.get("tenure_months") == 24
    assert fields.get("purpose") == "travel"


def test_out_of_scope_redirect(offline_executor):
    out = process_message("What is the capital of France?", "s5", offline_executor)
    assert "loan" in out["output"].lower()


def test_executor_never_raises():
    class Boom(ChatExecutor):
        def invoke(self, inputs, config=None):
            raise RuntimeError("x")

    out = process_message("hi", "s6", Boom())
    assert out["mode"] == "error"


def test_tool_span_emitted(running_api):
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        pytest.skip("SDK tracer provider not configured")
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    mcp_app.get_dashboard_summary()
    spans = [s for s in exporter.get_finished_spans() if s.name == "mcp.tool_invoke"]
    assert spans and spans[0].attributes["mcp.tool_name"] == "get_dashboard_summary"


def test_session_id_in_logs(offline_executor, caplog):
    import logging

    with caplog.at_level(logging.INFO):
        process_message("   ", "sess-xyz", offline_executor)
    assert "sess-xyz" in caplog.text


def test_live_llm_selects_tool(live_llm, running_api):
    # Free-form wording on purpose: exact prompt-library questions are answered without Gemini.
    out = process_message("Could you summarise the overall loan pipeline numbers for me?", "live1",
                          chat_interface.build_executor())
    assert out["mode"] == "online"
    assert any(a.tool == "get_dashboard_summary" for a, _ in out["intermediate_steps"])
