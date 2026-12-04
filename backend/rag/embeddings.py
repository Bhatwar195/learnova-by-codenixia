"""Google AI Studio Gemini embeddings client (gemini-embedding-001, 3072 dimensions)."""

from __future__ import annotations

import logging
import threading
from typing import Any

from backend.config import get_settings

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_client = None
_last_api_key: str = ""
_last_error: str = ""


class GeminiEmbeddingService:
    """Lazy-initialized Google GenAI client for gemini-embedding-001 embeddings."""

    def __init__(self) -> None:
        self._batch_size = 50

    def _get_client(self):
        global _client, _last_api_key, _last_error
        settings = get_settings()
        api_key = settings.GOOGLE_API_KEY
        if not api_key or api_key == "your_google_ai_studio_api_key":
            _last_error = "GOOGLE_API_KEY is not configured."
            raise RuntimeError(_last_error)

        if _client is not None and _last_api_key == api_key:
            return _client

        with _lock:
            if _client is not None and _last_api_key == api_key:
                return _client
            from google import genai

            _client = genai.Client(api_key=api_key)
            _last_api_key = api_key
            _last_error = ""
            return _client

    def _embed_batch(self, texts: list[str], task_type: str) -> list[list[float]]:
        global _last_error
        from google.genai import types

        settings = get_settings()
        client = self._get_client()

        try:
            response = client.models.embed_content(
                model=settings.GEMINI_EMBEDDING_MODEL,
                contents=texts,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=settings.EMBEDDING_DIMENSIONS,
                ),
            )
            vectors = [list(item.values) for item in (response.embeddings or [])]
            if len(vectors) != len(texts):
                raise RuntimeError(
                    f"Expected {len(texts)} embeddings from Gemini, got {len(vectors)}."
                )
            for vec in vectors:
                if len(vec) != settings.EMBEDDING_DIMENSIONS:
                    raise RuntimeError(
                        f"Expected {settings.EMBEDDING_DIMENSIONS}-dim embedding, got {len(vec)}."
                    )
            _last_error = ""
            return vectors
        except Exception as exc:
            _last_error = str(exc)[:300]
            logger.error("Gemini embedding request failed: %s", _last_error)
            raise

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        all_vectors: list[list[float]] = []
        for idx in range(0, len(texts), self._batch_size):
            batch = texts[idx : idx + self._batch_size]
            all_vectors.extend(self._embed_batch(batch, task_type="RETRIEVAL_DOCUMENT"))
        return all_vectors

    def embed_query(self, text: str) -> list[float]:
        vectors = self._embed_batch([text], task_type="RETRIEVAL_QUERY")
        return vectors[0]

    @staticmethod
    def status() -> dict[str, Any]:
        settings = get_settings()
        configured = bool(
            settings.GOOGLE_API_KEY
            and settings.GOOGLE_API_KEY != "your_google_ai_studio_api_key"
        )
        return {
            "provider": "google_ai_studio",
            "model": settings.GEMINI_EMBEDDING_MODEL,
            "dimensions": settings.EMBEDDING_DIMENSIONS,
            "configured": configured,
            "client_ready": _client is not None,
            "error": _last_error,
        }


embedding_service = GeminiEmbeddingService()
