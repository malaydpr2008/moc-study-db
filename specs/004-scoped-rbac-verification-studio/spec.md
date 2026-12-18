# Feature Specification: Scoped RBAC, Audit Log & V1 Verification Studio UI

**Feature Branch**: `004-scoped-rbac-verification-studio`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "Slice 004 — Scoped RBAC, Audit Log & V1 Verification Studio UI: Implement Role, UserScopeAssignment (subject/class/course scoping), AuditLog, and Super Admin RBAC management UI in Studio. Build the V1 Verification Workspace in Studio for non-technical staff: structured chapter & topic editor with live math and Devanagari preview and optional reference page image viewer, visual chunk splitter/merger, metadata editor, and 'Mark Verified' button. Gate: Non-technical operator can import/review a chapter, adjust topic splits, edit metadata, and publish it to V1 without touching a terminal."

## Clarifications

### Session 2026-12-18

- Q: Who should be allowed to set or change a V1 book's visibility to `public_open`? → A: Super Admin only. All newly imported books default to `internal_only`; Ingestion Operators can edit and mark topics/books `verified`, and only Super Admin can switch visibility between `internal_only` and `public_open`.
- Q: When an operator merges a second topic chunk into the preceding chunk, what should happen to the absorbed second chunk? → A: Soft-archive the absorbed chunk (`status = archived`, hidden from active chapter listings and search), re-sequence active sort orders, and record append-only revisions on both chunks plus an `AuditLog` entry.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Owner-Controlled Scoped RBAC & Instant Revocation (Priority: P1)

As the Super Admin (Owner), I want to manage staff accounts and grant them specific roles scoped to particular curriculum branches (such as `Class 10 -> Physics`) or globally, with optional expiration dates and instant revocation, so that staff can only access and act on the exact subjects and workflows they are authorized for.

**Why this priority**: Least-privilege scoped access control is a non-negotiable security foundation (Constitution Principle III) that must govern every Studio action before non-technical staff are given browser-based editorial access.

**Independent Test**: Can be fully tested by creating a staff user (who starts with zero access), assigning them an Ingestion Operator role scoped to `Class 10 -> Physics`, confirming they can view and edit `Class 10 -> Physics` books while receiving authorization denial on `Class 10 -> Mathematics` books, then revoking the assignment and confirming the very next request is denied immediately.

**Acceptance Scenarios**:

1. **Given** a newly created staff account with no scope assignments, **When** that staff member signs in to the Studio, **Then** they see zero editable books and any attempt to access or modify protected Studio resources is denied.
2. **Given** a staff member granted the Ingestion Operator role scoped to a parent curriculum node (e.g., `Class 10`), **When** they access books tagged under descendant nodes (e.g., `Class 10 -> Physics`), **Then** access is granted via hierarchical scope inheritance, while books outside that branch remain inaccessible.
3. **Given** a staff member with an active scope assignment whose `expires_at` timestamp has passed, **When** they attempt a Studio action, **Then** the system treats the assignment as expired and denies access.
4. **Given** an authenticated staff member with an active Studio session, **When** the Super Admin revokes their scope assignment or deactivates their account, **Then** their very next Studio request is immediately denied without waiting for session timeout.
5. **Given** a Subject Expert account without the `can_self_publish` flag, **When** their effective permissions are evaluated for publishing actions, **Then** self-publishing is denied by default (separation of duties) unless the Super Admin explicitly enables `can_self_publish` on their assignment.
6. **Given** a Reviewer account scoped to a subject, **When** they open a V1 topic in their scope, **Then** they can read the content and flag a topic as needing review, but cannot directly edit body content, change visibility, or manage staff roles.

---

### User Story 2 - Non-Technical V1 Book Import & Verification Workspace (Priority: P1)

As an Ingestion Operator (or Super Admin), I want a browser-based V1 Verification Studio where I can upload a structured book file or bundle, inspect its chapters and topic chunks, edit bilingual English/Hindi content with a live mathematical formula and Devanagari preview alongside optional reference page images, and mark topics and books as verified without ever using a terminal or raw JSON.

**Why this priority**: This is the primary Slice 004 delivery gate (Constitution Principle IV): non-technical staff must be able to import, review, and publish V1 content entirely through the visual Studio workspace.

**Independent Test**: Can be fully tested by signing in as an Ingestion Operator, uploading a structured bilingual book bundle in the Studio, opening the imported chapter in the Verification Workspace, editing a topic's Markdown with LaTeX math and Devanagari text while verifying the live preview, and clicking "Mark Verified" so the topic appears in the public V1 catalog (when the book is `public_open`).

**Acceptance Scenarios**:

1. **Given** an Ingestion Operator with scope over `Class 10 -> Mathematics`, **When** they use the Studio Import screen to upload a structured Markdown, JSON, or ZIP content bundle and select curriculum taxonomy and license, **Then** the book is imported, progress and any import warnings are displayed visually, and the operator can open the book directly in the Verification Workspace.
2. **Given** an operator viewing a topic chunk in the Verification Workspace, **When** they edit the English or Hindi title and body content containing inline/block mathematical expressions and Devanagari script, **Then** the side-by-side live preview updates immediately with properly rendered math equations and legible Devanagari text.
3. **Given** a topic chunk linked to book pages that have reference page images, **When** the operator toggles or views the reference page panel, **Then** the corresponding page images for the chunk's page range are displayed alongside the editor with page navigation controls; when no page images exist, a clean empty state is shown without errors.
4. **Given** a reviewed topic chunk in `draft` or `needs_review` status, **When** the operator clicks "Mark Verified", **Then** the topic transitions to `verified`, its search index updates, and if the parent book is `public_open` and `verified`, the topic becomes immediately discoverable in public search.
5. **Given** a book whose chapters and topics have been reviewed, **When** an authorized operator marks the book `verified`, **Then** the book status transitions to `verified` and records who verified it; changing a book's visibility between `internal_only` and `public_open` remains restricted strictly to the Super Admin.

---

### User Story 3 - Visual Topic Chunk Splitter, Merger & Metadata Editor (Priority: P2)

As an Ingestion Operator, I want to visually split an overly long topic chunk into two clean topics, merge two adjacent fragments into one topic, and edit structured metadata (keywords, Hinglish search aliases, concepts, tags, difficulty, syllabus codes) inside the Verification Workspace so that every V1 topic is cleanly bounded and accurately searchable.

**Why this priority**: Automated imports frequently produce chunks that are either too coarse or fragmented across page boundaries; visual split/merge and metadata editing are essential to achieve publication-grade V1 quality without developer intervention.

**Independent Test**: Can be fully tested by opening a chapter with 3 chunks, splitting chunk 2 into two chunks at a selected break point (verifying 4 ordered chunks with intact text and page ranges), merging chunks 3 and 4 back into one chunk, and updating keywords and Hinglish aliases in the metadata drawer (verifying manual overrides are preserved even if auto-enrichment is re-run).

**Acceptance Scenarios**:

1. **Given** a topic chunk containing multiple sections, **When** the operator selects a split point in the visual splitter and confirms the split with titles for both resulting chunks, **Then** the original chunk is replaced by two consecutively ordered chunks inside the same chapter, preserving all text, page ranges, and book/taxonomy associations, and all subsequent chunks' sort order remains consistent.
2. **Given** two adjacent topic chunks in the same chapter, **When** the operator initiates a merge into the first chunk, **Then** their body content, combined page range (`min(page_start)` to `max(page_end)`), tags, and metadata are combined cleanly, the absorbed second chunk is soft-archived (`status = archived`, hidden from active chapter listings and search) while preserving its ID and revision trail, and active chunk sort orders remain contiguous.
3. **Given** an operator editing a topic chunk's metadata panel, **When** they add or edit keywords, Hinglish `search_aliases`, concepts, summary, difficulty, syllabus codes, or tags and save, **Then** the edits are saved as manual overrides that persist across future auto-enrichment runs unless the operator explicitly chooses to overwrite manual edits.
4. **Given** a topic chunk with empty or outdated metadata, **When** the operator clicks "Auto-Enrich Metadata", **Then** the system extracts updated bilingual keywords, Hinglish aliases, concepts, and signals and refreshes the metadata panel while respecting existing manual overrides.

---

### User Story 4 - Append-Only Revision History & 1-Click Rollback (Priority: P2)

As an Ingestion Operator or Super Admin, I want every save, split, merge, or metadata update on a V1 topic chunk to record an append-only revision snapshot, with a Revision History drawer allowing 1-click rollback to any prior version, so that accidental edits can be safely undone with full attribution.

**Why this priority**: Constitution Principle II mandates append-only `Revision` tracking and 1-click rollback on every V1 `TopicChunk` edit to guarantee editorial safety and provenance.

**Independent Test**: Can be fully tested by editing a topic chunk twice (recording versions 2 and 3), opening Revision History to inspect who edited each version and what changed, clicking "Restore this version" on version 1, and confirming a new version (version 4) is created matching version 1's content without deleting versions 1–3.

**Acceptance Scenarios**:

1. **Given** a topic chunk at version `N`, **When** an operator saves edits to its content, title, metadata, or verification status, **Then** the chunk version increments to `N + 1` and an immutable revision record is appended containing the editor, timestamp, optional edit reason, snapshot, and field-level diff summary.
2. **Given** a topic chunk with multiple recorded revisions, **When** an authorized operator clicks "Restore" on an earlier revision, **Then** the topic chunk's content and metadata revert to that revision's state as a new incremented version (`N + 1`), preserving full append-only history without deleting prior revisions.

---

### User Story 5 - Super Admin RBAC Management & Append-Only Audit Log UI (Priority: P2)

As the Super Admin, I want a dedicated Admin section in the Studio where I can manage staff users, assign or revoke scoped roles, and filter/inspect the append-only Audit Log of all sensitive actions so I maintain complete visibility and governance over the editorial team.

**Why this priority**: Without a visual Admin UI, the Super Admin would have to manage permissions and inspect security logs via a terminal, violating Constitution Principles III and IV.

**Independent Test**: Can be fully tested by signing in as Super Admin, opening the Users & Roles page, creating a new Ingestion Operator user, granting a scoped assignment to `Class 10 -> Science`, revoking it, changing a book's visibility from `internal_only` to `public_open`, and verifying all four events appear chronologically and read-only in the Audit Log UI with actor, target, timestamp, and metadata.

**Acceptance Scenarios**:

1. **Given** the Super Admin on the Studio Users & Roles screen, **When** they create a staff user and assign a role with an optional curriculum node scope, optional expiration date, and optional `can_self_publish` toggle, **Then** the assignment takes effect immediately and an `AuditLog` entry is recorded.
2. **Given** the Super Admin viewing a user's active scope assignments, **When** they click "Revoke", **Then** the assignment is revoked immediately, the user loses access on their next request, and an `AuditLog` entry is recorded.
3. **Given** any sensitive action occurs (role grant/revocation, staff creation/deactivation, book visibility change `internal_only` <-> `public_open`, book or topic verification, chunk split/merge, or book import), **When** the Super Admin opens the Audit Log screen and filters by actor, action type, target, or date range, **Then** matching entries are displayed in reverse chronological order with no option to edit or delete any log entry.
4. **Given** a non-Super-Admin staff member (Ingestion Operator, Subject Expert, or Reviewer), **When** they attempt to navigate to or call the RBAC management or Audit Log screens/actions, **Then** access is denied.

---

### Edge Cases

- What happens when a user holds **multiple overlapping scope assignments** (e.g., Subject Expert on `Class 10` AND Ingestion Operator on `Class 10 -> Physics`)? The system evaluates the **union** of all active, non-expired, non-revoked assignments, granting the highest permitted capability for the specific resource being accessed.
- What happens when a Super Admin attempts to **deactivate or remove their own Super Admin access** when they are the only active Super Admin? The system blocks self-lockout and returns a clear validation error.
- What happens when an operator tries to **split a chunk at an invalid position** (empty left or right side) or **merge non-adjacent chunks** (from different chapters or not immediately consecutive)? The system rejects the operation with a clear validation message and makes no partial changes.
- What happens when a **copyrighted book (`license = copyrighted_internal`)** is edited or verified by an Ingestion Operator? Verification transitions `status` to `verified` for internal V1 use, while `visibility` remains `internal_only`; only the Super Admin can change visibility, and changing a `copyrighted_internal` book to `public_open` requires an explicit confirmation warning (and is logged in `AuditLog`).
- What happens when **two operators edit the same topic chunk concurrently**? Optimistic concurrency checking via the chunk's `version` detects stale saves and prompts the user to review/refresh rather than silently overwriting another operator's work.
- What happens when a **topic chunk contains malformed mathematical notation**? The live preview catches rendering errors gracefully and displays an inline error indicator for that expression without crashing the editor or losing unsaved text.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST define four canonical staff roles—**Super Admin** (`super_admin`), **Ingestion Operator** (`ingestion_operator`), **Subject Expert** (`subject_expert`), and **Reviewer / Approver** (`reviewer`)—seeded idempotently with clear, documented capability matrices.
- **FR-002**: System MUST support owner-controlled `UserScopeAssignment` records linking a staff user and a role either globally or scoped to a specific curriculum `TaxonomyNode` (inheriting automatically to all descendant taxonomy nodes) or a specific course identifier, with optional `expires_at`, configurable `can_self_publish` (default `false`), `granted_by`, and instant revocation (`revoked_at`, `revoked_by`).
- **FR-003**: System MUST enforce **least privilege by default**: staff users with zero active, non-expired, non-revoked scope assignments MUST be denied access to all book, chapter, topic, import, and administrative Studio operations (except reading their own profile/session status and signing out).
- **FR-004**: System MUST enforce **instant revocation**: revoking a scope assignment or deactivating a staff account MUST take effect on the very next Studio request without requiring manual cache clearing or waiting for session expiry.
- **FR-005**: System MUST enforce **scoped authorization** on every Studio endpoint and UI view:
  - Super Admin: unrestricted access across all books, visibility changes, archiving/deletion, user/role/scope management, and audit logs.
  - Ingestion Operator: read/import/edit/split/merge/enrich/verify V1 books, chapters, and topic chunks within their assigned taxonomy scopes (or globally if granted a global assignment); all newly imported books default to `internal_only`; denied RBAC admin, audit logs, and any `internal_only` ↔ `public_open` book visibility changes (Super Admin only).
  - Subject Expert: read-only access to V1 books/chapters/chunks and Studio search within their assigned taxonomy scopes plus `public_open` V1 content; denied V1 mutations, verification, RBAC admin, and audit logs.
  - Reviewer / Approver: read-only access to V1 within assigned scopes plus ability to flag V1 topic chunks as `needs_review` with a reason; denied V1 body edits, visibility changes, RBAC admin, and audit logs.
- **FR-006**: System MUST provide browser-friendly Studio authentication (sign-in with email or username + password, sign-out, and current-user identity with effective roles and scopes) while preserving programmatic staff access for automated tests and scripts.
- **FR-007**: System MUST maintain an **append-only `AuditLog`** recording actor, action, target type, target ID, structured metadata (e.g., before/after visibility or role scope details), IP address, and timestamp for all sensitive actions: staff user creation/activation/deactivation, role/scope grants and revocations, book visibility changes (`internal_only` <-> `public_open`), book and topic verification/status transitions, topic chunk splits/merges, revision rollbacks, and content imports. Audit logs MUST NOT be modifiable or deletable via any user-facing interface.
- **FR-008**: System MUST maintain an **append-only `Revision`** history for V1 `TopicChunk` records: every content, title, metadata, status, split, merge, or rollback save MUST increment the chunk `version`, persist a full snapshot and field-level diff summary with editor, timestamp, and optional reason, and support 1-click rollback (creating a new incremented version without deleting history).
- **FR-009**: System MUST prevent silent lost updates on `TopicChunk` edits via optimistic concurrency checks (rejecting stale `expected_version` saves with a clear conflict response).
- **FR-010**: System MUST provide a **Super Admin RBAC & Audit Log UI** in the Studio allowing the Super Admin to list/create/activate/deactivate staff accounts, grant/edit/revoke scoped role assignments (with curriculum tree picker, optional expiry, and `can_self_publish` toggle), prevent self-lockout of the last active Super Admin, and filter/paginate the append-only Audit Log.
- **FR-011**: System MUST provide a **Studio Book List & Visual Import UI** allowing authorized operators to browse books in their scope (with search, status/visibility filters, and topic verification progress), create/configure a book record, upload a structured Markdown, JSON, or ZIP bundle, monitor import progress and warnings, and navigate directly to the Verification Workspace.
- **FR-012**: System MUST provide a **V1 Verification Workspace UI** for each book featuring:
  - Chapter and topic chunk navigation sidebar with verification status indicators and status filter.
  - Structured topic editor for bilingual titles (`title_en`, `title_hi`), body content, and heading path, paired with a **live rendered preview** supporting inline/block mathematical formulas and Devanagari script (handling malformed math gracefully without crashing).
  - Optional **reference page image viewer** displaying linked book page images for the active topic's page range (when present) with zoom/page-step controls.
  - **Visual chunk splitter** (allowing the operator to choose a split point in the body, preview both resulting chunks, and confirm) and **visual chunk merger** (allowing merging a chunk with its immediately next active sibling in the same chapter, soft-archiving the absorbed chunk as `status = archived` while preserving its ID and revision history).
  - **Metadata editor** for keywords, concepts, Hinglish `search_aliases`, summary, syllabus codes, difficulty, and tags, plus a 1-click "Auto-Enrich" action that preserves manual overrides by default.
  - **Revision History & 1-click Rollback** drawer showing version timeline, editor, reason, and restore action.
  - **"Mark Verified"** action for individual topic chunks and for the overall book (plus "Flag Needs Review" for Reviewers and visibility toggle exclusively for Super Admin).
- **FR-013**: System MUST ensure all Studio API endpoints continue to emit `Cache-Control: private, no-store` and NEVER weaken the public `internal_only` isolation boundary verified in Slice 003.
- **FR-014**: System MUST remain 100% free of raw PDF OCR dependencies (Constitution Principle IV); the Studio Import UI accepts structured Markdown, JSON, or ZIP content bundles only.

### Key Entities

- **Role**: Named authority profile (`super_admin`, `ingestion_operator`, `subject_expert`, `reviewer`) with human-readable name, description, and capability set.
- **UserScopeAssignment**: Links a `User` and a `Role` to an optional `TaxonomyNode` (hierarchical scope) or optional `course_id` (UUID placeholder for Slice 005), plus `can_self_publish` flag, `expires_at`, `granted_by`, `created_at`, `revoked_at`, and `revoked_by`.
- **AuditLog**: Append-only governance record capturing `actor`, `action`, `target_type`, `target_id`, `metadata`, `ip_address`, and `created_at`.
- **Revision**: Append-only version history record for editable content entities (starting with `topic_chunk` in Slice 004, reusable for V2 `study_unit`/`study_block` in Slice 005) storing `entity_type`, `entity_id`, `version`, `diff`, `snapshot`, `edited_by`, `reason`, and `created_at`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A non-technical Ingestion Operator can sign in to the Studio, upload a structured bilingual book bundle, review a chapter, split or merge a topic chunk, edit metadata, verify the live math and Devanagari preview, and publish verified topics to V1 in under 5 minutes without using a terminal or editing raw JSON.
- **SC-002**: 100% of unauthorized or out-of-scope Studio requests (zero-scope users, out-of-scope taxonomy branches, expired assignments, instantly revoked assignments, and non-Super-Admin access to admin/visibility actions) are denied consistently across both the UI and backend endpoints.
- **SC-003**: Scope revocation takes effect immediately—100% of requests made immediately after a Super Admin revokes an assignment are rejected on the very next call.
- **SC-004**: 100% of sensitive actions (role grants/revocations, user deactivation, visibility toggles, verifications, chunk splits/merges, rollbacks, and imports) produce verifiable, immutable `AuditLog` entries visible in the Admin Audit Log UI.
- **SC-005**: 100% of `TopicChunk` edits, splits, merges, and rollbacks produce append-only `Revision` records, and 1-click rollback restores prior content cleanly without losing version history.
- **SC-006**: Live math and Devanagari preview updates smoothly within 250ms of typing during normal editing without crashing on incomplete or malformed formulas.
- **SC-007**: Zero regressions in Slice 001–003 automated tests, zero `internal_only` public leakage, and zero OCR runtime dependencies introduced.

## Assumptions

- **Existing Authentication & User Model**: Reuses the existing custom UUID `User` model and Super Admin seed command from Slice 001; extends the existing Studio staff auth seam (`STUDIO_STAFF_AUTH`) with session login/logout and Scoped RBAC enforcement.
- **Existing V1 Content & Search Engine**: Reuses `SourceBook`, `ImportJob`, `BookPage`, `BookChapter`, `TopicChunk`, the Content Import Contract `v1.0`, auto-enrichment, and hybrid search indexing from Slices 002–003.
- **V2 Course Scope Placeholder**: `UserScopeAssignment.course_id` is stored as a nullable UUID field in Slice 004 (without a hard FK to `CuratedCourse` yet) so Slice 005 can wire course-level scoping cleanly without breaking migrations.
- **Reference Page Images**: `BookPage.page_image` is optional (many structured Markdown/JSON imports have no page images); the Verification Workspace gracefully displays page images when linked and hides/collapses the image pane when none exist.
- **Public Library UI Deferred to Slice 007**: Slice 004 builds the authenticated `/studio` web application inside `apps/web`; the student-facing Public Study Library (`/explore`, `/books`, `/courses`, `/offline` PWA) remains scoped to Slice 007.
