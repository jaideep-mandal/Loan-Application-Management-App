"""Offline fallback for the chatbot: pre-saved answers + live application data.

Used when GOOGLE_API_KEY is missing or Gemini/ChromaDB/network is unavailable.
No network access is required; live figures come from the application database.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from rag import settings  # noqa: F401  (ensures backend is on sys.path)

NO_MATCH = (
    "I couldn't find an exact answer while in offline mode. "
    "Please try one of the suggested questions, or contact our helpdesk."
)

_STOPWORDS = {
    "a", "an", "the", "is", "are", "do", "does", "i", "my", "me", "for", "of", "to", "what",
    "how", "can", "in", "on", "and", "or", "it", "be", "if", "there", "any", "about", "with",
    "need", "required", "should", "will", "us", "our", "we", "you", "your",
}


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9_]+", text.lower())
    return {w for w in words if w not in _STOPWORDS and len(w) > 1}


@dataclass(frozen=True)
class FaqEntry:
    question: str
    answer: str
    keywords: tuple[str, ...] = ()
    live: Callable[[dict], str] | None = field(default=None, compare=False)


def _money(value: float) -> str:
    return f"₹{value:,.0f}"


def _snapshot(s: dict) -> str:
    bs = s["by_status"]
    return (
        f"{s['total_applications']} application(s) in total worth {_money(s['total_amount_requested'])} "
        f"requested: {bs['submitted']} submitted, {bs['under_review']} under review, "
        f"{bs['approved']} approved, {bs['rejected']} rejected, {bs['disbursed']} disbursed."
    )


FAQ: tuple[FaqEntry, ...] = (
    FaqEntry(
        "What types of loans are available?",
        "The system supports three loan types: personal loans (up to ₹25,00,000), auto loans (up to ₹50,00,000) "
        "and home loans (up to ₹5,00,00,000). Ask about documents, eligibility, EMI, interest rates or fees for any of them.",
        ("loans", "types", "offer", "available", "about"),
    ),
    FaqEntry(
        "What documents are required for a home loan?",
        "For a home loan you need: (1) ID Proof (Aadhaar/PAN/Passport), (2) Income Proof (last 3 months "
        "salary slips, or IT returns if self-employed), (3) Bank Statement (last 6 months), "
        "(4) Property Documents (sale deed, NOC, building plan approval) and (5) an Employment Letter "
        "for salaried applicants.",
        ("documents", "home", "property", "papers"),
    ),
    FaqEntry(
        "What documents are required for a personal loan?",
        "A personal loan needs ID Proof (Aadhaar/PAN/Passport), Income Proof (last 3 months salary slips) "
        "and a Bank Statement (last 6 months).",
        ("documents", "personal", "papers"),
    ),
    FaqEntry(
        "What documents are required for an auto loan?",
        "An auto loan needs ID Proof, Income Proof, a Bank Statement and a vehicle quotation or "
        "proforma invoice.",
        ("documents", "auto", "vehicle", "car", "papers"),
    ),
    FaqEntry(
        "What is the minimum credit score for a loan?",
        "The minimum CIBIL score is 650 for a personal loan, 700 for a home loan and 600 for an auto loan.",
        ("minimum", "credit", "cibil", "score"),
    ),
    FaqEntry(
        "What is the maximum personal loan amount?",
        "The maximum personal loan amount is ₹25,00,000 (25 lakhs). The approved amount depends on your "
        "income, credit score and existing obligations.",
        ("maximum", "personal", "amount", "limit"),
    ),
    FaqEntry(
        "What are the eligibility criteria and age limits?",
        "Personal loan: age 21–60, income ≥ ₹2,40,000/yr, CIBIL ≥ 650, tenure 12–60 months. "
        "Home loan: age 21–70, income ≥ ₹4,80,000/yr, CIBIL ≥ 700, tenure 12–360 months, max LTV 80%. "
        "Auto loan: age 21–65, income ≥ ₹1,80,000/yr, CIBIL ≥ 600, tenure 12–84 months.",
        ("eligibility", "age", "criteria", "income", "tenure", "eligible"),
    ),
    FaqEntry(
        "How long does loan approval take?",
        "Target processing times: personal loans 2–3 business days (max 7), home loans 7–10 business "
        "days (max 21), auto loans 1–2 business days (max 5).",
        ("long", "approval", "processing", "time", "days", "take"),
        live=lambda s: f"Right now {s['by_status']['submitted'] + s['by_status']['under_review']} "
        "application(s) are awaiting a decision.",
    ),
    FaqEntry(
        "How do I check the status of my application?",
        "Log in, open the applications list and the status is shown next to each application. Open an "
        "application to see its full status history with reviewer and notes.",
        ("check", "status", "track", "application"),
        live=_snapshot,
    ),
    FaqEntry(
        "What is the workflow for status changes?",
        "Applications move submitted → under_review → approved or rejected → disbursed. Backward "
        "changes are not allowed, and a rejected application cannot be reopened.",
        ("workflow", "status", "transition", "steps", "process", "sequence"),
    ),
    FaqEntry(
        "What happens if my application is rejected?",
        "You receive the rejection reason in the portal. A rejected application cannot be reopened; "
        "you may submit a new application after 90 days. Common reasons are insufficient income, low "
        "CIBIL score, incomplete documents or property valuation issues.",
        ("rejected", "rejection", "reject", "reapply"),
        live=lambda s: f"Currently {s['by_status']['rejected']} application(s) are rejected.",
    ),
    FaqEntry(
        "How is my EMI calculated?",
        "EMI = P × r × (1+r)^n / ((1+r)^n − 1), where P is the principal, r the monthly interest rate "
        "(annual rate ÷ 12 ÷ 100) and n the tenure in months. Example: ₹5,00,000 at 12% for 36 months "
        "is about ₹16,607 per month.",
        ("emi", "calculated", "calculate", "installment", "formula"),
    ),
    FaqEntry(
        "What is the interest rate?",
        "Indicative rates: personal loans 10.99–18% p.a., home loans 8.5–12% p.a., auto loans 9–14% p.a. "
        "The final rate is stated in your sanction letter.",
        ("interest", "rate", "rates"),
    ),
    FaqEntry(
        "Is there a processing fee?",
        "A processing fee of 0.5–2% of the loan amount applies, subject to a minimum of ₹500, deducted from the disbursed amount.",
        ("processing", "fee", "charges"),
    ),
    FaqEntry(
        "Can I modify my application after submission?",
        "No. Applications cannot be modified after submission. Contact your loan officer to withdraw it "
        "and submit a new one. The same applies to adding a co-applicant.",
        ("modify", "edit", "change", "update", "after", "submission", "coapplicant"),
    ),
    FaqEntry(
        "Can I repay my loan early?",
        "Yes. Pre-payment is allowed after a 6-month lock-in for personal loans and 12 months for home "
        "loans; a 2% charge on outstanding principal may apply.",
        ("repay", "prepayment", "pre-payment", "early", "foreclose"),
    ),
    FaqEntry(
        "Cannot log in or document upload fails, what should I do?",
        "Login: check Caps Lock (passwords are case-sensitive) and use 'Forgot Password' if needed. "
        "Documents must be PDF, JPG or PNG up to 5MB. Note that this system currently stores document "
        "metadata only.",
        ("login", "log", "password", "upload", "troubleshoot", "problem", "error"),
    ),
    FaqEntry(
        "What is LTV?",
        "LTV (Loan-to-Value) is the loan amount as a percentage of the property's market value. The "
        "maximum is 80%: for a ₹50 lakh property the maximum loan is ₹40 lakhs.",
        ("ltv", "loan-to-value", "value"),
    ),
    FaqEntry(
        "What are the loan tenure limits?",
        "Tenure is set in months: personal loans 12–60 months, home loans 12–360 months (up to 30 years) "
        "and auto loans 12–84 months.",
        ("tenure", "months", "years", "duration", "term", "period"),
    ),
    FaqEntry(
        "What is the minimum income required?",
        "Minimum annual income: personal loan ₹2,40,000 (₹20,000/month), home loan ₹4,80,000 "
        "(₹40,000/month) and auto loan ₹1,80,000 (₹15,000/month). For a home loan the EMI should not "
        "exceed 50% of monthly income.",
        ("minimum", "income", "salary", "earn", "annual", "monthly"),
    ),
    FaqEntry(
        "What is the maximum auto loan amount?",
        "An auto loan can cover up to 90% of the vehicle's value, with a tenure of 12–84 months.",
        ("maximum", "auto", "car", "vehicle", "amount", "limit"),
    ),
    FaqEntry(
        "Can first-time borrowers without a credit history apply?",
        "Applicants without a CIBIL score (for example first-time borrowers) may be considered for secured "
        "loans only, i.e. home or auto loans with collateral. Personal loans require a minimum CIBIL score of 650.",
        ("without", "history", "first", "borrower", "secured", "collateral"),
    ),
    FaqEntry(
        "What is the difference between sanction and disbursement amount?",
        "The sanction amount is the loan amount the bank approves. The disbursement amount is what is actually "
        "transferred, which can be lower if processing fees or insurance premiums are deducted upfront.",
        ("sanction", "disbursement", "disbursed", "difference", "sanctioned"),
    ),
    FaqEntry(
        "How do I replace a wrong document?",
        "Ask the loan officer through the application's comments. They mark the incorrect document and the "
        "correct one can then be uploaded. Only unverified documents can be replaced.",
        ("replace", "wrong", "incorrect", "document", "reupload"),
    ),
    FaqEntry(
        "What employment types are eligible?",
        "Both salaried and self-employed applicants are eligible. Salaried applicants need at least 6 months "
        "with their current employer; self-employed applicants need a business vintage of at least 2 years.",
        ("employment", "salaried", "self-employed", "business", "job", "employer"),
    ),
    FaqEntry(
        "How is income verified?",
        "Salaried income is verified with salary slips and Form 16. Self-employed income is verified with "
        "Income Tax Returns (ITR) for the last 2 years.",
        ("income", "verified", "verify", "verification", "form", "itr", "proof"),
    ),
    FaqEntry(
        "Who can approve disbursements?",
        "Only a Branch Manager can approve disbursements (approved → disbursed). Loan officers can review, "
        "approve or reject applications and verify documents, while applicants can only see their own applications.",
        ("who", "approve", "disbursement", "manager", "role", "roles", "permissions", "officer"),
    ),
    FaqEntry(
        "What if an application is under review for too long?",
        "Contact the branch helpdesk once an application passes its target time. Personal loans should be decided "
        "within 7 business days, home loans within 21 and auto loans within 5. Reviews happen Monday–Saturday, "
        "9 AM–6 PM, so a day or two in 'submitted' is normal.",
        ("long", "stuck", "delay", "delayed", "waiting", "overdue", "helpdesk"),
        live=lambda s: f"Right now {s['by_status']['under_review']} application(s) are under review.",
    ),
    FaqEntry(
        "How do I contact my loan officer?",
        "Once an application is under review, the assigned loan officer's contact details appear on the "
        "application's detail page. Comments added to the application are also visible to the officer.",
        ("contact", "officer", "reach", "speak", "talk"),
    ),
    FaqEntry(
        "What do FOIR, NPA and Pre-EMI mean?",
        "CIBIL score: credit score from TransUnion CIBIL, 300–900, higher is better. FOIR: Fixed Obligation to "
        "Income Ratio, monthly obligations ÷ income. NPA: Non-Performing Asset, a loan with overdue payments. "
        "Pre-EMI: interest-only payment before the full loan is disbursed.",
        ("foir", "npa", "pre-emi", "glossary", "mean", "meaning", "term", "terms"),
    ),
)


@dataclass(frozen=True)
class LiveIntent:
    name: str
    keywords: frozenset[str]
    handler: Callable[[dict], str]


def _latest(db, limit: int = 5) -> str:
    from app.models.application import LoanApplication

    rows = db.query(LoanApplication).order_by(LoanApplication.submitted_at.desc()).limit(limit).all()
    if not rows:
        return "There are no applications yet."
    lines = [
        f"#{r.id}: {r.loan_type.value} loan, {_money(r.amount_requested)}, {r.status.value}"
        for r in rows
    ]
    return "Latest applications:\n" + "\n".join(f"- {line}" for line in lines)


def _status_answer(status: str):
    return lambda s: f"{s['by_status'][status]} application(s) are currently {status.replace('_', ' ')}."


LIVE_INTENTS: tuple[LiveIntent, ...] = (
    LiveIntent("approved", frozenset({"approved"}), _status_answer("approved")),
    LiveIntent("pending", frozenset({"pending", "waiting", "review", "under_review"}), _status_answer("under_review")),
    LiveIntent("disbursed", frozenset({"disbursed", "disbursement"}), _status_answer("disbursed")),
    LiveIntent("rejected_now", frozenset({"rejected", "rejection"}), _status_answer("rejected")),
    LiveIntent(
        "total_amount",
        frozenset({"total", "amount", "worth", "value", "requested"}),
        lambda s: f"The total amount requested across all applications is {_money(s['total_amount_requested'])}.",
    ),
    LiveIntent(
        "by_type",
        frozenset({"type", "types", "personal", "home", "auto", "breakdown"}),
        lambda s: "Applications by loan type: "
        + ", ".join(f"{k} {v}" for k, v in s["by_loan_type"].items())
        + ".",
    ),
    LiveIntent("count", frozenset({"many", "count", "total", "number", "applications", "summary", "overview", "dashboard", "portfolio"}), _snapshot),
)

_LIVE_TRIGGERS = {"many", "count", "summary", "overview", "dashboard", "portfolio", "total", "number", "current", "currently", "now", "latest", "recent", "newest"}


def suggested_questions() -> list[str]:
    return [
        "What documents are required for a home loan?",
        "What is the minimum credit score for a loan?",
        "How long does loan approval take?",
        "How is my EMI calculated?",
        "What happens if my application is rejected?",
        "How many applications are there right now?",
        "What is the total amount requested?",
        "Show the latest applications",
    ]


def load_summary(db=None) -> dict | None:
    """Current dashboard figures from the database, or None if unavailable."""
    from app.database import SessionLocal
    from app.services.application_service import get_dashboard_summary

    owns = db is None
    session = db or SessionLocal()
    try:
        return get_dashboard_summary(session)
    except Exception:
        return None
    finally:
        if owns:
            session.close()


def _score(query: set[str], entry: FaqEntry) -> float:
    target = _tokens(entry.question) | set(entry.keywords)
    if not target or not query:
        return 0.0
    overlap = len(query & target)
    return overlap / (len(query) ** 0.5 * len(target) ** 0.5)


def _live_answer(question: str, query: set[str], summary: dict | None, db):
    """Answer questions about the application's current data, if the question asks for it."""
    if summary is None:
        return None
    lowered = question.lower()
    if re.search(r"\b(latest|recent|newest|last)\b", lowered) and "application" in lowered:
        own = db
        if own is None:
            from app.database import SessionLocal

            own = SessionLocal()
            try:
                return _latest(own)
            finally:
                own.close()
        return _latest(own)
    asks_data = bool(query & _LIVE_TRIGGERS) and (
        "applic" in lowered or bool(query & {"dashboard", "summary", "overview", "portfolio", "total", "amount"})
    )
    if not asks_data:
        return None
    for intent in LIVE_INTENTS:
        if query & intent.keywords:
            return intent.handler(summary)
    return None


def answer_offline(question: str, db=None, reason: str | None = None) -> dict:
    """Return the same shape as answer_question, with mode='offline'."""
    result = {"answer": "", "source_documents": [], "num_sources": 0, "mode": "offline"}
    if not question or not question.strip():
        result["answer"] = "Please enter a question."
        return result

    query = _tokens(question)
    summary = load_summary(db)

    live = _live_answer(question, query, summary, db)
    if live:
        result["answer"] = live
        result["source_documents"] = ["Live application data"]
        result["num_sources"] = 1
        return result

    best, best_score = None, 0.0
    for entry in FAQ:
        score = _score(query, entry)
        if score > best_score:
            best, best_score = entry, score

    if best is None or best_score < 0.3:
        result["answer"] = NO_MATCH
        return result

    answer = best.answer
    if best.live and summary is not None:
        answer += "\n\n**Current data:** " + best.live(summary)
    result["answer"] = answer
    result["source_documents"] = [f"Saved answer: {best.question}"]
    result["num_sources"] = 1
    return result


def question_bank() -> list[str]:
    """Every prompt the offline engine can answer (used for type-ahead and fallback choices)."""
    bank = [e.question for e in FAQ]
    bank += [q for q in suggested_questions() if q not in bank]
    return bank


def match_questions(text: str, limit: int = 3) -> list[str]:
    """Best-matching saved prompts for partially typed text, most relevant first."""
    from difflib import SequenceMatcher

    text = (text or "").strip()
    if not text:
        return []
    query = _tokens(text)
    lowered = text.lower()
    scored = []
    for question in question_bank():
        entry = next((e for e in FAQ if e.question == question), None)
        target = _tokens(question) | set(entry.keywords if entry else ())
        overlap = len(query & target) / (len(query) ** 0.5 * len(target) ** 0.5) if query and target else 0.0
        fuzzy = SequenceMatcher(None, lowered, question.lower()).ratio()
        prefix = 0.5 if question.lower().startswith(lowered) else 0.0
        contains = 0.3 if lowered in question.lower() else 0.0
        score = overlap + 0.4 * fuzzy + prefix + contains
        if overlap > 0 or prefix or contains or fuzzy > 0.5:
            scored.append((score, question))
    scored.sort(reverse=True)
    return [q for _, q in scored[:limit]]
