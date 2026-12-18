# Testing and Validation Report — DocuMind

## 1. Testing Methodology
- **Framework**: Django's built-in `TestCase` and HTTP `Client` (`django.test`) combined with `unittest.mock` (`patch`, `MagicMock`, `SimpleNamespace`) and `tempfile.TemporaryDirectory`.
- **Isolation Strategy**:
  - Relational tests run against an isolated in-memory SQLite test database (`file:memorydb_default?mode=memory&cache=shared`) created and destroyed automatically per run.
  - Vector store and upload tests override `MEDIA_ROOT` and `CHROMA_PERSIST_DIRECTORY` to temporary directories and invoke `reset_cached_client()` (clearing `SharedSystemClient` cache) in `setUp()` / `tearDown()`.
  - External API calls (Cohere `ClientV2.embed` and Groq `Groq().chat.completions.create`) are mocked so the suite runs deterministically offline without consuming API quota.

## 2. Actual Execution Results (Verified)
Executed in the project virtual environment (`Python 3.11.9`, `Django 5.2.20`):

1. **Django System Check**:
   - Command: `.\.venv\Scripts\python.exe backend\manage.py check`
   - Result: `System check identified no issues (0 silenced).`
2. **Automated Test Suite**:
   - Command: `.\.venv\Scripts\python.exe backend\manage.py test accounts documents rag chat --verbosity=2`
   - Result: **`Ran 23 tests in 10.089s — OK`** (0 failures, 0 errors, 0 skipped).

## 3. Test Case Matrix (All 23 Automated Cases)

| Module | Test Case Name | Scope / What Is Verified | Status |
| :--- | :--- | :--- | :--- |
| `accounts.tests` | `test_unauthenticated_pages_redirect_and_apis_return_401` | `/` and `/chat/` return `302` to `/accounts/login/`; `/api/*` endpoints return `401` JSON | **Passed** |
| `accounts.tests` | `test_register_login_and_logout_flow` | Account creation, auto-login, dashboard access, `POST` logout, re-login | **Passed** |
| `documents.tests` | `test_extract_txt_and_reject_empty_or_binary` | TXT whitespace cleaning; raises `DocumentExtractionError` on empty or binary content | **Passed** |
| `documents.tests` | `test_extract_pdf_preserves_page_numbers` | PyMuPDF extracts multi-page PDF text with accurate 1-based `page_number` and `page_count` | **Passed** |
| `documents.tests` | `test_extract_docx_paragraphs_and_tables` | `python-docx` extracts paragraphs and table cell text (`|`-delimited rows) | **Passed** |
| `documents.tests` | `test_chunking_with_overlap_and_page_metadata` | Token-bounded chunking, sequential `chunk_index`, overlapping words, page numbers | **Passed** |
| `documents.tests` | `test_oversized_paragraph_splits_cleanly` | Long single paragraph splits into multiple bounded chunks | **Passed** |
| `documents.tests` | `test_dashboard_loads_without_leaking_keys` | Dashboard renders `200 OK` and never exposes `COHERE_API_KEY` or `GROQ_API_KEY` | **Passed** |
| `documents.tests` | `test_upload_deduplicate_and_delete_cleans_vectors` | Real upload + extraction + chunking + ChromaDB upsert; SHA-256 duplicate skips re-embedding; delete cleans SQLite & ChromaDB | **Passed** |
| `documents.tests` | `test_cross_user_document_isolation` | User B cannot view, re-index, or delete User A's doc (`404`); identical file uploaded by User B gets separate doc ID and ChromaDB collection | **Passed** |
| `documents.tests` | `test_reject_unsupported_extension_and_empty_file` | `.exe` and 0-byte `.txt` rejected with `400 Bad Request` | **Passed** |
| `rag.tests` | `test_collection_isolated_for_cohere_and_supports_filter_reindex_delete` | `documind_cohere_*` naming, re-index replacement without duplicates, single/multi-doc `where` filters, deletion | **Passed** |
| `rag.tests` | `test_per_user_chroma_collections_never_mix` | Separate `user_id=1` and `user_id=2` collections keep identical-vector documents isolated | **Passed** |
| `rag.tests` | `test_missing_cohere_key_raises_config_error` | Missing `COHERE_API_KEY` raises `EmbeddingConfigurationError` | **Passed** |
| `rag.tests` | `test_cohere_document_and_query_embeddings_with_input_types` | Verifies batching, `embed-v4.0`, `output_dimension`, `input_type="search_document"`, and `input_type="search_query"` | **Passed** |
| `rag.tests` | `test_cohere_auth_rate_limit_and_timeout_errors` | Handles `UnauthorizedError`, `TooManyRequestsError` (with retry sleep), and `TimeoutError` | **Passed** |
| `rag.tests` | `test_prompt_injection_tags_are_escaped_in_context` | Escapes `</source>` and `</retrieved_context>` inside untrusted chunks | **Passed** |
| `rag.tests` | `test_groq_generation_success_and_error` | Mocked Groq chat completion success and safe `LLMAPIError` wrapping | **Passed** |
| `rag.tests` | `test_pipeline_requires_credentials` | Missing API keys raise `RAGConfigurationError` | **Passed** |
| `chat.tests` | `test_chat_page_renders_and_rejects_empty_question` | `/chat/` returns `200`; whitespace question rejected with `400` | **Passed** |
| `chat.tests` | `test_full_upload_filter_ask_and_reset_workflow` | Multi-file upload → `document_ids` filter respected → `sources` persisted → `/api/chat/reset/` clears user messages | **Passed** |
| `chat.tests` | `test_ask_without_api_keys_returns_clean_503` | Missing API keys return `503 Service Unavailable` JSON | **Passed** |
| `chat.tests` | `test_multi_user_rag_and_chat_history_isolation` | User B cannot filter to User A's doc ID (`400`), unfiltered RAG only returns User B's chunks, reset preserves User A's chat history | **Passed** |

## 4. Tested vs. Untested / Unverified Features
- **Verified with Real Local Components**: Django routing/auth/CSRF, SQLite migrations & ORM, PyMuPDF/python-docx/TXT extraction, token chunking, local ChromaDB persistence/filtering/deletion, and HTTP API validation.
- **Verified with Mocks in Automated Suite**: Cohere `embed-v4.0` requests and Groq chat completions. (Earlier live checks in prior turns hit `https://api.cohere.com/v2/embed` returning `200 OK` (`1024`-D) and `https://api.groq.com/openai/v1/chat/completions` returning `200 OK` with `openai/gpt-oss-20b`, while automated tests do not invoke live external APIs.)
- **Not Covered by Automated Tests**:
  - Client-side browser DOM/drag-and-drop/XHR interactions (`app.js` and `chat.js` were syntax-checked earlier via `node --check`, not executed in a headless browser test like Playwright/Selenium).
  - Concurrent multi-process load/stress testing or files near the `20 MB` upload boundary.
  - Password-protected PDFs and explicit-page-break DOCX fixtures were not tested with dedicated fixture files in `documents/tests.py` (though error/parsing paths exist in `extractor.py`).
