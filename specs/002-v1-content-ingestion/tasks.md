# Tasks: V1 Structured Content Models & Ingestion Pipeline

**Input**: Design documents from `/specs/002-v1-content-ingestion/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/content-import-contract-v1.md`, `contracts/studio-api.md`, `quickstart.md`

**Tests**: Included — Slice 002 explicitly requires automated unit, API, security guardrail, and English + Hindi (Devanagari) E2E gate tests (`SC-001`–`SC-006`).

**Organization**: Tasks are grouped by user story in priority order (`P1` → `P2` → `P3`) so each story is independently testable and deliverable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US5]`) for story phases only
- Every task includes exact file path(s) and quotes data-model constraints verbatim where applicable.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Scaffold the new `library` Django app and wire it into `apps/api/config/settings.py`.

- [X] T001 Create `library` Django app package structure (`__init__.py`, `apps.py`, `ingestion/__init__.py`, `management/__init__.py`, `management/commands/__init__.py`) in `apps/api/library/`
- [X] T002 Register `"library"` in `INSTALLED_APPS` in `apps/api/config/settings.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core V1 models, database constraints/indexes, migrations, Studio auth guard, and denormalized filter/visibility sync helpers required by all user stories.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T003 Implement `SourceBook`, `ImportJob`, `BookPage`, `BookChapter`, and `TopicChunk` models in `apps/api/library/models.py` with all verbatim constraints and indexes from `data-model.md`:
  - `SourceBook`: `slug` unique (`max_length=160`), `license` default `"copyrighted_internal"`, `visibility` default `"internal_only"`, `status` default `"draft"`, `CheckConstraint` `chk_sourcebook_copyright_internal_only` forbidding `license="copyrighted_internal"` with `visibility="public_open"`, and matching `clean()` validation
  - `ImportJob`: `source_format` (`markdown` | `json_bundle` | `zip_bundle`), `status` (`queued` | `running` | `completed` | `failed` | `cancelled`), `source_checksum` (`max_length=64`), composite index `idx_importjob_book_chk_st` on `(book, source_checksum, status)`
  - `BookPage`: `UniqueConstraint(fields=["book", "page_number"], name="uq_bookpage_book_page_number")`, `CheckConstraint(condition=Q(page_number__gte=1), name="chk_bookpage_page_number_pos")`
  - `BookChapter`: `UniqueConstraint(fields=["book", "slug"], name="uq_bookchapter_book_slug")`, `CheckConstraint` `chk_bookchapter_page_range` (`page_end >= page_start` when both set), index `(book, sort_order)`
  - `TopicChunk`: `UniqueConstraint(fields=["book", "slug"], name="uq_topicchunk_book_slug")`, `CheckConstraint` `chk_topicchunk_version_pos` (`version >= 1`), `CheckConstraint` `chk_topicchunk_page_range`, denormalized columns (`visibility`, `board_id`, `class_level_id`, `subject_id`, `difficulty`, `has_formulas`, `has_examples`), `search_vector` (`SearchVectorField`), `embedding` (`VectorField(dimensions=384)`), composite index `idx_chunk_vis_st_lang_sub_cls` on `(visibility, status, language, subject_id, class_level_id)`, GIN index `idx_chunk_metadata_gin` on `metadata`, and `TopicChunkQuerySet.public_verified()`
- [X] T004 Generate and apply Django migration `apps/api/library/migrations/0001_initial.py` against `moc_study_db`
- [X] T005 [P] Register `SourceBook`, `ImportJob`, `BookPage`, `BookChapter`, and `TopicChunk` in Django Admin in `apps/api/library/admin.py`
- [X] T006 [P] Implement `StudioStaffAuth` (Django session auth + HTTP Basic auth requiring `user.is_active and (user.is_staff or user.is_superuser)`, returning RFC 7807 `401`/`403` seam ready for Slice 004 Scoped RBAC) in `apps/api/core/auth.py`
- [X] T007 [P] Implement shared domain service helpers in `apps/api/library/services.py`: copyright/visibility guardrail validation, `resolve_taxonomy_nodes_by_codes()`, `sync_book_denormalized_fields(book)` (propagating `visibility`, `board_id`, `class_level_id`, `subject_id` to child `TopicChunk`s), and `update_topic_chunk()` (atomic `version += 1` + signal refresh)
- [X] T008 Write model constraint, queryset, visibility propagation, and version increment tests in `apps/api/tests/test_library_models.py`

**Checkpoint**: Foundation ready — V1 schema migrated, auth guard and denormalized sync verified.

---

## Phase 3: User Story 1 - Import Structured Textbook Content Bundles (Priority: P1) 🎯 MVP

**Goal**: Validate and load versioned Content Import Contract `v1.0` inputs (`.zip` bundle, JSON bundle, standalone Markdown), safely extract/deduplicate figures into `MediaAsset` by SHA-256, and rewrite relative Markdown figure links to canonical media URLs with zero OCR dependencies.

**Independent Test**: Load valid and invalid `.zip`, `.json`, and `.md` inputs; verify contract version checks, path-traversal/MIME rejection, SHA-256 `MediaAsset` deduplication across chapters/books, and canonical link rewriting.

### Implementation & Tests for User Story 1

- [X] T009 [P] [US1] Implement Content Import Contract `v1.0` Pydantic schemas (`ManifestV1`, `BookMetaV1`, `ChapterInputV1`, `PageInputV1`, `AssetInputV1`) and normalized bundle loaders (`load_zip_bundle`, `load_json_bundle`, `load_markdown_input`) with SHA-256 `source_checksum` computation in `apps/api/library/ingestion/contract.py`
- [X] T010 [P] [US1] Implement safe archive path validation (rejecting `..`, leading `/`, symlinks, oversized entries, disallowed MIME types), image dimension inspection, SHA-256 content-addressed `MediaAsset` ingestion (`assets/<kind>/<sha256[:2]>/<sha256><ext>`), and relative Markdown image link rewriter in `apps/api/library/ingestion/media.py`
- [X] T011 [US1] Write contract validation, zip safety, SHA-256 deduplication, missing-figure warning, and canonical link rewrite unit tests in `apps/api/tests/test_import_contract_and_media.py`

**Checkpoint**: Content Import Contract `v1.0` and SHA-256 media ingestion work independently and pass unit tests.

---

## Phase 4: User Story 2 - Deterministic Chapter & Topic Splitting with Page Provenance (Priority: P1)

**Goal**: Deterministically split imported Markdown (explicit manifest chapters or single-document heading hierarchy) into ordered `BookChapter`, `TopicChunk`, and optional `BookPage` records while preserving LaTeX math, Markdown tables, fenced code blocks, and Devanagari/Sanskrit Unicode text, and computing `page_start`/`page_end`, `heading_path`, `blocks`, `has_formulas`, and `has_examples`.

**Independent Test**: Run the splitter on multi-chapter English and Hindi (Devanagari) Markdown documents with `<!-- pNNNN -->` anchors, `$$` math blocks, Markdown tables, fenced code blocks, and duplicate headings; assert exact chapters, chunks, unique slugs, page ranges, and structural signals.

### Implementation & Tests for User Story 2

- [X] T012 [US2] Implement deterministic Markdown state-machine parser & splitter (`split_document_to_chapters_and_chunks`, `extract_page_slices`, `extract_blocks_and_signals`, Unicode-safe deterministic unique slug generator) in `apps/api/library/ingestion/splitter.py`
- [X] T013 [US2] Write comprehensive splitter tests (explicit manifest vs heading-based chapters, English + Hindi `अध्याय`/`अभ्यास` patterns, `<!-- pNNNN -->` anchors & unanchored Markdown, LaTeX `$...$`/`$$...$$`, tables, `#` inside code/math blocks, duplicate heading slugs, `has_formulas`/`has_examples`/`blocks`) in `apps/api/tests/test_splitter.py`

**Checkpoint**: Deterministic bilingual splitting and page provenance work independently and pass unit tests.

---

## Phase 5: User Story 3 - Idempotent Re-Import & Provenance Safety (Priority: P2)

**Goal**: Orchestrate end-to-end ingestion (`SourceBook` upsert, `ImportJob` lifecycle, `BookPage`/`BookChapter`/`TopicChunk` persistence) with `source_checksum` idempotency, `verified` chunk protection (plus explicit `force=True` override), Celery `default` queue task, and `manage.py import_book` CLI.

**Independent Test**: Import a bundle twice via pipeline and CLI; verify 0 duplicate records on identical checksum; re-import an updated bundle and verify `draft` chunks update while `verified` chunks are preserved with warnings unless `--force` is passed.

### Implementation & Tests for User Story 3

- [X] T014 [US3] Implement end-to-end idempotent import orchestrator (`execute_import_job`, `import_bundle_from_bytes`) in `apps/api/library/ingestion/pipeline.py` handling `SourceBook` creation/lookup, `source_checksum` idempotency short-circuit, `BookPage`/`BookChapter`/`TopicChunk` upserts, `verified` chunk protection + `force` override (`version += 1`, status → `needs_review`), denormalized filter sync, and `ImportJob` progress/warnings/error logging
- [X] T015 [P] [US3] Implement Celery task `run_import_job` on the `default` queue in `apps/api/library/tasks.py` reading staged upload payload and invoking `execute_import_job`
- [X] T016 [P] [US3] Implement CLI management command `python manage.py import_book <path>` (`--format`, `--slug`, `--title`, `--primary-lang`, `--license`, `--visibility`, `--taxonomy`, `--force`, `--dry-run`) in `apps/api/library/management/commands/import_book.py`
- [X] T017 [US3] Write pipeline idempotency, updated-bundle re-import (`verified` protection + `force=True`), failure rollback, Celery task execution, and `import_book` CLI tests (including `--dry-run`) in `apps/api/tests/test_import_pipeline.py`

**Checkpoint**: Full ingestion pipeline + CLI + Celery task work end-to-end with verified idempotency.

---

## Phase 6: User Story 4 - Studio Management of Books, Chapters, Chunks & Import Jobs (Priority: P2)

**Goal**: Expose authenticated `/api/studio/*` endpoints for triggering and inspecting `ImportJob`s (async `202 Accepted` by default + optional `sync=true` returning `201 Created`) and CRUD operations on `SourceBook`, `BookChapter`, and `TopicChunk` with copyright/visibility guardrails, `TopicChunk.version` incrementing, RFC 7807 errors, and `Cache-Control: private, no-store`.

**Independent Test**: Call `/api/studio/*` unauthenticated (expect `401` + `application/problem+json` + `Cache-Control: private, no-store`), then authenticate as staff to run async/sync imports, CRUD books/chapters/chunks, verify copyright guardrail (`422`), and verify `TopicChunk.version` increments on `PATCH`.

### Implementation & Tests for User Story 4

- [X] T018 [P] [US4] Define Pydantic request/response schemas (`ImportJobOut`, `SourceBookIn`, `SourceBookPatch`, `SourceBookOut`, `SourceBookDetailOut`, `BookChapterIn`, `BookChapterPatch`, `BookChapterOut`, `TopicChunkIn`, `TopicChunkPatch`, `TopicChunkOut`) in `apps/api/library/schemas.py`
- [X] T019 [US4] Implement authenticated Studio Ninja router (`/imports`, `/books`, `/books/{id}/chapters`, `/chapters/{id}`, `/books/{id}/chunks`, `/chunks/{id}`) in `apps/api/library/api.py` matching `contracts/studio-api.md` (async `202` default + `sync=true` `201`, RFC 7807 errors, copyright/visibility checks, visibility sync, `TopicChunk.version` increment)
- [X] T020 [US4] Mount `library.api.router` at `/studio` in `apps/api/core/api.py`
- [X] T021 [US4] Write Studio API integration tests covering unauthenticated `401`, non-staff `403`, `Cache-Control: private, no-store`, RFC 7807 errors, async `202` + `sync=true` `201` imports, `SourceBook`/`BookChapter`/`TopicChunk` CRUD, copyright guardrail `422`, book visibility propagation, and `TopicChunk.version` increment in `apps/api/tests/test_studio_api.py`

**Checkpoint**: Studio API endpoints are live in OpenAPI 3.1 (`/api/schema`, `/docs`), protected by `StudioStaffAuth`, and fully tested.

---

## Phase 7: User Story 5 - End-to-End Bilingual Gate Verification (Priority: P3)

**Goal**: Deliver reproducible English and Hindi (Devanagari) textbook bundle fixtures and an automated E2E gate test suite verifying chapters, topic chunks, page citations, deduplicated figures, idempotent re-import, and `< 5s` performance on a 10-chapter synthetic bundle.

**Independent Test**: Run `pytest tests/test_bilingual_e2e_gate.py` and CLI `import_book` on both sample bundles; verify 100% pass rate and `< 5s` 10-chapter import runtime.

### Implementation & Tests for User Story 5

- [X] T022 [P] [US5] Create sample English textbook bundle (`en_quadratic_bundle.zip`) and sample Hindi Devanagari textbook bundle (`hi_vigyan_bundle.zip`) plus generator helper in `apps/api/tests/fixtures/bundles/` (containing `manifest.json` `v1.0`, multi-chapter Markdown, `<!-- pNNNN -->` anchors, inline/display LaTeX, Markdown tables, Devanagari text, and shared/unique PNG figures)
- [X] T023 [US5] Write Slice 002 E2E gate test suite in `apps/api/tests/test_bilingual_e2e_gate.py` verifying: (1) English + Hindi Devanagari bundle import end-to-end via CLI & Studio API, (2) intact LaTeX/tables/Devanagari/page citations, (3) cross-book SHA-256 figure deduplication, (4) idempotent re-import with 0 duplicates, (5) 10-chapter synthetic bundle import completes in `< 5s`, and (6) zero OCR runtime dependencies installed

**Checkpoint**: Slice 002 Roadmap Gate verified automatically.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Linting, OpenAPI schema verification, and full quickstart validation inside the Docker stack.

- [X] T024 [P] Run `ruff check apps/api` and fix any lint/formatting warnings across `apps/api/library/`, `apps/api/core/auth.py`, and `apps/api/tests/`
- [X] T025 Run full `docker compose -f infra/docker/compose.dev.yml exec -T api pytest` and execute all validation commands in `specs/002-v1-content-ingestion/quickstart.md` (CLI English + Hindi import, idempotent re-import, `--dry-run`, OpenAPI `/api/schema` check, zero-OCR assertion)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Starts immediately (`T001` → `T002`)
- **Phase 2 (Foundational)**: Depends on Phase 1; `T003` → `T004`, while `T005`, `T006`, `T007` can run in parallel after `T003`; `T008` validates Phase 2
- **Phase 3 (US1 — Contract & Media)**: Depends on Phase 2 (`T009` and `T010` parallel → `T011`)
- **Phase 4 (US2 — Deterministic Splitter)**: Depends on Phase 2 (can run in parallel with Phase 3: `T012` → `T013`)
- **Phase 5 (US3 — Idempotent Pipeline, Celery & CLI)**: Depends on Phase 3 + Phase 4 (`T014` → `T015`/`T016` parallel → `T017`)
- **Phase 6 (US4 — Studio API)**: Depends on Phase 2 + Phase 5 (`T018` parallelizable earlier → `T019` → `T020` → `T021`)
- **Phase 7 (US5 — Bilingual E2E Gate)**: Depends on Phase 5 + Phase 6 (`T022` → `T023`)
- **Phase 8 (Polish)**: Depends on all phases (`T024` → `T025`)

### Parallel Opportunities

- Phase 2: `T005` (`admin.py`), `T006` (`core/auth.py`), and `T007` (`library/services.py`) touch distinct files and run in parallel.
- Phase 3 & Phase 4: `T009` (`contract.py`), `T010` (`media.py`), and `T012` (`splitter.py`) are completely independent pure-Python/Django modules and can be developed in parallel.
- Phase 5: `T015` (`tasks.py`) and `T016` (`import_book.py`) can be implemented in parallel once `T014` (`pipeline.py`) is ready.

### Implementation Strategy

1. **MVP Core (Phases 1–4)**: V1 schema, Contract `v1.0`, SHA-256 media deduplication, and deterministic bilingual splitter.
2. **Ingestion & API Complete (Phases 5–6)**: Idempotent re-import pipeline, Celery async task, CLI `import_book`, and authenticated `/api/studio/*` CRUD/import endpoints.
3. **Gate & Polish (Phases 7–8)**: English + Hindi Devanagari E2E gate, `< 5s` 10-chapter benchmark, zero-OCR check, and full Docker `pytest` verification.
