from __future__ import annotations

import logging
from types import SimpleNamespace

import certifi
import pymongo.errors
import pytest

from backend import config as cfg_mod
from backend.database.mongodb import DatabaseManager, LocalJsonDatabase


def test_tls_mongodb_uses_certifi_ca_bundle(monkeypatch, tmp_path):
    uri = "mongodb://dbuser:secret@localhost:27017/?tls=true"
    settings = SimpleNamespace(
        MONGODB_URI=uri,
        MONGODB_DATABASE="learnova",
        APP_ENV="development",
        LOCAL_DATA_DIR=tmp_path,
    )
    client_options = {}

    class FakeClient:
        admin = SimpleNamespace(command=lambda command: None)

        def __init__(self, connection_uri, **options):
            assert connection_uri == uri
            client_options.update(options)

        def __getitem__(self, name):
            return name

    monkeypatch.setattr("backend.database.mongodb.get_settings", lambda: settings)
    monkeypatch.setattr("pymongo.MongoClient", FakeClient)

    manager = DatabaseManager()
    assert manager.connect() == "learnova"
    assert manager.storage_mode == "mongodb_atlas"
    assert client_options["tlsCAFile"] == certifi.where()
    assert "tlsAllowInvalidCertificates" not in client_options


def test_mongodb_connection_errors_are_logged_without_credentials(monkeypatch, tmp_path, caplog):
    uri = "mongodb://dbuser:secret@localhost:27017/?tls=true"
    settings = SimpleNamespace(
        MONGODB_URI=uri,
        MONGODB_DATABASE="learnova",
        APP_ENV="production",
        LOCAL_DATA_DIR=tmp_path,
    )

    class FakeAdmin:
        def command(self, command):
            raise pymongo.errors.ServerSelectionTimeoutError(
                f"SSL handshake failed for {uri}"
            )

    class FakeClient:
        admin = FakeAdmin()

        def __init__(self, connection_uri, **options):
            pass

    monkeypatch.setattr("backend.database.mongodb.get_settings", lambda: settings)
    monkeypatch.setattr("pymongo.MongoClient", FakeClient)

    with caplog.at_level(logging.ERROR, logger="backend.database.mongodb"):
        with pytest.raises(RuntimeError) as error:
            DatabaseManager().connect()

    logged = caplog.text + str(error.value)
    assert "TLS handshake or certificate validation failed" in logged
    assert "[redacted MongoDB URI]" in logged
    assert "dbuser" not in logged
    assert "secret" not in logged


def test_configured_mongodb_failure_in_development_does_not_fallback_silently(monkeypatch, tmp_path, caplog):
    uri = "mongodb://dbuser:secret@cluster.example.mongodb.net/?tls=true"
    settings = SimpleNamespace(
        MONGODB_URI=uri,
        MONGODB_DATABASE="learnova",
        APP_ENV="development",
        LOCAL_DATA_DIR=tmp_path,
    )

    class FakeAdmin:
        def command(self, command):
            raise pymongo.errors.ServerSelectionTimeoutError(
                "[SSL: TLSV1_ALERT_INTERNAL_ERROR] tlsv1 alert internal error"
            )

    class FakeClient:
        admin = FakeAdmin()

        def __init__(self, connection_uri, **options):
            pass

    monkeypatch.setattr("backend.database.mongodb.get_settings", lambda: settings)
    monkeypatch.setattr("pymongo.MongoClient", FakeClient)

    manager = DatabaseManager()
    with caplog.at_level(logging.ERROR, logger="backend.database.mongodb"):
        with pytest.raises(RuntimeError) as exc_info:
            manager.connect()

    assert manager.storage_mode != "local_fallback"
    assert "MongoDB Atlas Network Access" in str(exc_info.value)
    assert "dbuser" not in caplog.text
    assert "secret" not in caplog.text


def test_unconfigured_mongodb_uses_intentional_local_fallback(monkeypatch, tmp_path, caplog):
    settings = SimpleNamespace(
        MONGODB_URI="",
        MONGODB_DATABASE="learnova",
        APP_ENV="development",
        LOCAL_DATA_DIR=tmp_path,
    )
    monkeypatch.setattr("backend.database.mongodb.get_settings", lambda: settings)

    manager = DatabaseManager()
    with caplog.at_level(logging.WARNING, logger="backend.database.mongodb"):
        db = manager.connect()

    assert isinstance(db, LocalJsonDatabase)
    assert manager.storage_mode == "local_fallback"
    assert "Database backend active: local_fallback" in caplog.text


def test_load_env_files_supports_backend_dotenv(monkeypatch, tmp_path):
    backend_dir = tmp_path / "backend"
    backend_dir.mkdir()
    (backend_dir / ".env").write_text("LEARNOVA_TEST_VAR=from_backend_env\n", encoding="utf-8")
    (tmp_path / ".env").write_text("LEARNOVA_TEST_VAR=from_root_env\n", encoding="utf-8")

    monkeypatch.delenv("LEARNOVA_TEST_VAR", raising=False)
    monkeypatch.setattr(cfg_mod, "BACKEND_DIR", backend_dir)
    monkeypatch.setattr(cfg_mod, "ROOT_DIR", tmp_path)

    loaded = cfg_mod.load_env_files()
    assert str(backend_dir / ".env") in loaded
    assert str(tmp_path / ".env") in loaded
    assert cfg_mod.os.getenv("LEARNOVA_TEST_VAR") == "from_backend_env"
