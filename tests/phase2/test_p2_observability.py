"""Offline observability tests (spans + structured logs) using fake components."""
from __future__ import annotations

import json

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.runnables import RunnableLambda
from opentelemetry import trace
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from rag import ingest, rag_chain, settings


@pytest.fixture(scope="module")
def _exporter():
    exporter = InMemorySpanExporter()
    trace.get_tracer_provider().add_span_processor(SimpleSpanProcessor(exporter))
    return exporter


@pytest.fixture
def spans(_exporter):
    _exporter.clear()
    return _exporter


def _fake_components():
    retriever = RunnableLambda(lambda q: [Document(page_content="CIBIL for personal loan is 650")])
    generator = RunnableLambda(lambda inputs: "The minimum score is 650.")
    return retriever, generator


def test_ingestion_emits_spans(spans, monkeypatch, tmp_path):  # TC-01-P2-OBS-02
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "require_google_api_key", lambda: "k")
    monkeypatch.setattr(
        ingest, "GoogleGenerativeAIEmbeddings", lambda **kw: DeterministicFakeEmbedding(size=16)
    )
    ingest.ingest_manual()
    names = {s.name for s in spans.get_finished_spans()}
    assert {"rag.document_load", "rag.chunk", "rag.embed"} <= names


def test_query_emits_spans_with_duration(spans):
    retriever, generator = _fake_components()
    rag_chain.answer_question("min score?", None, retriever, generator=generator)
    by_name = {s.name: s for s in spans.get_finished_spans()}
    assert "rag.duration_ms" in by_name["rag.retrieve"].attributes
    assert by_name["rag.generate"].attributes["rag.context_chunks"] == 1


def test_answer_question_result_and_log_fields(caplog):  # TC-01-P2-OBS-03
    caplog.set_level("INFO")
    retriever, generator = _fake_components()
    result = rag_chain.answer_question("min score?", None, retriever, generator=generator)
    assert result["answer"] == "The minimum score is 650."
    assert result["num_sources"] == 1

    entries = []
    for record in caplog.records:
        try:
            entries.append(json.loads(record.getMessage()))
        except json.JSONDecodeError:
            continue
    answered = [e for e in entries if e.get("operation") == "question_answered"]
    assert answered
    assert answered[0]["poc_id"] == "POC-01"
    assert answered[0]["phase"] == 2
    assert "duration_ms" in answered[0]


def test_empty_question_short_circuits():
    retriever, generator = _fake_components()
    result = rag_chain.answer_question("   ", None, retriever, generator=generator)
    assert result["num_sources"] == 0


def test_llm_error_is_logged_and_raised(caplog):
    caplog.set_level("INFO")
    retriever, _ = _fake_components()

    def boom(_):
        raise TimeoutError("llm down")

    with pytest.raises(TimeoutError):
        rag_chain.answer_question("q", None, retriever, generator=RunnableLambda(boom))
    out = "\n".join(r.getMessage() for r in caplog.records)
    assert '"operation": "llm_error"' in out and "TimeoutError" in out
