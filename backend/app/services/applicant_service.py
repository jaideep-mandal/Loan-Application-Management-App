from __future__ import annotations

from collections.abc import Mapping

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.applicant import Applicant
from app.schemas.applicant import CreateApplicantSchema


def _values(data: CreateApplicantSchema | Mapping[str, object]) -> dict[str, object]:
    if isinstance(data, CreateApplicantSchema):
        return data.model_dump()
    return CreateApplicantSchema.model_validate(data).model_dump()


def create_applicant(
    db: Session, applicant_data: CreateApplicantSchema | Mapping[str, object]
) -> Applicant:
    applicant = Applicant(**_values(applicant_data))
    try:
        db.add(applicant)
        db.commit()
        db.refresh(applicant)
    except IntegrityError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    return applicant


def get_applicant(db: Session, applicant_id: int) -> Applicant | None:
    return db.query(Applicant).filter(Applicant.id == applicant_id).first()
