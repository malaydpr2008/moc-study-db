# Quickstart Validation Guide: Slice 001 — Foundation, Docker Stack & Taxonomy Core

This guide validates the Slice 001 acceptance gate from a clean checkout.

## Prerequisites

- Docker Desktop / Docker Engine with `docker compose` v2
- `.env` copied from `.env.example` at the repository root (sets `POSTGRES_DB=moc_study_db`, `REDIS_URL`, `DJANGO_SECRET_KEY`, and `SUPERADMIN_*` values)

## 1. Start the Standalone Development Stack

```powershell
Copy-Item .env.example .env -ErrorAction SilentlyContinue
docker compose -f infra/docker/compose.dev.yml up -d --build
docker compose -f infra/docker/compose.dev.yml ps
```

**Expected**: `postgres`, `redis`, `api`, `worker-ocr`, `worker-default`, and `web` all reach `healthy` / `running` status within 90 seconds.

## 2. Verify Health & OpenAPI 3.1 Docs

```powershell
Invoke-RestMethod http://localhost:8000/api/health
Invoke-WebRequest http://localhost:8000/api/schema | Select-Object StatusCode
Invoke-WebRequest http://localhost:8000/docs | Select-Object StatusCode
Invoke-RestMethod http://localhost:3000/api/health
```

**Expected**:
- `/api/health` returns `200` with `status: "ok"`, `database: "ok"`, `redis: "ok"`, and `extensions: { pg_trgm: true, unaccent: true, vector: true }`.
- `/api/schema` returns `200` with `"openapi": "3.1.0"`.
- `/docs` returns `200`.
- `web` `/api/health` returns `200`.

## 3. Run Idempotent Bootstrap Seeds (Twice)

```powershell
docker compose -f infra/docker/compose.dev.yml exec api python manage.py migrate
docker compose -f infra/docker/compose.dev.yml exec api python manage.py seed_superadmin
docker compose -f infra/docker/compose.dev.yml exec api python manage.py seed_superadmin
docker compose -f infra/docker/compose.dev.yml exec api python manage.py seed_taxonomy
docker compose -f infra/docker/compose.dev.yml exec api python manage.py seed_taxonomy
```

**Expected**: Both commands succeed on both runs with zero duplicate users, taxonomy nodes, or tags.

## 4. Verify Public Taxonomy & Tag Endpoints (Bilingual + Caching + RFC 7807)

```powershell
Invoke-RestMethod "http://localhost:8000/api/v1/taxonomy?kind=board&lang=hi"
Invoke-RestMethod "http://localhost:8000/api/v1/tags?lang=hi"
Invoke-WebRequest "http://localhost:8000/api/v1/taxonomy?kind=invalid" -SkipHttpErrorCheck
```

**Expected**:
- Boards (`cbse`, `rbse`) return Hindi Devanagari `name` with `fallback: false` and `Cache-Control` + `ETag` headers.
- Invalid `kind` returns HTTP `422` with `Content-Type: application/problem+json`.

## 5. Run Automated Test Suite

```powershell
docker compose -f infra/docker/compose.dev.yml exec api pytest
```

**Expected**: 100% of pytest tests pass (health, OpenAPI 3.1, taxonomy hierarchy/uniqueness/cycles, bilingual fallback, tags, media SHA-256 deduplication, `internal_only` visibility isolation, caching headers, RFC 7807 errors, and idempotent seed commands).
