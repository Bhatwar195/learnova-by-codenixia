"""Shared pytest fixtures isolating database and external API calls."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.database.indexes import ensure_indexes_and_seed
from backend.database.mongodb import LocalJsonDatabase, db_manager
from backend.main import app


@pytest.fixture()
def isolated_app(tmp_path, monkeypatch):
    """Provide a TestClient backed by an isolated temporary database per test."""
    test_db = LocalJsonDatabase(tmp_path / "test_learnova_db.json")
    db_manager.reset_for_tests(test_db, mode="test_local")

    # Configure test-safe settings cache if needed
    monkeypatch.setenv("ADMIN_EMAIL", "admin@codenixia.demo")
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminPass123!")

    from backend.config import get_settings

    get_settings.cache_clear()
    settings = get_settings()
    settings.ADMIN_EMAIL = "admin@codenixia.demo"
    settings.ADMIN_PASSWORD = "AdminPass123!"
    settings.BREVO_API_KEY = "test-brevo-key"
    settings.BREVO_SENDER_EMAIL = "noreply@codenixia.demo"
    settings.ADMIN_NOTIFICATION_EMAIL = "admissions@codenixia.demo"
    settings.GROQ_API_KEY = "test-groq-key"
    settings.GOOGLE_API_KEY = "test-google-key"

    ensure_indexes_and_seed()

    with TestClient(app) as client:
        yield client, test_db

    get_settings.cache_clear()
