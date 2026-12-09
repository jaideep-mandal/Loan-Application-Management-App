from dotenv import load_dotenv

load_dotenv()

import re
import time
import traceback
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from structlog.contextvars import bind_contextvars, clear_contextvars

from app.routers import applicants, applications, auth, dashboard
from app.utils.logging_config import configure_logging
from app.utils.otel_config import configure_tracing, instrument_fastapi


configure_logging()
configure_tracing()
logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(application: FastAPI):
    from app.database import init_db

    started = time.perf_counter()
    try:
        init_db()
    except Exception as exc:
        logger.exception(
            "database_initialization_failed",
            operation="database_init",
            duration_ms=int((time.perf_counter() - started) * 1000),
            status="failure",
            error=str(exc),
            error_type=type(exc).__name__,
        )
        raise
    logger.info(
        "database_initialized",
        operation="database_init",
        duration_ms=int((time.perf_counter() - started) * 1000),
        status="success",
    )
    yield
    logger.info("application_shutdown", operation="shutdown", status="success")


app = FastAPI(
    title="Loan Application Management API",
    description="POC-01 loan application CRUD API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173", "http://localhost:8501"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    supplied_request_id = request.headers.get("X-Request-ID", "")
    request_id = (
        supplied_request_id
        if len(supplied_request_id) <= 128 and re.fullmatch(r"[\w.-]+", supplied_request_id)
        else f"req_{uuid.uuid4().hex}"
    )
    started = time.perf_counter()
    clear_contextvars()
    bind_contextvars(request_id=request_id)
    log = logger.bind(method=request.method, path=request.url.path)
    log.info(
        "request_started",
        operation="http.request",
        status="success",
    )
    response = None
    try:
        response = await call_next(request)
        return response
    except Exception as exc:
        log.error(
            "request_failed",
            operation="http.request",
            duration_ms=int((time.perf_counter() - started) * 1000),
            status="failure",
            error=str(exc),
            error_type=type(exc).__name__,
            stack_trace=traceback.format_exc(),
            exc_info=True,
        )
        raise
    finally:
        duration_ms = int((time.perf_counter() - started) * 1000)
        status_code = response.status_code if response is not None else 500
        log.info(
            "request_completed",
            operation="http.request",
            status_code=status_code,
            duration_ms=duration_ms,
            status="success" if status_code < 400 else "failure",
            error=None if status_code < 400 else f"HTTP {status_code}",
        )
        if response is not None:
            response.headers["X-Request-ID"] = request_id
        clear_contextvars()


app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(applicants.router, prefix="/api/v1/applicants", tags=["applicants"])
app.include_router(applications.router, prefix="/api/v1/applications", tags=["applications"])
app.include_router(dashboard.router, prefix="/api/v1/dashboard", tags=["dashboard"])

instrument_fastapi(app)
