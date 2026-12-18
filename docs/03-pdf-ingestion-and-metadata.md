# 03 · PDF Ingestion, Structuring & Metadata Pipeline

## 1. End-to-End V1 Ingestion Flow

```mermaid
flowchart LR
  A[1. Upload PDF<br/>SHA-256 dedupe] --> B[2. Page Extraction<br/>Exact / GlyphMap / 3-Pass OCR]
  B --> C[3. Cleanup<br/>Headers · Footers · Page #s]
  C --> D[4. Structure & Split<br/>Chapters · Topics · Figures]
  D --> E[5. Metadata Enrichment<br/>Taxonomy · Keywords · Summary]
  E --> F[6. Human Verification<br/>Split-screen PDF + Flagged Words]
  F --> G[7. Index & Publish V1<br/>FTS + pg_trgm + pgvector]
```

## 2. Stage Details

### Stage 1: Upload & Register
- Operator uploads a PDF (or imports a pre-cleaned Markdown file from `N:\` `doc-convert`) and enters minimal book details: Title, Board/Class/Subject, Language (`eng`, `hin`, `hin+eng`, `san`), and **License / Visibility** (`public_open` vs `internal_only`).
- SHA-256 hash checks for duplicates before storing in `MediaAsset`.

### Stage 2: Page-Level Extraction (Vendored `N:\` Engine)
Runs in Celery (`ocr` queue, concurrency 1) using our vendored `packages/doc-extractor`:
- **Never force OCR first:** Each page is automatically routed:
  1. **Embedded clean text** → exact extraction via PyMuPDF.
  2. **Garbled legacy Indian font** → exact decoding via `glyph_decoder.py` + `glyphmaps/`.
  3. **Scanned/photographed page** → image preprocessing + 3-pass Tesseract voting (`Devanagari.traineddata` for Hindi/Sanskrit, `eng.traineddata` for English).
- Outputs per-page `raw_markdown`, page PNG (for verification UI), and `flagged_words` (disagreements between OCR passes).
- **Resumable in parts:** Large books (500–1500 pages) can be processed in 50-page chunks so failures or restarts never lose completed work.

### Stage 3: Textbook Cleanup (Extended Beyond Novels)
Building on `stage_clean.py`:
- Strip repeating running headers, footers, watermarks, and page numbers while keeping `<!-- pNNNN -->` anchors.
- Rejoin hyphenated words across line/page breaks (English) and preserve Devanagari matra/danda integrity (Hindi).
- **Textbook-specific additions:**
  - Detect and preserve Markdown tables.
  - Detect inline/display math expressions and normalize to LaTeX (`$...$`, `$$...$$`).
  - Crop embedded diagrams/figures via PyMuPDF bounding boxes into `MediaAsset(kind="cropped_figure")` and insert figure placeholders with page references.

### Stage 4: Chapter & Topic Splitting
- **Pass 1 (Deterministic):** Use PDF outline/bookmarks (TOC) + font-size/bold heading heuristics + numbered section patterns (`1.1`, `अध्याय 2`, `Exercise 4.2`) to propose `BookChapter` and `TopicChunk` boundaries.
- **Pass 2 (Operator Adjustment in Studio):** Operator can merge two chunks, split a chunk at any heading/paragraph, or reassign a chunk to another chapter with 1 click.

### Stage 5: Metadata Generation (Search-Friendly by Design)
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

### Stage 6: Human Verification Queue (Quality Gate)
A `TopicChunk` cannot become `verified` until:
1. All `flagged_words` on its constituent pages are resolved (accept OCR, edit text, or ignore).
2. Required metadata (`taxonomy_nodes`, `title`, `language`, `page_start/end`) is filled.
3. Operator clicks **Mark Verified** (recorded with `verified_by` and `verified_at`).

### Stage 7: Hybrid Search Indexing
On verification (async `default` Celery queue):
- Update Postgres `tsvector` (`simple` + `unaccent` over title, heading path, keywords, summary, and body).
- Compute 384-dim `pgvector` embedding (`multilingual-e5-small`) for semantic EN/HI similarity and cross-book topic discovery.

---

## 3. Handling Copyright & Visibility Safely
- **Rule:** Every `SourceBook` defaults to `visibility = internal_only` unless explicitly marked `public_open` with a valid open license (`ncert_oer`, `public_domain`, `cc_by`, `cc_by_sa`, `own_original`).
- `internal_only` books are searchable **only inside Studio** by authorized Subject Experts so they can study reference material and author original V2 courses—never returned by public `/api/v1/` endpoints.
- Automated integration tests enforce that no `internal_only` book, page, figure, or chunk ever appears in public API responses or search results.
