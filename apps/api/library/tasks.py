"""Celery background tasks for V1 structured content ingestion, enrichment, and indexing."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from celery import shared_task

from core.caching import bump_search_cache_generation
from library.enrichment.metadata import enrich_topic_chunk
from library.ingestion.pipeline import execute_import_job
from library.models import ImportJob, SourceBook, TopicChunk
from library.search.indexing import index_topic_chunk_record


@shared_task(name="library.run_import_job")
def run_import_job(
    job_id: str,
    staged_path: str,
    book_overrides: dict[str, Any] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Execute a staged ImportJob asynchronously on the default Celery queue and clean up staging."""
    job = ImportJob.objects.select_related("book").get(id=job_id)
    staged_file = Path(staged_path)
    try:
        raw_bytes = staged_file.read_bytes()
        return execute_import_job(
            job,
            raw_bytes,
            book_overrides=book_overrides,
            force=force,
        )
    finally:
        if staged_file.exists():
            try:
                staged_file.unlink()
            except OSError:
                pass


@shared_task(name="library.index_topic_chunk")
def index_topic_chunk(chunk_id: str, compute_embedding: bool = True) -> dict[str, Any]:
    """Refresh search_vector, suggest_text, tag_slugs, and 384-dim embedding for a TopicChunk."""
    chunk = TopicChunk.objects.select_related("book").get(id=chunk_id)
    index_topic_chunk_record(chunk, compute_embedding=compute_embedding)
    if chunk.status == TopicChunk.Status.VERIFIED:
        bump_search_cache_generation()
    return {"chunk_id": str(chunk.id), "indexed": True, "compute_embedding": compute_embedding}


@shared_task(name="library.enrich_book_chunks")
def enrich_book_chunks(book_id: str, force: bool = False) -> dict[str, Any]:
    """Run automated metadata enrichment and lexical indexing across all chunks of a SourceBook."""
    book = SourceBook.objects.get(id=book_id)
    count = 0
    for chunk in TopicChunk.objects.filter(book=book).select_related("book").iterator():
        enrich_topic_chunk(chunk, force=force)
        index_topic_chunk_record(
            chunk,
            compute_embedding=(chunk.status == TopicChunk.Status.VERIFIED),
        )
        count += 1
    bump_search_cache_generation()
    return {"book_id": str(book.id), "chunks_enriched": count}
