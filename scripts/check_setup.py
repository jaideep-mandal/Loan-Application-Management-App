"""Pre-flight check: run after adding API keys to .env.

    python scripts/check_setup.py            # check everything
    python scripts/check_setup.py --ingest   # also (re)build the RAG knowledge base

Exit code is 1 if anything that is configured fails; unconfigured optional services are skipped.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent import tools  # noqa: E402  (loads .env)
from rag import settings as rag_settings  # noqa: E402

results: list[tuple[str, str, str]] = []


def record(name: str, status: str, detail: str = "") -> None:
    results.append((name, status, detail))
    icon = {"ok": "✅", "fail": "❌", "skip": "⏭️ "}[status]
    print(f"{icon} {name}" + (f" — {detail}" if detail else ""))


def check_env() -> None:
    secret = os.getenv("JWT_SECRET_KEY", "")
    if not secret or secret == "change-me":
        record("JWT_SECRET_KEY", "fail", "unset or default; generate one (see .env.example)")
    else:
        record("JWT_SECRET_KEY", "ok")


def check_backend() -> None:
    import requests

    try:
        resp = requests.get(
            f"{tools.settings.api_base_url()}/dashboard/summary", headers=tools._get_headers(refresh=True), timeout=5
        )
    except Exception as exc:
        record("Backend API", "fail", f"not reachable ({type(exc).__name__}); start it: cd backend && uvicorn app.main:app --port 8000")
        return
    if resp.status_code == 200:
        record("Backend API + agent login", "ok")
    else:
        record("Backend API + agent login", "fail", f"HTTP {resp.status_code}; check AGENT_EMAIL / AGENT_PASSWORD")


def check_gemini() -> bool:
    if not os.getenv("GOOGLE_API_KEY"):
        record("Gemini (GOOGLE_API_KEY)", "skip", "not set: the app runs in offline mode")
        return False
    ok = True
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

        key = os.environ["GOOGLE_API_KEY"]
        llm = ChatGoogleGenerativeAI(model=rag_settings.llm_model(), google_api_key=key, timeout=30, max_retries=1)
        llm.invoke("Reply with the single word OK.")
        record(f"Gemini chat model ({rag_settings.llm_model()})", "ok")
    except Exception as exc:
        ok = False
        record("Gemini chat model", "fail", f"{type(exc).__name__}: {str(exc)[:150]}; try another GEMINI_MODEL")
    try:
        GoogleGenerativeAIEmbeddings(model=rag_settings.embedding_model(), google_api_key=key).embed_query("test")
        record(f"Gemini embeddings ({rag_settings.embedding_model()})", "ok")
    except Exception as exc:
        ok = False
        record("Gemini embeddings", "fail", f"{type(exc).__name__}: {str(exc)[:150]}; try another EMBEDDING_MODEL")
    return ok


def check_rag(ingest: bool, gemini_ok: bool) -> None:
    if not gemini_ok:
        record("RAG knowledge base", "skip", "needs a working Gemini key")
        return
    try:
        import chromadb

        from rag.ingest import ingest_manual

        def count() -> int:
            try:
                client = chromadb.PersistentClient(path=rag_settings.chroma_dir())
                return client.get_collection(rag_settings.COLLECTION_NAME).count()
            except Exception:
                return 0

        if ingest or count() == 0:
            ingest_manual()
        record("RAG knowledge base", "ok", f"{count()} chunks in ChromaDB")
    except Exception as exc:
        record("RAG knowledge base", "fail", f"{type(exc).__name__}: {str(exc)[:150]}")


def check_langsmith() -> None:
    key = os.getenv("LANGCHAIN_API_KEY") or os.getenv("LANGSMITH_API_KEY")
    if not key:
        record("LangSmith", "skip", "LANGCHAIN_API_KEY not set: tracing disabled")
        return
    if os.getenv("LANGCHAIN_TRACING_V2", "").lower() != "true":
        record("LangSmith tracing flag", "fail", "set LANGCHAIN_TRACING_V2=true in .env")
    try:
        from langsmith import Client

        list(Client(api_key=key).list_projects(limit=1))
        record("LangSmith API key", "ok", "traces go to AI-Readiness-POC-01-P2..P5 (one project per phase)")
    except Exception as exc:
        record("LangSmith API key", "fail", f"{type(exc).__name__}: {str(exc)[:150]}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ingest", action="store_true", help="rebuild the RAG knowledge base")
    args = parser.parse_args()

    print("Loan Application Management: setup check\n")
    check_env()
    check_backend()
    gemini_ok = check_gemini()
    check_rag(args.ingest, gemini_ok)
    check_langsmith()

    failed = [r for r in results if r[1] == "fail"]
    print(f"\n{len(results) - len(failed)} ok/skipped, {len(failed)} failed")
    if not os.getenv("GOOGLE_API_KEY"):
        print("Next: add GOOGLE_API_KEY (and LANGCHAIN_API_KEY + LANGCHAIN_TRACING_V2=true) to .env, then rerun.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
