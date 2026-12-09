"""The five agent tools. Each returns a string and never raises, so a failure cannot crash the agent."""
from __future__ import annotations

import functools
import os
import threading
import time

import requests
import structlog
from langchain_core.tools import tool
from opentelemetry import trace

from agent import settings

logger = structlog.get_logger("agent.tools")
tracer = trace.get_tracer("agent-tools")

_token_lock = threading.Lock()
_cached_token: str | None = None


def _login_token() -> str | None:
    """Log in with AGENT_EMAIL / AGENT_PASSWORD so the agent never depends on an expired static token."""
    email, password = os.getenv("AGENT_EMAIL"), os.getenv("AGENT_PASSWORD")
    if not (email and password):
        return None
    try:
        resp = requests.post(
            f"{settings.api_base_url()}/auth/login",
            json={"email": email, "password": password},
            timeout=10,
        )
        if resp.ok:
            return resp.json().get("access_token")
    except requests.exceptions.RequestException:
        pass
    return None


def _get_token(refresh: bool = False) -> str:
    global _cached_token
    with _token_lock:
        if refresh or not _cached_token:
            _cached_token = _login_token() or os.getenv("API_JWT_TOKEN", "")
        return _cached_token


def _get_headers(refresh: bool = False) -> dict:
    return {"Authorization": f"Bearer {_get_token(refresh)}"}


def _call_api(method: str, endpoint: str, params: dict | None = None) -> dict | list:
    """GET/POST helper with OTel tracing. Returns parsed JSON, or {"error": ...}, or {"not_found": True}."""
    url = f"{settings.api_base_url()}{endpoint}"
    log = logger.bind(poc_id="POC-01", phase=settings.PHASE, operation="api_call")
    with tracer.start_as_current_span("api.call") as span:
        span.set_attribute("api.endpoint", endpoint)
        span.set_attribute("api.method", method.upper())
        start = time.time()
        try:
            response = requests.request(
                method, url, headers=_get_headers(), params=params, timeout=10
            )
            if response.status_code == 401 and (
                os.getenv("AGENT_EMAIL") and os.getenv("AGENT_PASSWORD")
            ):
                response = requests.request(
                    method, url, headers=_get_headers(refresh=True), params=params, timeout=10
                )
            span.set_attribute("api.status_code", response.status_code)
            log.info(
                "api_called",
                endpoint=endpoint,
                status_code=response.status_code,
                duration_ms=int((time.time() - start) * 1000),
            )
            if response.status_code == 404:
                return {"not_found": True}
            if response.status_code in (401, 403):
                return {
                    "error": "Authentication with the Phase 1 API failed. Set AGENT_EMAIL/AGENT_PASSWORD "
                    "or a fresh API_JWT_TOKEN in .env."
                }
            response.raise_for_status()
            return response.json()
        except requests.exceptions.ConnectionError:
            log.error("api_unavailable", endpoint=endpoint)
            span.set_attribute("api.error", "connection_refused")
            return {"error": "Phase 1 API is unavailable. Please ensure it is running on port 8000."}
        except requests.exceptions.Timeout:
            log.error("api_timeout", endpoint=endpoint)
            span.set_attribute("api.error", "timeout")
            return {"error": "Phase 1 API timed out. Please try again."}
        except requests.exceptions.RequestException as exc:
            log.warning("api_http_error", endpoint=endpoint, error=str(exc))
            span.set_attribute("api.error", type(exc).__name__)
            return {"error": f"API error: {exc}"}
        except ValueError:
            return {"error": "API returned an unreadable response."}


def _summarize_if_long(text: str, threshold: int = settings.SUMMARY_THRESHOLD) -> str:
    """Summarize text only if it exceeds `threshold` characters."""
    if len(text) <= threshold:
        return text
    from agent.summarizer import summarize_text

    return summarize_text(text)


def _clean_id(value: str) -> str | None:
    value = str(value).strip().lstrip("#")
    return value if value.isdigit() else None


def _money(value) -> str:
    try:
        return f"₹{float(value):,.0f}"
    except (TypeError, ValueError):
        return "N/A"


def _traced(name: str, tool_input: str = ""):
    span_cm = tracer.start_as_current_span("agent.tool_call")
    span = span_cm.__enter__()
    span.set_attribute("tool.name", name)
    span.set_attribute("tool.input", tool_input)
    return span_cm, span


def _finish(span_cm, span, name: str, result: str, ok: bool = True) -> str:
    span.set_attribute("tool.output_length", len(result))
    if not ok:
        span.set_attribute("tool.error", result[:200])
    span_cm.__exit__(None, None, None)
    log = logger.bind(poc_id="POC-01", phase=settings.PHASE, operation=name)
    (log.info if ok else log.error)("tool_executed", tool=name, status="success" if ok else "error")
    return result


@tool
def get_application_details(application_id: str) -> str:
    """Retrieve complete details of a specific loan application including status history.
    Use this when the user asks about a specific application by its ID.
    Input: application_id (string, e.g., '1' or '42')"""
    span_cm, span = _traced("get_application_details", str(application_id))
    app_id = _clean_id(application_id)
    if app_id is None:
        return _finish(span_cm, span, "get_application_details",
                       f"Error: '{application_id}' is not a valid application ID (expected a number).", False)
    data = _call_api("GET", f"/applications/{app_id}")
    if isinstance(data, dict) and data.get("not_found"):
        return _finish(span_cm, span, "get_application_details", f"Application {app_id} not found.")
    if isinstance(data, dict) and "error" in data:
        return _finish(span_cm, span, "get_application_details", data["error"], False)

    applicant = data.get("applicant") or {}
    result = (
        f"Application ID: {data.get('id')}\n"
        f"Applicant: {applicant.get('name', 'N/A')} (applicant ID {data.get('applicant_id')})\n"
        f"Loan Type: {data.get('loan_type')}\n"
        f"Amount Requested: {_money(data.get('amount_requested'))}\n"
        f"Tenure: {data.get('tenure_months')} months\n"
        f"Status: {str(data.get('status')).upper()}\n"
        f"Submitted: {str(data.get('submitted_at') or 'N/A')[:10]}\n"
        f"Purpose: {data.get('purpose') or 'N/A'}"
    )
    history = data.get("status_history") or []
    if history:
        latest = history[-1]
        result += (
            f"\nLatest Update: {latest.get('new_status')} by {latest.get('changed_by')} "
            f"— {latest.get('remarks') or 'No remarks'}"
        )
    return _finish(span_cm, span, "get_application_details", result)


@tool
def list_applications(status: str = "", loan_type: str = "") -> str:
    """List loan applications with optional filters by status and loan type.
    Use this when asked about multiple applications, counts or pipeline status.
    Input: status (optional: submitted/under_review/approved/rejected/disbursed),
           loan_type (optional: personal/home/auto)"""
    span_cm, span = _traced("list_applications", f"status={status} loan_type={loan_type}")
    status, loan_type = (status or "").strip().lower(), (loan_type or "").strip().lower()
    params = {k: v for k, v in (("status", status), ("loan_type", loan_type)) if v}
    params["limit"] = 100
    data = _call_api("GET", "/applications", params=params)
    if isinstance(data, dict) and "error" in data:
        return _finish(span_cm, span, "list_applications", data["error"], False)

    items = data.get("items", []) if isinstance(data, dict) else data
    total = data.get("total_count", len(items)) if isinstance(data, dict) else len(items)
    if not items:
        return _finish(span_cm, span, "list_applications",
                       "No applications found matching the criteria"
                       + (f" (status={status})" if status else "")
                       + (f" (loan_type={loan_type})" if loan_type else "") + ".")

    summary = f"Found {total} application(s)"
    summary += f" with status '{status}'" if status else ""
    summary += f" of type '{loan_type}'" if loan_type else ""
    summary += ":\n"
    for app in items[:10]:
        applicant = (app.get("applicant") or {}).get("name", "N/A")
        summary += (
            f"- ID {app.get('id')}: {app.get('loan_type')} loan {_money(app.get('amount_requested'))} "
            f"— {app.get('status')} ({applicant})\n"
        )
    if total > 10:
        summary += f"... and {total - 10} more."
    return _finish(span_cm, span, "list_applications", _summarize_if_long(summary))


@tool
def get_dashboard_summary() -> str:
    """Get the dashboard summary showing total applications by status and loan type.
    Use this for overview questions like 'how many applications are there' or 'what is the pipeline status'."""
    span_cm, span = _traced("get_dashboard_summary")
    data = _call_api("GET", "/dashboard/summary")
    if isinstance(data, dict) and ("error" in data or data.get("not_found")):
        return _finish(span_cm, span, "get_dashboard_summary",
                       data.get("error", "Dashboard summary not found."), False)
    result = "Dashboard Summary:\n"
    result += f"Total Applications: {data.get('total_applications', 0)}\n"
    result += f"Total Amount Requested: {_money(data.get('total_amount_requested', 0))}\n\nBy Status:\n"
    for key, count in (data.get("by_status") or {}).items():
        result += f"  {key}: {count}\n"
    result += "\nBy Loan Type:\n"
    for key, count in (data.get("by_loan_type") or {}).items():
        result += f"  {key}: {count}\n"
    return _finish(span_cm, span, "get_dashboard_summary", result)


_policy_components: dict = {}


def _policy_answer(query: str) -> str:
    """RAG answer from the manual; falls back to saved offline answers if Gemini/Chroma is unavailable."""
    from rag import offline
    from rag.rag_chain import answer_question, build_rag_chain

    if "chain" not in _policy_components:
        try:
            chain, retriever = build_rag_chain()
            _policy_components.update(chain=chain, retriever=retriever)
        except Exception as exc:  # missing key, no Chroma, etc.
            logger.warning("policy_rag_unavailable", error_type=type(exc).__name__)
            return offline.answer_offline(query, reason=type(exc).__name__)["answer"]
    result = answer_question(
        query, _policy_components["chain"], _policy_components["retriever"], offline_fallback=True
    )
    return result["answer"]


@tool
def search_loan_policy(query: str) -> str:
    """Search the loan application policy manual to answer questions about procedures, eligibility, and requirements.
    Use this for questions about: document requirements, eligibility criteria, processing times, EMI calculation,
    loan types, status rules, fees, and general process questions.
    Input: query (natural language question about loan policies)"""
    span_cm, span = _traced("search_loan_policy", str(query))
    span.set_attribute("tool.query", str(query))
    try:
        answer = _policy_answer(str(query))
    except Exception as exc:
        return _finish(span_cm, span, "search_loan_policy",
                       f"Error searching the policy manual: {type(exc).__name__}", False)
    return _finish(span_cm, span, "search_loan_policy", answer)


@tool
def get_applicant_details(applicant_id: str) -> str:
    """Retrieve details about a specific loan applicant including their profile and credit information.
    Use this when asked about an applicant's background, credit score, or income.
    Input: applicant_id (string, numeric ID)"""
    span_cm, span = _traced("get_applicant_details", str(applicant_id))
    app_id = _clean_id(applicant_id)
    if app_id is None:
        return _finish(span_cm, span, "get_applicant_details",
                       f"Error: '{applicant_id}' is not a valid applicant ID (expected a number).", False)
    data = _call_api("GET", f"/applicants/{app_id}")
    if isinstance(data, dict) and data.get("not_found"):
        return _finish(span_cm, span, "get_applicant_details", f"Applicant {app_id} not found.")
    if isinstance(data, dict) and "error" in data:
        return _finish(span_cm, span, "get_applicant_details", data["error"], False)
    result = (
        f"Applicant ID: {data.get('id')}\n"
        f"Name: {data.get('name')}\n"
        f"Email: {data.get('email')}\n"
        f"Employment Status: {data.get('employment_status')}\n"
        f"Annual Income: {_money(data.get('annual_income', 0))}\n"
        f"Credit Score: {data.get('credit_score') or 'Not provided'}"
    )
    return _finish(span_cm, span, "get_applicant_details", result)


def _safe(func, name: str):
    """Make sure an unexpected bug inside a tool becomes an error string instead of crashing the agent."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as exc:
            logger.error("tool_crashed", tool=name, error_type=type(exc).__name__, error=str(exc))
            return f"Error: the {name} tool failed unexpectedly ({type(exc).__name__})."

    return wrapper


ALL_TOOLS = [
    get_application_details,
    list_applications,
    get_dashboard_summary,
    search_loan_policy,
    get_applicant_details,
]
for _t in ALL_TOOLS:
    _t.func = _safe(_t.func, _t.name)
