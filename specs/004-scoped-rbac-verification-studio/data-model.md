# Phase 1 Data Model: Scoped RBAC, Audit Log & V1 Verification Studio UI

**Feature**: `004-scoped-rbac-verification-studio`  
**Date**: 2026-12-18

---

## 1. Governance & RBAC Models (`apps/api/accounts/models.py`)

### 1.1 `Role`
Canonical authority profiles seeded via Django data migration (`accounts/migrations/0002_rbac_auditlog.py`).

| Field | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUIDField` | PK, `default=uuid.uuid4`, `editable=False` | |
| `slug` | `CharField(max_length=64)` | `unique=True`, choices: `super_admin`, `ingestion_operator`, `subject_expert`, `reviewer` | Canonical identifier |
| `name` | `CharField(max_length=128)` | required | Human-readable label |
| `description` | `TextField` | `blank=True` | Role responsibilities summary |
| `capabilities` | `JSONField` | `default=list` | Canonical capability strings (for UI display & validation) |
| `is_system` | `BooleanField` | `default=True` | Prevents deletion of canonical roles |
| `created_at` | `DateTimeField` | `auto_now_add=True` | |

**Seeded Canonical Roles**:
1. `super_admin` ("Super Admin") — All V1/V2/Admin capabilities (`rbac.manage`, `audit.read`, `book.visibility`, `book.delete`, `v1.import`, `v1.edit`, `v1.verify`, `v1.read`, `v1.flag`, `v2.publish`).
2. `ingestion_operator` ("Ingestion Operator") — `v1.read`, `v1.import`, `v1.edit`, `v1.split_merge`, `v1.enrich`, `v1.verify`, `v1.rollback`.
3. `subject_expert` ("Subject Expert") — `v1.read` (within scope + `public_open` V1; V2 authoring wired in Slice 005).
4. `reviewer` ("Reviewer / Approver") — `v1.read`, `v1.flag` (flag V1 topics as `needs_review`; V2 review/publish wired in Slice 005).

---

### 1.2 `UserScopeAssignment`
Links a `User` and a `Role` to a global scope, a hierarchical `TaxonomyNode` scope, or a future `course_id` scope.

| Field | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUIDField` | PK, `default=uuid.uuid4`, `editable=False` | |
| `user` | `ForeignKey(accounts.User)` | `on_delete=CASCADE`, `related_name="scope_assignments"` | Target staff member |
| `role` | `ForeignKey(accounts.Role)` | `on_delete=PROTECT`, `related_name="assignments"` | Assigned role |
| `taxonomy_node` | `ForeignKey(taxonomy.TaxonomyNode)` | `null=True, blank=True, on_delete=CASCADE` | `NULL` + `course_id IS NULL` = Global scope; non-null inherits to all descendant `TaxonomyNode`s |
| `course_id` | `UUIDField` | `null=True, blank=True` | Placeholder UUID for Slice 005 `CuratedCourse` scoping |
| `can_self_publish` | `BooleanField` | `default=False` | Separation-of-duties override (used by V2 publishing in Slice 005; configurable by Super Admin now) |
| `expires_at` | `DateTimeField` | `null=True, blank=True` | Optional expiration; expired assignments are treated as inactive immediately |
| `granted_by` | `ForeignKey(accounts.User)` | `null=True, blank=True, on_delete=SET_NULL`, `related_name="granted_assignments"` | Actor who granted scope |
| `revoked_at` | `DateTimeField` | `null=True, blank=True` | Non-null = instantly revoked |
| `revoked_by` | `ForeignKey(accounts.User)` | `null=True, blank=True, on_delete=SET_NULL`, `related_name="revoked_assignments"` | Actor who revoked scope |
| `notes` | `CharField(max_length=255)` | `blank=True` | Optional admin note |
| `created_at` | `DateTimeField` | `auto_now_add=True` | |
| `updated_at` | `DateTimeField` | `auto_now=True` | |

**Validation & Indexes**:
- Constraint: `taxonomy_node` and `course_id` cannot both be set simultaneously (`CheckConstraint`: `NOT (taxonomy_node_id IS NOT NULL AND course_id IS NOT NULL)`).
- Indexes: `(user, revoked_at)`, `(role, revoked_at)`, `(taxonomy_node, revoked_at)`, `(expires_at)`.
- Active QuerySet predicate: `revoked_at__isnull=True` AND `(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))`.

---

### 1.3 `AuditLog` (Append-Only)
Immutable audit trail of all sensitive administrative, RBAC, visibility, import, and verification events.

| Field | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUIDField` | PK, `default=uuid.uuid4`, `editable=False` | |
| `actor` | `ForeignKey(accounts.User)` | `null=True, blank=True, on_delete=SET_NULL`, `related_name="audit_logs"` | User performing the action (nullable for CLI/system jobs) |
| `actor_email` | `CharField(max_length=254)` | `blank=True` | Snapshot of actor email at event time |
| `action` | `CharField(max_length=96)` | `db_index=True` | Dot-namespaced action (e.g., `rbac.scope.granted`, `rbac.scope.revoked`, `user.created`, `user.status_changed`, `book.visibility_changed`, `book.verified`, `book.imported`, `chunk.verified`, `chunk.flagged`, `chunk.split`, `chunk.merged`, `chunk.rolled_back`) |
| `target_type` | `CharField(max_length=64)` | `db_index=True` | e.g., `user`, `user_scope_assignment`, `source_book`, `topic_chunk`, `import_job` |
| `target_id` | `UUIDField` | `null=True, blank=True, db_index=True` | Target entity UUID |
| `metadata` | `JSONField` | `default=dict` | Structured before/after context, scope summary, reason |
| `ip_address` | `GenericIPAddressField` | `null=True, blank=True` | Client IP extracted from request |
| `created_at` | `DateTimeField` | `auto_now_add=True, db_index=True` | |

**Immutability Enforcement**:
- `save()` raises `ValueError("AuditLog entries are append-only and cannot be modified.")` if `not self._state.adding`.
- `delete()` raises `ValueError("AuditLog entries are append-only and cannot be deleted.")`.
- Indexes: `(-created_at,)`, `(action, -created_at)`, `(target_type, target_id, -created_at)`, `(actor, -created_at)`.

---

## 2. Cross-Layer Append-Only Revision Model (`apps/api/core/models.py`)

### 2.1 `Revision` (Append-Only)
Shared revision history model for V1 `TopicChunk` (Slice 004) and V2 `StudyUnit`/`StudyBlock` (Slice 005).

| Field | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUIDField` | PK, `default=uuid.uuid4`, `editable=False` | |
| `entity_type` | `CharField(max_length=48)` | choices: `topic_chunk`, `study_unit`, `study_block` | |
| `entity_id` | `UUIDField` | `db_index=True` | UUID of the edited entity |
| `version` | `PositiveIntegerField` | required | Matches entity `version` at save time |
| `diff` | `JSONField` | `default=dict` | Changed fields `{field: {"before": ..., "after": ...}}` |
| `snapshot` | `JSONField` | `default=dict` | Complete restorable snapshot of entity fields (`title_en`, `title_hi`, `heading_path`, `body_markdown`, `page_start`, `page_end`, `language`, `difficulty`, `status`, `metadata`, `search_aliases`, `tag_slugs`) |
| `edited_by` | `ForeignKey(accounts.User)` | `null=True, blank=True, on_delete=SET_NULL`, `related_name="revisions"` | Editor |
| `reason` | `CharField(max_length=255)` | `blank=True` | Optional edit note / `"Split from ..."`, `"Merged ..."`, `"Rolled back to vN"` |
| `created_at` | `DateTimeField` | `auto_now_add=True` | |

**Constraints & Immutability**:
- `UniqueConstraint(fields=["entity_type", "entity_id", "version"], name="uniq_revision_entity_version")`.
- Index: `(entity_type, entity_id, -version)`.
- `save()` raises `ValueError` on update (`not self._state.adding`); `delete()` raises `ValueError`.

---

## 3. V1 Content State Transitions Enforced in Slice 004

### `SourceBook.status`
- `draft` -> `imported` (on structured import completion)
- `imported` -> `in_review` (when operator begins verification or edits chunks)
- `imported` / `in_review` -> `verified` (via `POST /api/studio/books/{book_id}/verify`; records `verified_by`)
- `verified` -> `in_review` (re-open for correction)
- `verified` / `in_review` -> `archived` (Super Admin only)

### `SourceBook.visibility`
- All newly imported books default to `internal_only` (Clarification #1).
- Transitions `internal_only` <-> `public_open` are **Super Admin only** (`POST /api/studio/books/{book_id}/visibility` or `PATCH /api/studio/books/{book_id}` by Super Admin), require `confirm_copyright_override=True` if `license == copyrighted_internal` and target is `public_open`, sync `TopicChunk.visibility`, bump search cache generation, and write `book.visibility_changed` to `AuditLog`.

### `TopicChunk.status`
- `draft` / `needs_review` -> `verified` (Ingestion Operator or Super Admin; sets `status=verified`, updates search index, writes `Revision` + `AuditLog`).
- `verified` / `draft` -> `needs_review` (Reviewer, Ingestion Operator, or Super Admin via flag endpoint; writes `Revision` + `AuditLog`).
- Any active status -> `archived` (when soft-archived during Chunk Merge per Clarification #2, or archived by Super Admin; hidden from active chapter listings and public search).
