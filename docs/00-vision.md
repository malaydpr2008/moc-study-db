# 00 · Vision

## 1. Purpose
Build an independently maintained **Study Material Database, Public Library & API** that turns raw educational books into structured, searchable, curriculum-aligned knowledge—empowers a non-technical team of subject experts to craft high-quality **readymade guided courses**—and delivers them directly to students via a **Public Web Library (PWA)**, a **Mobile App with offline caching**, and an **Open API** (so `malay-online-classes` does not need to be touched or overloaded).

## 2. Two-Tier Knowledge Model

| Layer | Name | Audience | Content Nature |
|---|---|---|---|
| **V1** | **Structured Source Library** | Editors, researchers, search & public API (for open-licensed books) | Pre-extracted structured books (Markdown/JSON bundles) imported into verified text, split by chapter & topic, enriched with search-friendly metadata and page citations. |
| **V2** | **Curated Guided Courses** | `malay-online-classes`, Shreeji Tutorials, mobile apps, and public API consumers | Readymade, pedagogy-first guided courses assembled and refined from V1 by non-technical domain experts, reviewed and published as versioned snapshots. |

### Why Separate V1 and V2?
- **V1 is faithful to the source book** (exact text, page numbers, citations, diagrams).
- **V2 is faithful to the learner** (simplified explanations, formulas, worked examples, common mistakes, bilingual clarity, checkpoints).
- Re-importing or fixing a book in V1 **never overwrites** human-authored courses in V2.

## 3. Core Principles
1. **Zero coupling to `malay-online-classes`:** Built in its own repository, own Postgres database (`moc_study_db`), own deployment stack. Any consumer integrates strictly via HTTP API.
2. **Non-technical team first:** Subject experts and reviewers work in a clean web Studio UI with structured chapter/topic verification, drag-and-drop course assembly, and one-click review/publish—never raw JSON or terminal commands.
3. **Owner-controlled governance:** Super Admin (owner) controls all authorities, roles, subject scopes, publishing approvals, and API access tiers.
4. **Bilingual & Indian-script native:** First-class support for English, Hindi (Devanagari), Sanskrit, and Romanized Hinglish across ingestion, rendering (KaTeX + Devanagari), and search.
5. **Open by default, safe by design:** Anyone can browse the public library or consume the public API (with attribution and rate limits), while copyrighted source books remain `internal_only` in V1 until transformed into original V2 courses.
6. **Offline-first & power-cut resilient:** Public pages and immutable course bundles are edge-cached (with optional static R2 mirroring) and downloadable into a local offline database (IndexedDB in Web PWA, SQLite + FTS5 in Mobile App) so students never lose access during home-server power cuts.

## 4. Non-Goals (Out of Scope for This Service)
- Raw PDF OCR and document-to-Markdown conversion (handled by a separate external conversion pipeline).
- Video hosting/streaming, live classes, comments, or institute/fee management (those belong to `malay-online-classes`).
- Selling courses or handling payments.
