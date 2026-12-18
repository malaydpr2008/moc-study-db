"""Pydantic v2 output schemas for Public V1 Search, Typeahead, and Source Library endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from ninja import Schema
from pydantic import Field


class SearchCardBadgesOut(Schema):
    has_formulas: bool = False
    has_examples: bool = False
    has_exercises: bool = False
    diagram_count: int = 0


class SearchResultCardOut(Schema):
    """Compact search card — NEVER includes full body_markdown or raw blocks."""

    id: UUID
    scope: Literal["v1", "v2"] = "v1"
    slug: str
    book_slug: str
    title: str
    lang: Literal["en", "hi"]
    fallback: bool
    breadcrumb: list[str]
    snippet: str
    language: str
    difficulty: str
    badges: SearchCardBadgesOut
    page_start: int | None = None
    page_end: int | None = None
    score: float


class FacetBucketOut(Schema):
    slug: str
    name: str
    count: int


class LanguageFacetOut(Schema):
    code: str
    count: int


class ScopeFacetOut(Schema):
    v1: int = 0
    v2: int = 0


class SearchFacetsOut(Schema):
    subjects: list[FacetBucketOut] = Field(default_factory=list)
    classes: list[FacetBucketOut] = Field(default_factory=list)
    boards: list[FacetBucketOut] = Field(default_factory=list)
    languages: list[LanguageFacetOut] = Field(default_factory=list)
    scope: ScopeFacetOut = Field(default_factory=ScopeFacetOut)


class SearchResponseOut(Schema):
    query: str
    mode: Literal["keyword", "semantic", "hybrid"]
    total_estimate: int
    next_cursor: str | None = None
    facets: SearchFacetsOut
    items: list[SearchResultCardOut]


class SuggestItemOut(Schema):
    id: UUID
    slug: str
    kind: Literal["topic", "book", "course"]
    title: str
    breadcrumb: list[str]


class SuggestResponseOut(Schema):
    query: str
    items: list[SuggestItemOut]


class PublicBookCardOut(Schema):
    id: UUID
    slug: str
    title: str
    subtitle: str
    authors: list[str]
    publisher: str
    edition: str
    publication_year: int | None = None
    primary_lang: str
    languages: list[str]
    page_count: int | None = None
    license: str
    breadcrumb: list[str]
    chapter_count: int
    verified_topic_count: int
    updated_at: datetime


class BookFacetsOut(Schema):
    boards: list[FacetBucketOut] = Field(default_factory=list)
    classes: list[FacetBucketOut] = Field(default_factory=list)
    subjects: list[FacetBucketOut] = Field(default_factory=list)
    languages: list[LanguageFacetOut] = Field(default_factory=list)
    licenses: list[LanguageFacetOut] = Field(default_factory=list)


class PublicBookListOut(Schema):
    total: int
    next_cursor: str | None = None
    facets: BookFacetsOut
    items: list[PublicBookCardOut]


class PublicChapterSummaryOut(Schema):
    id: UUID
    chapter_number: str
    slug: str
    title: str
    title_en: str
    title_hi: str
    lang: Literal["en", "hi"]
    fallback: bool
    page_start: int | None = None
    page_end: int | None = None
    sort_order: int
    summary: str
    verified_topic_count: int


class PublicBookDetailOut(Schema):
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
    breadcrumb: list[str]
    chapters: list[PublicChapterSummaryOut]
    updated_at: datetime


class PublicTopicSummaryOut(Schema):
    id: UUID
    slug: str
    title: str
    lang: Literal["en", "hi"]
    fallback: bool
    sort_order: int
    page_start: int | None = None
    page_end: int | None = None
    language: str
    difficulty: str
    badges: SearchCardBadgesOut
    summary: str


class PublicChapterDetailOut(Schema):
    id: UUID
    book_slug: str
    chapter_number: str
    slug: str
    title: str
    title_en: str
    title_hi: str
    lang: Literal["en", "hi"]
    fallback: bool
    page_start: int | None = None
    page_end: int | None = None
    summary: str
    topics: list[PublicTopicSummaryOut]


class PublicTopicDetailOut(Schema):
    id: UUID
    book_slug: str
    chapter_slug: str | None = None
    slug: str
    version: int
    title: str
    title_en: str
    title_hi: str
    lang: Literal["en", "hi"]
    fallback: bool
    heading_path: list[str]
    page_start: int | None = None
    page_end: int | None = None
    language: str
    difficulty: str
    body_markdown: str
    blocks: list[dict[str, Any]]
    metadata: dict[str, Any]
    search_aliases: list[str]
    tags: list[str]
    breadcrumb: list[str]
    license: str
    updated_at: datetime


class RelatedTopicsResponseOut(Schema):
    topic_id: UUID
    items: list[SearchResultCardOut]
