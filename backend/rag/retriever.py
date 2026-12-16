"""Retriever service: embeds user questions with Cohere and searches ChromaDB."""
from django.conf import settings

from .embeddings import embed_query
from .vector_store import RetrievedChunk, query_similar_chunks


def retrieve_relevant_chunks(
    question: str,
    document_ids: list[str] | None = None,
    top_k: int | None = None,
    user_id: str | int | None = None,
) -> list[RetrievedChunk]:
    """Generate a query embedding with Cohere and retrieve top-K chunks from user's ChromaDB scope."""
    query_vector = embed_query(question)
    return query_similar_chunks(
        query_embedding=query_vector,
        top_k=top_k or settings.RETRIEVAL_TOP_K,
        document_ids=document_ids,
        user_id=user_id,
    )
