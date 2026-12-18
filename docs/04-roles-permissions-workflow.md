# 04 · Roles, Permissions & Editorial Workflow

## 1. Owner-Controlled RBAC (Scoped Authorities)

Permissions are **scoped**, not just global. The Super Admin (Owner) can grant a user a role globally or restrict it to specific **Taxonomy Nodes** (e.g., `Class 10 → Physics`) or specific **Courses**.

| Role | V1 Source Library | V2 Curated Courses | Admin & API |
|---|---|---|---|
| **Super Admin (Owner)** | Full access (all books, visibility, delete/archive) | Full access (override publish/unpublish/rollback) | Manage users, roles, subject scopes, API keys, rate limits, webhooks, audit logs |
| **Ingestion Operator** | Upload PDFs, run OCR jobs, edit splits/metadata, resolve flagged words, mark V1 `verified` | Read-only | None |
| **Subject Expert (Editor)** | Search & read V1 (within assigned scopes + public V1) | Create/edit V2 drafts **only in assigned subjects/courses**, pull V1 topics (copy-on-curate), submit for review | None |
| **Reviewer / Approver** | Read V1 + flag V1 errors | Review V2 submissions in assigned subjects, add block-level comments, request changes, **approve & publish V2 snapshots** | None |
| **External / Public API Consumer** | Read `public_open` verified V1 via API | Read `public_open` published V2 snapshots via API | Manage own API key (if registered) |

### Key Permission Rules
1. **Least privilege by default:** New staff accounts have zero scopes until the Super Admin assigns a role + subject scope.
2. **Time-bound or revocable authority:** Any scope assignment can carry an optional `expires_at` and can be revoked instantly (invalidating active Studio sessions on next request).
3. **Separation of duties (configurable):** By default, a Subject Expert cannot self-publish a V2 course—it requires a Reviewer or Super Admin. The Super Admin can grant `can_self_publish` to trusted senior experts if desired.

---

## 2. Editorial State Machines

### V1 Book & Topic Lifecycle
```mermaid
stateDiagram-v2
  [*] --> uploaded
  uploaded --> extracting : Start OCR/Extract job
  extracting --> extracted : Job finishes
  extracted --> in_review : Operator starts verification
  in_review --> verified : Flagged words resolved & metadata valid
  verified --> in_review : Re-open for correction
  verified --> archived : Deprecate old edition
```

### V2 Curated Course Lifecycle
```mermaid
stateDiagram-v2
  [*] --> draft : Expert creates course & imports V1 topics
  draft --> in_review : Submit for review
  in_review --> draft : Reviewer requests changes (with block comments)
  in_review --> published : Reviewer / Admin approves (creates immutable CourseSnapshot)
  published --> draft : Start next version (live API keeps serving published snapshot)
  published --> archived : Unpublish / retire
```

### Zero-Downtime Editing Guarantee
- Once `v1.0` of a V2 course is `published`, its `CourseSnapshot` is frozen and served by `/api/v2/courses/{slug}`.
- When an expert clicks **Edit Course**, they edit the working draft (`v1.1-draft`) while students and API consumers continue seeing `v1.0` cleanly.
- Publishing `v1.1` atomically swaps `published_snapshot_id`, creates a changelog entry, and fires a webhook to downstream consumers (such as `malay-online-classes`).

---

## 3. Revision History, Rollback & Audit Trail
- **Every save** on a V1 `TopicChunk` or V2 `StudyUnit`/`StudyBlock` writes an append-only `Revision` record (diff + full snapshot + editor + timestamp + optional edit note).
- **1-click Rollback:** Reviewers and Super Admin can restore any previous revision or previous `CourseSnapshot`.
- **Append-only `AuditLog`:** Logs all sensitive actions—role grants/revocations, visibility changes (`internal_only` ↔ `public_open`), publishing, unpublishing, API key creation/revocation, and bulk exports.
