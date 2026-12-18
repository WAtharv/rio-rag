# DocuMind: Multi-User Retrieval-Augmented Generation (RAG) Document Assistant

**Academic Project Report Material (B.Tech Engineering Submission)**

> **Student / College Metadata Placeholders (`[ACTION REQUIRED]`):**
> - **Institution / College Name:** `[ACTION REQUIRED: Enter University / College Name]`
> - **Department:** `[ACTION REQUIRED: Enter Department, e.g., Computer Science & Engineering]`
> - **Student Name(s) & Roll Number(s):** `[ACTION REQUIRED: Enter Author Name(s) and Roll Number(s)]`
> - **Project Guide / Supervisor:** `[ACTION REQUIRED: Enter Guide Name & Designation]`
> - **Academic Year / Semester:** `[ACTION REQUIRED: Enter Academic Session]`

---

## Chapter 1: Introduction

Modern academic, legal, and software engineering workflows depend heavily on unstructured and semi-structured documents stored as PDFs, Microsoft Word files (`.docx`), and plain-text notes (`.txt`). Extracting specific answers across dozens of pages—or synthesizing evidence from multiple files simultaneously—is slow with manual reading and brittle with exact-match keyword search.

Large Language Models (LLMs) offer fluent natural-language comprehension and synthesis, yet standalone LLMs suffer from two fundamental limitations when applied to private or domain-specific corpora:
1. **Knowledge Cutoff and Hallucination:** Models lack visibility into private user files and may generate plausible-sounding but factually unsupported statements.
2. **Context Window and Cost Constraints:** Supplying entire multi-document collections inside every prompt exceeds token limits, increases latency, and degrades attention over relevant facts.

**DocuMind** addresses these limitations through a **Retrieval-Augmented Generation (RAG)** web application built with **Django 5.2**, **SQLite**, **ChromaDB**, **Cohere Embeddings (`embed-v4.0`)**, and **Groq LLM inference (`openai/gpt-oss-20b`)**. Rather than relying on opaque third-party orchestration wrappers (such as LangChain or LangGraph), DocuMind implements document parsing, token-aware overlapping chunking, asymmetric dense vector indexing, multi-user collection isolation, prompt-injection-hardened context construction, and grounded source citations directly in modular Python.

---

## Chapter 2: Problem Statement and Objectives

### 2.1 Problem Statement
Users working with private multi-format document libraries require an interactive system capable of answering natural-language questions grounded strictly in their uploaded files, accompanied by verifiable document names and page references. In addition, when multiple users access the same application instance, documents, vector embeddings, and conversation histories must remain strictly isolated so that one user's corpus never leaks into another user's retrieval results.

### 2.2 Objectives
1. **Multi-Format Text Extraction:** Parse `.pdf` (preserving page numbers), `.docx` (preserving reading order across paragraphs, tables, and explicit page breaks), and `.txt` files while normalizing text and rejecting empty or binary inputs.
2. **Token-Aware Overlapping Chunking:** Partition extracted segments into configurable token-bounded chunks (`CHUNK_SIZE=800`, `CHUNK_OVERLAP=120`) preserving paragraph/sentence boundaries and page ranges.
3. **Asymmetric Dense Vector Indexing:** Embed document chunks (`input_type="search_document"`) and user queries (`input_type="search_query"`) in a shared `1024`-dimensional vector space via Cohere `embed-v4.0`, stored locally in ChromaDB using cosine similarity.
4. **Grounded Answer Generation:** Retrieve the top-`K` (`RETRIEVAL_TOP_K=5`) chunks, wrap excerpts in injection-resistant `<retrieved_context>` tags, and synthesize concise answers with inline `[Source N]` citations via Groq.
5. **Document Scope Filtering:** Enable users to query across all of their indexed files or restrict retrieval to one or more user-selected documents.
6. **Multi-User Authentication and Isolation:** Enforce user authentication (`accounts/`) and isolate SQLite records, media storage paths, ChromaDB collections (`documind_cohere_1024_u_<user_id>`), and chat histories per user.
7. **Automated Verification:** Validate extraction, chunking, vector filtering, authentication, isolation, and API contracts through reproducible automated tests (`manage.py test`).

---

## Chapter 3: Literature Survey / Existing System

### 3.1 Limitations of Existing Approaches
1. **Lexical Keyword Search (`Ctrl+F` / Inverted Index Matching):** Matches exact character strings or stems; fails when a user asks conceptually (e.g., *"deployment checklist"* vs. *"rollout steps"*) and cannot synthesize multi-sentence answers.
2. **Standalone General-Purpose Chatbots:** Rely on parametric pretraining knowledge rather than private user files; prone to factual fabrication without verifiable page-level provenance.
3. **Manual Document Upload into Single-Prompt Chat Windows:** Requires re-uploading files per session, scales poorly across large multi-document libraries, and lacks persistent vector indexing or user-scoped filtering.
4. **Heavyweight Agentic Frameworks:** Wrapper abstractions often obscure chunk boundaries, metadata schemas, error handling, and tenant isolation behind opaque defaults.

### 3.2 Relevant Academic Literature (External References Required)
> **Academic Integrity Notice:** Per project guidelines, no unverified author names, paper titles, or publication venues are fabricated below. Insert verified peer-reviewed citations at the marked placeholders:
- `[ACTION REQUIRED: Literature Review Item 1 — Cite foundational Retrieval-Augmented Generation (RAG) architecture combining parametric sequence-to-sequence generators with non-parametric dense document indices.]`
- `[ACTION REQUIRED: Literature Review Item 2 — Cite dense passage retrieval / bi-encoder embedding research comparing dual-encoder semantic search against BM25 lexical matching.]`
- `[ACTION REQUIRED: Literature Review Item 3 — Cite Hierarchical Navigable Small World (HNSW) approximate nearest-neighbor graph indexing used by vector databases such as ChromaDB.]`
- `[ACTION REQUIRED: Literature Review Item 4 — Cite empirical studies on chunking size/overlap trade-offs and prompt-injection mitigation in RAG systems.]`

---

## Chapter 4: Proposed System

DocuMind implements a lightweight, self-contained **Django MTV + Service-Layer RAG architecture**:
- **Authentication & Multi-User Isolation:** Built on `django.contrib.auth` (`accounts/`), protecting HTML routes (`@login_required`) and JSON APIs (`@api_login_required`). Each user owns dedicated `Document` and `ChatSession` SQLite rows, an isolated media folder (`media/documents/<owner_id>/`), and a dedicated ChromaDB HNSW collection (`documind_cohere_1024_u_<user_id>`) reinforced with `user_id` metadata filters.
- **Deterministic Ingestion & Deduplication:** Computes a SHA-256 `file_hash` per uploaded file. If the same user re-uploads an identical file already indexed under the current embedding model and chunking settings, DocuMind skips duplicate Cohere API calls. Re-indexing clears prior chunks for that document UUID before upserting deterministic IDs (`<doc_id>:chunk:<idx>`).
- **Grounded Generation with Source Traceability:** Retrieves top-`K` cosine-similar chunks, escapes closing context delimiters inside document text, instructs the LLM via `SYSTEM_PROMPT` to treat `<retrieved_context>` strictly as untrusted reference data, and returns structured `sources` metadata (`filename`, `page_label`, `chunk_index`, `score`, `excerpt`) rendered beneath every assistant response.

---

## Chapter 5: Software and Hardware Requirements

### 5.1 Software Requirements (Verified Against Repository)
- **Operating System:** Windows 10/11 (PowerShell 5.1+; portable across Linux/macOS with standard Python `venv`)
- **Runtime:** Python `3.11.9`
- **Backend Framework & Database:** Django `5.2.20`, SQLite (via Python `sqlite3`)
- **Vector Store:** ChromaDB `1.5.8` (local persistent mode)
- **External AI SDKs:** `cohere==7.3.2`, `groq==0.37.1`
- **Document Parsing & Tokenization:** `pymupdf==1.28.2`, `python-docx==1.2.0`, `tiktoken==0.12.0`, `python-dotenv==1.2.2`
- **Client Browser:** Modern web browser supporting ES6 JavaScript, `Fetch API`, and `XMLHttpRequest`

### 5.2 Hardware Requirements
- **Minimum Development Hardware (Recommended for Local Execution):** `[ACTION REQUIRED: Verify/adjust against your test machine specs, e.g., 64-bit x86_64 CPU, 8 GB RAM, >= 2 GB free disk space for Python packages, uploaded media, and ChromaDB HNSW files, plus active internet connection for Cohere and Groq API calls.]`
- *Note:* Hardware specifications are not programmatically enforced in the repository; embedding and LLM inference run remotely on Cohere and Groq cloud infrastructure rather than local GPUs.

---

## Chapter 6: System Architecture and Design

DocuMind separates presentation (`frontend/`) from backend logic (`backend/`) across five Django packages (`config`, `accounts`, `documents`, `rag`, `chat`):

```mermaid
flowchart TB
    Browser["Browser UI (HTML5 / Custom CSS / Vanilla JS)"]
    Browser -->|"Page GET / Form POST"| Auth["accounts/ (Login, Register, Logout)"]
    Browser -->|"XHR Upload / Fetch + CSRF"| DocAPI["documents/views.py"]
    Browser -->|"Fetch + CSRF"| ChatAPI["chat/views.py"]

    DocAPI --> Ing["documents/services/ingestion.py"]
    Ing --> Ext["extractor.py (PyMuPDF / python-docx / TXT)"]
    Ext --> Chk["chunker.py (tiktoken 800 / 120)"]
    Chk --> Emb["rag/embeddings.py (Cohere embed-v4.0)"]
    Ing --> Vec["rag/vector_store.py (ChromaDB)"]
    Ing --> SQLite[("SQLite (db.sqlite3)")]
    Ing --> Media["media/documents/<owner_id>/"]

    ChatAPI --> Pipe["rag/pipeline.py"]
    Pipe --> Ret["rag/retriever.py"] --> Emb
    Ret --> Vec --> Chroma[("ChromaDB (chroma_db/)")]
    Pipe --> Gen["rag/generator.py (Groq SDK)"]
    ChatAPI --> SQLite

    Emb <-->|"HTTPS"| Cohere["Cohere Cloud API"]
    Gen <-->|"HTTPS"| Groq["Groq Cloud API"]
```

### 6.1 Key Design Decisions
1. **No Raw Document Text in SQLite:** SQLite stores only lightweight metadata (`original_filename`, `file_hash`, `status`, `chunk_count`, `page_count`), while chunk text and vectors reside in ChromaDB.
2. **Dual-Layer Multi-User Vector Isolation:** Assigning a separate ChromaDB collection per user *and* filtering on `user_id` metadata prevents cross-user vector leakage even during unfiltered `"All indexed documents"` queries.
3. **Dimension-Partitioned Collections:** Naming collections `documind_cohere_<dimension>_u_<user_id>` prevents incompatible vector dimensions from mixing if `COHERE_EMBEDDING_DIMENSION` changes.

---

## Chapter 7: Detailed Module Description

1. **`config` (`backend/config/`):** Loads `.env` safely (`_env_bool`, `_env_int`), configures SQLite, static/template paths pointing to `frontend/`, authentication redirects (`LOGIN_URL = "/accounts/login/"`), and RAG defaults (`CHUNK_SIZE=800`, `CHUNK_OVERLAP=120`, `RETRIEVAL_TOP_K=5`, `COHERE_EMBEDDING_MODEL=embed-v4.0`, `COHERE_EMBEDDING_DIMENSION=1024`, `GROQ_MODEL=openai/gpt-oss-20b`).
2. **`accounts` (`backend/accounts/`):** Provides `DocuMindAuthenticationForm`, `DocuMindRegisterForm`, `login_view`, `register_view`, `logout_view`, `_safe_next_url()` open-redirect guard, and `@api_login_required` returning `401` JSON for unauthenticated API calls.
3. **`documents` (`backend/documents/`):**
   - `models.py`: Defines `Document` with UUID primary key, `owner` FK, `file_hash`, `status` choices (`pending`, `processing`, `indexed`, `failed`), and `to_dict()` serializer.
   - `services/extractor.py`: Extracts text from PDF (`pymupdf`), DOCX (`python-docx` body order across `Paragraph` and `Table` elements + explicit page breaks), and TXT (`utf-8-sig`, `utf-16`, `cp1252`, `latin-1`, rejecting raw null bytes).
   - `services/chunker.py`: Implements `count_tokens()` (`tiktoken` `cl100k_base` with regex fallback) and `chunk_segments()`.
   - `services/ingestion.py`: Implements `validate_uploaded_file()`, `compute_uploaded_file_hash()`, `ingest_uploaded_file()`, `index_document_instance()`, and `delete_document_and_vectors()`.
   - `views.py`: Serves `dashboard_page` and `/api/documents/*` endpoints scoped to `request.user`.
4. **`rag` (`backend/rag/`):**
   - `embeddings.py`: Wraps `cohere.ClientV2` with batching (`<= 96`), dimension verification, rate-limit retry, and typed exceptions.
   - `vector_store.py`: Manages cached `PersistentClient`, per-user collections, deterministic chunk IDs (`<doc_id>:chunk:<idx>`), cosine queries, and deletion.
   - `retriever.py`, `generator.py`, `pipeline.py`: Implements query embedding, context escaping, Groq completion, and citation serialization.
5. **`chat` (`backend/chat/`):** Defines `ChatSession` and `ChatMessage` models, serves `chat_page` (`json_script` serialization), validates `document_ids` ownership, maintains 6-turn history windows, and commits turns atomically.
6. **`frontend` (`frontend/`):** Responsive dark-charcoal UI (`style.css`), `app.js` (drag-and-drop XHR upload queue, library refresh, delete/re-index actions), and `chat.js` (scope controls, markdown-safe formatting, source cards, reset).

---

## Chapter 8: Database Design

DocuMind uses SQLite (`backend/db.sqlite3`) for relational state and ChromaDB (`chroma_db/`) for dense vectors.

### 8.1 Relational Tables
- **`auth_user`** (Django built-in): `id` (PK), `username` (UNIQUE), `password` (PBKDF2 hash), `email`, `is_active`, `date_joined`, `last_login`.
- **`documents_document`**: `id` (UUID PK), `owner_id` (FK → `auth_user.id`, `CASCADE`), `original_filename`, `file`, `file_type`, `file_size`, `file_hash` (indexed), `status` (indexed), `page_count`, `chunk_count`, `embedding_model`, `chunk_size_used`, `chunk_overlap_used`, `error_message`, `created_at`, `updated_at`, `indexed_at`.
- **`chat_chatsession`**: `id` (UUID PK), `owner_id` (FK → `auth_user.id`, `CASCADE`), `title`, `created_at`, `updated_at`.
- **`chat_chatmessage`**: `id` (UUID PK), `session_id` (FK → `chat_chatsession.id`, `CASCADE`), `role`, `content`, `sources` (JSON), `selected_document_ids` (JSON), `model_used`, `created_at`.

### 8.2 Vector Collection Schema (ChromaDB)
- **Collection Name:** `documind_cohere_<dim>_u_<user_id>` (`{"hnsw:space": "cosine"}`).
- **Chunk Record:** ID `<document_id>:chunk:<chunk_index>`, `1024`-D float vector, raw chunk text, and metadata (`document_id`, `user_id`, `filename`, `chunk_index`, `page_number`, `page_end`, `token_count`, `embedding_model`, `embedding_dimension`).

*(See [DATABASE_DESIGN.md](DATABASE_DESIGN.md) for the complete ER diagram and column constraints.)*

---

## Chapter 9: System Implementation

### 9.1 Text Normalization and Hierarchical Chunking
Extracted page/section text undergoes `clean_text()` (`NFKC` normalization, `\r\n` unification, control-character removal, whitespace collapsing). `chunk_segments()` converts segments into paragraph units, breaks oversized paragraphs at sentence boundaries, and splits extreme single sentences on word windows (`_split_oversized_unit()`). Chunks accumulate up to `chunk_size` tokens while carrying trailing units totaling up to `chunk_overlap` tokens into the next window and tracking `[page_start, page_end]`.

### 9.2 Asymmetric Embeddings and Grounded Prompting
During ingestion, `embed_texts()` calls `cohere.ClientV2.embed(..., model="embed-v4.0", input_type="search_document", output_dimension=1024, embedding_types=["float"])`. During question answering, `embed_query()` calls the same endpoint with `input_type="search_query"`. Retrieved chunks are escaped via `_escape_context_text()` (`</source>` → `[/source]`, `</retrieved_context>` → `[/retrieved_context]`) and passed to Groq (`temperature=0.2`, `max_tokens=1024`) with `SYSTEM_PROMPT` enforcing strict grounding and `[Source N]` citations.

### 9.3 Security and Error Handling Controls
- **CSRF & Session Security:** `CsrfViewMiddleware`, `@ensure_csrf_cookie`, `X-CSRFToken` on AJAX calls, `X_FRAME_OPTIONS = "DENY"`, `SECURE_CONTENT_TYPE_NOSNIFF = True`, and `_safe_next_url()` open-redirect validation.
- **Upload Validation:** Extension allow-list (`{.pdf, .docx, .txt}`), 0-byte rejection, size cap (`MAX_UPLOAD_SIZE_MB=20`), `os.path.basename` path-traversal stripping, and binary null-byte detection for TXT.
- **Safe Error Mapping:** Upstream Cohere, Groq, and ChromaDB failures are mapped to sanitized user-facing messages and structured HTTP codes (`400`, `401`, `404`, `502`, `503`) without exposing stack traces or API keys to the browser.

---

## Chapter 10: Testing and Validation

Testing was performed using Django's `TestCase` framework (`django.test.Client`) with `unittest.mock` mocking Cohere and Groq APIs while executing real file parsing, token chunking, SQLite ORM operations, and local ChromaDB persistence inside temporary directories.

- **Django System Check (`backend\manage.py check`):** `System check identified no issues (0 silenced).`
- **Automated Test Suite (`backend\manage.py test accounts documents rag chat --verbosity=2`):**
  - **23 out of 23 tests passed** in `10.089s` (`OK`).
  - Covered authentication redirects and `401` API responses (`2` tests), extraction/chunking/upload/deduplication/cross-user isolation (`9` tests), ChromaDB per-user collections and Cohere/Groq error handling (`8` tests), and end-to-end filtered RAG chat and multi-user isolation (`4` tests).

*(See [TESTING_REPORT.md](TESTING_REPORT.md) for the complete 23-case test matrix and explicit boundary between mocked and real-component verification.)*

---

## Chapter 11: Results and Discussion

1. **Automated Verification:** All `23` automated tests passed cleanly after the final multi-user and Cohere migration changes, confirming functional correctness of extraction, chunking, SHA-256 deduplication, per-user ChromaDB collection isolation, prompt-injection tag escaping, and chat reset behavior.
2. **Observed Local Storage State:** Direct inspection of the workspace confirms `backend/db.sqlite3` contains all Django auth, session, document, and chat tables, and `chroma_db/` holds persisted cosine-space collections (`documind_cohere_1024_u_1` with `31` indexed vectors and `documind_cohere_1024` with `29` vectors from pre-auth testing), alongside uploaded PDF files under `media/documents/`.
3. **External API Behavior:** During development, direct API probes confirmed live `embed-v4.0` (`1024`-D) responses from Cohere (`HTTP 200`) and live chat completions from Groq (`HTTP 200` on `openai/gpt-oss-20b`), while automated tests keep external APIs mocked for deterministic offline repeatability.
4. **Visual Evidence:** Manual browser screenshots should be inserted here following the checklist in [SCREENSHOTS_REQUIRED.md](SCREENSHOTS_REQUIRED.md).

---

## Chapter 12: Advantages and Applications

### 12.1 Advantages
- **Source Traceability:** Every answer links back to exact filenames, page numbers/ranges, chunk indices, and text excerpts.
- **Strict Multi-User Isolation:** Relational ownership, disk partitioning, and separate per-user ChromaDB collections prevent cross-user data leakage.
- **Zero Heavyweight Framework Lock-In:** Pure Python ingestion and retrieval make chunking parameters, embedding providers, and prompt templates transparent and easy to swap.
- **Cost & Quota Efficiency:** Per-user SHA-256 hash deduplication avoids re-embedding identical files.

### 12.2 Applications
- Academic study assistants for querying lecture notes, syllabi, and reference textbooks.
- Internal organizational knowledge bases for searching policies, SOPs, and technical manuals.
- Legal, compliance, or research document review requiring page-level verification.

---

## Chapter 13: Limitations

1. **No OCR for Scanned PDFs:** Image-only PDFs without embedded text streams fail with `DocumentExtractionError`.
2. **Synchronous Ingestion:** Uploading large documents near the `20 MB` limit blocks the HTTP request thread until extraction, embedding, and indexing complete.
3. **Single Active Chat Session per User in UI:** While `ChatSession` supports UUIDs, the UI and `_get_or_create_active_session()` expose one active conversation per user at a time (resetting deletes prior sessions).
4. **DOCX Page Numbering Constraint:** Standard `.docx` files lack fixed page layout metadata unless explicit Word page breaks (`w:br type="page"` or `w:lastRenderedPageBreak`) are present.
5. **Development Server & SQLite Scale:** Configured for local single-node development (`manage.py runserver`, SQLite, local `chroma_db/`), not high-concurrency production horizontal scaling.
6. **Unverified Automated Browser UI Coverage:** Frontend JS (`app.js`, `chat.js`) is not yet covered by headless browser integration tests.

---

## Chapter 14: Future Scope

1. **Asynchronous Ingestion Queue:** Offload extraction and embedding to background workers for large batches.
2. **OCR Fallback Integration:** Add optional OCR (e.g., Tesseract) when PyMuPDF detects image-only PDF pages.
3. **Multi-Session Chat History Switcher:** Expose a sidebar list of historical `ChatSession` threads per user instead of single-thread reset.
4. **Streaming Responses:** Stream Groq completions token-by-token via Server-Sent Events (SSE).
5. **Hybrid Retrieval:** Combine dense ChromaDB cosine search with BM25 lexical scoring or reranking (`cohere.rerank`) for improved recall on exact identifiers.
6. **Production Deployment Hardening:** Support PostgreSQL, remote/managed vector storage, HTTPS, and object storage for media files.

---

## Chapter 15: Conclusion

DocuMind successfully demonstrates an end-to-end, multi-user Retrieval-Augmented Generation web application engineered cleanly on **Django 5.2**, **SQLite**, **ChromaDB**, **Cohere `embed-v4.0`**, and **Groq**. By combining format-aware extraction, configurable overlapping token chunking, asymmetric dense retrieval, prompt-injection safeguards, and three-layer per-user data isolation, the system delivers verifiable, citation-backed answers while remaining modular, transparent, and testable.

---

## Chapter 16: References

> **Note:** External academic papers must be verified and inserted by the student as listed in [REFERENCES_REQUIRED.md](REFERENCES_REQUIRED.md). Verified software documentation sources used during implementation:

1. Django Software Foundation, *Django 5.2 Documentation*, https://docs.djangoproject.com/en/5.2/ `[ACTION REQUIRED: Add accessed date]`
2. Cohere, *Cohere Embed API v2 (`embed-v4.0`) Documentation*, https://docs.cohere.com/reference/embed `[ACTION REQUIRED: Add accessed date]`
3. Groq, *GroqCloud API Documentation*, https://console.groq.com/docs/ `[ACTION REQUIRED: Add accessed date]`
4. Chroma, *ChromaDB Documentation*, https://docs.trychroma.com/ `[ACTION REQUIRED: Add accessed date]`
5. Artifex Software, *PyMuPDF Documentation*, https://pymupdf.readthedocs.io/ `[ACTION REQUIRED: Add accessed date]`
6. `python-docx` Documentation, https://python-docx.readthedocs.io/ `[ACTION REQUIRED: Add accessed date]`
7. OpenAI `tiktoken` Tokenizer, https://github.com/openai/tiktoken `[ACTION REQUIRED: Add accessed date]`
8. `[ACTION REQUIRED: Insert 4–8 verified peer-reviewed academic references on RAG, dense retrieval, and HNSW vector search]`
