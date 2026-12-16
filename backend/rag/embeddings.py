"""Cohere embedding client with batching, dimension control, and error handling."""
import logging
import time

import cohere
from cohere.errors import (
    BadRequestError,
    ForbiddenError,
    GatewayTimeoutError,
    InvalidTokenError,
    ServiceUnavailableError,
    TooManyRequestsError,
    UnauthorizedError,
    UnprocessableEntityError,
)
from django.conf import settings

logger = logging.getLogger(__name__)


class EmbeddingConfigurationError(Exception):
    """Raised when Cohere API credentials are missing."""


class EmbeddingAPIError(Exception):
    """Raised when Cohere embedding generation fails due to API or network errors."""


def _get_cohere_client() -> cohere.ClientV2:
    api_key = (settings.COHERE_API_KEY or "").strip()
    if not api_key:
        raise EmbeddingConfigurationError(
            "COHERE_API_KEY is not configured. Add it to your .env file to index documents and run queries."
        )
    timeout_sec = max(5.0, float(settings.REQUEST_TIMEOUT_SECONDS))
    return cohere.ClientV2(api_key=api_key, timeout=timeout_sec)


def _classify_cohere_error(exc: Exception) -> str:
    if isinstance(exc, (UnauthorizedError, InvalidTokenError, ForbiddenError)):
        return "Cohere API authentication failed. Please verify your COHERE_API_KEY in .env."
    if isinstance(exc, TooManyRequestsError):
        return "Cohere API rate limit reached. Please wait a moment and try again."
    if isinstance(exc, GatewayTimeoutError):
        return "Timed out waiting for the Cohere Embeddings API. Please try again."
    if isinstance(exc, ServiceUnavailableError):
        return "Cohere Embeddings API is temporarily unavailable. Please try again shortly."
    if isinstance(exc, (BadRequestError, UnprocessableEntityError)):
        return (
            "Cohere rejected the embedding request. Check COHERE_EMBEDDING_MODEL "
            "and COHERE_EMBEDDING_DIMENSION in .env."
        )

    status_code = getattr(exc, "status_code", None)
    msg = str(exc).lower()
    if status_code in (401, 403) or "unauthorized" in msg or "invalid api key" in msg or "invalid token" in msg:
        return "Cohere API authentication failed. Please verify your COHERE_API_KEY in .env."
    if status_code == 429 or "rate limit" in msg or "too many requests" in msg:
        return "Cohere API rate limit reached. Please wait a moment and try again."
    if "timeout" in msg or "timed out" in msg:
        return "Timed out waiting for the Cohere Embeddings API. Please try again."
    if "connect" in msg or "network" in msg or "dns" in msg or "getaddrinfo" in msg:
        return "Could not connect to the Cohere Embeddings API. Check your internet connection."
    return "Failed to generate embeddings with Cohere. Check your API configuration and try again."


def _extract_float_vectors(response) -> list[list[float]]:
    embeddings_obj = getattr(response, "embeddings", None)
    if embeddings_obj is None:
        return []
    vectors = getattr(embeddings_obj, "float_", None)
    if vectors is None:
        vectors = getattr(embeddings_obj, "float", None)
    if vectors is None:
        return []
    return [list(vec) for vec in vectors]


def embed_texts(
    texts: list[str],
    model: str | None = None,
    batch_size: int | None = None,
    input_type: str = "search_document",
    output_dimension: int | None = None,
) -> list[list[float]]:
    """Generate embeddings for a list of strings using Cohere's embedding API."""
    if not texts:
        return []

    client = _get_cohere_client()
    embed_model = (model or settings.COHERE_EMBEDDING_MODEL or "embed-v4.0").strip()
    embed_dim = int(output_dimension or settings.COHERE_EMBEDDING_DIMENSION or 1024)
    # Cohere Embed API accepts up to 96 texts per request
    effective_batch = max(1, min(96, int(batch_size or settings.EMBEDDING_BATCH_SIZE)))

    all_embeddings: list[list[float]] = []

    for start in range(0, len(texts), effective_batch):
        batch = texts[start : start + effective_batch]
        last_exc: Exception | None = None

        for attempt in range(2):
            try:
                response = client.embed(
                    model=embed_model,
                    input_type=input_type,
                    texts=batch,
                    output_dimension=embed_dim,
                    embedding_types=["float"],
                )
                batch_vectors = _extract_float_vectors(response)
                if len(batch_vectors) != len(batch):
                    raise EmbeddingAPIError(
                        "Cohere API returned an unexpected number of embeddings."
                    )
                for vec in batch_vectors:
                    if len(vec) != embed_dim:
                        raise EmbeddingAPIError(
                            f"Cohere returned {len(vec)}-dimensional vectors, expected {embed_dim}."
                        )
                all_embeddings.extend(batch_vectors)
                last_exc = None
                break
            except (EmbeddingConfigurationError, EmbeddingAPIError):
                raise
            except TooManyRequestsError as exc:
                last_exc = exc
                if attempt == 0:
                    time.sleep(1.5)
                    continue
                break
            except Exception as exc:
                last_exc = exc
                status_code = getattr(exc, "status_code", None)
                if status_code == 429 and attempt == 0:
                    time.sleep(1.5)
                    continue
                break

        if last_exc is not None:
            logger.warning("Cohere embedding request failed: %s", type(last_exc).__name__)
            raise EmbeddingAPIError(_classify_cohere_error(last_exc)) from last_exc

    return all_embeddings


def embed_query(
    question: str,
    model: str | None = None,
    output_dimension: int | None = None,
) -> list[float]:
    """Generate a single query embedding vector using Cohere input_type='search_query'."""
    cleaned = (question or "").strip()
    if not cleaned:
        raise ValueError("Cannot embed an empty question.")
    vectors = embed_texts(
        [cleaned],
        model=model,
        batch_size=1,
        input_type="search_query",
        output_dimension=output_dimension,
    )
    return vectors[0]
