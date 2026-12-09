from __future__ import annotations

from app.models.applicant import Applicant
from app.models.application import ApplicationStatus, LoanApplication
from app.models.document import Document, DocumentType
from app.models.status_history import StatusHistory
from app.services.application_service import create_application, update_application_status
from app.schemas.applicant import CreateApplicantSchema


def _applicant(db_session, email="db-applicant@test.com"):
    applicant = Applicant(
        name="DB Test",
        email=email,
        phone="1234567890",
        credit_score=720,
        annual_income=500000,
        employment_status="salaried",
    )
    db_session.add(applicant)
    db_session.commit()
    db_session.refresh(applicant)
    return applicant


def test_application_persisted_with_correct_fields(db_session):
    applicant = _applicant(db_session)
    application = LoanApplication(
        applicant_id=applicant.id,
        loan_type="personal",
        amount_requested=100000,
        tenure_months=12,
        purpose="Test",
    )
    db_session.add(application)
    db_session.commit()
    db_session.refresh(application)

    saved = db_session.query(LoanApplication).filter_by(id=application.id).one()
    assert saved.status == ApplicationStatus.submitted
    assert saved.amount_requested == 100000
    assert saved.submitted_at is not None


def test_status_history_is_recorded_atomically(db_session):
    applicant = _applicant(db_session)
    application = create_application(
        db_session,
        {
            "applicant_id": applicant.id,
            "loan_type": "personal",
            "amount_requested": 50000,
            "tenure_months": 12,
            "purpose": "Test",
        },
        changed_by="system",
    )
    updated = update_application_status(
        db_session,
        application.id,
        ApplicationStatus.under_review,
        changed_by="officer@test.com",
        remarks="Starting review",
    )
    records = (
        db_session.query(StatusHistory)
        .filter_by(application_id=application.id)
        .order_by(StatusHistory.id)
        .all()
    )
    assert updated is not None
    assert len(records) == 2
    assert records[1].old_status == ApplicationStatus.submitted
    assert records[1].new_status == ApplicationStatus.under_review
    assert records[1].changed_by == "officer@test.com"
    assert updated.updated_at is not None


def test_document_persists_with_unverified_default(db_session):
    applicant = _applicant(db_session)
    application = LoanApplication(
        applicant_id=applicant.id,
        loan_type="home",
        amount_requested=2000000,
        tenure_months=120,
        purpose="House",
    )
    db_session.add(application)
    db_session.flush()
    document = Document(
        application_id=application.id,
        doc_type=DocumentType.id_proof,
        file_name="identity.pdf",
    )
    db_session.add(document)
    db_session.commit()

    saved = db_session.query(Document).filter_by(application_id=application.id).one()
    assert saved.doc_type == DocumentType.id_proof
    assert saved.verified is False
    assert saved.file_name == "identity.pdf"


def test_application_cascade_delete_removes_documents(db_session):
    applicant = _applicant(db_session)
    application = LoanApplication(
        applicant_id=applicant.id,
        loan_type="personal",
        amount_requested=50000,
        tenure_months=12,
        purpose="Test",
        documents=[
            Document(doc_type=DocumentType.id_proof, file_name="id.pdf"),
            Document(doc_type=DocumentType.income_proof, file_name="income.pdf"),
        ],
    )
    db_session.add(application)
    db_session.commit()
    application_id = application.id

    assert db_session.query(Document).filter_by(application_id=application_id).count() == 2
    db_session.delete(application)
    db_session.commit()
    assert db_session.query(Document).filter_by(application_id=application_id).count() == 0


def test_applicant_service_accepts_schema_and_dict_inputs(db_session):
    from app.services.applicant_service import create_applicant

    schema = CreateApplicantSchema(
        name="Schema Applicant",
        email="schema@test.com",
        phone="9876543210",
        annual_income=500000,
        employment_status="salaried",
    )
    assert create_applicant(db_session, schema).id is not None
    assert (
        create_applicant(
            db_session,
            {
                "name": "Dict Applicant",
                "email": "dict@test.com",
                "phone": "9876543211",
                "annual_income": 500000,
                "employment_status": "salaried",
            },
        ).id
        is not None
    )
