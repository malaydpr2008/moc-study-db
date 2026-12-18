# Phase 0 Research: Scoped RBAC, Audit Log & V1 Verification Studio UI

**Feature**: `004-scoped-rbac-verification-studio`  
**Date**: 2026-12-18

---

## Decision 1: Scoped RBAC Evaluation & Instant Revocation

- **Decision**: Implement `Role` and `UserScopeAssignment` in `apps/api/accounts/models.py` with a centralized permission evaluator (`accounts/rbac.py`) that queries active, non-expired, non-revoked assignments (`revoked_at__isnull=True`, `expires_at__isnull=True | expires_at__gt=now`) on every Studio request (or backed by a lightweight per-user Redis permission-version counter bumped immediately on any grant/revoke/deactivation). Treat `User.is_superuser=True` as having implicit global `super_admin` authority while also seeding an explicit global `super_admin` `UserScopeAssignment` in `seed_superadmin`.
- **Rationale**:
  - Direct DB query on `UserScopeAssignment` (indexed on `(user_id, revoked_at)`) takes `< 1ms` per Studio request (Studio traffic is low-volume staff traffic, not public student traffic) and guarantees **zero-lag instant revocation** with zero stale-cache bugs.
  - Hierarchical taxonomy scope inheritance resolves descendant `TaxonomyNode` IDs using a recursive PostgreSQL CTE (`WITH RECURSIVE`) or cached taxonomy adjacency map so granting `Class 10` automatically covers `Class 10 -> Physics` and `Class 10 -> Mathematics` without duplicating assignments.
  - Evaluating the **union** of all active assignments cleanly handles staff who hold overlapping roles (e.g., `subject_expert` on `Class 10` + `ingestion_operator` on `Class 10 -> Physics`).
- **Alternatives considered**:
  - *JWT access tokens with embedded role claims*: Rejected because stateless JWTs cannot achieve instant revocation without a revocation list anyway, and Django session cookies are already configured and simpler for a same-origin Studio SPA.
  - *Django's built-in `Group` / `Permission` models*: Rejected because Django's built-in permissions are global per-model and do not support hierarchical `TaxonomyNode` scoping, `expires_at`, `can_self_publish`, or `course_id` scoping natively.

---

## Decision 2: Browser Session Auth & Next.js Same-Origin API Proxy

- **Decision**: Expose Studio authentication endpoints (`/api/studio/auth/login`, `/api/studio/auth/logout`, `/api/studio/auth/me`) using Django's built-in session engine (`HttpOnly`, `SameSite=Lax` session cookie) plus CSRF token handling for browser clients, while keeping `StudioBasicAuth` active for automated pytest/CLI calls. Configure `apps/web/next.config.ts` with Next.js `rewrites()` forwarding `/api/:path*` and `/study-media/:path*` to `process.env.INTERNAL_API_URL || "http://api:8000"`.
- **Rationale**:
  - Same-origin `/api/*` rewrites eliminate CORS preflight overhead and third-party cookie issues in Chrome/Edge/Firefox on both `localhost:3000` (dev) and production behind Caddy.
  - `StudioSessionAuth` in Django Ninja checks CSRF automatically on unsafe methods when using session cookies; `GET /api/studio/auth/me` (or `POST /api/studio/auth/login` which issues a `csrftoken` cookie) lets the Next.js Studio client send `X-CSRFToken` cleanly on every `POST`/`PATCH`/`DELETE`.
  - Keeping `StudioBasicAuth` preserves 100% compatibility with existing Slice 002–003 tests and scripts (note: existing Slice 002–003 tests that create plain `is_staff=True` users without `is_superuser=True` will be audited and given appropriate role assignments or `is_superuser=True` where they test Super Admin / Operator actions).
- **Alternatives considered**:
  - *Separate cross-origin API calls with `django-cors-headers` + `SameSite=None`*: Rejected because it requires HTTPS even in local dev and complicates cookie security.
  - *NextAuth / Auth.js in Next.js*: Rejected because Django is already the single source of truth for users, sessions, RBAC, and instant revocation.

---

## Decision 3: Append-Only `AuditLog` & Cross-Layer `Revision` Placement

- **Decision**:
  - Place `AuditLog` in `accounts.models` (alongside `Role` and `UserScopeAssignment`), enforced append-only at both the model layer (overriding `delete()` and rejecting updates to existing rows) and API layer (read-only `GET /api/studio/admin/audit-logs` for Super Admin only).
  - Place `Revision` in `core.models` with `entity_type` (`topic_chunk`, and future `study_unit` / `study_block`), `entity_id` (UUID), `version` (int, unique per `(entity_type, entity_id)`), `diff` (JSONB), `snapshot` (JSONB), `edited_by` (FK `User`, `SET_NULL`), `reason` (text), and `created_at`. Enforce append-only semantics (no updates/deletes).
- **Rationale**:
  - Putting `Revision` in `core` avoids circular dependencies when Slice 005 introduces `courses` (`StudyUnit`, `StudyBlock`) which will share the exact same `Revision` model and 1-click rollback pattern.
  - Storing both `snapshot` (full serialized editable fields of the `TopicChunk`) and `diff` (compact changed-field summary `{field: {before, after}}`) makes 1-click rollback deterministic and Revision History UI rendering fast without replaying diffs.
- **Alternatives considered**:
  - *`django-simple-history` or `django-reversion`*: Rejected because they couple revision storage to Django-specific serialization formats rather than the clean, documented JSONB `Revision(entity_type, entity_id, version, diff_jsonb, snapshot_jsonb, edited_by, reason, created_at)` schema in `docs/02-domain-model.md`.

---

## Decision 4: Visual Chunk Split & Soft-Archive Merge Semantics

- **Decision**:
  - **Split (`POST /api/studio/chunks/{chunk_id}/split`)**: Accepts `split_offset` (or explicit `left_body_markdown` + `right_body_markdown` validated against non-empty content), `left_title_en` / `left_title_hi`, `right_title_en` / `right_title_hi`, `expected_version`, and optional `reason`. Inside a single DB transaction (`select_for_update`), updates Chunk A with the left half (incrementing `version`, recording a `Revision`), inserts Chunk B immediately after Chunk A (with `version=1`, recording its initial `Revision`, inheriting book/chapter/language/taxonomy/tags/page range), shifts `sort_order` of subsequent chunks in the chapter by `+1`, re-indexes both chunks, bumps search cache generation, and logs `chunk.split` in `AuditLog`.
  - **Merge (`POST /api/studio/chunks/{chunk_id}/merge`)**: Merges the immediately next active (`status != archived`) sibling chunk (`source_chunk_id`) in the same chapter into the target chunk (`chunk_id`). Inside a single DB transaction, appends `source.body_markdown` to `target.body_markdown`, computes combined page range (`min(page_start)`, `max(page_end)`), unions tags & non-conflicting metadata/aliases, marks `source.status = archived` (recording a `Revision` on `source` with reason `"Merged into <target_id>"`), increments `target.version` (recording a `Revision` on `target` noting absorbed `source_chunk_id`), re-sequences active `sort_order` values contiguously, re-indexes `target` and removes `source` from active search, bumps search cache generation, and logs `chunk.merge` in `AuditLog`.
- **Rationale**: Matches Clarification #2 (soft-archive preserves UUID and revision lineage for future V2 provenance) and guarantees atomic consistency with zero orphaned or duplicate `sort_order` values.
- **Alternatives considered**:
  - *Hard-deleting the absorbed chunk*: Rejected per Clarification #2.

---

## Decision 5: Live KaTeX + Devanagari Preview & Studio UI Stack in Next.js 15

- **Decision**: Build the `/studio` UI inside `apps/web` (Next.js 15 App Router, React 19, TypeScript) using:
  - `tailwindcss` v4 (or clean CSS modules / Tailwind CSS) for a crisp, accessible, high-contrast editorial UI.
  - `react-markdown` + `remark-gfm` + `remark-math` + `rehype-katex` + `katex` (bundled CSS) for real-time Markdown + tables + inline/block LaTeX math preview with `throwOnError: false` and `errorColor: "#b91c1c"` so malformed LaTeX renders an inline warning instead of crashing the editor.
  - Google Fonts / local fallback stack with `Noto Sans Devanagari` + `Inter` (loaded via `next/font/google` with system fallbacks so offline/container environments still render cleanly) for crisp Devanagari conjuncts and matras.
  - Authenticated media preview endpoint `GET /api/studio/media/{asset_id}/file` (checking user's Studio RBAC scope on the owning book!) so `internal_only` reference `BookPage` images are served securely to authorized operators without ever exposing `internal_only` files publicly.
- **Rationale**:
  - `remark-math` + `rehype-katex` with `throwOnError: false` is fast (`< 15ms` per keystroke on typical topic chunks), deterministic, and directly supports GFM tables, headings, lists, and LaTeX math (`$...$` and `$$...$$`).
  - Serving `BookPage.page_image` through an authenticated Studio endpoint ensures `internal_only` copyrighted page scans can never be fetched by unauthenticated users.
- **Alternatives considered**:
  - *MathJax*: Heavier runtime and slower synchronous re-render compared to KaTeX.
  - *WYSIWYG rich-text editor (TipTap/Slate)*: Harder to preserve exact LaTeX/Markdown fidelity required by V1 source chunks; a split-pane Markdown editor with live KaTeX + Devanagari preview is faster, more transparent, and zero-corruption for textbook math.

---

## Decision 6: Scoped Auth Compatibility with Existing Slice 002–003 Tests

- **Decision**: Update `STUDIO_STAFF_AUTH` so authentication verifies an active authenticated user, and apply fine-grained Scoped RBAC checks in Studio endpoints (`require_permission(...)` / `filter_books_for_user(...)`). Seed the 4 canonical `Role` rows via a data migration in `accounts` (so roles exist automatically in both production and every pytest database without manual seeding!). Update existing Slice 002–003 test fixtures that create plain `is_staff=True` users so they either use `is_superuser=True` or have an explicit `ingestion_operator` `UserScopeAssignment`, ensuring zero unintended regressions while enforcing strict least-privilege by default.
- **Rationale**: Seeding canonical `Role` rows in a Django data migration guarantees that `Role.objects.get(slug="ingestion_operator")` always works in fresh test DBs and fresh Docker installs, while enforcing Constitution Principle III (least privilege by default) for every non-superuser staff account.
- **Alternatives considered**:
  - *Treating all `is_staff=True` users as global Ingestion Operators*: Rejected because it violates Constitution Principle III ("New staff accounts have zero scopes until the Super Admin assigns a role + subject scope").
