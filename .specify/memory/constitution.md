# MOC Study DB Constitution

## Core Principles

### I. Strict Separation & Standalone Operation (NON-NEGOTIABLE)
`moc-study-db` MUST be developed, tested, and operated completely independently from `malay-online-classes`. It MUST maintain its own repository, its own PostgreSQL database (`moc_study_db`), its own Redis keyspace/DB index, and its own Docker Compose deployment. Neither code nor migrations in `moc-study-db` may modify `malay-online-classes`; all internal and external consumers MUST integrate strictly through the documented HTTP/JSON REST API and signed outbound webhooks.

### II. Two-Tier Knowledge Integrity (V1 vs V2 Immutability & Provenance)
The platform MUST strictly separate **V1 (Structured Source Library)** from **V2 (Curated Guided Courses)**:
- V1 MUST remain faithful to source books (exact verified text, page citations, cropped diagrams, and metadata).
- V2 MUST be authored via **copy-on-curate** with explicit provenance links to V1 `TopicChunk`s; re-extracting or correcting a V1 book MUST NEVER overwrite human-authored V2 content.
- Published V2 `CourseSnapshot`s MUST be immutable. Editing a published course MUST occur on a separate working draft while live public endpoints continue serving the active published snapshot with zero downtime.
- Every edit to V1 `TopicChunk`s or V2 `StudyUnit`/`StudyBlock`s MUST record an append-only `Revision` supporting 1-click rollback.

### III. Security, Licensing & Owner-Controlled Scoped RBAC (NON-NEGOTIABLE)
- Content marked `internal_only` (including copyrighted source PDFs and unverified drafts) MUST NEVER leak through any public `/api/v1` or `/api/v2` endpoint, any search mode (`keyword`, `semantic`, `hybrid`), typeahead suggestions, or public partial `pgvector` HNSW indexes. Automated security regression tests MUST prove this boundary.
- Staff permissions MUST follow least-privilege, owner-controlled scoped RBAC (Super Admin, Ingestion Operator, Subject Expert, Reviewer/Approver) scoped to specific Taxonomy Nodes or Courses, with separation of duties (experts cannot self-publish unless explicitly granted `can_self_publish`) and instant revocation.
- API keys MUST be stored hashed (SHA-256) with only prefixes visible after creation, enforced via Redis token-bucket rate limiting. All sensitive administrative, visibility, publishing, and key actions MUST write to an append-only `AuditLog`.

### IV. Non-Technical Editorial First & Bilingual Indian-Font Native
- Non-technical staff (Ingestion Operators, Subject Experts, Reviewers) MUST be able to run their full workflow—importing structured book content, reviewing/editing chapters & topic chunks, metadata editing, copy-on-curate course authoring, diff review, and publishing—inside the Next.js Studio UI without touching a terminal or raw JSON.
- The platform MUST treat English, Hindi (Devanagari), Sanskrit, and Romanized Hinglish (`search_aliases`) as first-class citizens across ingestion, rendering (KaTeX + Devanagari), and search.
- Raw PDF OCR and document-to-Markdown conversion are strictly out of scope for `moc-study-db` and are handled externally; `moc-study-db` MUST ingest clean structured content (Markdown, JSON, or versioned import bundles with optional figures/media) with zero OCR/Tesseract runtime dependencies.

### V. Offline-First, Edge-Cached & Performance-Gated Delivery
- Public read endpoints and immutable course/book bundles MUST emit Cloudflare edge caching headers (`s-maxage`, `stale-while-revalidate`, `stale-if-error`, strong `ETag`, and `immutable` for versioned bundles) to survive home-server power cuts; Studio endpoints (`/api/studio/*`) MUST emit `Cache-Control: private, no-store`.
- Offline bundles MUST use content-addressed SHA-256 media deduplication and lightweight delta manifests (`POST /api/v2/sync/manifest`) to support Web PWA (IndexedDB) and Mobile App (SQLite + FTS5) offline reading.
- Search MUST meet hard performance gates on a 50,000-row benchmark: `< 20ms` p95 for `/api/v1/search/suggest` and `< 100ms` p95 for hybrid `/api/v1/search`, using denormalized primary filter columns, partial HNSW indexes with `pgvector` iterative scans, and compact card responses (never returning full `body_markdown` or `blocks` in search listings).

## Technical & Architectural Constraints

- **Backend Stack**: Django 5 + Django Ninja (OpenAPI 3.1 at `/api/schema` and `/docs`), PostgreSQL (`moc_study_db` with `pg_trgm`, `unaccent`, `pgvector`), Redis, and Celery (`default` queue for content import/chunking, metadata, embeddings, bundle builds, and webhooks) on `shared_data_net`.
- **Frontend & Client Stack**: Next.js (App Router, TypeScript, PWA) serving both Public Study Library (`/`, `/explore`, `/courses`, `/books`, `/offline`), Developer Portal (`/developers`), and Editorial Studio (`/studio`), plus auto-generated `packages/api-client` from OpenAPI and React Native (Expo) mobile app in Slice 009.
- **API Standards**: Versioned namespaces (`/api/v1`, `/api/v2`, `/api/studio`), cursor pagination for public feeds/search, RFC 7807 `application/problem+json` error responses, deterministic `?lang=en|hi` fallback, and HMAC-SHA256 signed outbound webhooks.
- **Explicit Non-Goals**: Raw PDF OCR / document-conversion pipelines (handled by a separate external tool), video hosting/streaming, live classes, student comments, institute/fee management, course sales, and payment processing are strictly out of scope.

## Vertical Slice Delivery & Quality Gates

- Features MUST be delivered as end-to-end vertical slices aligned with `docs/06-slice-roadmap.md` (Slices 001–009), each with an explicit verification gate (automated pytest/integration tests, security checks, and performance/offline checks where applicable).
- Every slice MUST follow the Spec Kit lifecycle: `/slice-kickoff` (`specify → clarify → plan → tasks → analyze`) → `/speckit-implement` → `/slice-wrapup` (`converge → context cleanup`).
- No slice may be wrapped up or merged while `CRITICAL` analysis issues or unresolved `speckit-converge` gaps remain.

## Governance

This constitution supersedes ad-hoc conventions and implementation shortcuts. All specifications (`/speckit-specify`), plans (`/speckit-plan`), cross-artifact analyses (`/speckit-analyze`), and convergence audits (`/speckit-converge`) MUST verify compliance against these principles. Any violation of a MUST rule is a `CRITICAL` finding requiring immediate remediation before implementation or merge.

Amendments to this constitution MUST be proposed explicitly via `/speckit-constitution`, documented with rationale, and versioned semantically:
- **MAJOR**: Removal or backward-incompatible redefinition of a core principle.
- **MINOR**: Addition of a new principle, section, or materially expanded governance rule.
- **PATCH**: Clarifications, wording improvements, or non-semantic refinements.

**Version**: 2.0.0 | **Ratified**: 2026-12-18 | **Last Amended**: 2026-12-18
