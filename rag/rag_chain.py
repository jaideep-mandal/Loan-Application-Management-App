"""RAG chain: retrieve manual chunks from ChromaDB and generate a grounded answer."""
from __future__ import annotations

import time

from langchain_chroma import Chroma
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda, RunnablePassthrough
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langsmith import traceable
from opentelemetry import trace

from rag import offline, settings

logger = settings.setup_observability()
tracer = trace.get_tracer("rag-chain")

NO_INFO_MESSAGE = (
    "I don't have information about that in the user manual. "
    "Please contact our helpdesk."
)

RAG_PROMPT_TEMPLATE = """You are a helpful assistant for the Loan Application Management System.
Answer the user's question based ONLY on the provided context from the user manual.
If the answer is not in the context, say: "{no_info}"
Do not make up information not found in the context.

Context from user manual:
{{context}}

Question: {{question}}

Answer:""".format(no_info=NO_INFO_MESSAGE)


def format_docs(docs) -> str:
    return "\n\n".join(doc.page_content for doc in docs)


def build_components():
    """Return (retriever, generator). The generator maps {context, question} -> str."""
    api_key = settings.require_google_api_key()
    embeddings = GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model(), google_api_key=api_key
    )
    vectorstore = Chroma(
        collection_name=settings.COLLECTION_NAME,
        embedding_function=embeddings,
        persist_directory=settings.chroma_dir(),
    )
    if not vectorstore.get(limit=1)["ids"]:
        # First run with a key: build the knowledge base so no manual ingest step is needed.
        logger.info("vector_store_empty_auto_ingest")
        from rag.ingest import ingest_manual

        ingest_manual()
    base_retriever = vectorstore.as_retriever(
        search_type="similarity", search_kwargs={"k": settings.top_k()}
    )

    def retrieve(question: str):
        if not question or not question.strip():
            return []
        return base_retriever.invoke(question)

    retriever = RunnableLambda(retrieve).with_config(run_name="retriever")

    llm = ChatGoogleGenerativeAI(
        model=settings.llm_model(),
        google_api_key=api_key,
        temperature=0.1,
        timeout=20,
        max_retries=1,
    )
    prompt = ChatPromptTemplate.from_template(RAG_PROMPT_TEMPLATE)
    generator = prompt | llm | StrOutputParser()
    return retriever, generator


def build_rag_chain():
    """Return (chain, retriever); chain.invoke(question) -> answer string."""
    retriever, generator = build_components()
    chain = {
        "context": retriever | format_docs,
        "question": RunnablePassthrough(),
    } | generator
    return chain, retriever


@traceable(
    name="loan_rag_query",
    tags=["phase-2", "rag", "loan-app"],
    metadata={"poc_id": "POC-01", "phase": 2},
)
def answer_question(
    question: str, chain, retriever, generator=None, offline_fallback: bool = False
) -> dict:
    """Answer a question. Pass `generator` to avoid retrieving twice.

    With offline_fallback=True, any retrieval/LLM/network failure is answered from the
    offline engine (saved answers + live application data) instead of raising.
    """
    log = logger.bind(phase=settings.PHASE)
    log.info("question_received", question_length=len(question or ""))

    if not question or not question.strip():
        return {"answer": "Please enter a question.", "source_documents": [], "num_sources": 0}

    start = time.time()
    try:
        with tracer.start_as_current_span("rag.retrieve") as span:
            retrieve_start = time.time()
            span.set_attribute("rag.query", question)
            span.set_attribute("rag.top_k", settings.top_k())
            docs = retriever.invoke(question)
            retrieve_ms = int((time.time() - retrieve_start) * 1000)
            span.set_attribute("rag.retrieved_count", len(docs))
            span.set_attribute("rag.duration_ms", retrieve_ms)
        log.info("retrieval_complete", retrieved_count=len(docs), duration_ms=retrieve_ms)

        with tracer.start_as_current_span("rag.generate") as span:
            generate_start = time.time()
            span.set_attribute("rag.model", settings.llm_model())
            span.set_attribute("rag.context_chunks", len(docs))
            if generator is not None:
                answer = generator.invoke(
                    {"context": format_docs(docs), "question": question}
                )
            else:
                answer = chain.invoke(question)
            span.set_attribute("rag.answer_length", len(answer))
            span.set_attribute("rag.duration_ms", int((time.time() - generate_start) * 1000))
    except Exception as exc:
        log.error(
            "llm_error",
            error_type=type(exc).__name__,
            error=str(exc),
            question=question,
            duration_ms=int((time.time() - start) * 1000),
        )
        if not offline_fallback:
            raise
        log.warning("offline_fallback_used", error_type=type(exc).__name__)
        return offline.answer_offline(question, reason=type(exc).__name__)

    log.info(
        "question_answered",
        question_length=len(question),
        retrieved_docs=len(docs),
        answer_length=len(answer),
        duration_ms=int((time.time() - start) * 1000),
        status="success",
    )
    return {
        "answer": answer,
        "source_documents": [doc.page_content[:200] for doc in docs],
        "num_sources": len(docs),
        "mode": "online",
    }
