from __future__ import annotations

import json

import structlog
from opentelemetry import trace


def test_log_output_contract(caplog):
    structlog.get_logger("test").info(
        "observability_check",
        operation="test",
        duration_ms=1,
        status="success",
    )
    event = next(
        json.loads(record.getMessage())
        for record in caplog.records
        if "observability_check" in record.getMessage()
    )
    assert event["timestamp"]
    assert event["level"] == "INFO"
    assert event["poc_id"] == "POC-01"
    assert event["phase"] == 1
    assert event["associate_id"]
    assert event["operation"] == "test"
    assert event["duration_ms"] == 1
    assert event["status"] == "success"
    assert event["error"] is None
    assert event["request_id"]


def test_tracing_provider_records_manual_spans():
    with trace.get_tracer("test").start_as_current_span("db.query") as span:
        span.set_attribute("db.operation", "SELECT")
        assert span.is_recording()


def test_http_request_id_is_returned(client):
    response = client.get(
        "/openapi.json",
        headers={"X-Request-ID": "req_observability-test"},
    )
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req_observability-test"


def test_database_queries_are_logged_with_timing(caplog):
    from app.database import engine

    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT 1").scalar_one() == 1

    event = next(
        json.loads(record.getMessage())
        for record in caplog.records
        if "database_query_completed" in record.getMessage()
    )
    assert event["operation"] == "db.query"
    assert event["db_operation"] == "SELECT"
    assert event["duration_ms"] >= 0
    assert event["status"] == "success"
