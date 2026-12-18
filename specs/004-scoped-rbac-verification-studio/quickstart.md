# Quickstart Validation Guide: Slice 004 — Scoped RBAC, Audit Log & V1 Verification Studio UI

**Feature**: `004-scoped-rbac-verification-studio`  
**Date**: 2026-12-18

---

## Prerequisites

- Docker Desktop running with the `moc-study-db` dev stack (`infra/docker/compose.dev.yml`).
- Migrations applied (including `accounts.0002_rbac_auditlog` and `core.0001_revision`).
- Super Admin seeded (`manage.py seed_superadmin`) and CBSE/RBSE taxonomy seeded (`manage.py seed_taxonomy`).

---

## 1. Apply Migrations & Restart Services

```powershell
docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py migrate
docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py seed_superadmin
docker compose -f infra/docker/compose.dev.yml exec -T api python manage.py seed_taxonomy
docker compose -f infra/docker/compose.dev.yml restart api worker-default web
```

---

## 2. Automated Backend Verification (Pytest + Ruff)

Run the full automated test suite (Slices 001–004, including Scoped RBAC, instant revocation, append-only AuditLog & Revision, chunk split/merge, optimistic concurrency, and zero-leakage security regression tests):

```powershell
docker compose -f infra/docker/compose.dev.yml exec -T api ruff check --select F,W,I,UP .
docker compose -f infra/docker/compose.dev.yml exec -T api pytest
```

**Expected Outcome**: All tests pass with 0 failures and 0 lint errors.

---

## 3. Frontend Build & Typecheck Verification (`apps/web`)

```powershell
docker compose -f infra/docker/compose.dev.yml exec -T web npm run build
```

**Expected Outcome**: Zero TypeScript or Next.js build errors; all `/studio/*` routes compile cleanly.

---

## 4. End-to-End Non-Technical Studio Gate (Browser Walkthrough)

1. **Super Admin RBAC Setup**:
   - Open `http://localhost:3000/studio/login` and sign in as the seeded Super Admin.
   - Navigate to `/studio/admin/users`: create a new staff account (`operator_sci@example.com`).
   - Confirm that signing in as `operator_sci@example.com` shows **0 books** (least privilege by default).
   - Back as Super Admin, grant `operator_sci@example.com` the **Ingestion Operator** role scoped to `CBSE -> Class 10 -> Science`.
2. **Non-Technical Import & Verification (Zero Terminal)**:
   - Sign in as `operator_sci@example.com` at `/studio/login`.
   - Open `/studio/import`, upload a bilingual Markdown/JSON/ZIP book bundle tagged `cbse-10-sci`, and confirm import progress finishes cleanly with `visibility = internal_only`.
   - Click **Open Verification Workspace** (`/studio/books/[bookId]`):
     - Edit a topic chunk with inline/block LaTeX (`$E = mc^2$`, `$$\frac{-b \pm \sqrt{b^2-4ac}}{2a}$$`) and Devanagari Hindi (`द्विघात समीकरण`) and verify the live preview renders math and Devanagari accurately.
     - Use **Split Chunk** to divide a topic into two ordered chunks; verify both appear contiguously.
     - Use **Merge with Next** to re-combine two adjacent chunks; verify the absorbed chunk is archived cleanly.
     - Open **Metadata**, add a Hinglish alias (`prakash paravartan`) and keyword, save, then click **Auto-Enrich** and confirm manual edits are preserved.
     - Open **Revision History** and click **Restore** on a previous version; verify a new incremented version is created without deleting history.
     - Click **Mark Verified** on the topic chunk and **Mark Book Verified** on the book.
3. **Super Admin Visibility Publish, Audit Log & Instant Revocation**:
   - Sign in as Super Admin, toggle the verified book's visibility to `public_open` (confirming it immediately appears in `/api/v1/search`), and inspect `/studio/admin/audit` to confirm all sensitive actions (`user.created`, `rbac.scope.granted`, `book.imported`, `chunk.split`, `chunk.merged`, `chunk.rolled_back`, `chunk.verified`, `book.verified`, `book.visibility_changed`) are logged read-only.
   - Revoke `operator_sci@example.com`'s scope assignment in `/studio/admin/users`; confirm their very next Studio request is immediately denied (`403`).
