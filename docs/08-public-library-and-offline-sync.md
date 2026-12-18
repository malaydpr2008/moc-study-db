# 08 · Public Library, Mobile App & Offline Power-Cut Resilience

Because `malay-online-classes` is already full-featured and we want zero extra load on it, `moc-study-db` provides its own **Public Study Library (Web PWA)** and is designed from day one for a **Mobile App** with **offline course caching**—so students can keep studying seamlessly even during home-server power cuts or weak mobile networks.

---

## 1. Two-Layer Power-Cut Resilience

```mermaid
flowchart TB
  subgraph HomeServer["Home Server (Subject to Power Cuts)"]
    API[Django API] -->|On V2 Publish| R2[(Optional Cloudflare R2<br/>Immutable Bundles & Media<br/>100% Uptime)]
  end

  subgraph Edge["Cloudflare Edge"]
    CF[Edge Cache<br/>s-maxage + stale-if-error=7d]
  end

  subgraph Devices["Student Devices (100% Offline Capable)"]
    PWA[Public Library Web PWA<br/>Service Worker + IndexedDB]
    APP[Mobile App - React Native/Expo<br/>Local SQLite + FTS5 + Cached Figures]
  end

  API -->|Tunnel| CF
  CF --> PWA
  CF --> APP
  R2 -.->|Direct CDN Fallback| PWA
  R2 -.->|Direct CDN Fallback| APP
```

### Layer 1: Survive Home-Server Power Cuts (Zero Downtime for Readers)
1. **Cloudflare Edge Caching with `stale-if-error`:**
   - All public library pages (Next.js SSG/ISR) and public `GET` API endpoints emit:
     `Cache-Control: public, s-maxage=3600, stale-while-revalidate=86400, stale-if-error=604800`
   - Immutable published course bundles (`?v=3`) emit:
     `Cache-Control: public, max-age=86400, s-maxage=2592000, immutable`
   - If the home server loses power, Cloudflare continues serving cached public pages and course bundles from edge.
2. **Static Bundle Mirror (Cloudflare R2 — Optional, Zero Egress Cost):**
   - Whenever a V2 `CourseSnapshot` (or open V1 book) is published, a Celery task generates a self-contained bundle (`course-v3.json.gz` + referenced SHA-256 figures) and mirrors it to **Cloudflare R2** (10 GB free tier, \$0 egress).
   - Both the Web PWA and Mobile App can fetch published bundles from the CDN mirror even during multi-day home-server outages. Only *writes* (Studio editing, content imports) wait for home-server power.

### Layer 2: Survive Offline Devices (Local Offline Database)
1. **Web Public Library PWA (`apps/web`, Next.js):**
   - Students tap **"Save for Offline"** on any V2 Guided Course or open V1 Book/Chapter.
   - Stored locally in **IndexedDB (Dexie.js)** + **Cache Storage** (for diagrams, KaTeX fonts, and app shell).
   - Works offline in Android/iOS/desktop browsers and supports "Add to Home Screen".
2. **Mobile App (`apps/mobile`, React Native / Expo):**
   - Uses an embedded **SQLite** database (`expo-sqlite`) with **FTS5 full-text search** enabled locally.
   - Downloaded courses and books are stored in local SQLite tables + local filesystem for SHA-256-deduplicated diagrams.
   - Students can browse, read formulas/worked examples, and **search inside downloaded courses completely offline**.

---

## 2. Offline Bundle & Delta Sync API

Because V2 courses are immutable versioned snapshots (`CourseSnapshot`) and figures are content-addressed (`sha256`), offline sync is simple, fast, and bandwidth-friendly:

### A. Check for Updates (Delta Manifest)
`POST /api/v2/sync/manifest`
```json
// Request: what the student's device currently has
{
  "courses": [
    {"slug": "class-10-quadratic-equations", "version": 2},
    {"slug": "class-10-light-reflection", "version": 1}
  ]
}

// Response: only what changed (tiny payload, < 1 KB)
{
  "updates": [
    {
      "slug": "class-10-quadratic-equations",
      "latest_version": 3,
      "bundle_url": "/api/v2/courses/class-10-quadratic-equations/bundle?v=3",
      "size_bytes": 184320,
      "sha256": "..."
    }
  ],
  "up_to_date": ["class-10-light-reflection"],
  "removed": []
}
```

### B. Download Self-Contained Bundle
- `GET /api/v2/courses/{slug}/bundle?v={version}`
  - Returns the complete `CourseSnapshot` (metadata, modules, study units, typed blocks, citations) + a `media_manifest` listing every referenced figure (`sha256`, `url`, `size_bytes`).
  - Client checks its local media cache by `sha256` and downloads **only missing figures** (automatic deduplication across courses).
  - Supports `Accept-Encoding: gzip, br` (a full 15-unit guided course with math/text compresses to ~100–300 KB).
- `GET /api/v1/books/{slug}/bundle?chapters=1,2,3`
  - Same offline packaging for `public_open` V1 books (full book or per-chapter download so students on limited mobile data can download one chapter at a time).

### C. Storage & UX Rules for Offline Devices
- **Show exact download size** before tapping Download (e.g., *"Download Course · 1.4 MB"*).
- **Resumable figure downloads** with progress bar; a partially downloaded course stays readable for already-fetched units and resumes cleanly on reconnect.
- **Storage manager** in both PWA and Mobile App: shows total space used, "Check for Updates", and 1-tap "Remove Download".

---

## 3. Public Library Web UI Routes (`apps/web`)

The same Next.js app cleanly separates public reading from staff authoring:

| Route | Audience | Features |
|---|---|---|
| `/` | Public | Clean bilingual (EN/HI) home with instant `< 20ms` search bar, Board/Class/Subject cards, Featured V2 Guided Courses |
| `/explore` | Public | Faceted catalog (V2 Guided Courses + Open V1 Books) with Hinglish/EN/HI hybrid search |
| `/courses/[slug]` | Public | V2 Guided Course reader: TOC, typed blocks (formulas, worked examples, takeaways, checkpoints), **Save for Offline** button, printable view |
| `/books/[slug]` | Public | Open V1 Book reader: chapter/topic navigation, page citations, **Save Chapter Offline** |
| `/offline` | Public | Student's downloaded courses/books manager (works with zero internet) |
| `/developers` | Public | API documentation, licensing, rate limits, API key portal |
| `/studio/*` | Staff / Admin | Non-technical V1 PDF verification, V2 course builder, review queue, Super Admin RBAC panel |
