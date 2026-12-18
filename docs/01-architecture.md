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

    WK_DEF[Celery Worker: default<br/>import · metadata · embeddings · webhooks] --> RD
    WK_DEF --> PG
    WK_DEF --> FS
  end
```

## 2. Service Components

| Component | Tech | Responsibility |
|---|---|---|
| `api` | Django 5 + Django Ninja | REST API (`/api/v1`, `/api/v2`), OpenAPI 3.1 docs, RBAC, revisioning, API key auth, rate limiting |
| `web` | Next.js (App Router, TS, PWA) | Public Study Library (`/`, `/explore`, `/courses`, `/books`, `/offline` with IndexedDB), Developer Portal (`/developers`), and Editorial/Admin Studio (`/studio`) |
| `mobile` | React Native (Expo, later slice) | Offline-first student app with embedded SQLite + FTS5 local search and 1-tap course downloads |
| `worker-default` | Celery (`default` queue) | Structured bundle import, topic splitting, metadata enrichment, Postgres FTS & `pgvector` embeddings (`multilingual-e5-small`), offline bundle builds, outbound webhooks |
| `postgres` | Shared DB hub (`shared_data_net`) | Dedicated database `moc_study_db` with `pg_trgm`, `unaccent`, `pgvector` |
| `redis` | Shared Redis hub (`shared_data_net`) | Separate Redis DB index/prefix for Celery queues, API read cache, and token-bucket rate limits |
| `caddy` | Caddy | Routing, immutable media caching for cropped figures/page images, compression |
| `cloudflared` | Cloudflare Tunnel | Public exposure with edge caching protecting home-server CPU & bandwidth |

---

## 3. Architectural Decision: Decoupled External Conversion Pipeline

Raw PDF OCR, legacy Indian font decoding, and document-to-Markdown conversion are **explicitly kept outside `moc-study-db`** in a separate document conversion project.

### Why Decouple?
- **Clean domain boundary:** `moc-study-db` focuses strictly on the structured study database, API (`/api/v1`, `/api/v2`, `/api/studio`), search/RAG indexing, and frontend (Public Library PWA + Editorial Studio).
- **Zero OCR bloat:** No Tesseract, Devanagari traineddata, Poppler, or heavy CPU-bound OCR workers inside `moc-study-db`'s Docker containers.
- **Independent lifecycles:** The external conversion pipeline can evolve, benchmark, and review OCR quality independently, then hand off clean structured output (Markdown + `manifest.json` + figures) to `moc-study-db` for import.

## 4. Repository Layout (Planned)

```text
z:\moc-study-db\
├── apps/
│   ├── api/                 # Django 5 + Django Ninja + Celery tasks
│   ├── web/                 # Next.js Public Library PWA + Editorial Studio + Developer Portal
│   └── mobile/              # React Native (Expo) offline-first student app (Slice 009)
├── packages/
│   └── api-client/          # Auto-generated TypeScript client from OpenAPI schema
├── infra/
│   └── docker/              # compose.dev.yml, compose.prod.yml, Dockerfiles, Caddyfile
├── docs/                    # Architecture, schema, pipeline, RBAC, API, search, offline, roadmap
└── scripts/                 # Seed taxonomy, CLI batch ingest, backup/verify scripts
```
