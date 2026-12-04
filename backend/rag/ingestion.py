"""Markdown knowledge base ingestion, Gemini embedding, and MongoDB Atlas indexing CLI."""

from __future__ import annotations

import argparse
import hashlib
import logging
from pathlib import Path
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend.config import get_settings
from backend.database.mongodb import db_manager
from backend.rag.embeddings import embedding_service
from backend.rag.vector_store import (
    count_knowledge_chunks,
    ensure_vector_search_index,
    get_indexed_file_hashes,
    remove_stale_sources,
    upsert_source_chunks,
)

logger = logging.getLogger(__name__)


def discover_markdown_files(kb_dir: Path) -> dict[str, str]:
    """Discover only .md files in knowledge_base/ and compute their SHA-256 digests."""
    manifest: dict[str, str] = {}
    if not kb_dir.exists():
        return manifest
    for path in sorted(kb_dir.rglob("*.md")):
        if path.is_file():
            rel = path.relative_to(kb_dir).as_posix()
            manifest[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return manifest


def ingest_knowledge_base(force: bool = False) -> dict[str, Any]:
    """Split .md files into chunks, generate Gemini embeddings, and store in MongoDB."""
    settings = get_settings()
    kb_dir = settings.KNOWLEDGE_BASE_DIR
    current_manifest = discover_markdown_files(kb_dir)

    if not current_manifest:
        removed = remove_stale_sources(set())
        return {
            "status": "empty",
            "files_processed": 0,
            "files_skipped": 0,
            "chunks_indexed": 0,
            "stale_removed": removed,
            "total_chunks": count_knowledge_chunks(),
        }

    stale_removed = remove_stale_sources(set(current_manifest.keys()))
    existing_hashes = {} if force else get_indexed_file_hashes()

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=550,
        chunk_overlap=80,
        separators=["\n## ", "\n### ", "\n\n", "\n", " "],
    )

    files_processed = 0
    files_skipped = 0
    chunks_indexed = 0

    for rel_path, file_hash in current_manifest.items():
        if not force and existing_hashes.get(rel_path) == file_hash:
            files_skipped += 1
            continue

        full_path = kb_dir / rel_path
        text = full_path.read_text(encoding="utf-8").strip()
        if not text:
            upsert_source_chunks(rel_path, [])
            continue

        first_line = text.splitlines()[0].lstrip("# ").strip()
        category = Path(rel_path).parts[0] if len(Path(rel_path).parts) > 1 else "general"
        raw_chunks = splitter.split_text(text)

        vectors = embedding_service.embed_documents(raw_chunks)
        chunk_docs: list[dict[str, Any]] = []
        for idx, (chunk_text, vector) in enumerate(zip(raw_chunks, vectors)):
            chunk_docs.append(
                {
                    "chunk_id": f"{rel_path}::chunk_{idx}",
                    "source": rel_path,
                    "category": category,
                    "title": first_line[:120],
                    "content": chunk_text,
                    "file_hash": file_hash,
                    "embedding": vector,
                    "embedding_model": settings.GEMINI_EMBEDDING_MODEL,
                    "dimensions": settings.EMBEDDING_DIMENSIONS,
                }
            )

        written = upsert_source_chunks(rel_path, chunk_docs)
        files_processed += 1
        chunks_indexed += written

    index_status = ensure_vector_search_index()
    status_label = "reindexed" if (files_processed > 0 or stale_removed > 0) else "up_to_date"
    total_chunks = count_knowledge_chunks()
    logger.info(
        "Knowledge base sync (%s): processed=%d skipped=%d chunks_indexed=%d total=%d storage=%s vector_index=%s",
        status_label,
        files_processed,
        files_skipped,
        chunks_indexed,
        total_chunks,
        db_manager.storage_mode,
        index_status,
    )
    return {
        "status": status_label,
        "storage_mode": db_manager.storage_mode,
        "collection": settings.MONGODB_VECTOR_COLLECTION,
        "vector_index_status": index_status,
        "files_processed": files_processed,
        "files_skipped": files_skipped,
        "chunks_indexed": chunks_indexed,
        "stale_removed": stale_removed,
        "total_chunks": total_chunks,
    }


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Index Learnova Markdown knowledge_base/*.md files into MongoDB Atlas using Gemini embeddings."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-embed and re-index all Markdown files even if file hashes have not changed.",
    )
    args = parser.parse_args()
    result = ingest_knowledge_base(force=args.force)
    print(result)


if __name__ == "__main__":
    main()
