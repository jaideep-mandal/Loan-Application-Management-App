from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
import requests
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

os.environ.setdefault("DATABASE_URL", "sqlite://")

from app.database import Base, get_db
from app.main import app
from app.models.user import User
from app.utils.auth import hash_password

# Phase 2-5 packages live at the repo root. .env is loaded only after the backend
# app has been imported so the in-memory test DATABASE_URL above always wins.
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")


# --- Phase 2-5 fixtures -------------------------------------------------------


@pytest.fixture(scope="session")
def live_chain():
    """Real RAG chain; requires GOOGLE_API_KEY and a populated ./chroma_db."""
    if not os.getenv("GOOGLE_API_KEY"):
        pytest.skip("GOOGLE_API_KEY not set")
    from rag.rag_chain import build_rag_chain

    chain, retriever = build_rag_chain()
    if not retriever.invoke("loan"):
        pytest.skip("ChromaDB collection is empty; run `python -m rag.ingest` first")
    return chain, retriever


@pytest.fixture
def running_api():
    """Skip unless the Phase 1 API is reachable and the agent can authenticate against it."""
    from agent import tools

    try:
        resp = requests.get(
            f"{tools.settings.api_base_url()}/dashboard/summary",
            headers=tools._get_headers(refresh=True),
            timeout=3,
        )
    except requests.exceptions.RequestException:
        pytest.skip("Phase 1 API not running")
    if resp.status_code != 200:
        pytest.skip("Phase 1 API reachable but agent credentials are not configured (AGENT_EMAIL/AGENT_PASSWORD)")


@pytest.fixture
def live_llm():
    if not os.getenv("GOOGLE_API_KEY"):
        pytest.skip("GOOGLE_API_KEY not set")


# --- Phase 1 fixtures ---------------------------------------------------------


@pytest.fixture
def test_engine():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=test_engine)
    yield test_engine
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


@pytest.fixture
def db_session(test_engine):
    test_session_factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = test_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(test_engine):
    test_session_factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    def override_get_db():
        session = test_session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def auth_token(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Test Officer",
            "email": "officer@test.com",
            "password": "Test@1234",
        },
    )
    assert response.status_code == 201
    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": "officer@test.com", "password": "Test@1234"},
    )
    assert login_response.status_code == 200
    return login_response.json()["access_token"]


@pytest.fixture
def auth_headers(auth_token):
    return {"Authorization": f"Bearer {auth_token}"}


@pytest.fixture
def test_applicant(client, auth_headers):
    response = client.post(
        "/api/v1/applicants",
        json={
            "name": "Test Applicant",
            "email": "applicant@test.com",
            "phone": "9876543210",
            "credit_score": 720,
            "annual_income": 600000.0,
            "employment_status": "salaried",
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def test_user(db_session):
    user = User(
        name="Test Officer",
        email="db-officer@test.com",
        hashed_password=hash_password("Test@1234"),
        role="loan_officer",
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user
