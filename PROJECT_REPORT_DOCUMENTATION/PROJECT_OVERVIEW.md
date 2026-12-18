# Project Overview — DocuMind

## 1. Project Title
**DocuMind: Multi-User Retrieval-Augmented Generation (RAG) Document Assistant**

## 2. Problem Statement
Users, students, and researchers routinely work with heterogeneous collections of technical documents (PDFs, Word documents, and plain-text notes) containing hundreds of pages. Traditional keyword search (`Ctrl+F` or basic lexical matching) fails when queries use synonyms, conceptual phrasing, or cross-paragraph synthesis. Conversely, prompting general-purpose Large Language Models (LLMs) directly without document grounding leads to fabricated answers (hallucinations), zero source traceability, and token-limit constraints when full documents cannot fit into a single prompt. Furthermore, in multi-user environments, shared document stores risk exposing one user's private documents or chat history to another user if strict tenant/user isolation is not enforced across relational storage, file storage, and vector indexes.

## 3. Motivation
Building a lightweight, transparent, end-to-end RAG web application without heavy orchestration abstractions (such as LangChain or LangGraph) demonstrates how modern semantic retrieval, persistent vector indexing, and grounded LLM inference work at the systems level. Combining **Django** for reliable server-side orchestration and session authentication, **PyMuPDF** and **python-docx** for structured document parsing, **Cohere `embed-v4.0`** for asymmetric semantic embeddings (`search_document` vs. `search_query`), **ChromaDB** for local persistent cosine-similarity search, and **Groq** for low-latency LLM generation yields a practical, verifiable, and extensible document assistant.

## 4. Objectives
1. **Multi-Format Document Ingestion**: Support uploading, validating, extracting, normalizing, and chunking `.pdf`, `.docx`, and `.txt` files while preserving page metadata where available.
2. **Configurable Token-Aware Chunking**: Segment extracted text into overlapping token-bounded chunks (`CHUNK_SIZE=800`, `CHUNK_OVERLAP=120` by default) respecting paragraph and sentence boundaries.
3. **Semantic Vector Indexing**: Generate `1024`-dimensional float embeddings using Cohere's `embed-v4.0` model and store them in a persistent local ChromaDB vector collection using cosine similarity.
4. **Grounded Question Answering with Citations**: Embed user queries, retrieve the top-`K` (`RETRIEVAL_TOP_K=5`) relevant chunks, construct prompt-injection-hardened context prompts, and generate concise answers with `[Source N]` citations via Groq.
5. **Document-Scoped Retrieval**: Allow users to query across all of their indexed documents, a single selected document, or multiple selected documents.
6. **Multi-User Isolation**: Provide user registration, login, and logout (`django.contrib.auth`), enforcing per-user isolation across SQLite metadata, disk media directories, ChromaDB collections/metadata filters, and chat sessions.
7. **Responsive Dark-Themed Web Interface**: Deliver a clean, framework-free HTML/CSS/Vanilla JS interface featuring a management dashboard and a two-column chat workspace.

## 5. Scope
- **In Scope (Implemented)**:
  - User registration, login, and logout with session-based authentication.
  - Per-user document upload (single and multi-file drag-and-drop), extraction, chunking, embedding, re-indexing, and deletion.
  - Per-user ChromaDB vector collections (`documind_cohere_<dim>_u_<user_id>`) with `user_id` metadata filtering.
  - Multi-turn chat persisted in SQLite (`ChatSession`, `ChatMessage`) with source citation cards (filename, page range, chunk index, excerpt) and chat reset.
  - Automated unit and integration test suite with mocked external APIs (`23` tests).
- **Out of Scope / Not Implemented in Current Version**:
  - OCR processing for scanned image-only PDFs (rejected with an explicit `DocumentExtractionError`).
  - Asynchronous background task queues (Celery/Redis); document indexing executes synchronously during the upload HTTP request.
  - Streaming LLM token output (SSE/WebSockets).
  - Multiple selectable chat threads in the UI sidebar (the backend maintains one active `ChatSession` per user at a time; resetting deletes and recreates it).
  - Production WSGI/ASGI web server configuration (`gunicorn`/`whitenoise`/reverse proxy) and PostgreSQL migration.

## 6. Proposed Solution
DocuMind implements a modular **Django MVC + Service Layer** architecture:
- **Ingestion Pipeline**: Validates uploaded file extension and size → computes SHA-256 hash to prevent duplicate re-embedding for the same user → extracts cleaned text per page/section → splits into overlapping token-bounded chunks → generates Cohere `search_document` embeddings in batches → upserts vectors and metadata into the user's ChromaDB collection → updates `Document` status in SQLite.
- **Query Pipeline**: Authenticates user → validates question and selected document IDs against `owner=request.user` → embeds question with Cohere `search_query` → executes cosine-similarity search in the user's ChromaDB collection → formats retrieved excerpts in `<retrieved_context>` tags with prompt-injection escaping → sends system rules, recent chat history, and context to Groq → persists turns in SQLite and renders citations in the UI.

## 7. Key Features
- Multi-user authentication (`/accounts/login/`, `/accounts/register/`, `/accounts/logout/`).
- Isolated per-user document libraries, disk storage (`media/documents/<owner_id>/`), and ChromaDB collections.
- Drag-and-drop batch upload UI with real-time `XMLHttpRequest` upload progress and per-file indexing feedback.
- Support for PDF (with page numbers), DOCX (paragraphs, tables, and explicit page breaks), and TXT (multi-encoding with binary rejection).
- SHA-256 file hash deduplication per user to avoid redundant embedding API calls.
- Document deletion that atomically cleans ChromaDB vectors, uploaded files, and SQLite records.
- Two-column chat workspace with document scope filters (`All indexed documents` vs. `Selected documents only`), markdown-safe rendering, and expandable source citation cards.

## 8. Intended Users
- **Students and Researchers**: Querying lecture slides, textbooks, and papers with page-level source verification.
- **Software Engineers and Analysts**: Searching technical specifications, Word policies, and plain-text documentation.
- **Academic Evaluators / Organizations**: Demonstrating an end-to-end, auditable, multi-user RAG architecture on local infrastructure.
