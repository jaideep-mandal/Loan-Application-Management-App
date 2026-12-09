"""LangGraph supervisor-style graph: data_collector -> risk_assessor -> compliance_checker -> decision_maker."""
from __future__ import annotations

import structlog
from langgraph.graph import END, StateGraph
from langsmith import traceable
from opentelemetry import trace

from multi_agent import settings
from multi_agent.agents.compliance_checker import compliance_checker
from multi_agent.agents.data_collector import data_collector
from multi_agent.agents.decision_maker import decision_maker
from multi_agent.agents.risk_assessor import risk_assessor
from multi_agent.state import LoanProcessingState, initial_state

logger = structlog.get_logger("multi_agent.graph")
tracer = trace.get_tracer("loan-graph")


def should_continue_after_data_collection(state: LoanProcessingState) -> str:
    """Supervisor routing: stop the pipeline when data collection recorded errors."""
    errors = state.get("errors") or []
    target = "END" if errors else "risk_assessor"
    with tracer.start_as_current_span("supervisor.route") as span:
        span.set_attribute("route.from_agent", "data_collector")
        span.set_attribute("route.to_agent", target)
        log = logger.bind(poc_id="POC-01", phase=settings.PHASE, from_agent="data_collector", to_agent=target)
        if errors:
            log.warning("supervisor_routing", reason=f"errors: {errors}")
        else:
            log.info("supervisor_routing", reason="data collected")
    return "end" if errors else "continue"


def build_loan_evaluation_graph():
    workflow = StateGraph(LoanProcessingState)
    workflow.add_node("data_collector", data_collector)
    workflow.add_node("risk_assessor", risk_assessor)
    workflow.add_node("compliance_checker", compliance_checker)
    workflow.add_node("decision_maker", decision_maker)

    workflow.set_entry_point("data_collector")
    workflow.add_conditional_edges(
        "data_collector", should_continue_after_data_collection,
        {"continue": "risk_assessor", "end": END},
    )
    workflow.add_edge("risk_assessor", "compliance_checker")
    workflow.add_edge("compliance_checker", "decision_maker")
    workflow.add_edge("decision_maker", END)
    return workflow.compile()


_GRAPH = None


@traceable(name="loan_underwriting_graph", run_type="chain", tags=["phase-5", "multi-agent"],
           metadata={"poc_id": "POC-01", "phase": 5})
def evaluate_loan_application(application_id: str) -> LoanProcessingState:
    """Run the full multi-agent evaluation. Never raises; problems land in state['errors']."""
    global _GRAPH
    settings.setup_observability()
    application_id = str(application_id).strip()
    log = logger.bind(poc_id="POC-01", phase=settings.PHASE, application_id=application_id)

    with tracer.start_as_current_span("graph.execute") as span:
        span.set_attribute("graph.application_id", application_id)
        span.set_attribute("graph.input_node", "START")
        log.info("graph_execution_started")
        try:
            _GRAPH = _GRAPH or build_loan_evaluation_graph()
            final = _GRAPH.invoke(
                initial_state(application_id),
                config={"metadata": {"poc_id": "POC-01", "phase": 5, "application_id": application_id}},
            )
        except Exception as exc:
            log.error("graph_execution_failed", error_type=type(exc).__name__, error=str(exc))
            final = initial_state(application_id)
            final["errors"] = [f"Graph execution failed: {exc}"]

        span.set_attribute("graph.final_decision", final.get("final_decision") or "none")
        span.set_attribute("graph.agents_executed", len(final.get("messages", [])))
        log.info("graph_execution_complete", final_decision=final.get("final_decision"),
                 agents_executed=len(final.get("messages", [])), errors=final.get("errors", []))
        return final
