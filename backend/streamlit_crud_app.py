from __future__ import annotations

import json
import os
from typing import Any

import requests
import streamlit as st
from dotenv import load_dotenv


load_dotenv()
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000/api/v1").rstrip("/")
REQUEST_TIMEOUT = 10

st.set_page_config(
    page_title="LoanDesk | Application Management",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
    html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
    .stApp { background: linear-gradient(140deg, #f7f9fc 0%, #eef4f7 100%); }
    h1, h2, h3 { font-family: 'Manrope', sans-serif; color: #152b3c; }
    .hero-card { background: linear-gradient(120deg, #123b52, #176b70); color: white;
        border-radius: 18px; padding: 1.4rem 1.8rem; margin-bottom: 1rem; }
    .hero-card h2 { color: white; margin-bottom: .25rem; }
    .subtle { color: #637789; }
    div[data-testid="stMetric"] { background: white; border: 1px solid #e5edf1;
        border-radius: 14px; padding: 1rem; box-shadow: 0 6px 20px #1f3a4d0b; }
    div.stButton > button[kind="primary"] { background: #176b70; border: 0; color: #fff; }
    label, label p, [data-testid="stWidgetLabel"] p, [data-testid="stMarkdownContainer"] p { color: #152b3c; }
    button[data-baseweb="tab"] p { color: #3d5668; font-weight: 600; }
    button[data-baseweb="tab"][aria-selected="true"] p { color: #176b70; }
    div[data-baseweb="input"], div[data-baseweb="select"] > div { background: #fff; border-color: #c9d7de; }
    input, textarea { color: #152b3c !important; background: #fff !important; }
    div[data-testid="stForm"] { background: #fff; border: 1px solid #e5edf1; border-radius: 14px; }
    div[data-testid="stFormSubmitButton"] button, div.stButton > button { color: #152b3c; }
    div[data-testid="stFormSubmitButton"] button[kind="primary"], div[data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"],
    div.stButton > button[kind="primary"], button[kind="primary"] p, button[kind="primaryFormSubmit"] p { color: #fff !important; }
    button[kind="primaryFormSubmit"] { background: #176b70 !important; }
    .profile-card { background: linear-gradient(135deg, #f0f7fa 0%, #e8f2f7 100%); border: 1px solid #d1e3ea;
        border-radius: 14px; padding: 1rem; margin-bottom: 1rem; cursor: pointer; transition: all 0.3s ease; }
    .profile-card:hover { box-shadow: 0 8px 24px #1f3a4d15; transform: translateY(-2px); background: linear-gradient(135deg, #e8f0f6 0%, #dfe9f2 100%); }
    .profile-card-header { display: flex; align-items: center; gap: 0.75rem; }
    .profile-avatar { width: 48px; height: 48px; border-radius: 50%; background: linear-gradient(135deg, #176b70, #0f5460);
        display: flex; align-items: center; justify-content: center; color: white; font-weight: 700; font-size: 1.25rem; }
    .profile-name { font-weight: 600; color: #152b3c; font-size: 1rem; }
    .profile-role { font-size: 0.85rem; color: #637789; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero-card">
      <h2>LoanDesk</h2>
      <div>One workspace for application intake, review, and portfolio visibility.</div>
    </div>
    """,
    unsafe_allow_html=True,
)


def _headers() -> dict[str, str]:
    token = st.session_state.get("jwt_token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def _request(method: str, endpoint: str, **kwargs: Any) -> requests.Response | None:
    try:
        response = requests.request(
            method,
            f"{API_BASE_URL}{endpoint}",
            headers={**_headers(), **kwargs.pop("headers", {})},
            timeout=REQUEST_TIMEOUT,
            **kwargs,
        )
        if response.status_code >= 400:
            detail = response.json().get("detail", response.text)
            st.error(f"API error ({response.status_code}): {detail}")
            return None
        return response
    except requests.RequestException as exc:
        st.error(f"Could not reach the API at {API_BASE_URL}: {exc}")
        return None


def _auth_tab() -> None:
    login_tab, register_tab = st.tabs(["Log in", "Create account"])
    with login_tab:
        with st.form("login_form"):
            email = st.text_input("Email", key="login_email")
            password = st.text_input("Password", type="password", key="login_password")
            submitted = st.form_submit_button("Log in", type="primary")
        if submitted:
            response = _request(
                "POST", "/auth/login", json={"email": email, "password": password}
            )
            if response is not None:
                st.session_state.jwt_token = response.json()["access_token"]
                st.session_state.user_email = email
                st.session_state.user_name = email.split("@")[0].title()
                st.success("You are signed in.")
                st.rerun()

    with register_tab:
        with st.form("register_form"):
            name = st.text_input("Full name", key="register_name")
            email = st.text_input("Email", key="register_email")
            password = st.text_input(
                "Password (8+ characters, one uppercase letter and one digit)",
                type="password",
                key="register_password",
            )
            submitted = st.form_submit_button("Create account", type="primary")
        if submitted:
            response = _request(
                "POST",
                "/auth/register",
                json={"name": name, "email": email, "password": password},
            )
            if response is not None:
                st.session_state.jwt_token = response.json()["access_token"]
                st.session_state.user_email = email
                st.session_state.user_name = name
                st.success("Account created. Welcome to LoanDesk!")
                st.rerun()


def _dashboard_tab() -> None:
    response = _request("GET", "/dashboard/summary")
    if response is None:
        return
    data = response.json()
    metric_columns = st.columns(3)
    metric_columns[0].metric("Applications", data["total_applications"])
    metric_columns[1].metric(
        "Amount requested",
        f"₹{data['total_amount_requested']:,.0f}",
    )
    active = data["by_status"].get("under_review", 0)
    metric_columns[2].metric("Under review", active)
    left, right = st.columns(2)
    with left:
        st.subheader("Pipeline by status")
        st.bar_chart(data["by_status"])
    with right:
        st.subheader("Applications by loan type")
        st.bar_chart(data["by_loan_type"])


def _submit_application_tab() -> None:
    st.subheader("New application")
    with st.form("application_form"):
        applicant_col, loan_col = st.columns(2)
        with applicant_col:
            name = st.text_input("Applicant name")
            email = st.text_input("Applicant email")
            phone = st.text_input("Phone")
            credit_score = st.number_input("Credit score", min_value=300, max_value=900, value=700)
            annual_income = st.number_input("Annual income (₹)", min_value=1.0, value=600_000.0)
            employment_status = st.selectbox(
                "Employment status", ["salaried", "self_employed", "unemployed"]
            )
        with loan_col:
            loan_type = st.selectbox("Loan type", ["personal", "home", "auto"])
            amount = st.number_input("Amount requested (₹)", min_value=10_000.0, value=100_000.0)
            tenure = st.number_input("Tenure (months)", min_value=6, max_value=360, value=24)
            purpose = st.text_area("Purpose", max_chars=500)
        submitted = st.form_submit_button("Submit application", type="primary")

    if not submitted:
        return
    applicant_response = _request(
        "POST",
        "/applicants",
        json={
            "name": name,
            "email": email,
            "phone": phone,
            "credit_score": credit_score,
            "annual_income": annual_income,
            "employment_status": employment_status,
        },
    )
    if applicant_response is None:
        return
    application_response = _request(
        "POST",
        "/applications",
        json={
            "applicant_id": applicant_response.json()["id"],
            "loan_type": loan_type,
            "amount_requested": amount,
            "tenure_months": tenure,
            "purpose": purpose,
        },
    )
    if application_response is not None:
        st.success(f"Application #{application_response.json()['id']} submitted.")


def _management_tab() -> None:
    st.subheader("Application management")
    filter_col1, filter_col2, filter_col3 = st.columns([1, 1, 1])
    with filter_col1:
        status_filter = st.selectbox(
            "Status", ["All", "submitted", "under_review", "approved", "rejected", "disbursed"]
        )
    with filter_col2:
        type_filter = st.selectbox("Loan type", ["All", "personal", "home", "auto"])
    with filter_col3:
        page_size = st.selectbox("Rows", [20, 50, 100], index=0)

    params: dict[str, Any] = {"page": 1, "limit": page_size}
    if status_filter != "All":
        params["status"] = status_filter
    if type_filter != "All":
        params["loan_type"] = type_filter
    response = _request("GET", "/applications", params=params)
    if response is None:
        return
    data = response.json()
    items = data["items"]
    st.caption(f"{data['total_count']} matching applications")
    st.dataframe(
        [
            {
                "ID": item["id"],
                "Applicant": item.get("applicant", {}).get("name", ""),
                "Loan type": item["loan_type"],
                "Amount (₹)": item["amount_requested"],
                "Status": item["status"],
                "Submitted": item["submitted_at"],
            }
            for item in items
        ],
        use_container_width=True,
        hide_index=True,
    )
    if not items:
        return

    application_id = st.selectbox(
        "Inspect application",
        [item["id"] for item in items],
        format_func=lambda value: f"Application #{value}",
    )
    detail_response = _request("GET", f"/applications/{application_id}")
    if detail_response is None:
        return
    details = detail_response.json()
    applicant = details["applicant"]
    detail_col, history_col = st.columns(2)
    with detail_col:
        st.markdown("#### Applicant and loan")
        st.write(
            {
                "Applicant": applicant["name"],
                "Email": applicant["email"],
                "Loan type": details["loan_type"],
                "Amount": details["amount_requested"],
                "Tenure (months)": details["tenure_months"],
                "Purpose": details["purpose"],
                "Status": details["status"],
            }
        )
        doc_bytes = json.dumps(details["documents"], indent=2).encode("utf-8")
        st.download_button(
            "Download document metadata",
            doc_bytes,
            file_name=f"application-{application_id}-documents.json",
            mime="application/json",
        )
    with history_col:
        st.markdown("#### Status history")
        for item in details["status_history"]:
            st.write(
                f"{item['changed_at']} · {item['old_status'] or '—'} → "
                f"{item['new_status']} · {item.get('remarks') or ''}"
            )

    with st.expander("Attach document metadata"):
        with st.form(f"document_form_{application_id}"):
            doc_type = st.selectbox(
                "Document type",
                [
                    "id_proof",
                    "income_proof",
                    "bank_statement",
                    "property_docs",
                    "employment_letter",
                ],
            )
            file_name = st.text_input("File name")
            add_document = st.form_submit_button("Save metadata")
        if add_document:
            document_response = _request(
                "POST",
                f"/applications/{application_id}/documents",
                json={"doc_type": doc_type, "file_name": file_name},
            )
            if document_response is not None:
                st.success("Document metadata saved.")

    allowed_next = {
        "submitted": ["under_review"],
        "under_review": ["approved", "rejected"],
        "approved": ["disbursed"],
        "rejected": [],
        "disbursed": [],
    }[details["status"]]
    if allowed_next:
        with st.form(f"status_form_{application_id}"):
            new_status = st.selectbox("Move status to", allowed_next)
            remarks = st.text_input("Review note (optional)")
            change_status = st.form_submit_button("Update status")
        if change_status:
            status_response = _request(
                "PATCH",
                f"/applications/{application_id}/status",
                json={"new_status": new_status, "remarks": remarks or None},
            )
            if status_response is not None:
                st.success("Application status updated.")
                st.rerun()


if not st.session_state.get("jwt_token"):
    _auth_tab()
else:
    with st.sidebar:
        user_name = st.session_state.get("user_name", "User")
        user_email = st.session_state.get("user_email", "")
        user_initials = "".join([w[0].upper() for w in user_name.split()])[:2]
        
        col1, col2 = st.columns([1, 4], gap="small")
        with col1:
            st.markdown(f'<div class="profile-avatar">{user_initials}</div>', unsafe_allow_html=True)
        with col2:
            st.markdown(f'<div class="profile-name">{user_name}</div>', unsafe_allow_html=True)
            st.markdown('<div class="profile-role">Loan Officer</div>', unsafe_allow_html=True)
        
        st.markdown('<div style="height: 12px;"></div>', unsafe_allow_html=True)
        
        if st.button("👤 View Profile", use_container_width=True, key="profile_btn"):
            st.session_state.show_profile = not st.session_state.get("show_profile", False)
        
        if st.session_state.get("show_profile"):
            st.divider()
            st.markdown("### Profile Details")
            st.markdown(f"**Name:** {user_name}")
            st.markdown(f"**Email:** {user_email}")
            st.markdown("**Role:** Loan Officer")
            st.markdown("**Status:** Active")
            st.divider()
            if st.button("🚪 Sign out", use_container_width=True, key="signout_btn", type="secondary"):
                st.session_state.pop("jwt_token", None)
                st.session_state.pop("user_email", None)
                st.session_state.pop("user_name", None)
                st.session_state.pop("show_profile", None)
                st.success("You have been signed out.")
                st.rerun()

    dashboard_tab, submit_tab, manage_tab = st.tabs(
        ["Portfolio dashboard", "Submit application", "Manage applications"]
    )
    with dashboard_tab:
        _dashboard_tab()
    with submit_tab:
        _submit_application_tab()
    with manage_tab:
        _management_tab()
