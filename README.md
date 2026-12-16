# DocuMind — Django-Based RAG Document Assistant

DocuMind is a lightweight, full-stack Retrieval-Augmented Generation (RAG) web application built with **Django**, **ChromaDB**, **Cohere Embeddings** (`embed-v4.0`), and **Groq LLM inference**. Upload PDF, DOCX, and TXT files, inspect indexing status and chunk counts, filter your query scope across one or multiple documents, and ask grounded questions with source citations and page numbers.

## Features

- **Multi-User Authentication & Isolation**: Sign up / sign in with Django accounts (`accounts/`). Documents, uploaded files (`media/documents/<user_id>/`), ChromaDB collections (`documind_cohere_<dim>_u_<user_id>`), and chat sessions are strictly isolated per user.
- **Document Management Dashboard**: Drag-and-drop multi-file uploads (PDF, DOCX, TXT) with live upload/indexing progress, library table, chunk counts, error reporting, re-indexing, and safe deletion.
- **Format-Aware Extraction**:
  - PDF text and page-number extraction via **PyMuPDF** (`pymupdf`)
  - DOCX paragraph & table extraction via **python-docx**
  - Plain-text decoding with binary/empty file rejection
- **Configurable Token-Aware Chunking**: Default `800` tokens per chunk with `120` tokens overlap, preserving page references and paragraph/sentence boundaries.
- **Cohere Embeddings**: Uses `embed-v4.0` (default `1024` dimensions) with `search_document` for document chunks and `search_query` for user questions, plus batching, duplicate-file hash skipping, and clear API error handling.
- **Persistent Vector Storage (ChromaDB)**: Local cosine-similarity collection with deterministic chunk IDs (`<doc_id>:chunk:<index>`), re-index deduplication, and full document cleanup on delete.
- **Grounded Groq Chat Workspace**: Two-column dark workspace with document-scope filtering (All, single document, or multi-select), multi-turn history in SQLite, source citation cards, and prompt-injection protection.

## Technology Stack

- **Backend**: Python 3.11+, Django 5.2, SQLite
- **Frontend**: Django Templates, HTML5, Custom CSS, Vanilla JavaScript (Fetch API & XHR upload progress)
- **RAG & Vector Store**: `cohere` (`embed-v4.0`), `groq`, `chromadb`
- **Document Parsing**: `pymupdf`, `python-docx`, `tiktoken`

## Architecture

```mermaid
flowchart LR
    U["Browser UI (Dashboard & Chat)"] -->|Upload PDF/DOCX/TXT| DJ["Django Backend"]
    DJ --> EX["Extractor (PyMuPDF / python-docx / TXT)"]
    EX --> CH["Token Chunker (800 / 120 overlap)"]
    CH --> CE["Cohere Embeddings API (embed-v4.0)"]
    CE --> VDB[("ChromaDB Persistent Store")]
    DJ --> DB[("SQLite (Metadata & Chat History)")]

    U -->|Question + Document Filter| DJ
    DJ --> QE["Cohere Query Embedding (search_query)"]
    QE --> VDB
    VDB -->|Top-K Chunks + Metadata| PR["Grounded Prompt Builder"]
    PR --> GQ["Groq Chat Completions API"]
    GQ -->|Answer + Source Citations| U
```

## RAG Pipeline Explained

1. **Ingestion**: Uploaded files are validated (extension, non-empty, size limit) and hashed (SHA-256) to skip re-embedding identical indexed files. Text is extracted per page/section, normalized, and split into overlapping token chunks (`CHUNK_SIZE=800`, `CHUNK_OVERLAP=120`).
2. **Indexing**: Chunks are embedded in batches via Cohere's `embed-v4.0` model (`input_type="search_document"`, `output_dimension=1024`) and upserted into a persistent cosine-space ChromaDB collection (`documind_cohere_1024`) with `document_id`, `filename`, `chunk_index`, `page_number`, `page_end`, and `embedding_dimension` metadata.
3. **Retrieval**: When you ask a question, DocuMind embeds the query with `embed-v4.0` (`input_type="search_query"`) and runs cosine similarity search in ChromaDB (`RETRIEVAL_TOP_K=5`), optionally filtered to selected `document_id` values.
4. **Generation**: Retrieved excerpts are wrapped in `<retrieved_context>` tags with prompt-injection safeguards and sent to Groq along with recent conversation turns. The model answers strictly from retrieved evidence and cites `[Source N]`, which the UI renders alongside document names, page numbers, and text excerpts.

## Project Structure

```text
.
├── backend/
│   ├── config/
│   │   ├── asgi.py
│   │   ├── settings.py
│   │   ├── urls.py
│   │   └── wsgi.py
│   ├── documents/
│   │   ├── services/
│   │   │   ├── chunker.py
│   │   │   ├── extractor.py
│   │   │   └── ingestion.py
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── tests.py
│   │   ├── urls.py
│   │   └── views.py
│   ├── rag/
│   │   ├── apps.py
│   │   ├── embeddings.py
│   │   ├── generator.py
│   │   ├── pipeline.py
│   │   ├── retriever.py
│   │   ├── tests.py
│   │   └── vector_store.py
│   ├── chat/
│   │   ├── admin.py
│   │   ├── api_urls.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── tests.py
│   │   ├── urls.py
│   │   └── views.py
│   └── manage.py
├── frontend/
│   ├── static/
│   │   ├── css/style.css
│   │   ├── images/
│   │   └── js/
│   │       ├── app.js
│   │       └── chat.js
│   └── templates/
│       ├── base.html
│       ├── chat.html
│       └── dashboard.html
├── chroma_db/
├── media/
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Installation (Windows PowerShell)

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create your environment file from the template
Copy-Item .env.example .env
```

## Obtaining API Keys

- **Cohere (`COHERE_API_KEY`)**: Sign in to the Cohere Dashboard (`https://dashboard.cohere.com/api-keys`), create an API key, and set `COHERE_EMBEDDING_MODEL=embed-v4.0` and `COHERE_EMBEDDING_DIMENSION=1024`.
- **Groq (`GROQ_API_KEY`)**: Sign in to the GroqCloud console (`https://console.groq.com/`), open **API Keys**, and create a key for chat completions (default model: `openai/gpt-oss-20b`).

Edit `.env` and fill in `COHERE_API_KEY`, `GROQ_API_KEY`, and a strong `DJANGO_SECRET_KEY`.

## Running the Application (Windows PowerShell)

```powershell
# Activate the virtual environment if not already active
.\.venv\Scripts\Activate.ps1

# Apply database migrations
python backend\manage.py makemigrations
python backend\manage.py migrate

# Start the development server
python backend\manage.py runserver
```

Open `http://127.0.0.1:8000/` for the **Dashboard** and `http://127.0.0.1:8000/chat/` for the **Chat Workspace**.

## Running Automated Tests

All automated tests mock external Cohere and Groq API calls while exercising real file extraction, chunking, Django views/APIs, SQLite persistence, and local ChromaDB storage:

```powershell
.\.venv\Scripts\python.exe backend\manage.py test accounts documents rag chat
```

## Usage Guide

1. Visit `http://127.0.0.1:8000/` and drag-and-drop one or more `.pdf`, `.docx`, or `.txt` files.
2. Monitor the upload/indexing progress bar and verify each document moves to **Indexed** with a non-zero chunk count.
3. Click **Open Chat** (`http://127.0.0.1:8000/chat/`).
4. Choose **All indexed documents** or switch to **Selected documents only** and tick specific files in the left sidebar.
5. Ask questions in the composer and inspect the grounded answer and source citation cards underneath.

## Known Limitations

- Single-user workspace without authentication (designed for local/V1 usage).
- Scanned image-only PDFs without embedded text require OCR before upload and are rejected with an informative error.
- Standard DOCX files without explicit page breaks do not carry page numbers (`page_number` is omitted in citations).
- Document indexing runs synchronously inside the upload HTTP request (sufficient for typical documents under 20 MB; very large files take a few seconds).

## Future Enhancements

- Optional OCR fallback for scanned PDFs.
- Multiple saved chat sessions / conversation switcher in the sidebar.
- Streaming token responses over Server-Sent Events (SSE).
- User authentication and per-user isolated ChromaDB collections.
