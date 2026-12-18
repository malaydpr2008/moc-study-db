# Implementation Plan: V1 Structured Content Models & Ingestion Pipeline

**Branch**: `002-v1-content-ingestion` | **Date**: 2026-12-18 | **Spec**: [spec.md](file:///z:/moc-study-db/specs/002-v1-content-ingestion/spec.md)  
**Input**: Feature specification from `specs/002-v1-content-ingestion/spec.md`

## Summary

Deliver Slice 002 of `moc-study-db`: the Version 1 Structured Source Library data model (`SourceBook`, `ImportJob`, `BookPage`, `BookChapter`, `TopicChunk`), a versioned **Content Import Contract (`v1.0`)** supporting `.zip` bundles, JSON bundles, and standalone Markdown with `<!-- pNNNN -->` page anchors, a deterministic bilingual (English + Hindi Devanagari) chapter/topic splitter preserving LaTeX math and Markdown tables, SHA-256 deduplicated figure ingestion into `MediaAsset`, idempotent re-import with `verified` chunk protection, Celery async + optional sync execution, a CLI management command (`manage.py import_book`), authenticated Studio CRUD/import endpoints (`/api/studio/*`), and an automated English + Hindi Devanagari end-to-end verification gate.

## Technical Context

**Language/Version**: Python 3.12+  
**Primary Dependencies**: Django 5.1+, Django Ninja 1.3+ (Pydantic v2), psycopg 3.2+, pgvector 0.3.6+, Celery 5.4+ (Redis broker, `default` queue) — zero OCR/Tesseract/PyMuPDF dependencies  
**Storage**: PostgreSQL (`moc_study_db` with `pg_trgm`, `unaccent`, `pgvector`) + local content-addressed media volume (`MEDIA_ROOT=/study-media`)  
**Testing**: `pytest` + `pytest-django` inside Docker `api` container (`docker compose -f infra/docker/compose.dev.yml exec -T api pytest`)  
**Target Platform**: Linux Docker containers (`api`, `worker-default`, `postgres`, `redis`) on `shared_data_net`  
**Project Type**: Standalone web API monorepo (`apps/api`)  
**Performance Goals**: Deterministic parsing, figure deduplication, and persistence of a 10-chapter textbook bundle (50–100 topic chunks, 20 figures) in `< 5s` on local hardware  
**Constraints**:
- Strict separation from `malay-online-classes` (Constitution Principle I)
- Zero OCR / raw PDF conversion dependencies (Constitution v2.0.0 Principle IV)
- `internal_only` default visibility & DB + API enforcement against `copyrighted_internal` + `public_open` (Constitution Principle III)
- `Cache-Control: private, no-store` and RFC 7807 `application/problem+json` on all `/api/studio/*` endpoints (Constitution Principle V)
**Scale/Scope**: Slice 002 backend models, ingestion pipeline, CLI, Studio API, and bilingual fixtures/tests (Studio UI lands in Slice 004; FTS/pgvector search indexing lands in Slice 003).

## Constitution Check

*GATE: Evaluated pre-design and re-verified post-design against `.specify/memory/constitution.md` (`v2.0.0`).*

| Principle | Status | Verification |
|---|---|---|
| **I. Strict Separation & Standalone Operation** | PASS | All changes confined to `z:\moc-study-db\apps\api\`; zero references to `malay-online-classes`. |
| **II. Two-Tier Knowledge Integrity (V1 vs V2)** | PASS | V1 models faithfully preserve source text, page anchors, and figure provenance; `TopicChunk.version` increments monotonically on edit; re-import protects `verified` chunks by default and never touches V2. |
| **III. Security, Licensing & Scoped RBAC** | PASS | `SourceBook` defaults to `internal_only`; DB `CheckConstraint` + API validation forbid `copyrighted_internal` + `public_open`; `/api/studio/*` guarded by reusable `StudioStaffAuth` ready for Slice 004 Scoped RBAC; zip traversal/bomb checks enforced. |
| **IV. Non-Technical Editorial First & Bilingual Indian-Font Native** | PASS | First-class English + Hindi Devanagari (`अध्याय`, `अभ्यास`) + Sanskrit + LaTeX preservation; zero OCR/Tesseract runtime dependencies; Studio API prepares full non-technical UI workflow for Slice 004. |
| **V. Offline-First, Edge-Cached & Performance-Gated Delivery** | PASS | `EdgeCachingMiddleware` enforces `Cache-Control: private, no-store` on `/api/studio/*`; SHA-256 content-addressed `MediaAsset` deduplication; denormalized primary filter columns + composite index on `TopicChunk` prepare for Slice 003 `<20ms`/`<100ms` search gates. |

## Project Structure

### Documentation (this feature)

```text
specs/002-v1-content-ingestion/
├── plan.md                                     # This file
├── research.md                                 # Phase 0 architectural decisions
├── data-model.md                               # V1 entity schemas, constraints, indexes
├── quickstart.md                               # End-to-end validation commands
├── contracts/
│   ├── content-import-contract-v1.md           # Versioned v1.0 .zip / .json / .md contract
│   └── studio-api.md                           # /api/studio/* endpoints & auth contract
├── checklists/
│   └── requirements.md                         # Spec quality checklist (16/16 pass)
└── tasks.md                                    # Phase 2 task breakdown
```

### Source Code (repository root)

```text
apps/api/
├── config/
│   └── settings.py                             # Register "library" in INSTALLED_APPS
├── core/
│   ├── api.py                                  # Mount studio_router at /studio
│   └── auth.py                                 # StudioStaffAuth (Session + Basic, Slice 004 RBAC seam)
├── library/                                    # NEW Django app for V1 Source Library
│   ├── __init__.py
│   ├── apps.py
│   ├── models.py                               # SourceBook, ImportJob, BookPage, BookChapter, TopicChunk
│   ├── migrations/
│   │   └── 0001_initial.py
│   ├── admin.py                                # Django admin registrations
│   ├── schemas.py                              # Pydantic schemas for Studio CRUD & ImportJob
│   ├── services.py                             # Denormalized sync, copyright/visibility guardrails, CRUD helpers
│   ├── api.py                                  # /api/studio/imports, /books, /chapters, /chunks
│   ├── tasks.py                                # Celery run_import_job (default queue)
│   ├── ingestion/
│   │   ├── __init__.py
│   │   ├── contract.py                         # Content Import Contract v1.0 Pydantic models & loaders
│   │   ├── media.py                            # Safe zip extraction, SHA-256 MediaAsset dedupe, link rewriting
│   │   ├── splitter.py                         # Deterministic chapter/topic/page splitter & block/signal extractor
│   │   └── pipeline.py                         # Idempotent end-to-end import orchestrator
│   └── management/
│       └── commands/
│           └── import_book.py                  # CLI: python manage.py import_book <path>
└── tests/
    ├── fixtures/
    │   └── bundles/                            # Programmatic fixture builders + English & Hindi sample bundles
    ├── test_library_models.py                  # Models, constraints, visibility sync, version bump
    ├── test_import_contract_and_media.py       # Contract v1.0 validation, zip safety, SHA-256 dedupe
    ├── test_splitter.py                        # Deterministic splitting, LaTeX, tables, Devanagari, anchors
    ├── test_import_pipeline.py                 # Idempotency, verified chunk protection, force overwrite, CLI
    ├── test_studio_api.py                      # Auth, no-store, RFC 7807, CRUD, async/sync imports
    └── test_bilingual_e2e_gate.py              # Slice 002 E2E gate: English + Hindi Devanagari bundles
```

**Structure Decision**: Single new Django app `apps/api/library/` with a focused `ingestion/` subpackage and shared `core/auth.py` guard. No changes to `apps/web` or `infra/docker` required in Slice 002 (existing `api` and `worker-default` containers already support everything).

## Complexity Tracking

No Constitution violations or unjustified complexity. All design choices directly reuse Slice 001 infrastructure (`MediaAsset`, `TaxonomyNode`, `Tag`, `EdgeCachingMiddleware`, RFC 7807 `core/errors.py`, Celery `default` queue).
