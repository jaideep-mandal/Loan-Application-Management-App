from __future__ import annotations

import time

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.application import ApplicationStatus, LoanType
from app.models.user import User
from app.schemas.application import (
    ApplicationListResponse,
    ApplicationResponse,
    CreateApplicationSchema,
    CreateDocumentSchema,
    DocumentResponse,
    StatusHistoryResponse,
    StatusUpdateRequest,
    StatusUpdateResponse,
)
from app.services import application_service
from app.utils.auth import get_current_user


router = APIRouter()
logger = structlog.get_logger(__name__)


def _parse_filter(value: str | None, enum_type, field_name: str):
    if value is None:
        return None
    try:
        return enum_type(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {field_name}: {value}",
        ) from exc


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
def create_application(
    payload: CreateApplicationSchema,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApplicationResponse:
    started = time.perf_counter()
    try:
        application = application_service.create_application(
            db, payload, changed_by=current_user.email
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    logger.info(
        "application_created",
        operation="create_application",
        duration_ms=int((time.perf_counter() - started) * 1000),
        status="success",
        application_id=application.id,
        loan_type=application.loan_type.value,
        amount=application.amount_requested,
    )
    return application_service.get_application(db, application.id) or application


@router.get("", response_model=ApplicationListResponse)
def list_applications(
    status_filter: str | None = Query(default=None, alias="status"),
    loan_type_filter: str | None = Query(default=None, alias="loan_type"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    parsed_status = _parse_filter(status_filter, ApplicationStatus, "status")
    parsed_loan_type = _parse_filter(loan_type_filter, LoanType, "loan_type")
    return application_service.list_applications(
        db,
        status_filter=parsed_status,
        loan_type_filter=parsed_loan_type,
        page=page,
        limit=limit,
    )


@router.get("/{application_id}", response_model=ApplicationResponse)
def get_application(
    application_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApplicationResponse:
    application = application_service.get_application(db, application_id)
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )
    return application


@router.patch("/{application_id}/status", response_model=StatusUpdateResponse)
def update_status(
    application_id: int,
    payload: StatusUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StatusUpdateResponse:
    if current_user.role not in {"loan_officer", "manager", "admin"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Loan officer role required")

    started = time.perf_counter()
    existing = application_service.get_application(db, application_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )
    old_status = existing.status.value
    try:
        application = application_service.update_application_status(
            db,
            application_id,
            payload.new_status,
            changed_by=current_user.email,
            remarks=payload.remarks,
        )
    except ValueError as exc:
        logger.warning(
            "invalid_status_transition",
            operation="update_status",
            application_id=application_id,
            current_user_id=current_user.id,
            duration_ms=int((time.perf_counter() - started) * 1000),
            status="failure",
            error=str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status transition: {exc}",
        ) from exc

    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )
    logger.info(
        "application_status_updated",
        operation="update_status",
        application_id=application.id,
        old_status=old_status,
        new_status=payload.new_status.value,
        changed_by=current_user.email,
        duration_ms=int((time.perf_counter() - started) * 1000),
        status="success",
    )
    return StatusUpdateResponse(
        message="Status updated successfully",
        application_id=application.id,
        status=application.status,
    )


@router.get("/{application_id}/history", response_model=list[StatusHistoryResponse])
def get_application_history(
    application_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[StatusHistoryResponse]:
    history = application_service.get_application_history(db, application_id)
    if history is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )
    return history


@router.post(
    "/{application_id}/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_document(
    application_id: int,
    payload: CreateDocumentSchema,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentResponse:
    try:
        return application_service.create_document(db, application_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
