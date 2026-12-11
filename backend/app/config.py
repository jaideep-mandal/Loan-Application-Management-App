from __future__ import annotations

import os
import secrets
import warnings
from pathlib import Path


def _positive_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if parsed <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return parsed


def _get_database_url() -> str:
    """
    Get database URL with fallback to computed absolute path.
    
    Following 12-factor app methodology:
    - Prioritize DATABASE_URL environment variable
    - Fallback to computed path in project root for local development
    - Ensures consistent database location regardless of working directory
    """
    env_url = os.getenv("DATABASE_URL")
    if env_url:
        return env_url
    
    project_root = Path(__file__).resolve().parent.parent.parent
    db_path = project_root / "loan_app.db"
    return f"sqlite:///{db_path}"


POC_ID = os.getenv("POC_ID", "POC-01")
PHASE = _positive_int("PHASE", 1)
ASSOCIATE_ID = os.getenv("ASSOCIATE_ID", "unknown")
DATABASE_URL = _get_database_url()
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = _positive_int("ACCESS_TOKEN_EXPIRE_MINUTES", 1440)
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY") or os.getenv("SECRET_KEY")
if not JWT_SECRET_KEY:
    JWT_SECRET_KEY = secrets.token_urlsafe(48)
    warnings.warn(
        "JWT_SECRET_KEY is unset; using an ephemeral key. Tokens will not survive a restart.",
        RuntimeWarning,
        stacklevel=2,
    )

# Changes on every API start and is stamped into each token, so a restart signs everyone out.
BOOT_ID = secrets.token_hex(8)
