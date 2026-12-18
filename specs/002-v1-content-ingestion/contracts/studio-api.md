# Studio API Contract (`/api/studio/*`)

**Feature**: `002-v1-content-ingestion`  
**Base Path**: `/api/studio`  
**Authentication**: `StudioStaffAuth` — Django Session cookie OR HTTP Basic auth for active `is_staff`/`is_superuser` accounts (`401`/`403` RFC 7807 `application/problem+json` otherwise).  
**Caching**: `Cache-Control: private, no-store` on every `/api/studio/*` response (enforced by `EdgeCachingMiddleware`).  
**Errors**: RFC 7807 `application/problem+json` (`type`, `title`, `status`, `detail`, `instance`, optional `errors[]`).

---

## 1. Structured Content Imports

### `POST /api/studio/imports`
Upload a `.zip` bundle, JSON bundle, or standalone Markdown file to import into V1.

- **Request**: `multipart/form-data`
  - `file` (required upload): `.zip`, `.json`, or `.md` file
  - `source_format` (optional form field): `zip_bundle` | `json_bundle` | `markdown` (inferred from file extension if omitted)
  - `book_slug` (optional form field): target book slug override (required for standalone `markdown` if not in frontmatter)
  - `book_title` (optional form field): required for standalone `markdown` when creating a new book
  - `primary_lang` (optional, default `"eng"`)
  - `license` (optional, default `"copyrighted_internal"`)
  - `visibility` (optional, default `"internal_only"`)
  - `taxonomy_codes` (optional comma-separated string)
  - `force` (optional bool, default `false`): overwrite `verified` chunks if `true`
  - `sync` (optional bool, default `false`): when `false`, enqueues Celery `default` task and returns `202 Accepted`; when `true`, executes synchronously and returns `201 Created`
- **Responses**:
  - `202 Accepted` (default async): `ImportJobOut` (`status = "queued"`)
  - `201 Created` (when `sync=true` and completed): `ImportJobOut` (`status = "completed"`)
  - `422 Unprocessable Entity`: invalid contract version, copyright/visibility violation, or malformed upload

### `GET /api/studio/imports`
List import jobs with optional filters `?book_id=<uuid>&status=<status>`.
- **Response**: `200 OK` → `list[ImportJobOut]`

### `GET /api/studio/imports/{job_id}`
Inspect a single `ImportJob` (`source_format`, `status`, `progress_items`, `total_items`, `warnings_count`, `source_checksum`, `error_log`, `started_at`, `finished_at`).
- **Response**: `200 OK` → `ImportJobOut` | `404 Not Found`

---

## 2. Source Books CRUD

### `GET /api/studio/books`
List `SourceBook`s with optional filters `?status=...&visibility=...&primary_lang=...&taxonomy_code=...`.
- **Response**: `200 OK` → `list[SourceBookOut]`

### `POST /api/studio/books`
Create a `SourceBook` (`visibility` defaults to `internal_only`; rejects `copyrighted_internal` + `public_open` with `422`).
- **Response**: `201 Created` → `SourceBookOut`

### `GET /api/studio/books/{book_id}`
Retrieve `SourceBook` details including chapter count, chunk count, and latest `ImportJob` summary.
- **Response**: `200 OK` → `SourceBookDetailOut` | `404 Not Found`

### `PATCH /api/studio/books/{book_id}`
Update `SourceBook` metadata, `license`, `visibility`, `status`, or `taxonomy_codes`.
- Enforces copyright/visibility guardrail (`422` on violation).
- Automatically propagates updated `visibility`, `board_id`, `class_level_id`, `subject_id` to all child `TopicChunk`s.
- **Response**: `200 OK` → `SourceBookOut`

### `DELETE /api/studio/books/{book_id}`
Soft-archive a `SourceBook` (`status = "archived"`, `visibility = "internal_only"`, propagated to child chunks).
- **Response**: `200 OK` → `SourceBookOut`

---

## 3. Book Chapters CRUD

### `GET /api/studio/books/{book_id}/chapters`
List ordered `BookChapter`s for a book (`sort_order`, `chapter_number`).
- **Response**: `200 OK` → `list[BookChapterOut]`

### `POST /api/studio/books/{book_id}/chapters`
Create a `BookChapter` under a book.
- **Response**: `201 Created` → `BookChapterOut`

### `PATCH /api/studio/chapters/{chapter_id}`
Update `BookChapter` fields (`chapter_number`, `title_en`, `title_hi`, `page_start`, `page_end`, `sort_order`, `summary`, `metadata`).
- **Response**: `200 OK` → `BookChapterOut`

### `DELETE /api/studio/chapters/{chapter_id}`
Delete a `BookChapter` (child `TopicChunk.chapter` becomes `NULL` via `SET_NULL`).
- **Response**: `204 No Content`

---

## 4. Topic Chunks CRUD

### `GET /api/studio/books/{book_id}/chunks`
List ordered `TopicChunk`s for a book, filterable by `?chapter_id=<uuid>&status=<status>&language=<lang>`.
- **Response**: `200 OK` → `list[TopicChunkOut]`

### `POST /api/studio/books/{book_id}/chunks`
Create a `TopicChunk` (`version = 1`, inherits denormalized book/taxonomy filter columns, computes `has_formulas`, `has_examples`, and `blocks`).
- **Response**: `201 Created` → `TopicChunkOut`

### `GET /api/studio/chunks/{chunk_id}`
Retrieve full `TopicChunk` (including `body_markdown`, `blocks`, `metadata`, `heading_path`, `version`, `status`).
- **Response**: `200 OK` → `TopicChunkOut`

### `PATCH /api/studio/chunks/{chunk_id}`
Update a `TopicChunk`.
- Increments `TopicChunk.version` monotonically (`version += 1`) on every update.
- Recomputes `has_formulas`, `has_examples`, `blocks`, and `metadata` counts when `body_markdown` changes.
- **Response**: `200 OK` → `TopicChunkOut`

### `DELETE /api/studio/chunks/{chunk_id}`
Soft-archive a `TopicChunk` (`status = "archived"`).
- **Response**: `200 OK` → `TopicChunkOut`
