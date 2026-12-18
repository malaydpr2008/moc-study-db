# 05 · API Design, Search, Caching & Consumer Integration

## 1. API Conventions
- **Framework:** Django Ninja with auto-generated OpenAPI 3.1 schema at `/api/schema` and interactive docs at `/docs`.
- **Namespaces:**
  - `/api/v1/...` — **V1 Structured Source Library** (Books, Chapters, Topics, Taxonomy, Search)
  - `/api/v2/...` — **V2 Curated Readymade Courses** (Courses, Modules, Study Units, Typed Blocks, Snapshots)
  - `/api/studio/...` — **Internal Editorial & Admin API** (authenticated Studio users only; never cached publicly)
- **Pagination:** Cursor pagination for feeds/search; page-number pagination for Studio admin tables.
- **Errors:** RFC 7807 `application/problem+json`.
- **Localization:** `?lang=en|hi` or `Accept-Language` with deterministic fallback (returns requested language when available, otherwise the other with `fallback: true`).

---

## 2. Core Public & Internal Endpoints

### Shared Discovery & Hybrid Search (details in [07-search-architecture.md](07-search-architecture.md))
- `GET /api/v1/taxonomy` — Full or filtered curriculum tree (`?kind=board|class_level|subject&parent=...`)
- `GET /api/v1/tags` — All active metadata tags
- `GET /api/v1/search/suggest` — **Instant Typeahead (`< 20ms`)**
  - Query params: `q`, `scope=v1|v2|all`, `lang`, `limit` (default 8)
  - Queries only titles, keywords, and Hinglish `search_aliases` via `pg_trgm` + Redis cache; returns `{id, slug, kind, title, breadcrumb}`.
- `GET /api/v1/search` — **Unified Hybrid Search (`< 100ms`)**
  - Query params: `q`, `scope=v1|v2|all`, `board`, `class_level`, `subject`, `lang`, `tags`, `difficulty`, `has_formulas`, `has_examples`, `mode=keyword|semantic|hybrid`, `cursor`
  - Combines weighted Postgres FTS (`A/B/C/D`) + `pg_trgm` typo tolerance + `pgvector` HNSW iterative scans via Reciprocal Rank Fusion (RRF).
  - Returns **compact cards** + `ts_headline` highlighted snippets + single-round-trip **facet counts** (never full `body_markdown` or `blocks`).

### V1 — Source Book & Topic Library (Verified + `public_open` only on public keys)
- `GET /api/v1/books` — List books with facets (`board`, `class_level`, `subject`, `lang`, `license`)
- `GET /api/v1/books/{slug}` — Book metadata + chapter TOC
- `GET /api/v1/books/{slug}/chapters/{chapter_slug}` — Chapter + ordered topic summaries
- `GET /api/v1/topics/{id}` — Full structured `TopicChunk` (Markdown, typed blocks, figures, metadata, page citation)
- `GET /api/v1/topics/{id}/related` — Top-N semantically similar topics via `pgvector`

### V2 — Readymade Curated Courses (Published Snapshots only)
- `GET /api/v2/courses` — List published courses with facets (`board`, `class_level`, `subject`, `level`, `lang`, `tags`)
- `GET /api/v2/courses/{slug}` — Course overview, outcomes, prerequisites, module/unit outline, version & `updated_at`
- `GET /api/v2/courses/{slug}/full` — Full immutable `CourseSnapshot` (ideal for static generation)
- `GET /api/v2/courses/{slug}/units/{unit_slug}` — Single `StudyUnit` with ordered typed `StudyBlock`s and source citations
- `GET /api/v2/courses/{slug}/bundle?v={version}` — Self-contained compressed offline bundle (`CourseSnapshot` + SHA-256 `media_manifest`)
- `GET /api/v1/books/{slug}/bundle?chapters=...` — Self-contained offline bundle for `public_open` V1 books/chapters
- `POST /api/v2/sync/manifest` — Lightweight delta check (`[{slug, version}]` → returns only courses with newer versions) — see [08-public-library-and-offline-sync.md](08-public-library-and-offline-sync.md)

---

## 3. Access Tiers, API Keys & Rate Limiting

Every public request goes through **Cloudflare Edge Cache** first; cache misses hit Redis rate limiting on the home server:

| Tier | Auth | Rate Limit (cache miss) | Access Scope |
|---|---|---|---|
| **Anonymous Public** | None | 60 req/min per IP | `public_open` V1 + published V2 |
| **Registered Public Key** | `X-API-Key: msk_pub_...` | 300 req/min per key | `public_open` V1 + published V2 + higher page limits |
| **Partner / Institute Key** | `X-API-Key: msk_prt_...` | 1,000 req/min per key | Same + webhook subscriptions on course publish |
| **Internal Service Key** | `X-API-Key: msk_int_...` (over `shared_data_net`) | Unlimited | Internal Docker network; can read `internal_only` if explicitly scoped; receives ISR webhooks |

- Keys are stored **hashed (SHA-256)**; only the prefix (`msk_pub_a1b2`) is visible in Admin UI after creation.
- Responses include standard rate-limit headers (`X-RateLimit-Limit`, `X-RateLimit-Remaining`, `Retry-After`) and attribution headers (`X-Content-License`).

---

## 4. Caching & Webhook Invalidation (Home Server Protection)

1. **Cloudflare Edge + Power-Cut Resilience Caching:**
   - Immutable published bundles & snapshots (`/api/v2/courses/{slug}/bundle?v=3`): `Cache-Control: public, max-age=86400, s-maxage=2592000, immutable`
   - Dynamic public reads (`/api/v1/books`, `/api/v2/courses`): `Cache-Control: public, s-maxage=3600, stale-while-revalidate=86400, stale-if-error=604800` + strong `ETag` (keeps serving cached public reads from Cloudflare even during a home-server power cut)
   - Optional Cloudflare R2 static mirror on publish for 100% download uptime during extended home-server outages (see [08-public-library-and-offline-sync.md](08-public-library-and-offline-sync.md))
   - Studio endpoints (`/api/studio/*`): `Cache-Control: private, no-store`
2. **Redis Read-Through Cache:** Caches hot taxonomy trees, course snapshots, and top search queries inside the API so Postgres stays idle under read spikes.
3. **Outbound Webhooks (HMAC-SHA256 signed):**
   - Events: `v1.book.verified`, `v2.course.published`, `v2.course.updated`, `v2.course.archived`
   - When `malay-online-classes` (or any consumer) subscribes later, it receives a signed webhook with `{event, slug, version}` to trigger Next.js ISR revalidation automatically—zero polling required.
