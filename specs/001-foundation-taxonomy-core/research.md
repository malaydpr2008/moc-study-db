# Research & Technical Decisions: Slice 001 — Foundation, Docker Stack & Taxonomy Core

**Date**: 2026-12-18  
**Branch**: `001-foundation-taxonomy-core`

## 1. Backend Runtime & API Framework

- **Decision**: Python 3.12, Django 5.1+, Django Ninja 1.3+ (Pydantic v2), `psycopg[binary]` (psycopg3), `pgvector` Python client, Celery 5.4+, Redis 7 (`django-redis` / `redis-py`), `pytest` + `pytest-django` + `httpx`.
- **Rationale**: Locked by the project Constitution and `docs/01-architecture.md`. Django 5 provides mature ORM migrations, transactional tests, and management commands; Django Ninja natively emits OpenAPI 3.1 at `/api/schema` and interactive Swagger/OpenAPI docs at `/docs` with Pydantic v2 validation speed.
- **Alternatives considered**: FastAPI + SQLAlchemy (rejected by Constitution and loses Django Admin/ORM ergonomics for rapid editorial/RBAC modeling in Slices 004–005).

## 2. Database Image & Required Extensions

- **Decision**: Use `pgvector/pgvector:pg16` for local development in `infra/docker/compose.dev.yml`, with database `moc_study_db`. Enable `pg_trgm`, `unaccent`, and `vector` (`pgvector`) via an initial Django data/extension migration (`0001_enable_extensions.py` using `TrigramExtension`, `UnaccentExtension`, and `VectorExtension` / `CREATE EXTENSION IF NOT EXISTS ...`) plus a Postgres init script as belt-and-suspenders.
- **Rationale**: Managing extensions via Django migrations guarantees they are always created in both Docker dev environments and ephemeral `pytest-django` test databases.
- **Alternatives considered**: Init-SQL-only extension creation (rejected because `pytest-django` creates a fresh `test_moc_study_db` database that skips `/docker-entrypoint-initdb.d/`).

## 3. Local Dev vs. Home-Server Docker Topology (`shared_data_net`)

- **Decision**: `infra/docker/compose.dev.yml` provisions self-contained `postgres` (`pgvector/pgvector:pg16`), `redis` (`redis:7-alpine`), `api`, `worker-ocr` (`celery -A config worker -Q ocr --concurrency=1`), `worker-default` (`celery -A config worker -Q default --concurrency=2`), and `web` (Next.js App Router) on a local `shared_data_net` bridge network. Provide `infra/docker/compose.external-hub.yml` override (declaring `shared_data_net: { external: true }` and disabling local `postgres`/`redis` via env-driven `DATABASE_URL` / `REDIS_URL`) for home-server deployment.
- **Rationale**: Confirmed in Clarification Session 2026-12-18 (Option A). Guarantees single-command `docker compose -f infra/docker/compose.dev.yml up` works on any developer workstation or CI runner while staying 100% compatible with the home-server shared hub.
- **Alternatives considered**: External-only `shared_data_net` (rejected: breaks fresh checkout bring-up); Docker Compose profiles (rejected: adds extra CLI flags for the primary dev path).

## 4. `TaxonomyNode` Root & Per-Parent Slug Uniqueness + Cycle Prevention

- **Decision**: Enforce two PostgreSQL `UniqueConstraint`s on `TaxonomyNode`:
  1. `uq_taxonomy_parent_slug`: unique `(parent, slug)` where `parent IS NOT NULL`.
  2. `uq_taxonomy_root_slug`: partial unique `(slug)` where `parent IS NULL`.
  Enforce cycle prevention in `TaxonomyNode.clean()` (walking ancestor chain and raising `ValidationError` if `self.pk` is encountered or `parent_id == pk`) and call `full_clean()` on service/admin writes, plus a database `CheckConstraint(check=~Q(id=F("parent_id")))` for direct self-parenting.
- **Rationale**: Standard SQL `UNIQUE (parent_id, slug)` allows multiple rows with `(NULL, 'cbse')` because `NULL != NULL` in Postgres unless `NULLS NOT DISTINCT` or a partial unique index is used. Explicit partial unique constraints work cleanly across Django 5 migrations and all Postgres 16 setups.
- **Alternatives considered**: Application-only uniqueness checks (rejected: vulnerable to race conditions); `django-mptt` / `django-treebeard` (deferred/unnecessary overhead for Slice 001 since curriculum trees are shallow 3–6 levels deep and simple parent-FK + cached reads are cleaner).

## 5. RFC 7807 Error Responses & Edge Caching Headers

- **Decision**:
  - Register centralized Django Ninja exception handlers (`ValidationError`, `HttpError`, `Http404`, unhandled `Exception`) that return `application/problem+json` with `{type, title, status, detail, instance, errors?}`.
  - Implement a lightweight Django middleware / response helper:
    - Public `/api/v1/*` GET responses emit `Cache-Control: public, s-maxage=3600, stale-while-revalidate=86400, stale-if-error=604800` and a strong SHA-256 `ETag` (honoring `If-None-Match` -> HTTP `304 Not Modified`).
    - Any `/api/studio/*` response emits `Cache-Control: private, no-store`.
    - `/api/health` emits `Cache-Control: no-store`.
- **Rationale**: Satisfies Constitution Principle V and `docs/05-api-and-caching.md` from Slice 001 so all future endpoints inherit compliant error and caching behavior automatically.
- **Alternatives considered**: Ad-hoc per-view headers (rejected: easy to miss on new routes).

## 6. Deterministic Bilingual Localization (`?lang=en|hi` / `Accept-Language`)

- **Decision**: Provide a shared `resolve_locale(request, lang_param)` helper that inspects explicit `?lang=en|hi` first, then `Accept-Language` header, defaulting to `en`. For any bilingual record (`name_en`, `name_hi`), return `name` (resolved display string), `name_en`, `name_hi`, `lang` (actual served language), and `fallback` (`bool`).
- **Rationale**: Directly implements `docs/05-api-and-caching.md` §1 localization contract and guarantees Devanagari Hindi and English both work deterministically with zero null display titles.
- **Alternatives considered**: Django `LocaleMiddleware` translation catalogs only (rejected: curriculum content is stored in DB columns, not `.po` files).

## 7. Web Shell (`apps/web`) & Placeholder Packages

- **Decision**:
  - `apps/web`: Minimal Next.js 15 (App Router, TypeScript) workspace with `/` status landing page and `GET /api/health` route handler, containerized in `infra/docker/web.Dockerfile` with a working health check.
  - `packages/doc-extractor`: Minimal valid Python package (`pyproject.toml` + `src/doc_extractor/__init__.py` with `__version__`) ready for Slice 002 vendoring.
  - `packages/api-client`: Minimal valid TypeScript package (`package.json` + `src/index.ts` placeholder) ready for Slice 006 OpenAPI codegen.
- **Rationale**: Satisfies `docs/01-architecture.md` §4 and `docs/06-slice-roadmap.md` Slice 001 scaffold gate without prematurely building Slice 002/006/007 features.
