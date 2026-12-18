"""Celery background tasks for V1 structured content ingestion (default queue)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from celery import shared_task

from library.ingestion.pipeline import execute_import_job
from library.models import ImportJob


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
