"""Document ingestion orchestrator: validation, extraction, chunking, embedding, indexing."""
from dataclasses import dataclass
import hashlib
import logging
import os
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.utils import timezone

from documents.models import Document
from rag.embeddings import EmbeddingAPIError, EmbeddingConfigurationError, embed_texts
from rag.vector_store import VectorStoreError, delete_document_chunks, upsert_document_chunks

from .chunker import chunk_segments
from .extractor import DocumentExtractionError, extract_text

logger = logging.getLogger(__name__)


class DocumentValidationError(Exception):
    """Raised when an uploaded file fails extension, size, or filename validation."""


@dataclass(frozen=True)
class IngestionOutcome:
    """Result returned after processing an uploaded or re-indexed document."""

    document: Document
    skipped_duplicate: bool = False
    message: str = ""


def sanitize_filename(raw_name: str) -> str:
    """Strip directory paths and normalize filename safely."""
    base = os.path.basename((raw_name or "").strip())
    if not base:
        return "document"
    return base[:255]


def compute_uploaded_file_hash(uploaded_file: UploadedFile) -> str:
    """Compute SHA-256 hash of an uploaded file without losing stream position."""
    hasher = hashlib.sha256()
    for chunk in uploaded_file.chunks():
        hasher.update(chunk)
    uploaded_file.seek(0)
    return hasher.hexdigest()


def validate_uploaded_file(uploaded_file: UploadedFile) -> tuple[str, str]:
    """Validate filename extension and file size; return (clean_filename, file_type)."""
    clean_name = sanitize_filename(getattr(uploaded_file, "name", ""))
    ext = Path(clean_name).suffix.lower()
    allowed = set(settings.ALLOWED_UPLOAD_EXTENSIONS)

    if ext not in allowed:
        allowed_list = ", ".join(sorted(e.lstrip(".").upper() for e in allowed))
        raise DocumentValidationError(
            f"Unsupported file type '{ext or 'unknown'}'. Allowed formats: {allowed_list}."
        )

    size = int(getattr(uploaded_file, "size", 0) or 0)
    if size <= 0:
        raise DocumentValidationError(f"'{clean_name}' is empty (0 bytes).")

    if size > settings.MAX_UPLOAD_SIZE_BYTES:
        raise DocumentValidationError(
            f"'{clean_name}' exceeds the maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    return clean_name, ext.lstrip(".")


def index_document_instance(document: Document, force: bool = False) -> IngestionOutcome:
    """Extract, chunk, embed, and index an existing Document record into ChromaDB."""
    embed_model = settings.COHERE_EMBEDDING_MODEL
    chunk_size = settings.CHUNK_SIZE
    chunk_overlap = settings.CHUNK_OVERLAP

    # Avoid embedding the exact same unchanged document repeatedly
    if (
        not force
        and document.status == Document.Status.INDEXED
        and document.embedding_model == embed_model
        and document.chunk_size_used == chunk_size
        and document.chunk_overlap_used == chunk_overlap
        and document.chunk_count > 0
    ):
        return IngestionOutcome(
            document=document,
            skipped_duplicate=True,
            message="Document is already indexed with the current configuration.",
        )

    document.status = Document.Status.PROCESSING
    document.error_message = ""
    document.save(update_fields=["status", "error_message", "updated_at"])

    try:
        extraction = extract_text(document.file.path, document.file_type)
        chunks = chunk_segments(
            extraction.segments,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        if not chunks:
            raise DocumentExtractionError(
                "No indexable text chunks could be created from this document."
            )

        texts = [c.text for c in chunks]
        embeddings = embed_texts(texts, model=embed_model)

        stored_count = upsert_document_chunks(
            document_id=str(document.id),
            filename=document.original_filename,
            chunks=chunks,
            embeddings=embeddings,
            embedding_model=embed_model,
            user_id=document.owner_id,
        )

        document.status = Document.Status.INDEXED
        document.page_count = extraction.page_count
        document.chunk_count = stored_count
        document.embedding_model = embed_model
        document.chunk_size_used = chunk_size
        document.chunk_overlap_used = chunk_overlap
        document.error_message = ""
        document.indexed_at = timezone.now()
        document.save()

        return IngestionOutcome(
            document=document,
            skipped_duplicate=False,
            message=f"Indexed {stored_count} chunks from {document.original_filename}.",
        )
    except (
        DocumentExtractionError,
        EmbeddingConfigurationError,
        EmbeddingAPIError,
        VectorStoreError,
    ) as exc:
        document.status = Document.Status.FAILED
        document.error_message = str(exc)
        document.save(update_fields=["status", "error_message", "updated_at"])
        return IngestionOutcome(
            document=document,
            skipped_duplicate=False,
            message=str(exc),
        )
    except Exception as exc:
        logger.exception("Unexpected ingestion failure for document %s", document.id)
        document.status = Document.Status.FAILED
        document.error_message = "An unexpected error occurred while processing this document."
        document.save(update_fields=["status", "error_message", "updated_at"])
        return IngestionOutcome(
            document=document,
            skipped_duplicate=False,
            message=document.error_message,
        )


def ingest_uploaded_file(uploaded_file: UploadedFile, owner=None) -> IngestionOutcome:
    """Validate, persist, and index an uploaded document scoped to its owner."""
    if owner is None or not getattr(owner, "is_authenticated", False):
        raise DocumentValidationError("An authenticated user is required to upload documents.")

    clean_name, file_type = validate_uploaded_file(uploaded_file)
    file_hash = compute_uploaded_file_hash(uploaded_file)

    existing = Document.objects.filter(
        owner=owner,
        file_hash=file_hash,
        status=Document.Status.INDEXED,
        embedding_model=settings.COHERE_EMBEDDING_MODEL,
        chunk_size_used=settings.CHUNK_SIZE,
        chunk_overlap_used=settings.CHUNK_OVERLAP,
    ).first()
    if existing is not None:
        return IngestionOutcome(
            document=existing,
            skipped_duplicate=True,
            message=(
                f"'{clean_name}' matches already indexed document "
                f"'{existing.original_filename}'. Skipped duplicate embedding."
            ),
        )

    document = Document.objects.create(
        owner=owner,
        original_filename=clean_name,
        file=uploaded_file,
        file_type=file_type,
        file_size=int(uploaded_file.size or 0),
        file_hash=file_hash,
        status=Document.Status.PENDING,
    )

    outcome = index_document_instance(document)

    # Clean up unindexed empty/invalid files from disk if extraction failed immediately
    if document.status == Document.Status.FAILED and "No extractable text" in document.error_message:
        logger.info("Document %s failed extraction: %s", document.id, document.error_message)

    return outcome


def delete_document_and_vectors(document: Document) -> None:
    """Safely remove ChromaDB chunks, media file, and SQLite record."""
    # Delete vectors first so we never leave orphan vectors without a SQLite document
    delete_document_chunks(str(document.id), user_id=document.owner_id)

    file_path = None
    if document.file:
        try:
            file_path = Path(document.file.path)
        except Exception:
            file_path = None

    document.delete()

    if file_path and file_path.exists():
        try:
            file_path.unlink()
        except OSError:
            logger.warning("Could not delete media file for removed document %s", document.id)
