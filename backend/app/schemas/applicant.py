from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.applicant import EmploymentStatus


class CreateApplicantSchema(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    phone: str = Field(min_length=7, max_length=15)
    credit_score: int | None = Field(default=None, ge=300, le=900)
    annual_income: float = Field(gt=0)
    employment_status: EmploymentStatus

    @field_validator("name", "phone")
    @classmethod
    def strip_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("must not be blank")
        return normalized

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class ApplicantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    phone: str
    credit_score: int | None
    annual_income: float
    employment_status: EmploymentStatus
    created_at: datetime


ApplicantServiceResponse = ApplicantResponse
