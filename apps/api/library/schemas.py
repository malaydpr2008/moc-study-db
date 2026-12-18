"""Pydantic schemas for Studio API (/api/studio/*)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from ninja import Schema
from pydantic import Field


class ImportJobOut(Schema):
    id: UUID
    book_id: UUID
    book_slug: str
    source_format: str
    status: str
    progress_items: int
    total_items: int
    warnings_count: int
    source_checksum: str
    error_log: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime

    @staticmethod
    def resolve_book_slug(obj: Any) -> str:
        return obj.book.slug


class SourceBookIn(Schema):
    slug: str = Field(..., min_length=1, max_length=160)
    title: str = Field(..., min_length=1, max_length=512)
    subtitle: str = ""
    authors: list[str] = Field(default_factory=list)
    publisher: str = ""
    edition: str = ""
    publication_year: int | None = None
    isbn: str = ""
    primary_lang: str = "eng"
    languages: list[str] = Field(default_factory=list)
    license: str = "copyrighted_internal"
    visibility: str = "internal_only"
    taxonomy_codes: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class SourceBookPatch(Schema):
    title: str | None = None
    subtitle: str | None = None
    authors: list[str] | None = None
    publisher: str | None = None
    edition: str | None = None
    publication_year: int | None = None
    isbn: str | None = None
    primary_lang: str | None = None
    languages: list[str] | None = None
    license: str | None = None
    visibility: str | None = None
    status: str | None = None
    taxonomy_codes: list[str] | None = None
    metadata: dict[str, Any] | None = None


class SourceBookOut(Schema):
    id: UUID
    slug: str
    title: str
    subtitle: str
    authors: list[str]
    publisher: str
    edition: str
    publication_year: int | None = None
    isbn: str
    primary_lang: str
    languages: list[str]
    page_count: int | None = None
    license: str
    visibility: str
    status: str
    metadata: dict[str, Any]
    taxonomy_node_ids: list[UUID]
    taxonomy_codes: list[str] = Field(default_factory=list)
    chapter_count: int = 0
    chunk_count: int = 0
    verified_chunk_count: int = 0
    created_at: datetime
    updated_at: datetime

    @staticmethod
    def resolve_taxonomy_node_ids(obj: Any) -> list[UUID]:
        if isinstance(obj, dict):
            return obj.get("taxonomy_node_ids", [])
        return [n.id for n in obj.taxonomy_nodes.all()]

    @staticmethod
    def resolve_taxonomy_codes(obj: Any) -> list[str]:
        if isinstance(obj, dict):
            return obj.get("taxonomy_codes", [])
        return [n.code for n in obj.taxonomy_nodes.all()]

    @staticmethod
    def resolve_chapter_count(obj: Any) -> int:
        if isinstance(obj, dict):
            return obj.get("chapter_count", 0)
        return obj.chapters.count()

    @staticmethod
    def resolve_chunk_count(obj: Any) -> int:
        if isinstance(obj, dict):
            return obj.get("chunk_count", 0)
        return obj.topic_chunks.exclude(status="archived").count()

    @staticmethod
    def resolve_verified_chunk_count(obj: Any) -> int:
        if isinstance(obj, dict):
            return obj.get("verified_chunk_count", 0)
        return obj.topic_chunks.filter(status="verified").count()


class SourceBookDetailOut(SourceBookOut):
    latest_import_job: ImportJobOut | None = None


class BookVerifyIn(Schema):
    status: str = "verified"
    reason: str = ""


class BookVisibilityIn(Schema):
    visibility: str
    confirm_copyright_override: bool = False
    reason: str = ""


class BookPageOut(Schema):
    id: UUID
    book_id: UUID
    page_number: int
    page_image_id: UUID | None = None
    page_image_url: str | None = None
    is_verified: bool


class BookChapterIn(Schema):
    chapter_number: str = ""
    slug: str = Field(..., min_length=1, max_length=160)
    title_en: str = ""
    title_hi: str = ""
    page_start: int | None = None
    page_end: int | None = None
    sort_order: int = 0
    summary: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class BookChapterPatch(Schema):
    chapter_number: str | None = None
    title_en: str | None = None
    title_hi: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    sort_order: int | None = None
    summary: str | None = None
    metadata: dict[str, Any] | None = None


class BookChapterOut(Schema):
    id: UUID
    book_id: UUID
    chapter_number: str
    slug: str
    title_en: str
    title_hi: str
    page_start: int | None = None
    page_end: int | None = None
    sort_order: int
    summary: str
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class TopicChunkIn(Schema):
    chapter_id: UUID | None = None
    slug: str = Field(..., min_length=1, max_length=160)
    sort_order: int = 0
    title_en: str = ""
    title_hi: str = ""
    heading_path: list[str] = Field(default_factory=list)
    page_start: int | None = None
    page_end: int | None = None
    language: str = "eng"
    body_markdown: str
    difficulty: str = ""
    search_aliases: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    status: str = "draft"


class TopicChunkPatch(Schema):
    chapter_id: UUID | None = None
    sort_order: int | None = None
    title_en: str | None = None
    title_hi: str | None = None
    heading_path: list[str] | None = None
    page_start: int | None = None
    page_end: int | None = None
    language: str | None = None
    body_markdown: str | None = None
    difficulty: str | None = None
    search_aliases: list[str] | None = None
    metadata: dict[str, Any] | None = None
    status: str | None = None
    expected_version: int | None = None
    reason: str = ""


class TopicChunkOut(Schema):
    id: UUID
    book_id: UUID
    chapter_id: UUID | None = None
    slug: str
    sort_order: int
    version: int
    title_en: str
    title_hi: str
    heading_path: list[str]
    page_start: int | None = None
    page_end: int | None = None
    language: str
    body_markdown: str
    blocks: list[dict[str, Any]]
    metadata: dict[str, Any]
    search_aliases: list[str]
    tag_slugs: list[str] = Field(default_factory=list)
    visibility: str
    board_id: UUID | None = None
    class_level_id: UUID | None = None
    subject_id: UUID | None = None
    difficulty: str
    has_formulas: bool
    has_examples: bool
    status: str
    created_at: datetime
    updated_at: datetime


class ChunkMetadataPatchIn(Schema):
    keywords: list[str] | None = None
    concepts: list[str] | None = None
    summary_en: str | None = None
    summary_hi: str | None = None
    syllabus_codes: list[str] | None = None
    search_aliases: list[str] | None = None
    difficulty: str | None = None
    tag_slugs: list[str] | None = None
    taxonomy_codes: list[str] | None = None
    expected_version: int | None = None
    reason: str = ""


class EnrichRequestIn(Schema):
    force: bool = False


class VerifyChunkIn(Schema):
    sync_index: bool = True
    reason: str = ""


class FlagChunkIn(Schema):
    reason: str = Field(..., min_length=1, max_length=255)


class ChunkSplitIn(Schema):
    expected_version: int | None = None
    left_body_markdown: str = Field(..., min_length=1)
    right_body_markdown: str = Field(..., min_length=1)
    left_title_en: str = ""
    left_title_hi: str = ""
    right_title_en: str = ""
    right_title_hi: str = ""
    reason: str = ""


class ChunkSplitOut(Schema):
    left_chunk: TopicChunkOut
    right_chunk: TopicChunkOut


class ChunkMergeIn(Schema):
    source_chunk_id: UUID
    expected_version: int | None = None
    merged_title_en: str | None = None
    merged_title_hi: str | None = None
    reason: str = ""


class ChunkMergeOut(Schema):
    merged_chunk: TopicChunkOut
    archived_chunk_id: UUID


class RevisionOut(Schema):
    id: UUID
    entity_type: str
    entity_id: UUID
    version: int
    diff: dict[str, Any]
    snapshot: dict[str, Any]
    edited_by_id: UUID | None = None
    edited_by_email: str | None = None
    reason: str
    created_at: datetime


class RevisionRollbackIn(Schema):
    expected_version: int | None = None
    reason: str = ""


class BookEnrichIn(Schema):
    force: bool = False
    sync: bool = False


class BookEnrichOut(Schema):
    book_id: UUID
    chunks_enriched: int
    queued: bool


class StudioSearchCardOut(Schema):
    id: UUID
    scope: str = "v1"
    slug: str
    book_slug: str
    title: str
    lang: str
    fallback: bool
    breadcrumb: list[str]
    snippet: str
    language: str
    difficulty: str
    visibility: str | None = None
    status: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    score: float


class StudioSearchResponseOut(Schema):
    query: str
    mode: str
    total_estimate: int
    next_cursor: str | None = None
    items: list[StudioSearchCardOut]
