"""Shared configuration and observability bootstrap for the Phase 2 RAG pipeline."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# Trust the OS certificate store so corporate proxies/custom CAs work for Gemini and LangSmith calls.
try:
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass

# Reuse the Phase 1 structured logging and OpenTelemetry helpers.
sys.path.insert(0, str(ROOT / "backend"))

from app.utils.logging_config import configure_logging  # noqa: E402
from app.utils.otel_config import configure_tracing  # noqa: E402

import structlog  # noqa: E402

PHASE = 2
COLLECTION_NAME = "poc_01_loan_manual"
MANUAL_PATH = Path(__file__).resolve().parent / "user_manual.md"


def _path_from_env(name: str, default: Path) -> str:
    value = os.getenv(name)
    path = Path(value).expanduser() if value else default
    if not path.is_absolute():
        path = ROOT / path
    return str(path)


def chroma_dir() -> str:
    return _path_from_env("CHROMA_PERSIST_DIR", ROOT / "chroma_db")


def chunk_size() -> int:
    return int(os.getenv("CHUNK_SIZE", 512))


def chunk_overlap() -> int:
    return int(os.getenv("CHUNK_OVERLAP", 50))


def top_k() -> int:
    return int(os.getenv("TOP_K_RESULTS", 4))


def embedding_model() -> str:
    return os.getenv("EMBEDDING_MODEL", "models/gemini-embedding-001")


def llm_model() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-3.5-flash")


def require_google_api_key() -> str:
    key = os.getenv("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError(
            "GOOGLE_API_KEY is not set. Add it to .env (see .env.example)."
        )
    return key


def setup_observability():
    """Configure JSON logging (phase 2) and the OTel tracer provider; idempotent."""
    configure_logging()
    configure_tracing()
    return structlog.get_logger("rag")
