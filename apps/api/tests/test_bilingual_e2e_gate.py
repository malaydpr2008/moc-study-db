"""Slice 002 E2E Gate: English + Hindi (Devanagari) bundles, figure dedupe, idempotency, perf, zero OCR."""

from __future__ import annotations

import importlib.util
import json
import time

import pytest
from django.core.management import call_command

from library.ingestion.pipeline import import_bundle_from_bytes
from library.models import BookChapter, BookPage, ImportJob, SourceBook, TopicChunk
from media_assets.models import MediaAsset
from tests.fixtures.bundles.builder import (
    build_english_quadratic_bundle_bytes,
    build_hindi_vigyan_bundle_bytes,
    build_zip_bytes,
    make_tiny_png,
)


@pytest.mark.django_db
def test_slice_002_bilingual_e2e_gate(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    call_command("seed_taxonomy")

    en_bytes = build_english_quadratic_bundle_bytes()
    hi_bytes = build_hindi_vigyan_bundle_bytes()

    # 1. Import English textbook bundle
    en_job, en_summary = import_bundle_from_bytes(
        en_bytes, source_format=ImportJob.SourceFormat.ZIP_BUNDLE
    )
    assert en_job.status == ImportJob.Status.COMPLETED
    assert en_summary["idempotent_skip"] is False
    en_book = SourceBook.objects.get(slug="ncert-class-10-math-en")
    assert en_book.visibility == SourceBook.Visibility.INTERNAL_ONLY
    assert en_book.chapters.count() == 2
    assert en_book.topic_chunks.count() >= 4
    assert en_book.pages.filter(page_number=73).exists()
    assert en_book.pages.get(page_number=73).page_image is not None

    quad_chunk = en_book.topic_chunks.get(slug="42-quadratic-formula")
    assert quad_chunk.page_start == 74 and quad_chunk.page_end == 74
    assert quad_chunk.has_formulas is True
    assert quad_chunk.has_examples is True
    assert "\\sqrt{b^2 - 4ac}" in quad_chunk.body_markdown
    assert "/study-media/assets/" in quad_chunk.body_markdown

    # 2. Import Hindi (Devanagari) textbook bundle sharing one identical diagram PNG
    hi_job, hi_summary = import_bundle_from_bytes(
        hi_bytes, source_format=ImportJob.SourceFormat.ZIP_BUNDLE
    )
    assert hi_job.status == ImportJob.Status.COMPLETED
    assert hi_summary["idempotent_skip"] is False
    hi_book = SourceBook.objects.get(slug="ncert-class-10-vigyan-hi")
    assert hi_book.primary_lang == "hin"
    assert hi_book.chapters.count() == 2
    assert hi_book.topic_chunks.count() >= 4
    assert hi_book.pages.filter(page_number=1).exists()
    assert hi_book.pages.filter(page_number=18).exists()

    hi_bodies = "\n".join(hi_book.topic_chunks.values_list("body_markdown", flat=True))
    assert "मैग्नीशियम" in hi_bodies
    assert "2\\text{Mg} + \\text{O}_2" in hi_bodies
    assert "/study-media/assets/" in hi_bodies

    # 3. Cross-book SHA-256 figure deduplication: 2 EN + 2 HI with 1 shared = exactly 3 unique MediaAssets
    assert MediaAsset.objects.count() == 3

    # 4. Idempotent re-import of both bundles creates 0 duplicates
    snapshot = (
        SourceBook.objects.count(),
        BookChapter.objects.count(),
        TopicChunk.objects.count(),
        BookPage.objects.count(),
        MediaAsset.objects.count(),
    )
    en_job_2, en_sum_2 = import_bundle_from_bytes(
        en_bytes, source_format=ImportJob.SourceFormat.ZIP_BUNDLE
    )
    hi_job_2, hi_sum_2 = import_bundle_from_bytes(
        hi_bytes, source_format=ImportJob.SourceFormat.ZIP_BUNDLE
    )
    assert en_job_2.status == ImportJob.Status.COMPLETED and en_sum_2["idempotent_skip"] is True
    assert hi_job_2.status == ImportJob.Status.COMPLETED and hi_sum_2["idempotent_skip"] is True
    assert (
        SourceBook.objects.count(),
        BookChapter.objects.count(),
        TopicChunk.objects.count(),
        BookPage.objects.count(),
        MediaAsset.objects.count(),
    ) == snapshot


@pytest.mark.django_db
def test_slice_002_10_chapter_performance_and_zero_ocr_deps(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path

    # Build synthetic 10-chapter, 60-chunk, 20-figure bundle (SC-005: < 5s)
    files: dict[str, bytes | str] = {}
    chapters_meta = []
    assets_meta = []
    for f_idx in range(20):
        asset_path = f"assets/fig-{f_idx:02d}.png"
        files[asset_path] = make_tiny_png(8, 8, (f_idx * 10 % 255, 100, 150))
        assets_meta.append({"path": asset_path, "kind": "cropped_figure"})

    for ch_idx in range(1, 11):
        ch_path = f"chapters/ch{ch_idx:02d}.md"
        lines = [f"<!-- p{ch_idx * 10:04d} -->", f"# Chapter {ch_idx}: Synthetic Topic {ch_idx}"]
        for t_idx in range(1, 7):
            fig_idx = ((ch_idx - 1) * 2 + (t_idx % 2)) % 20
            lines.append(f"\n## {ch_idx}.{t_idx} Subtopic {t_idx}")
            lines.append(f"Inline formula $x^{t_idx} + {ch_idx} = 0$.")
            lines.append(f"![Fig](../assets/fig-{fig_idx:02d}.png)")
        files[ch_path] = "\n".join(lines)
        chapters_meta.append(
            {
                "chapter_number": str(ch_idx),
                "slug": f"ch{ch_idx:02d}",
                "title_en": f"Chapter {ch_idx}",
                "markdown_file": ch_path,
            }
        )

    files["manifest.json"] = json.dumps(
        {
            "contract_version": "1.0",
            "book": {
                "slug": "perf-10ch-book",
                "title": "Performance Benchmark Book",
                "license": "ncert_oer",
            },
            "chapters": chapters_meta,
            "assets": assets_meta,
        }
    )
    bundle_bytes = build_zip_bytes(files)

    t0 = time.perf_counter()
    job, summary = import_bundle_from_bytes(
        bundle_bytes, source_format=ImportJob.SourceFormat.ZIP_BUNDLE
    )
    elapsed = time.perf_counter() - t0

    assert job.status == ImportJob.Status.COMPLETED
    assert summary["chapters_count"] == 10
    assert summary["chunks_count"] == 60
    assert MediaAsset.objects.count() == 20
    assert elapsed < 5.0, f"10-chapter import took {elapsed:.2f}s (gate: < 5.0s)"

    # Constitution v2.0.0 Principle IV: zero OCR / PDF conversion runtime dependencies
    assert importlib.util.find_spec("pytesseract") is None
    assert importlib.util.find_spec("fitz") is None
    assert importlib.util.find_spec("easyocr") is None
