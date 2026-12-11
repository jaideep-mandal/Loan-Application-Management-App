"""Entry point: CLI (`python -m multi_agent.main 1`) or Streamlit UI (`streamlit run multi_agent/main.py`)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from multi_agent.graph import evaluate_loan_application  # noqa: E402

AGENTS = ["data_collector", "risk_assessor", "compliance_checker", "decision_maker"]
ICONS = {"APPROVE": "✅", "REJECT": "❌", "REQUEST_MORE_INFO": "📄"}


def run_cli(application_id: str) -> None:
    result = evaluate_loan_application(application_id)
    print(f"\nEvaluating Loan Application #{application_id}\n" + "=" * 60)
    for msg in result.get("messages", []):
        print(f"  [{msg['agent'].upper()}]: {msg['message']}")
    print("=" * 60)
    print(f"FINAL DECISION: {result.get('final_decision') or 'NOT REACHED'}")
    if result.get("reasoning"):
        print(f"\nREASONING:\n{result['reasoning']}")
    if result.get("errors"):
        print(f"\nERRORS: {result['errors']}")


def run_ui() -> None:
    import streamlit as st

    st.set_page_config(page_title="Loan Underwriting Agents", page_icon="🏦", layout="wide")
    st.title("🏦 Multi-Agent Loan Underwriting")
    st.caption("Phase 5 · Data Collector → Risk Assessor → Compliance Checker → Decision Maker")

    application_id = st.number_input("Application ID", min_value=1, value=1, step=1)
    if st.button("Evaluate application", type="primary"):
        with st.spinner("Agents are working..."):
            st.session_state["p5_result"] = evaluate_loan_application(str(int(application_id)))

    result = st.session_state.get("p5_result")
    if not result:
        return

    if result.get("errors"):
        st.error("Evaluation stopped: " + "; ".join(result["errors"]))
    decision = result.get("final_decision")
    if decision:
        st.subheader(f"{ICONS.get(decision, '')} Decision: {decision}")
        st.write(result.get("reasoning", ""))

    cols = st.columns(len(AGENTS))
    ran = {m["agent"] for m in result.get("messages", [])}
    for col, name in zip(cols, AGENTS, strict=True):
        col.metric(name.replace("_", " ").title(), "done" if name in ran else "skipped")

    risk, compliance = result.get("risk_assessment") or {}, result.get("compliance_check") or {}
    left, right = st.columns(2)
    if risk:
        with left:
            st.markdown("#### Risk assessment")
            st.metric("Overall score", f"{risk.get('overall_risk_score', 0):.0f}/100")
            st.json({k: v for k, v in risk.items() if k != "risk_summary"})
    if compliance:
        with right:
            st.markdown("#### Compliance")
            st.metric("Passed", "Yes" if compliance.get("compliance_passed") else "No")
            st.json(compliance)

    with st.expander("Agent message trail", expanded=True):
        for msg in result.get("messages", []):
            st.markdown(f"**{msg['agent']}** — {msg['message']}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_cli(sys.argv[1])
    else:
        try:
            from streamlit.runtime.scriptrunner import get_script_run_ctx

            in_streamlit = get_script_run_ctx() is not None
        except Exception:
            in_streamlit = False
        if in_streamlit:
            run_ui()
        else:
            run_cli(input("Enter application ID to evaluate: ").strip())
