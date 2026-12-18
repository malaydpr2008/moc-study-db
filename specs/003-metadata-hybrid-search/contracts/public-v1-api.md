# API Contracts: Public V1 Discovery, Hybrid Search & Studio Enrichment

**Feature**: `003-metadata-hybrid-search` | **Date**: 2026-12-18

All endpoints are mounted on the Django Ninja API (`apps/api/core/api.py`, OpenAPI 3.1 at `/api/schema` and `/docs`). All errors return RFC 7807 `application/problem+json`.

---

## 1. Public Caching & Language Conventions (`/api/v1/*`)

- **Language Resolution**: `?lang=en|hi` query parameter, falling back to `Accept-Language` header, defaulting to `en`. Localized responses include `lang` and `fallback: bool`.
- **Edge Caching Headers**:
  - Catalog reads (`/api/v1/taxonomy`, `/api/v1/tags`, `/api/v1/books*`, `/api/v1/topics*`):
    `Cache-Control: public, s-maxage=3600, stale-while-revalidate=86400, stale-if-error=604800` + strong `ETag` (`If-None-Match` → `304 Not Modified`).
  - Search & Suggest (`/api/v1/search`, `/api/v1/search/suggest`):
    `Cache-Control: public, s-maxage=300, stale-while-revalidate=3600, stale-if-error=604800` + strong `ETag`.
  - Book/Chapter/Topic responses include `X-Content-License: <book.license>`.
- **Studio Endpoints (`/api/studio/*`)**: Require `StudioStaffAuth` (401 RFC 7807 when unauthenticated) and always emit `Cache-Control: private, no-store` with no `ETag`.

---

## 2. Public Search & Typeahead Endpoints (`/api/v1/`)

### `GET /api/v1/search/suggest`

Instant typo-tolerant typeahead (`< 20ms` p95 target) strictly scoped to `public_open` + `verified` records.

- **Query Parameters**:
  - `q: str` (required; if trimmed length `< 2`, returns `{"query": q, "items": []}` immediately)
  - `scope: Literal["v1", "v2", "all"] = "all"`
  - `lang: Literal["en", "hi"] | None = None`
  - `limit: int = 8` (clamped `1..20`)
- **Response `200 OK`**:
  ```json
  {
    "query": "dwigh",
    "items": [
      {
        "id": "uuid",
        "slug": "quadratic-equations-intro",
        "kind": "topic",
        "title": "द्विघात समीकरण",
        "breadcrumb": ["CBSE", "Class 10", "Mathematics"]
      }
    ]
  }
  ```

### `GET /api/v1/search`

Unified bilingual & Hinglish hybrid search (`< 100ms` p95 target) returning compact cards + highlighted snippets + single-round-trip facet counts + cursor pagination.

- **Query Parameters**:
  - `q: str = ""`
  - `scope: Literal["v1", "v2", "all"] = "all"`
  - `board: str | None = None` (taxonomy slug or UUID)
  - `class_level: str | None = None` (taxonomy slug or UUID)
  - `subject: str | None = None` (taxonomy slug or UUID)
  - `lang: Literal["en", "hi"] | None = None` (display language + optional content filter via `content_lang`)
  - `content_lang: str | None = None` (e.g., `eng`, `hin`, `hin+eng`, `san`)
  - `tags: str | None = None` (comma-separated tag slugs)
  - `difficulty: Literal["foundational", "standard", "advanced"] | None = None`
  - `has_formulas: bool | None = None`
  - `has_examples: bool | None = None`
  - `mode: Literal["keyword", "semantic", "hybrid"] | None = None` (defaults to `hybrid` when `q` has ≥ 2 words, `keyword` otherwise)
  - `cursor: str | None = None` (invalid cursor → `400` RFC 7807)
  - `limit: int = 20` (clamped `1..50`)
- **Response `200 OK`** (strictly compact cards — NEVER includes `body_markdown` or `blocks`):
  ```json
  {
    "query": "quadratic formula",
    "mode": "hybrid",
    "total_estimate": 42,
    "next_cursor": "eyJvIjoyMH0=",
    "facets": {
      "subjects": [{"slug": "mathematics", "name": "Mathematics", "count": 42}],
      "classes": [{"slug": "class-10", "name": "Class 10", "count": 28}],
      "boards": [{"slug": "cbse", "name": "CBSE", "count": 42}],
      "languages": [{"code": "eng", "count": 30}, {"code": "hin", "count": 12}],
      "scope": {"v1": 42, "v2": 0}
    },
    "items": [
      {
        "id": "uuid",
        "scope": "v1",
        "slug": "quadratic-formula",
        "book_slug": "cbse-10-maths",
        "title": "Quadratic Formula",
        "lang": "en",
        "fallback": false,
        "breadcrumb": ["CBSE", "Class 10", "Mathematics"],
        "snippet": "Use the <mark>quadratic formula</mark> x = (-b ± √D)/2a...",
        "language": "eng",
        "difficulty": "standard",
        "badges": {
          "has_formulas": true,
          "has_examples": true,
          "has_exercises": false,
          "diagram_count": 1
        },
        "page_start": 73,
        "page_end": 75,
        "score": 0.0321
      }
    ]
  }
  ```

---

## 3. Public V1 Library Read Endpoints (`/api/v1/`)

All book/chapter/topic endpoints enforce `SourceBook(visibility="public_open", status="verified")` and `TopicChunk(visibility="public_open", status="verified")`. Any `internal_only` or non-verified record returns `404` RFC 7807.

- **`GET /api/v1/taxonomy`** *(existing from Slice 001; now verified with edge caching + `ETag`)*
- **`GET /api/v1/tags`** *(existing from Slice 001; now verified with edge caching + `ETag`)*
- **`GET /api/v1/books`**:
  - Query params: `board`, `class_level`, `subject`, `lang` (display), `content_lang`, `license`, `cursor`, `limit` (default 20, max 50).
  - Returns `{items: [PublicBookCardOut], next_cursor, total, facets}`.
- **`GET /api/v1/books/{slug}`**:
  - Returns `PublicBookDetailOut` (book metadata, license, taxonomy breadcrumbs, ordered `chapters[]` with verified topic counts) + `X-Content-License` header.
- **`GET /api/v1/books/{slug}/chapters/{chapter_slug}`**:
  - Returns `PublicChapterDetailOut` (chapter metadata, localized title, page range, ordered `topics[]` compact summaries for `verified` chunks only) + `X-Content-License` header.
- **`GET /api/v1/topics/{id}`**:
  - Returns `PublicTopicDetailOut` (full verified `TopicChunk`: localized title, `title_en`, `title_hi`, `heading_path`, `page_start`, `page_end`, `language`, `body_markdown`, `blocks`, public `metadata` without internal `_manual_overrides`, `search_aliases`, `tags`, `breadcrumb`, `book_slug`, `chapter_slug`, `version`) + `X-Content-License` header.
- **`GET /api/v1/topics/{id}/related`**:
  - Query params: `limit: int = 5` (clamped `1..20`), `lang: Literal["en", "hi"] | None = None`.
  - Returns `{topic_id, items: [SearchResultCardOut]}` of top-N semantically similar `public_open` + `verified` topics (excluding `{id}` itself), using partial HNSW cosine distance with lexical fallback if the source topic has no embedding yet.

---

## 4. Authenticated Studio Endpoints (`/api/studio/*`)

- **`GET /api/studio/search`**:
  - Same query parameters as `/api/v1/search` plus optional `visibility` (`public_open` | `internal_only`) and `status` (`draft` | `needs_review` | `verified` | `archived`).
  - Returns compact cards including `visibility` and `status` across all matching chunks (including `internal_only` and unverified drafts).
- **`PATCH /api/studio/chunks/{chunk_id}/metadata`**:
  - Body: optional `keywords: list[str]`, `concepts: list[str]`, `summary_en: str`, `summary_hi: str`, `syllabus_codes: list[str]`, `search_aliases: list[str]`, `difficulty: str`, `tag_slugs: list[str]`, `taxonomy_codes: list[str]`.
  - Records every supplied metadata field in `metadata["_manual_overrides"]`, refreshes `suggest_text`, `search_vector`, `tag_slugs`, and `version += 1`.
- **`POST /api/studio/chunks/{chunk_id}/enrich`**:
  - Query/Body: `force: bool = False`.
  - Runs automated metadata enrichment (respecting `_manual_overrides` unless `force=True`), refreshes `suggest_text` and `search_vector`, and returns updated `TopicChunkOut`.
- **`POST /api/studio/chunks/{chunk_id}/verify`**:
  - Query/Body: `sync_index: bool = True` (computes embedding inline if `True` or deterministic provider, else queues Celery `index_topic_chunk`).
  - Transitions `status` → `verified`, updates `suggest_text`, `search_vector`, and `embedding`, bumps Redis search cache generation, and returns `TopicChunkOut`.
- **`POST /api/studio/books/{book_id}/enrich`**:
  - Query/Body: `force: bool = False`, `sync: bool = False`.
  - Runs (or queues via Celery) automated enrichment across all chunks of the book and returns `{book_id, chunks_enriched, queued}`.
