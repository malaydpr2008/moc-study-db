# 06 · Vertical Slice Roadmap (End-to-End Plan)

Every slice delivers a working, tested, verifiable increment. `malay-online-classes` is **never modified** in any slice.

---

## Slice 001 — Foundation, Docker Stack & Taxonomy Core
- Scaffold repo (`apps/api`, `apps/web`, `packages/doc-extractor`, `packages/api-client`, `infra/docker`).
- Configure Django 5 + Django Ninja + Postgres (`moc_study_db` with `pg_trgm`, `unaccent`, `pgvector`) + Redis + Celery (`ocr` and `default` queues) on `shared_data_net`.
- Implement `TaxonomyNode`, `Tag`, `MediaAsset`, and Super Admin seed command + initial CBSE/RBSE/Subject taxonomy seed.
- **Gate:** `docker compose up`, health checks pass, `/docs` serves OpenAPI 3.1, automated pytest suite passes.

## Slice 002 — Vendor `N:\` Extraction Engine & V1 PDF Ingestion Pipeline
- Copy core modules from `N:\document-conversion-workspace\scripts\` into `packages/doc-extractor/` (`extract_text.py`, `documents.py`, `glyph_decoder.py`, `glyphmaps/`, `layout.py`, `ocr.py`, `staging.py`, `stage_*.py`).
- Build `worker-ocr` Dockerfile with `tesseract-ocr` + `Devanagari.traineddata` (`tessdata_best`).
- Implement `SourceBook`, `ExtractionJob`, `BookPage`, `BookChapter`, `TopicChunk`.
- Add textbook extensions: table preservation, LaTeX math detection, figure bounding-box cropping into `MediaAsset`, and automatic chapter/topic splitting.
- Add CLI + Studio API to upload a PDF, run resumable extraction, and inspect `flagged_words`.
- **Gate:** Ingest 1 real English + 1 real Hindi textbook PDF end-to-end; verify exact text, glyph decoding, 3-pass OCR, figure crops, and page citations.

## Slice 003 — Metadata Enrichment & Hybrid Search API (`/api/v1/`)
- Implement automated metadata extraction (keywords, Hinglish `search_aliases`, summaries, `content_signals`, syllabus tags) + manual override endpoints.
- Implement `SearchBackend` abstraction with weighted Postgres FTS (`A/B/C/D`), `pg_trgm`, denormalized composite indexes, partial `pgvector` HNSW + iterative scans, and Redis query-embedding cache (per [07-search-architecture.md](07-search-architecture.md)).
- Expose public `/api/v1/taxonomy`, `/api/v1/books`, `/api/v1/topics/{id}`, `/api/v1/topics/{id}/related`, `/api/v1/search/suggest`, and `/api/v1/search` (compact cards + snippets + facet counts).
- **Security & Perf Gate:** Automated tests prove `internal_only` rows NEVER leak across any search mode, and 50K-row synthetic benchmark hits `< 20ms` p95 for `/suggest` and `< 100ms` p95 for hybrid `/search`.

## Slice 004 — Scoped RBAC, Audit Log & V1 Verification Studio UI
- Implement `Role`, `UserScopeAssignment` (subject/class/course scoping), `AuditLog`, and Super Admin RBAC management UI in Next.js Studio.
- Build the **V1 Verification Workspace** in Next.js Studio for non-technical staff:
  - Split-screen PDF page image on the left + editable structured text & metadata on the right.
  - Inline `flagged_words` resolver (1-click accept/edit).
  - Visual chunk splitter/merger + "Mark Verified" button.
- **Gate:** Non-technical operator can verify a chapter, fix OCR flags, edit metadata, and publish it to V1 without touching a terminal.

## Slice 005 — V2 Curated Guided Course Engine (Copy-on-Curate & Publishing)
- Implement `CuratedCourse`, `CourseModule`, `StudyUnit`, `StudyBlock`, `CourseSnapshot`, `Revision`, and `ReviewComment`.
- Build **Copy-on-Curate** flow: experts search V1 by metadata, pull topics into V2 units (cloning blocks with provenance links), and refine into typed blocks (`explanation`, `formula`, `worked_example`, `key_takeaway`, `common_mistake`, `diagram`, `checkpoint_question`).
- Build **V2 Course Builder & Review Queue** in Next.js Studio: block editor with live KaTeX + Devanagari preview, submit-for-review, side-by-side diff review, block comments, 1-click publish snapshot, and 1-click rollback.
- **Gate:** Full non-technical workflow tested: Expert drafts V2 course from V1 → Reviewer comments → Expert revises → Reviewer publishes immutable `v1.0` snapshot → Expert edits `v1.1-draft` while live API still serves `v1.0`.

## Slice 006 — Public V2 API, Offline Sync Bundles, API Keys & Edge Caching
- Expose `/api/v2/courses`, `/api/v2/courses/{slug}`, `/api/v2/courses/{slug}/full`, `/api/v2/courses/{slug}/units/{unit_slug}`.
- Implement offline sync endpoints: `GET /api/v2/courses/{slug}/bundle`, `GET /api/v1/books/{slug}/bundle`, and `POST /api/v2/sync/manifest` (with SHA-256 media deduplication & gzip/brotli).
- Implement `ApiKey` management (Admin UI + hashed keys + tiers), Redis token-bucket rate limiting, `ETag` + `stale-if-error` Cloudflare cache headers, and optional Cloudflare R2 static bundle mirror on publish.
- Implement signed outbound `WebhookSubscription` delivery (with retries & delivery log) and auto-generate `packages/api-client` from OpenAPI schema.
- **Gate:** Load test simulated public traffic through Caddy/cache headers; verify rate-limit headers, ETag `304`, bundle delta sync, and webhook HMAC signatures.

## Slice 007 — Public Study Library (Web PWA + Offline IndexedDB Cache)
- Build the bilingual (EN/HI) Public Library inside `apps/web` (`/`, `/explore`, `/courses/[slug]`, `/books/[slug]`, `/offline`).
- Wire `< 20ms` typeahead search bar, faceted filters, KaTeX + Devanagari reader, and printable study sheets.
- Implement PWA Service Worker + **IndexedDB (Dexie.js)** offline course & book storage with download size display, progress bar, "Check for Updates" delta sync, and offline storage manager.
- **Gate:** Download a V2 course in Chrome, turn off the local server (simulating a power cut), reload `/offline` and `/courses/[slug]`, and verify full reading + formulas + diagrams work with zero network.

## Slice 008 — Advanced Quality Features & Production Ops
- **V1 → V2 Drift Alerts:** Flag V2 `StudyBlock`s referencing an older `source_chunk_version` when V1 is updated.
- **Bulk Import / Export:** Import pre-cleaned Markdown from `N:\` `doc-convert` directly into V1; export V2 courses as clean JSON/Markdown/printable PDF handouts.
- **OCR Accuracy Regression Suite & Duplicate Topic Detection** (`pgvector` cosine similarity across book editions).
- **Production Ops & Developer Portal:** `compose.prod.yml`, Caddyfile, Cloudflare Tunnel + R2 mirror config, automated daily `pg_dump` + media backup/restore runbook, observability hooks, and `/developers` portal.

## Slice 009 — Offline-First Mobile App (`apps/mobile`, React Native / Expo)
- Build the student mobile app consuming the same `/api/v1`, `/api/v2`, and `/api/v2/sync/manifest` endpoints via `packages/api-client`.
- Embed local **SQLite + FTS5** database for downloaded V2 courses and open V1 books, plus SHA-256-deduplicated local figure storage.
- Support 1-tap course/chapter downloads, offline full-text search inside downloaded material, background delta updates when Wi-Fi returns, and seamless reading during home-server power cuts.
- **Gate:** Airplane-mode test on Android device: search inside downloaded Hindi & English courses, open formulas/diagrams, reconnect and pull a `v1.1` delta update.
