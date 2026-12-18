"""Public V1 Discovery, Hybrid Search, Typeahead, and Source Library endpoints (/api/v1/*)."""

from __future__ import annotations

from collections import Counter
from typing import Literal
from uuid import UUID

from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404
from ninja import Router

from core.caching import SEARCH_CACHE_CONTROL
from core.errors import ProblemDetail
from core.i18n import localize_pair, resolve_requested_lang
from core.pagination import decode_offset_cursor, encode_offset_cursor
from library.enrichment.metadata import MANUAL_OVERRIDES_KEY
from library.models import BookChapter, SourceBook, TopicChunk
from library.public_schemas import (
    BookFacetsOut,
    FacetBucketOut,
    LanguageFacetOut,
    PublicBookCardOut,
    PublicBookDetailOut,
    PublicBookListOut,
    PublicChapterDetailOut,
    PublicChapterSummaryOut,
    PublicTopicDetailOut,
    PublicTopicSummaryOut,
    RelatedTopicsResponseOut,
    ScopeFacetOut,
    SearchCardBadgesOut,
    SearchFacetsOut,
    SearchResponseOut,
    SearchResultCardOut,
    SuggestItemOut,
    SuggestResponseOut,
)
from library.search.base import SearchFilters, SearchMode, SearchScope
from library.search.postgres import (
    _get_taxonomy_lookup_map,
    build_breadcrumb,
    get_search_backend,
    resolve_taxonomy_filter_id,
)
from taxonomy.models import TaxonomyNode

router = Router(tags=["Public V1 — Library & Search"])


def _card_to_schema(card) -> SearchResultCardOut:
    return SearchResultCardOut(
        id=card.id,
        scope=card.scope,
        slug=card.slug,
        book_slug=card.book_slug,
        title=card.title,
        lang=card.lang,
        fallback=card.fallback,
        breadcrumb=card.breadcrumb,
        snippet=card.snippet,
        language=card.language,
        difficulty=card.difficulty,
        badges=SearchCardBadgesOut(
            has_formulas=card.badges.has_formulas,
            has_examples=card.badges.has_examples,
            has_exercises=card.badges.has_exercises,
            diagram_count=card.badges.diagram_count,
        ),
        page_start=card.page_start,
        page_end=card.page_end,
        score=card.score,
    )


# ---------------------------------------------------------------------------
# 1. Instant Typeahead & Unified Hybrid Search
# ---------------------------------------------------------------------------


@router.get("/search/suggest", response=SuggestResponseOut)
def search_suggest(
    request: HttpRequest,
    response: HttpResponse,
    q: str = "",
    scope: SearchScope = "all",
    lang: Literal["en", "hi"] | None = None,
    limit: int = 8,
) -> SuggestResponseOut:
    display_lang = resolve_requested_lang(request, lang)
    backend = get_search_backend()
    result = backend.suggest(
        query=q,
        scope=scope,
        display_lang=display_lang,
        limit=limit,
    )
    response["Cache-Control"] = SEARCH_CACHE_CONTROL
    return SuggestResponseOut(
        query=result.query,
        items=[
            SuggestItemOut(
                id=it.id,
                slug=it.slug,
                kind=it.kind,
                title=it.title,
                breadcrumb=it.breadcrumb,
            )
            for it in result.items
        ],
    )


@router.get("/search", response={200: SearchResponseOut, 400: ProblemDetail})
def unified_search(
    request: HttpRequest,
    response: HttpResponse,
    q: str = "",
    scope: SearchScope = "all",
    board: str | None = None,
    class_level: str | None = None,
    subject: str | None = None,
    lang: Literal["en", "hi"] | None = None,
    content_lang: str | None = None,
    tags: str | None = None,
    difficulty: Literal["foundational", "standard", "advanced"] | None = None,
    has_formulas: bool | None = None,
    has_examples: bool | None = None,
    mode: SearchMode | None = None,
    cursor: str | None = None,
    limit: int = 20,
) -> SearchResponseOut:
    display_lang = resolve_requested_lang(request, lang)
    offset = decode_offset_cursor(cursor)
    tag_list = [t.strip().lower() for t in tags.split(",") if t.strip()] if tags else []

    backend = get_search_backend()
    page = backend.search(
        SearchFilters(
            query=q,
            scope=scope,
            board=board,
            class_level=class_level,
            subject=subject,
            display_lang=display_lang,
            content_lang=content_lang,
            tags=tag_list,
            difficulty=difficulty,
            has_formulas=has_formulas,
            has_examples=has_examples,
            mode=mode,
            offset=offset,
            limit=limit,
            include_internal=False,
        )
    )
    response["Cache-Control"] = SEARCH_CACHE_CONTROL
    return SearchResponseOut(
        query=page.query,
        mode=page.mode,
        total_estimate=page.total_estimate,
        next_cursor=page.next_cursor,
        facets=SearchFacetsOut(
            subjects=[
                FacetBucketOut(slug=b.slug, name=b.name, count=b.count)
                for b in page.facets.subjects
            ],
            classes=[
                FacetBucketOut(slug=b.slug, name=b.name, count=b.count) for b in page.facets.classes
            ],
            boards=[
                FacetBucketOut(slug=b.slug, name=b.name, count=b.count) for b in page.facets.boards
            ],
            languages=[
                LanguageFacetOut(code=lf.code, count=lf.count) for lf in page.facets.languages
            ],
            scope=ScopeFacetOut(
                v1=page.facets.scope.get("v1", 0),
                v2=page.facets.scope.get("v2", 0),
            ),
        ),
        items=[_card_to_schema(c) for c in page.items],
    )


# ---------------------------------------------------------------------------
# 2. Public V1 Source Books, Chapters, Topics & Related Topics
# ---------------------------------------------------------------------------


def _book_primary_taxonomy_ids(book: SourceBook) -> tuple[UUID | None, UUID | None, UUID | None]:
    board_id = class_level_id = subject_id = None
    for node in book.taxonomy_nodes.all():
        if node.kind == TaxonomyNode.Kind.BOARD and board_id is None:
            board_id = node.id
        elif node.kind == TaxonomyNode.Kind.CLASS_LEVEL and class_level_id is None:
            class_level_id = node.id
        elif node.kind == TaxonomyNode.Kind.SUBJECT and subject_id is None:
            subject_id = node.id
    return board_id, class_level_id, subject_id


@router.get("/books", response={200: PublicBookListOut, 400: ProblemDetail})
def list_public_books(
    request: HttpRequest,
    board: str | None = None,
    class_level: str | None = None,
    subject: str | None = None,
    lang: Literal["en", "hi"] | None = None,
    content_lang: str | None = None,
    license: str | None = None,
    cursor: str | None = None,
    limit: int = 20,
) -> PublicBookListOut:
    display_lang = resolve_requested_lang(request, lang)
    offset = decode_offset_cursor(cursor)
    clamped_limit = max(1, min(50, int(limit)))

    qs = SourceBook.objects.public_verified().prefetch_related("taxonomy_nodes")

    if board:
        bid = resolve_taxonomy_filter_id(board, kind=TaxonomyNode.Kind.BOARD)
        qs = qs.filter(taxonomy_nodes__id=bid) if bid else qs.none()
    if class_level:
        cid = resolve_taxonomy_filter_id(class_level, kind=TaxonomyNode.Kind.CLASS_LEVEL)
        qs = qs.filter(taxonomy_nodes__id=cid) if cid else qs.none()
    if subject:
        sid = resolve_taxonomy_filter_id(subject, kind=TaxonomyNode.Kind.SUBJECT)
        qs = qs.filter(taxonomy_nodes__id=sid) if sid else qs.none()
    if content_lang:
        qs = qs.filter(primary_lang=content_lang.strip().lower())
    if license:
        qs = qs.filter(license=license.strip().lower())

    qs = (
        qs.distinct()
        .annotate(
            chapter_count=Count("chapters", distinct=True),
            verified_topic_count=Count(
                "topic_chunks",
                filter=Q(
                    topic_chunks__visibility=SourceBook.Visibility.PUBLIC_OPEN,
                    topic_chunks__status=TopicChunk.Status.VERIFIED,
                ),
                distinct=True,
            ),
        )
        .order_by("-updated_at", "slug")
    )

    all_books = list(qs)
    total = len(all_books)
    tax_map = _get_taxonomy_lookup_map()

    board_counts: Counter[str] = Counter()
    class_counts: Counter[str] = Counter()
    subject_counts: Counter[str] = Counter()
    lang_counts: Counter[str] = Counter()
    lic_counts: Counter[str] = Counter()

    for b in all_books:
        b_id, c_id, s_id = _book_primary_taxonomy_ids(b)
        if b_id:
            board_counts[str(b_id)] += 1
        if c_id:
            class_counts[str(c_id)] += 1
        if s_id:
            subject_counts[str(s_id)] += 1
        if b.primary_lang:
            lang_counts[b.primary_lang] += 1
        if b.license:
            lic_counts[b.license] += 1

    def _buckets(counter: Counter[str]) -> list[FacetBucketOut]:
        out: list[FacetBucketOut] = []
        for nid_str, cnt in counter.most_common(20):
            entry = tax_map.get(nid_str)
            if not entry:
                continue
            slug, name_en, name_hi = entry
            name, _, _ = localize_pair(
                name_en=name_en, name_hi=name_hi, requested_lang=display_lang
            )
            out.append(FacetBucketOut(slug=slug, name=name, count=cnt))
        return out

    page_books = all_books[offset : offset + clamped_limit]
    has_more = (offset + clamped_limit) < total

    items: list[PublicBookCardOut] = []
    for b in page_books:
        b_id, c_id, s_id = _book_primary_taxonomy_ids(b)
        items.append(
            PublicBookCardOut(
                id=b.id,
                slug=b.slug,
                title=b.title,
                subtitle=b.subtitle,
                authors=list(b.authors or []),
                publisher=b.publisher,
                edition=b.edition,
                publication_year=b.publication_year,
                primary_lang=b.primary_lang,
                languages=list(b.languages or []),
                page_count=b.page_count,
                license=b.license,
                breadcrumb=build_breadcrumb(
                    b_id, c_id, s_id, display_lang=display_lang, tax_map=tax_map
                ),
                chapter_count=int(getattr(b, "chapter_count", 0)),
                verified_topic_count=int(getattr(b, "verified_topic_count", 0)),
                updated_at=b.updated_at,
            )
        )

    return PublicBookListOut(
        total=total,
        next_cursor=encode_offset_cursor(offset + clamped_limit) if has_more else None,
        facets=BookFacetsOut(
            boards=_buckets(board_counts),
            classes=_buckets(class_counts),
            subjects=_buckets(subject_counts),
            languages=[LanguageFacetOut(code=c, count=n) for c, n in lang_counts.most_common(10)],
            licenses=[LanguageFacetOut(code=c, count=n) for c, n in lic_counts.most_common(10)],
        ),
        items=items,
    )


@router.get("/books/{slug}", response={200: PublicBookDetailOut, 404: ProblemDetail})
def get_public_book_detail(
    request: HttpRequest,
    response: HttpResponse,
    slug: str,
    lang: Literal["en", "hi"] | None = None,
) -> PublicBookDetailOut:
    display_lang = resolve_requested_lang(request, lang)
    book = get_object_or_404(
        SourceBook.objects.public_verified().prefetch_related("taxonomy_nodes"),
        slug=slug.strip().lower(),
    )
    tax_map = _get_taxonomy_lookup_map()
    b_id, c_id, s_id = _book_primary_taxonomy_ids(book)

    chapters = (
        BookChapter.objects.filter(book=book)
        .annotate(
            verified_topic_count=Count(
                "topic_chunks",
                filter=Q(
                    topic_chunks__visibility=SourceBook.Visibility.PUBLIC_OPEN,
                    topic_chunks__status=TopicChunk.Status.VERIFIED,
                ),
                distinct=True,
            )
        )
        .order_by("sort_order", "slug")
    )

    chapter_items: list[PublicChapterSummaryOut] = []
    for ch in chapters:
        title, served_lang, fallback = localize_pair(
            name_en=ch.title_en or ch.slug,
            name_hi=ch.title_hi or "",
            requested_lang=display_lang,
        )
        chapter_items.append(
            PublicChapterSummaryOut(
                id=ch.id,
                chapter_number=ch.chapter_number,
                slug=ch.slug,
                title=title,
                title_en=ch.title_en,
                title_hi=ch.title_hi,
                lang=served_lang,
                fallback=fallback,
                page_start=ch.page_start,
                page_end=ch.page_end,
                sort_order=ch.sort_order,
                summary=ch.summary,
                verified_topic_count=int(getattr(ch, "verified_topic_count", 0)),
            )
        )

    response["X-Content-License"] = book.license
    return PublicBookDetailOut(
        id=book.id,
        slug=book.slug,
        title=book.title,
        subtitle=book.subtitle,
        authors=list(book.authors or []),
        publisher=book.publisher,
        edition=book.edition,
        publication_year=book.publication_year,
        isbn=book.isbn,
        primary_lang=book.primary_lang,
        languages=list(book.languages or []),
        page_count=book.page_count,
        license=book.license,
        breadcrumb=build_breadcrumb(b_id, c_id, s_id, display_lang=display_lang, tax_map=tax_map),
        chapters=chapter_items,
        updated_at=book.updated_at,
    )


@router.get(
    "/books/{slug}/chapters/{chapter_slug}",
    response={200: PublicChapterDetailOut, 404: ProblemDetail},
)
def get_public_chapter_detail(
    request: HttpRequest,
    response: HttpResponse,
    slug: str,
    chapter_slug: str,
    lang: Literal["en", "hi"] | None = None,
) -> PublicChapterDetailOut:
    display_lang = resolve_requested_lang(request, lang)
    book = get_object_or_404(SourceBook.objects.public_verified(), slug=slug.strip().lower())
    chapter = get_object_or_404(BookChapter, book=book, slug=chapter_slug.strip().lower())

    ch_title, ch_lang, ch_fallback = localize_pair(
        name_en=chapter.title_en or chapter.slug,
        name_hi=chapter.title_hi or "",
        requested_lang=display_lang,
    )

    chunks = (
        TopicChunk.objects.public_verified()
        .filter(book=book, chapter=chapter)
        .only(
            "id",
            "slug",
            "title_en",
            "title_hi",
            "sort_order",
            "page_start",
            "page_end",
            "language",
            "difficulty",
            "has_formulas",
            "has_examples",
            "metadata",
        )
        .order_by("sort_order", "slug")
    )

    topic_items: list[PublicTopicSummaryOut] = []
    for chunk in chunks:
        t_title, t_lang, t_fallback = localize_pair(
            name_en=chunk.title_en or chunk.slug,
            name_hi=chunk.title_hi or "",
            requested_lang=display_lang,
        )
        meta = chunk.metadata or {}
        signals = meta.get("content_signals") or {}
        summary = (
            str(meta.get("summary_hi") or meta.get("summary_en") or "")
            if display_lang == "hi"
            else str(meta.get("summary_en") or meta.get("summary_hi") or "")
        )
        topic_items.append(
            PublicTopicSummaryOut(
                id=chunk.id,
                slug=chunk.slug,
                title=t_title,
                lang=t_lang,
                fallback=t_fallback,
                sort_order=chunk.sort_order,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                language=chunk.language,
                difficulty=chunk.difficulty or "",
                badges=SearchCardBadgesOut(
                    has_formulas=chunk.has_formulas,
                    has_examples=chunk.has_examples,
                    has_exercises=bool(signals.get("has_exercises", False)),
                    diagram_count=int(signals.get("diagram_count", 0)),
                ),
                summary=summary,
            )
        )

    response["X-Content-License"] = book.license
    return PublicChapterDetailOut(
        id=chapter.id,
        book_slug=book.slug,
        chapter_number=chapter.chapter_number,
        slug=chapter.slug,
        title=ch_title,
        title_en=chapter.title_en,
        title_hi=chapter.title_hi,
        lang=ch_lang,
        fallback=ch_fallback,
        page_start=chapter.page_start,
        page_end=chapter.page_end,
        summary=chapter.summary,
        topics=topic_items,
    )


@router.get("/topics/{topic_id}", response={200: PublicTopicDetailOut, 404: ProblemDetail})
def get_public_topic_detail(
    request: HttpRequest,
    response: HttpResponse,
    topic_id: UUID,
    lang: Literal["en", "hi"] | None = None,
) -> PublicTopicDetailOut:
    display_lang = resolve_requested_lang(request, lang)
    chunk = get_object_or_404(
        TopicChunk.objects.public_verified().select_related("book", "chapter"),
        id=topic_id,
    )
    title, served_lang, fallback = localize_pair(
        name_en=chunk.title_en or chunk.slug,
        name_hi=chunk.title_hi or "",
        requested_lang=display_lang,
    )
    public_meta = {k: v for k, v in (chunk.metadata or {}).items() if k != MANUAL_OVERRIDES_KEY}
    tax_map = _get_taxonomy_lookup_map()
    breadcrumb = build_breadcrumb(
        chunk.board_id,
        chunk.class_level_id,
        chunk.subject_id,
        display_lang=display_lang,
        tax_map=tax_map,
    )

    response["X-Content-License"] = chunk.book.license
    return PublicTopicDetailOut(
        id=chunk.id,
        book_slug=chunk.book.slug,
        chapter_slug=chunk.chapter.slug if chunk.chapter else None,
        slug=chunk.slug,
        version=chunk.version,
        title=title,
        title_en=chunk.title_en,
        title_hi=chunk.title_hi,
        lang=served_lang,
        fallback=fallback,
        heading_path=list(chunk.heading_path or []),
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        language=chunk.language,
        difficulty=chunk.difficulty or "",
        body_markdown=chunk.body_markdown,
        blocks=list(chunk.blocks or []),
        metadata=public_meta,
        search_aliases=list(chunk.search_aliases or []),
        tags=list(chunk.tag_slugs or []),
        breadcrumb=breadcrumb,
        license=chunk.book.license,
        updated_at=chunk.updated_at,
    )


@router.get(
    "/topics/{topic_id}/related",
    response={200: RelatedTopicsResponseOut, 404: ProblemDetail},
)
def get_related_topics(
    request: HttpRequest,
    topic_id: UUID,
    limit: int = 5,
    lang: Literal["en", "hi"] | None = None,
) -> RelatedTopicsResponseOut:
    display_lang = resolve_requested_lang(request, lang)
    backend = get_search_backend()
    cards = backend.related(topic_id=topic_id, display_lang=display_lang, limit=limit)
    return RelatedTopicsResponseOut(
        topic_id=topic_id,
        items=[_card_to_schema(c) for c in cards],
    )
