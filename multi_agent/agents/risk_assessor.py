"""Agent 2: quantify financial risk. Calculations are deterministic; Gemini (if available) writes the summary."""
from __future__ import annotations

from multi_agent import settings
from multi_agent.agents._common import agent_node
from multi_agent.llm import narrate


def calculate_emi(principal: float, annual_rate: float, months: int) -> float:
    if months <= 0:
        return 0.0
    r = annual_rate / 12
    if r == 0:
        return principal / months
    factor = (1 + r) ** months
    return principal * r * factor / (factor - 1)


def credit_risk(score) -> str:
    if not isinstance(score, (int, float)) or score < 650:
        return "high"
    return "low" if score >= 750 else "medium"


def employment_risk(status) -> str:
    return {"salaried": "low", "self_employed": "medium"}.get(str(status or "").lower(), "high")


def assess(applicant: dict, application: dict) -> dict:
    annual_income = float(applicant.get("annual_income") or 0)
    monthly_income = annual_income / 12
    amount = float(application.get("amount_requested") or 0)
    tenure = int(application.get("tenure_months") or 0)

    emi = calculate_emi(amount, settings.ANNUAL_INTEREST_RATE, tenure)
    if monthly_income > 0:
        dti = (monthly_income * settings.EXISTING_OBLIGATIONS_RATIO + emi) / monthly_income
        affordable = emi < settings.EMI_AFFORDABILITY_LIMIT * monthly_income
    else:
        dti, affordable = 1.0, False

    credit = credit_risk(applicant.get("credit_score"))
    employment = employment_risk(applicant.get("employment_status"))

    score = 100.0
    score -= {"high": 30, "medium": 10, "low": 0}[credit]
    score -= 0 if affordable else 20
    score -= {"high": 15, "medium": 10, "low": 0}[employment]
    score = max(0.0, min(100.0, score))

    return {
        "debt_to_income_ratio": round(dti, 3),
        "emi_amount": round(emi, 2),
        "emi_affordability": "yes" if affordable else "no",
        "credit_risk_level": credit,
        "employment_risk": employment,
        "overall_risk_score": score,
    }


@agent_node("risk_assessor")
def risk_assessor(state: dict):
    applicant, application = state.get("applicant_data", {}), state.get("application_data", {})
    risk = assess(applicant, application)
    summary = (
        f"Credit risk {risk['credit_risk_level']} (score {applicant.get('credit_score', 'n/a')}), "
        f"employment risk {risk['employment_risk']}. EMI ₹{risk['emi_amount']:,.0f}/month is "
        f"{'affordable' if risk['emi_affordability'] == 'yes' else 'not affordable'} "
        f"(DTI {risk['debt_to_income_ratio']:.0%}). Overall score {risk['overall_risk_score']:.0f}/100."
    )
    narrated = narrate(
        "In 2-3 sentences, summarize this loan risk assessment for a loan officer. Do not change any numbers.\n"
        f"Applicant: {applicant}\nApplication: {application}\nAssessment: {risk}"
    )
    risk["risk_summary"] = narrated or summary
    message = (f"Risk score: {risk['overall_risk_score']:.0f}/100. Credit risk: {risk['credit_risk_level']}. "
               f"EMI affordable: {risk['emi_affordability']}.")
    return {"risk_assessment": risk}, message, {"risk_score": risk["overall_risk_score"]}
