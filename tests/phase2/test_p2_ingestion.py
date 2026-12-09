"""Offline tests: ingestion pipeline with fake embeddings (no API keys needed)."""
from __future__ import annotations

import chromadb
import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding

from rag import ingest, settings


@pytest.fixture
def offline_ingest(monkeypatch, tmp_path):
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    monkeypatch.setattr(settings, "require_google_api_key", lambda: "test-key")
    monkeypatch.setattr(
        ingest, "GoogleGenerativeAIEmbeddings", lambda **kw: DeterministicFakeEmbedding(size=32)
    )
    return tmp_path / "chroma"


def test_manual_loads():  # TC-01-P2-ING-01
    documents = ingest.load_documents(settings.MANUAL_PATH)
    assert len(documents) >= 1
    assert len(documents[0].page_content) > 100


def test_chunking_sizes():  # TC-01-P2-ING-02
    chunks = ingest.split_documents(ingest.load_documents(settings.MANUAL_PATH), 512, 50)
    assert len(chunks) >= 20
    assert all(len(c.page_content) <= 600 for c in chunks)


def test_ingestion_persists_vectors(offline_ingest):  # TC-01-P2-ING-04 (fake embeddings)
    count = ingest.ingest_manual()
    collection = chromadb.PersistentClient(path=str(offline_ingest)).get_collection(
        settings.COLLECTION_NAME
    )
    assert count > 0
    assert collection.count() == count


def test_reingestion_does_not_duplicate(offline_ingest):  # US-01-P2-01
    first = ingest.ingest_manual()
    second = ingest.ingest_manual()
    collection = chromadb.PersistentClient(path=str(offline_ingest)).get_collection(
        settings.COLLECTION_NAME
    )
    assert first == second
    assert collection.count() == first


def test_reingestion_removes_stale_chunks(offline_ingest, monkeypatch):
    ingest.ingest_manual()
    monkeypatch.setenv("CHUNK_SIZE", "2000")
    smaller = ingest.ingest_manual()
    collection = chromadb.PersistentClient(path=str(offline_ingest)).get_collection(
        settings.COLLECTION_NAME
    )
    assert collection.count() == smaller


@pytest.mark.parametrize("term", ["id_proof", "Property Documents", "650", "700", "600"])
def test_manual_contains_key_facts(term):
    text = settings.MANUAL_PATH.read_text(encoding="utf-8")
    if term == "id_proof":
        assert "id_proof" in text
    else:
        assert term in text


def test_build_components_auto_ingests_empty_store(offline_ingest, monkeypatch):
    from rag import rag_chain

    monkeypatch.setattr(
        rag_chain, "GoogleGenerativeAIEmbeddings", lambda **kw: DeterministicFakeEmbedding(size=32)
    )
    monkeypatch.setattr(ingest, "GoogleGenerativeAIEmbeddings", lambda **kw: DeterministicFakeEmbedding(size=32))
    retriever, _ = rag_chain.build_components()
    assert len(retriever.invoke("What documents are required?")) > 0
    assert chromadb.PersistentClient(path=str(offline_ingest)).get_collection(settings.COLLECTION_NAME).count() > 0
