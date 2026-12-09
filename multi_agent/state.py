"""Shared state that flows through the underwriting graph."""
from __future__ import annotations

from typing import List, TypedDict


class RiskAssessment(TypedDict, total=False):
    debt_to_income_ratio: float
    emi_amount: float
    emi_affordability: str  # "yes" | "no"
    credit_risk_level: str  # "low" | "medium" | "high"
    employment_risk: str  # "low" | "medium" | "high"
    overall_risk_score: float  # 0-100, higher is a better candidate
    risk_summary: str


class ComplianceCheck(TypedDict, total=False):
    documents_complete: bool
    missing_documents: List[str]
    kyc_verified: bool
    amount_within_limit: bool
    age_eligible: bool
    compliance_passed: bool
    compliance_notes: str


class LoanProcessingState(TypedDict, total=False):
    application_id: str
    applicant_data: dict
    application_data: dict
    documents: List[dict]
    risk_assessment: RiskAssessment
    compliance_check: ComplianceCheck
    final_decision: str  # "APPROVE" | "REJECT" | "REQUEST_MORE_INFO"
    reasoning: str
    messages: List[dict]
    current_agent: str
    errors: List[str]


def initial_state(application_id: str) -> LoanProcessingState:
    """A fully-populated empty state, so no agent ever hits a missing key."""
    return {
        "application_id": str(application_id),
        "applicant_data": {},
        "application_data": {},
        "documents": [],
        "risk_assessment": {},
        "compliance_check": {},
        "final_decision": "",
        "reasoning": "",
        "messages": [],
        "current_agent": "",
        "errors": [],
    }
