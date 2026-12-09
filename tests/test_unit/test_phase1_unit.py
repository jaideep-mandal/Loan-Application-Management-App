from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.models.application import ApplicationStatus
from app.models.document import DocumentType
from app.schemas.applicant import CreateApplicantSchema
from app.schemas.application import CreateApplicationSchema, CreateDocumentSchema
from app.services.application_service import validate_status_transition
from app.utils.finance import calculate_emi


def test_create_applicant_valid(db_session):
    applicant_data = CreateApplicantSchema(
        name="Priya Sharma",
        email="priya@example.com",
        phone="9876543210",
        credit_score=720,
        annual_income=600000.0,
        employment_status="salaried",
    )
    from app.services.applicant_service import create_applicant

    applicant = create_applicant(db_session, applicant_data)
    assert applicant.id is not None
    assert applicant.email == "priya@example.com"
    assert applicant.credit_score == 720
    assert applicant.created_at is not None


def test_create_applicant_invalid_email():
    with pytest.raises(ValidationError) as exc_info:
        CreateApplicantSchema(
            name="Test",
            email="not-an-email",
            phone="9876543210",
            annual_income=500000,
            employment_status="salaried",
        )
    assert "email" in str(exc_info.value).lower()


def test_calculate_emi_correctly():
    result = calculate_emi(principal=500000, annual_rate=12, tenure_months=36)
    assert 16597 <= result <= 16617


@pytest.mark.parametrize("amount", [5000, 15_000_000, -100, 0])
def test_validate_loan_amount_bounds(amount):
    with pytest.raises(ValidationError):
        CreateApplicationSchema(
            applicant_id=1,
            loan_type="personal",
            amount_requested=amount,
            tenure_months=24,
            purpose="Test",
        )


def test_status_transition_valid():
    assert (
        validate_status_transition(
            ApplicationStatus.submitted,
            ApplicationStatus.under_review,
        )
        is True
    )


def test_status_transition_invalid():
    assert (
        validate_status_transition(
            ApplicationStatus.approved,
            ApplicationStatus.submitted,
        )
        is False
    )


def test_document_type_validation():
    with pytest.raises(ValidationError):
        CreateDocumentSchema(
            application_id=1,
            doc_type="passport_copy",
            file_name="passport.pdf",
        )
    assert (
        CreateDocumentSchema(
            application_id=1,
            doc_type="id_proof",
            file_name="aadhaar.pdf",
        ).doc_type
        == DocumentType.id_proof
    )


@pytest.mark.parametrize("score", [1200, 100, -1, 0])
def test_credit_score_validation_invalid(score):
    with pytest.raises(ValidationError):
        CreateApplicantSchema(
            name="Test",
            email="test@test.com",
            phone="9876543210",
            credit_score=score,
            annual_income=500000,
            employment_status="salaried",
        )


def test_emi_handles_zero_rate_and_invalid_inputs():
    assert calculate_emi(principal=12000, annual_rate=0, tenure_months=12) == 1000
    with pytest.raises(ValueError):
        calculate_emi(principal=0, annual_rate=12, tenure_months=12)
