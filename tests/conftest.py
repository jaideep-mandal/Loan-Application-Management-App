from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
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
