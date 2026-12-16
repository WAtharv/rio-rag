"""Views and JSON API endpoints for DocuMind RAG chat workspace."""
import json
import logging
import uuid

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.decorators import api_login_required
from chat.models import ChatMessage, ChatSession
from documents.models import Document
from rag.embeddings import EmbeddingAPIError
from rag.generator import LLMAPIError
from rag.pipeline import RAGConfigurationError, answer_question, check_rag_configuration
from rag.vector_store import VectorStoreError

logger = logging.getLogger(__name__)

MAX_QUESTION_LENGTH = 4000


def _get_or_create_active_session(user) -> ChatSession:
    session = ChatSession.objects.filter(owner=user).first()
    if session is None:
        session = ChatSession.objects.create(owner=user, title="New Conversation")
    return session


@login_required
@ensure_csrf_cookie
@require_GET
def chat_page(request: HttpRequest) -> HttpResponse:
    """Render the two-column chat workspace scoped to the authenticated user."""
    session = _get_or_create_active_session(request.user)
    documents = Document.objects.filter(owner=request.user)
    indexed_count = documents.filter(status=Document.Status.INDEXED).count()
    messages = session.messages.all()

    context = {
        "active_page": "chat",
        "documents": documents,
        "indexed_count": indexed_count,
        "session": session,
        "initial_chat_data": {
            "sessionId": str(session.id),
            "indexedCount": indexed_count,
            "messages": [m.to_dict() for m in messages],
        },
        "rag_config": check_rag_configuration(),
    }
    return render(request, "chat.html", context)


@api_login_required
@require_GET
def list_sessions_api(request: HttpRequest) -> JsonResponse:
    """Return active session and its message history for the current user."""
    session = _get_or_create_active_session(request.user)
    return JsonResponse(
        {
            "session": session.to_dict(),
            "messages": [m.to_dict() for m in session.messages.all()],
            "rag_config": check_rag_configuration(),
        }
    )


@api_login_required
@require_GET
def get_session_api(request: HttpRequest, session_id) -> JsonResponse:
    """Fetch a specific user-owned chat session and its messages."""
    session = get_object_or_404(ChatSession, id=session_id, owner=request.user)
    return JsonResponse(
        {
            "session": session.to_dict(),
            "messages": [m.to_dict() for m in session.messages.all()],
        }
    )


@api_login_required
@require_POST
def reset_chat_api(request: HttpRequest) -> JsonResponse:
    """Clear only the current user's conversation history and start a fresh session."""
    ChatSession.objects.filter(owner=request.user).delete()
    session = ChatSession.objects.create(owner=request.user, title="New Conversation")
    return JsonResponse(
        {
            "ok": True,
            "session": session.to_dict(),
            "messages": [],
        }
    )


@api_login_required
@require_http_methods(["DELETE"])
def delete_session_api(request: HttpRequest, session_id) -> JsonResponse:
    """Delete a specific user-owned chat session."""
    session = get_object_or_404(ChatSession, id=session_id, owner=request.user)
    session.delete()
    fresh = _get_or_create_active_session(request.user)
    return JsonResponse(
        {
            "ok": True,
            "session": fresh.to_dict(),
            "messages": [m.to_dict() for m in fresh.messages.all()],
        }
    )


@api_login_required
@require_POST
def ask_question_api(request: HttpRequest) -> JsonResponse:
    """Validate question & document filters, run RAG pipeline, and persist messages."""
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "Invalid JSON request body."}, status=400)

    if not isinstance(payload, dict):
        return JsonResponse({"error": "Request body must be a JSON object."}, status=400)

    raw_question = payload.get("question")
    if not isinstance(raw_question, str) or not raw_question.strip():
        return JsonResponse({"error": "Please enter a non-empty question."}, status=400)

    question = raw_question.strip()
    if len(question) > MAX_QUESTION_LENGTH:
        return JsonResponse(
            {"error": f"Question is too long (maximum {MAX_QUESTION_LENGTH} characters)."},
            status=400,
        )

    # Resolve document scope (all indexed documents vs selected IDs)
    raw_doc_ids = payload.get("document_ids")
    selected_ids: list[str] | None = None
    if raw_doc_ids is not None:
        if not isinstance(raw_doc_ids, list):
            return JsonResponse({"error": "document_ids must be a list of IDs."}, status=400)
        parsed_ids: list[str] = []
        for item in raw_doc_ids:
            try:
                parsed_ids.append(str(uuid.UUID(str(item))))
            except ValueError:
                return JsonResponse({"error": "Invalid document ID in selection."}, status=400)
        if parsed_ids:
            indexed_matches = list(
                Document.objects.filter(
                    owner=request.user,
                    id__in=parsed_ids,
                    status=Document.Status.INDEXED,
                ).values_list("id", flat=True)
            )
            if not indexed_matches:
                return JsonResponse(
                    {
                        "error": (
                            "None of the selected documents are indexed yet. "
                            "Upload or re-index a document first."
                        )
                    },
                    status=400,
                )
            selected_ids = [str(doc_uuid) for doc_uuid in indexed_matches]

    if selected_ids is None:
        has_any_indexed = Document.objects.filter(
            owner=request.user,
            status=Document.Status.INDEXED,
        ).exists()
        if not has_any_indexed:
            return JsonResponse(
                {
                    "error": (
                        "No indexed documents are available yet. "
                        "Upload and index at least one PDF, DOCX, or TXT file first."
                    )
                },
                status=400,
            )

    # Resolve session owned by the current user
    session_id = payload.get("session_id")
    if session_id:
        try:
            session_uuid = uuid.UUID(str(session_id))
        except ValueError:
            return JsonResponse({"error": "Invalid session_id."}, status=400)
        session = ChatSession.objects.filter(id=session_uuid, owner=request.user).first()
        if session is None:
            session = _get_or_create_active_session(request.user)
    else:
        session = _get_or_create_active_session(request.user)

    recent_history = [
        {"role": msg.role, "content": msg.content}
        for msg in session.messages.order_by("-created_at")[:6][::-1]
    ]

    try:
        rag_result = answer_question(
            question=question,
            document_ids=selected_ids,
            chat_history=recent_history,
            user_id=request.user.id,
        )
    except RAGConfigurationError as exc:
        return JsonResponse({"error": str(exc), "code": "configuration_error"}, status=503)
    except (EmbeddingAPIError, LLMAPIError, VectorStoreError) as exc:
        return JsonResponse({"error": str(exc), "code": "upstream_error"}, status=502)
    except ValueError as exc:
        return JsonResponse({"error": str(exc), "code": "validation_error"}, status=400)
    except Exception:
        logger.exception("Unexpected error in /api/chat/ask/")
        return JsonResponse(
            {"error": "An unexpected server error occurred while generating the answer."},
            status=500,
        )

    with transaction.atomic():
        user_msg = ChatMessage.objects.create(
            session=session,
            role=ChatMessage.Role.USER,
            content=question,
            selected_document_ids=selected_ids or [],
        )
        assistant_msg = ChatMessage.objects.create(
            session=session,
            role=ChatMessage.Role.ASSISTANT,
            content=rag_result.answer,
            sources=rag_result.sources,
            selected_document_ids=selected_ids or [],
            model_used=rag_result.model_used,
        )
        if session.title == "New Conversation":
            session.title = question[:60] + ("..." if len(question) > 60 else "")
        session.save(update_fields=["title", "updated_at"])

    return JsonResponse(
        {
            "ok": True,
            "session": session.to_dict(),
            "user_message": user_msg.to_dict(),
            "assistant_message": assistant_msg.to_dict(),
        }
    )
