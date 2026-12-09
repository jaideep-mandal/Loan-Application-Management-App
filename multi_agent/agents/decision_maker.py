"""Agent 4: final underwriting decision. Rules decide; Gemini (if available) writes the reasoning."""
from __future__ import annotations

from multi_agent.agents._common import agent_node
from multi_agent.llm import narrate


def decide(risk: dict, compliance: dict) -> tuple[str, str]:
    """Return (decision, short rule explanation). Never APPROVE without compliance."""
    score = float(risk.get("overall_risk_score") or 0)
    affordable = risk.get("emi_affordability") == "yes"
    passed = bool(compliance.get("compliance_passed"))
    over_limit = compliance.get("amount_within_limit") is False
    ineligible = compliance.get("age_eligible") is False

    if over_limit or ineligible:
        return "REJECT", "the request breaks a non-fixable rule (amount limit or age eligibility)"
    if score < 40:
        return "REJECT", f"the risk score {score:.0f} is below the minimum of 40"
    if passed and score >= 60 and affordable:
        return "APPROVE", f"compliance passed, risk score {score:.0f} and the EMI is affordable"
    if not passed:
        return "REQUEST_MORE_INFO", "compliance is incomplete but fixable"
    return "REQUEST_MORE_INFO", f"risk is borderline (score {score:.0f}, EMI affordable: {affordable})"


def _recommendations(decision: str, risk: dict, compliance: dict) -> str:
    if decision == "APPROVE":
        return "Proceed to disbursal after the standard KYC verification of submitted documents."
    if decision == "REQUEST_MORE_INFO":
        parts = []
        if compliance.get("missing_documents"):
            parts.append("Provide: " + ", ".join(compliance["missing_documents"]))
        if risk.get("emi_affordability") != "yes":
            parts.append("consider a lower amount or longer tenure")
        return "; ".join(parts) or "Provide supporting income documents for a manual review."
    return "Improve credit score, reduce the requested amount or lengthen the tenure before reapplying."


@agent_node("decision_maker")
def decision_maker(state: dict):
    risk, compliance = state.get("risk_assessment", {}), state.get("compliance_check", {})
    decision, why = decide(risk, compliance)
    recs = _recommendations(decision, risk, compliance)
    reasoning = (
        f"Decision {decision}: {why}. "
        f"Risk: {risk.get('risk_summary', 'n/a')} Compliance: {compliance.get('compliance_notes', 'n/a')}. "
        f"Recommendations: {recs}"
    )
    narrated = narrate(
        f"Write a professional underwriting rationale (3-5 sentences) for the decision below. "
        f"The decision is fixed; explain it, referencing specific numbers.\n"
        f"Decision: {decision} ({why})\nRisk: {risk}\nCompliance: {compliance}\n"
        f"Application: {state.get('application_data', {})}\nRecommendations: {recs}"
    )
    if narrated:
        reasoning = f"{narrated}\n\nRecommendations: {recs}"
    return {"final_decision": decision, "reasoning": reasoning}, f"Final Decision: {decision}", {"final_decision": decision}
