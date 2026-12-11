from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import ACCESS_TOKEN_EXPIRE_MINUTES
from app.database import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, LoginResponse, RegisterRequest, RegisterResponse
from app.utils.auth import create_access_token, get_current_user, hash_password, verify_password


router = APIRouter()
logger = structlog.get_logger(__name__)


@router.get("/me", response_model=RegisterResponse)
def me(user: User = Depends(get_current_user)) -> RegisterResponse:
    """The signed-in user; a 401 tells clients their session ended (expired, or the API restarted)."""
    return RegisterResponse(id=user.id, name=user.name, email=user.email, role=user.role)


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> RegisterResponse:
    started = time.perf_counter()
    user = User(
        name=payload.name,
        email=str(payload.email),
        hashed_password=hash_password(payload.password),
        role="loan_officer",
    )
    try:
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        logger.warning(
            "registration_conflict",
            operation="auth.register",
            status="failure",
            duration_ms=int((time.perf_counter() - started) * 1000),
            error="Email is already registered",
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from exc

    logger.info(
        "user_registered",
        operation="auth.register",
        duration_ms=int((time.perf_counter() - started) * 1000),
        status="success",
        user_id=user.id,
    )
    return RegisterResponse(id=user.id, name=user.name, email=user.email, role=user.role)


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    started = time.perf_counter()
    user = db.query(User).filter(User.email == str(payload.email)).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        logger.warning(
            "authentication_failed",
            operation="auth.login",
            status="failure",
            duration_ms=int((time.perf_counter() - started) * 1000),
            error="Invalid email or password",
            reason="invalid_credentials",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    expires_delta = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    expires_at = datetime.now(timezone.utc) + expires_delta
    token = create_access_token(
        {"sub": user.email, "role": user.role, "name": user.name},
        expires_delta=expires_delta,
    )
    logger.info(
        "user_login_succeeded",
        operation="auth.login",
        duration_ms=int((time.perf_counter() - started) * 1000),
        status="success",
        user_id=user.id,
    )
    return LoginResponse(
        access_token=token,
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        expires_at=expires_at,
    )
