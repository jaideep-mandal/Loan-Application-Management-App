"""Agent 1: fetch application, applicant and documents through the Phase 4 MCP tool."""
from __future__ import annotations

from mcp_server import mcp_app
from multi_agent.agents._common import agent_node


@agent_node("data_collector")
def data_collector(state: dict):
    app_id = str(state["application_id"])
    errors = list(state.get("errors", []))
    if not app_id.isdigit():
        return {"errors": errors + [f"Invalid application id '{app_id}'"]}, "Invalid application id", {}

    details = mcp_app.get_application_details(application_id=int(app_id))
    if details.get("error") == "not_found":
        return {"errors": errors + [f"Application {app_id} not found"]}, f"Application {app_id} not found", {}
    if "error" in details:
        msg = f"Failed to fetch application {app_id}: {details.get('detail') or details['error']}"
        return {"errors": errors + [msg]}, msg, {}

    applicant = details.get("applicant") or {}
    if not applicant and details.get("applicant_id"):
        applicant = mcp_app._api("GET", f"/applicants/{details['applicant_id']}")
        if "error" in applicant:
            applicant = {}
    if not applicant:
        msg = f"Applicant data for application {app_id} is unavailable"
        return {"errors": errors + [msg]}, msg, {}

    documents = details.get("documents") or []
    application = {k: v for k, v in details.items() if k not in ("applicant", "documents", "status_history")}
    message = (f"Collected data for application {app_id}: {len(documents)} documents, "
               f"credit score {applicant.get('credit_score', 'unknown')}")
    return (
        {"application_data": application, "applicant_data": applicant, "documents": documents},
        message,
        {"documents_count": len(documents)},
    )
