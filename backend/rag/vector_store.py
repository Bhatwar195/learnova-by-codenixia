"""MongoDB Atlas Vector Search store for Learnova Markdown knowledge chunks."""

from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any

from backend.config import get_settings
from backend.database.mongodb import db_manager, get_db

logger = logging.getLogger(__name__)


def get_vector_collection():
    """Return the dedicated MongoDB collection for RAG knowledge chunks."""
    settings = get_settings()
    db = get_db()
    return db[settings.MONGODB_VECTOR_COLLECTION]


def get_indexed_file_hashes() -> dict[str, str]:
    """Return a map of {source_path: file_hash} currently stored in the vector collection."""
    collection = get_vector_collection()
    hashes: dict[str, str] = {}
    for doc in collection.find({}, {"source": 1, "file_hash": 1}):
        source = doc.get("source")
        file_hash = doc.get("file_hash")
        if source and file_hash:
            hashes[str(source)] = str(file_hash)
    return hashes


def count_knowledge_chunks() -> int:
    return get_vector_collection().count_documents({})


def remove_stale_sources(active_sources: set[str]) -> int:
    """Remove chunks whose Markdown source files no longer exist."""
    collection = get_vector_collection()
    existing_sources = set(get_indexed_file_hashes().keys())
    stale = existing_sources - active_sources
    removed = 0
    for source in stale:
        res = collection.delete_many({"source": source})
        removed += getattr(res, "deleted_count", res if isinstance(res, int) else 0)
    return removed


def upsert_source_chunks(source: str, chunks: list[dict[str, Any]]) -> int:
    """Replace all chunks for a given Markdown source file atomically per source."""
    collection = get_vector_collection()
    collection.delete_many({"source": source})
    if not chunks:
        return 0
    now = datetime.now(timezone.utc)
    docs = []
    for chunk in chunks:
        doc = dict(chunk)
        doc["updated_at"] = now
        docs.append(doc)
    if hasattr(collection, "insert_many"):
        collection.insert_many(docs)
    else:
        for doc in docs:
            collection.insert_one(doc)
    return len(docs)


def ensure_vector_search_index() -> str:
    """Ensure the Atlas Vector Search index exists on the knowledge collection."""
    if db_manager.storage_mode != "mongodb_atlas":
        return "local_fallback"

    settings = get_settings()
    collection = get_vector_collection()
    try:
        existing = list(collection.list_search_indexes(name=settings.MONGODB_VECTOR_INDEX))
        if existing:
            status = existing[0].get("status", "UNKNOWN")
            return f"exists:{status}"

        from pymongo.operations import SearchIndexModel

        model = SearchIndexModel(
            name=settings.MONGODB_VECTOR_INDEX,
            type="vectorSearch",
            definition={
                "fields": [
                    {
                        "type": "vector",
                        "path": "embedding",
                        "numDimensions": settings.EMBEDDING_DIMENSIONS,
                        "similarity": "cosine",
                    },
                    {
                        "type": "filter",
                        "path": "category",
                    },
                ]
            },
        )
        collection.create_search_index(model=model)
        logger.info(
            "Created MongoDB Atlas Vector Search index '%s' (%d dims).",
            settings.MONGODB_VECTOR_INDEX,
            settings.EMBEDDING_DIMENSIONS,
        )
        return "created"
    except Exception as exc:
        logger.warning(
            "Could not auto-verify/create Atlas Vector Search index '%s': %s",
            settings.MONGODB_VECTOR_INDEX,
            exc,
        )
        return "unverified"


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, dot / (norm_a * norm_b))


def search_similar_chunks(
    query_embedding: list[float],
    top_k: int | None = None,
    category: str | None = None,
) -> list[dict[str, Any]]:
    """Retrieve top-k chunks using MongoDB Atlas $vectorSearch (with local cosine fallback)."""
    settings = get_settings()
    k = top_k or settings.RAG_TOP_K
    collection = get_vector_collection()

    if db_manager.storage_mode == "mongodb_atlas":
        vector_stage: dict[str, Any] = {
            "index": settings.MONGODB_VECTOR_INDEX,
            "path": "embedding",
            "queryVector": query_embedding,
            "numCandidates": max(k * 10, 40),
            "limit": k,
        }
        if category:
            vector_stage["filter"] = {"category": category}

        pipeline = [
            {"$vectorSearch": vector_stage},
            {
                "$project": {
                    "_id": 0,
                    "chunk_id": 1,
                    "content": 1,
                    "source": 1,
                    "title": 1,
                    "category": 1,
                    "similarity": {"$meta": "vectorSearchScore"},
                }
            },
        ]
        results = list(collection.aggregate(pipeline))
        if results:
            return [
                {
                    "chunk_id": doc.get("chunk_id", ""),
                    "content": doc.get("content", ""),
                    "source": doc.get("source", "knowledge_base"),
                    "title": doc.get("title", "Learnova Guide"),
                    "category": doc.get("category", "general"),
                    "similarity": round(float(doc.get("similarity", 0.0)), 4),
                }
                for doc in results
            ]
        if collection.count_documents({}) > 0:
            logger.warning(
                "Atlas $vectorSearch returned 0 results for index '%s' while %d chunks exist; "
                "using cosine fallback until the Atlas Vector Search index is READY.",
                settings.MONGODB_VECTOR_INDEX,
                collection.count_documents({}),
            )

    # Local JSON / in-memory fallback when MONGODB_URI is not active (dev/tests)
    flt = {"category": category} if category else {}
    scored: list[dict[str, Any]] = []
    for doc in collection.find(flt):
        sim = _cosine_similarity(query_embedding, doc.get("embedding", []))
        scored.append(
            {
                "chunk_id": doc.get("chunk_id", ""),
                "content": doc.get("content", ""),
                "source": doc.get("source", "knowledge_base"),
                "title": doc.get("title", "Learnova Guide"),
                "category": doc.get("category", "general"),
                "similarity": round(sim, 4),
            }
        )
    scored.sort(key=lambda item: item["similarity"], reverse=True)
    return scored[:k]
