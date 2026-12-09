"""Ingest the user manual into ChromaDB: load -> chunk -> embed -> store."""
from __future__ import annotations

import os
import time

from langchain_chroma import Chroma
from langchain_community.document_loaders import TextLoader
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from opentelemetry import trace

from rag import settings

logger = settings.setup_observability()
tracer = trace.get_tracer("rag-ingest")


def load_documents(manual_path):
    return TextLoader(str(manual_path), encoding="utf-8").load()


def split_documents(documents, size: int | None = None, overlap: int | None = None):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=size or settings.chunk_size(),
        chunk_overlap=overlap if overlap is not None else settings.chunk_overlap(),
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    return splitter.split_documents(documents)


def ingest_manual(manual_path=settings.MANUAL_PATH) -> int:
    log = logger.bind(phase=settings.PHASE)
    log.info("ingestion_started", file_path=str(manual_path))

    with tracer.start_as_current_span("rag.document_load") as span:
        started = time.time()
        span.set_attribute("rag.source", str(manual_path))
        file_size = os.path.getsize(manual_path)
        span.set_attribute("rag.file_size_bytes", file_size)
        documents = load_documents(manual_path)
        span.set_attribute("rag.document_count", len(documents))
        log.info(
            "document_loaded",
            doc_count=len(documents),
            file_size_bytes=file_size,
            duration_ms=int((time.time() - started) * 1000),
        )

    with tracer.start_as_current_span("rag.chunk") as span:
        size, overlap = settings.chunk_size(), settings.chunk_overlap()
        span.set_attribute("rag.chunk_size", size)
        span.set_attribute("rag.chunk_overlap", overlap)
        chunks = split_documents(documents, size, overlap)
        span.set_attribute("rag.chunk_count", len(chunks))
        log.info(
            "document_chunked",
            chunk_count=len(chunks),
            chunk_size=size,
            chunk_overlap=overlap,
        )

    with tracer.start_as_current_span("rag.embed") as span:
        started = time.time()
        model = settings.embedding_model()
        span.set_attribute("rag.embedding_model", model)
        embeddings = GoogleGenerativeAIEmbeddings(
            model=model, google_api_key=settings.require_google_api_key()
        )
        vectorstore = Chroma(
            collection_name=settings.COLLECTION_NAME,
            embedding_function=embeddings,
            persist_directory=settings.chroma_dir(),
        )

        # Deterministic IDs make re-ingestion an upsert; stale chunks are removed.
        ids = [f"chunk_{i}" for i in range(len(chunks))]
        stale = set(vectorstore.get()["ids"]) - set(ids)
        if stale:
            vectorstore.delete(ids=list(stale))
        vectorstore.add_documents(chunks, ids=ids)
        span.set_attribute("rag.vectors_stored", len(chunks))
        log.info(
            "vectors_stored",
            collection_name=settings.COLLECTION_NAME,
            vector_count=len(chunks),
            duration_ms=int((time.time() - started) * 1000),
        )

    log.info("ingestion_complete", chunk_count=len(chunks), status="success")
    return len(chunks)


if __name__ == "__main__":
    count = ingest_manual()
    print(f"Ingestion complete: {count} chunks stored in ChromaDB")
