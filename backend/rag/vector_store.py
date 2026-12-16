"""Persistent ChromaDB vector store with cosine similarity and document filtering."""
from dataclasses import dataclass
import logging
from pathlib import Path
import threading

import chromadb
from chromadb.config import Settings as ChromaSettings
from django.conf import settings

logger = logging.getLogger(__name__)


class VectorStoreError(Exception):
    """Raised when ChromaDB storage or retrieval fails."""


@dataclass(frozen=True)
class RetrievedChunk:
    """A single chunk returned from vector similarity search."""

    chunk_id: str
    document_id: str
    filename: str
    chunk_index: int
    page_number: int
    page_end: int
    text: str
    score: float


_CLIENT_LOCK = threading.Lock()
_CACHED_CLIENT = None
_CACHED_PATH = None


def get_chroma_client(persist_directory: str | None = None) -> chromadb.PersistentClient:
    """Return a cached PersistentClient for the configured ChromaDB directory."""
    global _CACHED_CLIENT, _CACHED_PATH
    target_path = str(Path(persist_directory or settings.CHROMA_PERSIST_DIRECTORY).resolve())

    with _CLIENT_LOCK:
        if _CACHED_CLIENT is not None and _CACHED_PATH == target_path:
            return _CACHED_CLIENT

        Path(target_path).mkdir(parents=True, exist_ok=True)
        _CACHED_CLIENT = chromadb.PersistentClient(
            path=target_path,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        _CACHED_PATH = target_path
        return _CACHED_CLIENT


def reset_cached_client() -> None:
    """Clear and stop the cached ChromaDB client (useful in tests when overriding settings)."""
    global _CACHED_CLIENT, _CACHED_PATH
    with _CLIENT_LOCK:
        if _CACHED_CLIENT is not None:
            system = getattr(_CACHED_CLIENT, "_system", None)
            if system is not None and hasattr(system, "stop"):
                try:
                    system.stop()
                except Exception:
                    pass
        try:
            from chromadb.api.client import SharedSystemClient

            SharedSystemClient.clear_system_cache()
        except Exception:
            pass
        _CACHED_CLIENT = None
        _CACHED_PATH = None


def resolve_collection_name(
    collection_name: str | None = None,
    user_id: str | int | None = None,
) -> str:
    """Return a ChromaDB collection name isolated per user when user_id is provided."""
    base = (collection_name or settings.CHROMA_COLLECTION_NAME).strip()
    if user_id is None or not str(user_id).strip():
        return base
    uid_clean = "".join(ch for ch in str(user_id).strip() if ch.isalnum() or ch in "_-")
    if not uid_clean:
        return base
    return f"{base}_u_{uid_clean}"[:63].rstrip("_-")


def get_collection(
    persist_directory: str | None = None,
    collection_name: str | None = None,
    user_id: str | int | None = None,
):
    """Get or create the persistent cosine-similarity ChromaDB collection."""
    client = get_chroma_client(persist_directory)
    name = resolve_collection_name(collection_name, user_id=user_id)
    return client.get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"},
    )


def make_chunk_id(document_id: str, chunk_index: int) -> str:
    """Return a deterministic chunk identifier scoped to a document."""
    return f"{document_id}:chunk:{chunk_index}"


def upsert_document_chunks(
    document_id: str,
    filename: str,
    chunks: list,
    embeddings: list[list[float]],
    embedding_model: str,
    user_id: str | int | None = None,
    persist_directory: str | None = None,
    collection_name: str | None = None,
) -> int:
    """Replace all chunks for a document and store new chunks + embeddings."""
    if len(chunks) != len(embeddings):
        raise VectorStoreError("Chunk count does not match generated embedding count.")

    doc_id = str(document_id)
    uid_str = str(user_id).strip() if user_id is not None else ""
    try:
        collection = get_collection(persist_directory, collection_name, user_id=user_id)
        # Remove any existing vectors for this document to prevent duplicates on re-index
        if collection.count() > 0:
            collection.delete(where={"document_id": doc_id})

        if not chunks:
            return 0

        ids = [make_chunk_id(doc_id, c.chunk_index) for c in chunks]
        documents = [c.text for c in chunks]
        vector_dim = len(embeddings[0]) if embeddings else 0
        metadatas = [
            {
                "document_id": doc_id,
                "user_id": uid_str,
                "filename": str(filename),
                "chunk_index": int(c.chunk_index),
                "page_number": int(c.page_number or 0),
                "page_end": int(c.page_end or 0),
                "token_count": int(c.token_count or 0),
                "embedding_model": str(embedding_model or ""),
                "embedding_dimension": int(vector_dim),
            }
            for c in chunks
        ]

        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )
        return len(ids)
    except VectorStoreError:
        raise
    except Exception as exc:
        logger.exception("Failed to store chunks in ChromaDB for document %s", doc_id)
        raise VectorStoreError("Failed to store document vectors in ChromaDB.") from exc


def delete_document_chunks(
    document_id: str,
    user_id: str | int | None = None,
    persist_directory: str | None = None,
    collection_name: str | None = None,
) -> None:
    """Delete every stored chunk belonging to the given document ID."""
    doc_id = str(document_id)
    try:
        collection = get_collection(persist_directory, collection_name, user_id=user_id)
        collection.delete(where={"document_id": doc_id})
    except Exception as exc:
        logger.exception("Failed to delete ChromaDB vectors for document %s", doc_id)
        raise VectorStoreError("Failed to remove document vectors from ChromaDB.") from exc


def query_similar_chunks(
    query_embedding: list[float],
    top_k: int | None = None,
    document_ids: list[str] | None = None,
    user_id: str | int | None = None,
    persist_directory: str | None = None,
    collection_name: str | None = None,
) -> list[RetrievedChunk]:
    """Query ChromaDB using cosine similarity scoped to a user and optional document IDs."""
    k = max(1, int(top_k or settings.RETRIEVAL_TOP_K))
    try:
        collection = get_collection(persist_directory, collection_name, user_id=user_id)
        total_count = collection.count()
        if total_count == 0:
            return []

        conditions: list[dict] = []
        if user_id is not None and str(user_id).strip():
            conditions.append({"user_id": str(user_id).strip()})

        if document_ids:
            clean_ids = [str(d) for d in document_ids if str(d).strip()]
            if len(clean_ids) == 1:
                conditions.append({"document_id": clean_ids[0]})
            elif len(clean_ids) > 1:
                conditions.append({"document_id": {"$in": clean_ids}})

        where_filter = None
        if len(conditions) == 1:
            where_filter = conditions[0]
        elif len(conditions) > 1:
            where_filter = {"$and": conditions}

        n_results = min(k, total_count)
        query_kwargs = {
            "query_embeddings": [query_embedding],
            "n_results": n_results,
            "include": ["documents", "metadatas", "distances"],
        }
        if where_filter is not None:
            query_kwargs["where"] = where_filter

        raw = collection.query(**query_kwargs)
    except Exception as exc:
        logger.exception("ChromaDB similarity query failed")
        raise VectorStoreError("Vector search failed while retrieving document context.") from exc

    ids_list = (raw.get("ids") or [[]])[0]
    docs_list = (raw.get("documents") or [[]])[0]
    metas_list = (raw.get("metadatas") or [[]])[0]
    dists_list = (raw.get("distances") or [[]])[0]

    results: list[RetrievedChunk] = []
    for chunk_id, text, meta, dist in zip(ids_list, docs_list, metas_list, dists_list):
        meta = meta or {}
        similarity = max(0.0, min(1.0, 1.0 - float(dist)))
        results.append(
            RetrievedChunk(
                chunk_id=str(chunk_id),
                document_id=str(meta.get("document_id", "")),
                filename=str(meta.get("filename", "Unknown document")),
                chunk_index=int(meta.get("chunk_index", 0)),
                page_number=int(meta.get("page_number", 0)),
                page_end=int(meta.get("page_end", 0)),
                text=str(text or ""),
                score=round(similarity, 4),
            )
        )

    results.sort(key=lambda item: item.score, reverse=True)
    return results
