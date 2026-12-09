from __future__ import annotations

import enum
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.applicant import Applicant
from app.models.application import ApplicationStatus, LoanApplication, LoanType
from app.models.document import Document
from app.models.status_history import StatusHistory
from app.schemas.application import CreateApplicationSchema, CreateDocumentSchema


VALID_TRANSITIONS: dict[ApplicationStatus, set[ApplicationStatus]] = {
    ApplicationStatus.submitted: {ApplicationStatus.under_review},
    ApplicationStatus.under_review: {
        ApplicationStatus.approved,
        ApplicationStatus.rejected,
    },
    ApplicationStatus.approved: {ApplicationStatus.disbursed},
    ApplicationStatus.rejected: set(),
    ApplicationStatus.disbursed: set(),
}


def _enum_value(value: Any, enum_type: type[enum.Enum]) -> enum.Enum | None:
    if isinstance(value, enum_type):
        return value
    try:
        return enum_type(value)
    except (ValueError, TypeError):
        return None


def validate_status_transition(current: ApplicationStatus | str, new: ApplicationStatus | str) -> bool:
    current_status = _enum_value(current, ApplicationStatus)
    new_status = _enum_value(new, ApplicationStatus)
    if current_status is None or new_status is None:
        return False
    return new_status in VALID_TRANSITIONS[current_status]


def create_application(
    db: Session,
    application_data: CreateApplicationSchema | dict[str, Any],
    changed_by: str = "system",
) -> LoanApplication:
    payload = CreateApplicationSchema.model_validate_data(application_data)
    applicant = db.query(Applicant).filter(Applicant.id == payload.applicant_id).first()
    if applicant is None:
        raise LookupError("Applicant not found")

    application = LoanApplication(**payload.model_dump(), status=ApplicationStatus.submitted)
    try:
        db.add(application)
        db.flush()
        db.add(
            StatusHistory(
                application_id=application.id,
                old_status=None,
                new_status=ApplicationStatus.submitted,
                changed_by=changed_by,
                remarks="Application submitted",
            )
        )
        db.commit()
        db.refresh(application)
    except Exception:
        db.rollback()
        raise
    return application


def get_application(db: Session, application_id: int) -> LoanApplication | None:
    return (
        db.query(LoanApplication)
        .options(
            joinedload(LoanApplication.applicant),
            selectinload(LoanApplication.documents),
            selectinload(LoanApplication.status_history),
        )
        .filter(LoanApplication.id == application_id)
        .first()
    )


def list_applications(
    db: Session,
    status_filter: ApplicationStatus | None = None,
    loan_type_filter: LoanType | None = None,
    page: int = 1,
    limit: int = 20,
) -> dict[str, Any]:
    query = db.query(LoanApplication)
    if status_filter is not None:
        query = query.filter(LoanApplication.status == status_filter)
    if loan_type_filter is not None:
        query = query.filter(LoanApplication.loan_type == loan_type_filter)

    total_count = query.with_entities(func.count(LoanApplication.id)).scalar() or 0
    items = (
        query.options(joinedload(LoanApplication.applicant))
        .order_by(LoanApplication.submitted_at.desc(), LoanApplication.id.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return {"items": items, "page": page, "limit": limit, "total_count": total_count}


def update_application_status(
    db: Session,
    application_id: int,
    new_status: ApplicationStatus,
    changed_by: str,
    remarks: str | None = None,
) -> LoanApplication | None:
    application = (
        db.query(LoanApplication)
        .filter(LoanApplication.id == application_id)
        .with_for_update()
        .first()
    )
    if application is None:
        return None
    if not validate_status_transition(application.status, new_status):
        raise ValueError(
            f"Invalid status transition from {application.status.value} to {new_status.value}"
        )

    old_status = application.status
    try:
        application.status = new_status
        application.updated_at = datetime.now(timezone.utc)
        db.add(
            StatusHistory(
                application_id=application_id,
                old_status=old_status,
                new_status=new_status,
                changed_by=changed_by,
                remarks=remarks,
            )
        )
        db.commit()
        db.refresh(application)
    except Exception:
        db.rollback()
        raise
    return application


def get_application_history(db: Session, application_id: int) -> list[StatusHistory] | None:
    exists = db.query(LoanApplication.id).filter(LoanApplication.id == application_id).first()
    if exists is None:
        return None
    return (
        db.query(StatusHistory)
        .filter(StatusHistory.application_id == application_id)
        .order_by(StatusHistory.changed_at.asc(), StatusHistory.id.asc())
        .all()
    )


def create_document(
    db: Session,
    application_id: int,
    document_data: CreateDocumentSchema | dict[str, Any],
) -> Document:
    payload = CreateDocumentSchema.model_validate_data(document_data)
    if db.query(LoanApplication.id).filter(LoanApplication.id == application_id).first() is None:
        raise LookupError("Application not found")

    document = Document(
        application_id=application_id,
        doc_type=payload.doc_type,
        file_name=payload.file_name.strip(),
        verified=False,
    )
    try:
        db.add(document)
        db.commit()
        db.refresh(document)
    except Exception:
        db.rollback()
        raise
    return document


def get_dashboard_summary(db: Session) -> dict[str, Any]:
    by_status = {status.value: 0 for status in ApplicationStatus}
    by_loan_type = {loan_type.value: 0 for loan_type in LoanType}

    status_rows = (
        db.query(LoanApplication.status, func.count(LoanApplication.id))
        .group_by(LoanApplication.status)
        .all()
    )
    loan_type_rows = (
        db.query(LoanApplication.loan_type, func.count(LoanApplication.id))
        .group_by(LoanApplication.loan_type)
        .all()
    )
    for status_value, count in status_rows:
        by_status[status_value.value] = count
    for loan_type, count in loan_type_rows:
        by_loan_type[loan_type.value] = count

    total_applications, total_amount = (
        db.query(
            func.count(LoanApplication.id),
            func.coalesce(func.sum(LoanApplication.amount_requested), 0.0),
        )
        .one()
    )
    return {
        "total_applications": total_applications,
        "by_status": by_status,
        "by_loan_type": by_loan_type,
        "total_amount_requested": float(total_amount),
    }
