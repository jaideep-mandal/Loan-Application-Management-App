from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class EmploymentStatus(str, enum.Enum):
    salaried = "salaried"
    self_employed = "self_employed"
    unemployed = "unemployed"


class Applicant(Base):
    __tablename__ = "applicants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(150), unique=True, index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(15), nullable=False)
    credit_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    annual_income: Mapped[float] = mapped_column(Float, nullable=False)
    employment_status: Mapped[EmploymentStatus] = mapped_column(
        Enum(EmploymentStatus, name="employment_status"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    applications: Mapped[list["LoanApplication"]] = relationship(
        back_populates="applicant", cascade="all, delete-orphan"
    )
