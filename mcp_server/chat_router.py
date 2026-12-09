"""Rule-based chat engine used when Gemini is unavailable.

Understands the same operations as the MCP tools, keeps conversational context
(the last application discussed, a pending confirmation) and always asks for
confirmation before changing data.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

SCOPE_REDIRECT = (
    "I'm specialized in loan application management. I can show applications and the dashboard, "
    "update statuses, submit applications and record documents. How can I help?"
)
HELP = (
    "Try: *Show all pending applications*, *Dashboard summary*, *Details of application 1*, "
    "*Approve application 3 — all documents verified*, *Attach id_proof aadhaar.pdf to application 1*."
)

STATUS_ACTIONS = {
    "under_review": ("start review", "under review", "under_review", "move to review", "review"),
    "approved": ("approve", "approved"),
    "rejected": ("reject", "rejected", "decline"),
    "disbursed": ("disburse", "disbursed"),
}
FILTER_STATUS = {
    "under_review": ("under review", "under_review", "in review", "pending review"),
    "submitted": ("submitted", "pending", "new"),
    "approved": ("approved",),
    "rejected": ("rejected",),
    "disbursed": ("disbursed",),
}
LOAN_TYPES = ("personal", "home", "auto")
DOC_TYPES = ("id_proof", "income_proof", "bank_statement", "property_docs", "employment_letter")

Tool = Callable[[str, dict], dict]


@dataclass
class ChatState:
    last_application_id: int | None = None
    pending: dict | None = None
    steps: list = field(default_factory=list)


def _money(v) -> str:
    try:
        return f"₹{float(v):,.0f}"
    except (TypeError, ValueError):
        return "N/A"


def _err(result: dict) -> str:
    return f"⚠️ {result.get('detail') or result.get('error')}"


def fmt_application(d: dict) -> str:
    applicant = d.get("applicant") or {}
    lines = [
        f"**Application #{d.get('id')}** — {applicant.get('name', 'applicant ' + str(d.get('applicant_id')))}",
        f"- Loan: {d.get('loan_type')} · {_money(d.get('amount_requested'))} · {d.get('tenure_months')} months",
        f"- Status: **{d.get('status')}** · Submitted {str(d.get('submitted_at', ''))[:10]}",
        f"- Purpose: {d.get('purpose')}",
    ]
    docs = d.get("documents") or []
    if docs:
        lines.append("- Documents: " + ", ".join(f"{x.get('doc_type')} ({x.get('file_name')})" for x in docs))
    history = d.get("status_history") or []
    if history:
        lines.append("- History:")
        for h in history:
            lines.append(
                f"  - {h.get('old_status') or '—'} → {h.get('new_status')} by {h.get('changed_by')}"
                f" ({str(h.get('changed_at', ''))[:10]}): {h.get('remarks') or 'no remarks'}"
            )
    return "\n".join(lines)


def fmt_list(d: dict, status: str, loan_type: str) -> str:
    items, total = d.get("items", []), d.get("total_count", 0)
    label = " ".join(x for x in (status.replace("_", " "), loan_type) if x)
    if not items:
        return f"No {label + ' ' if label else ''}applications found."
    lines = [f"Found **{total}** {label + ' ' if label else ''}application(s):"]
    for a in items:
        who = (a.get("applicant") or {}).get("name", "N/A")
        lines.append(f"- #{a.get('id')} · {who} · {a.get('loan_type')} · {_money(a.get('amount_requested'))} · {a.get('status')}")
    if total > len(items):
        lines.append(f"…and {total - len(items)} more.")
    return "\n".join(lines)


def fmt_dashboard(d: dict) -> str:
    lines = [f"**Dashboard** — {d.get('total_applications', 0)} application(s), {_money(d.get('total_amount_requested', 0))} requested.",
             "- By status: " + ", ".join(f"{k} {v}" for k, v in (d.get("by_status") or {}).items()),
             "- By type: " + ", ".join(f"{k} {v}" for k, v in (d.get("by_loan_type") or {}).items())]
    return "\n".join(lines)


def _app_id(text: str, state: ChatState) -> int | None:
    if m := re.search(r"(?:application|app|loan|#)\s*(?:no\.?|number|id)?\s*#?(\d+)", text):
        return int(m.group(1))
    if re.search(r"\b(it|this|that|same one|this one)\b", text) and state.last_application_id:
        return state.last_application_id
    if re.search(r"\bapplication\b", text) and state.last_application_id and not re.search(r"\ball\b", text):
        return state.last_application_id
    return None


def _remarks(original: str) -> str | None:
    m = re.search(r"(?:—|–|\s-\s|:|because|remarks?\s*:?|with note|as)\s+(.+)$", original, re.I)
    return m.group(1).strip().rstrip(".") if m else None


def _parse_submit(text: str, original: str) -> dict:
    applicant = re.search(r"applicant\s*(?:id)?\s*#?(\d+)", text)
    amt = None
    for m in re.finditer(r"(?:₹|rs\.?\s*|inr\s*)?(\d[\d,]*(?:\.\d+)?)\s*(k|lakhs?|lac)?(?!\d)(?!\s*(?:months?|years?|yrs?))", text):
        if applicant and m.start() >= applicant.start() and m.end() <= applicant.end():
            continue
        value = float(m.group(1).replace(",", ""))
        unit = (m.group(2) or "").lower()
        value *= 1000 if unit == "k" else 100000 if unit.startswith(("lakh", "lac")) else 1
        if value >= 10000:
            amt = value
            break
    tenure = re.search(r"(\d+)\s*(months?|years?|yrs?)", text)
    months = None
    if tenure:
        months = int(tenure.group(1)) * (12 if tenure.group(2).startswith(("y",)) else 1)
    without_applicant = re.sub(r"(?:\bfor\s+)?applicant\s*(?:id)?\s*#?\d+", "", original, flags=re.I)
    purpose = re.search(r"(?:purpose|for)\s*[:\-]?\s*(?:is\s+)?(?!for\b)([a-z][^,.]*)$", without_applicant, re.I)
    loan = next((t for t in LOAN_TYPES if re.search(rf"\b{t}\b", text)), None)
    return {
        "applicant_id": int(applicant.group(1)) if applicant else None,
        "loan_type": loan,
        "amount_requested": amt,
        "tenure_months": months,
        "purpose": purpose.group(1).strip() if purpose else None,
    }


def handle(message: str, state: ChatState, call: Tool) -> str:
    """Process one message; `call(tool_name, args)` invokes an MCP tool. Returns reply markdown."""
    original = message.strip()
    text = original.lower()

    def tool(name: str, args: dict) -> dict:
        result = call(name, args)
        state.steps.append((name, args))
        return result

    if state.pending:
        pending, state.pending = state.pending, None
        if re.fullmatch(r"\s*(yes|y|confirm|confirmed|ok|okay|sure|go ahead|proceed|do it)\W*", text):
            result = tool(pending["tool"], pending["args"])
            if "error" in result:
                return _err(result)
            if pending["tool"] == "submit_loan_application":
                state.last_application_id = result.get("id")
                return f"✅ Application **#{result.get('id')}** submitted (status: {result.get('status')})."
            return f"✅ {result.get('message', 'Done')} — application #{pending['args']['application_id']} is now **{result.get('status')}**."
        if re.fullmatch(r"\s*(no|n|cancel|stop|don'?t|never mind|abort)\W*", text):
            return "Okay, cancelled. No changes were made."
        # anything else: fall through and treat as a fresh request

    if not text:
        return "Please type a request."

    # ---- status change
    for status, words in STATUS_ACTIONS.items():
        if re.search(rf"\b({'|'.join(re.escape(w) for w in words)})\b", text) and not re.search(
            r"\b(show|list|how many|what|which|who)\b", text
        ):
            app_id = _app_id(text, state)
            if app_id is None:
                return "Which application? Please give its number, e.g. *approve application 3 — documents verified*."
            remarks = _remarks(original) or f"Status set to {status} via chat assistant"
            state.last_application_id = app_id
            state.pending = {"tool": "update_application_status",
                             "args": {"application_id": app_id, "new_status": status, "remarks": remarks}}
            return (f"Please confirm: change application **#{app_id}** to **{status}** with remarks "
                    f"“{remarks}”? Reply **yes** to proceed or **no** to cancel.")

    # ---- submit application
    if re.search(r"\b(submit|create|new|apply)\b", text) and re.search(r"\b(application|loan)\b", text) and not re.search(r"\bsubmitted\b", text):
        f = _parse_submit(text, original)
        missing = [k.replace("_", " ") for k, v in f.items() if v is None]
        if missing:
            return ("To submit an application I need: " + ", ".join(missing) + ". Example: *Submit a personal loan "
                    "for applicant 1 of 50000 for 24 months for home repairs*.")
        state.pending = {"tool": "submit_loan_application", "args": f}
        return (f"Please confirm: submit a **{f['loan_type']}** loan of {_money(f['amount_requested'])} for applicant "
                f"#{f['applicant_id']}, {f['tenure_months']} months, purpose “{f['purpose']}”? Reply **yes** or **no**.")

    # ---- document metadata
    doc = next((d for d in DOC_TYPES if d in text or d.replace("_", " ") in text), None)
    fname = re.search(r"([\w\-.]+\.(?:pdf|png|jpe?g|docx?|txt))", original, re.I)
    if doc and re.search(r"\b(attach|add|upload|record)\b", text):
        app_id = _app_id(text, state)
        if app_id is None or not fname:
            return "To record a document I need the application number and file name, e.g. *attach id_proof aadhaar.pdf to application 1*."
        state.last_application_id = app_id
        result = tool("upload_document_metadata", {"application_id": app_id, "doc_type": doc, "file_name": fname.group(1)})
        return _err(result) if "error" in result else (
            f"✅ Recorded **{doc}** ({fname.group(1)}) on application #{app_id}. (Metadata only — the file itself is not stored.)")

    # ---- dashboard
    if re.search(r"\b(dashboard|overview|summary|pipeline|total)\b", text) and not re.search(r"application\s*#?\d+", text):
        result = tool("get_dashboard_summary", {})
        return _err(result) if "error" in result else fmt_dashboard(result)

    # ---- details
    app_id = _app_id(text, state) if re.search(r"\b(details?|status|show|about|history|tell|info|what|open|get)\b", text) else None
    if app_id is not None and not re.search(r"\b(all|list|how many)\b", text):
        result = tool("get_application_details", {"application_id": app_id})
        if "error" in result:
            return f"Application #{app_id} not found." if result.get("error") == "not_found" else _err(result)
        state.last_application_id = app_id
        return fmt_application(result)

    # ---- list
    status = next((s for s, words in FILTER_STATUS.items() if any(w in text for w in words)), "")
    loan_type = next((t for t in LOAN_TYPES if re.search(rf"\b{t}\b", text)), "")
    if re.search(r"\b(applications|list|show|how many|pending|all)\b", text) and (status or loan_type or "application" in text):
        args = {"status": status, "loan_type": loan_type, "page": 1, "limit": 10}
        result = tool("list_applications_by_filter", args)
        if "error" in result:
            return _err(result)
        items = result.get("items", [])
        if len(items) == 1:
            state.last_application_id = items[0].get("id")
        return fmt_list(result, status, loan_type)

    # ---- policy / general
    if re.search(r"\bloans?\b|document|eligib|emi|fee|interest|credit|policy", text):
        from agent.tools import _policy_answer

        return _policy_answer(original)
    return SCOPE_REDIRECT + "\n\n" + HELP
