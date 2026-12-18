# Feature Specification: Foundation, Runtime Stack & Taxonomy Core (Slice 001)

**Feature Branch**: `001-foundation-taxonomy-core`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "Slice 001 — Foundation, Docker Stack & Taxonomy Core from docs/06-slice-roadmap.md"

## Clarifications

### Session 2026-12-18

- Q: How should PostgreSQL and Redis be provisioned in the local development Docker stack (`infra/docker/compose.dev.yml`)? → A: Self-contained local `postgres` (`pgvector`) and `redis` containers in `compose.dev.yml` on a local `shared_data_net`, with an optional override file/env vars to connect to an external shared hub on the home server.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Standalone Environment Startup & Health Verification (Priority: P1)

As a platform operator, I want to start the entire standalone knowledge-base environment with a single command and verify that every core service is healthy, isolated from sibling platforms, and serving live interactive API documentation.

**Why this priority**: Every subsequent slice (PDF ingestion, hybrid search, editorial studio, curated courses, and public library) depends on a working, reproducible, isolated foundation with verifiable health checks and API contract discovery.

**Independent Test**: Start the environment from a clean checkout, query the health endpoint, open the interactive API documentation and OpenAPI schema endpoints, and confirm automated verification passes without touching any external sibling project.

**Acceptance Scenarios**:

1. **Given** a fresh checkout of the repository with environment configuration, **When** an operator starts the development stack, **Then** the application service, background job workers (separate queues for heavy document processing and general tasks), data store, cache/broker, and web application shell all start and report healthy status.
2. **Given** the running stack, **When** an operator or monitoring probe requests the service health endpoint, **Then** the system verifies live connectivity to both the primary data store (including required search and vector capabilities) and the cache/message broker, returning an explicit healthy status payload.
3. **Given** the running stack, **When** a consumer or developer opens the interactive API documentation or schema endpoint, **Then** the system serves a valid OpenAPI 3.1 specification listing all registered endpoints and standard error schemas.
4. **Given** the standalone operation rule, **When** the stack starts and runs its full automated test suite, **Then** zero files, databases, or cache namespaces belonging to `malay-online-classes` are created, read, or modified.

---

### User Story 2 - Hierarchical Bilingual Curriculum Taxonomy & Tag Catalog (Priority: P1)

As a curriculum administrator or API consumer, I want to manage and query a flexible hierarchical curriculum taxonomy (boards, exams, class levels, subjects, streams, units, topics) and cross-cutting metadata tags in both English and Hindi (Devanagari), so that all future books, topic chunks, and curated courses attach to a consistent, bilingual curriculum structure.

**Why this priority**: Taxonomy nodes and tags are the shared backbone referenced by V1 source books, V1 topic chunks, V2 curated courses, RBAC scope assignments, and faceted public search.

**Independent Test**: Seed or create a multi-level curriculum hierarchy (e.g., Board -> Class Level -> Subject -> Unit -> Topic) and tags with English and Hindi names, then query the public taxonomy and tag endpoints with kind/parent filters and language parameters (`en`, `hi`) to verify accurate tree structure, ordering, active filtering, and deterministic language fallback.

**Acceptance Scenarios**:

1. **Given** a seeded hierarchical taxonomy with boards, class levels, and subjects, **When** an API consumer requests the taxonomy endpoint with no filters, **Then** the system returns all active taxonomy nodes with their parent relationship, kind, code, slug, localized names, and sort order.
2. **Given** active and inactive taxonomy nodes across multiple levels, **When** an API consumer filters by `kind` (e.g., `board`, `class_level`, `subject`) or by `parent`, **Then** only matching active nodes are returned in deterministic `sort_order`.
3. **Given** a taxonomy node or tag that has an English name (`name_en`) and Hindi name (`name_hi`), **When** a consumer requests `?lang=hi` (or `Accept-Language: hi`), **Then** the Hindi Devanagari label is returned as the primary display label with `fallback: false`; if `name_hi` is absent, the English label is returned with `fallback: true`.
4. **Given** an attempt to create two sibling taxonomy nodes under the same parent with the same `slug`, **When** the record is saved, **Then** the system rejects the duplicate while still allowing the same `slug` under different parents (e.g., `mathematics` under Class 9 and `mathematics` under Class 10).
5. **Given** a catalog of metadata tags categorized by `exam_focus`, `format`, `difficulty`, and `custom`, **When** a consumer queries the public tags endpoint, **Then** all active tags are returned with unique slugs, categories, and bilingual labels.

---

### User Story 3 - Content-Addressed Media Asset Registry & Visibility Boundary (Priority: P2)

As a platform operator, I want a content-addressed registry for immutable media assets (source PDFs, page images, cropped figures, diagrams, attachment PDFs) with explicit visibility classification, so that duplicate files are never stored twice and `internal_only` assets can never leak to public consumers.

**Why this priority**: Slice 002 PDF ingestion, figure cropping, and Slice 006/007 offline SHA-256 media bundles all rely on `MediaAsset` deduplication and strict `internal_only` vs. `public_open` enforcement from day one.

**Independent Test**: Register media assets with distinct and duplicate SHA-256 hashes and mixed visibility (`internal_only` and `public_open`), verify duplicate hashes are rejected/deduplicated at the data layer, and verify public-facing queries never expose `internal_only` assets.

**Acceptance Scenarios**:

1. **Given** a new media asset with a valid SHA-256 digest, kind, storage path, MIME type, byte size, and visibility, **When** it is persisted, **Then** the record is stored with its immutable metadata, optional dimensions, and bilingual alt text.
2. **Given** an existing media asset with a recorded SHA-256 digest, **When** another registration attempts to store an asset with the same SHA-256 digest, **Then** the system enforces uniqueness on the content hash rather than creating a duplicate entry.
3. **Given** media assets marked `internal_only` and `public_open`, **When** any public-scoped lookup or listing is executed, **Then** `internal_only` assets are strictly excluded and never returned.

---

### User Story 4 - Repeatable Bootstrap Seeding (Super Admin & Starter Curriculum) (Priority: P2)

As a platform operator initializing a new environment, I want idempotent bootstrap commands that provision an initial Super Admin account and populate starter CBSE/RBSE curriculum taxonomy nodes and metadata tags, so any environment reaches a usable state in seconds without manual data entry or duplicate records.

**Why this priority**: Enables repeatable local development, CI testing, and fresh production bring-up without manual setup steps.

**Independent Test**: Run the Super Admin bootstrap command and the starter taxonomy/tag seed command twice in succession on a clean database; verify the Super Admin account and expected CBSE/RBSE boards, classes, subjects, and starter tags exist after the first run and that the second run completes cleanly with zero duplicates.

**Acceptance Scenarios**:

1. **Given** a freshly migrated database and Super Admin credentials provided via configuration or arguments, **When** an operator runs the Super Admin bootstrap command, **Then** an active Super Admin user is created; running the command again updates or preserves the account without failing or duplicating it.
2. **Given** a freshly migrated database, **When** an operator runs the curriculum taxonomy seed command, **Then** CBSE and RBSE boards, standard class levels, core subjects (with both English and Hindi Devanagari names), and starter metadata tags (`ncert`, `board-exam`, `formula-sheet`, `numericals`, `beginner`, `pyq`) are created in a valid parent-child hierarchy.
3. **Given** an already-seeded database, **When** an operator re-runs the curriculum taxonomy seed command, **Then** the command succeeds cleanly, preserves existing record identifiers, and creates zero duplicate nodes or tags.

---

### Edge Cases

- **Root-level taxonomy slug uniqueness**: Two root nodes (`parent` is null) with the same `slug` must be rejected just like two siblings under the same non-null parent.
- **Circular hierarchy prevention**: Attempting to set a taxonomy node's `parent` to itself or one of its own descendants must be rejected with a clear validation error.
- **Missing Hindi translation fallback**: When `?lang=hi` is requested for a node or tag with an empty `name_hi`, the response must fall back deterministically to `name_en` and flag `fallback: true`; conversely, when `?lang=en` is requested and `name_en` is empty (if ever), fall back to `name_hi` with `fallback: true`.
- **Invalid filter or unknown parent identifier**: Requesting `/api/v1/taxonomy` with an unrecognized `kind` or malformed `parent` identifier must return an RFC 7807 `application/problem+json` error response with HTTP 400/422, not a 500 server error.
- **Degraded dependency on health check**: If the data store or cache/broker is unreachable, the health check endpoint must return HTTP 503 with structured status indicating which dependency failed.
- **Public caching vs. Studio no-store headers**: Public taxonomy/tag read responses must include public edge-caching headers (`Cache-Control` with `s-maxage`, `stale-while-revalidate`, `stale-if-error`, and `ETag`), whereas any `/api/studio/*` endpoint must emit `Cache-Control: private, no-store`.
- **Missing Super Admin seed credentials**: Running the Super Admin bootstrap command without required credentials in non-interactive mode must fail fast with a clear actionable error message rather than creating an insecure default password.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The repository MUST establish the planned monorepo workspace layout containing separate top-level directories for the backend API (`apps/api`), web application (`apps/web`), vendored extraction package placeholder (`packages/doc-extractor`), generated API client package placeholder (`packages/api-client`), and container infrastructure (`infra/docker`).
- **FR-002**: The runtime environment MUST run completely standalone from `malay-online-classes`, using a dedicated database (`moc_study_db`), an isolated cache/broker namespace, and a self-contained local development Docker Compose stack (`infra/docker/compose.dev.yml`) that provisions local `postgres` (`pgvector`) and `redis` containers on a local `shared_data_net`, while supporting an optional override file and environment variables to attach to an external shared Postgres/Redis hub on `shared_data_net` for home-server deployment.
- **FR-003**: The database initialization MUST enable and verify the required search, accent-normalization, and vector extensions (`pg_trgm`, `unaccent`, `pgvector`) during setup/migration.
- **FR-004**: The background processing runtime MUST define two distinct worker queues—an `ocr` queue constrained to single-job concurrency (`concurrency=1`) and a `default` queue for general background tasks—both verifiable at startup.
- **FR-005**: The API service MUST expose a health endpoint that checks live application readiness, primary database connectivity (including required extensions), and cache/broker connectivity, returning HTTP 200 when healthy and HTTP 503 when degraded.
- **FR-006**: The API service MUST serve an OpenAPI 3.1 schema at `/api/schema` and interactive API documentation at `/docs`, and MUST format error responses according to RFC 7807 (`application/problem+json`).
- **FR-007**: The system MUST persist hierarchical `TaxonomyNode` records supporting kinds (`board`, `exam`, `class_level`, `subject`, `stream`, `unit`, `topic`), optional self-referencing `parent`, unique `slug` per parent (including root level), optional `code`, `name_en`, `name_hi`, extensible `names_i18n` map, `sort_order`, and `is_active`, while rejecting self-referential or cyclic parent assignments.
- **FR-008**: The system MUST persist `Tag` records with a globally unique `slug`, `name_en`, `name_hi`, and `category` (`exam_focus`, `format`, `difficulty`, `custom`), plus active status.
- **FR-009**: The system MUST persist `MediaAsset` records with `kind` (`source_pdf`, `page_image`, `cropped_figure`, `diagram`, `attachment_pdf`), globally unique `sha256` content digest, `storage_path`, `mime_type`, `size_bytes`, optional `width` and `height`, optional `alt_text_en` and `alt_text_hi`, and `visibility` (`internal_only`, `public_open`, defaulting to `internal_only` to fail closed).
- **FR-010**: The API MUST expose public read endpoints `GET /api/v1/taxonomy` (supporting filtering by `kind`, `parent`, and language preference via `?lang=en|hi` or `Accept-Language`) and `GET /api/v1/tags` (supporting filtering by `category` and language preference), emitting deterministic language fallback (`fallback: true|false`) and public edge-caching headers (`Cache-Control` with `s-maxage`, `stale-while-revalidate`, `stale-if-error`, and strong `ETag`).
- **FR-011**: The system MUST enforce that `internal_only` media assets are never returned on any public `/api/v1/*` endpoint and that any `/api/studio/*` routes emit `Cache-Control: private, no-store`.
- **FR-012**: The system MUST provide an idempotent Super Admin bootstrap command that creates or updates the initial Super Admin account from explicit environment/CLI parameters without hardcoded insecure defaults.
- **FR-013**: The system MUST provide an idempotent curriculum seed command that populates starter CBSE and RBSE boards, class levels, core subjects (bilingual English + Hindi Devanagari), and starter metadata tags without creating duplicates on repeated runs.
- **FR-014**: The web application workspace (`apps/web`) MUST boot cleanly inside the container stack and serve a minimal health-checkable landing shell so subsequent slices can add the Public Library and Editorial Studio without re-scaffolding.

### Key Entities *(include if feature involves data)*

- **TaxonomyNode**: A node in the hierarchical curriculum tree representing a board, exam, class level, subject, stream, unit, or topic. Attributes: unique identifier, optional parent node reference, kind, slug (unique per parent including root), optional curriculum code, English name, Hindi (Devanagari) name, extensible localized names map, sort order, active flag, timestamps.
- **Tag**: A cross-cutting metadata label attached to books, topics, or courses. Attributes: unique identifier, globally unique slug, English name, Hindi (Devanagari) name, category (`exam_focus`, `format`, `difficulty`, `custom`), active flag, timestamps.
- **MediaAsset**: An immutable, content-addressed file record stored on the media volume. Attributes: unique identifier, kind (`source_pdf`, `page_image`, `cropped_figure`, `diagram`, `attachment_pdf`), unique SHA-256 hash, relative storage path, MIME type, size in bytes, optional pixel width and height, optional bilingual alt text, visibility (`internal_only` or `public_open`, fail-closed default `internal_only`), timestamps.
- **User (Super Admin Bootstrap)**: Platform administrator account provisioned via bootstrap command to manage initial setup and future scoped RBAC assignments.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A developer can bring up the full local stack from a clean checkout using one compose command, with all services reaching healthy status within 90 seconds (excluding first-time image pulls).
- **SC-002**: The health endpoint returns HTTP 200 confirming live database, required extensions (`pg_trgm`, `unaccent`, `pgvector`), and cache/broker connectivity, and returns HTTP 503 within 5 seconds when a backing dependency is unavailable.
- **SC-003**: `/api/schema` returns a valid OpenAPI 3.1 document and `/docs` renders interactive API documentation with HTTP 200.
- **SC-004**: Running both bootstrap seed commands (Super Admin and CBSE/RBSE taxonomy + starter tags) twice consecutively completes with exit code 0 and produces identical record counts on both runs (100% idempotent).
- **SC-005**: 100% of automated tests pass—covering taxonomy hierarchy integrity, slug uniqueness (root and nested), cycle rejection, bilingual fallback, tag filtering, media SHA-256 deduplication, `internal_only` visibility isolation, caching headers, and RFC 7807 error responses.
- **SC-006**: Zero modifications or runtime dependencies exist against `malay-online-classes`.

## Assumptions

- **Local Development Self-Containment**: The development container stack (`infra/docker/compose.dev.yml`) will include local PostgreSQL (with `pgvector`) and Redis containers attached to a `shared_data_net` network so `docker compose up` works out-of-the-box on any developer machine, while supporting environment-variable overrides to point at an external shared Postgres/Redis hub on the home server.
- **Starter Curriculum Seed Scope**: The initial CBSE/RBSE seed will cover both boards (`cbse`, `rbse`), Classes 6–12 (`class-6` through `class-12`), and core school subjects (Mathematics, Science, Social Science, English, Hindi, Sanskrit, Physics, Chemistry, Biology for senior classes) with English and Hindi (Devanagari) names, plus starter tags (`ncert`, `board-exam`, `formula-sheet`, `numericals`, `beginner`, `pyq`).
- **Placeholder Packages**: In Slice 001, `packages/doc-extractor` and `packages/api-client` are scaffolded as valid, minimal package skeletons; actual OCR engine vendoring happens in Slice 002 and OpenAPI client codegen happens in Slice 006.
- **Authentication & Scoped RBAC**: Full scoped RBAC (`Role`, `UserScopeAssignment`, `AuditLog`) is deferred to Slice 004 per the roadmap; Slice 001 only provisions the foundational user model and Super Admin bootstrap command.
- **Media Binary Upload Endpoints**: Full PDF upload and figure-cropping pipelines are delivered in Slice 002; Slice 001 establishes the `MediaAsset` domain model, constraints, visibility enforcement, and media volume mount.
