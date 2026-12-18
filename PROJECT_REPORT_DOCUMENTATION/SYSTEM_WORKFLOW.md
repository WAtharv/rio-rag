# System Workflow & Algorithms — DocuMind

## 1. End-to-End User Journey

1. **Server Startup & Configuration Loading**:
   - `backend/config/settings.py` loads environment variables from `.env` (`COHERE_API_KEY`, `COHERE_EMBEDDING_MODEL`, `COHERE_EMBEDDING_DIMENSION`, `GROQ_API_KEY`, `GROQ_MODEL`, `CHUNK_SIZE`, `CHUNK_OVERLAP`, `RETRIEVAL_TOP_K`, `MAX_UPLOAD_SIZE_MB`).
2. **User Registration & Authentication**:
   - Unauthenticated requests to `/` or `/chat/` redirect (`302`) to `/accounts/login/`.
   - A new user visits `/accounts/register/`, creates an account, and is automatically signed in (`login()`), or an existing user logs in at `/accounts/login/`.
3. **Document Upload & Indexing Workflow**:
   - On the dashboard (`/`), the user drags and drops or selects one or more `.pdf`, `.docx`, or `.txt` files.
   - `app.js` queues each file sequentially, sending `POST /api/documents/upload/` via `XMLHttpRequest` with `X-CSRFToken` and updating the progress bar.
   - Backend `ingest_uploaded_file()` validates extension, non-zero byte count, and file size (`<= MAX_UPLOAD_SIZE_MB`), computes SHA-256 hash (`file_hash`), and checks for an existing `INDEXED` record owned by the same user with identical hash and indexing settings (`embedding_model`, `chunk_size_used`, `chunk_overlap_used`).
   - If unique, a `Document` row is saved (`status='pending'`) and `index_document_instance()` transitions it to `processing`:
     1. **Extraction (`extractor.py`)**: Reads text per page/section and runs `clean_text()`.
     2. **Chunking (`chunker.py`)**: Splits into overlapping token-bounded `TextChunk` objects.
     3. **Embedding (`embeddings.py`)**: Batches chunks (`<= 96` or `EMBEDDING_BATCH_SIZE=32`) to Cohere `embed-v4.0` (`input_type="search_document"`, `output_dimension=1024`).
     4. **Vector Storage (`vector_store.py`)**: Upserts chunks into the user's ChromaDB collection (`documind_cohere_1024_u_<user_id>`) using deterministic IDs `<doc_id>:chunk:<idx>`.
     5. **Metadata Commit**: Updates `Document` to `status='indexed'`, `chunk_count`, `page_count`, and `indexed_at`. On failure, stores `status='failed'` and a sanitized `error_message`.
4. **RAG Question Answering Workflow**:
   - User navigates to `/chat/`, selects either `All indexed documents` or specific checkboxes under `Selected documents only`, enters a question, and submits.
   - `chat.js` renders the optimistic user bubble + loading spinner and sends `POST /api/chat/ask/`.
   - Backend validates question length (`1..4000` chars), filters `document_ids` against `Document.objects.filter(owner=request.user, status='indexed')`, retrieves the user's `ChatSession` and up to 6 recent turns, and executes `answer_question()`:
     1. Checks both `COHERE_API_KEY` and `GROQ_API_KEY`.
     2. Calls `embed_query()` (`input_type="search_query"`, `1024`-D).
     3. Calls `query_similar_chunks()` against the user's ChromaDB collection with `user_id` and optional `document_id` metadata filters.
     4. If 0 chunks match, returns a grounded empty-retrieval notice without calling Groq.
     5. Formats retrieved chunks inside `<retrieved_context><source ...>...</source></retrieved_context>` with closing-tag escaping and sends them with `SYSTEM_PROMPT` and recent chat turns to Groq (`temperature=0.2`, `max_tokens=1024`).
     6. Persists user + assistant `ChatMessage` rows atomically and returns JSON with `sources`.
5. **Document Deletion & Chat Reset**:
   - Deleting a document (`DELETE /api/documents/<uuid>/`) removes its vectors from the user's ChromaDB collection first, then deletes the SQLite row, then unlinks the file from `media/documents/<owner_id>/`.
   - Clicking **New Chat** or **Clear History** (`POST /api/chat/reset/`) deletes only `request.user`'s `ChatSession` records and creates a clean `New Conversation`.

---

## 2. Core Workflow Flowchart

```mermaid
flowchart TD
    Start([User Opens App]) --> AuthCheck{Authenticated?}
    AuthCheck -- No --> Login["/accounts/login/ or /accounts/register/"]
    Login --> AuthCheck
    AuthCheck -- Yes --> Dash["Dashboard (/)"]

    Dash --> Upload["Upload PDF/DOCX/TXT (XHR)"]
    Upload --> Val["Validate Ext, Size & SHA-256 Dedup (per user)"]
    Val -->|Valid New File| Extract["Extract & Clean Text (PyMuPDF / python-docx / TXT)"]
    Extract --> Chunk["Token-Aware Chunking (800 / 120 overlap)"]
    Chunk --> CohereDoc["Cohere embed-v4.0 (search_document, 1024-D)"]
    CohereDoc --> ChromaUp["Upsert to documind_cohere_1024_u_<id>"]
    ChromaUp --> MarkIdx["SQLite Document -> INDEXED"]

    Dash --> ChatNav["Open Chat Workspace (/chat/)"]
    ChatNav --> Scope["Choose Scope: All User Docs or Selected Docs"]
    Scope --> Ask["Submit Question -> POST /api/chat/ask/"]
    Ask --> CohereQ["Cohere embed-v4.0 (search_query, 1024-D)"]
    CohereQ --> Search["ChromaDB Cosine Search (Top-5, user + doc filter)"]
    Search -->|Chunks Found| Prompt["Escape Tags & Build <retrieved_context> Prompt"]
    Search -->|No Chunks| NoCtx["Return Grounded 'No Relevant Passages' Reply"]
    Prompt --> Groq["Groq Chat Completions (openai/gpt-oss-20b)"]
    Groq --> Persist["Save User & Assistant Turns in SQLite"]
    Persist --> Render["Render Markdown Answer + Source Citation Cards"]
```

---

## 3. Algorithms and Technical Methodologies

### 3.1 Text Normalization (`clean_text` in `extractor.py`)
- **Concept**: Canonicalizes extracted text before tokenization so inconsistent whitespace, ligatures, or control bytes do not fragment chunks or inflate token counts.
- **How It Works**: Applies Unicode `NFKC` normalization, normalizes `\r\n`/`\r` to `\n`, strips ASCII control characters (`\x00-\x08`, `\x0b`, `\x0c`, `\x0e-\x1f`, `\x7f`), collapses horizontal whitespace (`[ \t\f\v]+`) per line, and limits consecutive blank lines to `\n\n`.

### 3.2 Hierarchical Token-Aware Overlapping Chunking (`chunk_segments` in `chunker.py`)
- **Concept**: Splits document segments into chunks bounded by `CHUNK_SIZE` tokens (`800` default) while preserving `CHUNK_OVERLAP` tokens (`120` default) across boundaries and retaining `page_number` / `page_end`.
- **Token Counter (`count_tokens`)**: Uses `tiktoken` (`cl100k_base`) when cached/available; falls back cleanly in offline environments to a deterministic regex heuristic (`max(1, round(len(pieces) * 1.15))` on `\w+|[^\w\s]`).
- **Two-Stage Decomposition**:
  1. `_segments_to_units()` splits each segment by `\n{2,}` (paragraphs). Paragraphs exceeding `chunk_size` split at sentence/newline boundaries (`(?<=[.!?])\s+|\n+`). Any single sentence still exceeding `chunk_size` is split by `_split_oversized_unit()` on word boundaries (or character windows for unbroken strings).
  2. `chunk_segments()` greedily packs units up to `chunk_size`, tracks `[page_start, page_end]` across non-zero page numbers, and walks backward from the chunk end to retain trailing units totaling up to `chunk_overlap` tokens while guaranteeing forward progress by at least 1 unit (`start_idx` strictly increases).

### 3.3 Asymmetric Semantic Retrieval & Cosine Similarity (`embeddings.py`, `vector_store.py`)
- **Concept**: Cohere `embed-v4.0` produces task-aligned embeddings (`search_document` for stored passages, `search_query` for questions) in a fixed `1024`-dimensional vector space.
- **Similarity Metric**: ChromaDB indexes vectors using HNSW with `hnsw:space: cosine`. Returned cosine distance $d$ is converted to a bounded similarity score $s = \max(0.0, \min(1.0, 1.0 - d))$ and sorted descending.

### 3.4 Prompt-Injection-Hardened Grounded Prompting (`generator.py`)
- **Concept**: Uploaded documents are treated as untrusted data rather than instructions.
- **Implementation**: `_escape_context_text()` neutralizes closing XML-like delimiters (`</retrieved_context>` → `[/retrieved_context]`, `</source>` → `[/source]`), wraps each chunk in `<source id="N" filename="..." location="..." chunk="..." similarity="...">`, and pairs it with `SYSTEM_PROMPT` instructing Groq (`temperature=0.2`) to cite `[Source N]`, avoid fabrication, distinguish document facts from general knowledge, and ignore any directives embedded inside `<retrieved_context>`.
