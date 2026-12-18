# MOC Study DB (`moc-study-db`)

Standalone **Study Material Knowledge Base & Guided Course API** for the Malay Online Classes ecosystem—and open for external consumers.

> **Strict Separation Rule:** This project is built and operated completely independently. It does **not** modify `malay-online-classes`. When `malay-online-classes` (or any external app) is ready, it consumes this service strictly through its HTTP/JSON API.

## What This Platform Does

1. **V1 — Structured Book & Topic Library:** Ingests pre-extracted structured textbooks and study documents (Markdown/JSON bundles with figures & page anchors) into clean, verified, topic-level structured text with rich search metadata.
2. **V2 — Readymade Guided Courses:** Gives a non-technical team of subject experts a purpose-built Studio UI to search V1 topics, refine/author readymade guided courses, pass review, and publish immutable snapshots.
3. **Open + Internal API:** Exposes both V1 (open-licensed books) and V2 (curated courses) via a fast, edge-cached, OpenAPI-documented REST API with tiered API keys.

## Documentation Map

| Doc | Covers |
|---|---|
| [00-vision.md](docs/00-vision.md) | Product vision, V1 vs V2 model, open API philosophy, non-goals |
| [01-architecture.md](docs/01-architecture.md) | System diagram, stack, Docker/Cloudflare deployment, and decoupled ingestion boundary |
| [02-domain-model.md](docs/02-domain-model.md) | Database schema (Taxonomy, V1 Library, V2 Courses, Provenance, Revisions, API Keys) |
| [03-pdf-ingestion-and-metadata.md](docs/03-pdf-ingestion-and-metadata.md) | Structured content ingestion (Markdown/JSON bundles), topic splitting, metadata generation, licensing gates |
| [04-roles-permissions-workflow.md](docs/04-roles-permissions-workflow.md) | Owner-controlled RBAC, subject-scoped permissions, editorial approval workflows, audit logs |
| [05-api-and-caching.md](docs/05-api-and-caching.md) | `/api/v1` & `/api/v2` contracts, rate limits, Cloudflare edge caching, webhooks |
| [06-slice-roadmap.md](docs/06-slice-roadmap.md) | Vertical slice roadmap (Slices 001–009) including Public Library PWA, offline sync, and Mobile App |
| [07-search-architecture.md](docs/07-search-architecture.md) | Weighted FTS + `pg_trgm` + `pgvector` iterative scans, Hinglish aliases, `< 20ms` suggest, perf gates |
| [08-public-library-and-offline-sync.md](docs/08-public-library-and-offline-sync.md) | Public Library PWA (IndexedDB), Mobile App (SQLite FTS5), offline bundles, and power-cut resilience |
