"""Django settings for DocuMind RAG application."""
import os
from pathlib import Path
from dotenv import load_dotenv

# backend/ directory
BASE_DIR = Path(__file__).resolve().parent.parent
# Workspace root directory (contains backend/, frontend/, chroma_db/, media/)
PROJECT_ROOT = BASE_DIR.parent

# Load .env from project root without overwriting already-exported environment vars
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, min_val: int = 0, max_val: int = 100000) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        return default
    return max(min_val, min(max_val, value))


SECRET_KEY = (
    os.getenv("DJANGO_SECRET_KEY") or ""
).strip() or "documind-local-dev-secret-key-change-in-production"

DEBUG = _env_bool("DEBUG", default=True)

_raw_hosts = os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost")
ALLOWED_HOSTS = [h.strip() for h in _raw_hosts.split(",") if h.strip()]
if "testserver" not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append("testserver")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts.apps.AccountsConfig",
    "documents.apps.DocumentsConfig",
    "rag.apps.RagConfig",
    "chat.apps.ChatConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [PROJECT_ROOT / "frontend" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        "OPTIONS": {
            "timeout": 20,
        },
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [PROJECT_ROOT / "frontend" / "static"]

MEDIA_URL = "/media/"
MEDIA_ROOT = PROJECT_ROOT / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Security hardening & Authentication
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/accounts/login/"

# ---------------------------------------------------------------------------
# DocuMind RAG & Processing Configuration
# ---------------------------------------------------------------------------
COHERE_API_KEY = (os.getenv("COHERE_API_KEY") or "").strip()
COHERE_EMBEDDING_MODEL = (os.getenv("COHERE_EMBEDDING_MODEL") or "embed-v4.0").strip()
COHERE_EMBEDDING_DIMENSION = _env_int(
    "COHERE_EMBEDDING_DIMENSION", 1024, min_val=256, max_val=4096
)

GROQ_API_KEY = (os.getenv("GROQ_API_KEY") or "").strip()
GROQ_MODEL = (os.getenv("GROQ_MODEL") or "openai/gpt-oss-20b").strip()

_raw_chroma_dir = (os.getenv("CHROMA_PERSIST_DIRECTORY") or "./chroma_db").strip()
_chroma_path = Path(_raw_chroma_dir)
CHROMA_PERSIST_DIRECTORY = (
    str(_chroma_path.resolve())
    if _chroma_path.is_absolute()
    else str((PROJECT_ROOT / _chroma_path).resolve())
)
CHROMA_COLLECTION_NAME = (
    os.getenv("CHROMA_COLLECTION_NAME")
    or f"documind_cohere_{COHERE_EMBEDDING_DIMENSION}"
).strip()

MAX_UPLOAD_SIZE_MB = _env_int("MAX_UPLOAD_SIZE_MB", 20, min_val=1, max_val=200)
MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024
ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".docx", ".txt"}

DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_UPLOAD_SIZE_BYTES + 2 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

CHUNK_SIZE = _env_int("CHUNK_SIZE", 800, min_val=100, max_val=4000)
CHUNK_OVERLAP = min(
    _env_int("CHUNK_OVERLAP", 120, min_val=0, max_val=2000),
    CHUNK_SIZE - 1,
)
RETRIEVAL_TOP_K = _env_int("RETRIEVAL_TOP_K", 5, min_val=1, max_val=20)
EMBEDDING_BATCH_SIZE = _env_int("EMBEDDING_BATCH_SIZE", 32, min_val=1, max_val=128)
REQUEST_TIMEOUT_SECONDS = _env_int("REQUEST_TIMEOUT_SECONDS", 45, min_val=5, max_val=300)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "format": "[%(asctime)s] %(levelname)s %(name)s: %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO" if DEBUG else "WARNING",
    },
}
