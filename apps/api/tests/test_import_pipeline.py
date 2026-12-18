"""Integration tests for idempotent re-import, verified chunk protection, Celery task, and CLI."""

from __future__ import annotations

from io import StringIO

import pytest
from django.core.management import call_command

from library.ingestion.pipeline import import_bundle_from_bytes
from library.models import BookChapter, BookPage, ImportJob, SourceBook, TopicChunk
from library.tasks import run_import_job
from media_assets.models import MediaAsset
from tests.fixtures.bundles.builder import build_english_quadratic_bundle_bytes


@pytest.mark.django_db
def test_idempotent_reimport_and_verified_chunk_protection(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    bundle_v1 = build_english_quadratic_bundle_bytes()

    job1, summary1 = import_bundle_from_bytes(
        bundle_v1, source_format=ImportJob.SourceFormat.ZIP_BUNDLE
    )
    assert job1.status == ImportJob.Status.COMPLETED
    assert summary1["idempotent_skip"] is False
    assert BookChapter.objects.count() == 2
    assert TopicChunk.objects.count() >= 4
    assert BookPage.objects.count() == 3
    assert MediaAsset.objects.count() == 2

    # Second identical import -> idempotent skip, zero duplicates
    counts_before = (
        SourceBook.objects.count(),
        BookChapter.objects.count(),
        TopicChunk.objects.count(),
        BookPage.objects.count(),
        MediaAsset.objects.count(),
    )
    job2, summary2 = import_bundle_from_bytes(
        bundle_v1, source_format=ImportJob.SourceFormat.ZIP_BUNDLE
    )
    assert job2.status == ImportJob.Status.COMPLETED
    assert summary2["idempotent_skip"] is True
    assert (
        SourceBook.objects.count(),
        BookChapter.objects.count(),
        TopicChunk.objects.count(),
        BookPage.objects.count(),
        MediaAsset.objects.count(),
    ) == counts_before

    # Mark one chunk verified and modify its text; re-import updated bundle without force
    verified_chunk = TopicChunk.objects.get(book=job1.book, slug="42-quadratic-formula")
    verified_chunk.status = TopicChunk.Status.VERIFIED
    verified_chunk.body_markdown = "HUMAN VERIFIED BODY"
    verified_chunk.save()

    bundle_v2 = build_english_quadratic_bundle_bytes(extra_text="\nUpdated note from v2.")
    job3, _ = import_bundle_from_bytes(
        bundle_v2, source_format=ImportJob.SourceFormat.ZIP_BUNDLE, force=False
    )
    assert job3.status == ImportJob.Status.COMPLETED
    assert job3.warnings_count >= 1
    verified_chunk.refresh_from_db()
    assert verified_chunk.body_markdown == "HUMAN VERIFIED BODY"
    assert verified_chunk.status == TopicChunk.Status.VERIFIED

    # Re-import with force=True -> overwrites verified chunk, bumps version, sets needs_review
    job4, _ = import_bundle_from_bytes(
        bundle_v2, source_format=ImportJob.SourceFormat.ZIP_BUNDLE, force=True
    )
    assert job4.status == ImportJob.Status.COMPLETED
    verified_chunk.refresh_from_db()
    assert "Updated note from v2." in verified_chunk.body_markdown
    assert verified_chunk.version == 2
    assert verified_chunk.status == TopicChunk.Status.NEEDS_REVIEW


@pytest.mark.django_db
def test_celery_task_and_cli_import_book(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    zip_path = tmp_path / "en_book.zip"
    zip_bytes = build_english_quadratic_bundle_bytes(slug="cli-test-book")
    zip_path.write_bytes(zip_bytes)

    # Dry run does not write to DB
    out = StringIO()
    call_command("import_book", str(zip_path), "--dry-run", stdout=out)
    assert "[DRY RUN]" in out.getvalue()
    assert SourceBook.objects.filter(slug="cli-test-book").count() == 0

    # Real CLI import
    out = StringIO()
    call_command("import_book", str(zip_path), stdout=out)
    assert "Imported book='cli-test-book'" in out.getvalue()
    book = SourceBook.objects.get(slug="cli-test-book")
    assert book.status == SourceBook.Status.IMPORTED

    # Celery task direct execution + staged file cleanup
    staged = tmp_path / "staged.upload"
    staged.write_bytes(
        build_english_quadratic_bundle_bytes(slug="cli-test-book", extra_text="\nCelery update")
    )
    job = ImportJob.objects.create(
        book=book,
        source_format=ImportJob.SourceFormat.ZIP_BUNDLE,
        status=ImportJob.Status.QUEUED,
        source_checksum="b" * 64,
    )
    res = run_import_job(str(job.id), str(staged), None, False)
    assert res["idempotent_skip"] is False
    assert not staged.exists(), "Staged upload file should be cleaned up after task completion"
    job.refresh_from_db()
    assert job.status == ImportJob.Status.COMPLETED
