"""Agent 3: documentation, KYC and limit compliance (pure rules)."""
from __future__ import annotations

from multi_agent.agents._common import agent_node

REQUIRED_DOCS = {
    "personal": ["id_proof", "income_proof", "bank_statement"],
    "home": ["id_proof", "income_proof", "bank_statement", "property_docs", "employment_letter"],
    "auto": ["id_proof", "income_proof", "bank_statement"],
}
LOAN_LIMITS = {"personal": 2_500_000, "home": 50_000_000, "auto": 5_000_000}


def _doc_type(doc: dict) -> str | None:
    value = doc.get("doc_type")
    return getattr(value, "value", value)


@agent_node("compliance_checker")
def compliance_checker(state: dict):
    app = state.get("application_data", {})
    documents = state.get("documents", [])
    loan_type = str(app.get("loan_type") or "personal").lower()
    amount = float(app.get("amount_requested") or 0)

    uploaded = {_doc_type(d) for d in documents if _doc_type(d)}
    required = REQUIRED_DOCS.get(loan_type, REQUIRED_DOCS["personal"])
    missing = [d for d in required if d not in uploaded]
    docs_complete = not missing

    kyc_verified = any(d.get("verified", False) for d in documents if _doc_type(d) == "id_proof")

    limit = LOAN_LIMITS.get(loan_type, LOAN_LIMITS["personal"])
    within_limit = amount <= limit

    # The system stores no date of birth, so age cannot be verified; it is assumed eligible.
    age_eligible = True

    passed = docs_complete and within_limit and age_eligible

    notes = []
    if missing:
        notes.append(f"Missing documents: {', '.join(missing)}")
    if not within_limit:
        notes.append(f"Amount ₹{amount:,.0f} exceeds {loan_type} loan limit of ₹{limit:,.0f}")
    if not kyc_verified:
        notes.append("KYC documents not yet verified")
    notes.append("Age not verifiable (no date of birth on file); assumed eligible")

    check = {
        "documents_complete": docs_complete,
        "missing_documents": missing,
        "kyc_verified": kyc_verified,
        "amount_within_limit": within_limit,
        "age_eligible": age_eligible,
        "compliance_passed": passed,
        "compliance_notes": "; ".join(notes),
    }
    message = f"Compliance: {'PASSED' if passed else 'FAILED'}. {check['compliance_notes']}"
    return {"compliance_check": check}, message, {"compliance_passed": passed, "missing_docs": len(missing)}
