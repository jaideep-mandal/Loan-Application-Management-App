from __future__ import annotations

import os

from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor


_provider: TracerProvider | None = None


def configure_tracing() -> TracerProvider:
    global _provider
    if _provider is not None:
        return _provider

    existing_provider = trace.get_tracer_provider()
    if isinstance(existing_provider, TracerProvider):
        _provider = existing_provider
    else:
        _provider = TracerProvider(
            resource=Resource.create({"service.name": "loan-application-api"})
        )
        if os.getenv("OTEL_CONSOLE_EXPORTER", "false").lower() == "true":
            _provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
        trace.set_tracer_provider(_provider)
    return _provider


def instrument_fastapi(app) -> None:
    provider = configure_tracing()
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)
