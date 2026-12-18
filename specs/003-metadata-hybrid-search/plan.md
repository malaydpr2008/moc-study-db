# Implementation Plan: Metadata Enrichment & Hybrid Search API

**Branch**: `003-metadata-hybrid-search` | **Date**: 2026-12-18 | **Spec**: [spec.md](file:///z:/moc-study-db/specs/003-metadata-hybrid-search/spec.md)

**Input**: Feature specification from `/specs/003-metadata-hybrid-search/spec.md`

---

## Summary

Slice 003 delivers automated bilingual & Hinglish metadata enrichment (with manual editorial override preservation), a pluggable `SearchBackend` abstraction backed by PostgreSQL three-engine hybrid retrieval (weighted `simple`+`unaccent` FTS, partial `pg_trgm` trigram indexes, and partial `pgvector` HNSW indexes with `iterative_scan = relaxed_order` + RRF fusion), a pluggable CPU-native `EmbeddingProvider` (`fastembed` ONNX `multilingual-e5-small` for production/staging + fast deterministic provider for offline dev/tests) with Redis query-embedding and result caching, public `/api/v1/*` discovery/browsing/search endpoints with compact cards, facets, cursor pagination, language fallback, and Cloudflare edge-caching headers, private `/api/studio/search` and enrichment/verification endpoints, strict zero-leakage security regression tests, and a 50,000-row synthetic performance benchmark gate (`< 20ms` p95 suggest, `< 100ms` p95 hybrid search).

---

## Technical Context

**Language/Version**: Python 3.12 (`apps/api`)
**Primary Dependencies**: Django 5.1+, Django Ninja 1.3+ (OpenAPI 3.1), `psycopg[binary]` 3.2+, `pgvector` 0.3.6+, Celery 5.4+, `django-redis` 5.4+, optional `fastembed` (CPU ONNX `intfloat/multilingual-e5-small`, 384-dim, zero PyTorch/OCR dependencies)
**Storage**: PostgreSQL (`moc_study_db` with `pg_trgm`, `unaccent`, `vector` 0.8+ extensions) + Redis (`KEY_PREFIX="moc_study_db"`, DB index 2/3)
**Testing**: `pytest` + `pytest-django` + `httpx` inside `api` container; `ruff format` + `ruff check`
**Target Platform**: Linux Docker containers (`api`, `worker-default`, `postgres`, `redis`) on CPU-only home server
**Project Type**: Standalone Web API service (`apps/api`) within monorepo `z:\moc-study-db`
**Performance Goals**: On 50,000-row synthetic benchmark: `< 20ms` p95 for `GET /api/v1/search/suggest`, `< 60ms` p95 for keyword + facets `GET /api/v1/search`, `< 100ms` p95 for hybrid + facets `GET /api/v1/search` (warm query-embedding cache); `< 15 KB` typical 20-item search response payload
**Constraints**: Zero OCR/Tesseract dependencies; zero PyTorch/GPU requirements; zero modifications to `malay-online-classes`; strict zero-leakage of `internal_only` and non-verified rows across all public endpoints, indexes, and caches
**Scale/Scope**: Designed for 50,000–500,000+ `TopicChunk` rows; 11 public `/api/v1/*` endpoints + 5 new `/api/studio/*` endpoints + 1 benchmark management command

---

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Verification |
|---|---|---|
| **I. Strict Separation & Standalone Operation** | PASS | All changes confined to `z:\moc-study-db\apps\api\`; uses isolated `moc_study_db` Postgres DB and `moc_study_db` Redis keyspace; zero touches to `malay-online-classes`. |
| **II. Two-Tier Knowledge Integrity** | PASS | Operates strictly on V1 `SourceBook`/`BookChapter`/`TopicChunk`; metadata overrides increment `TopicChunk.version` cleanly for future V2 drift detection (Slice 008). |
| **III. Security, Licensing & Scoped RBAC** | PASS | Enforces `visibility='public_open' AND status='verified'` (and `book.visibility='public_open' AND book.status='verified'`) at QuerySet, partial HNSW index, partial `pg_trgm` index, and Redis cache levels. Studio endpoints gated by `STUDIO_STAFF_AUTH` (clean seam for Slice 004 RBAC). |
| **IV. Non-Technical Editorial First & Bilingual Indian-Font Native** | PASS | First-class English, Hindi (Devanagari), Sanskrit, and Romanized Hinglish (`search_aliases`) enrichment, transliteration, and search; zero OCR/Tesseract dependencies. |
| **V. Offline-First, Edge-Cached & Performance-Gated Delivery** | PASS | Public `/api/v1/*` endpoints emit Cloudflare `Cache-Control` (`s-maxage`, `stale-while-revalidate`, `stale-if-error`) + strong `ETag` (`304`); `/api/studio/*` emits `private, no-store`; compact cards (`< 15 KB`); 50K-row benchmark verifies `< 20ms` / `< 100ms` p95 gates. |

*Post-Design Re-Check*: PASS — all design artifacts (`research.md`, `data-model.md`, `contracts/public-v1-api.md`, `quickstart.md`) satisfy every MUST rule with zero violations.

---

## Project Structure

### Documentation (this feature)

```text
specs/003-metadata-hybrid-search/
├── spec.md                              # Clarified feature specification
├── checklists/
│   └── requirements.md                  # 16/16 quality checklist
├── plan.md                              # This file
├── research.md                          # Phase 0 technical decisions
├── data-model.md                        # Schema additions, Postgres indexes, Redis keyspace
├── contracts/
│   └── public-v1-api.md                 # Public /api/v1/* and Studio /api/studio/* contracts
├── quickstart.md                        # Runnable validation & benchmark guide
└── tasks.md                             # Phase 2 output (/speckit-tasks)
```

### Source Code (repository root)

```text
apps/api/
├── pyproject.toml                       # Optional [embeddings] extra for fastembed (ONNX CPU)
├── config/
│   └── settings.py                      # EMBEDDING_PROVIDER, EMBEDDING_MODEL_NAME settings
├── core/
│   ├── api.py                           # Mount public v1 library & search routers
│   ├── caching.py                       # Add SEARCH_CACHE_CONTROL + cache-generation invalidation helpers
│   └── pagination.py                    # Base64url cursor encode/decode + RFC 7807 400 validation
├── library/
│   ├── models.py                        # Add suggest_text, tag_slugs, updated public_verified() QuerySets, Meta indexes
│   ├── migrations/
│   │   └── 0002_search_indexes_and_enrichment.py  # Columns + GIN/pg_trgm/partial HNSW indexes
│   ├── services.py                      # Sync tag_slugs, suggest_text, search_vector, manual overrides, cache bust
│   ├── tasks.py                         # Celery tasks: index_topic_chunk, enrich_book_chunks
│   ├── enrichment/
│   │   ├── __init__.py
│   │   ├── transliterate.py             # Deterministic Devanagari -> Romanized Hinglish alias generator
│   │   └── metadata.py                  # Automated keywords, concepts, summaries, signals, syllabus codes
│   ├── search/
│   │   ├── __init__.py
│   │   ├── base.py                      # SearchBackend ABC + SearchFilters/SearchResponse dataclasses
│   │   ├── embeddings.py                # EmbeddingProvider ABC + FastEmbedProvider + DeterministicEmbeddingProvider + Redis cache
│   │   ├── indexing.py                  # Weighted A/B/C/D SearchVector builder + suggest_text + embedding updater
│   │   └── postgres.py                  # PostgresHybridSearchBackend (FTS + pg_trgm + partial HNSW iterative scan + RRF + facets)
│   ├── api.py                           # Extend /api/studio/* with /search, /chunks/{id}/metadata, /enrich, /verify, /books/{id}/enrich
│   ├── public_api.py                    # Public /api/v1/* router (/books, /chapters, /topics, /related, /search, /search/suggest)
│   ├── schemas.py                       # Extend Studio schemas (metadata override, enrich, verify, studio search)
│   ├── public_schemas.py                # Public V1 response schemas (compact cards, facets, suggest, book/chapter/topic detail)
│   └── management/
│       └── commands/
│           └── benchmark_search.py      # 50K-row synthetic catalog generator & p95 latency + zero-leakage gate verifier
└── tests/
    ├── test_enrichment.py               # Automated metadata extraction, Hinglish transliteration, override preservation
    ├── test_search_indexing.py          # Weighted A/B/C/D ranking, embedding providers, Redis query-embedding cache
    ├── test_public_search_api.py        # /api/v1/search, /api/v1/search/suggest, facets, cursor pagination, compact payload
    ├── test_public_library_api.py       # /api/v1/books, /chapters, /topics, /related, lang fallback, ETag 304, X-Content-License
    ├── test_studio_search_and_enrichment.py  # /api/studio/search, /metadata, /enrich, /verify, private no-store
    └── test_search_security_isolation.py     # Comprehensive zero-leakage regression gate across all modes & endpoints
```

**Structure Decision**: Extends the existing `apps/api/library/` and `apps/api/core/` Django apps in place rather than introducing a separate Django app, keeping `TopicChunk` enrichment, indexing, and search co-located with the V1 library models while cleanly isolating public (`/api/v1/*`) and editorial (`/api/studio/*`) routers and schemas.

---

## Complexity Tracking

No Constitution violations. No extra services or containers added; all search, indexing, and caching run inside the existing PostgreSQL + Redis + Django + Celery stack.
