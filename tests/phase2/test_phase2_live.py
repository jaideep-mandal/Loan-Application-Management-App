"""Live tests against Gemini + ChromaDB. Skipped unless GOOGLE_API_KEY is set and
`python -m rag.ingest` has been run. Generation tests are LLM-dependent; re-run before
concluding a failure."""
from __future__ import annotations

import os
import time

import pytest

requires_google = pytest.mark.skipif(not os.getenv("GOOGLE_API_KEY"), reason="GOOGLE_API_KEY not set")
requires_langsmith = pytest.mark.skipif(not os.getenv("LANGCHAIN_API_KEY"), reason="LANGCHAIN_API_KEY not set")

pytestmark = requires_google


def test_embeddings_generated():  # ING-03
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    from rag import settings

    emb = GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model(), google_api_key=os.getenv("GOOGLE_API_KEY")
    )
    result = emb.embed_query("The minimum CIBIL score for a personal loan is 650.")
    assert isinstance(result, list) and result and all(isinstance(x, float) for x in result)


def test_chromadb_persisted(live_chain):  # ING-04
    import chromadb

    from rag import settings

    count = chromadb.PersistentClient(path=settings.chroma_dir()).get_collection(
        settings.COLLECTION_NAME
    ).count()
    assert count > 0


def test_relevant_chunk_for_doc_query(live_chain):  # RET-01
    _, retriever = live_chain
    text = " ".join(d.page_content.lower() for d in retriever.invoke("What documents are required for a home loan?"))
    assert any(t in text for t in ["id_proof", "income_proof", "property", "bank_statement", "bank statement"])


def test_top_k_results(live_chain):  # RET-02
    _, retriever = live_chain
    assert len(retriever.invoke("loan application status")) == 4


def test_irrelevant_query_not_matching(live_chain):  # RET-03
    _, retriever = live_chain
    text = " ".join(d.page_content.lower() for d in retriever.invoke("What is the best recipe for pasta carbonara?"))
    assert "pasta" not in text and "carbonara" not in text


def test_credit_score_retrieval(live_chain):  # RET-04
    _, retriever = live_chain
    text = " ".join(d.page_content.lower() for d in retriever.invoke("What is the minimum credit score for a home loan?"))
    assert "credit" in text or "cibil" in text


def test_empty_query_handled(live_chain):  # RET-05
    _, retriever = live_chain
    assert isinstance(retriever.invoke(""), list)


def test_retrieval_latency(live_chain):  # RET-06
    _, retriever = live_chain
    start = time.time()
    retriever.invoke("How long does loan approval take?")
    assert time.time() - start < 5.0


def test_answer_grounded(live_chain):  # GEN-01
    chain, _ = live_chain
    assert "650" in chain.invoke("What is the minimum CIBIL score for a personal loan?")


def test_doc_requirements(live_chain):  # GEN-02
    chain, _ = live_chain
    answer = chain.invoke("What documents are required for a home loan?").lower()
    found = [t for t in ["id", "income", "bank", "property"] if t in answer]
    assert len(found) >= 3, answer


def test_faq_timeframe(live_chain):  # GEN-03
    chain, _ = live_chain
    answer = chain.invoke("How long does the personal loan approval process take?").lower()
    assert any(w in answer for w in ["day", "week", "business", "hours"])


def test_no_hallucination_out_of_scope(live_chain):  # GEN-04
    chain, _ = live_chain
    answer = chain.invoke("What is the interest rate for gold loans?").lower()
    assert any(p in answer for p in ["don't have", "not available", "contact", "helpdesk", "not in", "unable to", "no information"])


def test_response_is_string(live_chain):  # GEN-05
    chain, _ = live_chain
    answer = chain.invoke("What are the age requirements for a personal loan?")
    assert isinstance(answer, str) and answer.strip()


def test_rejection_answer(live_chain):  # GEN-06
    chain, _ = live_chain
    answer = chain.invoke("What happens if my loan application is rejected?").lower()
    assert any(p in answer for p in ["new application", "90 day", "rejection reason", "reason", "reapply"])


def test_response_under_10_seconds(live_chain):  # US-01-P2-02
    from rag.rag_chain import answer_question

    chain, retriever = live_chain
    start = time.time()
    answer_question("What is the maximum personal loan amount?", chain, retriever)
    assert time.time() - start < 10.0


@requires_langsmith
def test_langsmith_trace_created(live_chain):  # OBS-01 / OBS-04
    from langsmith import Client

    from rag.rag_chain import answer_question

    chain, retriever = live_chain
    answer_question("What documents are needed for a personal loan?", chain, retriever)
    time.sleep(5)
    client = Client(api_key=os.getenv("LANGCHAIN_API_KEY"))
    runs = list(client.list_runs(project_name=os.getenv("LANGCHAIN_PROJECT", "AI-Readiness-POC-01-P2"), is_root=True, limit=5))
    assert runs and any(r.name == "loan_rag_query" for r in runs)
