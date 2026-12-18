# Technical Architecture — DocuMind

## 1. Architectural Pattern
DocuMind follows a **Layered Django Architecture** combining Django's Model-Template-View (MTV) pattern with dedicated domain service modules (`documents/services/` and `rag/`). Backend Python code resides under `backend/`, while templates and static assets reside under `frontend/`, keeping presentation cleanly decoupled from business logic and RAG orchestration.

## 2. Component Breakdown

1. **Presentation Layer (`frontend/`)**:
   - **Templates**: `base.html` (shared navigation bar, status pills, config alert banner, toast container), `dashboard.html` (stats, drag-and-drop uploader, recent uploads, document library table), `chat.html` (two-column sidebar scope filter + chat workspace), and `accounts/login.html`, `accounts/register.html`.
   - **Client Scripts**: `app.js` manages CSRF cookie extraction (`csrftoken`), toast alerts, `XMLHttpRequest` upload progress tracking, document deletion, and re-indexing. `chat.js` manages document scope state, markdown-safe answer formatting, asynchronous `Fetch API` requests to `/api/chat/ask/` and `/api/chat/reset/`, and source citation rendering.

2. **Authentication & Authorization Layer (`backend/accounts/`)**:
   - Uses Django's `AuthenticationMiddleware` and `SessionMiddleware`.
   - Page views use `@login_required` (redirecting unauthenticated users to `/accounts/login/`).
   - JSON API endpoints use `@api_login_required` (`accounts/decorators.py`), returning HTTP `401` JSON rather than HTML redirects so client JavaScript can handle expired sessions cleanly.

3. **Document Management & Ingestion Layer (`backend/documents/`)**:
   - `models.py` stores file metadata (`Document`) linked via `owner` ForeignKey to `AUTH_USER_MODEL`. Raw text is **never** stored in SQLite.
   - `services/extractor.py` parses PDF, DOCX, and TXT files and normalizes text.
   - `services/chunker.py` converts extracted segments into overlapping token-bounded `TextChunk` records.
   - `services/ingestion.py` coordinates validation, SHA-256 deduplication per user, embedding generation, ChromaDB upsert, status persistence, and deletion cleanup.

4. **RAG Pipeline Layer (`backend/rag/`)**:
   - `embeddings.py`: Wraps Cohere `ClientV2.embed` (`embed-v4.0`, `1024` dimensions).
   - `vector_store.py`: Manages ChromaDB `PersistentClient` (`anonymized_telemetry=False`), per-user collections (`documind_cohere_<dim>_u_<user_id>`), cosine HNSW indexing, and metadata filtering.
   - `retriever.py`: Embeds user questions (`input_type="search_query"`) and queries ChromaDB.
   - `generator.py`: Builds prompt-injection-resistant prompts with `<retrieved_context>` blocks and invokes Groq `chat.completions.create`.
   - `pipeline.py`: Orchestrates credential checks, retrieval, empty-result handling, generation, and source citation serialization.

5. **Chat Persistence Layer (`backend/chat/`)**:
   - `models.py`: `ChatSession` (owned by `owner`) and `ChatMessage` (stores `role`, `content`, `sources` JSON, `selected_document_ids` JSON, `model_used`).
   - `views.py`: Validates questions, enforces document ownership on selected filters, supplies up to the last 6 conversation turns as history, and commits user + assistant messages atomically (`transaction.atomic()`).

## 3. System Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Browser Client (HTML / CSS / Vanilla JS)"]
        UI_Auth["Login & Register Pages"]
        UI_Dash["Dashboard (app.js + XHR Upload)"]
        UI_Chat["Chat Workspace (chat.js + Fetch API)"]
    end

    subgraph Django["Django Backend (backend/)"]
        Auth["accounts/ (Auth & @api_login_required)"]
        DocViews["documents/views.py"]
        ChatViews["chat/views.py"]

        subgraph Ingestion["documents/services/"]
            Ext["extractor.py (PyMuPDF / python-docx / TXT)"]
            Chk["chunker.py (tiktoken 800/120)"]
            Ing["ingestion.py (SHA-256 Dedup & Lifecycle)"]
        end

        subgraph RAG["rag/ Pipeline"]
            Emb["embeddings.py (Cohere ClientV2)"]
            Vec["vector_store.py (ChromaDB Manager)"]
            Ret["retriever.py"]
            Gen["generator.py (Groq SDK)"]
            Pipe["pipeline.py"]
        end
    end

    subgraph Storage["Local Persistence"]
        SQLite[("SQLite (backend/db.sqlite3)")]
        Media["Local Media (media/documents/<user_id>/)"]
        Chroma[("ChromaDB (chroma_db/)")]
    end

    subgraph External["External AI APIs"]
        Cohere["Cohere Embeddings API (embed-v4.0, 1024-D)"]
        Groq["Groq Chat Completions API (openai/gpt-oss-20b)"]
    end

    UI_Auth --> Auth
    UI_Dash -->|XHR / Fetch + CSRF| DocViews
    UI_Chat -->|Fetch + CSRF| ChatViews

    Auth --> SQLite
    DocViews --> Ing
    Ing --> Ext --> Chk --> Emb
    Emb -->|search_document| Cohere
    Ing --> Vec --> Chroma
    Ing --> SQLite
    Ing --> Media

    ChatViews --> Pipe
    Pipe --> Ret --> Emb
    Emb -->|search_query| Cohere
    Ret --> Vec --> Chroma
    Pipe --> Gen --> Groq
    ChatViews --> SQLite
```

## 4. Frontend–Backend Communication
- **Page Rendering**: Standard Django `GET` views return server-rendered HTML templates (`dashboard.html`, `chat.html`, `login.html`, `register.html`). Initial chat messages are embedded securely via Django's `{{ initial_chat_data|json_script:"initial-chat-data" }}` to prevent script-tag XSS/JSON parsing issues.
- **Asynchronous Mutations & Queries**:
  - File uploads use `XMLHttpRequest` (`POST /api/documents/upload/`) so `xhr.upload.onprogress` reports real upload byte percentages.
  - Library refreshes (`GET /api/documents/`), re-indexing (`POST /api/documents/<uuid>/reindex/`), deletions (`DELETE /api/documents/<uuid>/`), chat queries (`POST /api/chat/ask/`), and chat resets (`POST /api/chat/reset/`) use `fetch()`.
  - All state-changing requests attach the `X-CSRFToken` header read from the `csrftoken` cookie (`@ensure_csrf_cookie`).

## 5. Multi-User Isolation Architecture
Isolation is enforced at **three layers**:
1. **Relational Layer (SQLite)**: Every `Document` and `ChatSession` has an `owner` foreign key. All queries filter by `owner=request.user`, and single-record endpoints use `get_object_or_404(..., owner=request.user)`.
2. **Filesystem Layer**: Uploaded files are stored under `media/documents/<owner_id>/<doc_id><ext>`.
3. **Vector Layer (ChromaDB)**: `vector_store.py` assigns each user a separate HNSW collection (`documind_cohere_1024_u_<user_id>`) **and** attaches `user_id` metadata to every chunk, enforcing `{"user_id": str(user_id)}` in `where` filters during retrieval.
