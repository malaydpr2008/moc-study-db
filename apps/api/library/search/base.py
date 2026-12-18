"""Pluggable SearchBackend interface and typed search/suggest/related DTOs."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

SearchMode = Literal["keyword", "semantic", "hybrid"]
SearchScope = Literal["v1", "v2", "all"]


@dataclass(slots=True)
class SearchFilters:
    query: str = ""
    scope: SearchScope = "all"
    board: str | None = None
    class_level: str | None = None
    subject: str | None = None
    display_lang: Literal["en", "hi"] = "en"
    content_lang: str | None = None
    tags: list[str] = field(default_factory=list)
    difficulty: str | None = None
    has_formulas: bool | None = None
    has_examples: bool | None = None
    mode: SearchMode | None = None
    offset: int = 0
    limit: int = 20
    # Internal Studio-only flags (NEVER enabled on public /api/v1/* endpoints)
    include_internal: bool = False
    visibility: str | None = None
    status: str | None = None


@dataclass(slots=True)
class SearchCardBadges:
    has_formulas: bool = False
    has_examples: bool = False
    has_exercises: bool = False
    diagram_count: int = 0


@dataclass(slots=True)
class SearchCard:
    id: UUID
    scope: Literal["v1", "v2"]
    slug: str
    book_slug: str
    title: str
    lang: Literal["en", "hi"]
    fallback: bool
    breadcrumb: list[str]
    snippet: str
    language: str
    difficulty: str
    badges: SearchCardBadges
    page_start: int | None
    page_end: int | None
    score: float
    visibility: str | None = None
    status: str | None = None


@dataclass(slots=True)
class FacetBucket:
    slug: str
    name: str
    count: int


@dataclass(slots=True)
class LanguageFacet:
    code: str
    count: int


@dataclass(slots=True)
class SearchFacets:
    subjects: list[FacetBucket] = field(default_factory=list)
    classes: list[FacetBucket] = field(default_factory=list)
    boards: list[FacetBucket] = field(default_factory=list)
    languages: list[LanguageFacet] = field(default_factory=list)
    scope: dict[str, int] = field(default_factory=lambda: {"v1": 0, "v2": 0})


@dataclass(slots=True)
class SearchResultPage:
    query: str
    mode: SearchMode
    total_estimate: int
    next_cursor: str | None
    facets: SearchFacets
    items: list[SearchCard]


@dataclass(slots=True)
class SuggestItem:
    id: UUID
    slug: str
    kind: Literal["topic", "book", "course"]
    title: str
    breadcrumb: list[str]


@dataclass(slots=True)
class SuggestResponse:
    query: str
    items: list[SuggestItem]


class SearchBackend(ABC):
    """Abstract search backend allowing future swap to Meilisearch/Typesense."""

    @abstractmethod
    def search(self, filters: SearchFilters) -> SearchResultPage:
        """Execute unified keyword, semantic, or hybrid search with facets."""

    @abstractmethod
    def suggest(
        self,
        *,
        query: str,
        scope: SearchScope = "all",
        display_lang: Literal["en", "hi"] = "en",
        limit: int = 8,
    ) -> SuggestResponse:
        """Execute fast typo-tolerant typeahead strictly over public verified items."""

    @abstractmethod
    def related(
        self,
        *,
        topic_id: UUID,
        display_lang: Literal["en", "hi"] = "en",
        limit: int = 5,
    ) -> list[SearchCard]:
        """Return top-N semantically related public verified topics."""
