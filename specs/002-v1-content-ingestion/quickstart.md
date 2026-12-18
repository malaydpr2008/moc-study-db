# Quickstart Validation Guide: Slice 002 (V1 Structured Content Models & Ingestion Pipeline)

**Feature**: `002-v1-content-ingestion`

## Prerequisites
- Docker Compose dev stack running (`postgres`, `redis`, `api`, `worker-default`, `web`):
  ```powershell
  docker compose -f infra/docker/compose.dev.yml up -d --build
  ```
- Slice 001 Super Admin & taxonomy seeded:
  ```powershell
  docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py migrate
  docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py seed_superadmin
  docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py seed_taxonomy
  ```

## 1. Run Full Automated Test Suite (Unit + Studio API + E2E Bilingual Gate)
```powershell
docker compose -f infra/docker/compose.dev.yml exec -T api pytest
```
Expected: All Slice 001 + Slice 002 tests pass, including:
- Content Import Contract `v1.0` validation (`.zip`, `.json`, `.md`, invalid versions, path traversal rejection)
- Deterministic splitter (LaTeX math, tables, code fences, English + Hindi Devanagari headings, `<!-- pNNNN -->` anchors)
- SHA-256 figure deduplication & canonical link rewriting
- Idempotent re-import & `verified` chunk protection
- Studio API auth (`401`/`403`), copyright/visibility guardrail (`422`), `TopicChunk.version` increment, `Cache-Control: private, no-store`
- End-to-end English + Hindi (Devanagari) textbook bundle import gate

## 2. CLI End-to-End Import Verification
Import the sample English and Hindi bundles via `manage.py import_book`:
```powershell
docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py import_book tests/fixtures/bundles/en_quadratic_bundle.zip
docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py import_book tests/fixtures/bundles/hi_vigyan_bundle.zip
```
Re-run the English import to verify idempotency (zero duplicate chapters, chunks, pages, or media assets):
```powershell
docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py import_book tests/fixtures/bundles/en_quadratic_bundle.zip
```
Dry-run validation check:
```powershell
docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py import_book tests/fixtures/bundles/en_quadratic_bundle.zip --dry-run
```

## 3. Studio API Verification (Inside Container or via `API_PUBLISH_PORT`)
Verify OpenAPI 3.1 includes `/api/studio/*` routes and unauthenticated access is denied with RFC 7807 `application/problem+json` + `Cache-Control: private, no-store`:
```powershell
docker compose -f infra/docker/compose.dev.yml exec -T api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/api/schema').status)"
```

## 4. Zero OCR Dependency Check
Confirm no OCR/Tesseract packages exist in `apps/api/pyproject.toml` or container environment:
```powershell
docker compose -f infra/docker/compose.dev.yml exec -T api python -c "import importlib.util; assert importlib.util.find_spec('pytesseract') is None; assert importlib.util.find_spec('fitz') is None; print('OK: zero OCR deps')"
```
