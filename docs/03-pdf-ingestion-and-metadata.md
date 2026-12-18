# 03 · Structured Content Ingestion & Metadata Pipeline

> **Scope Boundary:** Raw PDF OCR and document-to-Markdown conversion live outside `moc-study-db` in a separate conversion tool. `moc-study-db` ingests clean, pre-extracted structured content (Markdown, JSON, or content bundles with optional figures/page anchors).

## 1. End-to-End V1 Ingestion Flow

```mermaid
flowchart LR
  A[1. Import Bundle / Markdown<br/>SHA-256 dedupe] --> B[2. Validate & Parse<br/>Manifest · Anchors · Media]
  B --> C[3. Structure & Split<br/>Chapters · Topics · Figures]
  C --> D[4. Metadata Enrichment<br/>Taxonomy · Keywords · Summary]
  D --> E[5. Human Verification<br/>Studio Review & Edit]
  E --> F[6. Index & Publish V1<br/>FTS + pg_trgm + pgvector]
```

## 2. Stage Details

### Stage 1: Upload / Import & Register
- Operator imports a pre-cleaned Markdown file, JSON document, or structured content bundle (`.zip` / folder containing `manifest.json`, chapter/book Markdown with `<!-- pNNNN -->` page anchors, and optional figure assets) via CLI or Studio API.
- Operator sets minimal book details: Title, Board/Class/Subject, Language (`eng`, `hin`, `hin+eng`, `san`), and **License / Visibility** (`public_open` vs `internal_only`).
- SHA-256 checksums deduplicate imported assets in `MediaAsset` and make re-imports idempotent.

### Stage 2: Validate, Normalize & Ingest Media
Runs in Celery (`default` queue):
- Validates `manifest.json` / Markdown structure and page anchors (`<!-- pNNNN -->`).
- Preserves Markdown tables, inline/display LaTeX math (`$...$`, `$$...$$`), and Devanagari text intact.
- Registers bundled diagrams/figures into `MediaAsset(kind="cropped_figure" | "diagram")` with SHA-256 deduplication and rewrites relative figure links to canonical media URLs.

### Stage 3: Chapter & Topic Splitting
- **Pass 1 (Deterministic):** Use explicit manifest structure or Markdown heading hierarchy (`#`, `##`, `###`) + numbered section patterns (`1.1`, `अध्याय 2`, `Exercise 4.2`) to create `BookChapter` and `TopicChunk` records with `page_start` / `page_end` derived from `<!-- pNNNN -->` anchors.
- **Pass 2 (Operator Adjustment in Studio):** Operator can merge two chunks, split a chunk at any heading/paragraph, or reassign a chunk to another chapter with 1 click.

### Stage 4: Metadata Generation (Search-Friendly by Design)
Every `TopicChunk` receives structured metadata—seeded automatically (heuristics + optional LLM assist with human sign-off) and editable in Studio:

| Field | Example | Purpose |
|---|---|---|
| `taxonomy_nodes` | `CBSE → Class 10 → Mathematics → Quadratic Equations` | Faceted browsing & filtering |
| `keywords` | `["quadratic formula", "discriminant", "roots", "द्विघात समीकरण"]` | Exact & bilingual search recall |
| `concepts` | `["factorisation", "completing the square"]` | Prerequisite & related-topic linking |
| `summary_en` / `summary_hi` | 2–3 line plain-language summary | Search snippets & course-builder preview |
| `content_signals` | `has_formulas: true`, `has_examples: true`, `has_exercises: true`, `diagram_count: 2` | Filter for "topics with worked examples" |
| `difficulty` | `foundational` / `standard` / `advanced` | Guided course sequencing |
| `page_start` / `page_end` | `73` – `78` | Verifiable source citation |

### Stage 5: Human Verification Queue (Quality Gate)
A `TopicChunk` cannot become `verified` until:
1. Content formatting (headings, tables, LaTeX math, Devanagari text, and figure links) is reviewed in Studio.
2. Required metadata (`taxonomy_nodes`, `title`, `language`, `page_start/end`) is filled.
3. Operator clicks **Mark Verified** (recorded with `verified_by` and `verified_at`).

### Stage 6: Hybrid Search Indexing
On verification (async `default` Celery queue):
- Update Postgres `tsvector` (`simple` + `unaccent` over title, heading path, keywords, summary, and body).
- Compute 384-dim `pgvector` embedding (`multilingual-e5-small`) for semantic EN/HI similarity and cross-book topic discovery.

---

## 3. Handling Copyright & Visibility Safely
- **Rule:** Every `SourceBook` defaults to `visibility = internal_only` unless explicitly marked `public_open` with a valid open license (`ncert_oer`, `public_domain`, `cc_by`, `cc_by_sa`, `own_original`).
- `internal_only` books are searchable **only inside Studio** by authorized Subject Experts so they can study reference material and author original V2 courses—never returned by public `/api/v1/` endpoints.
- Automated integration tests enforce that no `internal_only` book, page, figure, or chunk ever appears in public API responses or search results.
