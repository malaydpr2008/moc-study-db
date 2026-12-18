"""Authenticated Studio API endpoints (/api/studio/*) for V1 Source Library & Ingestion."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import File, Form, Router, UploadedFile
from ninja.errors import HttpError

from core.auth import STUDIO_STAFF_AUTH
from core.errors import ProblemDetail
from library.ingestion.contract import (
    ContractValidationError,
    infer_source_format,
)
from library.ingestion.pipeline import (
    execute_import_job,
    parse_bundle_bytes,
    upsert_source_book,
)
from library.ingestion.splitter import extract_blocks_and_signals
from library.models import BookChapter, ImportJob, SourceBook, TopicChunk
from library.schemas import (
    BookChapterIn,
    BookChapterOut,
    BookChapterPatch,
    BookEnrichIn,
    BookEnrichOut,
    ChunkMetadataPatchIn,
    EnrichRequestIn,
    ImportJobOut,
    SourceBookDetailOut,
    SourceBookIn,
    SourceBookOut,
    SourceBookPatch,
    StudioSearchCardOut,
    StudioSearchResponseOut,
    TopicChunkIn,
    TopicChunkOut,
    TopicChunkPatch,
    VerifyChunkIn,
)
from library.services import (
    extract_primary_taxonomy_ids,
    override_chunk_metadata,
    resolve_taxonomy_nodes_by_codes,
    sync_book_denormalized_fields,
    update_topic_chunk,
    validate_book_license_visibility,
    verify_topic_chunk,
)
from library.tasks import enrich_book_chunks, index_topic_chunk, run_import_job

router = Router(auth=STUDIO_STAFF_AUTH, tags=["Studio — V1 Content"])


def _raise_422(exc: Exception) -> None:
    if isinstance(exc, DjangoValidationError):
        msg = "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
        raise HttpError(422, msg) from exc
    raise HttpError(422, str(exc)) from exc


# ---------------------------------------------------------------------------
# 1. Structured Content Imports
# ---------------------------------------------------------------------------


@router.post(
    "/imports",
    response={201: ImportJobOut, 202: ImportJobOut, 422: ProblemDetail},
)
def create_import_job(
    request: HttpRequest,
    file: UploadedFile = File(...),
    source_format: str | None = Form(None),
    book_slug: str | None = Form(None),
    book_title: str | None = Form(None),
    primary_lang: str | None = Form(None),
    license: str | None = Form(None),
    visibility: str | None = Form(None),
    taxonomy_codes: str | None = Form(None),
    force: bool = Form(False),
    sync: bool = Form(False),
):
    raw_bytes = file.read()
    try:
        resolved_format = source_format or infer_source_format(file.name or "")
    except ContractValidationError as exc:
        _raise_422(exc)

    overrides: dict[str, Any] = {}
    if book_slug:
        overrides["slug"] = book_slug
    if book_title:
        overrides["title"] = book_title
    if primary_lang:
        overrides["primary_lang"] = primary_lang
    if license:
        overrides["license"] = license
    if visibility:
        overrides["visibility"] = visibility
    if taxonomy_codes:
        overrides["taxonomy_codes"] = [c.strip() for c in taxonomy_codes.split(",") if c.strip()]

    try:
        parsed = parse_bundle_bytes(
            raw_bytes,
            source_format=resolved_format,
            book_overrides=overrides or None,
        )
        book = upsert_source_book(parsed, user=request.auth)
    except (ContractValidationError, DjangoValidationError, ValueError) as exc:
        _raise_422(exc)

    job = ImportJob.objects.create(
        book=book,
        source_format=resolved_format,
        status=ImportJob.Status.QUEUED,
        source_checksum=parsed.source_checksum,
        created_by=request.auth if getattr(request.auth, "is_authenticated", False) else None,
    )

    if sync:
        try:
            execute_import_job(
                job,
                raw_bytes,
                book_overrides=overrides or None,
                force=force,
            )
        except (ContractValidationError, DjangoValidationError, ValueError) as exc:
            _raise_422(exc)
        job.refresh_from_db()
        return 201, job

    staging_dir = Path(settings.MEDIA_ROOT) / "imports"
    staging_dir.mkdir(parents=True, exist_ok=True)
    staged_path = staging_dir / f"{job.id}.upload"
    staged_path.write_bytes(raw_bytes)
    run_import_job.delay(str(job.id), str(staged_path), overrides or None, force)
    return 202, job


@router.get("/imports", response=list[ImportJobOut])
def list_import_jobs(
    request: HttpRequest,
    book_id: UUID | None = None,
    status: str | None = None,
):
    qs = ImportJob.objects.select_related("book").all()
    if book_id is not None:
        qs = qs.filter(book_id=book_id)
    if status:
        qs = qs.filter(status=status)
    return list(qs[:200])


@router.get("/imports/{job_id}", response={200: ImportJobOut, 404: ProblemDetail})
def get_import_job(request: HttpRequest, job_id: UUID):
    return get_object_or_404(ImportJob.objects.select_related("book"), id=job_id)


# ---------------------------------------------------------------------------
# 2. Source Books CRUD
# ---------------------------------------------------------------------------


@router.get("/books", response=list[SourceBookOut])
def list_books(
    request: HttpRequest,
    status: str | None = None,
    visibility: str | None = None,
    primary_lang: str | None = None,
    taxonomy_code: str | None = None,
):
    qs = SourceBook.objects.prefetch_related("taxonomy_nodes").all()
    if status:
        qs = qs.filter(status=status)
    if visibility:
        qs = qs.filter(visibility=visibility)
    if primary_lang:
        qs = qs.filter(primary_lang=primary_lang)
    if taxonomy_code:
        code_clean = taxonomy_code.strip().lower()
        qs = qs.filter(taxonomy_nodes__code=code_clean) | qs.filter(taxonomy_nodes__slug=code_clean)
        qs = qs.distinct()
    return list(qs)


@router.post("/books", response={201: SourceBookOut, 422: ProblemDetail})
def create_book(request: HttpRequest, payload: SourceBookIn):
    try:
        validate_book_license_visibility(payload.license, payload.visibility)
        book = SourceBook(
            slug=payload.slug,
            title=payload.title,
            subtitle=payload.subtitle,
            authors=payload.authors,
            publisher=payload.publisher,
            edition=payload.edition,
            publication_year=payload.publication_year,
            isbn=payload.isbn,
            primary_lang=payload.primary_lang,
            languages=payload.languages or [payload.primary_lang],
            license=payload.license,
            visibility=payload.visibility,
            metadata=payload.metadata,
            created_by=request.auth if getattr(request.auth, "is_authenticated", False) else None,
        )
        book.full_clean()
        book.save()
    except (DjangoValidationError, IntegrityError) as exc:
        _raise_422(exc)

    if payload.taxonomy_codes:
        nodes = resolve_taxonomy_nodes_by_codes(payload.taxonomy_codes)
        book.taxonomy_nodes.set(nodes)

    return 201, SourceBook.objects.prefetch_related("taxonomy_nodes").get(id=book.id)


@router.get("/books/{book_id}", response={200: SourceBookDetailOut, 404: ProblemDetail})
def get_book(request: HttpRequest, book_id: UUID):
    book = get_object_or_404(SourceBook.objects.prefetch_related("taxonomy_nodes"), id=book_id)
    latest_job = book.import_jobs.select_related("book").first()
    return {
        "id": book.id,
        "slug": book.slug,
        "title": book.title,
        "subtitle": book.subtitle,
        "authors": book.authors,
        "publisher": book.publisher,
        "edition": book.edition,
        "publication_year": book.publication_year,
        "isbn": book.isbn,
        "primary_lang": book.primary_lang,
        "languages": book.languages,
        "page_count": book.page_count,
        "license": book.license,
        "visibility": book.visibility,
        "status": book.status,
        "metadata": book.metadata,
        "taxonomy_node_ids": [n.id for n in book.taxonomy_nodes.all()],
        "created_at": book.created_at,
        "updated_at": book.updated_at,
        "chapter_count": book.chapters.count(),
        "chunk_count": book.topic_chunks.count(),
        "latest_import_job": latest_job,
    }


@router.patch(
    "/books/{book_id}", response={200: SourceBookOut, 404: ProblemDetail, 422: ProblemDetail}
)
def patch_book(request: HttpRequest, book_id: UUID, payload: SourceBookPatch):
    book = get_object_or_404(SourceBook, id=book_id)
    data = payload.model_dump(exclude_unset=True)
    taxonomy_codes = data.pop("taxonomy_codes", None)

    new_license = data.get("license", book.license)
    new_visibility = data.get("visibility", book.visibility)
    try:
        validate_book_license_visibility(new_license, new_visibility)
        for key, value in data.items():
            setattr(book, key, value)
        book.full_clean()
        book.save()
    except (DjangoValidationError, IntegrityError) as exc:
        _raise_422(exc)

    if taxonomy_codes is not None:
        nodes = resolve_taxonomy_nodes_by_codes(taxonomy_codes)
        book.taxonomy_nodes.set(nodes)

    if "visibility" in data or taxonomy_codes is not None:
        sync_book_denormalized_fields(book)

    return SourceBook.objects.prefetch_related("taxonomy_nodes").get(id=book.id)


@router.delete("/books/{book_id}", response={200: SourceBookOut, 404: ProblemDetail})
def archive_book(request: HttpRequest, book_id: UUID):
    book = get_object_or_404(SourceBook, id=book_id)
    book.status = SourceBook.Status.ARCHIVED
    book.visibility = SourceBook.Visibility.INTERNAL_ONLY
    book.save(update_fields=["status", "visibility", "updated_at"])
    sync_book_denormalized_fields(book)
    return SourceBook.objects.prefetch_related("taxonomy_nodes").get(id=book.id)


# ---------------------------------------------------------------------------
# 3. Book Chapters CRUD
# ---------------------------------------------------------------------------


@router.get("/books/{book_id}/chapters", response=list[BookChapterOut])
def list_chapters(request: HttpRequest, book_id: UUID):
    book = get_object_or_404(SourceBook, id=book_id)
    return list(book.chapters.all())


@router.post("/books/{book_id}/chapters", response={201: BookChapterOut, 422: ProblemDetail})
def create_chapter(request: HttpRequest, book_id: UUID, payload: BookChapterIn):
    book = get_object_or_404(SourceBook, id=book_id)
    try:
        chapter = BookChapter(book=book, **payload.model_dump())
        chapter.full_clean()
        chapter.save()
    except (DjangoValidationError, IntegrityError) as exc:
        _raise_422(exc)
    return 201, chapter


@router.patch(
    "/chapters/{chapter_id}", response={200: BookChapterOut, 404: ProblemDetail, 422: ProblemDetail}
)
def patch_chapter(request: HttpRequest, chapter_id: UUID, payload: BookChapterPatch):
    chapter = get_object_or_404(BookChapter, id=chapter_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(chapter, key, value)
    try:
        chapter.full_clean()
        chapter.save()
    except (DjangoValidationError, IntegrityError) as exc:
        _raise_422(exc)
    return chapter


@router.delete("/chapters/{chapter_id}", response={204: None, 404: ProblemDetail})
def delete_chapter(request: HttpRequest, chapter_id: UUID):
    chapter = get_object_or_404(BookChapter, id=chapter_id)
    chapter.delete()
    return 204, None


# ---------------------------------------------------------------------------
# 4. Topic Chunks CRUD
# ---------------------------------------------------------------------------


@router.get("/books/{book_id}/chunks", response=list[TopicChunkOut])
def list_chunks(
    request: HttpRequest,
    book_id: UUID,
    chapter_id: UUID | None = None,
    status: str | None = None,
    language: str | None = None,
):
    book = get_object_or_404(SourceBook, id=book_id)
    qs = book.topic_chunks.all()
    if chapter_id is not None:
        qs = qs.filter(chapter_id=chapter_id)
    if status:
        qs = qs.filter(status=status)
    if language:
        qs = qs.filter(language=language)
    return list(qs)


@router.post("/books/{book_id}/chunks", response={201: TopicChunkOut, 422: ProblemDetail})
def create_chunk(request: HttpRequest, book_id: UUID, payload: TopicChunkIn):
    book = get_object_or_404(SourceBook.objects.prefetch_related("taxonomy_nodes"), id=book_id)
    chapter = None
    if payload.chapter_id is not None:
        chapter = get_object_or_404(BookChapter, id=payload.chapter_id, book=book)

    blocks, signals = extract_blocks_and_signals(payload.body_markdown)
    merged_meta = dict(payload.metadata or {})
    merged_meta["formula_count"] = signals["formula_count"]
    merged_meta["diagram_count"] = signals["diagram_count"]
    board_id, class_level_id, subject_id = extract_primary_taxonomy_ids(book.taxonomy_nodes.all())

    try:
        chunk = TopicChunk(
            book=book,
            chapter=chapter,
            slug=payload.slug,
            sort_order=payload.sort_order,
            version=1,
            title_en=payload.title_en,
            title_hi=payload.title_hi,
            heading_path=payload.heading_path,
            page_start=payload.page_start,
            page_end=payload.page_end,
            language=payload.language,
            body_markdown=payload.body_markdown,
            blocks=blocks,
            metadata=merged_meta,
            search_aliases=payload.search_aliases,
            visibility=book.visibility,
            board_id=board_id,
            class_level_id=class_level_id,
            subject_id=subject_id,
            difficulty=payload.difficulty,
            has_formulas=signals["has_formulas"],
            has_examples=signals["has_examples"],
            status=payload.status,
        )
        chunk.full_clean()
        chunk.save()
    except (DjangoValidationError, IntegrityError) as exc:
        _raise_422(exc)

    return 201, chunk


@router.get("/chunks/{chunk_id}", response={200: TopicChunkOut, 404: ProblemDetail})
def get_chunk(request: HttpRequest, chunk_id: UUID):
    return get_object_or_404(TopicChunk, id=chunk_id)


@router.patch(
    "/chunks/{chunk_id}", response={200: TopicChunkOut, 404: ProblemDetail, 422: ProblemDetail}
)
def patch_chunk(request: HttpRequest, chunk_id: UUID, payload: TopicChunkPatch):
    chunk = get_object_or_404(TopicChunk, id=chunk_id)
    data = payload.model_dump(exclude_unset=True)
    if "chapter_id" in data and data["chapter_id"] is not None:
        get_object_or_404(BookChapter, id=data["chapter_id"], book=chunk.book)
    try:
        updated = update_topic_chunk(chunk, **data)
    except (DjangoValidationError, IntegrityError) as exc:
        _raise_422(exc)
    return updated


@router.delete("/chunks/{chunk_id}", response={200: TopicChunkOut, 404: ProblemDetail})
def archive_chunk(request: HttpRequest, chunk_id: UUID):
    from core.caching import bump_search_cache_generation

    chunk = get_object_or_404(TopicChunk, id=chunk_id)
    chunk.status = TopicChunk.Status.ARCHIVED
    chunk.save(update_fields=["status", "updated_at"])
    bump_search_cache_generation()
    return chunk


# ---------------------------------------------------------------------------
# 5. Metadata Enrichment, Manual Override & Verification (Slice 003)
# ---------------------------------------------------------------------------


@router.patch(
    "/chunks/{chunk_id}/metadata",
    response={200: TopicChunkOut, 404: ProblemDetail, 422: ProblemDetail},
)
def patch_chunk_metadata(
    request: HttpRequest,
    chunk_id: UUID,
    payload: ChunkMetadataPatchIn,
):
    chunk = get_object_or_404(TopicChunk.objects.select_related("book"), id=chunk_id)
    try:
        updated = override_chunk_metadata(
            chunk,
            keywords=payload.keywords,
            concepts=payload.concepts,
            summary_en=payload.summary_en,
            summary_hi=payload.summary_hi,
            syllabus_codes=payload.syllabus_codes,
            search_aliases=payload.search_aliases,
            difficulty=payload.difficulty,
            tag_slugs=payload.tag_slugs,
            taxonomy_codes=payload.taxonomy_codes,
        )
    except (DjangoValidationError, IntegrityError) as exc:
        _raise_422(exc)
    return updated


@router.post(
    "/chunks/{chunk_id}/enrich",
    response={200: TopicChunkOut, 404: ProblemDetail},
)
def enrich_chunk_endpoint(
    request: HttpRequest,
    chunk_id: UUID,
    payload: EnrichRequestIn | None = None,
):
    from library.enrichment.metadata import enrich_topic_chunk
    from library.search.indexing import index_topic_chunk_record

    chunk = get_object_or_404(TopicChunk.objects.select_related("book"), id=chunk_id)
    force = payload.force if payload is not None else False
    enrich_topic_chunk(chunk, force=force)
    index_topic_chunk_record(
        chunk,
        compute_embedding=(chunk.status == TopicChunk.Status.VERIFIED),
    )
    return chunk


@router.post(
    "/chunks/{chunk_id}/verify",
    response={200: TopicChunkOut, 404: ProblemDetail, 422: ProblemDetail},
)
def verify_chunk_endpoint(
    request: HttpRequest,
    chunk_id: UUID,
    payload: VerifyChunkIn | None = None,
):
    chunk = get_object_or_404(TopicChunk.objects.select_related("book"), id=chunk_id)
    sync_index = payload.sync_index if payload is not None else True
    try:
        verified = verify_topic_chunk(chunk, sync_index=sync_index)
    except (DjangoValidationError, IntegrityError) as exc:
        _raise_422(exc)
    if not sync_index:
        index_topic_chunk.delay(str(verified.id), True)
    return verified


@router.post(
    "/books/{book_id}/enrich",
    response={200: BookEnrichOut, 202: BookEnrichOut, 404: ProblemDetail},
)
def enrich_book_endpoint(
    request: HttpRequest,
    book_id: UUID,
    payload: BookEnrichIn | None = None,
):
    from ninja import Status

    book = get_object_or_404(SourceBook, id=book_id)
    force = payload.force if payload is not None else False
    sync = payload.sync if payload is not None else False

    if sync:
        result = enrich_book_chunks(str(book.id), force=force)
        return BookEnrichOut(
            book_id=book.id,
            chunks_enriched=result["chunks_enriched"],
            queued=False,
        )

    enrich_book_chunks.delay(str(book.id), force)
    return Status(
        202,
        BookEnrichOut(book_id=book.id, chunks_enriched=0, queued=True),
    )


# ---------------------------------------------------------------------------
# 6. Private Studio Search (includes internal_only & unverified drafts)
# ---------------------------------------------------------------------------


@router.get("/search", response={200: StudioSearchResponseOut, 400: ProblemDetail})
def studio_search(
    request: HttpRequest,
    q: str = "",
    board: str | None = None,
    class_level: str | None = None,
    subject: str | None = None,
    lang: str | None = None,
    content_lang: str | None = None,
    tags: str | None = None,
    difficulty: str | None = None,
    has_formulas: bool | None = None,
    has_examples: bool | None = None,
    visibility: str | None = None,
    status: str | None = None,
    mode: str | None = None,
    cursor: str | None = None,
    limit: int = 20,
) -> StudioSearchResponseOut:
    from core.i18n import resolve_requested_lang
    from core.pagination import decode_offset_cursor
    from library.search.base import SearchFilters
    from library.search.postgres import get_search_backend

    display_lang = resolve_requested_lang(request, lang if lang in {"en", "hi"} else None)
    offset = decode_offset_cursor(cursor)
    tag_list = [t.strip().lower() for t in tags.split(",") if t.strip()] if tags else []
    resolved_mode = mode if mode in {"keyword", "semantic", "hybrid"} else None

    page = get_search_backend().search(
        SearchFilters(
            query=q,
            scope="v1",
            board=board,
            class_level=class_level,
            subject=subject,
            display_lang=display_lang,
            content_lang=content_lang,
            tags=tag_list,
            difficulty=difficulty,
            has_formulas=has_formulas,
            has_examples=has_examples,
            mode=resolved_mode,  # type: ignore[arg-type]
            offset=offset,
            limit=limit,
            include_internal=True,
            visibility=visibility,
            status=status,
        )
    )
    return StudioSearchResponseOut(
        query=page.query,
        mode=page.mode,
        total_estimate=page.total_estimate,
        next_cursor=page.next_cursor,
        items=[
            StudioSearchCardOut(
                id=c.id,
                scope=c.scope,
                slug=c.slug,
                book_slug=c.book_slug,
                title=c.title,
                lang=c.lang,
                fallback=c.fallback,
                breadcrumb=c.breadcrumb,
                snippet=c.snippet,
                language=c.language,
                difficulty=c.difficulty,
                visibility=c.visibility,
                status=c.status,
                page_start=c.page_start,
                page_end=c.page_end,
                score=c.score,
            )
            for c in page.items
        ],
    )
