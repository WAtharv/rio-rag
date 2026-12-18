# Technology Stack — DocuMind

All technologies, libraries, and versions below are verified directly against `requirements.txt`, `backend/config/settings.py`, `frontend/`, and Python runtime inspection (`Python 3.11.9`).

## 1. Comprehensive Technology Stack Table

| Category | Technology / Tool | Verified Version | Purpose in DocuMind | Where Used in Project |
| :--- | :--- | :--- | :--- | :--- |
| **Language** | Python | `3.11.9` | Core backend runtime, services, and scripts | `backend/` (`.venv/`) |
| **Web Framework** | Django | `5.2.20` | MVC/MTV framework, ORM, routing, CSRF, session auth, template engine, test runner | `backend/config/`, `accounts/`, `documents/`, `chat/`, `rag/` |
| **Relational Database** | SQLite | Built-in (`sqlite3` via Django) | Persists users, sessions, document metadata, and chat history (`db.sqlite3`) | `backend/config/settings.py`, `backend/db.sqlite3` |
| **Vector Database** | ChromaDB | `1.5.8` | Local persistent HNSW vector store with cosine distance and metadata filtering | `backend/rag/vector_store.py`, `chroma_db/` |
| **Embedding API SDK** | Cohere Python SDK (`cohere`) | `7.3.2` | Generates `1024`-D embeddings via `ClientV2.embed` (`embed-v4.0`, `search_document` / `search_query`) | `backend/rag/embeddings.py` |
| **LLM Inference SDK** | Groq Python SDK (`groq`) | `0.37.1` | Fast LLM chat completions (default `openai/gpt-oss-20b`) | `backend/rag/generator.py` |
| **PDF Parser** | PyMuPDF (`pymupdf`) | `1.28.2` | Extracts per-page text and page counts from PDF files | `backend/documents/services/extractor.py` |
| **DOCX Parser** | `python-docx` | `1.2.0` | Extracts paragraphs, tables, and explicit page breaks from `.docx` files | `backend/documents/services/extractor.py` |
| **Tokenizer** | `tiktoken` | `0.12.0` | BPE token counting (`cl100k_base`) for chunk sizing with offline regex fallback | `backend/documents/services/chunker.py` |
| **Config Loader** | `python-dotenv` | `1.2.2` | Loads `.env` environment variables into `os.environ` at startup | `backend/config/settings.py` |
| **Frontend Markup** | HTML5 & Django Templates | Standard | Server-rendered page shells, CSRF tokens, `json_script` serialization | `frontend/templates/` |
| **Styling** | Custom CSS3 | Standard | Minimal dark-charcoal responsive layout, cards, badges, chat layout | `frontend/static/css/style.css` |
| **Client Scripting** | Vanilla JavaScript (ES6+) | Standard | Drag-and-drop XHR upload progress, Fetch API calls, dynamic DOM rendering | `frontend/static/js/app.js`, `frontend/static/js/chat.js` |
| **Testing** | `django.test` + `unittest.mock` | Built-in (`Django 5.2.20`) | Unit, integration, and end-to-end tests with mocked external APIs | `accounts/tests.py`, `documents/tests.py`, `rag/tests.py`, `chat/tests.py` |

## 2. Intentionally Excluded Frameworks
Per architectural design constraints verified in the codebase, the following frameworks are **not** used:
- **Frontend frameworks**: No React, Vue, Angular, Tailwind CSS, or Bootstrap.
- **RAG orchestration wrappers**: No LangChain or LangGraph; chunking, retrieval, prompt construction, and SDK calls are written in pure Python.
- **Async task brokers**: No Celery or Redis; ingestion executes synchronously in Django request handlers.
