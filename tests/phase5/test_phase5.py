from __future__ import annotations

import pytest

from multi_agent.agents.compliance_checker import compliance_checker
from multi_agent.agents.data_collector import data_collector
from multi_agent.agents.decision_maker import decision_maker
from multi_agent.agents.risk_assessor import calculate_emi, risk_assessor
from multi_agent.graph import build_loan_evaluation_graph, evaluate_loan_application
from multi_agent.state import LoanProcessingState, initial_state

DECISIONS = {"APPROVE", "REJECT", "REQUEST_MORE_INFO"}


@pytest.fixture(autouse=True)
def no_llm(request, monkeypatch):
    if "live_llm" not in request.fixturenames:
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)


def make_state(applicant=None, application=None, documents=None, **extra):
    state = initial_state("mock")
    state.update(applicant_data=applicant or {}, application_data=application or {},
                 documents=documents or [], **extra)
    return state


GOOD_RISK = {"overall_risk_score": 80.0, "emi_affordability": "yes", "credit_risk_level": "low",
             "employment_risk": "low", "risk_summary": "Low risk"}
GOOD_COMPLIANCE = {"compliance_passed": True, "documents_complete": True, "missing_documents": [],
                   "kyc_verified": True, "amount_within_limit": True, "age_eligible": True,
                   "compliance_notes": "All checks passed"}


# ---- state
def test_state_has_all_keys():
    keys = ["application_id", "applicant_data", "application_data", "documents", "risk_assessment",
            "compliance_check", "final_decision", "reasoning", "messages", "current_agent", "errors"]
    assert set(keys) <= set(LoanProcessingState.__annotations__)
    state = initial_state(1)
    assert all(k in state for k in keys)
    assert state["application_id"] == "1" and state["errors"] == [] and state["final_decision"] == ""


def test_agent_does_not_mutate_input_and_preserves_state():
    state = make_state({"credit_score": 720}, {"loan_type": "personal", "amount_requested": 100000},
                       [{"doc_type": "id_proof"}])
    result = compliance_checker(state)
    assert state["current_agent"] == "" and state["compliance_check"] == {}
    assert result["compliance_check"] and result["applicant_data"]["credit_score"] == 720
    assert result["current_agent"] == "compliance_checker"


# ---- risk assessor
def test_emi_formula():
    assert calculate_emi(100000, 0.12, 12) == pytest.approx(8884.88, abs=0.01)


def test_risk_assessor_good_applicant():
    state = make_state({"annual_income": 600000, "credit_score": 720, "employment_status": "salaried"},
                       {"loan_type": "personal", "amount_requested": 100000, "tenure_months": 24})
    risk = risk_assessor(state)["risk_assessment"]
    assert risk["credit_risk_level"] == "medium" and risk["emi_affordability"] == "yes"
    assert risk["overall_risk_score"] == 90 and 0 < risk["debt_to_income_ratio"] < 0.5
    assert risk["risk_summary"]


def test_risk_assessor_flags_high_risk():
    state = make_state({"annual_income": 200000, "credit_score": 580, "employment_status": "self_employed"},
                       {"loan_type": "personal", "amount_requested": 500000, "tenure_months": 12})
    risk = risk_assessor(state)["risk_assessment"]
    assert risk["credit_risk_level"] == "high" and risk["emi_affordability"] == "no"
    assert risk["overall_risk_score"] == 40


def test_risk_assessor_handles_missing_data():
    risk = risk_assessor(make_state())["risk_assessment"]
    assert risk["credit_risk_level"] == "high" and 0 <= risk["overall_risk_score"] <= 100


# ---- compliance
def test_compliance_passes_with_required_docs():
    docs = [{"doc_type": "id_proof", "verified": True}, {"doc_type": "income_proof"},
            {"doc_type": "bank_statement"}]
    check = compliance_checker(make_state({}, {"loan_type": "personal", "amount_requested": 100000}, docs))
    check = check["compliance_check"]
    assert check["compliance_passed"] and check["missing_documents"] == [] and check["kyc_verified"]


def test_compliance_flags_missing_home_docs():
    check = compliance_checker(make_state({}, {"loan_type": "home", "amount_requested": 2000000},
                                          [{"doc_type": "id_proof"}]))["compliance_check"]
    assert not check["documents_complete"] and not check["compliance_passed"]
    assert "property_docs" in check["missing_documents"] and len(check["missing_documents"]) == 4


def test_compliance_flags_over_limit():
    docs = [{"doc_type": t} for t in ("id_proof", "income_proof", "bank_statement")]
    check = compliance_checker(make_state({}, {"loan_type": "personal", "amount_requested": 9_000_000},
                                          docs))["compliance_check"]
    assert not check["amount_within_limit"] and not check["compliance_passed"]


# ---- decision maker
def test_decision_approves_good_application():
    out = decision_maker(make_state(risk_assessment=GOOD_RISK, compliance_check=GOOD_COMPLIANCE))
    assert out["final_decision"] == "APPROVE" and len(out["reasoning"]) > 10
    assert out["current_agent"] == "decision_maker"


def test_decision_never_approves_without_compliance():
    for score in (30, 55, 95):
        risk = {**GOOD_RISK, "overall_risk_score": score}
        compliance = {**GOOD_COMPLIANCE, "compliance_passed": False, "documents_complete": False,
                      "missing_documents": ["income_proof"]}
        out = decision_maker(make_state(risk_assessment=risk, compliance_check=compliance))
        assert out["final_decision"] in {"REJECT", "REQUEST_MORE_INFO"}


def test_decision_rules():
    cases = [
        ({**GOOD_RISK, "overall_risk_score": 30}, GOOD_COMPLIANCE, "REJECT"),
        ({**GOOD_RISK, "overall_risk_score": 50}, GOOD_COMPLIANCE, "REQUEST_MORE_INFO"),
        (GOOD_RISK, {**GOOD_COMPLIANCE, "amount_within_limit": False, "compliance_passed": False}, "REJECT"),
        ({**GOOD_RISK, "emi_affordability": "no"}, GOOD_COMPLIANCE, "REQUEST_MORE_INFO"),
    ]
    for risk, compliance, expected in cases:
        out = decision_maker(make_state(risk_assessment=risk, compliance_check=compliance))
        assert out["final_decision"] == expected


def test_pipeline_low_credit_not_approved():
    state = make_state({"credit_score": 550, "annual_income": 180000, "employment_status": "unemployed"},
                       {"loan_type": "personal", "amount_requested": 300000, "tenure_months": 12},
                       [{"doc_type": "id_proof"}])
    for node in (risk_assessor, compliance_checker, decision_maker):
        state = node(state)
    assert state["final_decision"] == "REJECT"


def test_pipeline_home_loan_all_documents():
    docs = [{"doc_type": "id_proof", "verified": True}] + [
        {"doc_type": t} for t in ("income_proof", "bank_statement", "property_docs", "employment_letter")]
    state = make_state({"credit_score": 760, "annual_income": 900000, "employment_status": "salaried"},
                       {"loan_type": "home", "amount_requested": 3000000, "tenure_months": 240}, docs)
    for node in (risk_assessor, compliance_checker, decision_maker):
        state = node(state)
    assert state["compliance_check"]["compliance_passed"] and state["final_decision"] == "APPROVE"


# ---- graph
def test_graph_compiles_with_all_nodes():
    graph = build_loan_evaluation_graph()
    assert {"data_collector", "risk_assessor", "compliance_checker", "decision_maker"} <= set(graph.nodes)


def test_graph_unreachable_api_ends_gracefully(monkeypatch):
    monkeypatch.setenv("API_BASE_URL", "http://127.0.0.1:1/api/v1")
    result = evaluate_loan_application("1")
    assert result["errors"] and result["final_decision"] == "" and result["risk_assessment"] == {}


def test_invalid_application_id():
    result = evaluate_loan_application("abc")
    assert result["errors"] and result["final_decision"] == ""


# ---- with the Phase 1 API
def test_data_collector_fetches_data(running_api):
    out = data_collector(initial_state("1"))
    if out["errors"]:
        pytest.skip("application 1 not found")
    assert out["applicant_data"].get("credit_score") is not None
    assert out["application_data"]["id"] == 1 and out["current_agent"] == "data_collector"


def test_data_collector_missing_application(running_api):
    out = data_collector(initial_state("99999"))
    assert "99999" in out["errors"][0]


def test_graph_stops_on_missing_application(running_api):
    result = build_loan_evaluation_graph().invoke(initial_state("99999"))
    assert result["errors"] and result["risk_assessment"] == {} and result["final_decision"] == ""
    assert [m["agent"] for m in result["messages"]] == ["data_collector"]


def test_full_graph_for_real_application(running_api):
    result = evaluate_loan_application("1")
    if result["errors"]:
        pytest.skip(f"application 1 unavailable: {result['errors']}")
    assert result["final_decision"] in DECISIONS and len(result["reasoning"]) > 20
    assert [m["agent"] for m in result["messages"]] == [
        "data_collector", "risk_assessor", "compliance_checker", "decision_maker"]
    assert all({"agent", "message"} <= set(m) for m in result["messages"])


# ---- observability
def test_routing_logged_and_spans(running_api, capsys):
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        pytest.skip("SDK tracer provider not configured")
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    evaluate_loan_application("99999")
    names = {s.name for s in exporter.get_finished_spans()}
    assert {"graph.execute", "agent.data_collector.activate", "supervisor.route"} <= names
    assert "supervisor_routing" in capsys.readouterr().out


def test_live_llm_reasoning(live_llm, running_api, monkeypatch):
    result = evaluate_loan_application("1")
    if result["errors"]:
        pytest.skip("application 1 unavailable")
    assert result["final_decision"] in DECISIONS and len(result["reasoning"]) > 20
