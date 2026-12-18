# Quickstart Validation Guide: Slice 003 — Metadata Enrichment & Hybrid Search API

**Feature**: `003-metadata-hybrid-search` | **Date**: 2026-12-18

---

## Prerequisites

- Docker Desktop running with the dev stack up:
  ```powershell
  docker compose -f infra/docker/compose.dev.yml up -d
  ```
- Migrations applied (including `library.0002_search_indexes_and_enrichment`):
  ```powershell
  docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py migrate
  ```
- Seed taxonomy & super admin (if fresh DB):
  ```powershell
  docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py seed_taxonomy
  ```

---

## Scenario 1 — Automated Enrichment, Hinglish Aliases & Editorial Override

1. Import the English and Hindi sample bundles via CLI (`manage.py import_book`) or `POST /api/studio/imports?sync=true`:
   ```powershell
   docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py import_book tests/fixtures/bundles/en_quadratic_bundle.zip --license ncert_oer --visibility public_open
   docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py import_book tests/fixtures/bundles/hi_vigyan_bundle.zip --license ncert_oer --visibility public_open
   ```
2. Verify automated enrichment populated `metadata.keywords`, `metadata.summary_en`/`summary_hi`, `metadata.content_signals`, and Romanized Hinglish `search_aliases` on the Hindi chunks.
3. Override metadata via `PATCH /api/studio/chunks/{chunk_id}/metadata` (e.g., add a custom alias `"vigyan prakash"`), then call `POST /api/studio/chunks/{chunk_id}/enrich` (`force=false`) and confirm the manual alias is preserved.
4. Mark the books and chunks `verified` via `PATCH /api/studio/books/{book_id}` and `POST /api/studio/chunks/{chunk_id}/verify`.

---

## Scenario 2 — Public Bilingual/Hinglish Hybrid Search & Typeahead

1. Typeahead suggestion:
   - `GET /api/v1/search/suggest?q=quad` → returns compact suggestion items (`{id, slug, kind, title, breadcrumb}`) with `Cache-Control: public, s-maxage=300...` and strong `ETag`.
   - `GET /api/v1/search/suggest?q=prakash` (Hinglish) → returns the verified Hindi topic.
2. Hybrid & typo-tolerant search:
   - `GET /api/v1/search?q=quadratc&mode=keyword` → returns Quadratic Equations topic via `pg_trgm` typo tolerance.
   - `GET /api/v1/search?q=how+to+find+roots+of+quadratic+equation&mode=hybrid&has_formulas=true` → returns compact cards (no `body_markdown`, no `blocks`), `<mark>` highlighted snippets, single-round-trip `facets`, and `next_cursor`.
3. Public library browsing & `304 Not Modified`:
   - `GET /api/v1/books` → lists verified `public_open` books with facets.
   - `GET /api/v1/books/{slug}` → book detail + chapter outline + `X-Content-License`.
   - `GET /api/v1/topics/{id}` → full verified topic with `ETag`; repeat with `If-None-Match: <etag>` → `304 Not Modified`.
   - `GET /api/v1/topics/{id}/related` → semantically similar verified public topics.

---

## Scenario 3 — Security Isolation Gate (Zero Leakage)

1. Import a copyrighted `internal_only` book and keep a second `public_open` book's chunk in `draft` status.
2. Confirm neither appears in:
   - `GET /api/v1/search?q=...&mode=keyword`
   - `GET /api/v1/search?q=...&mode=semantic`
   - `GET /api/v1/search?q=...&mode=hybrid`
   - `GET /api/v1/search/suggest?q=...`
   - `GET /api/v1/books`, `GET /api/v1/books/{slug}`, `GET /api/v1/topics/{id}`, `GET /api/v1/topics/{id}/related`
3. Confirm authenticated staff **can** find them via `GET /api/studio/search?q=...` with `Cache-Control: private, no-store`.

---

## Scenario 4 — Automated Test Suite & 50K-Row Performance Gate

1. Run the full automated pytest suite (fast, uses deterministic embedding provider):
   ```powershell
   docker compose -f infra/docker/compose.dev.yml exec -T api pytest
   ```
2. Run the 50,000-row synthetic search & typeahead performance benchmark command:
   ```powershell
   docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py benchmark_search --rows 50000 --iterations 30
   ```
   **Expected Gate**:
   - `/api/v1/search/suggest` p95 `< 20 ms`
   - `/api/v1/search` (keyword + facets) p95 `< 60 ms`
   - `/api/v1/search` (hybrid + facets, warm query-embedding cache) p95 `< 100 ms`
   - Zero `internal_only` or unverified rows leaked across all modes.
