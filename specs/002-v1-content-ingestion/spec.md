# Feature Specification: V1 Structured Content Models & Ingestion Pipeline

**Feature Branch**: `002-v1-content-ingestion`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "/slice-kickoff slice 002 — Slice 002: V1 Structured Content Models & Ingestion Pipeline (SourceBook, ImportJob, BookPage, BookChapter, TopicChunk, versioned Content Import Contract for Markdown/JSON/.zip bundles, deterministic chapter/topic splitter, LaTeX/table/Devanagari preservation, SHA-256 deduplicated figure ingestion, idempotent re-import, CLI + Studio API endpoints, and English + Hindi Devanagari E2E gate)."

## Clarifications

### Session 2026-12-18

- Q: How should book imports submitted through the Studio API execute by default? → A: Asynchronous by default (`202 Accepted` returning an `ImportJob` for status polling), with an optional synchronous mode (`sync=true`) for small imports and CLI/test convenience.
- Q: How should staff users authenticate to the new `/api/studio/*` endpoints in Slice 002 before full Scoped RBAC is introduced in Slice 004? → A: Staff session authentication plus HTTP Basic auth for active `is_staff`/`is_superuser` accounts, wrapped in a single auth guard ready for Slice 004 RBAC.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Import Structured Textbook Content Bundles (Priority: P1)

As an Ingestion Operator, I want to import pre-extracted textbook content—in Markdown (with `<!-- pNNNN -->` page anchors), JSON bundle, or `.zip` bundle (containing a versioned `manifest.json`, chapter/book Markdown, and optional figure assets)—via a command-line command or editorial management interface so that clean, structured study material enters the Version 1 Source Library without running any OCR inside the platform.

**Why this priority**: Ingesting structured books and their figures is the foundational entry point for all V1 study content; without it, no chapters, topics, or search records can exist.

**Independent Test**: Submit a valid `.zip` bundle (and standalone Markdown/JSON inputs) with book metadata, page anchors, math formulas, tables, and embedded figures; confirm a `SourceBook` and `ImportJob` are created, figures are stored once by content checksum with rewritten canonical references, and the import finishes cleanly.

**Acceptance Scenarios**:

1. **Given** a valid `.zip` content bundle containing `manifest.json` (contract version `1.0`), Markdown content with `<!-- p0001 -->` page anchors, and two figure images, **When** an operator triggers an import via CLI or Studio endpoint, **Then** the system creates an `ImportJob`, registers or locates the `SourceBook` (defaulting visibility to `internal_only`), ingests each figure as a deduplicated `MediaAsset`, rewrites relative figure links in the stored content to canonical media references, and marks the `ImportJob` as `completed`.
2. **Given** a standalone Markdown file or JSON bundle conforming to the versioned Content Import Contract, **When** an operator imports it with required book metadata (title, language, license, taxonomy references), **Then** the system validates the contract version and structure and imports the book using the same normalization pipeline.
3. **Given** a bundle containing an unsupported contract version, malformed manifest, missing referenced figure, or invalid encoding, **When** an import is attempted, **Then** the system rejects or fails the `ImportJob` with a structured error log (or records non-fatal warnings for missing optional assets) without leaving partial corrupted chapters or chunks.
4. **Given** a bundle containing inline/display LaTeX equations (`$...$`, `$$...$$`), Markdown tables, and Hindi Devanagari or Sanskrit Unicode text, **When** imported, **Then** all mathematical notation, table formatting, and Indic script characters are preserved verbatim without mangling or normalization loss.

---

### User Story 2 - Deterministic Chapter & Topic Splitting with Page Provenance (Priority: P1)

As a Subject Expert or Ingestion Operator, I want imported book content to be deterministically split into ordered chapters (`BookChapter`), searchable topic units (`TopicChunk`), and optional page-level reference records (`BookPage`) so that every topic carries accurate page citations, heading hierarchy, and pre-computed filter attributes ready for review and search.

**Why this priority**: The `TopicChunk` is the core unit of the entire V1 knowledge base and future V2 course curation; deterministic splitting with verifiable page citations ensures faithful source provenance.

**Independent Test**: Import a multi-chapter English book and a multi-chapter Hindi (Devanagari) book containing page anchors (`<!-- pNNNN -->`), numbered sections (`1.1`, `Exercise 4.2`), Hindi chapter headings (`अध्याय 2`), LaTeX formulas, and worked examples; verify exact chapter/chunk hierarchy, `page_start`/`page_end` bounds, `heading_path`, and denormalized filter fields.

**Acceptance Scenarios**:

1. **Given** an imported book with explicit chapter definitions in `manifest.json`, **When** the splitter runs, **Then** it creates ordered `BookChapter` records matching the manifest and splits each chapter's headings into ordered `TopicChunk` records with accurate `sort_order`, `heading_path`, `page_start`, and `page_end`.
2. **Given** a single Markdown document without explicit chapter splits in the manifest, **When** the deterministic splitter runs, **Then** it detects chapter boundaries from top-level headings (`#`) and numbered/bilingual chapter patterns (e.g., `Chapter 1`, `अध्याय 2`), and splits sub-sections (`##`, `###`, numbered sections like `4.3`, `Exercise 4.2`) into `TopicChunk` records without breaking inside LaTeX blocks or Markdown tables.
3. **Given** content containing `<!-- pNNNN -->` page anchors (and optional page reference images), **When** imported, **Then** the system populates `BookPage` records for each anchored page and computes accurate `page_start` and `page_end` ranges on every `BookChapter` and `TopicChunk`.
4. **Given** a `SourceBook` linked to curriculum taxonomy nodes (board, class level, subject), **When** `TopicChunk`s are created or updated, **Then** each chunk automatically inherits denormalized filter attributes (`visibility`, `board_id`, `class_level_id`, `subject_id`) and detects structural content signals (`has_formulas`, `has_examples`, structured `blocks` summary) for fast filtering.

---

### User Story 3 - Idempotent Re-Import & Provenance Safety (Priority: P2)

As an Ingestion Operator, I want re-importing the same content bundle or an updated revision of a book to be safe and idempotent so that repeated imports never create duplicate books, chapters, chunks, or media files and never silently destroy human-verified editorial work.

**Why this priority**: Real-world textbook ingestion pipelines are run repeatedly as external conversion tools improve; idempotency prevents data duplication and protects editorial verification effort.

**Independent Test**: Run the same book import twice consecutively and verify record counts remain identical and the second run reports an idempotent/no-op outcome; then re-import an updated bundle with modified text and verify draft chunks update cleanly while verified chunks are protected unless explicitly forced.

**Acceptance Scenarios**:

1. **Given** a `SourceBook` previously imported from a bundle with source checksum `X`, **When** the exact same bundle (checksum `X`) is imported again, **Then** no duplicate `SourceBook`, `BookChapter`, `TopicChunk`, or `MediaAsset` records are created, and the `ImportJob` completes with a clear idempotent status/note.
2. **Given** a `.zip` bundle that reuses an image byte-for-byte identical to an existing `MediaAsset` (same SHA-256), **When** imported (even for a different book), **Then** the existing `MediaAsset` is reused without duplicating storage on disk.
3. **Given** a `SourceBook` that already has some `TopicChunk`s marked `verified` and others still in `draft`, **When** an updated bundle (new checksum `Y`) is re-imported without force-overwrite, **Then** unverified (`draft`/`needs_review`) chunks are refreshed from the new bundle while `verified` chunks are preserved and flagged with a warning in the `ImportJob`.

---

### User Story 4 - Studio Management of Books, Chapters, Chunks & Import Jobs (Priority: P2)

As an authorized Staff Member, I want editorial management endpoints to create, inspect, update, and archive `SourceBook`s, `BookChapter`s, and `TopicChunk`s, as well as trigger and inspect `ImportJob`s, with strict copyright/visibility guardrails and version tracking.

**Why this priority**: Editorial tools and automated workflows need clean CRUD and job-inspection interfaces before the Slice 004 Studio UI is built.

**Independent Test**: Authenticate as an authorized staff user, create/update a `SourceBook`, verify attempting to publish a `copyrighted_internal` book as `public_open` is rejected, edit a `TopicChunk` and confirm its `version` increments, and inspect `ImportJob` progress and warnings.

**Acceptance Scenarios**:

1. **Given** an authenticated staff user, **When** they create or update a `SourceBook` with `license = copyrighted_internal` and attempt to set `visibility = public_open`, **Then** the system rejects the request with a structured validation error and keeps `visibility = internal_only`.
2. **Given** an authenticated staff user, **When** they update a `TopicChunk`'s title, body, metadata, or chapter assignment, **Then** the system increments `TopicChunk.version`, refreshes derived signals (`has_formulas`, `has_examples`, `blocks`), and returns the updated chunk.
3. **Given** an authenticated staff user, **When** they list or inspect `ImportJob`s for a book, **Then** they see `source_format`, `status`, `progress_items`, `total_items`, `warnings_count`, `source_checksum`, `error_log`, and timestamps.
4. **Given** an unauthenticated caller, **When** they attempt to access any Studio content-management or import endpoint, **Then** the system denies access with an authentication error and emits non-cacheable headers (`private, no-store`).

---

### User Story 5 - End-to-End Bilingual Gate Verification (Priority: P3)

As a Platform Maintainer, I want an automated end-to-end verification suite covering both an English textbook bundle and a Hindi (Devanagari) textbook bundle so that every release guarantees intact bilingual ingestion, figure deduplication, page citations, and idempotent re-imports.

**Why this priority**: Directly satisfies the Slice 002 Roadmap Gate and guards against regressions in Indic text, LaTeX preservation, and deterministic splitting.

**Independent Test**: Run the automated E2E fixture import suite with 1 English textbook bundle and 1 Hindi (Devanagari) textbook bundle and verify all assertions pass deterministically.

**Acceptance Scenarios**:

1. **Given** a sample English textbook bundle (with chapters, sub-topics, LaTeX math, Markdown tables, `<!-- pNNNN -->` anchors, and figures) and a sample Hindi (Devanagari) textbook bundle (`अध्याय` headings, Devanagari text, formulas, page anchors, and figures), **When** both are imported end-to-end and then re-imported, **Then** all chapters, topic chunks, page citations, canonical figure references, and denormalized filter fields match expected outputs with zero duplication on re-import.

---

### Edge Cases

- **Unanchored Markdown**: A Markdown file has no `<!-- pNNNN -->` anchors at all → `page_start` and `page_end` remain `null`, no `BookPage` records are forced, and chapter/topic splitting still succeeds cleanly.
- **Headings inside fenced code blocks or LaTeX display math**: Lines starting with `#` inside fenced code blocks (` ``` `) or display math (`$$ ... $$`) MUST NOT be mistaken for chapter or topic headings.
- **Large Markdown tables and multi-line `$$` blocks**: Splitting MUST never split in the middle of a table or display math block; chunks break only at heading boundaries.
- **Path traversal or unsafe filenames in `.zip` bundles**: Zip entries containing `..`, absolute paths, symlinks, or disallowed MIME types MUST be rejected safely before writing to disk.
- **Duplicate slugs within a book**: Two chapters or two topic chunks with identical headings (e.g., multiple `"Exercises"` or `"अभ्यास"` sections) MUST receive deterministic unique slugs (e.g., `-2`, `-3` suffixes) rather than failing on unique constraints.
- **Book visibility change propagation**: When a `SourceBook`'s `visibility` changes (e.g., `internal_only` → `public_open` for an open-licensed book, or revoked back to `internal_only`), all child `TopicChunk` denormalized `visibility` values MUST stay synchronized.
- **Oversized or corrupt `.zip` / empty Markdown**: Empty content or corrupt archives fail the `ImportJob` cleanly with a descriptive `error_log` and zero orphaned records.
- **Zero OCR / external dependency boundary**: No OCR engine, Tesseract binary, or PDF-rendering library is required or invoked during any import flow.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST store `SourceBook` records with unique `slug`, bibliographic fields (`title`, `subtitle`, `authors`, `publisher`, `edition`, `publication_year`, `isbn`), `languages`, `primary_lang`, optional reference `pdf_asset_id`, `page_count`, `license`, `visibility`, curriculum `taxonomy_nodes`, flexible `metadata`, workflow `status`, and audit timestamps/actors.
- **FR-002**: System MUST default every newly created `SourceBook` to `visibility = internal_only` and `status = draft`, and MUST enforce that books with `license = copyrighted_internal` can NEVER be set to `visibility = public_open`.
- **FR-003**: System MUST store `ImportJob` records linked to a `SourceBook` tracking `source_format` (`markdown`, `json_bundle`, `zip_bundle`), `status` (`queued`, `running`, `completed`, `failed`, `cancelled`), `progress_items`, `total_items`, `warnings_count`, `source_checksum` (SHA-256), `error_log`, `started_at`, and `finished_at`.
- **FR-004**: System MUST store optional `BookPage` records unique per `(book, page_number)` with optional `page_image_id`, `raw_markdown`, `cleaned_markdown`, and verification metadata (`is_verified`, `verified_by`, `verified_at`).
- **FR-005**: System MUST store ordered `BookChapter` records per `SourceBook` with `chapter_number`, unique-per-book `slug`, bilingual titles (`title_en`, `title_hi`), `page_start`, `page_end`, `sort_order`, `summary`, and `metadata`.
- **FR-006**: System MUST store `TopicChunk` records linked to `SourceBook` and optional `BookChapter` with unique-per-book `slug`, `sort_order`, monotonically increasing `version` (starting at `1`, incrementing on every editorial update), bilingual titles (`title_en`, `title_hi`), `heading_path`, `page_start`, `page_end`, `language`, `body_markdown`, structured `blocks`, `metadata`, `search_aliases`, denormalized filter columns (`visibility`, `board_id`, `class_level_id`, `subject_id`, `difficulty`, `has_formulas`, `has_examples`), M2M `tags` and `taxonomy_nodes`, and workflow `status` (`draft`, `needs_review`, `verified`, `archived`).
- **FR-007**: System MUST define and validate a versioned **Content Import Contract (`v1.0`)** supporting three input formats: standalone Markdown (with optional `<!-- pNNNN -->` page anchors), JSON bundle, and `.zip` archive containing `manifest.json`, Markdown files, and optional figure/page image assets.
- **FR-008**: System MUST parse `<!-- pNNNN -->` page anchors to populate `BookPage` records (when present) and compute accurate `page_start` and `page_end` ranges for every `BookChapter` and `TopicChunk`.
- **FR-009**: System MUST deterministically split imported content into `BookChapter` and `TopicChunk` records using explicit manifest structure when provided, or Markdown heading hierarchy (`#`, `##`, `###`) combined with numbered and bilingual chapter/section patterns (e.g., `Chapter N`, `अध्याय N`, `1.1`, `Exercise 4.2`), while never splitting inside fenced code blocks, Markdown tables, or LaTeX display math blocks.
- **FR-010**: System MUST preserve LaTeX math (`$...$`, `$$...$$`), Markdown tables, and Unicode Indic scripts (Devanagari Hindi, Sanskrit) verbatim during import and splitting, and MUST compute structural signals (`has_formulas`, `has_examples`, `formula_count`, `diagram_count`, and structured `blocks` list).
- **FR-011**: System MUST ingest bundled figures and optional page images into `MediaAsset` using SHA-256 content addressing for deduplication, reject unsafe archive paths or unsupported media types, inherit the parent `SourceBook`'s visibility on newly created figure assets, and rewrite relative image links in `body_markdown` to canonical media asset references.
- **FR-012**: System MUST support idempotent re-import: re-importing an identical `source_checksum` for the same book produces zero duplicate chapters, chunks, pages, or media assets; re-importing a changed bundle updates unverified (`draft`/`needs_review`) chunks while protecting `verified` chunks by default unless an explicit force-overwrite option is requested.
- **FR-013**: System MUST automatically synchronize denormalized `TopicChunk` filter columns (`visibility`, `board_id`, `class_level_id`, `subject_id`) from the parent `SourceBook` and its linked `TaxonomyNode`s whenever chunks are imported or when the parent book's visibility or taxonomy changes.
- **FR-014**: System MUST provide a CLI import command (`import_book`) supporting `.zip` bundles, JSON bundles, and Markdown files with flags for book metadata/slug, synchronous execution, dry-run validation, and explicit force-overwrite.
- **FR-015**: System MUST expose authenticated Studio API endpoints (`/api/studio/...`) to trigger and inspect `ImportJob`s (executing imports asynchronously by default with `202 Accepted` and polling, plus an optional `sync=true` mode for small imports/testing) and perform CRUD operations on `SourceBook`, `BookChapter`, and `TopicChunk` (returning RFC 7807 `application/problem+json` errors and `Cache-Control: private, no-store`).
- **FR-016**: System MUST operate with zero OCR, Tesseract, or PDF-to-Markdown conversion runtime dependencies.

### Key Entities

- **SourceBook**: Represents a single imported textbook or reference book with bibliographic metadata, licensing, visibility (`internal_only` default), curriculum taxonomy links, and workflow status.
- **ImportJob**: Tracks a single execution of the structured content import pipeline for a `SourceBook`, including input format, SHA-256 source checksum, progress counters, warnings, errors, and lifecycle timestamps.
- **BookPage**: Optional page-level provenance record linking a book's page number (`<!-- pNNNN -->`) to its markdown text and optional reference page image.
- **BookChapter**: Ordered structural chapter within a `SourceBook` with bilingual titles, page range, and summary metadata.
- **TopicChunk**: Core searchable and curatable content unit within a `SourceBook`/`BookChapter`, holding clean Markdown + LaTeX, structured block representation, page citations, version counter, workflow status, and denormalized primary filter fields.
- **MediaAsset** *(existing from Slice 001)*: Content-addressed (SHA-256) immutable media store reused for deduplicated book figures, diagrams, and optional reference page images.
- **TaxonomyNode & Tag** *(existing from Slice 001)*: Hierarchical curriculum nodes and cross-cutting labels linked to `SourceBook` and `TopicChunk`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An operator can import a structured English textbook bundle and a structured Hindi (Devanagari) textbook bundle end-to-end via CLI or Studio endpoint, with 100% of chapters, topic chunks, page citations, LaTeX formulas, Markdown tables, and Devanagari text preserved accurately.
- **SC-002**: Re-importing the exact same bundle for an existing book creates 0 duplicate `SourceBook`, `BookChapter`, `TopicChunk`, `BookPage`, or `MediaAsset` records and completes cleanly.
- **SC-003**: Duplicate figures across chapters or across books result in exactly 1 stored `MediaAsset` per unique SHA-256 checksum, with 100% of Markdown image links rewritten to canonical media references.
- **SC-004**: 100% of attempts to mark a `copyrighted_internal` book as `public_open`, or to access Studio endpoints without staff authentication, are rejected with structured error responses.
- **SC-005**: Importing a typical 10-chapter textbook bundle (50–100 topic chunks and 20 figures) completes deterministic parsing, media deduplication, and database persistence in under 5 seconds on standard local hardware.
- **SC-006**: Automated unit and end-to-end test suite covering the Content Import Contract, deterministic splitter, figure deduplication, idempotent re-import, visibility guardrails, and English + Hindi E2E gate passes with 100% pass rate and zero OCR runtime dependencies.

## Assumptions

- **External Conversion Boundary**: All raw PDF OCR and document-to-Markdown conversion is performed outside `moc-study-db` by a separate tool that outputs bundles conforming to the `v1.0` Content Import Contract.
- **Foundation Reuse**: `TaxonomyNode`, `Tag`, `MediaAsset`, and the Super Admin user from Slice 001 are already available and reused directly.
- **Studio Authentication Interim**: Full Scoped RBAC (`Role`, `UserScopeAssignment`, `AuditLog`) is scheduled for Slice 004; in Slice 002, Studio endpoints authenticate active staff/superuser accounts via session cookie or HTTP Basic auth behind a single reusable auth guard designed to be extended by Slice 004 RBAC without breaking routes.
- **Search Indexing Deferred to Slice 003**: `TopicChunk` includes the schema columns/indexes needed for V1 content storage and denormalized filtering, while `tsvector` FTS indexing, `pgvector` embeddings, automated metadata enrichment, and public `/api/v1/` search endpoints are implemented in Slice 003.
- **Revision History Table**: `TopicChunk.version` increments monotonically on every editorial update in Slice 002; full `Revision` diff/rollback snapshots across V1/V2 land in Slice 004/005 as planned in the roadmap.
