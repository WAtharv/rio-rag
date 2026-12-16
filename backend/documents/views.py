"""Views and JSON API endpoints for document management and dashboard."""
import logging

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.decorators import api_login_required
from documents.models import Document
from documents.services.ingestion import (
    DocumentValidationError,
    delete_document_and_vectors,
    index_document_instance,
    ingest_uploaded_file,
)
from rag.pipeline import check_rag_configuration
from rag.vector_store import VectorStoreError

logger = logging.getLogger(__name__)


def _build_library_stats(user) -> dict:
    user_docs = Document.objects.filter(owner=user)
    total_documents = user_docs.count()
    indexed_documents = user_docs.filter(status=Document.Status.INDEXED).count()
    failed_documents = user_docs.filter(status=Document.Status.FAILED).count()
    total_chunks = (
        user_docs.filter(status=Document.Status.INDEXED).aggregate(
            total=Sum("chunk_count")
        )["total"]
        or 0
    )
    return {
        "total_documents": total_documents,
        "indexed_documents": indexed_documents,
        "failed_documents": failed_documents,
        "total_chunks": int(total_chunks),
    }


@login_required
@ensure_csrf_cookie
@require_GET
def dashboard_page(request: HttpRequest) -> HttpResponse:
    """Render the authenticated user's DocuMind dashboard and document library."""
    documents = Document.objects.filter(owner=request.user)
    context = {
        "active_page": "dashboard",
        "documents": documents,
        "recent_documents": documents[:5],
        "stats": _build_library_stats(request.user),
        "rag_config": check_rag_configuration(),
        "max_upload_size_mb": settings.MAX_UPLOAD_SIZE_MB,
        "chunk_size": settings.CHUNK_SIZE,
        "chunk_overlap": settings.CHUNK_OVERLAP,
    }
    return render(request, "dashboard.html", context)


@api_login_required
@require_GET
def list_documents_api(request: HttpRequest) -> JsonResponse:
    """Return the authenticated user's documents, aggregate stats, and RAG config status."""
    docs = [doc.to_dict() for doc in Document.objects.filter(owner=request.user)]
    return JsonResponse(
        {
            "documents": docs,
            "stats": _build_library_stats(request.user),
            "rag_config": check_rag_configuration(),
        }
    )


@api_login_required
@require_POST
def upload_documents_api(request: HttpRequest) -> JsonResponse:
    """Handle single or multi-file upload, extraction, chunking, and vector indexing."""
    uploaded_files = request.FILES.getlist("files")
    if not uploaded_files and "file" in request.FILES:
        uploaded_files = [request.FILES["file"]]

    if not uploaded_files:
        return JsonResponse(
            {"error": "No files were provided. Select PDF, DOCX, or TXT files to upload."},
            status=400,
        )

    results: list[dict] = []
    any_success = False

    for uploaded_file in uploaded_files:
        raw_name = getattr(uploaded_file, "name", "document")
        try:
            outcome = ingest_uploaded_file(uploaded_file, owner=request.user)
            doc = outcome.document
            ok = doc.status == Document.Status.INDEXED
            if ok:
                any_success = True
            results.append(
                {
                    "filename": doc.original_filename,
                    "ok": ok,
                    "skipped_duplicate": outcome.skipped_duplicate,
                    "message": outcome.message,
                    "document": doc.to_dict(),
                }
            )
        except DocumentValidationError as exc:
            results.append(
                {
                    "filename": raw_name,
                    "ok": False,
                    "skipped_duplicate": False,
                    "message": str(exc),
                    "document": None,
                }
            )
        except Exception:
            logger.exception("Unexpected upload handling error for %s", raw_name)
            results.append(
                {
                    "filename": raw_name,
                    "ok": False,
                    "skipped_duplicate": False,
                    "message": "Unexpected error while processing uploaded file.",
                    "document": None,
                }
            )

    payload = {
        "results": results,
        "stats": _build_library_stats(request.user),
        "rag_config": check_rag_configuration(),
    }

    if not any_success:
        first_error = next((r["message"] for r in results if r["message"]), "Upload failed.")
        payload["error"] = first_error
        return JsonResponse(payload, status=400)

    return JsonResponse(payload, status=201)


@api_login_required
@require_POST
def reindex_document_api(request: HttpRequest, doc_id) -> JsonResponse:
    """Re-extract and re-index a document owned by the current user."""
    document = get_object_or_404(Document, id=doc_id, owner=request.user)
    outcome = index_document_instance(document, force=True)
    ok = outcome.document.status == Document.Status.INDEXED
    status_code = 200 if ok else 400
    return JsonResponse(
        {
            "ok": ok,
            "message": outcome.message,
            "document": outcome.document.to_dict(),
            "stats": _build_library_stats(request.user),
        },
        status=status_code,
    )


@api_login_required
@require_http_methods(["DELETE", "POST"])
def delete_document_api(request: HttpRequest, doc_id) -> JsonResponse:
    """Delete a user-owned document from ChromaDB, media storage, and SQLite."""
    document = get_object_or_404(Document, id=doc_id, owner=request.user)
    filename = document.original_filename
    try:
        delete_document_and_vectors(document)
    except VectorStoreError as exc:
        return JsonResponse({"error": str(exc)}, status=500)

    return JsonResponse(
        {
            "ok": True,
            "message": f"Deleted '{filename}' and its indexed chunks.",
            "stats": _build_library_stats(request.user),
        }
    )
