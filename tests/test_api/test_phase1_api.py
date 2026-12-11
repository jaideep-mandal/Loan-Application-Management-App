from __future__ import annotations

import pytest


def _create_application(client, headers, applicant_id, **overrides):
    payload = {
        "applicant_id": applicant_id,
        "loan_type": "personal",
        "amount_requested": 100000.0,
        "tenure_months": 24,
        "purpose": "Home renovation",
    }
    payload.update(overrides)
    return client.post("/api/v1/applications", json=payload, headers=headers)


def test_post_application_returns_201(client, auth_headers, test_applicant):
    response = _create_application(
        client, auth_headers, test_applicant["id"], loan_type="personal"
    )
    assert response.status_code == 201
    data = response.json()
    assert data["id"] is not None
    assert data["status"] == "submitted"
    assert data["loan_type"] == "personal"
    assert data["amount_requested"] == 100000.0
    assert data["status_history"][0]["new_status"] == "submitted"


def test_post_application_missing_fields_returns_422(client, auth_headers, test_applicant):
    response = client.post(
        "/api/v1/applications",
        json={"applicant_id": test_applicant["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 422
    assert "loan_type" in str(response.json()["detail"])


def test_get_application_includes_nested_details(client, auth_headers, test_applicant):
    created = _create_application(client, auth_headers, test_applicant["id"])
    response = client.get(
        f"/api/v1/applications/{created.json()['id']}",
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["applicant"]["email"] == test_applicant["email"]
    assert isinstance(data["status_history"], list)
    assert data["status_history"][0]["new_status"] == "submitted"


def test_get_application_not_found(client, auth_headers):
    response = client.get("/api/v1/applications/99999", headers=auth_headers)
    assert response.status_code == 404
    assert "detail" in response.json()


def test_get_applicant_by_id(client, auth_headers, test_applicant):
    response = client.get(
        f"/api/v1/applicants/{test_applicant['id']}",
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["email"] == test_applicant["email"]


def test_patch_status_valid_transition_records_history(
    client, auth_headers, test_applicant
):
    created = _create_application(client, auth_headers, test_applicant["id"])
    application_id = created.json()["id"]
    response = client.patch(
        f"/api/v1/applications/{application_id}/status",
        json={"new_status": "under_review", "remarks": "Starting review"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    detail = client.get(
        f"/api/v1/applications/{application_id}", headers=auth_headers
    ).json()
    assert detail["status"] == "under_review"
    assert len(detail["status_history"]) == 2
    assert detail["status_history"][1]["changed_by"] == "officer@test.com"


def test_get_application_history(client, auth_headers, test_applicant):
    created = _create_application(client, auth_headers, test_applicant["id"])
    application_id = created.json()["id"]
    client.patch(
        f"/api/v1/applications/{application_id}/status",
        json={"new_status": "under_review"},
        headers=auth_headers,
    )
    response = client.get(
        f"/api/v1/applications/{application_id}/history",
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert [entry["new_status"] for entry in response.json()] == [
        "submitted",
        "under_review",
    ]


def test_post_document_metadata(client, auth_headers, test_applicant):
    created = _create_application(client, auth_headers, test_applicant["id"])
    application_id = created.json()["id"]
    response = client.post(
        f"/api/v1/applications/{application_id}/documents",
        json={"doc_type": "id_proof", "file_name": "identity.pdf"},
        headers=auth_headers,
    )
    assert response.status_code == 201
    assert response.json()["verified"] is False
    assert response.json()["application_id"] == application_id


def test_patch_status_without_jwt_returns_401(client):
    response = client.patch(
        "/api/v1/applications/1/status",
        json={"new_status": "under_review", "remarks": "test"},
    )
    assert response.status_code == 401


def test_list_applications_filters_and_paginates(
    client, auth_headers, test_applicant
):
    for purpose in ("First", "Second"):
        assert _create_application(
            client,
            auth_headers,
            test_applicant["id"],
            purpose=purpose,
        ).status_code == 201
    assert _create_application(
        client,
        auth_headers,
        test_applicant["id"],
        loan_type="auto",
        purpose="Car",
    ).status_code == 201

    response = client.get(
        "/api/v1/applications?status=submitted&loan_type=personal&page=1&limit=1",
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total_count"] == 2
    assert len(data["items"]) == 1
    assert data["items"][0]["status"] == "submitted"
    assert data["items"][0]["loan_type"] == "personal"


def test_list_applications_rejects_invalid_status(client, auth_headers):
    response = client.get(
        "/api/v1/applications?status=invalid",
        headers=auth_headers,
    )
    assert response.status_code == 400


def test_dashboard_summary_returns_counts(client, auth_headers, test_applicant):
    created = _create_application(client, auth_headers, test_applicant["id"])
    assert created.status_code == 201
    response = client.get("/api/v1/dashboard/summary", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total_applications"] == 1
    assert data["by_status"]["submitted"] == 1
    assert data["by_loan_type"]["personal"] == 1
    assert data["total_amount_requested"] == 100000.0


def test_dashboard_summary_is_zeroed_when_empty(client, auth_headers):
    response = client.get("/api/v1/dashboard/summary", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total_applications"] == 0
    assert all(value == 0 for value in data["by_status"].values())
    assert all(value == 0 for value in data["by_loan_type"].values())
    assert data["total_amount_requested"] == 0


def test_auth_register_rejects_duplicate_and_weak_password(client):
    valid = {"name": "Test", "email": "unique@test.com", "password": "Strong123"}
    assert client.post("/api/v1/auth/register", json=valid).status_code == 201
    assert client.post("/api/v1/auth/register", json=valid).status_code == 409
    weak = {"name": "Weak", "email": "weak@test.com", "password": "weakpass"}
    assert client.post("/api/v1/auth/register", json=weak).status_code == 422


@pytest.mark.parametrize(
    ("old_status", "new_status", "valid"),
    [
        ("submitted", "under_review", True),
        ("under_review", "approved", True),
        ("under_review", "rejected", True),
        ("approved", "disbursed", True),
        ("rejected", "disbursed", False),
        ("approved", "submitted", False),
    ],
)
def test_status_transition_api_contract(
    client, auth_headers, test_applicant, old_status, new_status, valid
):
    created = _create_application(client, auth_headers, test_applicant["id"])
    application_id = created.json()["id"]
    path_to_status = {
        "submitted": [],
        "under_review": ["under_review"],
        "approved": ["under_review", "approved"],
        "rejected": ["under_review", "rejected"],
        "disbursed": ["under_review", "approved", "disbursed"],
    }
    for step in path_to_status[old_status]:
        response = client.patch(
            f"/api/v1/applications/{application_id}/status",
            json={"new_status": step},
            headers=auth_headers,
        )
        assert response.status_code == 200

    response = client.patch(
        f"/api/v1/applications/{application_id}/status",
        json={"new_status": new_status},
        headers=auth_headers,
    )
    assert response.status_code == (200 if valid else 400)


def test_auth_me_returns_signed_in_user(client, auth_headers):
    response = client.get("/api/v1/auth/me", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["email"] == "officer@test.com" and response.json()["name"] == "Test Officer"


def test_tokens_from_before_an_api_restart_are_rejected(client, auth_headers, monkeypatch):
    import app.utils.auth as auth_utils

    monkeypatch.setattr(auth_utils, "BOOT_ID", "restarted")
    assert client.get("/api/v1/auth/me", headers=auth_headers).status_code == 401
    assert client.get("/api/v1/applications", headers=auth_headers).status_code == 401
