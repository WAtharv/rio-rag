# Visual Documentation & Architecture Diagrams — DocuMind

All diagrams below accurately reflect the implemented codebase in `backend/` and `frontend/`.

## 1. System Architecture Diagram

```mermaid
flowchart LR
    User["Authenticated User Browser"] -->|"HTTP / Fetch / XHR + CSRF"| Django["Django 5.2 Backend"]
    Django --> Auth["accounts (Session Auth & Decorators)"]
    Django --> Docs["documents (Upload, Library, Deletion)"]
    Django --> Chat["chat (Session & Message APIs)"]

    Docs --> Ext["extractor.py (PyMuPDF / python-docx / TXT)"]
    Ext --> Chk["chunker.py (tiktoken 800 / 120)"]
    Chk --> Emb["embeddings.py (Cohere embed-v4.0)"]
    Emb -->|"search_document"| CohereAPI["Cohere API"]
    Docs --> Vec["vector_store.py"]
    Vec --> Chroma[("ChromaDB (chroma_db/)")]
    Docs --> Media["media/documents/<user_id>/"]
    Docs --> SQLite[("SQLite (backend/db.sqlite3)")]
    Chat --> SQLite

    Chat --> Pipe["rag/pipeline.py"]
    Pipe --> Ret["rag/retriever.py"] --> Emb
    Emb -->|"search_query"| CohereAPI
    Ret --> Vec
    Pipe --> Gen["rag/generator.py"] --> GroqAPI["Groq API (openai/gpt-oss-20b)"]
```

## 2. Use Case Diagram

```mermaid
flowchart LR
    Guest(["Unauthenticated Visitor"])
    AuthUser(["Authenticated User"])

    subgraph DocuMind["DocuMind Application"]
        UC_Reg(["Register Account"])
        UC_Login(["Sign In"])
        UC_Logout(["Sign Out"])
        UC_Up(["Upload PDF / DOCX / TXT"])
        UC_View(["View Library & Stats"])
        UC_Reidx(["Re-index Document"])
        UC_Del(["Delete Document & Vectors"])
        UC_Scope(["Filter Document Scope"])
        UC_Ask(["Ask Question & View Citations"])
        UC_Reset(["Reset Chat History"])
    end

    Guest --> UC_Reg
    Guest --> UC_Login

    AuthUser --> UC_Logout
    AuthUser --> UC_Up
    AuthUser --> UC_View
    AuthUser --> UC_Reidx
    AuthUser --> UC_Del
    AuthUser --> UC_Scope
    AuthUser --> UC_Ask
    AuthUser --> UC_Reset
```

## 3. Data Flow Diagram — DFD Level 0 (Context Diagram)

```mermaid
flowchart LR
    User(["User"]) -->|"Credentials, Files, Questions, Scope"| System["DocuMind RAG System"]
    System -->|"Dashboard, Status, Answers + Citations"| User

    System -->|"Chunk Texts / Query"| Cohere(["Cohere Embeddings API"])
    Cohere -->|"1024-D Float Vectors"| System

    System -->|"System Prompt + Context + Question"| Groq(["Groq LLM API"])
    Groq -->|"Grounded Answer"| System
```

## 4. Data Flow Diagram — DFD Level 1

```mermaid
flowchart TD
    User(["User"]) -->|"1. Login / Register"| P1["1.0 Authenticate User"]
    P1 <-->|"auth_user / django_session"| D1[("SQLite")]

    User -->|"2. Upload File"| P2["2.0 Validate & Extract Text"]
    P2 -->|"Raw File"| D2[("Media Disk")]
    P2 -->|"Metadata"| D1
    P2 -->|"Cleaned Segments"| P3["3.0 Chunk & Embed"]
    P3 <-->|"search_document / 1024-D vectors"| Cohere(["Cohere API"])
    P3 -->|"Chunks + Embeddings"| D3[("ChromaDB (User Collection)")]

    User -->|"3. Question + Doc Filter"| P4["4.0 Retrieve Context"]
    P4 <-->|"search_query / 1024-D vector"| Cohere
    P4 <-->|"Filtered Top-K Chunks"| D3
    P4 -->|"Check Ownership"| D1

    P4 -->|"Top-K Chunks + History"| P5["5.0 Generate Grounded Answer"]
    P5 <-->|"Chat Completion"| Groq(["Groq API"])
    P5 -->|"Persist Turns & Citations"| D1
    P5 -->|"Answer + Sources"| User
```

## 5. Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    AUTH_USER ||--o{ DOCUMENTS_DOCUMENT : owns
    AUTH_USER ||--o{ CHAT_CHATSESSION : owns
    CHAT_CHATSESSION ||--o{ CHAT_CHATMESSAGE : contains

    AUTH_USER {
        int id PK
        string username
        string email
        string password
    }
    DOCUMENTS_DOCUMENT {
        uuid id PK
        int owner_id FK
        string original_filename
        string file_type
        bigint file_size
        string file_hash
        string status
        int page_count
        int chunk_count
        string embedding_model
    }
    CHAT_CHATSESSION {
        uuid id PK
        int owner_id FK
        string title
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
    }
```

## 6. Activity Diagram (Document Ingestion & Query Lifecycle)

```mermaid
flowchart TD
    Start([Start]) --> Login[User Authenticates]
    Login --> Action{Choose Action}

    Action -->|Upload| Valid{Valid Ext & Size?}
    Valid -- No --> Err400[Return Validation Error]
    Valid -- Yes --> Hash{Same User SHA-256 Already Indexed?}
    Hash -- Yes --> Skip[Return Skipped Duplicate Notice]
    Hash -- No --> Extract[Extract Text & Page Numbers]
    Extract --> Chunk[Split into 800-Token Overlapping Chunks]
    Chunk --> Embed[Call Cohere embed-v4.0]
    Embed --> Upsert[Upsert into User ChromaDB Collection]
    Upsert --> Indexed[Mark Document INDEXED]

    Action -->|Ask Question| QValid{Non-Empty & User Has Indexed Docs?}
    QValid -- No --> QErr[Return 400 Error]
    QValid -- Yes --> QEmb[Embed Query via Cohere search_query]
    QEmb --> Retrieve[Query User Collection Top-5]
    Retrieve --> Hits{Chunks Found?}
    Hits -- No --> EmptyAns[Return Grounded Empty-Result Message]
    Hits -- Yes --> CallGroq[Generate Answer via Groq]
    CallGroq --> SaveTurn[Save User + Assistant Turns in SQLite]
    SaveTurn --> Done([Display Answer & Citations])
```

## 7. Sequence Diagram (RAG Query Execution)

```mermaid
sequenceDiagram
    actor U as Authenticated User
    participant JS as chat.js (Browser)
    participant CV as chat/views.py
    participant DB as SQLite
    participant P as rag/pipeline.py
    participant CO as Cohere API
    participant VDB as ChromaDB
    participant GQ as Groq API

    U->>JS: Enter question & click Send
    JS->>CV: POST /api/chat/ask/ (JSON + X-CSRFToken)
    CV->>DB: Verify document_ids belong to request.user & are INDEXED
    CV->>DB: Load ChatSession & last 6 ChatMessages
    CV->>P: answer_question(question, document_ids, chat_history, user_id)
    P->>CO: ClientV2.embed(model="embed-v4.0", input_type="search_query", output_dimension=1024)
    CO-->>P: 1024-D query vector
    P->>VDB: query(collection="documind_cohere_1024_u_<id>", where={user_id, document_ids}, n_results=5)
    VDB-->>P: Top-K RetrievedChunks
    P->>GQ: chat.completions.create(model, system_prompt, history, escaped <retrieved_context>)
    GQ-->>P: Answer text with [Source N]
    P-->>CV: RAGResult(answer, sources, model_used)
    CV->>DB: Atomic insert User & Assistant ChatMessages
    CV-->>JS: 200 OK JSON (session, user_message, assistant_message)
    JS-->>U: Render answer & source citation cards
```

## 8. Deployment Architecture (Local Development Setup)

```mermaid
flowchart TB
    subgraph Host["Local Windows Host (Python 3.11.9 .venv)"]
        Browser["Web Browser (http://127.0.0.1:8000)"] -->|"HTTP"| DjangoSrv["Django Development Server (manage.py runserver)"]
        DjangoSrv --> Static["Static & Templates (frontend/)"]
        DjangoSrv --> MediaFS["Media Storage (media/documents/<user_id>/)"]
        DjangoSrv --> SQLiteDB[("SQLite (backend/db.sqlite3)")]
        DjangoSrv --> ChromaFS[("ChromaDB (chroma_db/)")]
    end

    DjangoSrv -->|"HTTPS (cohere ClientV2)"| CohereCloud["Cohere Cloud API"]
    DjangoSrv -->|"HTTPS (groq SDK)"| GroqCloud["Groq Cloud API"]
```
