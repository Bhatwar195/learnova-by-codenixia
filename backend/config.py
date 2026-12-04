"""Application configuration loaded from environment variables."""

import logging
import os
from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent


def load_env_files() -> list[str]:
    """Load backend/.env and root .env without overriding existing process env vars."""
    loaded: list[str] = []
    for candidate in (BACKEND_DIR / ".env", ROOT_DIR / ".env"):
        if candidate.is_file():
            load_dotenv(candidate, override=False)
            loaded.append(str(candidate))
    return loaded


LOADED_ENV_FILES: list[str] = load_env_files()


class Settings:
    """Centralized runtime settings for Learnova by Codenixia."""

    def __init__(self) -> None:
        load_env_files()

        self.APP_NAME: str = "Learnova — BY CODENIXIA"
        self.TAGLINE: str = "Learn Smarter. Grow Faster."
        self.APP_ENV: str = os.getenv("APP_ENV", "development").strip().lower()
        self.SECRET_KEY: str = (
            os.getenv("SECRET_KEY", "").strip()
            or "dev-only-insecure-change-in-production-32chars"
        )
        self.JWT_ALGORITHM: str = "HS256"
        self.ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
            os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "480")
        )

        # MongoDB Atlas & Vector Search
        self.MONGODB_URI: str = os.getenv("MONGODB_URI", "").strip()
        self.MONGODB_DATABASE: str = (
            os.getenv("MONGODB_DATABASE", "learnova").strip() or "learnova"
        )
        self.MONGODB_VECTOR_COLLECTION: str = (
            os.getenv("MONGODB_VECTOR_COLLECTION", "knowledge_chunks").strip()
            or "knowledge_chunks"
        )
        self.MONGODB_VECTOR_INDEX: str = (
            os.getenv("MONGODB_VECTOR_INDEX", "knowledge_vector_index").strip()
            or "knowledge_vector_index"
        )

        # Groq LLM
        self.GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "").strip()
        self.GROQ_MODEL: str = (
            os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
            or "llama-3.3-70b-versatile"
        )

        # Google AI Studio Gemini Embeddings
        self.GOOGLE_API_KEY: str = (
            os.getenv("GOOGLE_API_KEY", "").strip()
            or os.getenv("GEMINI_API_KEY", "").strip()
        )
        self.GEMINI_EMBEDDING_MODEL: str = (
            os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001").strip()
            or "gemini-embedding-001"
        )
        self.EMBEDDING_DIMENSIONS: int = int(os.getenv("EMBEDDING_DIMENSIONS", "3072"))

        # Brevo Transactional Email
        self.BREVO_API_KEY: str = os.getenv("BREVO_API_KEY", "").strip()
        self.BREVO_SENDER_EMAIL: str = (
            os.getenv("BREVO_SENDER_EMAIL", "").strip()
            or os.getenv("SENDER_EMAIL", "").strip()
        )
        self.SENDER_NAME: str = (
            os.getenv("SENDER_NAME", "Learnova by Codenixia").strip()
            or "Learnova by Codenixia"
        )
        self.ADMIN_NOTIFICATION_EMAIL: str = (
            os.getenv("ADMIN_NOTIFICATION_EMAIL", "").strip()
            or os.getenv("ADMIN_EMAIL", "").strip()
            or self.BREVO_SENDER_EMAIL
        )

        # Admin bootstrap (used during initial setup/dev when no admin exists)
        self.ADMIN_EMAIL: str = os.getenv("ADMIN_EMAIL", "admin@codenixia.demo").strip().lower()
        self.ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "").strip()

        # CORS & Paths
        self.FRONTEND_ORIGIN: str = os.getenv("FRONTEND_ORIGIN", "http://127.0.0.1:8000").strip()
        self.KNOWLEDGE_BASE_DIR: Path = ROOT_DIR / "knowledge_base"
        self.LOCAL_DATA_DIR: Path = ROOT_DIR / "local_data"

        # RAG & Cost-Control Limits
        self.MAX_CHAT_INPUT_CHARS: int = 500
        self.MAX_CHAT_HISTORY_TURNS: int = 6
        self.MAX_CHAT_OUTPUT_TOKENS: int = 450
        self.RAG_TOP_K: int = 4
        self.DEDUP_WINDOW_HOURS: int = 24


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
