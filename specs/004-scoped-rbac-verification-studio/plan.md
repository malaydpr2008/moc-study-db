# Implementation Plan: Scoped RBAC, Audit Log & V1 Verification Studio UI

**Branch**: `004-scoped-rbac-verification-studio` | **Date**: 2026-12-18 | **Spec**: [spec.md](file:///z:/moc-study-db/specs/004-scoped-rbac-verification-studio/spec.md)  
**Input**: Feature specification from `specs/004-scoped-rbac-verification-studio/spec.md`

---

## Summary

Deliver **Slice 004** of MOC Study DB: owner-controlled Scoped RBAC (`Role`, `UserScopeAssignment` with hierarchical `TaxonomyNode` inheritance, optional expiry, `can_self_publish`, and instant revocation), append-only `AuditLog` and cross-layer `Revision` history with 1-click rollback, Studio session authentication + Super Admin RBAC/Audit APIs, V1 chunk split/merge/flag/verify/visibility/media-preview endpoints, and the full **Next.js 15 Studio UI (`/studio/*`)** enabling non-technical staff to import, review, split/merge, edit metadata, preview KaTeX + Devanagari + optional reference page images, and verify V1 content without touching a terminal.

---

## Technical Context

**Backend Language/Version**: Python 3.12+ (Django 5.1+, Django Ninja 1.3+, Celery 5.4+) in `apps/api`  
**Frontend Language/Version**: TypeScript 5.7, Next.js 15.2 App Router, React 19 in `apps/web`  
**Primary Dependencies**:
- Backend: Existing `django`, `django-ninja`, `psycopg[binary]`, `pgvector`, `django-redis`, `celery` (zero new heavy Python dependencies; zero OCR dependencies).
- Frontend: `tailwindcss`, `react-markdown`, `remark-gfm`, `remark-math`, `rehype-katex`, `katex`, `lucide-react`.
**Storage**: PostgreSQL (`moc_study_db`) + Redis (`redis://redis:6379/2`) + local media volume (`/study-media`).  
**Testing**: `pytest` + `pytest-django` (backend unit, RBAC isolation, API integration, and security regression tests) + `ruff` (backend lint/format) + `npm run build` / `tsc --noEmit` (frontend typecheck & production build).  
**Target Platform**: Docker Compose stack (`postgres`, `redis`, `api`, `worker-default`, `web`) on `shared_data_net`, accessed via `http://localhost:3000/studio`.  
**Constraints**:
- All `/api/studio/*` endpoints MUST emit `Cache-Control: private, no-store`.
- Public `/api/v1/*` `internal_only` isolation MUST remain 100% intact.
- Instant revocation MUST take effect on the very next Studio request.
- Zero OCR / Tesseract / PyMuPDF dependencies (Constitution Principle IV).

---

## Constitution Check

*GATE: Evaluated before Phase 0 and re-verified post-Phase 1 design.*

| Principle | Status | Verification |
|---|---|---|
| **I. Strict Separation & Standalone Operation** | PASS | All code/migrations stay strictly inside `z:\moc-study-db` (`apps/api`, `apps/web`). `malay-online-classes` is untouched. |
| **II. Two-Tier Knowledge Integrity (V1 vs V2)** | PASS | `Revision` model in `core` records append-only snapshots + diffs on every V1 `TopicChunk` edit/split/merge/rollback and is ready for Slice 005 V2 entities. Absorbed merged chunks are soft-archived (`status = archived`) preserving UUID lineage. |
| **III. Security, Licensing & Owner-Controlled Scoped RBAC** | PASS | Least-privilege by default (0 scopes = denied), hierarchical `TaxonomyNode` scope inheritance, `expires_at`, `can_self_publish` (default `false`), instant revocation, Super-Admin-only visibility toggles, authenticated `/api/studio/media/{id}/file` for `internal_only` page images, and append-only `AuditLog`. |
| **IV. Non-Technical Editorial First & Bilingual Indian-Font Native** | PASS | Full `/studio` web workflow (Login, Books, Visual Import, V1 Verification Workspace with live KaTeX + Devanagari preview, Reference Page Image Viewer, Split/Merge, Metadata Editor, Revisions, Admin Users & Audit Log). Zero OCR dependencies. |
| **V. Offline-First, Edge-Cached & Performance-Gated Delivery** | PASS | `/api/studio/*` retains `Cache-Control: private, no-store`; search cache generation is bumped on verify/visibility/split/merge/rollback; zero impact on Slice 003 50K-row search latency. |

*Post-Design Re-Evaluation*: **PASS** — zero violations, zero complexity waivers required.

---

## Project Structure

### Documentation (this feature)

```text
specs/004-scoped-rbac-verification-studio/
├── spec.md                                        # Feature specification + 2 clarifications
├── checklists/requirements.md                     # 16/16 quality checklist
├── plan.md                                        # This file
├── research.md                                    # Phase 0 technical decisions
├── data-model.md                                  # Role, UserScopeAssignment, AuditLog, Revision
├── contracts/studio-rbac-and-verification-api.md  # Studio Auth, Admin, V1 Verification & UI routes
└── quickstart.md                                  # End-to-end validation guide
```

### Source Code Layout

```text
apps/api/
├── core/
│   ├── auth.py                        # Extended StudioSessionAuth + StudioBasicAuth (active user check)
│   ├── models.py                      # NEW: Append-only Revision model
│   ├── migrations/0001_initial.py     # NEW: Revision table & unique constraint
│   ├── revisions.py                   # NEW: record_revision(), compute_diff(), rollback_topic_chunk()
│   └── api.py                         # Register studio_auth_router + studio_admin_router
├── accounts/
│   ├── models.py                      # Role, UserScopeAssignment, append-only AuditLog
│   ├── migrations/0002_rbac_auditlog.py # Tables + data migration seeding 4 canonical Roles
│   ├── rbac.py                        # Scoped RBAC evaluator (descendant CTE, union, instant revocation)
│   ├── audit.py                       # record_audit_log() helper + IP extraction
│   ├── schemas.py                     # Auth, User, Role, ScopeAssignment, AuditLog schemas
│   ├── api.py                         # /api/studio/auth/* + /api/studio/admin/* routers
│   ├── admin.py                       # Register Role, UserScopeAssignment, AuditLog (read-only)
│   └── management/commands/seed_superadmin.py # Ensure global super_admin assignment exists
├── library/
│   ├── api.py                         # Apply Scoped RBAC + add verify/visibility/pages/media/split/merge/flag/revisions/rollback
│   ├── schemas.py                     # New schemas for split, merge, flag, visibility, pages, revisions
│   └── services.py                    # Transactional split/merge/flag/verify/visibility + Revision + AuditLog hooks
└── tests/
    ├── test_rbac_and_audit.py         # NEW: Scoped RBAC, inheritance, expiry, instant revocation, AuditLog immutability
    ├── test_chunk_editorial_ops.py    # NEW: Split, merge (soft-archive), flag, optimistic concurrency, Revision & rollback
    ├── test_studio_auth_and_visibility.py # NEW: Session login/logout/me, Super-Admin-only visibility, scoped media preview
    └── (update existing Slice 002–003 staff fixtures to assign explicit roles / superuser)

apps/web/
├── next.config.ts                     # Same-origin rewrites for /api/* and /study-media/* -> http://api:8000
├── package.json                       # Add tailwindcss, react-markdown, remark-gfm, remark-math, rehype-katex, katex, lucide-react
└── src/
    ├── lib/
    │   ├── api.ts                     # Typed Studio fetch client (cookies + X-CSRFToken + RFC 7807 errors)
    │   └── types.ts                   # TypeScript interfaces matching Studio API contracts
    ├── components/studio/
    │   ├── StudioShell.tsx            # Authenticated nav rail, user badge, role pills, sign-out
    │   ├── MarkdownMathPreview.tsx    # Live KaTeX + Devanagari GFM preview (graceful math error fallback)
    │   ├── ReferencePageViewer.tsx    # Optional BookPage image viewer with prev/next & zoom controls
    │   ├── ChunkSplitModal.tsx        # Visual chunk splitter (line/offset picker + live dual preview)
    │   ├── MetadataDrawer.tsx         # Structured keywords, Hinglish aliases, concepts, tags, Auto-Enrich
    │   └── RevisionHistoryDrawer.tsx  # Append-only version timeline + diff summary + 1-click rollback
    └── app/studio/
        ├── layout.tsx                 # Studio layout with auth guard + Noto Sans Devanagari & Inter fonts
        ├── login/page.tsx             # Staff Sign-In page
        ├── page.tsx                   # Studio Dashboard & Scoped Book Library
        ├── import/page.tsx            # Visual Structured Book Importer (.md/.json/.zip)
        ├── books/[bookId]/page.tsx    # V1 Verification Workspace
        └── admin/
            ├── users/page.tsx         # Super Admin Users & Scoped Role Assignments UI
            └── audit/page.tsx         # Super Admin Append-Only Audit Log UI
```
