from __future__ import annotations

from datetime import datetime, timedelta, timezone

import structlog
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from opentelemetry import trace
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.config import ACCESS_TOKEN_EXPIRE_MINUTES, BOOT_ID, JWT_ALGORITHM, JWT_SECRET_KEY
from app.database import get_db
from app.models.user import User


logger = structlog.get_logger(__name__)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer_scheme = HTTPBearer(auto_error=False)
tracer = trace.get_tracer("loan_application.auth")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(
    data: dict[str, object], expires_delta: timedelta | None = None
) -> str:
    expires_at = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = data.copy()
    payload["exp"] = expires_at
    payload["boot"] = BOOT_ID
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    log = logger.bind(method=request.method, path=request.url.path)
    with tracer.start_as_current_span("auth.validate") as span:
        if credentials is None or credentials.scheme.lower() != "bearer":
            span.set_attribute("auth.token_valid", False)
            log.warning(
                "authentication_failed",
                operation="auth.validate",
                status="failure",
                error="Missing bearer token",
                reason="invalid_credentials",
            )
            raise _unauthorized()

        try:
            payload = jwt.decode(
                credentials.credentials,
                JWT_SECRET_KEY,
                algorithms=[JWT_ALGORITHM],
            )
            email = payload.get("sub")
            if not isinstance(email, str) or not email:
                raise _unauthorized()
        except JWTError as exc:
            span.set_attribute("auth.token_valid", False)
            log.warning(
                "authentication_failed",
                operation="auth.validate",
                status="failure",
                error="Invalid or expired token",
                reason="invalid_credentials",
            )
            raise _unauthorized() from exc

        if payload.get("boot") != BOOT_ID:
            span.set_attribute("auth.token_valid", False)
            log.warning(
                "authentication_failed",
                operation="auth.validate",
                status="failure",
                error="Token was issued before the API restarted",
                reason="session_expired",
            )
            raise _unauthorized()
        user = db.query(User).filter(User.email == email).first()
        if user is None:
            span.set_attribute("auth.token_valid", False)
            log.warning(
                "authentication_failed",
                operation="auth.validate",
                status="failure",
                error="Token user no longer exists",
                reason="invalid_credentials",
            )
            raise _unauthorized()

        span.set_attribute("auth.user_id", user.id)
        span.set_attribute("auth.token_valid", True)
        log.info(
            "jwt_token_validated",
            operation="auth.validate",
            status="success",
            user_email=user.email,
            token_valid=True,
        )
        return user
