"""MongoDB Atlas connection manager with a local JSON fallback for dev/tests."""

from __future__ import annotations

import copy
import json
import logging
import re
import socket
import ssl
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config import get_settings

logger = logging.getLogger(__name__)

_MONGODB_URI_PATTERN = re.compile(r"mongodb(?:\+srv)?://[^\s\"'<>]+", re.IGNORECASE)


def _redact_mongodb_error(exc: Exception, uri: str) -> str:
    message = str(exc)
    if uri:
        message = message.replace(uri, "[redacted MongoDB URI]")
    return _MONGODB_URI_PATTERN.sub("[redacted MongoDB URI]", message)


def _mongodb_error_hint(exc: Exception, message: str) -> str:
    error_text = message.lower()
    error_type = type(exc).__name__

    if isinstance(exc, ssl.SSLError) or any(
        marker in error_text for marker in ("ssl", "tls", "certificate", "handshake")
    ):
        if "tlsv1_alert_internal_error" in error_text or "tlsv1 alert internal error" in error_text:
            return (
                "MongoDB Atlas rejected the TLS handshake (tlsv1 alert internal error); "
                "check that your current IP address is allowed in MongoDB Atlas Network Access, "
                "and check VPN/firewall TLS inspection, system clock, and CA bundle."
            )
        return "TLS handshake or certificate validation failed; check the system clock, network TLS inspection, and trusted CA bundle."
    if isinstance(exc, socket.gaierror) or any(
        marker in error_text
        for marker in ("dns", "srv", "getaddrinfo", "name or service not known", "name resolution")
    ):
        return "MongoDB DNS resolution failed; check the cluster hostname and DNS/network configuration."
    if error_type in {"InvalidURI", "ConfigurationError"}:
        return "MongoDB connection string or client options are invalid; check URI syntax and supported options."
    if error_type in {"AuthenticationFailure", "OperationFailure"}:
        return "MongoDB authentication or authorization failed; check the database user and access roles."
    if error_type in {"AutoReconnect", "ConnectionFailure", "NetworkTimeout", "ServerSelectionTimeoutError"}:
        return "MongoDB hosts are unreachable; check the Atlas IP access list, outbound firewall, and network availability."
    return f"MongoDB connection failed ({error_type})."


def _serialize_value(val: Any) -> Any:
    if isinstance(val, datetime):
        return {"__datetime__": val.astimezone(timezone.utc).isoformat()}
    if isinstance(val, dict):
        return {k: _serialize_value(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_serialize_value(v) for v in val]
    return val


def _deserialize_value(val: Any) -> Any:
    if isinstance(val, dict):
        if "__datetime__" in val and len(val) == 1:
            return datetime.fromisoformat(val["__datetime__"])
        return {k: _deserialize_value(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_deserialize_value(v) for v in val]
    return val


def _match_condition(doc_val: Any, cond: Any) -> bool:
    if isinstance(cond, dict):
        for op, expected in cond.items():
            if op == "$regex":
                flags = re.IGNORECASE if "i" in cond.get("$options", "") else 0
                if not re.search(str(expected), str(doc_val or ""), flags):
                    return False
            elif op == "$options":
                continue
            elif op == "$gte":
                if doc_val is None or doc_val < expected:
                    return False
            elif op == "$lte":
                if doc_val is None or doc_val > expected:
                    return False
            elif op == "$ne":
                if doc_val == expected:
                    return False
            elif op == "$in":
                if doc_val not in expected:
                    return False
            else:
                if doc_val != cond:
                    return False
        return True
    return doc_val == cond


def _matches_filter(doc: dict[str, Any], flt: dict[str, Any] | None) -> bool:
    if not flt:
        return True
    for key, expected in flt.items():
        if key == "$or":
            if not any(_matches_filter(doc, sub) for sub in expected):
                return False
        elif key == "$and":
            if not all(_matches_filter(doc, sub) for sub in expected):
                return False
        else:
            if not _match_condition(doc.get(key), expected):
                return False
    return True


class InsertOneResult:
    def __init__(self, inserted_id: str):
        self.inserted_id = inserted_id


class UpdateResult:
    def __init__(self, matched_count: int, modified_count: int):
        self.matched_count = matched_count
        self.modified_count = modified_count


class LocalCursor:
    def __init__(self, docs: list[dict[str, Any]]):
        self._docs = docs

    def sort(self, key_or_list: str | list[tuple[str, int]], direction: int = 1) -> "LocalCursor":
        if isinstance(key_or_list, list):
            for key, dir_val in reversed(key_or_list):
                self._docs.sort(key=lambda d: (d.get(key) is None, d.get(key, "")), reverse=(dir_val == -1))
        else:
            self._docs.sort(
                key=lambda d: (d.get(key_or_list) is None, d.get(key_or_list, "")),
                reverse=(direction == -1),
            )
        return self

    def skip(self, count: int) -> "LocalCursor":
        self._docs = self._docs[count:]
        return self

    def limit(self, count: int) -> "LocalCursor":
        self._docs = self._docs[:count]
        return self

    def __iter__(self):
        return iter(self._docs)


class LocalCollection:
    """Thread-safe local JSON-backed collection mimicking PyMongo's API."""

    def __init__(self, name: str, db: "LocalJsonDatabase"):
        self.name = name
        self._db = db

    def find_one(self, flt: dict[str, Any] | None = None, projection: dict[str, int] | None = None) -> dict[str, Any] | None:
        with self._db.lock:
            for doc in self._db.data.setdefault(self.name, []):
                if _matches_filter(doc, flt):
                    return self._project(copy.deepcopy(doc), projection)
        return None

    def find(self, flt: dict[str, Any] | None = None, projection: dict[str, int] | None = None) -> LocalCursor:
        with self._db.lock:
            matched = [
                self._project(copy.deepcopy(doc), projection)
                for doc in self._db.data.setdefault(self.name, [])
                if _matches_filter(doc, flt)
            ]
        return LocalCursor(matched)

    def insert_one(self, doc: dict[str, Any]) -> InsertOneResult:
        with self._db.lock:
            new_doc = copy.deepcopy(doc)
            if "_id" not in new_doc or new_doc["_id"] is None:
                new_doc["_id"] = uuid.uuid4().hex[:24]
            else:
                new_doc["_id"] = str(new_doc["_id"])
            self._db.data.setdefault(self.name, []).append(new_doc)
            self._db.save()
            return InsertOneResult(new_doc["_id"])

    def update_one(self, flt: dict[str, Any], update: dict[str, Any], upsert: bool = False) -> UpdateResult:
        with self._db.lock:
            docs = self._db.data.setdefault(self.name, [])
            for doc in docs:
                if _matches_filter(doc, flt):
                    if "$set" in update:
                        for k, v in update["$set"].items():
                            doc[k] = copy.deepcopy(v)
                    if "$inc" in update:
                        for k, v in update["$inc"].items():
                            doc[k] = doc.get(k, 0) + v
                    self._db.save()
                    return UpdateResult(1, 1)
            if upsert:
                new_doc = copy.deepcopy(flt)
                new_doc.setdefault("_id", uuid.uuid4().hex[:24])
                for op in ("$setOnInsert", "$set"):
                    if op in update:
                        new_doc.update(copy.deepcopy(update[op]))
                docs.append(new_doc)
                self._db.save()
                return UpdateResult(0, 1)
        return UpdateResult(0, 0)

    def count_documents(self, flt: dict[str, Any] | None = None) -> int:
        with self._db.lock:
            return sum(1 for doc in self._db.data.setdefault(self.name, []) if _matches_filter(doc, flt))

    def delete_many(self, flt: dict[str, Any] | None = None) -> int:
        with self._db.lock:
            docs = self._db.data.setdefault(self.name, [])
            if not flt:
                count = len(docs)
                self._db.data[self.name] = []
                self._db.save()
                return count
            kept = [d for d in docs if not _matches_filter(d, flt)]
            removed = len(docs) - len(kept)
            self._db.data[self.name] = kept
            self._db.save()
            return removed

    def create_index(self, *args, **kwargs) -> str:
        return "local_index"

    @staticmethod
    def _project(doc: dict[str, Any], projection: dict[str, int] | None) -> dict[str, Any]:
        if not projection:
            return doc
        excludes = {k for k, v in projection.items() if v == 0}
        includes = {k for k, v in projection.items() if v == 1}
        if includes:
            result = {k: doc[k] for k in includes if k in doc}
            if "_id" in doc and projection.get("_id", 1) != 0:
                result["_id"] = doc["_id"]
            return result
        return {k: v for k, v in doc.items() if k not in excludes}


class LocalJsonDatabase:
    """Lightweight persistent JSON database used only when MONGODB_URI is unset in development/tests."""

    def __init__(self, file_path: Path):
        self.file_path = file_path
        self.lock = threading.RLock()
        self.data: dict[str, list[dict[str, Any]]] = {}
        self._load()

    def _load(self) -> None:
        if self.file_path.exists():
            try:
                raw = json.loads(self.file_path.read_text(encoding="utf-8"))
                self.data = _deserialize_value(raw)
            except Exception as exc:
                logger.warning("Failed to read local fallback DB, starting fresh: %s", exc)
                self.data = {}

    def save(self) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        serialized = _serialize_value(self.data)
        self.file_path.write_text(json.dumps(serialized, indent=2), encoding="utf-8")

    def __getitem__(self, name: str) -> LocalCollection:
        return LocalCollection(name, self)


class DatabaseManager:
    """Manages active database connection (MongoDB Atlas or development fallback)."""

    def __init__(self) -> None:
        self._client = None
        self._db = None
        self.storage_mode: str = "uninitialized"

    def connect(self):
        if self._db is not None:
            return self._db

        settings = get_settings()
        if settings.MONGODB_URI:
            try:
                import certifi
                from pymongo import MongoClient
                from pymongo.uri_parser import parse_uri

                parsed_uri = parse_uri(settings.MONGODB_URI, warn=False)
                uri_options = parsed_uri.get("options", {})
                tls_option = uri_options.get("tls", uri_options.get("ssl"))
                tls_enabled = (
                    settings.MONGODB_URI.lower().startswith("mongodb+srv://")
                    if tls_option is None
                    else bool(tls_option)
                )
                client_options: dict[str, Any] = {"serverSelectionTimeoutMS": 5000}
                if tls_enabled:
                    client_options["tlsCAFile"] = certifi.where()

                client = MongoClient(settings.MONGODB_URI, **client_options)
                client.admin.command("ping")
                self._client = client
                self._db = client[settings.MONGODB_DATABASE]
                self.storage_mode = "mongodb_atlas"
                logger.info(
                    "Database backend active: MongoDB Atlas (database='%s', tls=%s).",
                    settings.MONGODB_DATABASE,
                    tls_enabled,
                )
                return self._db
            except Exception as exc:
                safe_message = _redact_mongodb_error(exc, settings.MONGODB_URI)
                hint = _mongodb_error_hint(exc, safe_message)
                logger.error("MongoDB Atlas connection failed: %s Detail: %s", hint, safe_message)
                raise RuntimeError(
                    f"MongoDB Atlas connection failed while MONGODB_URI is configured: {hint} {safe_message}"
                ) from None

        fallback_path = settings.LOCAL_DATA_DIR / "learnova_db.json"
        self._db = LocalJsonDatabase(fallback_path)
        self.storage_mode = "local_fallback"
        logger.warning(
            "Database backend active: local_fallback (MONGODB_URI is intentionally not configured; using '%s').",
            fallback_path,
        )
        return self._db

    def reset_for_tests(self, db_instance: Any, mode: str = "test_memory") -> None:
        self._db = db_instance
        self.storage_mode = mode

    def ping(self) -> bool:
        db = self.connect()
        if self.storage_mode == "mongodb_atlas" and self._client is not None:
            self._client.admin.command("ping")
        return db is not None

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
        self._db = None


db_manager = DatabaseManager()


def get_db():
    return db_manager.connect()


def serialize_doc(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    """Convert MongoDB ObjectId / datetime fields into JSON-friendly values."""
    if doc is None:
        return None
    out = {}
    for key, val in doc.items():
        if key == "_id":
            out["id"] = str(val)
        elif isinstance(val, datetime):
            out[key] = val.astimezone(timezone.utc).isoformat()
        else:
            out[key] = val
    return out
