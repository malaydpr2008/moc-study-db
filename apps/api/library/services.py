"""Domain service helpers for V1 Source Library guardrails, denormalization, and editorial operations."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, Q
from django.http import HttpRequest
from django.utils.text import slugify

from accounts.audit import record_audit_log
from core.caching import bump_search_cache_generation
from core.models import Revision
from core.revisions import record_topic_chunk_revision, serialize_topic_chunk_snapshot
from library.models import SourceBook, TopicChunk
from taxonomy.models import Tag, TaxonomyNode


class ConflictError(Exception):
    """Raised when optimistic concurrency expected_version does not match current chunk.version."""


def validate_book_license_visibility(
    license_value: str,
    visibility_value: str,
) -> None:
    """Enforce Constitution Principle III: copyrighted_internal books can NEVER be public_open."""
    if (
        license_value == SourceBook.License.COPYRIGHTED_INTERNAL
        and visibility_value == SourceBook.Visibility.PUBLIC_OPEN
    ):
        raise ValidationError(
            {"visibility": "Copyrighted internal books cannot be set to public_open. Update the book license first."}
        )


def resolve_taxonomy_nodes_by_codes(codes: Iterable[str]) -> list[TaxonomyNode]:
    """Resolve TaxonomyNode records by `code` (preferred) with `slug` fallback."""
    cleaned = [c.strip().lower() for c in codes if c and c.strip()]
    if not cleaned:
        return []
    nodes = list(TaxonomyNode.objects.filter(Q(code__in=cleaned) | Q(slug__in=cleaned)).distinct())
    return nodes


def extract_primary_taxonomy_ids(
    nodes: Iterable[TaxonomyNode],
) -> tuple[uuid.UUID | None, uuid.UUID | None, uuid.UUID | None]:
    """Extract (board_id, class_level_id, subject_id) from a collection of TaxonomyNodes."""
    board_id: uuid.UUID | None = None
    class_level_id: uuid.UUID | None = None
    subject_id: uuid.UUID | None = None

    for node in nodes:
        if node.kind == TaxonomyNode.Kind.BOARD and board_id is None:
            board_id = node.id
        elif node.kind == TaxonomyNode.Kind.CLASS_LEVEL and class_level_id is None:
            class_level_id = node.id
        elif node.kind == TaxonomyNode.Kind.SUBJECT and subject_id is None:
            subject_id = node.id
    return board_id, class_level_id, subject_id


def sync_book_denormalized_fields(book: SourceBook) -> int:
    """Synchronize visibility, board_id, class_level_id, and subject_id onto all child TopicChunks."""
    nodes = list(book.taxonomy_nodes.all())
    board_id, class_level_id, subject_id = extract_primary_taxonomy_ids(nodes)
    updated = TopicChunk.objects.filter(book=book).update(
        visibility=book.visibility,
        board_id=board_id,
        class_level_id=class_level_id,
        subject_id=subject_id,
    )
    bump_search_cache_generation()
    return updated


def _ensure_initial_revision(chunk: TopicChunk, actor: Any = None) -> None:
    """Ensure v1 baseline Revision exists before recording subsequent edits."""
    if not Revision.objects.filter(
        entity_type=Revision.EntityType.TOPIC_CHUNK,
        entity_id=chunk.id,
    ).exists():
        record_topic_chunk_revision(
            chunk=chunk,
            before_snapshot=None,
            edited_by=actor,
            reason="Initial version",
        )


def _check_expected_version(chunk: TopicChunk, expected_version: int | None) -> None:
    if expected_version is not None and chunk.version != expected_version:
        raise ConflictError(
            f"Version conflict: expected version {expected_version}, but current version is {chunk.version}. Refresh and retry."
        )


@transaction.atomic
def update_topic_chunk(
    chunk: TopicChunk,
    *,
    expected_version: int | None = None,
    edited_by: Any = None,
    reason: str = "",
    **fields: Any,
) -> TopicChunk:
    """Update a TopicChunk, atomically incrementing `version`, recording a Revision, and refreshing signals."""
    from library.ingestion.splitter import extract_blocks_and_signals

    chunk = TopicChunk.objects.select_for_update().get(pk=chunk.pk)
    _check_expected_version(chunk, expected_version)
    _ensure_initial_revision(chunk, edited_by)
    before_snapshot = serialize_topic_chunk_snapshot(chunk)

    tag_ids = fields.pop("tag_ids", None)
    taxonomy_node_ids = fields.pop("taxonomy_node_ids", None)

    for key, value in fields.items():
        setattr(chunk, key, value)

    if "body_markdown" in fields:
        blocks, signals = extract_blocks_and_signals(chunk.body_markdown)
        chunk.blocks = blocks
        chunk.has_formulas = signals["has_formulas"]
        chunk.has_examples = signals["has_examples"]
        merged_meta = dict(chunk.metadata or {})
        merged_meta["formula_count"] = signals["formula_count"]
        merged_meta["diagram_count"] = signals["diagram_count"]
        chunk.metadata = merged_meta

    chunk.version = F("version") + 1
    chunk.save()
    chunk.refresh_from_db()

    if tag_ids is not None:
        chunk.tags.set(tag_ids)
    if taxonomy_node_ids is not None:
        chunk.taxonomy_nodes.set(taxonomy_node_ids)

    record_topic_chunk_revision(
        chunk=chunk,
        before_snapshot=before_snapshot,
        edited_by=edited_by,
        reason=reason or "Edited topic chunk",
    )

    from library.search.indexing import index_topic_chunk_record

    index_topic_chunk_record(chunk, compute_embedding=False)
    if chunk.status == TopicChunk.Status.VERIFIED or "status" in fields:
        bump_search_cache_generation()

    return chunk


@transaction.atomic
def override_chunk_metadata(
    chunk: TopicChunk,
    *,
    keywords: list[str] | None = None,
    concepts: list[str] | None = None,
    summary_en: str | None = None,
    summary_hi: str | None = None,
    syllabus_codes: list[str] | None = None,
    search_aliases: list[str] | None = None,
    difficulty: str | None = None,
    tag_slugs: list[str] | None = None,
    taxonomy_codes: list[str] | None = None,
    expected_version: int | None = None,
    edited_by: Any = None,
    reason: str = "",
) -> TopicChunk:
    """Apply manual editorial metadata overrides and protect edited fields from auto re-enrichment."""
    from library.enrichment.metadata import MANUAL_OVERRIDES_KEY
    from library.search.indexing import index_topic_chunk_record

    chunk = TopicChunk.objects.select_for_update().get(pk=chunk.pk)
    _check_expected_version(chunk, expected_version)
    _ensure_initial_revision(chunk, edited_by)
    before_snapshot = serialize_topic_chunk_snapshot(chunk)

    meta = dict(chunk.metadata or {})
    overrides = set(meta.get(MANUAL_OVERRIDES_KEY) or [])

    meta_updates = {
        "keywords": keywords,
        "concepts": concepts,
        "summary_en": summary_en,
        "summary_hi": summary_hi,
        "syllabus_codes": syllabus_codes,
    }
    for key, val in meta_updates.items():
        if val is not None:
            meta[key] = val
            overrides.add(key)

    if search_aliases is not None:
        chunk.search_aliases = [a.strip().lower() for a in search_aliases if a and a.strip()]
        overrides.add("search_aliases")

    if difficulty is not None:
        if difficulty and difficulty not in TopicChunk.Difficulty.values:
            raise ValidationError({"difficulty": f"Invalid difficulty: {difficulty!r}"})
        chunk.difficulty = difficulty
        overrides.add("difficulty")

    if overrides:
        meta[MANUAL_OVERRIDES_KEY] = sorted(overrides)
    chunk.metadata = meta

    if taxonomy_codes is not None:
        nodes = resolve_taxonomy_nodes_by_codes(taxonomy_codes)
        board_id, class_level_id, subject_id = extract_primary_taxonomy_ids(nodes)
        chunk.board_id = board_id
        chunk.class_level_id = class_level_id
        chunk.subject_id = subject_id
        chunk.taxonomy_nodes.set(nodes)

    if tag_slugs is not None:
        cleaned_slugs = [s.strip().lower() for s in tag_slugs if s and s.strip()]
        tags = list(Tag.objects.filter(slug__in=cleaned_slugs, is_active=True))
        chunk.tags.set(tags)
        chunk.tag_slugs = sorted({t.slug for t in tags})

    chunk.version = F("version") + 1
    chunk.save()
    chunk.refresh_from_db()

    record_topic_chunk_revision(
        chunk=chunk,
        before_snapshot=before_snapshot,
        edited_by=edited_by,
        reason=reason or "Updated chunk metadata",
    )

    is_verified = chunk.status == TopicChunk.Status.VERIFIED
    index_topic_chunk_record(chunk, compute_embedding=is_verified)
    if is_verified:
        bump_search_cache_generation()
    return chunk


@transaction.atomic
def verify_topic_chunk(
    chunk: TopicChunk,
    *,
    sync_index: bool = True,
    actor: Any = None,
    reason: str = "",
    request: HttpRequest | None = None,
) -> TopicChunk:
    """Validate required fields, mark TopicChunk verified, record Revision + AuditLog, and refresh index."""
    from library.search.indexing import index_topic_chunk_record

    chunk = TopicChunk.objects.select_for_update().select_related("book").get(pk=chunk.pk)

    if not (chunk.title_en.strip() or chunk.title_hi.strip()):
        raise ValidationError({"title": "A verified topic must have title_en or title_hi."})
    if not (chunk.language or "").strip():
        raise ValidationError({"language": "A verified topic must specify language."})
    if not (chunk.body_markdown or "").strip():
        raise ValidationError({"body_markdown": "A verified topic must have body_markdown."})

    _ensure_initial_revision(chunk, actor)
    before_snapshot = serialize_topic_chunk_snapshot(chunk)
    previous_status = chunk.status

    chunk.status = TopicChunk.Status.VERIFIED
    chunk.visibility = chunk.book.visibility
    chunk.version = F("version") + 1
    chunk.save(update_fields=["status", "visibility", "version", "updated_at"])
    chunk.refresh_from_db()

    record_topic_chunk_revision(
        chunk=chunk,
        before_snapshot=before_snapshot,
        edited_by=actor,
        reason=reason or "Marked verified",
    )
    record_audit_log(
        actor=actor,
        action="chunk.verified",
        target_type="topic_chunk",
        target_id=chunk.id,
        metadata={
            "book_id": str(chunk.book_id),
            "slug": chunk.slug,
            "previous_status": previous_status,
            "new_status": chunk.status,
            "version": chunk.version,
        },
        request=request,
    )

    index_topic_chunk_record(chunk, compute_embedding=sync_index)
    bump_search_cache_generation()
    return chunk


@transaction.atomic
def flag_topic_chunk(
    chunk: TopicChunk,
    *,
    reason: str,
    actor: Any = None,
    request: HttpRequest | None = None,
) -> TopicChunk:
    """Flag a TopicChunk as needs_review (allowed for Reviewers, Ingestion Operators, Super Admins)."""
    from library.search.indexing import index_topic_chunk_record

    chunk = TopicChunk.objects.select_for_update().select_related("book").get(pk=chunk.pk)
    _ensure_initial_revision(chunk, actor)
    before_snapshot = serialize_topic_chunk_snapshot(chunk)
    previous_status = chunk.status

    chunk.status = TopicChunk.Status.NEEDS_REVIEW
    chunk.version = F("version") + 1
    chunk.save(update_fields=["status", "version", "updated_at"])
    chunk.refresh_from_db()

    record_topic_chunk_revision(
        chunk=chunk,
        before_snapshot=before_snapshot,
        edited_by=actor,
        reason=f"Flagged needs review: {reason.strip()}"[:255],
    )
    record_audit_log(
        actor=actor,
        action="chunk.flagged",
        target_type="topic_chunk",
        target_id=chunk.id,
        metadata={
            "book_id": str(chunk.book_id),
            "slug": chunk.slug,
            "previous_status": previous_status,
            "reason": reason.strip(),
        },
        request=request,
    )

    index_topic_chunk_record(chunk, compute_embedding=False)
    bump_search_cache_generation()
    return chunk


@transaction.atomic
def verify_source_book(
    book: SourceBook,
    *,
    new_status: str = SourceBook.Status.VERIFIED,
    actor: Any = None,
    reason: str = "",
    request: HttpRequest | None = None,
) -> SourceBook:
    """Transition a SourceBook between in_review and verified, recording verified_by and AuditLog."""
    if new_status not in {SourceBook.Status.VERIFIED, SourceBook.Status.IN_REVIEW}:
        raise ValidationError({"status": "Status must be 'verified' or 'in_review'."})

    book = SourceBook.objects.select_for_update().get(pk=book.pk)
    previous_status = book.status
    book.status = new_status
    if new_status == SourceBook.Status.VERIFIED and actor is not None and getattr(actor, "is_authenticated", False):
        book.verified_by = actor
    book.save(update_fields=["status", "verified_by", "updated_at"])

    bump_search_cache_generation()
    record_audit_log(
        actor=actor,
        action="book.verified" if new_status == SourceBook.Status.VERIFIED else "book.status_changed",
        target_type="source_book",
        target_id=book.id,
        metadata={
            "slug": book.slug,
            "previous_status": previous_status,
            "new_status": new_status,
            "reason": reason.strip(),
        },
        request=request,
    )
    return book


@transaction.atomic
def change_book_visibility(
    book: SourceBook,
    *,
    visibility: str,
    confirm_copyright_override: bool = False,
    actor: Any = None,
    reason: str = "",
    request: HttpRequest | None = None,
) -> SourceBook:
    """Super-Admin-only book visibility transition with copyright guard, chunk sync, and AuditLog."""
    if visibility not in SourceBook.Visibility.values:
        raise ValidationError({"visibility": f"Invalid visibility: {visibility!r}"})

    book = SourceBook.objects.select_for_update().get(pk=book.pk)
    validate_book_license_visibility(
        book.license,
        visibility,
    )
    previous_visibility = book.visibility
    book.visibility = visibility
    book.save(update_fields=["visibility", "updated_at"])
    synced_chunks = sync_book_denormalized_fields(book)

    record_audit_log(
        actor=actor,
        action="book.visibility_changed",
        target_type="source_book",
        target_id=book.id,
        metadata={
            "slug": book.slug,
            "license": book.license,
            "previous_visibility": previous_visibility,
            "new_visibility": visibility,
            "confirm_copyright_override": confirm_copyright_override,
            "synced_chunks": synced_chunks,
            "reason": reason.strip(),
        },
        request=request,
    )
    return book


def _unique_chunk_slug(book: SourceBook, base_title: str, fallback_slug: str) -> str:
    base = slugify(base_title or fallback_slug)[:140] or "topic"
    candidate = base
    suffix = 2
    while TopicChunk.objects.filter(book=book, slug=candidate).exists():
        candidate = f"{base}-{suffix}"[:160]
        suffix += 1
    return candidate


@transaction.atomic
def split_topic_chunk(
    chunk: TopicChunk,
    *,
    left_body_markdown: str,
    right_body_markdown: str,
    left_title_en: str = "",
    left_title_hi: str = "",
    right_title_en: str = "",
    right_title_hi: str = "",
    expected_version: int | None = None,
    actor: Any = None,
    reason: str = "",
    request: HttpRequest | None = None,
) -> tuple[TopicChunk, TopicChunk]:
    """Atomically split a TopicChunk into two consecutively ordered chunks in the same chapter."""
    from library.ingestion.splitter import extract_blocks_and_signals
    from library.search.indexing import index_topic_chunk_record

    left_body = left_body_markdown.strip()
    right_body = right_body_markdown.strip()
    if not left_body or not right_body:
        raise ValidationError("Both left and right split bodies must be non-empty.")

    chunk = TopicChunk.objects.select_for_update(of=("self",)).select_related("book", "chapter").get(pk=chunk.pk)
    _check_expected_version(chunk, expected_version)
    _ensure_initial_revision(chunk, actor)
    before_snapshot = serialize_topic_chunk_snapshot(chunk)

    # Shift subsequent siblings in the same chapter/book by +1 to make room at sort_order + 1
    siblings_qs = TopicChunk.objects.select_for_update().filter(
        book=chunk.book,
        chapter=chunk.chapter,
        sort_order__gt=chunk.sort_order,
    )
    siblings_qs.update(sort_order=F("sort_order") + 1)

    # Update left chunk
    left_blocks, left_signals = extract_blocks_and_signals(left_body)
    left_meta = dict(chunk.metadata or {})
    left_meta["formula_count"] = left_signals["formula_count"]
    left_meta["diagram_count"] = left_signals["diagram_count"]

    if left_title_en.strip():
        chunk.title_en = left_title_en.strip()
    if left_title_hi.strip():
        chunk.title_hi = left_title_hi.strip()
    chunk.body_markdown = left_body
    chunk.blocks = left_blocks
    chunk.has_formulas = left_signals["has_formulas"]
    chunk.has_examples = left_signals["has_examples"]
    chunk.metadata = left_meta
    chunk.version = F("version") + 1
    chunk.save()
    chunk.refresh_from_db()

    # Create right chunk immediately after left chunk
    right_blocks, right_signals = extract_blocks_and_signals(right_body)
    right_meta = dict(chunk.metadata or {})
    right_meta["formula_count"] = right_signals["formula_count"]
    right_meta["diagram_count"] = right_signals["diagram_count"]

    resolved_right_en = right_title_en.strip() or (f"{chunk.title_en} (Part 2)" if chunk.title_en else "")
    resolved_right_hi = right_title_hi.strip() or (f"{chunk.title_hi} (भाग 2)" if chunk.title_hi else "")
    right_slug = _unique_chunk_slug(chunk.book, resolved_right_en or resolved_right_hi, f"{chunk.slug}-part-2")

    right_chunk = TopicChunk.objects.create(
        book=chunk.book,
        chapter=chunk.chapter,
        slug=right_slug,
        sort_order=chunk.sort_order + 1,
        version=1,
        title_en=resolved_right_en,
        title_hi=resolved_right_hi,
        heading_path=list(chunk.heading_path or []),
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        language=chunk.language,
        body_markdown=right_body,
        blocks=right_blocks,
        metadata=right_meta,
        search_aliases=list(chunk.search_aliases or []),
        tag_slugs=list(chunk.tag_slugs or []),
        visibility=chunk.book.visibility,
        board_id=chunk.board_id,
        class_level_id=chunk.class_level_id,
        subject_id=chunk.subject_id,
        difficulty=chunk.difficulty,
        has_formulas=right_signals["has_formulas"],
        has_examples=right_signals["has_examples"],
        status=TopicChunk.Status.DRAFT,
    )
    right_chunk.tags.set(chunk.tags.all())
    right_chunk.taxonomy_nodes.set(chunk.taxonomy_nodes.all())

    split_reason = reason.strip() or f"Split into {chunk.slug} and {right_chunk.slug}"
    record_topic_chunk_revision(
        chunk=chunk,
        before_snapshot=before_snapshot,
        edited_by=actor,
        reason=split_reason,
    )
    record_topic_chunk_revision(
        chunk=right_chunk,
        before_snapshot=None,
        edited_by=actor,
        reason=f"Created by split from {chunk.slug}",
    )
    record_audit_log(
        actor=actor,
        action="chunk.split",
        target_type="topic_chunk",
        target_id=chunk.id,
        metadata={
            "book_id": str(chunk.book_id),
            "left_chunk_id": str(chunk.id),
            "right_chunk_id": str(right_chunk.id),
            "reason": split_reason,
        },
        request=request,
    )

    index_topic_chunk_record(chunk, compute_embedding=(chunk.status == TopicChunk.Status.VERIFIED))
    index_topic_chunk_record(right_chunk, compute_embedding=False)
    bump_search_cache_generation()
    return chunk, right_chunk


@transaction.atomic
def merge_topic_chunks(
    target_chunk: TopicChunk,
    *,
    source_chunk_id: uuid.UUID,
    merged_title_en: str | None = None,
    merged_title_hi: str | None = None,
    expected_version: int | None = None,
    actor: Any = None,
    reason: str = "",
    request: HttpRequest | None = None,
) -> tuple[TopicChunk, TopicChunk]:
    """Merge the immediately next active sibling chunk into target_chunk, soft-archiving source_chunk."""
    from library.ingestion.splitter import extract_blocks_and_signals
    from library.search.indexing import index_topic_chunk_record

    target = TopicChunk.objects.select_for_update(of=("self",)).select_related("book", "chapter").get(pk=target_chunk.pk)
    _check_expected_version(target, expected_version)

    if target.status == TopicChunk.Status.ARCHIVED:
        raise ValidationError("Cannot merge into an archived chunk.")

    active_siblings = list(
        TopicChunk.objects.select_for_update()
        .filter(book=target.book, chapter=target.chapter)
        .exclude(status=TopicChunk.Status.ARCHIVED)
        .order_by("sort_order", "created_at")
    )
    target_idx = next((i for i, c in enumerate(active_siblings) if c.id == target.id), None)
    if target_idx is None or target_idx + 1 >= len(active_siblings):
        raise ValidationError("No immediately next active sibling chunk exists in this chapter.")

    next_sibling = active_siblings[target_idx + 1]
    if next_sibling.id != source_chunk_id:
        raise ValidationError(
            "Can only merge with the immediately next active sibling chunk in the same chapter."
        )

    _ensure_initial_revision(target, actor)
    _ensure_initial_revision(next_sibling, actor)
    target_before = serialize_topic_chunk_snapshot(target)
    source_before = serialize_topic_chunk_snapshot(next_sibling)

    combined_body = f"{target.body_markdown.rstrip()}\n\n{next_sibling.body_markdown.lstrip()}"
    blocks, signals = extract_blocks_and_signals(combined_body)

    # Combine page ranges
    starts = [p for p in (target.page_start, next_sibling.page_start) if p is not None]
    ends = [p for p in (target.page_end, next_sibling.page_end) if p is not None]
    target.page_start = min(starts) if starts else None
    target.page_end = max(ends) if ends else None

    # Merge titles if explicitly provided
    if merged_title_en is not None and merged_title_en.strip():
        target.title_en = merged_title_en.strip()
    if merged_title_hi is not None and merged_title_hi.strip():
        target.title_hi = merged_title_hi.strip()

    # Merge aliases, tags, and metadata lists
    merged_aliases = sorted({*(target.search_aliases or []), *(next_sibling.search_aliases or [])})
    merged_meta = dict(target.metadata or {})
    source_meta = dict(next_sibling.metadata or {})
    for list_key in ("keywords", "concepts", "syllabus_codes"):
        combined_list = list(dict.fromkeys([*(merged_meta.get(list_key) or []), *(source_meta.get(list_key) or [])]))
        if combined_list:
            merged_meta[list_key] = combined_list
    merged_meta["formula_count"] = signals["formula_count"]
    merged_meta["diagram_count"] = signals["diagram_count"]

    target.body_markdown = combined_body
    target.blocks = blocks
    target.has_formulas = signals["has_formulas"]
    target.has_examples = signals["has_examples"]
    target.search_aliases = merged_aliases
    target.metadata = merged_meta
    target.version = F("version") + 1
    target.save()
    target.refresh_from_db()

    all_tags = list({*target.tags.all(), *next_sibling.tags.all()})
    target.tags.set(all_tags)
    target.tag_slugs = sorted({t.slug for t in all_tags})
    target.save(update_fields=["tag_slugs"])

    # Soft-archive absorbed sibling chunk (Clarification #2)
    next_sibling.status = TopicChunk.Status.ARCHIVED
    next_sibling.version = F("version") + 1
    next_sibling.save(update_fields=["status", "version", "updated_at"])
    next_sibling.refresh_from_db()

    # Re-sequence active sibling sort orders contiguously
    remaining_active = [c for c in active_siblings if c.id != next_sibling.id]
    for idx, active_chunk in enumerate(remaining_active):
        if active_chunk.sort_order != idx:
            TopicChunk.objects.filter(pk=active_chunk.pk).update(sort_order=idx)
            if active_chunk.id == target.id:
                target.sort_order = idx

    merge_reason = reason.strip() or f"Merged chunk {next_sibling.slug} into {target.slug}"
    record_topic_chunk_revision(
        chunk=target,
        before_snapshot=target_before,
        edited_by=actor,
        reason=merge_reason,
    )
    record_topic_chunk_revision(
        chunk=next_sibling,
        before_snapshot=source_before,
        edited_by=actor,
        reason=f"Soft-archived after merge into {target.slug}",
    )
    record_audit_log(
        actor=actor,
        action="chunk.merged",
        target_type="topic_chunk",
        target_id=target.id,
        metadata={
            "book_id": str(target.book_id),
            "target_chunk_id": str(target.id),
            "archived_chunk_id": str(next_sibling.id),
            "reason": merge_reason,
        },
        request=request,
    )

    index_topic_chunk_record(target, compute_embedding=(target.status == TopicChunk.Status.VERIFIED))
    index_topic_chunk_record(next_sibling, compute_embedding=False)
    bump_search_cache_generation()
    return target, next_sibling


@transaction.atomic
def rollback_topic_chunk(
    chunk: TopicChunk,
    *,
    revision: Revision,
    expected_version: int | None = None,
    actor: Any = None,
    reason: str = "",
    request: HttpRequest | None = None,
) -> TopicChunk:
    """Restore a TopicChunk to a previous Revision snapshot as a new incremented version."""
    from library.ingestion.splitter import extract_blocks_and_signals
    from library.search.indexing import index_topic_chunk_record

    if revision.entity_type != Revision.EntityType.TOPIC_CHUNK or revision.entity_id != chunk.id:
        raise ValidationError("Revision does not belong to this topic chunk.")

    chunk = TopicChunk.objects.select_for_update().select_related("book").get(pk=chunk.pk)
    _check_expected_version(chunk, expected_version)
    before_snapshot = serialize_topic_chunk_snapshot(chunk)

    snap = revision.snapshot or {}
    chunk.title_en = snap.get("title_en", chunk.title_en)
    chunk.title_hi = snap.get("title_hi", chunk.title_hi)
    chunk.heading_path = snap.get("heading_path", chunk.heading_path)
    chunk.body_markdown = snap.get("body_markdown", chunk.body_markdown)
    chunk.page_start = snap.get("page_start", chunk.page_start)
    chunk.page_end = snap.get("page_end", chunk.page_end)
    chunk.language = snap.get("language", chunk.language)
    chunk.difficulty = snap.get("difficulty", chunk.difficulty)
    chunk.status = snap.get("status", chunk.status)
    chunk.metadata = dict(snap.get("metadata") or {})
    chunk.search_aliases = list(snap.get("search_aliases") or [])
    restored_tag_slugs = list(snap.get("tag_slugs") or [])

    blocks, signals = extract_blocks_and_signals(chunk.body_markdown)
    chunk.blocks = blocks
    chunk.has_formulas = signals["has_formulas"]
    chunk.has_examples = signals["has_examples"]
    chunk.version = F("version") + 1
    chunk.save()
    chunk.refresh_from_db()

    if restored_tag_slugs:
        tags = list(Tag.objects.filter(slug__in=restored_tag_slugs, is_active=True))
        chunk.tags.set(tags)
        chunk.tag_slugs = sorted({t.slug for t in tags})
        chunk.save(update_fields=["tag_slugs"])

    rollback_reason = reason.strip() or f"Rolled back to v{revision.version}"
    record_topic_chunk_revision(
        chunk=chunk,
        before_snapshot=before_snapshot,
        edited_by=actor,
        reason=rollback_reason,
    )
    record_audit_log(
        actor=actor,
        action="chunk.rolled_back",
        target_type="topic_chunk",
        target_id=chunk.id,
        metadata={
            "book_id": str(chunk.book_id),
            "restored_from_version": revision.version,
            "new_version": chunk.version,
            "reason": rollback_reason,
        },
        request=request,
    )

    index_topic_chunk_record(chunk, compute_embedding=(chunk.status == TopicChunk.Status.VERIFIED))
    bump_search_cache_generation()
    return chunk
