# Tasks: Scoped RBAC, Audit Log & V1 Verification Studio UI

**Input**: Design documents from `/specs/004-scoped-rbac-verification-studio/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/studio-rbac-and-verification-api.md`, `quickstart.md`

**Organization**: Tasks are grouped by phase and user story (`US1`–`US5`) so each story can be implemented, tested, and verified independently.

---

## Phase 1: Setup (Shared Frontend & Backend Dependencies)

**Purpose**: Configure Next.js same-origin API proxy, Studio UI dependencies, and shared TypeScript types.

- [ ] T001 Configure same-origin rewrites for `/api/:path*` and `/study-media/:path*` to `process.env.INTERNAL_API_URL || "http://api:8000"` in `apps/web/next.config.ts`
- [ ] T002 Add Studio UI dependencies (`tailwindcss`, `@tailwindcss/postcss`, `react-markdown`, `remark-gfm`, `remark-math`, `rehype-katex`, `katex`, `lucide-react`) in `apps/web/package.json` and configure global CSS (`apps/web/src/app/globals.css`, `apps/web/postcss.config.mjs`) with KaTeX stylesheet and Devanagari-safe typography
- [ ] T003 [P] Create typed Studio API interfaces (`StudioMeOut`, `RoleOut`, `ScopeAssignmentOut`, `StudioUserOut`, `AuditLogOut`, `SourceBookOut`, `BookChapterOut`, `TopicChunkOut`, `BookPageOut`, `RevisionOut`, `ImportJobOut`, `ProblemDetail`) in `apps/web/src/lib/types.ts`
- [ ] T004 [P] Implement cookie + `X-CSRFToken` Studio fetch client with RFC 7807 `ProblemDetail` error parsing in `apps/web/src/lib/api.ts`

---

## Phase 2: Foundational (Blocking Prerequisites — Models, Migrations, RBAC Engine, Audit & Revision Helpers)

**Purpose**: Core governance, audit, and revision infrastructure required before any user story endpoints or UI can run.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [ ] T005 Implement `Role` (`slug` max_length=64 unique choices `super_admin`/`ingestion_operator`/`subject_expert`/`reviewer`, `name` max_length=128, `capabilities` JSONField, `is_system=True`), `UserScopeAssignment` (`user`, `role` PROTECT, nullable `taxonomy_node`, nullable `course_id` UUIDField, `CheckConstraint` preventing both `taxonomy_node` and `course_id` being non-null, `can_self_publish` default=False, nullable `expires_at`, `granted_by`, `revoked_at`, `revoked_by`, `notes` max_length=255), and append-only `AuditLog` (`actor`, `actor_email` max_length=254, `action` max_length=96 db_index, `target_type` max_length=64 db_index, `target_id` nullable UUIDField, `metadata` JSONField, `ip_address` GenericIPAddressField, `created_at` db_index; `save()` raises `ValueError` on update and `delete()` raises `ValueError`) in `apps/api/accounts/models.py`
- [ ] T006 [P] Implement append-only cross-layer `Revision` model (`entity_type` max_length=48 choices `topic_chunk`/`study_unit`/`study_block`, `entity_id` UUIDField db_index, `version` PositiveIntegerField, `diff` JSONField, `snapshot` JSONField, `edited_by` SET_NULL, `reason` max_length=255, `created_at`; `UniqueConstraint(fields=["entity_type", "entity_id", "version"], name="uniq_revision_entity_version")`; `save()` rejects updates and `delete()` raises `ValueError`) in `apps/api/core/models.py`
- [ ] T007 Generate and apply Django migrations `apps/api/accounts/migrations/0002_rbac_auditlog.py` (including data migration seeding the 4 canonical `Role` rows idempotently) and `apps/api/core/migrations/0001_initial.py`
- [ ] T008 Update `apps/api/accounts/management/commands/seed_superadmin.py` to idempotently ensure the seeded Super Admin also holds an active global `super_admin` `UserScopeAssignment`, and register `Role`, `UserScopeAssignment`, and read-only `AuditLog` in `apps/api/accounts/admin.py`
- [ ] T009 [P] Implement append-only audit helper `record_audit_log(actor, action, target_type, target_id, metadata, request)` with safe client IP extraction in `apps/api/accounts/audit.py`
- [ ] T010 [P] Implement `TopicChunk` snapshot serializer, field-level diff calculator, `record_topic_chunk_revision(...)`, and `rollback_topic_chunk(...)` in `apps/api/core/revisions.py`
- [ ] T011 Implement centralized Scoped RBAC evaluator in `apps/api/accounts/rbac.py` supporting union of active non-expired non-revoked `UserScopeAssignment`s (`revoked_at__isnull=True` and `expires_at` null or future), implicit global `super_admin` for `is_superuser=True`, recursive descendant `TaxonomyNode` resolution, `can_self_publish` check, `require_super_admin(user)`, `require_book_capability(user, book, capability)`, `require_taxonomy_capability(user, taxonomy_node_ids, capability)`, and `filter_books_queryset_for_user(user, qs)`
- [ ] T012 Update `apps/api/core/auth.py` so `StudioSessionAuth` and `StudioBasicAuth` authenticate active accounts cleanly and enforce `Cache-Control: private, no-store` on `/api/studio/*`

**Checkpoint**: Foundation ready — `Role`, `UserScopeAssignment`, `AuditLog`, `Revision`, RBAC evaluator, and Studio auth seam are operational.

---

## Phase 3: User Story 1 — Owner-Controlled Scoped RBAC & Instant Revocation (Priority: P1) 🎯 MVP

**Goal**: Enforce least-privilege scoped RBAC across all Studio endpoints, provide browser session auth (`/api/studio/auth/*`), and prove instant revocation and zero-scope denial.

**Independent Test**: Create a staff user with 0 scopes (denied everywhere), grant `ingestion_operator` on `Class 10 -> Physics` (allowed on Physics, denied on Mathematics), verify `expires_at` expiry and instant revocation on the very next request, and verify `subject_expert` read-only + `can_self_publish=False` and `reviewer` flag-only rules.

- [ ] T013 [P] [US1] Define Studio Auth and RBAC Admin Pydantic/Ninja schemas (`LoginIn`, `StudioMeOut`, `RoleOut`, `ScopeAssignmentIn`, `ScopeAssignmentOut`, `RevokeAssignmentIn`, `StudioUserCreateIn`, `StudioUserPatchIn`, `StudioUserOut`, `StudioUserListOut`, `AuditLogOut`, `AuditLogListOut`) in `apps/api/accounts/schemas.py`
- [ ] T014 [US1] Implement Studio session auth endpoints (`POST /api/studio/auth/login`, `POST /api/studio/auth/logout`, `GET /api/studio/auth/me` with `ensure_csrf_cookie` and live-evaluated roles/scopes) in `apps/api/accounts/api.py` and mount on `/api/studio` in `apps/api/core/api.py`
- [ ] T015 [US1] Enforce Scoped RBAC (`require_book_capability`, `require_taxonomy_capability`, `filter_books_queryset_for_user`, Super-Admin-only visibility/delete/archive, default `visibility=internal_only` on import) across all existing Studio routes in `apps/api/library/api.py`
- [ ] T016 [US1] Update existing Slice 002–003 staff test fixtures in `apps/api/tests/test_studio_library_api.py` and `apps/api/tests/test_studio_search_and_enrichment.py` so staff fixtures carry explicit `UserScopeAssignment`s (or `is_superuser=True`) under least-privilege RBAC
- [ ] T017 [P] [US1] Add automated pytest suite covering least privilege (0 scopes denied), hierarchical `TaxonomyNode` scope inheritance, union of overlapping assignments, `expires_at` expiration, instant revocation on next request, `can_self_publish` separation of duties, `subject_expert` read-only + `public_open` access, `reviewer` read + flag-only, and `AuditLog` immutability in `apps/api/tests/test_rbac_and_audit.py`

**Checkpoint**: User Story 1 is complete and independently verified via `pytest`.

---

## Phase 4: User Story 2 — Non-Technical V1 Book Import & Verification Workspace (Priority: P1)

**Goal**: Provide the backend book-verify/visibility/reference-page endpoints and the Next.js Studio UI (`/studio/login`, `/studio`, `/studio/import`, `/studio/books/[bookId]`) with live KaTeX + Devanagari preview and optional reference page image viewer.

**Independent Test**: Sign in as an Ingestion Operator in the browser, upload a bilingual book bundle via `/studio/import`, open `/studio/books/[bookId]`, edit a topic with LaTeX math and Devanagari script while verifying the live preview and optional reference page viewer, and click "Mark Verified".

- [ ] T018 [P] [US2] Add schemas (`BookVerifyIn`, `BookVisibilityIn`, `BookPageOut`, `FlagChunkIn`) in `apps/api/library/schemas.py`
- [ ] T019 [US2] Implement `verify_source_book(...)` and `change_book_visibility(...)` (Super Admin only; requires `confirm_copyright_override=True` for `copyrighted_internal -> public_open`; syncs `TopicChunk.visibility`, bumps search cache generation, writes `AuditLog`) in `apps/api/library/services.py`
- [ ] T020 [US2] Expose `POST /api/studio/books/{book_id}/verify`, `POST /api/studio/books/{book_id}/visibility`, `GET /api/studio/books/{book_id}/pages`, and scoped authenticated media preview `GET /api/studio/media/{asset_id}/file` (`Cache-Control: private, no-store`) in `apps/api/library/api.py`
- [ ] T021 [P] [US2] Add automated pytest suite for Studio session login/logout/me, Super-Admin-only visibility toggle (including copyright override confirmation & `AuditLog`), default `internal_only` on operator import, and scoped `GET /api/studio/media/{asset_id}/file` isolation in `apps/api/tests/test_studio_auth_and_visibility.py`
- [ ] T022 [P] [US2] Build shared Studio layout, auth guard, and navigation shell (`StudioShell.tsx`, `apps/web/src/app/studio/layout.tsx`) plus Staff Sign-In page (`apps/web/src/app/studio/login/page.tsx`)
- [ ] T023 [P] [US2] Build Studio Dashboard & Scoped Book Library page (search, status/visibility filters, topic verification progress, role-aware links) in `apps/web/src/app/studio/page.tsx`
- [ ] T024 [P] [US2] Build Visual Structured Book Importer page (`.md`/`.json`/`.zip` upload, taxonomy node selector, license selector, progress & warnings display, direct link to Verification Workspace) in `apps/web/src/app/studio/import/page.tsx`
- [ ] T025 [P] [US2] Build `MarkdownMathPreview.tsx` (live `react-markdown` + `remark-gfm` + `remark-math` + `rehype-katex` with `throwOnError: false` graceful fallback and `Noto Sans Devanagari` font support) and `ReferencePageViewer.tsx` (optional `BookPage` image viewer with page prev/next & zoom controls) in `apps/web/src/components/studio/`
- [ ] T026 [US2] Build V1 Verification Workspace page (`apps/web/src/app/studio/books/[bookId]/page.tsx`) with chapter/topic navigation sidebar, status filter, bilingual title & Markdown editor, side-by-side `MarkdownMathPreview`, toggleable `ReferencePageViewer`, "Mark Verified" (chunk & book), Reviewer "Flag Needs Review", and Super-Admin-only visibility control

**Checkpoint**: User Story 2 delivers the core non-technical Import -> Review -> Live Math/Devanagari Preview -> Verify workflow in the browser.

---

## Phase 5: User Story 3 — Visual Topic Chunk Splitter, Merger & Metadata Editor (Priority: P2)

**Goal**: Enable visual chunk splitting, soft-archive adjacent chunk merging, and structured metadata editing with manual-override preservation inside the Verification Workspace.

**Independent Test**: Split a chunk into 2 ordered chunks, merge 2 adjacent chunks (confirming the absorbed chunk becomes `status = archived` and active sort orders remain contiguous), edit keywords & Hinglish aliases in the Metadata Drawer, and click Auto-Enrich confirming manual overrides persist.

- [ ] T027 [P] [US3] Add `ChunkSplitIn`, `ChunkSplitOut`, `ChunkMergeIn`, `ChunkMergeOut` schemas in `apps/api/library/schemas.py`
- [ ] T028 [US3] Implement transactional `split_topic_chunk(...)` (non-empty left/right validation, `expected_version` optimistic check, `sort_order` shift, `Revision` on both chunks, re-index, `chunk.split` `AuditLog`), `merge_topic_chunks(...)` (validates immediately next active sibling in same chapter, merges body/page range/tags/metadata, soft-archives absorbed chunk `status=archived`, re-sequences active sort orders, `Revision` on both chunks, re-index, `chunk.merged` `AuditLog`), and `flag_topic_chunk(...)` (`status=needs_review`, `Revision`, `chunk.flagged` `AuditLog`) in `apps/api/library/services.py`
- [ ] T029 [US3] Expose `POST /api/studio/chunks/{chunk_id}/split`, `POST /api/studio/chunks/{chunk_id}/merge`, and `POST /api/studio/chunks/{chunk_id}/flag` in `apps/api/library/api.py`
- [ ] T030 [P] [US3] Build `ChunkSplitModal.tsx` (visual split-point selector with live dual-pane preview and titles for both resulting chunks) and `MetadataDrawer.tsx` (editable keywords, concepts, Hinglish `search_aliases`, summary, syllabus codes, difficulty, tags, plus 1-click Auto-Enrich preserving manual overrides) in `apps/web/src/components/studio/` and wire both + "Merge with Next" into `apps/web/src/app/studio/books/[bookId]/page.tsx`

**Checkpoint**: User Story 3 enables full visual chunk restructuring and metadata curation without a terminal.

---

## Phase 6: User Story 4 — Append-Only Revision History & 1-Click Rollback (Priority: P2)

**Goal**: Record append-only `Revision` snapshots on every `TopicChunk` edit with optimistic concurrency (`expected_version` -> `409 Conflict`) and provide a Revision History & 1-Click Rollback drawer.

**Independent Test**: Edit a chunk twice, verify stale `expected_version` returns `409`, open Revision History to view versions 1–3 with diffs and authors, click Restore on version 1, and confirm version 4 is created matching version 1 without deleting versions 1–3.

- [ ] T031 [P] [US4] Add `RevisionOut`, `RevisionRollbackIn`, and optional `expected_version` / `reason` fields on `TopicChunkPatch` in `apps/api/library/schemas.py`
- [ ] T032 [US4] Wire optimistic concurrency checking (`409 Conflict` on version mismatch) and `record_topic_chunk_revision(...)` into `update_topic_chunk(...)`, `override_chunk_metadata(...)`, and `verify_topic_chunk(...)` in `apps/api/library/services.py`, and expose `GET /api/studio/chunks/{chunk_id}/revisions` and `POST /api/studio/chunks/{chunk_id}/revisions/{revision_id}/rollback` in `apps/api/library/api.py`
- [ ] T033 [P] [US4] Build `RevisionHistoryDrawer.tsx` (version timeline, editor, timestamp, reason, changed-field diff badges, and 1-click Restore button with conflict handling) in `apps/web/src/components/studio/RevisionHistoryDrawer.tsx` and wire into `apps/web/src/app/studio/books/[bookId]/page.tsx`
- [ ] T034 [P] [US4] Add automated pytest suite covering chunk split, soft-archive chunk merge (including invalid non-adjacent rejection), reviewer flag, optimistic concurrency `409`, append-only `Revision` immutability, and 1-click rollback creating a new incremented version in `apps/api/tests/test_chunk_editorial_ops.py`

**Checkpoint**: User Story 4 guarantees editorial safety, version provenance, and 1-click rollback.

---

## Phase 7: User Story 5 — Super Admin RBAC Management & Append-Only Audit Log UI (Priority: P2)

**Goal**: Provide Super-Admin-only backend management endpoints and Next.js Studio UI pages (`/studio/admin/users`, `/studio/admin/audit`) for managing staff, scoped role assignments, instant revocation, and filtering immutable audit logs.

**Independent Test**: Sign in as Super Admin, create a staff user on `/studio/admin/users`, assign a scoped role with optional expiry and `can_self_publish`, revoke it, verify self-lockout protection for the last Super Admin, and filter all resulting events read-only in `/studio/admin/audit`.

- [ ] T035 [US5] Implement Super-Admin-only endpoints (`GET /api/studio/admin/roles`, `GET/POST /api/studio/admin/users`, `PATCH /api/studio/admin/users/{user_id}`, `POST /api/studio/admin/users/{user_id}/assignments`, `POST /api/studio/admin/assignments/{assignment_id}/revoke`, and read-only `GET /api/studio/admin/audit-logs` with actor/action/target/date filters) with last-Super-Admin self-lockout protection in `apps/api/accounts/api.py`
- [ ] T036 [P] [US5] Build Super Admin Users & Scoped Roles Management UI (create staff modal, active/inactive toggle, role + taxonomy tree scope picker + optional `expires_at` + `can_self_publish` toggle, 1-click instant revoke) in `apps/web/src/app/studio/admin/users/page.tsx`
- [ ] T037 [P] [US5] Build Super Admin Append-Only Audit Log Viewer UI (filters by actor, action, target type, date range; reverse-chronological read-only table + structured metadata drawer) in `apps/web/src/app/studio/admin/audit/page.tsx`

**Checkpoint**: User Story 5 completes the owner-controlled governance loop in the Studio UI.

---

## Phase 8: Polish & Cross-Cutting Verification

**Purpose**: End-to-end verification, lint/typecheck/build gates, zero-leakage & zero-OCR regressions, and live smoke checks.

- [ ] T038 Run `ruff format --check` and `ruff check --select F,W,I,UP .` plus full `pytest` suite (Slices 001–004, including `test_search_security_isolation.py` and zero-OCR checks) inside `api` container
- [ ] T039 Run `npm run build` (TypeScript + Next.js production build) inside `web` container and verify zero type/build errors across all `/studio/*` routes
- [ ] T040 Restart `api`, `worker-default`, and `web` containers, verify live OpenAPI 3.1 schema (`/api/schema`) exposes all new `/api/studio/*` routes, and run `quickstart.md` end-to-end validation checks

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — can start immediately (`T001`–`T004`).
- **Phase 2 (Foundational)**: Depends on Phase 1 (`T005`–`T012`) — BLOCKS all user stories.
- **Phase 3 (US1 — Scoped RBAC & Auth)**: Depends on Phase 2 (`T013`–`T017`).
- **Phase 4 (US2 — Import & Verification Workspace)**: Depends on Phase 3 (`T018`–`T026`).
- **Phase 5 (US3 — Split, Merge & Metadata UI)**: Depends on Phase 4 (`T027`–`T030`).
- **Phase 6 (US4 — Revision History & Rollback)**: Depends on Phase 4 (`T031`–`T034`); can run in parallel with Phase 5 for backend/drawer components.
- **Phase 7 (US5 — Admin RBAC & Audit Log UI)**: Depends on Phase 3 (`T035`–`T037`); can run in parallel with Phases 4–6.
- **Phase 8 (Polish & Verification)**: Depends on Phases 3–7 (`T038`–`T040`).

### Parallel Opportunities

- Phase 1: `T003` and `T004` in parallel after `T002`.
- Phase 2: `T005` + `T006` in parallel; `T009` + `T010` in parallel after `T007`.
- Phase 4: `T022`, `T023`, `T024`, `T025` (frontend components/pages) can be authored in parallel once `T003`/`T004` are done.
- Phase 7: `T036` and `T037` in parallel after `T035`.

### Implementation Strategy

- **MVP First**: Complete Phases 1–4 (Setup + Foundational + US1 Scoped RBAC + US2 Import & Verification Workspace) to achieve the core non-technical V1 editorial workflow.
- **Incremental Delivery**: Add US3 (Split/Merge/Metadata), US4 (Revision History & Rollback), and US5 (Super Admin RBAC & Audit UI), then run Phase 8 full verification.
