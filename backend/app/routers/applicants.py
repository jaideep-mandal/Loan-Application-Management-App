from __future__ import annotations

import time

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.applicant import ApplicantResponse, CreateApplicantSchema
from app.services import applicant_service
from app.utils.auth import get_current_user


router = APIRouter()
logger = structlog.get_logger(__name__)


@router.post("", response_model=ApplicantResponse, status_code=status.HTTP_201_CREATED)
def create_applicant(
    payload: CreateApplicantSchema,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApplicantResponse:
    started = time.perf_counter()
    try:
        applicant = applicant_service.create_applicant(db, payload)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An applicant with this email already exists",
        ) from exc

    logger.info(
        "applicant_created",
        operation="create_applicant",
        duration_ms=int((time.perf_counter() - started) * 1000),
        status="success",
        applicant_id=applicant.id,
        created_by=current_user.id,
    )
    return applicant


@router.get("/{applicant_id}", response_model=ApplicantResponse)
def get_applicant(
    applicant_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApplicantResponse:
    applicant = applicant_service.get_applicant(db, applicant_id)
    if applicant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Applicant not found")
    return applicant
