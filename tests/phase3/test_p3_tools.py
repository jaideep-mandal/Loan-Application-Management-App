"""Phase 3 tool, context and agent tests. API-dependent tests skip when the backend is down."""
from __future__ import annotations

import importlib

import pytest

from agent import tools as agent_tools
from agent.prompts import LOAN_AGENT_SYSTEM_PROMPT

EXPECTED = {"get_application_details", "list_applications", "get_dashboard_summary",
            "search_loan_policy", "get_applicant_details"}


# ---- Tool definition (TC-01-P3-TOOL-01..04) ----
def test_tool_schema_valid():
    assert {t.name for t in agent_tools.ALL_TOOLS} == EXPECTED
    for t in agent_tools.ALL_TOOLS:
        assert t.name and len(t.description) > 10


def test_tools_registered_in_agent(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    from agent.agent import build_agent

    assert EXPECTED.issubset({t.name for t in build_agent().tools})


def test_tool_description_present():
    desc = agent_tools.get_application_details.description
    assert len(desc) >= 50
    assert any(i in desc.lower() for i in ["use this", "when the user", "use when"])


def test_tool_input_validation(monkeypatch):
    monkeypatch.setenv("API_BASE_URL", "http://localhost:9/api/v1")
    assert isinstance(agent_tools.get_application_details.invoke("1"), str)
    assert "not a valid" in agent_tools.get_application_details.invoke("abc; DROP TABLE")


# ---- Tool execution (TC-01-P3-EXEC-01..06) ----
def test_get_application_tool_returns_data(running_api):
    result = agent_tools.get_application_details.invoke("1")
    assert "Application ID" in result or "not found" in result.lower()
    if "Application ID" in result:
        assert "Loan Type" in result and "Status" in result


def test_list_applications_tool_filters_correctly(running_api):
    result = agent_tools.list_applications.invoke({"status": "submitted", "loan_type": ""})
    assert "submitted" in result or "No applications found" in result
    assert "No applications found" in agent_tools.list_applications.invoke(
        {"status": "disbursed", "loan_type": "auto"}
    ) or "Found" in result


def test_dashboard_tool_returns_summary(running_api):
    assert "Dashboard Summary" in agent_tools.get_dashboard_summary.invoke({})


def test_search_policy_tool_returns_answer(monkeypatch):
    monkeypatch.setattr(agent_tools, "_policy_components", {})
    result = agent_tools.search_loan_policy.invoke("What documents are required for a personal loan?")
    assert len(result) > 20 and "proof" in result.lower()


def test_get_application_tool_handles_404(running_api):
    result = agent_tools.get_application_details.invoke("99999")
    assert "not found" in result.lower()


def test_applicant_tool_returns_data_or_not_found(running_api):
    assert "Applicant" in agent_tools.get_applicant_details.invoke("99999")


def test_api_unavailable_handled(monkeypatch):
    monkeypatch.setenv("API_BASE_URL", "http://localhost:9999/api/v1")
    importlib.reload(agent_tools)
    result = agent_tools.get_application_details.invoke("1")
    assert "unavailable" in result.lower()
    for name in ("list_applications", "get_dashboard_summary", "get_applicant_details"):
        t = getattr(agent_tools, name)
        out = t.invoke({}) if name == "get_dashboard_summary" else t.invoke({"applicant_id": "1"} if "applicant" in name else {})
        assert "unavailable" in out.lower()


# ---- Context management (TC-01-P3-CTX-01..04) ----
def test_system_prompt_contains_context():
    p = LOAN_AGENT_SYSTEM_PROMPT.lower()
    assert "loan" in p and "assistant" in p and "when" in p and len(p) > 200
    assert "specialized in loan application management" in p
    for name in EXPECTED:
        assert name in LOAN_AGENT_SYSTEM_PROMPT


def test_long_response_summarized(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    from agent.summarizer import summarize_text

    text = "Application data: " + ("ID: 1, Status: submitted, Amount: 100000. " * 100)
    assert len(text) > 2000
    summary = summarize_text(text)
    assert 0 < len(summary) < len(text)


def test_short_response_not_summarized():
    text = "Application 1: Personal loan, ₹100,000, Status: Approved"
    assert agent_tools._summarize_if_long(text) == text


def test_summarize_span_has_lengths(monkeypatch):
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    import agent.summarizer as summarizer

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(summarizer, "tracer", provider.get_tracer("t"))
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    summarizer.summarize_text("Status: submitted. " * 200)
    span = next(s for s in exporter.get_finished_spans() if s.name == "agent.summarize")
    assert span.attributes["summarize.input_length"] > span.attributes["summarize.output_length"] > 0


def test_long_list_triggers_summarizer(monkeypatch):
    calls = []
    import agent.summarizer as summarizer

    monkeypatch.setattr(summarizer, "summarize_text", lambda t: calls.append(len(t)) or "short")
    assert agent_tools._summarize_if_long("x" * 2500) == "short" and calls == [2500]


def test_prompt_template_renders_correctly():
    from langchain_core.prompts import PromptTemplate

    prompt = PromptTemplate.from_template(
        LOAN_AGENT_SYSTEM_PROMPT + "\nTools: {tools}\nTool names: {tool_names}\nInput: {input}\n{agent_scratchpad}"
    )
    assert "test question" in prompt.format(
        tools="t", tool_names="n", input="test question", agent_scratchpad=""
    )


# ---- Offline router + agent (no key needed) ----
@pytest.mark.parametrize(
    "question,expected",
    [
        ("What is the status of application 5?", ["get_application_details"]),
        ("What is the credit score of applicant 3?", ["get_applicant_details"]),
        ("How many applications are under review?", ["list_applications"]),
        ("What is the current pipeline status?", ["get_dashboard_summary"]),
        ("What documents are needed for a home loan?", ["search_loan_policy"]),
        ("Status of application 5 and what does the policy say about home loan documents?",
         ["get_application_details", "search_loan_policy"]),
        ("What is the capital of France?", []),
    ],
)
def test_offline_router_selects_tools(question, expected):
    from agent.offline_router import plan_tools

    assert [name for name, _ in plan_tools(question)] == expected


def test_offline_agent_policy_only_makes_no_api_calls(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(agent_tools, "_policy_components", {})
    monkeypatch.setattr(
        agent_tools, "_call_api", lambda *a, **k: pytest.fail("API must not be called for policy questions")
    )
    from agent.agent import build_agent, run_agent

    result = run_agent("What documents are needed for a home loan?", build_agent())
    assert [a.tool for a, _ in result["intermediate_steps"]] == ["search_loan_policy"]
    assert result["mode"] == "offline" and "document" in result["output"].lower()


def test_agent_declines_out_of_scope(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    from agent.agent import build_agent, run_agent

    result = run_agent("Who won the cricket world cup?", build_agent())
    assert "specialized in loan application management" in result["output"]
    assert result["intermediate_steps"] == []


def test_agent_survives_llm_failure(monkeypatch):
    from agent.agent import LoanAgentExecutor

    class Boom:
        def invoke(self, *a, **k):
            raise ConnectionError("down")

    result = LoanAgentExecutor(graph=Boom()).invoke({"input": "What is the capital of France?"})
    assert result["mode"] == "offline" and result["output"]


def test_agent_online_extracts_steps_from_messages():
    from langchain_core.messages import AIMessage, ToolMessage

    from agent.agent import LoanAgentExecutor

    class FakeGraph:
        def invoke(self, state, config=None):
            return {"messages": [
                AIMessage(content="", tool_calls=[{"name": "get_dashboard_summary", "args": {}, "id": "c1"}]),
                ToolMessage(content="Dashboard Summary: Total 1", tool_call_id="c1"),
                AIMessage(content=[{"type": "text", "text": "There is 1 application."}]),
            ]}

    result = LoanAgentExecutor(graph=FakeGraph()).invoke({"input": "overview?"})
    assert result["output"] == "There is 1 application."
    assert result["mode"] == "online"
    action, observation = result["intermediate_steps"][0]
    assert action.tool == "get_dashboard_summary" and "Total 1" in observation


def test_agent_emits_tool_call_and_api_spans(monkeypatch):
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(agent_tools, "tracer", provider.get_tracer("t"))
    monkeypatch.setenv("API_BASE_URL", "http://localhost:9/api/v1")
    agent_tools.get_application_details.invoke("1")
    spans = {s.name: s for s in exporter.get_finished_spans()}
    assert spans["agent.tool_call"].attributes["tool.name"] == "get_application_details"
    assert spans["agent.tool_call"].attributes["tool.input"] == "1"
    assert spans["api.call"].attributes["api.endpoint"] == "/applications/1"


# ---- End-to-end (TC-01-P3-E2E-*) ----
def test_agent_answers_status_query(running_api, monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    from agent.agent import build_agent, run_agent

    out = run_agent("What is the status of application 1?", build_agent())["output"].lower()
    assert any(s in out for s in ["submitted", "under_review", "approved", "rejected", "disbursed", "not found"])


def test_agent_uses_multiple_tools(running_api, monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    from agent.agent import build_agent, run_agent

    result = run_agent(
        "What is the status of application 1 and what documents are needed for a home loan?", build_agent()
    )
    used = [a.tool for a, _ in result["intermediate_steps"]]
    assert "get_application_details" in used and "search_loan_policy" in used


def test_agent_summarizes_multiple_applications(running_api, monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    from agent.agent import build_agent, run_agent

    out = run_agent("How many applications are currently pending review?", build_agent())["output"]
    assert any(c.isdigit() for c in out) or "no application" in out.lower()


def test_agent_handles_ambiguous_query(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    from agent.agent import build_agent, run_agent

    assert len(run_agent("Tell me about loans", build_agent())["output"]) > 10


@pytest.mark.usefixtures("live_llm", "running_api")
def test_live_agent_multi_tool():
    from agent.agent import build_agent, run_agent

    result = run_agent(
        "What is the status of application 1 and what documents are needed for a home loan?", build_agent()
    )
    used = [a.tool for a, _ in result["intermediate_steps"]]
    assert result["mode"] == "online" and {"get_application_details", "search_loan_policy"} <= set(used)


@pytest.mark.usefixtures("live_llm")
def test_live_agent_policy_only_and_traced():
    import os
    import time

    from agent.agent import build_agent, run_agent

    if not os.getenv("LANGCHAIN_API_KEY"):
        pytest.skip("LANGCHAIN_API_KEY not set")
    from langsmith import Client

    result = run_agent("What is the minimum income required for a home loan?", build_agent())
    assert "search_loan_policy" in [a.tool for a, _ in result["intermediate_steps"]]
    time.sleep(3)
    runs = list(Client().list_runs(project_name="AI-Readiness-POC-01-P3", limit=3))
    assert runs
