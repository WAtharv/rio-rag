# Database Design — DocuMind

DocuMind uses a **hybrid persistence design**:
1. **SQLite (`backend/db.sqlite3`)** stores relational metadata (users, sessions, document metadata/status, chat sessions, and chat messages). Raw document text is explicitly excluded from SQLite.
2. **ChromaDB (`chroma_db/`)** stores high-dimensional dense vector embeddings, chunk text, and chunk-level metadata inside per-user cosine-similarity HNSW collections.

---

## 1. Relational Schema (SQLite via Django ORM)

### 1.1 `auth_user` (Django Built-in `User` Model)
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PK`, Auto-increment | Unique user identifier |
| `username` | `VARCHAR(150)` | `UNIQUE`, `NOT NULL` | Login username |
| `password` | `VARCHAR(128)` | `NOT NULL` | Salted PBKDF2 password hash |
| `email` | `VARCHAR(254)` | `NOT NULL` | Optional user email |
| `first_name` | `VARCHAR(150)` | `NOT NULL` | Optional first name |
| `last_name` | `VARCHAR(150)` | `NOT NULL` | Optional last name |
| `is_superuser` | `BOOLEAN` | `NOT NULL` | Admin superuser flag |
| `is_staff` | `BOOLEAN` | `NOT NULL` | Admin site access flag |
| `is_active` | `BOOLEAN` | `NOT NULL` | Active account flag |
| `date_joined` | `DATETIME` | `NOT NULL` | Account creation timestamp |
| `last_login` | `DATETIME` | `NULL` | Most recent login timestamp |

*(Additional Django system tables present in `db.sqlite3`: `auth_group`, `auth_group_permissions`, `auth_permission`, `auth_user_groups`, `auth_user_user_permissions`, `django_admin_log`, `django_content_type`, `django_migrations`, `django_session`.)*

### 1.2 `documents_document` (`documents.models.Document`)
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `CHAR(32)` (`UUIDField`) | `PK` | Stable UUID4 document identifier |
| `owner_id` | `INTEGER` | `FK -> auth_user.id` (`CASCADE`), `NULL`, `INDEX` | Owning user (`nullable` for backward-compatible migration) |
| `original_filename` | `VARCHAR(255)` | `NOT NULL` | Sanitized uploaded filename |
| `file` | `VARCHAR(100)` | `NOT NULL` | Relative path under `media/documents/<owner_id>/<uuid><ext>` |
| `file_type` | `VARCHAR(10)` | `NOT NULL` | File extension without dot (`pdf`, `docx`, `txt`) |
| `file_size` | `BIGINT UNSIGNED` | `NOT NULL`, default `0` | File size in bytes |
| `file_hash` | `VARCHAR(64)` | `NOT NULL`, `INDEX` | SHA-256 hex digest for per-user deduplication |
| `status` | `VARCHAR(20)` | `NOT NULL`, `INDEX`, default `'pending'` | `pending`, `processing`, `indexed`, or `failed` |
| `page_count` | `INTEGER UNSIGNED` | `NULL` | Extracted page count (for PDFs / paginated DOCX) |
| `chunk_count` | `INTEGER UNSIGNED` | `NOT NULL`, default `0` | Number of chunks stored in ChromaDB |
| `embedding_model` | `VARCHAR(100)` | `NOT NULL`, default `''` | Model name used during indexing (e.g., `embed-v4.0`) |
| `chunk_size_used` | `INTEGER UNSIGNED` | `NULL` | Configured `CHUNK_SIZE` at indexing time |
| `chunk_overlap_used` | `INTEGER UNSIGNED` | `NULL` | Configured `CHUNK_OVERLAP` at indexing time |
| `error_message` | `TEXT` | `NOT NULL`, default `''` | User-safe error description if status is `failed` |
| `created_at` | `DATETIME` | `NOT NULL` | Upload timestamp (`auto_now_add`) |
| `updated_at` | `DATETIME` | `NOT NULL` | Last update timestamp (`auto_now`) |
| `indexed_at` | `DATETIME` | `NULL` | Timestamp of successful vector indexing |

### 1.3 `chat_chatsession` (`chat.models.ChatSession`)
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `CHAR(32)` (`UUIDField`) | `PK` | Unique session UUID4 |
| `owner_id` | `INTEGER` | `FK -> auth_user.id` (`CASCADE`), `NULL`, `INDEX` | Owning user |
| `title` | `VARCHAR(200)` | `NOT NULL`, default `'New Conversation'` | Session title (auto-set from first question) |
| `created_at` | `DATETIME` | `NOT NULL` | Creation timestamp |
| `updated_at` | `DATETIME` | `NOT NULL` | Last activity timestamp |

### 1.4 `chat_chatmessage` (`chat.models.ChatMessage`)
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `CHAR(32)` (`UUIDField`) | `PK` | Unique message UUID4 |
| `session_id` | `CHAR(32)` (`UUIDField`) | `FK -> chat_chatsession.id` (`CASCADE`), `NOT NULL`, `INDEX` | Parent conversation session |
| `role` | `VARCHAR(20)` | `NOT NULL` | `'user'` or `'assistant'` |
| `content` | `TEXT` | `NOT NULL` | Question or generated answer text |
| `sources` | `JSON` | `NOT NULL`, default `[]` | Array of retrieved source citation dicts |
| `selected_document_ids` | `JSON` | `NOT NULL`, default `[]` | Document UUID filter applied to this turn |
| `model_used` | `VARCHAR(100)` | `NOT NULL`, default `''` | Groq model identifier used for assistant replies |
| `created_at` | `DATETIME` | `NOT NULL` | Message creation timestamp |

---

## 2. Vector Database Design (ChromaDB)

- **Persistence Path**: Configured via `CHROMA_PERSIST_DIRECTORY` (default `./chroma_db`).
- **Collection Naming Convention**: `documind_cohere_<dimension>_u_<user_id>` (e.g., `documind_cohere_1024_u_1`). Inspection of `chroma_db/` confirms existing collections `documind_cohere_1024_u_1` (31 vectors) and pre-auth legacy `documind_cohere_1024` (29 vectors), both configured with `{"hnsw:space": "cosine"}`.
- **Record Structure per Vector Entry**:
  - `id`: Deterministic string `<document_id>:chunk:<chunk_index>`
  - `embedding`: `1024`-dimensional float vector (`embed-v4.0`)
  - `document`: Chunk text content
  - `metadata`:
    - `document_id` (`str`): UUID of the parent `Document`
    - `user_id` (`str`): Stringified `owner_id`
    - `filename` (`str`): Original filename for citation display
    - `chunk_index` (`int`): Zero-based sequential chunk index
    - `page_number` (`int`): Starting page (`0` if page info unavailable)
    - `page_end` (`int`): Ending page (`0` if page info unavailable)
    - `token_count` (`int`): Token count of the chunk
    - `embedding_model` (`str`): Model name (`embed-v4.0`)
    - `embedding_dimension` (`int`): Vector dimension (`1024`)

---

## 3. Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    AUTH_USER ||--o{ DOCUMENTS_DOCUMENT : owns
    AUTH_USER ||--o{ CHAT_CHATSESSION : owns
    CHAT_CHATSESSION ||--o{ CHAT_CHATMESSAGE : contains
    DOCUMENTS_DOCUMENT ||..o{ CHROMA_VECTOR_CHUNK : "indexed as (<doc_id>:chunk:<idx>)"

    AUTH_USER {
        int id PK
        string username UK
        string password
        string email
        datetime date_joined
    }

    DOCUMENTS_DOCUMENT {
        uuid id PK
        int owner_id FK
        string original_filename
        string file
        string file_type
        bigint file_size
        string file_hash
        string status
        int page_count
        int chunk_count
        string embedding_model
        int chunk_size_used
        int chunk_overlap_used
        text error_message
        datetime created_at
        datetime indexed_at
    }

    CHAT_CHATSESSION {
        uuid id PK
        int owner_id FK
        string title
        datetime created_at
        datetime updated_at
    }

    CHAT_CHATMESSAGE {
        uuid id PK
        uuid session_id FK
        string role
        text content
        json sources
        json selected_document_ids
        string model_used
        datetime created_at
    }

    CHROMA_VECTOR_CHUNK {
        string id PK
        string document_id
        string user_id
        string filename
        int chunk_index
        int page_number
        int page_end
        int token_count
        string embedding_model
        int embedding_dimension
        float_array embedding
        text document
    }
```
