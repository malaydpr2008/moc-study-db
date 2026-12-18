# Phase 0 Research: V1 Structured Content Models & Ingestion Pipeline

**Feature**: `002-v1-content-ingestion`  
**Date**: 2026-12-18

## Decision 1: Django App Organization for V1 Source Library
- **Decision**: Create a dedicated Django app `library` (`apps/api/library/`) owning `SourceBook`, `ImportJob`, `BookPage`, `BookChapter`, and `TopicChunk`, along with `library/ingestion/` (contract validator, deterministic splitter, media ingestion, pipeline orchestrator), `library/tasks.py`, `library/api.py`, `library/schemas.py`, `library/admin.py`, and `library/management/commands/import_book.py`.
- **Rationale**: Keeps Slice 001's `taxonomy`, `media_assets`, `accounts`, and `core` apps cleanly decoupled while grouping all V1 Source Library models and ingestion logic in one cohesive bounded context. Slice 003 search and Slice 005 V2 courses (`courses` app) can depend on `library` cleanly without circular imports.
- **Alternatives considered**: Putting V1 models inside `core` (too monolithic) or splitting `books` and `ingestion` into two separate Django apps (unnecessary cross-app coupling for tightly linked `SourceBook`/`ImportJob`/`TopicChunk` models).

## Decision 2: Versioned Content Import Contract (`v1.0`)
- **Decision**: Define a strict Pydantic-validated **Content Import Contract `v1.0`** supporting three formats:
  1. `zip_bundle`: `.zip` archive containing root `manifest.json` (`contract_version: "1.0"`), Markdown file(s), and optional `assets/` figures or page images.
  2. `json_bundle`: Single UTF-8 JSON document (`contract_version: "1.0"`) containing `book` metadata, `chapters[]` (or raw `markdown`), and optional inline base64 or relative asset descriptors.
  3. `markdown`: Standalone UTF-8 Markdown file with optional YAML-like/JSON frontmatter or CLI/API-supplied metadata and optional `<!-- pNNNN -->` page anchors.
- **Rationale**: External conversion tools (OCR/PDF-to-Markdown pipelines running outside `moc-study-db`) can emit any of these three clean formats without coupling to Django internals. Pydantic (already installed via `django-ninja`) validates the contract deterministically with clear field-level errors.
- **Alternatives considered**: Custom ad-hoc JSON without `contract_version` (breaks backward compatibility as external extractors evolve); XML/EPUB parsing (unnecessary complexity when external tools already output Markdown + JSON).

## Decision 3: Deterministic Markdown + LaTeX + Indic Splitter
- **Decision**: Implement a pure-Python state-machine Markdown parser/splitter (`library/ingestion/splitter.py`) with zero external OCR/NLP dependencies:
  - Tracks fenced code blocks (` ``` ` / `~~~`), display math blocks (`$$ ... $$`), and Markdown table blocks so lines inside them are NEVER treated as headings or split mid-block.
  - Recognizes `<!-- pNNNN -->` (case-insensitive, 1–6 digits, e.g. `<!-- p0001 -->` or `<!-- p12 -->`) page anchors anywhere in the document to build optional `BookPage` records and compute `page_start`/`page_end` for every `BookChapter` and `TopicChunk`.
  - Uses explicit `manifest.json` chapter files/boundaries when provided; otherwise detects chapters from `# ` headings or bilingual chapter patterns (`Chapter N`, `Unit N`, `अध्याय N`, `पाठ N`, `इकाई N`) and splits topics on `##`/`###` headings and numbered section patterns (`1.1`, `4.3`, `Exercise 4.2`, `अभ्यास 4.2`, `उदाहरण`).
  - Generates deterministic Unicode-safe ASCII/transliterated-fallback unique slugs per book (e.g., `chapter-1`, `topic-1`, with `-2`, `-3` deduplication suffixes) so Hindi-only headings never produce empty slugs.
  - Computes structural signals (`has_formulas`, `has_examples`, `formula_count`, `diagram_count`, and structured `blocks[]` array classifying `paragraph`, `heading`, `formula`, `table`, `figure`, `code`, `example`) during import and on every chunk edit.
- **Rationale**: Guarantees 100% deterministic, fast (<5s for 10 chapters), reproducible splits across English, Hindi (Devanagari), and Sanskrit without mangling LaTeX or Indic Unicode.
- **Alternatives considered**: Generic Markdown AST libraries that strip HTML comments (`<!-- pNNNN -->`) or mangle LaTeX `$$` blocks; LLM-based chunking (non-deterministic, slow, violates offline/CPU-friendly ingestion).

## Decision 4: SHA-256 Figure Deduplication & Safe Archive Handling
- **Decision**: Store uploaded/bundled media in `settings.MEDIA_ROOT` under a content-addressed sharded relative path `assets/<kind>/<sha256[:2]>/<sha256><ext>` via `MediaAsset.objects.get_or_create(sha256=...)`.
  - Validate `.zip` entries strictly before reading: reject `..` traversal, absolute paths, symlinks, zip bombs (max uncompressed total size configurable, default 250 MB; max single asset 25 MB), and unsupported MIME types (allowlist: `image/png`, `image/jpeg`, `image/webp`, `image/svg+xml`, `application/pdf`).
  - Use Python stdlib `zipfile`, `hashlib`, `mimetypes`, plus lightweight image header inspection (PNG/JPEG/WebP dimension parsing without requiring heavy native libraries, or optional `Pillow` if installed) to populate `width`, `height`, `size_bytes`, and `mime_type`.
  - Rewrite relative Markdown image links (`![alt](assets/fig1.png)` or `![alt](./figures/fig1.png)`) to canonical media URLs (`f"{settings.MEDIA_URL.rstrip('/')}/{media_asset.storage_path}"`) and record canonical asset IDs in `TopicChunk.blocks`.
- **Rationale**: Reuses Slice 001's `MediaAsset` unique `sha256` constraint and `validate_relative_storage_path`, prevents directory traversal/zip bombs, and avoids adding heavy native C/OCR dependencies.
- **Alternatives considered**: Storing files by original filename (causes collisions and duplicates across books); adding PyMuPDF/Tesseract (strictly prohibited by Constitution v2.0.0 Principle IV).

## Decision 5: Idempotent Re-Import & Verified Chunk Protection
- **Decision**:
  - Compute SHA-256 `source_checksum` over the raw input bytes (`.zip` / `.json` / `.md`).
  - If the target `SourceBook` already has a `completed` `ImportJob` with the exact same `source_checksum` and `force=False`, short-circuit cleanly: create a `completed` `ImportJob` recording `warnings_count=0` and an idempotent note in `metadata`/response without mutating chapters, chunks, pages, or media.
  - If `source_checksum` differs (updated bundle) and `force=False`: upsert `BookChapter`s by slug, refresh `draft`/`needs_review` `TopicChunk`s, and **skip/preserve** any `TopicChunk` with `status == "verified"` while incrementing `ImportJob.warnings_count` and appending a clear warning entry to `ImportJob.error_log`.
  - If `force=True`: overwrite even `verified` chunks (incrementing their `version` and resetting status to `needs_review` so human re-verification is triggered, while NEVER touching any V2 tables).
- **Rationale**: Protects editorial verification work by default while giving operators an explicit override path when upstream conversion fixes require re-ingesting verified content.
- **Alternatives considered**: Always wiping and recreating all chunks (destroys editorial work and breaks V2 provenance links); refusing all re-imports on existing books (blocks iterative bundle updates).

## Decision 6: Studio Auth Guard & Async/Sync Import Execution
- **Decision**:
  - Create `apps/api/core/auth.py` providing `StudioStaffAuth` (Django Ninja auth classes combining `SessionAuth` and `HttpBasicAuth` checking `user.is_active and (user.is_staff or user.is_superuser)`), applied to all `/api/studio/*` routers. Slice 004 will extend this single guard with `Role`/`UserScopeAssignment` checks without changing endpoint signatures.
  - On `POST /api/studio/imports`, stage the uploaded file under `settings.MEDIA_ROOT / "imports" / f"{job.id}"`, create `ImportJob(status="queued")`, and dispatch `run_import_job.delay(str(job.id), ...)` on Celery `default` queue returning `202 Accepted`. When query/form flag `sync=true` is passed (or when invoked via `manage.py import_book`), execute `execute_import_job(job, ...)` synchronously in-process and return `201 Created` (API) or exit code `0`/`1` (CLI).
- **Rationale**: Matches user clarification answers (both Option A), fits Slice 001's `EdgeCachingMiddleware` (`private, no-store` on `/api/studio/*`), and ensures fast, deterministic pytest execution without requiring a live Celery worker for every unit test while still testing the Celery task directly.
- **Alternatives considered**: Always async (harder for small CLI/test workflows); always sync (risks HTTP timeouts on large textbook bundles).

## Decision 7: Denormalized Search-Ready Columns & Indexes on `TopicChunk`
- **Decision**: Include all `TopicChunk` columns from `docs/02-domain-model.md` in Slice 002 (`visibility`, `board_id`, `class_level_id`, `subject_id`, `difficulty`, `has_formulas`, `has_examples`, `search_aliases`, `search_vector` (`SearchVectorField(null=True, blank=True)`), `embedding` (`VectorField(dimensions=384, null=True, blank=True)`)) plus composite B-tree index `(visibility, status, language, subject_id, class_level_id)` and GIN index on `metadata`.
  - Automatically sync `visibility`, `board_id`, `class_level_id`, `subject_id` from `SourceBook` + its `taxonomy_nodes` (matching `TaxonomyNode.Kind.BOARD`, `CLASS_LEVEL`, `SUBJECT`) during import and whenever `SourceBook` visibility or taxonomy changes.
- **Rationale**: Prevents costly breaking migrations in Slice 003; Slice 003 can focus purely on populating `search_vector`/`embedding`, HNSW/trigram indexes, metadata enrichment, and `/api/v1/search`.
- **Alternatives considered**: Deferring `search_vector`/`embedding` columns to Slice 003 (requires extra `ALTER TABLE` migration later).
