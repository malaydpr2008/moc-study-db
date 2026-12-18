# Studio RBAC, Audit Log & V1 Verification API Contract

**Feature**: `004-scoped-rbac-verification-studio`  
**Base Path**: `/api/studio`  
**Headers**: All `/api/studio/*` responses emit `Cache-Control: private, no-store`.  
**Error Format**: RFC 7807 `application/problem+json` (`type`, `title`, `status`, `detail`).

---

## 1. Studio Authentication & Session Endpoints

### `POST /api/studio/auth/login` (Public — no prior auth required)
- **Request JSON**: `{ "identifier": "<email-or-username>", "password": "<password>" }`
- **Response `200`**: Sets Django session cookie + `csrftoken` cookie and returns `StudioMeOut`:
  ```json
  {
    "id": "uuid",
    "username": "operator1",
    "email": "operator1@example.com",
    "first_name": "Asha",
    "last_name": "Verma",
    "is_active": true,
    "is_superuser": false,
    "is_super_admin": false,
    "capabilities": ["v1.read", "v1.import", "v1.edit", "v1.split_merge", "v1.enrich", "v1.verify", "v1.rollback"],
    "assignments": [
      {
        "id": "uuid",
        "role_slug": "ingestion_operator",
        "role_name": "Ingestion Operator",
        "taxonomy_node_id": "uuid",
        "taxonomy_node_code": "cbse-10-sci",
        "taxonomy_node_name": "Science",
        "course_id": null,
        "can_self_publish": false,
        "expires_at": null,
        "is_active": true
      }
    ]
  }
  ```
- **Errors**: `401` invalid credentials; `403` inactive account.

### `POST /api/studio/auth/logout` (Authenticated)
- Flushes Django session and returns `200 { "ok": true }`.

### `GET /api/studio/auth/me` (Authenticated — allowed even with 0 scopes)
- Ensures `csrftoken` cookie is set and returns `200 StudioMeOut` with live-evaluated active assignments and capabilities.

---

## 2. Super Admin RBAC & Audit Log Endpoints (Super Admin ONLY — `403` for all other roles)

### `GET /api/studio/admin/roles`
- Returns the 4 canonical `Role` objects (`super_admin`, `ingestion_operator`, `subject_expert`, `reviewer`) with their capability lists.

### `GET /api/studio/admin/users`
- Query params: `q` (search email/username/name), `is_active` (bool), `role` (slug), `limit` (default 50), `offset` (default 0).
- Returns paginated list of staff users with their active & historical `UserScopeAssignment`s.

### `POST /api/studio/admin/users`
- **Request JSON**: `{ "username": "...", "email": "...", "password": "...", "first_name": "", "last_name": "", "is_active": true }`
- Creates a staff user (`is_staff=True`, `is_superuser=False`) with **zero scope assignments** (least privilege by default).
- Writes `user.created` to `AuditLog`. Returns `201 StudioUserOut`.

### `PATCH /api/studio/admin/users/{user_id}`
- **Request JSON**: `{ "first_name"?: "...", "last_name"?: "...", "is_active"?: bool, "password"?: "..." }`
- Blocks deactivating the last active Super Admin (`422`).
- When `is_active` transitions to `False`, immediately invalidates access on the next request and writes `user.status_changed` to `AuditLog`.

### `POST /api/studio/admin/users/{user_id}/assignments`
- **Request JSON**: `{ "role_slug": "ingestion_operator", "taxonomy_node_id"?: "uuid|null", "course_id"?: "uuid|null", "can_self_publish"?: false, "expires_at"?: "ISO8601|null", "notes"?: "" }`
- Validates that `taxonomy_node_id` and `course_id` are not both set (`422`).
- Writes `rbac.scope.granted` to `AuditLog`. Returns `201 ScopeAssignmentOut`.

### `POST /api/studio/admin/assignments/{assignment_id}/revoke`
- **Request JSON**: `{ "reason"?: "..." }`
- Blocks revoking the last active Super Admin assignment if the user is the sole active Super Admin (`422`).
- Sets `revoked_at = now()`, `revoked_by = actor`. Effective immediately on the user's next request.
- Writes `rbac.scope.revoked` to `AuditLog`. Returns `200 ScopeAssignmentOut`.

### `GET /api/studio/admin/audit-logs`
- Read-only append-only log viewer. No `POST`/`PATCH`/`DELETE` routes exist.
- Query params: `actor_id`, `action`, `target_type`, `target_id`, `date_from`, `date_to`, `limit` (default 50, max 200), `offset` (default 0).
- Returns `{ "items": [AuditLogOut], "total": int, "limit": int, "offset": int }` ordered by `-created_at`.

---

## 3. Scoped V1 Verification & Editorial Endpoints

All existing `/api/studio/books*`, `/api/studio/chapters*`, `/api/studio/chunks*`, `/api/studio/imports*`, and `/api/studio/search` endpoints are wrapped with Scoped RBAC enforcement:
- List/search endpoints automatically filter to books within the user's authorized scopes (or `public_open` + scoped books for `subject_expert`).
- Mutating endpoints require `ingestion_operator` or `super_admin` covering the target book's taxonomy scope (with `super_admin` required for visibility changes and archiving/deleting).
- `POST /api/studio/imports` defaults `visibility` to `internal_only`; non-Super-Admin attempts to pass `visibility=public_open` return `403`.

### New Endpoints Added in Slice 004:

1. **`POST /api/studio/books/{book_id}/verify`** (`ingestion_operator` in scope or `super_admin`)
   - Request: `{ "status"?: "verified" | "in_review", "reason"?: "..." }`
   - Updates `SourceBook.status`, sets `verified_by`, bumps search cache generation, writes `book.verified` to `AuditLog`.

2. **`POST /api/studio/books/{book_id}/visibility`** (`super_admin` ONLY)
   - Request: `{ "visibility": "public_open" | "internal_only", "confirm_copyright_override"?: false, "reason"?: "..." }`
   - Rejects `copyrighted_internal -> public_open` unless `confirm_copyright_override=True` (`422`).
   - Updates `SourceBook.visibility`, syncs all `TopicChunk.visibility`, bumps search cache generation, writes `book.visibility_changed` to `AuditLog`.

3. **`GET /api/studio/books/{book_id}/pages`** (`v1.read` in scope)
   - Query params: `page_start` (int, optional), `page_end` (int, optional).
   - Returns ordered `BookPageOut` records (`page_number`, `page_image_id`, `page_image_url`, `is_verified`).

4. **`GET /api/studio/media/{asset_id}/file`** (`v1.read` in scope of owning book, or `public_open` asset)
   - Streams the media file (`FileResponse` with `Content-Type` and `Cache-Control: private, no-store`) for reference page images and figures inside the Verification Studio without leaking `internal_only` assets publicly.

5. **`PATCH /api/studio/chunks/{chunk_id}`** (Extended with optimistic concurrency & Revision)
   - Accepts optional `expected_version: int` and `reason: str`.
   - Returns `409 Conflict` if `expected_version` does not match `chunk.version`.
   - Increments `version`, records append-only `Revision`, updates search index.

6. **`POST /api/studio/chunks/{chunk_id}/flag`** (`reviewer`, `ingestion_operator`, or `super_admin` in scope)
   - Request: `{ "reason": "..." }` (required, non-empty).
   - Sets `chunk.status = "needs_review"`, increments `version`, writes `Revision` + `chunk.flagged` in `AuditLog`.

7. **`POST /api/studio/chunks/{chunk_id}/split`** (`ingestion_operator` in scope or `super_admin`)
   - Request:
     ```json
     {
       "expected_version": 2,
       "left_body_markdown": "...",
       "right_body_markdown": "...",
       "left_title_en": "4.3 Part A",
       "left_title_hi": "",
       "right_title_en": "4.3 Part B",
       "right_title_hi": "",
       "reason": "Split worked examples into separate topic"
     }
     ```
   - Validates non-empty left & right bodies (`422`) and `expected_version` (`409`).
   - Atomically updates left chunk, inserts right chunk at `sort_order + 1`, shifts subsequent chunks in chapter, records `Revision` on both, writes `chunk.split` to `AuditLog`, returns `200 { "left_chunk": TopicChunkOut, "right_chunk": TopicChunkOut }`.

8. **`POST /api/studio/chunks/{chunk_id}/merge`** (`ingestion_operator` in scope or `super_admin`)
   - Request: `{ "source_chunk_id": "uuid", "expected_version": 2, "merged_title_en"?: "...", "merged_title_hi"?: "...", "reason"?: "..." }`
   - Validates `source_chunk_id` is the immediately next active (`status != archived`) sibling chunk in the same chapter (`422`) and `expected_version` matches (`409`).
   - Atomically appends body, merges page range (`min(page_start)`..`max(page_end)`), unions tags/aliases/metadata, soft-archives `source_chunk` (`status = archived`), re-sequences active sort orders, records `Revision` on both chunks, writes `chunk.merged` to `AuditLog`, returns `200 { "merged_chunk": TopicChunkOut, "archived_chunk_id": "uuid" }`.

9. **`GET /api/studio/chunks/{chunk_id}/revisions`** (`v1.read` in scope)
   - Returns ordered `RevisionOut` list (`version` descending) with `edited_by`, `reason`, `diff`, `snapshot`, `created_at`.

10. **`POST /api/studio/chunks/{chunk_id}/revisions/{revision_id}/rollback`** (`ingestion_operator` in scope or `super_admin`)
    - Request: `{ "expected_version"?: int, "reason"?: "..." }`
    - Restores snapshot fields into `chunk` as a **new incremented version** (`chunk.version + 1`), records a new `Revision` (`reason="Rolled back to vN..."`), writes `chunk.rolled_back` to `AuditLog`, re-indexes chunk, returns `200 TopicChunkOut`.

---

## 4. Next.js Studio UI Routes (`apps/web/src/app/studio/*`)

- `/studio/login` — Staff Sign-In page (email/username + password, error feedback, redirect to `/studio`).
- `/studio` — Studio Dashboard & Scoped Book Library (search, status/visibility filters, topic verification progress bar, quick link to Import and Admin).
- `/studio/import` — Visual Structured Book Importer (drag-and-drop / file picker for `.md`, `.json`, `.zip`, taxonomy tree selector, license selector, progress & warning viewer, "Open in Verification Workspace" CTA).
- `/studio/books/[bookId]` — **V1 Verification Workspace**:
  - Left rail: Chapter accordion + ordered active Topic Chunks with status badges (`draft`, `needs_review`, `verified`) & status filter.
  - Center pane: Bilingual Title/Body Markdown editor + side-by-side **Live KaTeX & Devanagari Preview** + toolbar (`Save`, `Mark Verified`, `Flag Needs Review`, `Split Chunk`, `Merge Next`, `Revisions`, `Reference Pages`, `Metadata`).
  - Optional collapsible right/side drawer: Reference Page Image Viewer (with page prev/next & zoom), Metadata Editor (with 1-click Auto-Enrich), Visual Chunk Splitter modal, Revision History & 1-Click Rollback drawer.
  - Book header bar: Book status ("Mark Book Verified"), Super-Admin-only visibility toggle (`internal_only` ↔ `public_open` with copyright override confirmation).
- `/studio/admin/users` — Super Admin Users & Scoped Roles Management (create staff, toggle active, assign role + taxonomy scope + optional expiry + `can_self_publish`, 1-click instant revoke).
- `/studio/admin/audit` — Super Admin Append-Only Audit Log viewer (filter by actor, action, target type, date range; read-only table + JSON metadata inspector).
