"""Domain service helpers for V1 Source Library guardrails, denormalization, and chunk edits."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, Q

from core.caching import bump_search_cache_generation
from library.models import SourceBook, TopicChunk
from taxonomy.models import Tag, TaxonomyNode


def validate_book_license_visibility(license_value: str, visibility_value: str) -> None:
    """Enforce Constitution Principle III: copyrighted_internal books can NEVER be public_open."""
    if (
        license_value == SourceBook.License.COPYRIGHTED_INTERNAL
        and visibility_value == SourceBook.Visibility.PUBLIC_OPEN
    ):
        raise ValidationError(
            {"visibility": "Copyrighted internal books cannot be set to public_open."}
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


@transaction.atomic
def update_topic_chunk(chunk: TopicChunk, **fields: Any) -> TopicChunk:
    """Update a TopicChunk, atomically incrementing `version` and refreshing structural signals."""
    from library.ingestion.splitter import extract_blocks_and_signals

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
) -> TopicChunk:
    """Apply manual editorial metadata overrides and protect edited fields from auto re-enrichment."""
    from library.enrichment.metadata import MANUAL_OVERRIDES_KEY
    from library.search.indexing import index_topic_chunk_record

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

    chunk.version = F("version") + 1
    chunk.save()
    chunk.refresh_from_db()

    is_verified = chunk.status == TopicChunk.Status.VERIFIED
    index_topic_chunk_record(chunk, compute_embedding=is_verified)
    if is_verified:
        bump_search_cache_generation()
    return chunk


@transaction.atomic
def verify_topic_chunk(chunk: TopicChunk, *, sync_index: bool = True) -> TopicChunk:
    """Validate required fields, mark TopicChunk verified, and refresh search + semantic index."""
    from library.search.indexing import index_topic_chunk_record

    if not (chunk.title_en.strip() or chunk.title_hi.strip()):
        raise ValidationError({"title": "A verified topic must have title_en or title_hi."})
    if not (chunk.language or "").strip():
        raise ValidationError({"language": "A verified topic must specify language."})
    if not (chunk.body_markdown or "").strip():
        raise ValidationError({"body_markdown": "A verified topic must have body_markdown."})

    chunk.status = TopicChunk.Status.VERIFIED
    chunk.visibility = chunk.book.visibility
    chunk.save(update_fields=["status", "visibility", "updated_at"])

    index_topic_chunk_record(chunk, compute_embedding=sync_index)
    bump_search_cache_generation()
    return chunk
