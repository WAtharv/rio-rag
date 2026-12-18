# Module-Wise Description — DocuMind

## 1. `config` Module
- **Purpose**: Central Django project configuration, environment loading, database/storage paths, RAG hyperparameters, and URL dispatch.
- **Key Files**: `backend/config/settings.py`, `backend/config/urls.py`, `backend/config/wsgi.py`, `backend/config/asgi.py`.
- **Internal Functionality**:
  - Loads `.env` via `dotenv.load_dotenv(PROJECT_ROOT / ".env", override=False)`.
  - Clamps integer environment parameters (`_env_int`) for `COHERE_EMBEDDING_DIMENSION` (`256..4096`), `MAX_UPLOAD_SIZE_MB` (`1..200`), `CHUNK_SIZE` (`100..4000`), `CHUNK_OVERLAP` (`< CHUNK_SIZE`), `RETRIEVAL_TOP_K` (`1..20`), `EMBEDDING_BATCH_SIZE` (`1..128`), and `REQUEST_TIMEOUT_SECONDS` (`5..300`).
  - Routes `/admin/`, `/accounts/`, `/`, `/chat/`, `/api/documents/`, and `/api/chat/`.

## 2. `accounts` Module
- **Purpose**: Multi-user authentication, registration, logout, and API authentication enforcement.
- **Key Files**: `backend/accounts/views.py`, `backend/accounts/forms.py`, `backend/accounts/decorators.py`, `backend/accounts/urls.py`, `backend/accounts/tests.py`.
- **Internal Functionality**:
  - `DocuMindAuthenticationForm` and `DocuMindRegisterForm` extend Django's `AuthenticationForm` and `UserCreationForm` (adding optional `email` and CSS styling attributes).
  - `_safe_next_url()` validates `?next=` redirect targets with `url_has_allowed_host_and_scheme()` to prevent open-redirect vulnerabilities.
  - `api_login_required` decorator returns HTTP `401` JSON for unauthenticated API calls.
- **Interactions**: Protects all views in `documents` and `chat`, and provides `request.user` ownership context.

## 3. `documents` Module
- **Purpose**: Manages uploaded document records, file extraction, text chunking, ingestion orchestration, dashboard rendering, and document CRUD APIs.
- **Key Files**:
  - `backend/documents/models.py` (`Document`)
  - `backend/documents/views.py` (`dashboard_page`, `list_documents_api`, `upload_documents_api`, `reindex_document_api`, `delete_document_api`)
  - `backend/documents/services/extractor.py` (`extract_text`, `clean_text`, `ExtractedSegment`, `ExtractionResult`, `DocumentExtractionError`)
  - `backend/documents/services/chunker.py` (`chunk_segments`, `count_tokens`, `TextChunk`)
  - `backend/documents/services/ingestion.py` (`ingest_uploaded_file`, `index_document_instance`, `delete_document_and_vectors`, `validate_uploaded_file`, `compute_uploaded_file_hash`)
- **Inputs & Outputs**:
  - *Inputs*: Multipart file uploads (`.pdf`, `.docx`, `.txt` up to `MAX_UPLOAD_SIZE_MB`), `doc_id` UUIDs for re-index/delete.
  - *Outputs*: `Document` SQLite rows, cleaned chunks stored in ChromaDB, and JSON summaries (`results`, `stats`, `rag_config`).
- **Interactions**: Calls `rag.embeddings.embed_texts` and `rag.vector_store.{upsert_document_chunks, delete_document_chunks}`; queried by `chat` when validating document selection filters.

## 4. `rag` Module
- **Purpose**: Implements the complete Retrieval-Augmented Generation pipeline using Cohere, ChromaDB, and Groq.
- **Key Files**:
  - `backend/rag/embeddings.py` (`embed_texts`, `embed_query`, `EmbeddingConfigurationError`, `EmbeddingAPIError`)
  - `backend/rag/vector_store.py` (`get_chroma_client`, `get_collection`, `resolve_collection_name`, `upsert_document_chunks`, `delete_document_chunks`, `query_similar_chunks`, `RetrievedChunk`)
  - `backend/rag/retriever.py` (`retrieve_relevant_chunks`)
  - `backend/rag/generator.py` (`format_context_block`, `generate_rag_answer`, `SYSTEM_PROMPT`)
  - `backend/rag/pipeline.py` (`answer_question`, `check_rag_configuration`, `serialize_sources`, `RAGResult`)
- **Inputs & Outputs**:
  - *Inputs*: Chunk text lists (for indexing) or `(question, document_ids, chat_history, top_k, user_id)` (for querying).
  - *Outputs*: Float embedding vectors (`1024`-D), `RetrievedChunk` objects, or `RAGResult(answer, sources, model_used)`.
- **Interactions**: Invoked by `documents.services.ingestion` during indexing/deletion and by `chat.views` during Q&A.

## 5. `chat` Module
- **Purpose**: Manages user conversation sessions, persistent message history, chat workspace rendering, and the `/api/chat/` endpoints.
- **Key Files**: `backend/chat/models.py` (`ChatSession`, `ChatMessage`), `backend/chat/views.py`, `backend/chat/urls.py`, `backend/chat/api_urls.py`, `backend/chat/tests.py`.
- **Internal Functionality**:
  - Enforces a maximum question length of `4000` characters (`MAX_QUESTION_LENGTH`).
  - Validates UUIDs in `document_ids` and verifies ownership (`owner=request.user`, `status=INDEXED`) before querying RAG.
  - Passes up to the 6 most recent messages (`session.messages.order_by("-created_at")[:6][::-1]`) to `answer_question()` for multi-turn context.
  - Saves both `USER` and `ASSISTANT` `ChatMessage` rows inside `transaction.atomic()` and auto-titles new sessions from the first question (truncated to 60 characters).
- **Interactions**: Reads `Document` ownership/status from `documents`, delegates answering to `rag.pipeline.answer_question`, and renders `frontend/templates/chat.html`.

## 6. `frontend` Module
- **Purpose**: Provides the responsive dark-charcoal user interface for authentication, document library management, and RAG chat.
- **Key Files**: `frontend/templates/{base.html, dashboard.html, chat.html, accounts/login.html, accounts/register.html}`, `frontend/static/css/style.css`, `frontend/static/js/{app.js, chat.js}`.
- **Internal Functionality**:
  - `app.js` handles drag-and-drop queues, XHR upload progress bars, toast notifications, table re-rendering, delete confirmations, and `401` redirects.
  - `chat.js` manages scope toggles (`all` vs. `selected`), sidebar checkboxes, lightweight HTML-escaped markdown rendering (`**bold**`, `` `code` ``, `- ` bullet lists), source citation cards, loading spinners, and chat resets.
