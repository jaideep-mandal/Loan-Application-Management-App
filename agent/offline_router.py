"""Rule-based tool router used when the LLM is unavailable (no API key, no network, LLM errors).

It picks the same tools the ReAct agent would, runs them, and composes the answer, so the
agent stays useful (live data + saved policy answers) without Gemini.
"""
from __future__ import annotations

import re

SCOPE_REDIRECT = (
    "I'm specialized in loan application management. How can I help you with that? "
    "You can ask about a specific application, the pipeline status, or loan policies."
)

_STATUS_WORDS = {
    "under_review": ("under review", "under_review", "pending review", "in review"),
    "submitted": ("submitted", "pending"),
    "approved": ("approved",),
    "rejected": ("rejected", "declined"),
    "disbursed": ("disbursed",),
}
_LOAN_TYPES = ("personal", "home", "auto")
_POLICY_WORDS = (
    "document", "eligib", "fee", "emi", "credit score", "cibil", "interest", "tenure", "policy",
    "process", "procedure", "requirement", "required", "how long", "processing", "rule",
    "who are you", "what can you do", "help",
)
_MIXED_POLICY_WORDS = ("policy", "document", "eligib", "fee", "emi", "requirement", "process", "procedure")
_LIST_WORDS = ("applications", "how many", "list", "summar", "pending", "show all", "count")
_OVERVIEW_WORDS = ("dashboard", "overview", "pipeline", "total", "all applications")


def _status_in(text: str) -> str:
    for status, words in _STATUS_WORDS.items():
        if any(w in text for w in words):
            return status
    return ""


def plan_tools(question: str) -> list[tuple[str, dict]]:
    """Return an ordered list of (tool_name, tool_input) for a question; empty means out of scope."""
    q = question.lower().strip()
    plan: list[tuple[str, dict]] = []

    if m := re.search(r"applicant\s*(?:id)?\s*#?(\d+)", q):
        plan.append(("get_applicant_details", {"applicant_id": m.group(1)}))
    if m := re.search(r"application\s*(?:id)?\s*#?(\d+)", q):
        plan.append(("get_application_details", {"application_id": m.group(1)}))

    if not plan:
        status = _status_in(q)
        loan_type = next((t for t in _LOAN_TYPES if re.search(rf"\b{t}\b", q)), "")
        policy_q = any(w in q for w in _POLICY_WORDS)
        if any(w in q for w in _OVERVIEW_WORDS) and not status:
            plan.append(("get_dashboard_summary", {}))
        elif status and any(w in q for w in _LIST_WORDS):
            plan.append(("list_applications", {"status": status, "loan_type": loan_type}))
        elif "how many" in q and "application" in q:
            plan.append(("list_applications", {"status": "", "loan_type": loan_type}))
        if policy_q and not plan:
            plan.append(("search_loan_policy", {"query": question}))
    elif any(w in q for w in _MIXED_POLICY_WORDS):
        plan.append(("search_loan_policy", {"query": question}))

    if not plan and re.search(r"\bloans?\b", q):
        plan.append(("search_loan_policy", {"query": question}))
    return plan


def compose_answer(results: list[tuple[str, str]]) -> str:
    if not results:
        return SCOPE_REDIRECT
    if len(results) == 1:
        return results[0][1]
    titles = {
        "get_application_details": "Application",
        "get_applicant_details": "Applicant",
        "list_applications": "Applications",
        "get_dashboard_summary": "Dashboard",
        "search_loan_policy": "Policy",
    }
    return "\n\n".join(f"**{titles.get(name, name)}**\n{text}" for name, text in results)
