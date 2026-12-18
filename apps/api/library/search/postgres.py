"""PostgreSQL three-engine hybrid SearchBackend (weighted FTS + pg_trgm + partial HNSW + RRF)."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import asdict
from typing import Any, Literal
from uuid import UUID

from django.contrib.postgres.search import (
    SearchQuery,
    SearchRank,
    TrigramWordSimilarity,
)
from django.core.cache import caches
from django.db import connection, transaction
from django.db.models import F, Q
from django.db.models.functions import Left
from django.http import Http404
from pgvector.django import CosineDistance

from core.caching import get_search_cache_generation
from core.i18n import localize_pair
from core.pagination import encode_offset_cursor
from library.models import SourceBook, TopicChunk
from library.search.base import (
    FacetBucket,
    LanguageFacet,
    SearchBackend,
    SearchCard,
    SearchCardBadges,
    SearchFacets,
    SearchFilters,
    SearchMode,
    SearchResultPage,
    SearchScope,
    SuggestItem,
    SuggestResponse,
)
from library.search.embeddings import get_cached_query_embedding, normalize_query_text
from taxonomy.models import TaxonomyNode

SUGGEST_CACHE_TTL_SECONDS = 300  # 5 min
SEARCH_CACHE_TTL_SECONDS = 600  # 10 min
TAXONOMY_MAP_CACHE_TTL_SECONDS = 300
RRF_K = 60
CANDIDATE_POOL_SIZE = 50

_MARKDOWN_STRIP_RE = re.compile(r"<!--[\s\S]*?-->|!\[[^\]]*\]\([^)]+\)|[#*_`~>|]")


def _get_public_verified_book_ids() -> set[UUID]:
    """Return cached set of SourceBook IDs with visibility='public_open' and status='verified'."""
    gen = get_search_cache_generation()
    cache_key = f"pubbooks:v1:{gen}"
    try:
        cache = caches["default"]
        cached = cache.get(cache_key)
        if isinstance(cached, list):
            return {UUID(x) for x in cached}
    except Exception:
        cache = None

    ids = list(SourceBook.objects.public_verified().values_list("id", flat=True))
    if cache is not None:
        try:
            cache.set(cache_key, [str(i) for i in ids], timeout=TAXONOMY_MAP_CACHE_TTL_SECONDS)
        except Exception:
            pass
    return set(ids)


def _get_taxonomy_lookup_map() -> dict[str, tuple[str, str, str]]:
    """Return ``{str(uuid): (slug, name_en, name_hi)}`` cached in Redis for fast breadcrumbs/facets."""
    gen = get_search_cache_generation()
    cache_key = f"taxmap:v1:{gen}"
    try:
        cache = caches["default"]
        cached = cache.get(cache_key)
        if isinstance(cached, dict):
            return cached
    except Exception:
        cache = None

    rows = TaxonomyNode.objects.filter(is_active=True).values_list(
        "id", "slug", "name_en", "name_hi"
    )
    mapping: dict[str, tuple[str, str, str]] = {
        str(nid): (slug, name_en, name_hi) for nid, slug, name_en, name_hi in rows
    }
    if cache is not None:
        try:
            cache.set(cache_key, mapping, timeout=TAXONOMY_MAP_CACHE_TTL_SECONDS)
        except Exception:
            pass
    return mapping


def resolve_taxonomy_filter_id(value: str | None, *, kind: str) -> UUID | None:
    """Resolve a taxonomy filter parameter (UUID, slug, or code) into a TaxonomyNode UUID."""
    if not value or not value.strip():
        return None
    cleaned = value.strip()
    try:
        return UUID(cleaned)
    except ValueError:
        pass
    low = cleaned.lower()
    node = (
        TaxonomyNode.objects.filter(kind=kind, is_active=True)
        .filter(Q(slug=low) | Q(code__iexact=cleaned))
        .values_list("id", flat=True)
        .first()
    )
    return node


def build_breadcrumb(
    board_id: UUID | None,
    class_level_id: UUID | None,
    subject_id: UUID | None,
    *,
    display_lang: Literal["en", "hi"],
    tax_map: dict[str, tuple[str, str, str]],
) -> list[str]:
    crumbs: list[str] = []
    for nid in (board_id, class_level_id, subject_id):
        if nid is None:
            continue
        entry = tax_map.get(str(nid))
        if not entry:
            continue
        _, name_en, name_hi = entry
        resolved, _, _ = localize_pair(
            name_en=name_en, name_hi=name_hi, requested_lang=display_lang
        )
        if resolved:
            crumbs.append(resolved)
    return crumbs


def build_highlighted_snippet(
    *,
    query: str,
    summary_en: str,
    summary_hi: str,
    body_prefix: str,
    display_lang: Literal["en", "hi"],
    max_chars: int = 200,
) -> str:
    """Build a compact highlighted snippet with ``<mark>`` tags without loading full bodies."""
    primary_summary = (
        (summary_hi or summary_en) if display_lang == "hi" else (summary_en or summary_hi)
    )
    raw = primary_summary.strip() if primary_summary else ""
    if not raw:
        raw = re.sub(r"\s+", " ", _MARKDOWN_STRIP_RE.sub(" ", body_prefix or "")).strip()

    if len(raw) > max_chars:
        raw = raw[: max_chars - 1].rstrip() + "…"

    tokens = [t for t in re.split(r"\s+", normalize_query_text(query)) if len(t) >= 2]
    if not tokens or not raw:
        return raw

    pattern = re.compile(
        "(" + "|".join(re.escape(t) for t in sorted(set(tokens), key=len, reverse=True)) + ")",
        re.IGNORECASE | re.UNICODE,
    )
    return pattern.sub(r"<mark>\1</mark>", raw)


def _deserialize_search_page(data: dict[str, Any]) -> SearchResultPage:
    facets_raw = data["facets"]
    facets = SearchFacets(
        subjects=[FacetBucket(**b) for b in facets_raw["subjects"]],
        classes=[FacetBucket(**b) for b in facets_raw["classes"]],
        boards=[FacetBucket(**b) for b in facets_raw["boards"]],
        languages=[LanguageFacet(**b) for b in facets_raw["languages"]],
        scope=dict(facets_raw["scope"]),
    )
    items = [
        SearchCard(
            id=UUID(item["id"]),
            scope=item["scope"],
            slug=item["slug"],
            book_slug=item["book_slug"],
            title=item["title"],
            lang=item["lang"],
            fallback=item["fallback"],
            breadcrumb=list(item["breadcrumb"]),
            snippet=item["snippet"],
            language=item["language"],
            difficulty=item["difficulty"],
            badges=SearchCardBadges(**item["badges"]),
            page_start=item["page_start"],
            page_end=item["page_end"],
            score=float(item["score"]),
            visibility=item.get("visibility"),
            status=item.get("status"),
        )
        for item in data["items"]
    ]
    return SearchResultPage(
        query=data["query"],
        mode=data["mode"],
        total_estimate=int(data["total_estimate"]),
        next_cursor=data["next_cursor"],
        facets=facets,
        items=items,
    )


def _serialize_search_page(page: SearchResultPage) -> dict[str, Any]:
    raw = asdict(page)
    for item in raw["items"]:
        item["id"] = str(item["id"])
    return raw


class PostgresHybridSearchBackend(SearchBackend):
    """Default PostgreSQL hybrid search backend (FTS + pg_trgm + partial HNSW + RRF)."""

    def _base_queryset(self, filters: SearchFilters):
        if filters.include_internal:
            qs = TopicChunk.objects.all()
            if filters.visibility:
                qs = qs.filter(visibility=filters.visibility)
            if filters.status:
                qs = qs.filter(status=filters.status)
        else:
            pub_book_ids = _get_public_verified_book_ids()
            if not pub_book_ids:
                return TopicChunk.objects.none()
            # Filter directly on TopicChunk denormalized columns + verified public book IDs
            # so PostgreSQL uses partial GIN/HNSW indexes with zero JOIN overhead.
            qs = TopicChunk.objects.filter(
                visibility=SourceBook.Visibility.PUBLIC_OPEN,
                status=TopicChunk.Status.VERIFIED,
                book_id__in=pub_book_ids,
            )

        if filters.board:
            bid = resolve_taxonomy_filter_id(filters.board, kind=TaxonomyNode.Kind.BOARD)
            if bid is None:
                return qs.none()
            qs = qs.filter(board_id=bid)

        if filters.class_level:
            cid = resolve_taxonomy_filter_id(
                filters.class_level, kind=TaxonomyNode.Kind.CLASS_LEVEL
            )
            if cid is None:
                return qs.none()
            qs = qs.filter(class_level_id=cid)

        if filters.subject:
            sid = resolve_taxonomy_filter_id(filters.subject, kind=TaxonomyNode.Kind.SUBJECT)
            if sid is None:
                return qs.none()
            qs = qs.filter(subject_id=sid)

        if filters.content_lang:
            qs = qs.filter(language=filters.content_lang.strip().lower())
        if filters.difficulty:
            qs = qs.filter(difficulty=filters.difficulty.strip().lower())
        if filters.has_formulas is not None:
            qs = qs.filter(has_formulas=filters.has_formulas)
        if filters.has_examples is not None:
            qs = qs.filter(has_examples=filters.has_examples)
        if filters.tags:
            cleaned_tags = [t.strip().lower() for t in filters.tags if t and t.strip()]
            if cleaned_tags:
                qs = qs.filter(tag_slugs__overlap=cleaned_tags)

        return qs

    def _effective_mode(self, norm_query: str, requested: SearchMode | None) -> SearchMode:
        if requested is not None:
            return requested
        words = norm_query.split()
        return "hybrid" if len(words) >= 2 else "keyword"

    def _compute_facets_from_rows(
        self,
        rows: list[tuple[UUID | None, UUID | None, UUID | None, str]],
        *,
        display_lang: Literal["en", "hi"],
        tax_map: dict[str, tuple[str, str, str]],
    ) -> SearchFacets:
        board_counts: Counter[str] = Counter()
        class_counts: Counter[str] = Counter()
        subject_counts: Counter[str] = Counter()
        lang_counts: Counter[str] = Counter()

        for b_id, c_id, s_id, lang_code in rows:
            if b_id:
                board_counts[str(b_id)] += 1
            if c_id:
                class_counts[str(c_id)] += 1
            if s_id:
                subject_counts[str(s_id)] += 1
            if lang_code:
                lang_counts[lang_code] += 1

        def _buckets(counter: Counter[str]) -> list[FacetBucket]:
            out: list[FacetBucket] = []
            for nid_str, cnt in counter.most_common(20):
                entry = tax_map.get(nid_str)
                if not entry:
                    continue
                slug, name_en, name_hi = entry
                name, _, _ = localize_pair(
                    name_en=name_en, name_hi=name_hi, requested_lang=display_lang
                )
                out.append(FacetBucket(slug=slug, name=name, count=cnt))
            return out

        return SearchFacets(
            subjects=_buckets(subject_counts),
            classes=_buckets(class_counts),
            boards=_buckets(board_counts),
            languages=[LanguageFacet(code=c, count=n) for c, n in lang_counts.most_common(10)],
            scope={"v1": len(rows), "v2": 0},
        )

    def _hydrate_cards(
        self,
        ordered_ids_scores: list[tuple[UUID, float]],
        *,
        query: str,
        display_lang: Literal["en", "hi"],
        include_internal: bool,
        tax_map: dict[str, tuple[str, str, str]],
    ) -> list[SearchCard]:
        if not ordered_ids_scores:
            return []

        ids = [cid for cid, _ in ordered_ids_scores]
        score_map = dict(ordered_ids_scores)

        rows = (
            TopicChunk.objects.filter(id__in=ids)
            .annotate(body_prefix=Left("body_markdown", 360))
            .values(
                "id",
                "slug",
                "book__slug",
                "title_en",
                "title_hi",
                "language",
                "difficulty",
                "has_formulas",
                "has_examples",
                "page_start",
                "page_end",
                "board_id",
                "class_level_id",
                "subject_id",
                "metadata",
                "body_prefix",
                "visibility",
                "status",
            )
        )
        row_by_id = {row["id"]: row for row in rows}

        cards: list[SearchCard] = []
        for cid in ids:
            row = row_by_id.get(cid)
            if not row:
                continue
            title, served_lang, fallback = localize_pair(
                name_en=row["title_en"] or row["slug"],
                name_hi=row["title_hi"] or "",
                requested_lang=display_lang,
            )
            meta = row["metadata"] or {}
            signals = meta.get("content_signals") or {}
            snippet = build_highlighted_snippet(
                query=query,
                summary_en=str(meta.get("summary_en") or ""),
                summary_hi=str(meta.get("summary_hi") or ""),
                body_prefix=str(row["body_prefix"] or ""),
                display_lang=display_lang,
            )
            breadcrumb = build_breadcrumb(
                row["board_id"],
                row["class_level_id"],
                row["subject_id"],
                display_lang=display_lang,
                tax_map=tax_map,
            )
            cards.append(
                SearchCard(
                    id=cid,
                    scope="v1",
                    slug=row["slug"],
                    book_slug=row["book__slug"],
                    title=title,
                    lang=served_lang,
                    fallback=fallback,
                    breadcrumb=breadcrumb,
                    snippet=snippet,
                    language=row["language"],
                    difficulty=row["difficulty"] or "",
                    badges=SearchCardBadges(
                        has_formulas=bool(row["has_formulas"]),
                        has_examples=bool(row["has_examples"]),
                        has_exercises=bool(signals.get("has_exercises", False)),
                        diagram_count=int(signals.get("diagram_count", 0)),
                    ),
                    page_start=row["page_start"],
                    page_end=row["page_end"],
                    score=round(float(score_map.get(cid, 0.0)), 6),
                    visibility=row["visibility"] if include_internal else None,
                    status=row["status"] if include_internal else None,
                )
            )
        return cards

    def _lexical_candidates(self, base_qs, norm_query: str) -> list[tuple[UUID, float]]:
        sq = SearchQuery(norm_query, config="simple", search_type="plain")
        fts_rows = list(
            base_qs.filter(search_vector=sq)
            .annotate(fts_rank=SearchRank(F("search_vector"), sq, weights=[0.1, 0.2, 0.4, 1.0]))
            .order_by("-fts_rank", "id")
            .values_list("id", "fts_rank")[:CANDIDATE_POOL_SIZE]
        )

        merged: dict[UUID, float] = {cid: float(rank or 0.0) for cid, rank in fts_rows}

        # Typo-tolerant & prefix supplement via pg_trgm partial GIN index
        if len(merged) < CANDIDATE_POOL_SIZE and len(norm_query) >= 3:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute("SET LOCAL pg_trgm.word_similarity_threshold = 0.4;")
                trgm_rows = list(
                    base_qs.filter(
                        Q(suggest_text__contains=norm_query)
                        | Q(suggest_text__trigram_word_similar=norm_query)
                    )
                    .annotate(sim=TrigramWordSimilarity(norm_query, "suggest_text"))
                    .order_by("-sim", "id")
                    .values_list("id", "sim")[:CANDIDATE_POOL_SIZE]
                )
            for cid, sim in trgm_rows:
                boost = float(sim or 0.0) * 0.5
                if cid in merged:
                    merged[cid] += boost
                else:
                    merged[cid] = boost

        ranked = sorted(merged.items(), key=lambda pair: (-pair[1], str(pair[0])))
        return ranked[:CANDIDATE_POOL_SIZE]

    def _semantic_candidates(self, base_qs, norm_query: str) -> list[tuple[UUID, float]]:
        query_vec, _ = get_cached_query_embedding(norm_query)
        if not any(query_vec):
            return []

        sem_qs = base_qs.filter(embedding__isnull=False)
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL hnsw.iterative_scan = relaxed_order;")
            rows = list(
                sem_qs.annotate(distance=CosineDistance("embedding", query_vec))
                .order_by(CosineDistance("embedding", query_vec))
                .values_list("id", "distance")[:CANDIDATE_POOL_SIZE]
            )
        return [(cid, max(0.0, 1.0 - float(dist))) for cid, dist in rows]

    def search(self, filters: SearchFilters) -> SearchResultPage:
        norm_query = normalize_query_text(filters.query)
        mode = self._effective_mode(norm_query, filters.mode)
        limit = max(1, min(50, int(filters.limit)))
        offset = max(0, int(filters.offset))

        # Forward-compatible empty result for scope=v2 until Slice 005
        if filters.scope == "v2":
            return SearchResultPage(
                query=filters.query,
                mode=mode,
                total_estimate=0,
                next_cursor=None,
                facets=SearchFacets(scope={"v1": 0, "v2": 0}),
                items=[],
            )

        # Public Redis result cache (NEVER used when include_internal=True)
        cache_key: str | None = None
        if not filters.include_internal:
            gen = get_search_cache_generation()
            key_material = json.dumps(
                {
                    "q": norm_query,
                    "scope": filters.scope,
                    "board": filters.board,
                    "class_level": filters.class_level,
                    "subject": filters.subject,
                    "display_lang": filters.display_lang,
                    "content_lang": filters.content_lang,
                    "tags": sorted(filters.tags or []),
                    "difficulty": filters.difficulty,
                    "has_formulas": filters.has_formulas,
                    "has_examples": filters.has_examples,
                    "mode": mode,
                    "offset": offset,
                    "limit": limit,
                },
                sort_keys=True,
                separators=(",", ":"),
            )
            digest = hashlib.sha256(key_material.encode("utf-8")).hexdigest()
            cache_key = f"search:v1:{gen}:{digest}"
            try:
                cached = caches["default"].get(cache_key)
                if isinstance(cached, dict):
                    return _deserialize_search_page(cached)
            except Exception:
                pass

        base_qs = self._base_queryset(filters)
        tax_map = _get_taxonomy_lookup_map()

        # Empty query: deterministic browse with filters + facets
        if not norm_query:
            total = base_qs.count()
            page_ids = list(
                base_qs.order_by("-updated_at", "id").values_list("id", flat=True)[
                    offset : offset + limit + 1
                ]
            )
            has_more = len(page_ids) > limit
            slice_ids = page_ids[:limit]
            facet_rows = list(
                base_qs.values_list("board_id", "class_level_id", "subject_id", "language")[:2000]
            )
            facets = self._compute_facets_from_rows(
                facet_rows, display_lang=filters.display_lang, tax_map=tax_map
            )
            facets.scope["v1"] = total
            cards = self._hydrate_cards(
                [(cid, 1.0) for cid in slice_ids],
                query="",
                display_lang=filters.display_lang,
                include_internal=filters.include_internal,
                tax_map=tax_map,
            )
            result = SearchResultPage(
                query=filters.query,
                mode=mode,
                total_estimate=total,
                next_cursor=encode_offset_cursor(offset + limit) if has_more else None,
                facets=facets,
                items=cards,
            )
        else:
            if mode == "keyword":
                ranked = self._lexical_candidates(base_qs, norm_query)
            elif mode == "semantic":
                ranked = self._semantic_candidates(base_qs, norm_query)
            else:
                # Hybrid RRF (k = 60) with graceful lexical fallback if semantic is empty
                lex = self._lexical_candidates(base_qs, norm_query)
                sem = self._semantic_candidates(base_qs, norm_query)
                rrf_scores: dict[UUID, float] = {}
                for rank_idx, (cid, _) in enumerate(lex, start=1):
                    rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (RRF_K + rank_idx))
                for rank_idx, (cid, _) in enumerate(sem, start=1):
                    rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (RRF_K + rank_idx))
                ranked = sorted(rrf_scores.items(), key=lambda pair: (-pair[1], str(pair[0])))

            total = len(ranked)
            all_ids = [cid for cid, _ in ranked]
            facet_rows = (
                list(
                    TopicChunk.objects.filter(id__in=all_ids).values_list(
                        "board_id", "class_level_id", "subject_id", "language"
                    )
                )
                if all_ids
                else []
            )
            facets = self._compute_facets_from_rows(
                facet_rows, display_lang=filters.display_lang, tax_map=tax_map
            )
            page_slice = ranked[offset : offset + limit]
            has_more = (offset + limit) < total
            cards = self._hydrate_cards(
                page_slice,
                query=filters.query,
                display_lang=filters.display_lang,
                include_internal=filters.include_internal,
                tax_map=tax_map,
            )
            result = SearchResultPage(
                query=filters.query,
                mode=mode,
                total_estimate=total,
                next_cursor=encode_offset_cursor(offset + limit) if has_more else None,
                facets=facets,
                items=cards,
            )

        if cache_key is not None:
            try:
                caches["default"].set(
                    cache_key, _serialize_search_page(result), timeout=SEARCH_CACHE_TTL_SECONDS
                )
            except Exception:
                pass
        return result

    def suggest(
        self,
        *,
        query: str,
        scope: SearchScope = "all",
        display_lang: Literal["en", "hi"] = "en",
        limit: int = 8,
    ) -> SuggestResponse:
        norm_q = normalize_query_text(query)
        clamped_limit = max(1, min(20, int(limit)))

        if len(norm_q) < 2 or scope == "v2":
            return SuggestResponse(query=query, items=[])

        gen = get_search_cache_generation()
        digest = hashlib.sha256(
            f"{norm_q}|{scope}|{display_lang}|{clamped_limit}".encode()
        ).hexdigest()
        cache_key = f"suggest:v1:{gen}:{digest}"
        try:
            cached = caches["default"].get(cache_key)
            if isinstance(cached, list):
                return SuggestResponse(
                    query=query,
                    items=[
                        SuggestItem(
                            id=UUID(it["id"]),
                            slug=it["slug"],
                            kind=it["kind"],
                            title=it["title"],
                            breadcrumb=list(it["breadcrumb"]),
                        )
                        for it in cached
                    ],
                )
        except Exception:
            pass

        # Narrow query hitting ONLY suggest_text via partial pg_trgm GIN index (zero JOINs)
        pub_book_ids = _get_public_verified_book_ids()
        if not pub_book_ids:
            return SuggestResponse(query=query, items=[])

        qs = TopicChunk.objects.filter(
            visibility=SourceBook.Visibility.PUBLIC_OPEN,
            status=SourceBook.Status.VERIFIED,
            book_id__in=pub_book_ids,
        )
        proj = (
            "id",
            "slug",
            "title_en",
            "title_hi",
            "board_id",
            "class_level_id",
            "subject_id",
        )

        # Fast path 1: GIN-indexed word-prefix tsquery (matches any EN/HI/Hinglish word prefix in <5ms)
        prefix_tokens = [t for t in re.findall(r"[\w\u0900-\u097F]+", norm_q, re.UNICODE) if t]
        rows: list[dict[str, Any]] = []
        if prefix_tokens:
            raw_tsq = " & ".join(f"{tok}:*" for tok in prefix_tokens[:4])
            prefix_sq = SearchQuery(raw_tsq, config="simple", search_type="raw")
            rows = list(qs.filter(search_vector=prefix_sq).values(*proj)[:clamped_limit])

        # Fast path 2: GIN-accelerated substring match for mid-word substrings
        if len(rows) < clamped_limit:
            seen_ids = {r["id"] for r in rows}
            remaining = clamped_limit - len(rows)
            sub_rows = list(
                qs.filter(suggest_text__contains=norm_q)
                .exclude(id__in=seen_ids)
                .values(*proj)[:remaining]
            )
            rows.extend(sub_rows)

        # Typo-tolerant fallback via pg_trgm word_similarity only when exact/prefix yields < limit
        if len(rows) < clamped_limit and len(norm_q) >= 3:
            seen_ids = {r["id"] for r in rows}
            remaining = clamped_limit - len(rows)
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute("SET LOCAL pg_trgm.word_similarity_threshold = 0.35;")
                fuzzy_rows = list(
                    qs.filter(suggest_text__trigram_word_similar=norm_q)
                    .exclude(id__in=seen_ids)
                    .annotate(sim=TrigramWordSimilarity(norm_q, "suggest_text"))
                    .order_by("-sim", "id")
                    .values(*proj)[:remaining]
                )
            rows.extend(fuzzy_rows)

        tax_map = _get_taxonomy_lookup_map()
        items: list[SuggestItem] = []
        for row in rows:
            title, _, _ = localize_pair(
                name_en=row["title_en"] or row["slug"],
                name_hi=row["title_hi"] or "",
                requested_lang=display_lang,
            )
            crumbs = build_breadcrumb(
                row["board_id"],
                row["class_level_id"],
                row["subject_id"],
                display_lang=display_lang,
                tax_map=tax_map,
            )
            items.append(
                SuggestItem(
                    id=row["id"],
                    slug=row["slug"],
                    kind="topic",
                    title=title,
                    breadcrumb=crumbs,
                )
            )

        try:
            caches["default"].set(
                cache_key,
                [
                    {
                        "id": str(it.id),
                        "slug": it.slug,
                        "kind": it.kind,
                        "title": it.title,
                        "breadcrumb": it.breadcrumb,
                    }
                    for it in items
                ],
                timeout=SUGGEST_CACHE_TTL_SECONDS,
            )
        except Exception:
            pass

        return SuggestResponse(query=query, items=items)

    def related(
        self,
        *,
        topic_id: UUID,
        display_lang: Literal["en", "hi"] = "en",
        limit: int = 5,
    ) -> list[SearchCard]:
        clamped_limit = max(1, min(20, int(limit)))
        source = (
            TopicChunk.objects.public_verified()
            .only("id", "title_en", "title_hi", "embedding")
            .filter(id=topic_id)
            .first()
        )
        if source is None:
            raise Http404("Topic not found.")

        tax_map = _get_taxonomy_lookup_map()
        if source.embedding is not None:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute("SET LOCAL hnsw.iterative_scan = relaxed_order;")
                rows = list(
                    TopicChunk.objects.public_verified()
                    .filter(embedding__isnull=False)
                    .exclude(id=source.id)
                    .annotate(distance=CosineDistance("embedding", source.embedding))
                    .order_by(CosineDistance("embedding", source.embedding))
                    .values_list("id", "distance")[:clamped_limit]
                )
            ordered = [(cid, max(0.0, 1.0 - float(dist))) for cid, dist in rows]
        else:
            fallback_query = normalize_query_text(source.title_en or source.title_hi or "")
            if not fallback_query:
                return []
            sq = SearchQuery(fallback_query, config="simple", search_type="plain")
            rows = list(
                TopicChunk.objects.public_verified()
                .exclude(id=source.id)
                .filter(search_vector=sq)
                .annotate(rank=SearchRank(F("search_vector"), sq, weights=[0.1, 0.2, 0.4, 1.0]))
                .order_by("-rank", "id")
                .values_list("id", "rank")[:clamped_limit]
            )
            ordered = [(cid, float(r or 0.0)) for cid, r in rows]

        return self._hydrate_cards(
            ordered,
            query="",
            display_lang=display_lang,
            include_internal=False,
            tax_map=tax_map,
        )


_DEFAULT_BACKEND = PostgresHybridSearchBackend()


def get_search_backend() -> SearchBackend:
    """Return the active SearchBackend implementation (pluggable escape hatch)."""
    return _DEFAULT_BACKEND
