"""FastMCP server exposing the Phase 1 REST API as six loan-management tools.

Run (stdio):  python -m mcp_server.mcp_app
Run (HTTP):   MCP_TRANSPORT=http python -m mcp_server.mcp_app   # http://127.0.0.1:8080/mcp
"""
from __future__ import annotations

import os
import time

import requests
import structlog
from fastmcp import FastMCP
from opentelemetry import trace

from agent import tools as api_auth  # reuse token login/refresh from Phase 3
from mcp_server import settings

mcp = FastMCP("Loan Application Management MCP Server")
logger = structlog.get_logger("mcp.server")
tracer = trace.get_tracer("mcp-server")

TOOL_NAMES = (
    "submit_loan_application",
    "get_application_details",
    "update_application_status",
    "list_applications_by_filter",
    "get_dashboard_summary",
    "upload_document_metadata",
)


def _error_text(resp: requests.Response) -> str:
    try:
        detail = resp.json().get("detail")
    except ValueError:
        detail = None
    if isinstance(detail, list):  # FastAPI validation errors
        detail = "; ".join(
            f"{'.'.join(str(p) for p in e.get('loc', [])[1:])}: {e.get('msg')}" for e in detail
        )
    return str(detail or resp.text or resp.reason)


def _api(method: str, path: str, body: dict | None = None, params: dict | None = None) -> dict:
    """Call the Phase 1 API. Never raises: failures come back as {"error": ..., "status_code": ...}."""
    url = f"{api_auth.settings.api_base_url()}{path}"
    try:
        for attempt in (0, 1):
            resp = requests.request(
                method, url, headers=api_auth._get_headers(refresh=bool(attempt)),
                json=body, params=params, timeout=10,
            )
            if resp.status_code != 401 or attempt:
                break
        if resp.status_code == 404:
            return {"error": "not_found", "detail": f"Resource at {path} not found", "status_code": 404}
        if resp.status_code in (401, 403):
            return {"error": "forbidden" if resp.status_code == 403 else "unauthorized",
                    "detail": _error_text(resp), "status_code": resp.status_code}
        if resp.status_code >= 400:
            return {"error": "request_rejected", "detail": _error_text(resp),
                    "status_code": resp.status_code}
        data = resp.json()
        return data if isinstance(data, dict) else {"items": data}
    except requests.exceptions.ConnectionError:
        return {"error": "api_unavailable",
                "detail": "Phase 1 API is unavailable. Please ensure it is running on port 8000."}
    except requests.exceptions.Timeout:
        return {"error": "api_timeout", "detail": "Phase 1 API timed out. Please try again."}
    except (requests.exceptions.RequestException, ValueError) as exc:
        return {"error": "api_error", "detail": f"{type(exc).__name__}: {exc}"}


def _run(tool_name: str, attributes: dict, call):
    """Run a tool body inside an `mcp.tool_invoke` span with structured logging."""
    log = logger.bind(poc_id="POC-01", phase=settings.PHASE, tool=tool_name)
    start = time.time()
    with tracer.start_as_current_span("mcp.tool_invoke") as span:
        span.set_attribute("mcp.tool_name", tool_name)
        for key, value in attributes.items():
            span.set_attribute(f"mcp.input.{key}", value)
        result = call()
        ok = "error" not in result
        span.set_attribute("mcp.success", ok)
        if not ok:
            span.set_attribute("mcp.error", str(result.get("error")))
        duration_ms = int((time.time() - start) * 1000)
        if ok:
            log.info("mcp_tool_called", duration_ms=duration_ms, status="success", inputs=attributes)
        else:
            log.error("mcp_tool_error", duration_ms=duration_ms, status="error",
                      error=result.get("error"), inputs=attributes)
        return result


@mcp.tool()
def submit_loan_application(
    applicant_id: int,
    loan_type: str,
    amount_requested: float,
    tenure_months: int,
    purpose: str,
) -> dict:
    """Submit a new loan application for an existing applicant.
    loan_type must be one of: personal, home, auto.
    amount_requested must be at least 10000; maximums are 2500000 (personal), 5000000 (auto), 50000000 (home).
    tenure_months must be between 6 and 360.
    Returns the created application with its assigned ID."""
    return _run(
        "submit_loan_application",
        {"applicant_id": applicant_id, "loan_type": loan_type, "amount": amount_requested},
        lambda: _api("POST", "/applications", body={
            "applicant_id": applicant_id,
            "loan_type": (loan_type or "").strip().lower(),
            "amount_requested": amount_requested,
            "tenure_months": tenure_months,
            "purpose": purpose,
        }),
    )


@mcp.tool()
def get_application_details(application_id: int) -> dict:
    """Retrieve full details of a specific loan application including status history.
    Returns application fields, applicant info, documents, and complete status history."""
    return _run("get_application_details", {"application_id": application_id},
                lambda: _api("GET", f"/applications/{application_id}"))


@mcp.tool()
def update_application_status(application_id: int, new_status: str, remarks: str) -> dict:
    """Update the status of a loan application.
    new_status must be one of: under_review, approved, rejected, disbursed.
    Allowed order: submitted -> under_review -> approved/rejected -> disbursed; backward moves are rejected.
    remarks is required and will be recorded in the audit trail.
    Returns success confirmation."""
    return _run(
        "update_application_status",
        {"application_id": application_id, "new_status": new_status},
        lambda: _api("PATCH", f"/applications/{application_id}/status", body={
            "new_status": (new_status or "").strip().lower(), "remarks": remarks,
        }),
    )


@mcp.tool()
def list_applications_by_filter(
    status: str = "", loan_type: str = "", page: int = 1, limit: int = 10
) -> dict:
    """List loan applications with optional filters.
    status options: submitted, under_review, approved, rejected, disbursed.
    loan_type options: personal, home, auto.
    Returns paginated list with total count."""
    params: dict = {"page": page, "limit": limit}
    if status:
        params["status"] = status.strip().lower()
    if loan_type:
        params["loan_type"] = loan_type.strip().lower()
    return _run("list_applications_by_filter",
                {"status": status or "", "loan_type": loan_type or "", "page": page, "limit": limit},
                lambda: _api("GET", "/applications", params=params))


@mcp.tool()
def get_dashboard_summary() -> dict:
    """Get the dashboard summary showing total applications by status and loan type.
    Returns total count, total amount requested, breakdown by status, and breakdown by loan type."""
    return _run("get_dashboard_summary", {}, lambda: _api("GET", "/dashboard/summary"))


@mcp.tool()
def upload_document_metadata(application_id: int, doc_type: str, file_name: str) -> dict:
    """Record that a document has been uploaded for a loan application (metadata only, no file is stored).
    doc_type must be one of: id_proof, income_proof, bank_statement, property_docs, employment_letter.
    file_name is the name of the uploaded file.
    Returns the created document record."""
    return _run(
        "upload_document_metadata",
        {"application_id": application_id, "doc_type": doc_type},
        lambda: _api("POST", f"/applications/{application_id}/documents", body={
            "doc_type": (doc_type or "").strip().lower(), "file_name": file_name,
        }),
    )


def main() -> None:
    settings.setup_observability()
    transport = os.getenv("MCP_TRANSPORT", "stdio").lower()
    logger.info("mcp_server_starting", port=settings.MCP_PORT, tool_count=len(TOOL_NAMES),
                transport=transport, poc_id="POC-01", phase=settings.PHASE)
    if transport in ("http", "streamable-http"):
        mcp.run(transport="http", host=settings.MCP_HOST, port=settings.MCP_PORT)
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
