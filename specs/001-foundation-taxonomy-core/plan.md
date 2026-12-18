# Implementation Plan: Foundation, Docker Stack & Taxonomy Core (Slice 001)

**Branch**: `001-foundation-taxonomy-core` | **Date**: 2026-12-18 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-foundation-taxonomy-core/spec.md`

## Summary

Establish the standalone `moc-study-db` monorepo (`apps/api`, `apps/web`, `packages/doc-extractor`, `packages/api-client`, `infra/docker`), self-contained development Docker Compose stack (`postgres` with `pgvector`/`pg_trgm`/`unaccent`, `redis`, `api`, `worker-ocr` with `concurrency=1`, `worker-default`, and `web` Next.js shell on `shared_data_net`, plus an external-hub home-server override), Django 5 + Django Ninja OpenAPI 3.1 foundation with RFC 7807 errors and edge-caching middleware, core domain models (`User`, `TaxonomyNode`, `Tag`, `MediaAsset`), public `/api/v1/taxonomy` and `/api/v1/tags` endpoints with deterministic bilingual (`en`/`hi`) fallback, idempotent `seed_superadmin` and `seed_taxonomy` commands, and a full automated `pytest` verification suite.

## Technical Context

**Language/Version**: Python 3.12 (backend API & Celery workers), TypeScript 5 / Node 22 (Next.js 15 web shell & `packages/api-client` skeleton)  
**Primary Dependencies**: Django 5.1+, Django Ninja 1.3+ (Pydantic v2), `psycopg[binary]`, `pgvector`, Celery 5.4+, `redis` / `django-redis`, `pytest` + `pytest-django`, Next.js 15 (App Router)  
**Storage**: PostgreSQL 16 (`pgvector/pgvector:pg16`, database `moc_study_db` with `pg_trgm`, `unaccent`, `vector`), Redis 7 (isolated DB index/prefix for broker + cache), local Docker media volume (`/study-media`)  
**Testing**: `pytest` + `pytest-django` (model constraints, API contracts, caching headers, RFC 7807 errors, visibility isolation, idempotent management commands)  
**Target Platform**: Linux Docker containers (local Windows/macOS/Linux Docker Compose dev + home-server Linux deployment)  
**Project Type**: Monorepo web service (`apps/api` + `apps/web` + `packages/*` + `infra/docker`)  
**Performance Goals**: Stack healthy in `< 90s`; `/api/health` responds in `< 5s` even when degraded; public `/api/v1/taxonomy` and `/api/v1/tags` return strong `ETag` + edge caching headers (`304` on match)  
**Constraints**: Zero coupling or edits to `malay-online-classes`; `worker-ocr` strictly `concurrency=1`; `MediaAsset.visibility` defaults to `internal_only` (fail closed); `/api/studio/*` always emits `Cache-Control: private, no-store`  
**Scale/Scope**: Slice 001 foundational scaffold, 3 core domain models + custom `User`, 3 public API endpoints (`/api/health`, `/api/v1/taxonomy`, `/api/v1/tags`), 2 idempotent bootstrap commands, minimal Next.js shell, 2 placeholder packages

## Constitution Check

*GATE: Evaluated before Phase 0 and re-checked after Phase 1 design.*

| Principle | Compliance | Verification |
|---|---|---|
| **I. Strict Separation & Standalone Operation** | PASS | Dedicated `moc_study_db`, isolated Redis DB index, standalone `compose.dev.yml` + `compose.external-hub.yml`, zero references/writes to `malay-online-classes`. |
| **II. Two-Tier Knowledge Integrity** | PASS (Foundational) | Establishes shared `TaxonomyNode`, `Tag`, `MediaAsset` cleanly separated from future V1/V2 layers. |
| **III. Security, Licensing & Scoped RBAC** | PASS | `MediaAsset.visibility` defaults to `internal_only`; `MediaAsset.objects.public()` enforced; `seed_superadmin` rejects missing credentials (no hardcoded insecure defaults); custom UUID `User` ready for Slice 004 RBAC. |
| **IV. Non-Technical Editorial First & Bilingual Native** | PASS | First-class English + Hindi (Devanagari) `name_en`/`name_hi`/`names_i18n` with deterministic `?lang=en|hi` fallback; `packages/doc-extractor` scaffolded for Linux Docker vendoring in Slice 002. |
| **V. Offline-First, Edge-Cached & Performance-Gated** | PASS | Public `/api/v1/*` emits `Cache-Control: public, s-maxage=3600, stale-while-revalidate=86400, stale-if-error=604800` + strong `ETag`; `/api/studio/*` emits `private, no-store`; `MediaAsset` content-addressed by unique `sha256`; `pg_trgm`/`unaccent`/`pgvector` enabled in migration `0001`. |

*Post-Design Re-Check*: All 5 principles pass with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/001-foundation-taxonomy-core/
├── spec.md                              # Feature specification (clarified)
├── checklists/requirements.md           # Spec quality checklist
├── plan.md                              # This file
├── research.md                          # Phase 0 technical decisions
├── data-model.md                        # Phase 1 entity schemas & constraints
├── quickstart.md                        # Phase 1 validation runbook
├── contracts/
│   └── openapi-v1-foundation.yaml       # Phase 1 OpenAPI 3.1 contract
└── tasks.md                             # Stage 4 output (/speckit-tasks)
```

### Source Code (repository root)

```text
z:\moc-study-db\
├── .env.example
├── .gitignore
├── infra/
│   └── docker/
│       ├── compose.dev.yml              # Local self-contained dev stack on shared_data_net
│       ├── compose.external-hub.yml     # Home-server override for external shared_data_net hub
│       ├── api.Dockerfile               # Python 3.12 image for api, worker-ocr, worker-default
│       └── web.Dockerfile               # Node 22 image for apps/web Next.js shell
├── apps/
│   ├── api/
│   │   ├── pyproject.toml               # Dependencies & pytest configuration
│   │   ├── manage.py
│   │   ├── config/
│   │   │   ├── __init__.py              # Exports Celery app
│   │   │   ├── settings.py              # Env-driven Django, Postgres, Redis, Celery settings
│   │   │   ├── urls.py                  # Mounts Django Ninja API (/api, /docs, /api/schema)
│   │   │   ├── celery.py                # Celery app with ocr + default queues
│   │   │   ├── wsgi.py
│   │   │   └── asgi.py
│   │   ├── core/
│   │   │   ├── api.py                   # NinjaAPI instance, RFC 7807 handlers, /api/health
│   │   │   ├── errors.py                # RFC 7807 ProblemDetail schema & helpers
│   │   │   ├── caching.py               # Public edge Cache-Control + ETag & Studio no-store middleware
│   │   │   ├── i18n.py                  # Deterministic ?lang=en|hi & Accept-Language fallback
│   │   │   └── migrations/
│   │   │       └── 0001_enable_extensions.py  # pg_trgm, unaccent, vector
│   │   ├── accounts/
│   │   │   ├── models.py                # Custom UUID User
│   │   │   ├── admin.py
│   │   │   ├── migrations/
│   │   │   └── management/commands/
│   │   │       └── seed_superadmin.py   # Idempotent Super Admin bootstrap
│   │   ├── taxonomy/
│   │   │   ├── models.py                # TaxonomyNode, Tag
│   │   │   ├── api.py                   # GET /api/v1/taxonomy, GET /api/v1/tags
│   │   │   ├── schemas.py               # Pydantic v2 output schemas
│   │   │   ├── admin.py
│   │   │   ├── seed_data.py             # CBSE/RBSE boards, Classes 6-12, subjects, starter tags
│   │   │   ├── migrations/
│   │   │   └── management/commands/
│   │   │       └── seed_taxonomy.py     # Idempotent curriculum & tag seed
│   │   ├── media_assets/
│   │   │   ├── models.py                # MediaAsset + MediaAssetQuerySet.public()
│   │   │   ├── admin.py
│   │   │   └── migrations/
│   │   └── tests/
│   │       ├── conftest.py
│   │       ├── test_health_and_openapi.py
│   │       ├── test_taxonomy_models.py
│   │       ├── test_taxonomy_api.py
│   │       ├── test_media_assets.py
│   │       ├── test_caching_and_errors.py
│   │       └── test_seed_commands.py
│   └── web/
│       ├── package.json
│       ├── next.config.ts
│       ├── tsconfig.json
│       └── src/app/
│           ├── layout.tsx
│           ├── page.tsx                 # Minimal MOC Study DB shell page
│           └── api/health/route.ts      # Health probe endpoint
├── packages/
│   ├── doc-extractor/
│   │   ├── pyproject.toml
│   │   └── src/doc_extractor/__init__.py
│   └── api-client/
│       ├── package.json
│       └── src/index.ts
└── scripts/
    └── README.md
```

**Structure Decision**: Matches `docs/01-architecture.md` §4 verbatim. Keeping `core`, `accounts`, `taxonomy`, and `media_assets` as focused Django apps under `apps/api/` ensures clean boundaries as Slices 002–008 add `ingestion`, `search`, `courses`, `rbac`, and `sync` apps.

## Complexity Tracking

No Constitution violations; no extra complexity exemptions needed.
