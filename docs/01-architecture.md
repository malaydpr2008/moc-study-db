# 01 · Architecture

## 1. System Overview

```mermaid
flowchart LR
  subgraph External["Public, Students & External Consumers"]
    STU[Students: Web Library PWA<br/>+ Mobile App Offline SQLite] -->|HTTPS| CF[Cloudflare Edge Cache<br/>+ Optional R2 Static Mirror]
    DEV[Public API Developers] -->|HTTPS| CF
    CF -->|Tunnel| CFD[cloudflared]
  end

  subgraph HomeServer["Home Server (Docker Compose + shared_data_net)"]
    CFD --> CADDY[Caddy Reverse Proxy]
    CADDY -->|/, /explore, /studio| WEB[Next.js Web App<br/>Public Library PWA + Editorial Studio]
    CADDY -->|/api, /docs| API[Django 5 + Django Ninja API]
    CADDY -->|/study-media| FS[(Media Volume:<br/>PDFs · Figures · Page PNGs)]

    WEB -->|Internal HTTP| API
    MOC[malay-online-classes<br/>optional future consumer] -.->|Internal Docker Net| API

    API --> PG[(PostgreSQL + pgvector<br/>moc_study_db)]
    API --> RD[(Redis<br/>Cache · Broker · Rate Limits)]

    WK_OCR[Celery Worker: ocr<br/>concurrency=1] --> RD
    WK_OCR --> PG
    WK_OCR --> FS

    WK_DEF[Celery Worker: default<br/>metadata · embeddings · webhooks] --> RD
    WK_DEF --> PG
  end
```

## 2. Service Components

| Component | Tech | Responsibility |
|---|---|---|
| `api` | Django 5 + Django Ninja | REST API (`/api/v1`, `/api/v2`), OpenAPI 3.1 docs, RBAC, revisioning, API key auth, rate limiting |
| `web` | Next.js (App Router, TS, PWA) | Public Study Library (`/`, `/explore`, `/courses`, `/books`, `/offline` with IndexedDB), Developer Portal (`/developers`), and Editorial/Admin Studio (`/studio`) |
| `mobile` | React Native (Expo, later slice) | Offline-first student app with embedded SQLite + FTS5 local search and 1-tap course downloads |
| `worker-ocr` | Celery (`ocr` queue, concurrency 1) | CPU-heavy PDF/OCR extraction using our vendored `N:\` extraction engine + Tesseract (`Devanagari.traineddata`) |
| `worker-default` | Celery (`default` queue) | Topic splitting, metadata enrichment, Postgres FTS & `pgvector` embeddings (`multilingual-e5-small`), outbound webhooks |
| `postgres` | Shared DB hub (`shared_data_net`) | Dedicated database `moc_study_db` with `pg_trgm`, `unaccent`, `pgvector` |
| `redis` | Shared Redis hub (`shared_data_net`) | Separate Redis DB index/prefix for Celery queues, API read cache, and token-bucket rate limits |
| `caddy` | Caddy | Routing, immutable media caching for cropped figures/page images, compression |
| `cloudflared` | Cloudflare Tunnel | Public exposure with edge caching protecting home-server CPU & bandwidth |

---

## 3. Architectural Decision: Reusing vs. Copying `N:\` OCR & PDF Tools

We inspected `N:\document-conversion-workspace` and found a mature, benchmarked Python conversion engine:
- **Exact extraction** (`extract_text.py`, `documents.py`) for digital PDFs, DOCX, ODT, EPUB, HTML.
- **Custom glyph-map decoder** (`glyph_decoder.py`, `glyphmaps/`, `build_glyph_map.py`) for garbled legacy Indian PDF fonts.
- **3-pass voting OCR** (`ocr.py`, `layout.py`) with `Devanagari.traineddata` (~1.7–1.9% word error rate on Hindi+Sanskrit scans) + `.review.csv` doubtful-word flagging.
- **Resumable multi-stage book pipeline** (`staging.py`, `stage_clean.py`, `stage_read.py`, `stage_settle.py`, `stage_join.py`) with `<!-- pNNNN -->` page anchors.
- **Minimal dependencies:** `pymupdf`, `pillow`, `numpy`, `fonttools`, and `tesseract-ocr` CLI.

### Decision: **Vendor (Copy) the Core Engine + Optional Local MCP Bridge**

| Aspect | Point directly to `N:\` | **Copy core modules into `packages/doc-extractor/` (Chosen)** |
|---|---|---|
| Home-server Linux Docker deployment | Impossible (`N:\` is Windows-only) | Runs natively in Linux Docker (`worker-ocr`) |
| Isolation from film/novel workspace | Risks mixing textbooks into `N:\` staging/output | 100% isolated |
| Textbook extensions (math, tables, figure cropping) | Risks breaking `N:\` benchmarked novel pipeline | Safe to extend specifically for textbooks |
| Local AI-assisted reading on tricky scans | Works via `doc-convert` MCP | Still usable on PC to pre-clean ultra-hard scans before importing! |

### What We Copy vs. Leave Behind
- **Copy into `packages/doc-extractor/`:** `extract_text.py`, `documents.py`, `glyph_decoder.py`, `glyphmaps/`, `build_glyph_map.py`, `layout.py`, `ocr.py`, `staging.py`, `stage_store.py`, `stage_clean.py`, `stage_join.py`, `stage_settle.py`.
- **Leave on `N:\`:** `mcp_server.py`, `input/`, `output/`, `staging/`, `testset/`, `.venv/`.
- **In Dockerfile (`worker-ocr`):** Install `tesseract-ocr` + download `Devanagari.traineddata` (and `eng.traineddata`) from `tesseract-ocr/tessdata_best`.

## 4. Repository Layout (Planned)

```text
z:\moc-study-db\
├── apps/
│   ├── api/                 # Django 5 + Django Ninja + Celery tasks
│   ├── web/                 # Next.js Public Library PWA + Editorial Studio + Developer Portal
│   └── mobile/              # React Native (Expo) offline-first student app (Slice 009)
├── packages/
│   ├── doc-extractor/       # Vendored + textbook-extended OCR/PDF engine (from N:\)
│   └── api-client/          # Auto-generated TypeScript client from OpenAPI schema
├── infra/
│   └── docker/              # compose.dev.yml, compose.prod.yml, Dockerfiles, Caddyfile
├── docs/                    # Architecture, schema, pipeline, RBAC, API, search, offline, roadmap
└── scripts/                 # Seed taxonomy, CLI batch ingest, backup/verify scripts
```
