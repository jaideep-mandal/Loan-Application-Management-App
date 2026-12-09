from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.application import ApplicationStatus, LoanType
from app.models.document import DocumentType
from app.schemas.applicant import ApplicantResponse


LOAN_AMOUNT_LIMITS = {
    LoanType.personal: 2_500_000,
    LoanType.auto: 5_000_000,
    LoanType.home: 50_000_000,
}


class CreateApplicationSchema(BaseModel):
    applicant_id: int = Field(gt=0)
    loan_type: LoanType
    amount_requested: float = Field(ge=10_000)
    tenure_months: int = Field(ge=6, le=360)
    purpose: str = Field(min_length=1, max_length=500)

    @field_validator("purpose")
    @classmethod
    def normalize_purpose(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("purpose must not be blank")
        return normalized

    @model_validator(mode="after")
    def validate_type_amount_limit(self) -> "CreateApplicationSchema":
        maximum = LOAN_AMOUNT_LIMITS[self.loan_type]
        if self.amount_requested > maximum:
            raise ValueError(
                f"amount_requested for {self.loan_type.value} loans must not exceed {maximum}"
            )
        return self

    @classmethod
    def model_validate_data(cls, value):
        if isinstance(value, cls):
            return value
        return cls.model_validate(value)


ApplicationCreate = CreateApplicationSchema


class StatusUpdateRequest(BaseModel):
    new_status: ApplicationStatus
    remarks: str | None = Field(default=None, max_length=1000)


class CreateDocumentSchema(BaseModel):
    application_id: int | None = Field(default=None, gt=0)
    doc_type: DocumentType
    file_name: str = Field(min_length=1, max_length=255)

    @field_validator("file_name")
    @classmethod
    def normalize_file_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("file_name must not be blank")
        return normalized

    @classmethod
    def model_validate_data(cls, value):
        if isinstance(value, cls):
            return value
        return cls.model_validate(value)


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    doc_type: DocumentType
    file_name: str
    uploaded_at: datetime
    verified: bool


class StatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    old_status: ApplicationStatus | None
    new_status: ApplicationStatus
    changed_by: str
    changed_at: datetime
    remarks: str | None


class ApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    applicant_id: int
    loan_type: LoanType
    amount_requested: float
    tenure_months: int
    purpose: str
    status: ApplicationStatus
    submitted_at: datetime
    updated_at: datetime
    applicant: ApplicantResponse | None = None
    documents: list[DocumentResponse] = Field(default_factory=list)
    status_history: list[StatusHistoryResponse] = Field(default_factory=list)


class ApplicationListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    applicant_id: int
    loan_type: LoanType
    amount_requested: float
    tenure_months: int
    purpose: str
    status: ApplicationStatus
    submitted_at: datetime
    updated_at: datetime
    applicant: ApplicantResponse | None = None


class ApplicationListResponse(BaseModel):
    items: list[ApplicationListItem]
    page: int
    limit: int
    total_count: int


class StatusUpdateResponse(BaseModel):
    message: str
    application_id: int
    status: ApplicationStatus


class DashboardSummary(BaseModel):
    total_applications: int
    by_status: dict[str, int]
    by_loan_type: dict[str, int]
    total_amount_requested: float
