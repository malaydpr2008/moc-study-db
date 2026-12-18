"""End-to-end idempotent V1 structured content ingestion orchestrator."""

from __future__ import annotations

import posixpath
from typing import Any

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from library.ingestion.contract import (
    ContractValidationError,
    ParsedBundle,
    load_json_bundle,
    load_markdown_input,
    load_zip_bundle,
)
from library.ingestion.media import ingest_media_bytes, rewrite_markdown_image_links
from library.ingestion.splitter import (
    extract_page_slices,
    split_explicit_chapters,
    split_single_markdown_into_chapters,
)
from library.models import BookChapter, BookPage, ImportJob, SourceBook, TopicChunk
from library.services import (
    extract_primary_taxonomy_ids,
    resolve_taxonomy_nodes_by_codes,
    sync_book_denormalized_fields,
    validate_book_license_visibility,
)
from media_assets.models import MediaAsset


def parse_bundle_bytes(
    raw_bytes: bytes,
    *,
    source_format: str,
    book_overrides: dict[str, Any] | None = None,
) -> ParsedBundle:
    if source_format == ImportJob.SourceFormat.ZIP_BUNDLE:
        return load_zip_bundle(raw_bytes, book_overrides=book_overrides)
    if source_format == ImportJob.SourceFormat.JSON_BUNDLE:
        return load_json_bundle(raw_bytes, book_overrides=book_overrides)
    if source_format == ImportJob.SourceFormat.MARKDOWN:
        return load_markdown_input(raw_bytes, book_overrides=book_overrides)
    raise ContractValidationError(f"Unsupported source_format: {source_format!r}")


def upsert_source_book(parsed: ParsedBundle, *, user: Any = None) -> SourceBook:
    meta = parsed.book
    validate_book_license_visibility(meta.license, meta.visibility)

    book, created = SourceBook.objects.get_or_create(
        slug=meta.slug,
        defaults={
            "title": meta.title,
            "subtitle": meta.subtitle,
            "authors": meta.authors,
            "publisher": meta.publisher,
            "edition": meta.edition,
            "publication_year": meta.publication_year,
            "isbn": meta.isbn,
            "primary_lang": meta.primary_lang,
            "languages": meta.languages or [meta.primary_lang],
            "license": meta.license,
            "visibility": meta.visibility,
            "metadata": meta.metadata,
            "created_by": user if getattr(user, "is_authenticated", False) else None,
        },
    )
    if not created:
        # Update bibliographic metadata if provided, while never loosening copyright guardrails
        book.title = meta.title or book.title
        if meta.subtitle:
            book.subtitle = meta.subtitle
        if meta.authors:
            book.authors = meta.authors
        if meta.publisher:
            book.publisher = meta.publisher
        if meta.edition:
            book.edition = meta.edition
        if meta.publication_year is not None:
            book.publication_year = meta.publication_year
        if meta.isbn:
            book.isbn = meta.isbn
        if meta.primary_lang:
            book.primary_lang = meta.primary_lang
        if meta.languages:
            book.languages = meta.languages
        if meta.metadata:
            merged = dict(book.metadata or {})
            merged.update(meta.metadata)
            book.metadata = merged
        book.full_clean()
        book.save()

    if meta.taxonomy_codes:
        nodes = resolve_taxonomy_nodes_by_codes(meta.taxonomy_codes)
        if nodes:
            book.taxonomy_nodes.set(nodes)

    return book


def execute_import_job(
    job: ImportJob,
    raw_bytes: bytes,
    *,
    book_overrides: dict[str, Any] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Execute a queued ImportJob end-to-end with idempotency and verified-chunk protection."""
    warnings: list[str] = []
    job.status = ImportJob.Status.RUNNING
    job.started_at = timezone.now()
    job.error_log = ""
    job.warnings_count = 0
    job.save(update_fields=["status", "started_at", "error_log", "warnings_count", "updated_at"])

    try:
        parsed = parse_bundle_bytes(
            raw_bytes,
            source_format=job.source_format,
            book_overrides=book_overrides,
        )
        book = job.book

        # Idempotent short-circuit if exact source_checksum already completed for this book
        if (
            not force
            and ImportJob.objects.filter(
                book=book,
                source_checksum=parsed.source_checksum,
                status=ImportJob.Status.COMPLETED,
            )
            .exclude(id=job.id)
            .exists()
        ):
            job.status = ImportJob.Status.COMPLETED
            job.progress_items = 0
            job.total_items = 0
            job.warnings_count = 0
            job.error_log = "Idempotent skip: identical source_checksum already imported."
            job.finished_at = timezone.now()
            job.save(
                update_fields=[
                    "status",
                    "progress_items",
                    "total_items",
                    "warnings_count",
                    "error_log",
                    "finished_at",
                    "updated_at",
                ]
            )
            return {
                "idempotent_skip": True,
                "chapters_count": book.chapters.count(),
                "chunks_count": book.topic_chunks.count(),
                "pages_count": book.pages.count(),
                "warnings": [],
            }

        # 1. Ingest bundled media assets into MediaAsset with SHA-256 deduplication
        asset_map: dict[str, MediaAsset] = {}
        page_image_paths = {p.image_file for p in parsed.pages if p.image_file}
        for path, data in parsed.assets_bytes.items():
            meta = parsed.asset_metas.get(path)
            kind = (
                meta.kind
                if meta is not None
                else (
                    MediaAsset.Kind.PAGE_IMAGE
                    if path in page_image_paths
                    else MediaAsset.Kind.CROPPED_FIGURE
                )
            )
            asset = ingest_media_bytes(
                data=data,
                filename=path,
                kind=kind,
                visibility=book.visibility,
                alt_text_en=meta.alt_text_en if meta else "",
                alt_text_hi=meta.alt_text_hi if meta else "",
                mime_type=meta.mime_type if meta else None,
            )
            asset_map[path] = asset

        # 2. Rewrite relative Markdown figure links & extract page slices
        raw_page_slices: dict[int, str] = {}
        cleaned_page_slices: dict[int, str] = {}

        if parsed.chapters:
            rewritten_chapter_inputs: list[dict[str, Any]] = []
            for ch in parsed.chapters:
                base_dir = posixpath.dirname(ch.source_path) if ch.source_path else ""
                for pnum, slice_md in extract_page_slices(ch.markdown).items():
                    raw_page_slices[pnum] = (
                        f"{raw_page_slices[pnum]}\n\n{slice_md}".strip()
                        if pnum in raw_page_slices
                        else slice_md
                    )
                cleaned_md = rewrite_markdown_image_links(
                    ch.markdown, asset_map, base_dir=base_dir, warnings=warnings
                )
                for pnum, slice_md in extract_page_slices(cleaned_md).items():
                    cleaned_page_slices[pnum] = (
                        f"{cleaned_page_slices[pnum]}\n\n{slice_md}".strip()
                        if pnum in cleaned_page_slices
                        else slice_md
                    )
                rewritten_chapter_inputs.append(
                    {
                        "chapter_number": ch.chapter_number,
                        "slug": ch.slug,
                        "title_en": ch.title_en,
                        "title_hi": ch.title_hi,
                        "markdown": cleaned_md,
                        "summary": ch.summary,
                        "metadata": ch.metadata,
                    }
                )
            split_chapters = split_explicit_chapters(
                rewritten_chapter_inputs,
                primary_lang=book.primary_lang,
            )
        else:
            assert parsed.full_markdown is not None
            base_dir = (
                posixpath.dirname(parsed.full_markdown_path) if parsed.full_markdown_path else ""
            )
            raw_page_slices = extract_page_slices(parsed.full_markdown)
            cleaned_md = rewrite_markdown_image_links(
                parsed.full_markdown, asset_map, base_dir=base_dir, warnings=warnings
            )
            cleaned_page_slices = extract_page_slices(cleaned_md)
            split_chapters = split_single_markdown_into_chapters(
                cleaned_md,
                primary_lang=book.primary_lang,
                book_title=book.title,
            )

        # 3. Persist BookPage, BookChapter, and TopicChunk atomically
        total_items = sum(len(ch.topics) for ch in split_chapters)
        processed = 0
        page_image_by_num: dict[int, MediaAsset] = {}
        for p_in in parsed.pages:
            if p_in.image_file and p_in.image_file in asset_map:
                page_image_by_num[p_in.page_number] = asset_map[p_in.image_file]

        all_page_numbers = sorted(set(raw_page_slices.keys()) | set(page_image_by_num.keys()))
        book_nodes = list(book.taxonomy_nodes.all())
        board_id, class_level_id, subject_id = extract_primary_taxonomy_ids(book_nodes)

        with transaction.atomic():
            for pnum in all_page_numbers:
                BookPage.objects.update_or_create(
                    book=book,
                    page_number=pnum,
                    defaults={
                        "page_image": page_image_by_num.get(pnum),
                        "raw_markdown": raw_page_slices.get(pnum, ""),
                        "cleaned_markdown": cleaned_page_slices.get(pnum, ""),
                    },
                )

            for s_ch in split_chapters:
                chapter_obj, _ = BookChapter.objects.update_or_create(
                    book=book,
                    slug=s_ch.slug,
                    defaults={
                        "chapter_number": s_ch.chapter_number,
                        "title_en": s_ch.title_en,
                        "title_hi": s_ch.title_hi,
                        "page_start": s_ch.page_start,
                        "page_end": s_ch.page_end,
                        "sort_order": s_ch.sort_order,
                        "summary": s_ch.summary,
                        "metadata": s_ch.metadata,
                    },
                )

                for s_topic in s_ch.topics:
                    existing_chunk = TopicChunk.objects.filter(book=book, slug=s_topic.slug).first()

                    if existing_chunk is not None:
                        if existing_chunk.status == TopicChunk.Status.VERIFIED and not force:
                            warnings.append(
                                f"Preserved verified chunk {s_topic.slug!r} (use force=True to overwrite)."
                            )
                            processed += 1
                            continue

                        existing_chunk.chapter = chapter_obj
                        existing_chunk.sort_order = s_topic.sort_order
                        existing_chunk.title_en = s_topic.title_en
                        existing_chunk.title_hi = s_topic.title_hi
                        existing_chunk.heading_path = s_topic.heading_path
                        existing_chunk.page_start = s_topic.page_start
                        existing_chunk.page_end = s_topic.page_end
                        existing_chunk.language = s_topic.language
                        existing_chunk.body_markdown = s_topic.body_markdown
                        existing_chunk.blocks = s_topic.blocks
                        existing_chunk.metadata = s_topic.metadata
                        existing_chunk.visibility = book.visibility
                        existing_chunk.board_id = board_id
                        existing_chunk.class_level_id = class_level_id
                        existing_chunk.subject_id = subject_id
                        existing_chunk.has_formulas = s_topic.has_formulas
                        existing_chunk.has_examples = s_topic.has_examples
                        if existing_chunk.status == TopicChunk.Status.VERIFIED and force:
                            existing_chunk.status = TopicChunk.Status.NEEDS_REVIEW
                            existing_chunk.version = F("version") + 1
                        existing_chunk.save()
                        existing_chunk.refresh_from_db()
                        if book_nodes:
                            existing_chunk.taxonomy_nodes.set(book_nodes)
                        saved_chunk = existing_chunk
                    else:
                        new_chunk = TopicChunk.objects.create(
                            book=book,
                            chapter=chapter_obj,
                            slug=s_topic.slug,
                            sort_order=s_topic.sort_order,
                            version=1,
                            title_en=s_topic.title_en,
                            title_hi=s_topic.title_hi,
                            heading_path=s_topic.heading_path,
                            page_start=s_topic.page_start,
                            page_end=s_topic.page_end,
                            language=s_topic.language,
                            body_markdown=s_topic.body_markdown,
                            blocks=s_topic.blocks,
                            metadata=s_topic.metadata,
                            visibility=book.visibility,
                            board_id=board_id,
                            class_level_id=class_level_id,
                            subject_id=subject_id,
                            has_formulas=s_topic.has_formulas,
                            has_examples=s_topic.has_examples,
                            status=TopicChunk.Status.DRAFT,
                        )
                        if book_nodes:
                            new_chunk.taxonomy_nodes.set(book_nodes)
                        saved_chunk = new_chunk

                    from library.enrichment.metadata import enrich_topic_chunk
                    from library.search.indexing import index_topic_chunk_record

                    enrich_topic_chunk(saved_chunk, force=False)
                    index_topic_chunk_record(saved_chunk, compute_embedding=False)

                    processed += 1

            update_book_fields: list[str] = ["updated_at"]
            if all_page_numbers:
                book.page_count = max(all_page_numbers)
                update_book_fields.append("page_count")
            if book.status == SourceBook.Status.DRAFT:
                book.status = SourceBook.Status.IMPORTED
                update_book_fields.append("status")
            book.save(update_fields=update_book_fields)
            sync_book_denormalized_fields(book)

        job.status = ImportJob.Status.COMPLETED
        job.progress_items = processed
        job.total_items = total_items
        job.warnings_count = len(warnings)
        job.error_log = "\n".join(warnings)
        job.finished_at = timezone.now()
        job.save(
            update_fields=[
                "status",
                "progress_items",
                "total_items",
                "warnings_count",
                "error_log",
                "finished_at",
                "updated_at",
            ]
        )

        return {
            "idempotent_skip": False,
            "chapters_count": len(split_chapters),
            "chunks_count": processed,
            "pages_count": len(all_page_numbers),
            "assets_count": len(asset_map),
            "warnings": warnings,
        }

    except Exception as exc:
        job.status = ImportJob.Status.FAILED
        job.error_log = str(exc)
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "error_log", "finished_at", "updated_at"])
        raise


def import_bundle_from_bytes(
    raw_bytes: bytes,
    *,
    source_format: str,
    book_overrides: dict[str, Any] | None = None,
    user: Any = None,
    force: bool = False,
) -> tuple[ImportJob, dict[str, Any]]:
    """High-level synchronous import entry point used by CLI and `sync=true` API requests."""
    parsed = parse_bundle_bytes(
        raw_bytes,
        source_format=source_format,
        book_overrides=book_overrides,
    )
    book = upsert_source_book(parsed, user=user)
    job = ImportJob.objects.create(
        book=book,
        source_format=source_format,
        status=ImportJob.Status.QUEUED,
        source_checksum=parsed.source_checksum,
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )
    summary = execute_import_job(
        job,
        raw_bytes,
        book_overrides=book_overrides,
        force=force,
    )
    job.refresh_from_db()
    return job, summary
