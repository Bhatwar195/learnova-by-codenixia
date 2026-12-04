"""FastAPI application entry point for Learnova — BY CODENIXIA."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import LOADED_ENV_FILES, ROOT_DIR, get_settings
from backend.database.indexes import ensure_indexes_and_seed
from backend.database.mongodb import db_manager
from backend.rag.embeddings import embedding_service
from backend.routes.admin import router as admin_router
from backend.routes.auth import router as auth_router
from backend.routes.chatbot import router as chatbot_router
from backend.routes.courses import router as courses_router
from backend.routes.enrollment import router as enrollment_router
from backend.routes.leads import router as leads_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

FRONTEND_DIR = ROOT_DIR / "frontend"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    ensure_indexes_and_seed()
    logger.info(
        "Learnova startup complete | env=%s | database_backend=%s | mongodb_uri_configured=%s | env_files=%s",
        settings.APP_ENV,
        db_manager.storage_mode,
        bool(settings.MONGODB_URI),
        LOADED_ENV_FILES or ["process_env_only"],
    )
    yield
    db_manager.close()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.APP_NAME,
        description="Learnova — AI-Powered Learning Platform (Learn Smarter. Grow Faster.)",
        version="1.0.0",
        lifespan=lifespan,
    )

    allowed_origins = {
        settings.FRONTEND_ORIGIN,
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://127.0.0.1:5500",
        "http://localhost:5500",
    }
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o for o in allowed_origins if o],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health", tags=["Health"])
    def health_check() -> dict[str, Any]:
        db_ok = db_manager.ping()
        return {
            "status": "ok" if db_ok else "degraded",
            "brand": settings.APP_NAME,
            "tagline": settings.TAGLINE,
            "storage_mode": db_manager.storage_mode,
            "vector_collection": settings.MONGODB_VECTOR_COLLECTION,
            "vector_index": settings.MONGODB_VECTOR_INDEX,
            "groq_configured": bool(settings.GROQ_API_KEY and settings.GROQ_API_KEY != "your_groq_api_key"),
            "brevo_configured": bool(settings.BREVO_API_KEY and settings.BREVO_SENDER_EMAIL),
            "embedding_model": settings.GEMINI_EMBEDDING_MODEL,
            "embedding_dimensions": settings.EMBEDDING_DIMENSIONS,
            "embedding_status": embedding_service.status(),
        }

    app.include_router(courses_router)
    app.include_router(chatbot_router)
    app.include_router(leads_router)
    app.include_router(auth_router)
    app.include_router(enrollment_router)
    app.include_router(admin_router)

    # Serve frontend assets and pages cleanly when deployed as one FastAPI service
    if FRONTEND_DIR.exists():
        for folder in ("css", "js", "components", "assets"):
            sub = FRONTEND_DIR / folder
            if sub.exists():
                app.mount(f"/{folder}", StaticFiles(directory=str(sub)), name=f"static-{folder}")

        @app.get("/", include_in_schema=False)
        def serve_home():
            return FileResponse(FRONTEND_DIR / "index.html")

        @app.get("/{page_name}.html", include_in_schema=False)
        def serve_html_page(page_name: str):
            target = (FRONTEND_DIR / f"{page_name}.html").resolve()
            if target.is_file() and target.parent == FRONTEND_DIR.resolve():
                return FileResponse(target)
            return FileResponse(FRONTEND_DIR / "index.html")

    return app


app = create_app()
