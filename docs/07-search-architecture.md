# 07 · Search Architecture & Performance Design

Search is the primary way both **non-technical V2 course authors** and **external/internal API consumers** (`malay-online-classes`, mobile apps, public developers) discover study material. This document specifies how search stays fast (`< 100ms` p95 full search, `< 20ms` p95 typeahead), accurate across **English, Hindi (Devanagari), and Hinglish**, and scalable to 500,000+ topic chunks.

---

## 1. Three-Engine Hybrid Retrieval (Inside PostgreSQL)

| Signal | Engine / Index | Handles |
|---|---|---|
| **Exact & Phrase** | Weighted `tsvector` (`simple` + `unaccent`) + **GIN index** | Exact terms, syllabus codes (`CBSE-10-M-04`), chapter/topic names, formulas |
| **Typo & Prefix** | `pg_trgm` **GIN index** on `title`, `keywords`, `search_aliases` | Misspellings (`trignometry`, `quadratc`), instant autocomplete |
| **Semantic & Cross-Lingual** | `pgvector` **HNSW index** (`multilingual-e5-small`, 384-dim) | Meaning-based queries (*"how to find roots"* → *Quadratic Formula*) and cross-language queries (English query finding Hindi notes) |

### Weighted Field Ranking (`setweight`)
Every `TopicChunk` and `CuratedCourse` maintains a weighted `search_vector`:
- **Weight `A` (1.0):** `title_en`, `title_hi`, `metadata.keywords`, `search_aliases` (Hinglish)
- **Weight `B` (0.4):** `heading_path`, `metadata.concepts`, `syllabus_codes`
- **Weight `C` (0.2):** `summary_en`, `summary_hi`
- **Weight `D` (0.1):** `body_markdown`

This guarantees a topic *about* "Quadratic Equations" always outranks a chapter that only mentions it in passing.

### Hybrid Fusion (Reciprocal Rank Fusion — RRF)
When `mode=hybrid` (the default for `q` with ≥ 2 words):
1. Fetch top-50 candidates from weighted FTS + `pg_trgm` (`rank_lexical`).
2. Fetch top-50 candidates from `pgvector` cosine distance (`rank_semantic`).
3. Merge via RRF (`k = 60`):
   `score = 1 / (60 + rank_lexical) + 1 / (60 + rank_semantic)`
4. Apply a small deterministic boost (+10%) for `v2` published curated courses when `scope=all` and no explicit preference is set.

---

## 2. Eliminating the `pgvector` + Filter Bottleneck

Joining many-to-many taxonomy tables during an HNSW vector scan causes severe latency and incomplete results (the classic post-filtering problem). We eliminate this with three rules:

1. **Denormalized Primary Filter Columns** on both `TopicChunk` and `CuratedCourse`:
   - `visibility` (`public_open` | `internal_only`), `status`, `language`
   - `board_id`, `class_level_id`, `subject_id` (UUIDs pointing to primary `TaxonomyNode`s, kept in sync on save alongside the full `taxonomy_nodes` M2M)
   - `has_formulas` (bool), `has_examples` (bool), `difficulty`
2. **Targeted Indexes:**
   - **Composite B-tree:** `(visibility, status, language, subject_id, class_level_id)`
   - **GIN on JSONB:** `metadata jsonb_path_ops` (for fast `@>` metadata filters)
   - **GIN on Arrays:** `search_aliases`, `tag_slugs`
   - **HNSW Partial Indexes:** Separate HNSW index scoped to `WHERE visibility = 'public_open' AND status = 'verified'` (V1) and `WHERE visibility = 'public_open' AND status = 'published'` (V2), so public vector search never scans drafts or `internal_only` copyrighted books.
3. **`pgvector` 0.8+ Iterative Index Scans:**
   - Execute filtered vector queries with `SET LOCAL hnsw.iterative_scan = relaxed_order;` inside the transaction so heavily filtered queries (e.g., *Class 10 + Physics + Hindi + has_formulas*) always return full top-K results without falling back to a full table scan.

---

## 3. Hinglish & Bilingual Recall (`search_aliases`)

Indian learners regularly type Romanized Hindi (*Hinglish*) to search Devanagari study material (e.g., `"dwighat samikaran"`, `"prakash pravartan"`, `"rasayanik abhikriya"`).
- During Stage 5 (Metadata Enrichment), Hindi titles and keywords are automatically transliterated into Romanized phonetic variants and stored in `search_aliases` (editable by staff in Studio).
- `search_aliases` is indexed at **Weight A** in `search_vector` and included in the `pg_trgm` trigram index—making Hinglish queries work out of the box with typo tolerance.

---

## 4. Fast Typeahead vs. Full Search

| Endpoint | Target p95 | What It Queries | Response Shape |
|---|---|---|---|
| `GET /api/v1/search/suggest?q=...` | **< 20 ms** | `pg_trgm` + prefix index on titles, keywords & `search_aliases` only (no body scan, no vector embedding) + Redis cache | Top 8 compact items: `{id, slug, kind, title, breadcrumb}` |
| `GET /api/v1/search?q=...` | **< 100 ms** | Weighted FTS + `pg_trgm` + optional `pgvector` RRF + Redis/Cloudflare cache | Compact cards (never full `body_markdown`/`blocks`), `ts_headline` highlighted snippets, cursor, and facet counts |

### Compact Search Response Shape
```json
{
  "query": "quadratic formula",
  "mode": "hybrid",
  "next_cursor": "eyJzY29yZSI6MC4wMzF9",
  "facets": {
    "subjects": [{"slug": "mathematics", "name": "Mathematics", "count": 42}],
    "classes": [{"slug": "class-10", "name": "Class 10", "count": 28}],
    "scope": {"v1": 31, "v2": 11}
  },
  "items": [
    {
      "id": "uuid",
      "scope": "v2",
      "slug": "class-10-quadratic-equations",
      "title": "Quadratic Equations — Complete Guided Course",
      "breadcrumb": ["CBSE", "Class 10", "Mathematics"],
      "snippet": "Use the <mark>quadratic formula</mark> x = (-b ± √D)/2a when factorisation...",
      "language": "bilingual",
      "badges": {"has_formulas": true, "has_examples": true},
      "score": 0.0321
    }
  ]
}
```
- **Why compact cards:** Keeps search responses `< 15 KB` instead of megabytes of raw Markdown/JSON blocks. Clients fetch full content only when the user opens a specific `/api/v1/topics/{id}` or `/api/v2/courses/{slug}/units/{unit_slug}`.

---

## 5. Query Caching & Zero-Rewrite Upgrade Path

1. **Query Embedding Cache (Redis):** Computing an embedding for a query string (`multilingual-e5-small` on CPU takes ~15–25 ms) is cached in Redis by normalized query hash (`ttl = 24h`), so popular student searches skip CPU inference completely.
2. **Result Cache:** Normalized query + facet combinations are cached in Redis (`ttl = 10 min`, busted on publish) and at Cloudflare edge (`s-maxage = 300`, `stale-while-revalidate = 3600`).
3. **`SearchBackend` Abstraction (Escape Hatch):**
   - All search endpoints call a single Python interface `SearchBackend.search(query, filters)` and `SearchBackend.suggest(query, filters)`.
   - Default implementation: `PostgresHybridSearchBackend` (easily handles 500K–1M topic chunks on the home server with zero extra RAM-hungry daemons).
   - If scale ever exceeds Postgres comfort, swap in **Meilisearch** or **Typesense** behind `SearchBackend` with **zero breaking changes** to API endpoints or consumers.

---

## 6. Performance Acceptance Gates (Verified in Slice 003)
- Synthetic benchmark with **50,000 `TopicChunk` rows** + **2,000 `CuratedCourse` rows**:
  - `GET /api/v1/search/suggest`: p95 `< 20 ms`
  - `GET /api/v1/search` (keyword + facets): p95 `< 60 ms`
  - `GET /api/v1/search` (hybrid + facets, warm embedding cache): p95 `< 100 ms`
  - Zero `internal_only` rows leaked across all modes (`keyword`, `semantic`, `hybrid`, `suggest`).
