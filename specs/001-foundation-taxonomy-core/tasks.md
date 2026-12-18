# Tasks: Foundation, Runtime Stack & Taxonomy Core (Slice 001)

**Input**: Design documents from `/specs/001-foundation-taxonomy-core/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/openapi-v1-foundation.yaml`, `quickstart.md`

**Tests**: Automated `pytest` verification is explicitly required by the Slice 001 quality gate (SC-005). Test tasks are included per user story.

**Organization**: Tasks are grouped by user story to enable independent implementation and verification of each increment.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`, `[US4]`) — used only in User Story phases
- Exact file paths are included in every task

---

## Phase 1: Setup (Shared Workspace Scaffold)

**Purpose**: Establish the standalone monorepo layout (`apps/api`, `apps/web`, `packages/doc-extractor`, `packages/api-client`, `infra/docker`, `scripts`) and root configuration.

- [ ] T001 Create root environment template and ignore rules in `.env.example` and `.gitignore` (defining `POSTGRES_DB=moc_study_db`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL`, `REDIS_URL`, `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `ALLOWED_HOSTS`, `MEDIA_ROOT=/study-media`, `SUPERADMIN_USERNAME`, `SUPERADMIN_EMAIL`, `SUPERADMIN_PASSWORD`)
- [ ] T002 [P] Initialize backend Python project metadata and pytest settings in `apps/api/pyproject.toml` (Python 3.12, Django 5.1+, django-ninja 1.3+, `psycopg[binary]`, `pgvector`, celery 5.4+, redis, django-redis, pytest, pytest-django, httpx)
- [ ] T003 [P] Scaffold placeholder vendored extraction package in `packages/doc-extractor/pyproject.toml` and `packages/doc-extractor/src/doc_extractor/__init__.py`
- [ ] T004 [P] Scaffold placeholder TypeScript API client package in `packages/api-client/package.json` and `packages/api-client/src/index.ts`
- [ ] T005 [P] Create operational scripts directory guide in `scripts/README.md`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core Django 5 + Django Ninja + Postgres extension migration + Celery + RFC 7807 + edge-caching + custom `User` infrastructure that blocks all user stories.

**⚠️ CRITICAL**: Complete all tasks in Phase 2 before starting User Story phases.

- [ ] T006 Initialize Django project entrypoint and settings in `apps/api/manage.py`, `apps/api/config/__init__.py`, `apps/api/config/settings.py`, `apps/api/config/wsgi.py`, and `apps/api/config/asgi.py` (env-driven `moc_study_db` Postgres config, isolated Redis DB/cache config, `AUTH_USER_MODEL="accounts.User"`, `INSTALLED_APPS` registering `core`, `accounts`, `taxonomy`, `media_assets`)
- [ ] T007 [P] Configure Celery app with separate `ocr` and `default` queues in `apps/api/config/celery.py` and export `celery_app` from `apps/api/config/__init__.py`
- [ ] T008 [P] Implement custom UUID `User` model (`AbstractUser` with `id = UUIDField(primary_key=True, default=uuid4, editable=False)` and unique `email = EmailField(unique=True)`) in `apps/api/accounts/models.py`, `apps/api/accounts/admin.py`, and initial migration `apps/api/accounts/migrations/0001_initial.py`
- [ ] T009 [P] Create PostgreSQL extension migration enabling `pg_trgm`, `unaccent`, and `vector` (`pgvector`) in `apps/api/core/migrations/0001_enable_extensions.py`
- [ ] T010 [P] Implement RFC 7807 `ProblemDetail` schema and centralized Django Ninja exception handlers (`ValidationError`, `HttpError`, `Http404`, generic `Exception` returning `application/problem+json`) in `apps/api/core/errors.py`
- [ ] T011 [P] Implement public edge-caching (`Cache-Control: public, s-maxage=3600, stale-while-revalidate=86400, stale-if-error=604800`, strong SHA-256 `ETag` with `If-None-Match` -> `304`), `/api/studio/*` (`Cache-Control: private, no-store`), and `/api/health` (`Cache-Control: no-store`) middleware in `apps/api/core/caching.py`
- [ ] T012 [P] Implement deterministic bilingual localization resolver (`?lang=en|hi` then `Accept-Language`, defaulting to `en`, returning `{name, lang, fallback}`) in `apps/api/core/i18n.py`
- [ ] T013 Wire `NinjaAPI` (OpenAPI 3.1 at `/api/schema` and interactive Swagger docs at `/docs`, RFC 7807 exception handlers) in `apps/api/core/api.py` and mount routes in `apps/api/config/urls.py`
- [ ] T014 [P] Create shared pytest fixtures (`api_client`, sample taxonomy/tag/media fixtures) in `apps/api/tests/conftest.py`

**Checkpoint**: Django 5 + Ninja + Postgres extensions + Celery + RFC 7807 + Caching + Custom User ready. User stories can now proceed.

---

## Phase 3: User Story 1 — Standalone Environment Startup & Health Verification (Priority: P1) 🎯 MVP

**Goal**: Single-command standalone Docker Compose stack (`postgres` with `pgvector`, `redis`, `api`, `worker-ocr` concurrency=1, `worker-default`, `web` Next.js shell) with live `/api/health`, OpenAPI 3.1 `/api/schema` + `/docs`, and zero coupling to `malay-online-classes`.

**Independent Test**: Run `docker compose -f infra/docker/compose.dev.yml up -d --build`, verify `/api/health` returns `200` with DB + extensions + Redis checks, `/api/schema` returns OpenAPI `3.1.0`, `/docs` returns `200`, `web` `/api/health` returns `200`, and pytest passes.

### Implementation for User Story 1

- [ ] T015 [US1] Implement `GET /api/health` endpoint verifying live Postgres connectivity, installed extensions (`pg_trgm`, `unaccent`, `vector`), and Redis ping (returning HTTP `200` `status: "ok"` or HTTP `503` `status: "degraded"` within 5s) in `apps/api/core/api.py`
- [ ] T016 [P] [US1] Create Python 3.12 backend container image definition in `infra/docker/api.Dockerfile` (used by `api`, `worker-ocr`, and `worker-default`)
- [ ] T017 [P] [US1] Scaffold minimal Next.js 15 App Router web shell with landing page and health route in `apps/web/package.json`, `apps/web/next.config.ts`, `apps/web/tsconfig.json`, `apps/web/src/app/layout.tsx`, `apps/web/src/app/page.tsx`, and `apps/web/src/app/api/health/route.ts`
- [ ] T018 [P] [US1] Create Node 22 web container image definition in `infra/docker/web.Dockerfile`
- [ ] T019 [US1] Create self-contained development stack (`postgres` using `pgvector/pgvector:pg16` with `moc_study_db`, `redis:7-alpine`, `api`, `worker-ocr` with `-Q ocr --concurrency=1`, `worker-default` with `-Q default`, `web`, `/study-media` volume, healthchecks, local `shared_data_net`) in `infra/docker/compose.dev.yml`
- [ ] T020 [P] [US1] Create optional home-server external-hub override (`shared_data_net: external: true`, env-driven external `DATABASE_URL` and `REDIS_URL`) in `infra/docker/compose.external-hub.yml`

### Tests for User Story 1

- [ ] T021 [P] [US1] Write automated tests for `GET /api/health` (200 healthy with all 3 extensions, 503 degraded when DB or Redis fails), `GET /api/schema` (OpenAPI 3.1.0), and `GET /docs` (200) in `apps/api/tests/test_health_and_openapi.py`
- [ ] T022 [P] [US1] Write automated tests for RFC 7807 `application/problem+json` error formatting, public edge `Cache-Control` + `ETag`/`304`, and `/api/studio/*` `Cache-Control: private, no-store` enforcement in `apps/api/tests/test_caching_and_errors.py`

**Checkpoint**: User Story 1 (MVP) is independently runnable and verifiable via Docker Compose and pytest.

---

## Phase 4: User Story 2 — Hierarchical Bilingual Curriculum Taxonomy & Tag Catalog (Priority: P1)

**Goal**: Implement `TaxonomyNode` and `Tag` models with full PostgreSQL constraints, cycle prevention, Django Admin registration, and public bilingual `GET /api/v1/taxonomy` and `GET /api/v1/tags` endpoints.

**Independent Test**: Create multi-level taxonomy nodes and tags with English and Hindi names, verify root/sibling slug uniqueness and cycle rejection, and query `/api/v1/taxonomy` and `/api/v1/tags` with `kind`, `parent`, `category`, and `lang=en|hi` filters.

### Implementation for User Story 2

- [ ] T023 [US2] Implement `TaxonomyNode` (`id` UUID PK, `parent` self-FK `null=True, blank=True, on_delete=PROTECT`, `kind` choices `board|exam|class_level|subject|stream|unit|topic` `max_length=32`, lowercase `slug` `max_length=128`, `code` `max_length=128, null=True, blank=True`, `name_en` `max_length=255`, `name_hi` `max_length=255, blank=True, default=""`, `names_i18n` `JSONField(default=dict, blank=True)`, `sort_order` `IntegerField(default=0)`, `is_active` `BooleanField(default=True)`, partial `UniqueConstraint`s `uq_taxonomy_parent_slug`, `uq_taxonomy_root_slug`, `uq_taxonomy_code`, `CheckConstraint` `chk_taxonomy_not_self_parent`, composite indexes, and `clean()` cycle validation) and `Tag` (`id` UUID PK, `slug` unique `max_length=128`, `name_en` `max_length=255`, `name_hi` `max_length=255, blank=True, default=""`, `category` choices `exam_focus|format|difficulty|custom` default `custom`, `is_active` `BooleanField(default=True)`, composite index) in `apps/api/taxonomy/models.py`
- [ ] T024 [US2] Generate initial taxonomy migration in `apps/api/taxonomy/migrations/0001_initial.py` and register `TaxonomyNode` and `Tag` in `apps/api/taxonomy/admin.py`
- [ ] T025 [P] [US2] Define Pydantic v2 output schemas (`TaxonomyNodeOut`, `TaxonomyListResponse`, `TagOut`, `TagListResponse`) matching `contracts/openapi-v1-foundation.yaml` in `apps/api/taxonomy/schemas.py`
- [ ] T026 [US2] Implement `GET /api/v1/taxonomy` (`?kind`, `?parent` UUID or `"root"`, `?lang=en|hi` / `Accept-Language`, active-only, ordered by `sort_order, name_en`) and `GET /api/v1/tags` (`?category`, `?lang=en|hi` / `Accept-Language`, active-only, ordered by `category, slug`) in `apps/api/taxonomy/api.py` and mount router in `apps/api/core/api.py`

### Tests for User Story 2

- [ ] T027 [P] [US2] Write model unit tests covering `TaxonomyNode` root & per-parent slug uniqueness, cross-parent slug reuse, code uniqueness, self-parenting `CheckConstraint`, multi-hop cycle rejection in `clean()`, and `Tag` unique slug/categories in `apps/api/tests/test_taxonomy_models.py`
- [ ] T028 [P] [US2] Write API tests for `GET /api/v1/taxonomy` (unfiltered, `kind`, `parent`, `parent=root`, inactive exclusion, sort order, `?lang=hi` Devanagari & `fallback: true` when `name_hi` empty, `Accept-Language`, invalid `kind`/UUID returning RFC 7807 `400`/`422`) and `GET /api/v1/tags` (`category` filter, bilingual fallback) in `apps/api/tests/test_taxonomy_api.py`

**Checkpoint**: User Story 2 is independently testable via pytest and live OpenAPI `/docs`.

---

## Phase 5: User Story 3 — Content-Addressed Media Asset Registry & Visibility Boundary (Priority: P2)

**Goal**: Implement immutable, SHA-256-deduplicated `MediaAsset` registry with fail-closed `internal_only` default and strict public queryset isolation.

**Independent Test**: Persist `MediaAsset` records with unique and duplicate SHA-256 hashes and mixed visibilities, verify duplicate hash rejection and path traversal validation, and confirm `MediaAsset.objects.public()` never exposes `internal_only` assets.

### Implementation for User Story 3

- [ ] T029 [US3] Implement `MediaAsset` (`id` UUID PK, `kind` choices `source_pdf|page_image|cropped_figure|diagram|attachment_pdf` `max_length=32`, `sha256` unique 64-char lowercase hex `CharField(max_length=64)` with regex validator, `storage_path` `CharField(max_length=512)` rejecting `..` traversal/absolute paths, `mime_type` `CharField(max_length=128)`, `size_bytes` `BigIntegerField` with `CheckConstraint(size_bytes >= 0)`, `width`/`height` nullable `PositiveIntegerField`, `alt_text_en`/`alt_text_hi` `CharField(max_length=512, blank=True, default="")`, `visibility` choices `internal_only|public_open` defaulting to `internal_only`) and `MediaAssetQuerySet.public()` manager in `apps/api/media_assets/models.py`
- [ ] T030 [US3] Generate initial media_assets migration in `apps/api/media_assets/migrations/0001_initial.py` and register `MediaAsset` in `apps/api/media_assets/admin.py`

### Tests for User Story 3

- [ ] T031 [P] [US3] Write automated tests verifying `MediaAsset` SHA-256 uniqueness & hex format validation, non-negative `size_bytes`, relative `storage_path` validation, default `visibility="internal_only"`, and strict exclusion of `internal_only` rows from `MediaAsset.objects.public()` in `apps/api/tests/test_media_assets.py`

**Checkpoint**: User Story 3 is independently verified with fail-closed security tests.

---

## Phase 6: User Story 4 — Repeatable Bootstrap Seeding (Priority: P2)

**Goal**: Provide idempotent `seed_superadmin` and `seed_taxonomy` Django management commands to bootstrap any fresh environment in seconds with zero duplicates on re-runs.

**Independent Test**: Run `seed_superadmin` and `seed_taxonomy` twice in succession on a clean database; verify Super Admin exists, missing-credential runs fail fast, and CBSE/RBSE boards, Classes 6–12, bilingual subjects, and starter tags have identical counts and UUIDs across re-runs.

### Implementation for User Story 4

- [ ] T032 [P] [US4] Implement idempotent `seed_superadmin` management command (reading `SUPERADMIN_USERNAME`, `SUPERADMIN_EMAIL`, `SUPERADMIN_PASSWORD` or CLI flags; failing fast with non-zero exit if required credentials are missing; creating or updating active superuser without duplicates) in `apps/api/accounts/management/commands/seed_superadmin.py`
- [ ] T033 [P] [US4] Define starter bilingual CBSE and RBSE boards, Classes 6–12, core subjects (English + Hindi Devanagari names & canonical codes), and starter tags (`ncert`, `board-exam`, `formula-sheet`, `numericals`, `beginner`, `pyq`) in `apps/api/taxonomy/seed_data.py`
- [ ] T034 [US4] Implement idempotent `seed_taxonomy` management command (`update_or_create` preserving existing UUIDs and parent-child hierarchy with zero duplicates on re-runs) in `apps/api/taxonomy/management/commands/seed_taxonomy.py`

### Tests for User Story 4

- [ ] T035 [P] [US4] Write automated tests for `seed_superadmin` (fails fast when credentials missing, succeeds and is idempotent on double run) and `seed_taxonomy` (creates CBSE/RBSE hierarchy + bilingual Hindi names + starter tags, identical record counts and IDs on second run) in `apps/api/tests/test_seed_commands.py`

**Checkpoint**: All 4 user stories are complete and independently verified.

---

## Phase 7: Polish & Cross-Cutting Verification

**Purpose**: End-to-end Slice 001 gate verification per `specs/001-foundation-taxonomy-core/quickstart.md` and standalone isolation audit.

- [ ] T036 Run full Docker Compose validation from `specs/001-foundation-taxonomy-core/quickstart.md` (`docker compose -f infra/docker/compose.dev.yml up -d --build`, verify all services healthy, `/api/health`, `/api/schema`, `/docs`, `web /api/health`, double-run `seed_superadmin` and `seed_taxonomy`, and `pytest` passing 100%)
- [ ] T037 Verify zero references, runtime dependencies, or modifications to `malay-online-classes` across the repository and confirm clean `git status`

---

## Dependencies & Execution Order

### Phase Dependencies
- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — **BLOCKS** all user stories.
- **Phase 3 (US1 — P1)**, **Phase 4 (US2 — P1)**, **Phase 5 (US3 — P2)**: Can proceed in parallel after Phase 2 completes (or sequentially P1 → P2).
- **Phase 6 (US4 — P2)**: `T032` (`seed_superadmin`) depends on Phase 2 (`T008`); `T033`–`T034` (`seed_taxonomy`) depend on Phase 4 (`T023`–`T024`).
- **Phase 7 (Polish)**: Depends on Phases 3–6 completing.

### Parallel Opportunities
- **Phase 1**: `T002`, `T003`, `T004`, `T005` can run in parallel after `T001`.
- **Phase 2**: `T007`, `T008`, `T009`, `T010`, `T011`, `T012`, `T014` can run in parallel after `T006`, followed by `T013`.
- **Phase 3 (US1)**: `T016`, `T017`, `T018`, `T020` can run in parallel alongside `T015`; `T021` and `T022` can run in parallel.
- **Phase 4 (US2)**: `T025` runs in parallel with `T023`–`T024`; `T027` and `T028` run in parallel.
- **Phase 6 (US4)**: `T032` and `T033` can run in parallel.

### Implementation Strategy (MVP First)
1. Complete **Phase 1 + Phase 2** (workspace + Django/Ninja/Postgres/Celery/RFC7807/Caching foundation).
2. Complete **Phase 3 (US1)** → validate `docker compose up`, `/api/health`, `/docs`, and `web` shell (**MVP**).
3. Complete **Phase 4 (US2)** → validate bilingual `/api/v1/taxonomy` and `/api/v1/tags`.
4. Complete **Phase 5 (US3)** + **Phase 6 (US4)** → validate `MediaAsset` isolation and idempotent seeding.
5. Complete **Phase 7** → full Slice 001 gate verification.
