# API & Route Documentation — DocuMind

All endpoints documented below are verified directly against `backend/config/urls.py`, `backend/accounts/urls.py`, `backend/documents/urls.py`, `backend/chat/urls.py`, and `backend/chat/api_urls.py`.

## 1. HTML Page & Authentication Routes

| Method | Endpoint | Purpose | Request Parameters / Body | Response Structure | Auth Required |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/` | Render authenticated user's dashboard & document library | None | HTML (`dashboard.html`) or `302` to `/accounts/login/` | `@login_required` |
| `GET` | `/documents/` | Redirect to `/` (`dashboard`) | None | `302` redirect | No (redirects to `/`, which requires login) |
| `GET` | `/chat/` | Render two-column chat workspace | None | HTML (`chat.html`) or `302` to `/accounts/login/` | `@login_required` |
| `GET`, `POST` | `/accounts/login/` | Render sign-in form or authenticate user | Form: `username`, `password`, optional `next` | HTML (`accounts/login.html`) or `302` to `next` / `/` | Anonymous (authenticated users redirect to `/`) |
| `GET`, `POST` | `/accounts/register/` | Render registration form or create + sign in user | Form: `username`, optional `email`, `password1`, `password2`, optional `next` | HTML (`accounts/register.html`) or `302` to `next` / `/` | Anonymous (authenticated users redirect to `/`) |
| `POST` | `/accounts/logout/` | End user session | CSRF token | `302` to `/accounts/login/` | No (`logout()` clears session) |
| `GET` | `/admin/` | Django built-in admin interface | None | HTML admin portal | Django staff/superuser |

## 2. Document Management JSON API (`/api/documents/`)

All `/api/documents/*` endpoints enforce `@api_login_required` (returning `401` JSON `{"error": "Authentication required. Please sign in to continue."}` when unauthenticated) and Django CSRF protection on `POST`/`DELETE`.

| Method | Endpoint | Purpose | Request Parameters / Body | Response Structure | Auth Required |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/documents/` | List current user's documents, stats, and RAG config readiness | None | `200 OK`: `{ "documents": [...], "stats": { "total_documents", "indexed_documents", "failed_documents", "total_chunks" }, "rag_config": { "cohere_configured", "groq_configured", "ready", "embedding_model", "embedding_dimension", "llm_model" } }` | `@api_login_required` (`401`) |
| `POST` | `/api/documents/upload/` | Upload, extract, chunk, embed, and index one or more files | Multipart form-data: `files` (multi-file) or `file` (single file); CSRF token | `201 Created` (at least 1 indexed) or `400 Bad Request`: `{ "results": [{ "filename", "ok", "skipped_duplicate", "message", "document" }], "stats": {...}, "rag_config": {...}, "error"?: "..." }` | `@api_login_required` (`401`) |
| `POST` | `/api/documents/<uuid:doc_id>/reindex/` | Force re-extraction and re-indexing of a user-owned document | Path param: `doc_id` (UUID); CSRF token | `200 OK` or `400 Bad Request`: `{ "ok": bool, "message": str, "document": {...}, "stats": {...} }` (`404` if not owned by user) | `@api_login_required` (`401`) |
| `DELETE`, `POST` | `/api/documents/<uuid:doc_id>/` | Delete user-owned document vectors, media file, and SQLite row | Path param: `doc_id` (UUID); CSRF token | `200 OK`: `{ "ok": true, "message": str, "stats": {...} }` or `500` on `VectorStoreError` (`404` if not owned by user) | `@api_login_required` (`401`) |

## 3. Chat & RAG Query JSON API (`/api/chat/`)

All `/api/chat/*` endpoints enforce `@api_login_required` (`401` JSON if unauthenticated) and scope sessions/documents strictly to `request.user`.

| Method | Endpoint | Purpose | Request Parameters / Body | Response Structure | Auth Required |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/chat/sessions/` | Get/create active session and message history for user | None | `200 OK`: `{ "session": { "id", "title", "created_at", "updated_at" }, "messages": [...], "rag_config": {...} }` | `@api_login_required` (`401`) |
| `GET` | `/api/chat/sessions/<uuid:session_id>/` | Fetch a specific user-owned chat session and messages | Path param: `session_id` (UUID) | `200 OK`: `{ "session": {...}, "messages": [...] }` (`404` if not owned by user) | `@api_login_required` (`401`) |
| `DELETE` | `/api/chat/sessions/<uuid:session_id>/delete/` | Delete a user-owned session and return fresh active session | Path param: `session_id` (UUID); CSRF token | `200 OK`: `{ "ok": true, "session": {...}, "messages": [...] }` (`404` if not owned by user) | `@api_login_required` (`401`) |
| `POST` | `/api/chat/reset/` | Delete all sessions belonging to current user and create fresh session | CSRF token | `200 OK`: `{ "ok": true, "session": {...}, "messages": [] }` | `@api_login_required` (`401`) |
| `POST` | `/api/chat/ask/` | Run full RAG pipeline on a user question and persist conversation turn | JSON body: `{ "question": str (1..4000 chars), "session_id"?: uuid, "document_ids"?: [uuid, ...] \| null }`; CSRF token | `200 OK`: `{ "ok": true, "session": {...}, "user_message": {...}, "assistant_message": { ..., "sources": [{ "source_number", "document_id", "filename", "page_number", "page_end", "page_label", "chunk_index", "score", "excerpt" }], "model_used" } }`<br>Errors: `400` (validation/no indexed docs), `503` (missing API keys), `502` (Cohere/Groq/Chroma error), `500` (unexpected) | `@api_login_required` (`401`) |
