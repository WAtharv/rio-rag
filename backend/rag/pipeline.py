"""End-to-end RAG orchestration pipeline for DocuMind."""
from dataclasses import dataclass

from django.conf import settings

from .embeddings import EmbeddingConfigurationError
from .generator import LLMConfigurationError, generate_rag_answer
from .retriever import retrieve_relevant_chunks
from .vector_store import RetrievedChunk


class RAGConfigurationError(Exception):
    """Raised when required API credentials for RAG are missing."""


@dataclass(frozen=True)
class RAGResult:
    """Structured answer and source citations returned by the RAG pipeline."""

    answer: str
    sources: list[dict]
    model_used: str


def _format_page_label(page_number: int, page_end: int) -> str:
    if page_number <= 0:
        return ""
    if page_end > page_number:
        return f"pp. {page_number}-{page_end}"
    return f"p. {page_number}"


def serialize_sources(chunks: list[RetrievedChunk]) -> list[dict]:
    """Convert retrieved chunks into clean UI-ready source citation objects."""
    sources: list[dict] = []
    for idx, chunk in enumerate(chunks, start=1):
        excerpt = chunk.text.strip().replace("\n", " ")
        if len(excerpt) > 220:
            excerpt = excerpt[:217].rstrip() + "..."
        sources.append(
            {
                "source_number": idx,
                "document_id": chunk.document_id,
                "filename": chunk.filename,
                "page_number": chunk.page_number if chunk.page_number > 0 else None,
                "page_end": chunk.page_end if chunk.page_end > 0 else None,
                "page_label": _format_page_label(chunk.page_number, chunk.page_end),
                "chunk_index": chunk.chunk_index,
                "score": chunk.score,
                "excerpt": excerpt,
            }
        )
    return sources


def check_rag_configuration() -> dict:
    """Return non-sensitive credential readiness status for UI indicators."""
    cohere_ok = bool((settings.COHERE_API_KEY or "").strip())
    groq_ok = bool((settings.GROQ_API_KEY or "").strip())
    return {
        "cohere_configured": cohere_ok,
        "groq_configured": groq_ok,
        "ready": cohere_ok and groq_ok,
        "embedding_model": settings.COHERE_EMBEDDING_MODEL,
        "embedding_dimension": settings.COHERE_EMBEDDING_DIMENSION,
        "llm_model": settings.GROQ_MODEL,
    }


def answer_question(
    question: str,
    document_ids: list[str] | None = None,
    chat_history: list[dict] | None = None,
    top_k: int | None = None,
    user_id: str | int | None = None,
) -> RAGResult:
    """Run retrieval + grounded generation for a user question."""
    cleaned_question = (question or "").strip()
    if not cleaned_question:
        raise ValueError("Question cannot be empty.")

    config_status = check_rag_configuration()
    missing = []
    if not config_status["cohere_configured"]:
        missing.append("COHERE_API_KEY")
    if not config_status["groq_configured"]:
        missing.append("GROQ_API_KEY")
    if missing:
        raise RAGConfigurationError(
            f"Missing required API credentials ({', '.join(missing)}). "
            "Configure them in your .env file and restart the server."
        )

    try:
        chunks = retrieve_relevant_chunks(
            question=cleaned_question,
            document_ids=document_ids,
            top_k=top_k,
            user_id=user_id,
        )
    except EmbeddingConfigurationError as exc:
        raise RAGConfigurationError(str(exc)) from exc

    if not chunks:
        return RAGResult(
            answer=(
                "I could not find any relevant passages in the selected indexed documents "
                "to answer that question."
            ),
            sources=[],
            model_used=settings.GROQ_MODEL,
        )

    try:
        answer, model_used = generate_rag_answer(
            question=cleaned_question,
            chunks=chunks,
            chat_history=chat_history,
        )
    except LLMConfigurationError as exc:
        raise RAGConfigurationError(str(exc)) from exc

    return RAGResult(
        answer=answer,
        sources=serialize_sources(chunks),
        model_used=model_used,
    )
