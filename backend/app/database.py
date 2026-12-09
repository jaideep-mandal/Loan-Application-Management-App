from __future__ import annotations

import re
import time
from typing import Generator

import structlog
from opentelemetry import trace
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import DATABASE_URL


class Base(DeclarativeBase):
    pass


_engine_options: dict[str, object] = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    _engine_options["connect_args"] = {"check_same_thread": False}

engine = create_engine(DATABASE_URL, **_engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
_tracer = trace.get_tracer("loan_application.database")
_logger = structlog.get_logger(__name__)


def _query_attributes(statement: str) -> tuple[str, str]:
    operation_match = re.match(r"\s*(SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER|DROP)", statement, re.I)
    table_match = re.search(
        r"\b(?:FROM|INTO|UPDATE|TABLE|JOIN)\s+[\"`\[]?([A-Za-z_][\w.]*)",
        statement,
        re.I,
    )
    operation = operation_match.group(1).upper() if operation_match else "OTHER"
    table = table_match.group(1).split(".")[-1] if table_match else "unknown"
    return operation, table


def _end_query_span(execution_context: object, exc: BaseException | None = None) -> None:
    manager = getattr(execution_context, "_loan_app_span_manager", None)
    if manager is None:
        return
    delattr(execution_context, "_loan_app_span_manager")
    operation = getattr(execution_context, "_loan_app_operation", "OTHER")
    table = getattr(execution_context, "_loan_app_table", "unknown")
    started = getattr(execution_context, "_loan_app_started", time.perf_counter())
    duration_ms = int((time.perf_counter() - started) * 1000)
    if exc is None:
        manager.__exit__(None, None, None)
        _logger.info(
            "database_query_completed",
            operation="db.query",
            db_operation=operation,
            db_table=table,
            duration_ms=duration_ms,
            status="success",
        )
    else:
        manager.__exit__(type(exc), exc, exc.__traceback__)
        _logger.error(
            "database_query_failed",
            operation="db.query",
            db_operation=operation,
            db_table=table,
            duration_ms=duration_ms,
            status="failure",
            error=str(exc),
            error_type=type(exc).__name__,
        )


@event.listens_for(engine, "before_cursor_execute")
def _start_query_span(connection, cursor, statement, parameters, context, executemany):
    if context is None:
        return
    manager = _tracer.start_as_current_span("db.query")
    span = manager.__enter__()
    operation, table = _query_attributes(statement)
    span.set_attribute("db.system", "sqlite" if DATABASE_URL.startswith("sqlite") else "sql")
    span.set_attribute("db.operation", operation)
    span.set_attribute("db.table", table)
    context._loan_app_span_manager = manager
    context._loan_app_operation = operation
    context._loan_app_table = table
    context._loan_app_started = time.perf_counter()


@event.listens_for(engine, "after_cursor_execute")
def _finish_query_span(connection, cursor, statement, parameters, context, executemany):
    if context is not None:
        _end_query_span(context)


@event.listens_for(engine, "handle_error")
def _fail_query_span(exception_context):
    context = exception_context.execution_context
    if context is not None:
        _end_query_span(context, exception_context.original_exception)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app.models import applicant, application, document, status_history, user  # noqa: F401

    Base.metadata.create_all(bind=engine)
