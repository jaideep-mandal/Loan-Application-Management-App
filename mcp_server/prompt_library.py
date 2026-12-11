"""Prompt library: common questions the chat answers without calling the LLM.

Each entry has a display text (shown as a suggestion) and a kind:

- ``fixed``  — policy answers from the user manual (plus a live figure where useful).
- ``data``   — answers computed only from application data via the MCP tools.
- ``action`` — data changes, handled by the rule engine with a yes/no confirmation.
- ``ai``     — prompts that need reasoning; these still go to Gemini.

A message is answered from the library only when it matches an entry exactly
(case, spacing and trailing punctuation are ignored), so free-form questions
keep going to the LLM.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from mcp_server.chat_router import (
    DOC_TYPES,
    LOAN_TYPES,
    ChatState,
    Tool,
    _err,
    _money,
    fmt_dashboard,
    handle,
)

FIXED, DATA, ACTION, AI = "fixed", "data", "action", "ai"
Handler = Callable[[re.Match, ChatState, Tool, str], str]

STATUS_WORDS = {
    "pending": "submitted",
    "submitted": "submitted",
    "under review": "under_review",
    "approved": "approved",
    "rejected": "rejected",
    "disbursed": "disbursed",
}
_STATUS_RE = "|".join(STATUS_WORDS)
_TYPE_RE = "|".join(LOAN_TYPES)
_YES_NO = re.compile(r"\s*(yes|y|confirm|confirmed|ok|okay|sure|go ahead|proceed|do it|"
                     r"no|n|cancel|stop|don'?t|never mind|abort)\W*", re.I)


@dataclass(frozen=True)
class LibraryEntry:
    text: str
    kind: str
    handler: Handler | None = None
    pattern: str | None = None  # defaults to the text, with {n} matching any number

    def regex(self) -> re.Pattern:
        if self.pattern:
            return re.compile(self.pattern)
        return re.compile(re.escape(normalise(self.text)).replace(r"\{n\}", r"(\d+)"))


def normalise(text: str) -> str:
    return re.sub(r"[\s?.!]+$", "", " ".join((text or "").lower().split()))


def is_confirmation_reply(text: str) -> bool:
    return bool(_YES_NO.fullmatch(text or ""))


# ---------------------------------------------------------------- data helpers
def _all_items(call: Tool, status: str = "", loan_type: str = "") -> list[dict] | dict:
    items: list[dict] = []
    page = 1
    while True:
        result = call("list_applications_by_filter",
                      {"status": status, "loan_type": loan_type, "page": page, "limit": 100})
        if "error" in result:
            return result
        batch = result.get("items", [])
        items += batch
        if not batch or len(items) >= result.get("total_count", 0):
            return items
        page += 1


def _summary(call: Tool) -> dict:
    return call("get_dashboard_summary", {})


def _row(a: dict, extra: str = "") -> str:
    who = (a.get("applicant") or {}).get("name", "N/A")
    return (f"- #{a.get('id')} · {who} · {a.get('loan_type')} · {_money(a.get('amount_requested'))} · "
            f"{a.get('status')}{extra}")


def _days_since(value) -> int | None:
    try:
        when = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - when).days


def _delegate(_m: re.Match, state: ChatState, call: Tool, message: str) -> str:
    return handle(message, state, call)


def _dashboard(_m, _state, call, _msg) -> str:
    s = _summary(call)
    return _err(s) if "error" in s else fmt_dashboard(s)


def _status_count(m, _state, call, _msg) -> str:
    word = m.group(1)
    s = _summary(call)
    if "error" in s:
        return _err(s)
    n = s["by_status"].get(STATUS_WORDS[word], 0)
    note = " (pending means submitted and not yet picked up for review)" if word == "pending" else ""
    return f"**{n}** application(s) are {word}{note}."


def _type_count(m, _state, call, _msg) -> str:
    loan_type = m.group(1)
    s = _summary(call)
    if "error" in s:
        return _err(s)
    return f"There are **{s['by_loan_type'].get(loan_type, 0)}** {loan_type} loan application(s)."


def _status_type_count(m, _state, call, _msg) -> str:
    word, loan_type = m.group(1), m.group(2)
    result = call("list_applications_by_filter",
                  {"status": STATUS_WORDS[word], "loan_type": loan_type, "page": 1, "limit": 1})
    if "error" in result:
        return _err(result)
    return f"There are **{result.get('total_count', 0)}** {word} {loan_type} loan application(s)."


def _total_amount(_m, _state, call, _msg) -> str:
    s = _summary(call)
    if "error" in s:
        return _err(s)
    return (f"The pipeline holds **{_money(s['total_amount_requested'])}** requested across "
            f"{s['total_applications']} application(s).")


def _amount_by_type(_m, _state, call, _msg) -> str:
    items = _all_items(call)
    if isinstance(items, dict):
        return _err(items)
    lines = ["**Amount requested by loan type:**"]
    for t in LOAN_TYPES:
        rows = [a for a in items if a.get("loan_type") == t]
        total = sum(float(a.get("amount_requested") or 0) for a in rows)
        lines.append(f"- {t.title()}: {_money(total)} across {len(rows)} application(s)")
    return "\n".join(lines)


def _average_amount(_m, _state, call, _msg) -> str:
    s = _summary(call)
    if "error" in s:
        return _err(s)
    n = s["total_applications"]
    if not n:
        return "There are no applications yet."
    return f"The average loan amount requested is **{_money(s['total_amount_requested'] / n)}** across {n} application(s)."


def _approval_rate(_m, _state, call, _msg) -> str:
    s = _summary(call)
    if "error" in s:
        return _err(s)
    b = s["by_status"]
    approved = b.get("approved", 0) + b.get("disbursed", 0)
    decided = approved + b.get("rejected", 0)
    if not decided:
        return "No applications have been decided yet, so there is no approval rate."
    return (f"The approval rate is **{approved / decided:.0%}**: {approved} approved (including disbursed) "
            f"and {b.get('rejected', 0)} rejected out of {decided} decided application(s).")


def _top_type(_m, _state, call, _msg) -> str:
    s = _summary(call)
    if "error" in s:
        return _err(s)
    ranked = sorted(s["by_loan_type"].items(), key=lambda kv: -kv[1])
    if not ranked or not ranked[0][1]:
        return "There are no applications yet."
    return (f"**{ranked[0][0].title()} loans** have the most applications ({ranked[0][1]}). "
            + "Full split: " + ", ".join(f"{k} {v}" for k, v in ranked) + ".")


def _largest(m, _state, call, _msg) -> str:
    n = max(1, min(int(m.group(1)), 20))
    items = _all_items(call)
    if isinstance(items, dict):
        return _err(items)
    if not items:
        return "There are no applications yet."
    top = sorted(items, key=lambda a: -float(a.get("amount_requested") or 0))[:n]
    return f"**The {len(top)} largest application(s) by amount:**\n" + "\n".join(_row(a) for a in top)


def _recent(m, _state, call, _msg) -> str:
    n = max(1, min(int(m.group(1)), 20))
    items = _all_items(call)
    if isinstance(items, dict):
        return _err(items)
    if not items:
        return "There are no applications yet."
    top = sorted(items, key=lambda a: str(a.get("submitted_at", "")), reverse=True)[:n]
    return (f"**The {len(top)} most recent application(s):**\n"
            + "\n".join(_row(a, f" · submitted {str(a.get('submitted_at', ''))[:10]}") for a in top))


def _waiting_longest(_m, _state, call, _msg) -> str:
    items: list[dict] = []
    for status in ("submitted", "under_review"):
        batch = _all_items(call, status=status)
        if isinstance(batch, dict):
            return _err(batch)
        items += batch
    if not items:
        return "No applications are waiting for a decision."
    oldest = sorted(items, key=lambda a: str(a.get("submitted_at", "")))[:5]

    def waited(a):
        days = _days_since(a.get("submitted_at"))
        return f" · waiting {days} day(s)" if days is not None else ""

    return ("**Applications waiting longest for a decision:**\n" + "\n".join(_row(a, waited(a)) for a in oldest)
            + "\n\nTarget decision times: personal 2–3, home 7–10, auto 1–2 business days.")


def _fixed(question: str) -> Handler:
    def answer(_m, _state, call, _msg) -> str:
        from rag.offline import FAQ

        entry = next(e for e in FAQ if e.question == question)
        if entry.live is None:
            return entry.answer
        s = _summary(call)
        if "error" in s:
            return entry.answer
        return f"{entry.answer}\n\n📊 {entry.live(s)}"
    return answer


def _faq_questions() -> list[str]:
    from rag.offline import FAQ

    return [e.question for e in FAQ]


# ---------------------------------------------------------------- the library
def _build() -> list[LibraryEntry]:
    entries = [
        # application data
        LibraryEntry("Show all pending applications", DATA, _delegate),
        LibraryEntry("Give me the dashboard summary", DATA, _dashboard),
        LibraryEntry("List all home loan applications", DATA, _delegate),
        LibraryEntry("Show details of application {n}", DATA, _delegate),
        LibraryEntry("Show all applications under review", DATA, _delegate),
        LibraryEntry("Show all approved applications", DATA, _delegate),
        LibraryEntry("Show all rejected applications", DATA, _delegate),
        LibraryEntry("Show all disbursed applications", DATA, _delegate),
        LibraryEntry("List all personal loan applications", DATA, _delegate),
        LibraryEntry("List all auto loan applications", DATA, _delegate),
        LibraryEntry("How many applications are pending?", DATA, _status_count,
                     rf"how many applications are ({_STATUS_RE})"),
        LibraryEntry("How many applications are under review?", DATA, _status_count,
                     rf"how many applications are ({_STATUS_RE})"),
        LibraryEntry("How many applications are approved?", DATA, _status_count,
                     rf"how many applications are ({_STATUS_RE})"),
        LibraryEntry("How many applications are rejected?", DATA, _status_count,
                     rf"how many applications are ({_STATUS_RE})"),
        LibraryEntry("How many home loan applications are there?", DATA, _type_count,
                     rf"how many ({_TYPE_RE}) loan applications are there"),
        LibraryEntry("How many approved home loans are there?", DATA, _status_type_count,
                     rf"how many ({_STATUS_RE}) ({_TYPE_RE}) loans are there"),
        LibraryEntry("What is the total loan amount in the pipeline?", DATA, _total_amount),
        LibraryEntry("What is the total amount requested by loan type?", DATA, _amount_by_type),
        LibraryEntry("What is the average loan amount?", DATA, _average_amount),
        LibraryEntry("What is the approval rate?", DATA, _approval_rate),
        LibraryEntry("Which loan type has the most applications?", DATA, _top_type),
        LibraryEntry("Show the 5 largest applications", DATA, _largest, r"show the (\d+) largest applications"),
        LibraryEntry("Show the 5 most recent applications", DATA, _recent,
                     r"show the (\d+) most recent applications"),
        LibraryEntry("Which applications have been waiting the longest?", DATA, _waiting_longest),
        # data changes (always confirmed)
        LibraryEntry("Start review of application {n}", ACTION, _delegate),
        LibraryEntry("Approve application {n}", ACTION, _delegate),
        LibraryEntry("Reject application {n}", ACTION, _delegate),
        LibraryEntry("Submit a home loan of ₹25 lakh for applicant 1 for 20 years for house purchase", ACTION,
                     _delegate, rf"submit an? ({_TYPE_RE}) loan (of|for) .+ for applicant \d+ .*for .+"),
        LibraryEntry("Attach income_proof salary.pdf to application 1", ACTION, _delegate,
                     rf"attach ({'|'.join(DOC_TYPES)}) [\w\-.]+\.(pdf|png|jpe?g|docx?|txt) to application \d+"),
        # reasoning: answered by Gemini
        LibraryEntry("Assess the risk of application {n}", AI),
        LibraryEntry("Draft a rejection note for application {n}", AI),
        LibraryEntry("Compare applications 1 and 2", AI),
        LibraryEntry("Which pending application should I review first and why?", AI),
        LibraryEntry("Summarise any concerns in the current pipeline", AI),
    ]
    entries += [LibraryEntry(q, FIXED, _fixed(q)) for q in _faq_questions()]
    return entries


LIBRARY: tuple[LibraryEntry, ...] = tuple(_build())
_COMPILED = [(e, e.regex()) for e in LIBRARY]


def match(text: str) -> tuple[LibraryEntry, re.Match] | None:
    """The library entry the message matches exactly (after normalising), if any."""
    norm = normalise(text)
    for entry, regex in _COMPILED:
        if m := regex.fullmatch(norm):
            return entry, m
    return None


def answer(entry: LibraryEntry, m: re.Match, message: str, state: ChatState, call: Tool) -> str:
    """Answer a non-AI library prompt using only the saved answers and MCP tools."""
    if entry.handler is None:
        raise ValueError(f"{entry.text!r} needs the LLM")
    return entry.handler(m, state, call, message.strip())


def prompts() -> list[str]:
    """Library prompts without placeholders, for type-ahead suggestions."""
    return [e.text for e in LIBRARY if "{n}" not in e.text]


def templates() -> tuple[str, ...]:
    """Prompts about one application, safest first."""
    return tuple(e.text for e in LIBRARY if "{n}" in e.text)
