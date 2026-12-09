from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")


@pytest.fixture(scope="session")
def live_chain():
    """Real RAG chain; requires GOOGLE_API_KEY and a populated ./chroma_db."""
    if not os.getenv("GOOGLE_API_KEY"):
        pytest.skip("GOOGLE_API_KEY not set")
    from rag.rag_chain import build_rag_chain

    chain, retriever = build_rag_chain()
    if not retriever.invoke("loan"):
        pytest.skip("ChromaDB collection is empty; run `python -m rag.ingest` first")
    return chain, retriever
