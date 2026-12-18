# Data Model: Metadata Enrichment & Hybrid Search API

**Feature**: `003-metadata-hybrid-search` | **Date**: 2026-12-18

---

## 1. Existing Models Extended (Slice 002 → Slice 003)

`TopicChunk` and `SourceBook` already exist in `apps/api/library/models.py` with denormalized filter columns (`visibility`, `board_id`, `class_level_id`, `subject_id`, `difficulty`, `has_formulas`, `has_examples`), `search_aliases`, `search_vector` (`SearchVectorField`), and `embedding` (`VectorField(dimensions=384)`).

Slice 003 adds **two denormalized search-acceleration columns** and **targeted PostgreSQL search indexes** in `apps/api/library/migrations/0002_search_indexes_and_enrichment.py`:

### `TopicChunk` Additions

| Field | Type | Default | Purpose |
|---|---|---|---|
| `suggest_text` | `TextField(blank=True, default="")` | `""` | Denormalized concatenation of `title_en`, `title_hi`, `metadata.keywords`, and `search_aliases` used exclusively by `pg_trgm` typeahead and typo-tolerant matching (never includes `body_markdown`). |
| `tag_slugs` | `ArrayField(CharField(max_length=128), default=list, blank=True)` | `[]` | Denormalized array of active `Tag.slug` values synced from `TopicChunk.tags` M2M for zero-join tag filtering during HNSW and FTS queries. |

### `TopicChunk.metadata` Structured Schema (JSONB)

```json
{
  "keywords": ["quadratic formula", "discriminant", "द्विघात समीकरण"],
  "concepts": ["factorisation", "completing the square"],
  "summary_en": "Explains how to solve quadratic equations using the quadratic formula...",
  "summary_hi": "द्विघात समीकरणों को सूत्र द्वारा हल करने की विधि...",
  "syllabus_codes": ["CBSE-10-M-04"],
  "content_signals": {
    "has_formulas": true,
    "has_examples": true,
    "has_exercises": true,
    "diagram_count": 2
  },
  "_manual_overrides": ["keywords", "search_aliases"]
}
```

- `_manual_overrides` is internal editorial tracking (stripped from public `/api/v1/*` responses, visible in `/api/studio/*`).
- When staff override a field via `PATCH /api/studio/chunks/{id}/metadata`, that field name is added to `_manual_overrides`.
- Automated re-enrichment (`enrich_topic_chunk(..., force=False)`) skips any field listed in `_manual_overrides`; `force=True` clears `_manual_overrides` and recomputes all fields.

---

## 2. Targeted PostgreSQL Indexes (`library/migrations/0002_search_indexes_and_enrichment.py`)

| Index Name | Table | Type / Opclass | Columns / Predicate | Purpose |
|---|---|---|---|---|
| `idx_chunk_search_vector_gin` | `library_topicchunk` | `GIN` | `search_vector` | Weighted bilingual FTS (`A/B/C/D`) |
| `idx_chunk_suggest_trgm_pub` | `library_topicchunk` | `GIN (gin_trgm_ops)` | `suggest_text` `WHERE visibility = 'public_open' AND status = 'verified'` | `< 20ms` public typo-tolerant typeahead & fuzzy matching |
| `idx_chunk_aliases_gin` | `library_topicchunk` | `GIN` | `search_aliases` | Fast array containment on Hinglish aliases |
| `idx_chunk_tag_slugs_gin` | `library_topicchunk` | `GIN` | `tag_slugs` | Zero-join tag filtering (`@>` / `&&`) |
| `idx_chunk_metadata_path_gin` | `library_topicchunk` | `GIN (jsonb_path_ops)` | `metadata` | Fast JSONB containment filters (`@>`) |
| `idx_chunk_embedding_hnsw_pub` | `library_topicchunk` | `HNSW (vector_cosine_ops, m=16, ef_construction=64)` | `embedding` `WHERE visibility = 'public_open' AND status = 'verified' AND embedding IS NOT NULL` | Public-only semantic & hybrid search; physically excludes `internal_only` and unverified rows |

> **Existing indexes retained from Slice 002**:
> - `idx_chunk_vis_st_lang_sub_cls` — Composite B-tree on `(visibility, status, language, subject_id, class_level_id)`
> - `idx_book_vis_st_lang` — Composite B-tree on `(visibility, status, primary_lang)`
> - `chk_sourcebook_copyright_internal_only` — DB `CheckConstraint` preventing `copyrighted_internal` + `public_open`

---

## 3. QuerySet & Visibility Rules

### Public Visibility Rules (Strict Security Boundary)

- **`SourceBook.objects.public_verified()`**:
  ```python
  filter(visibility="public_open", status="verified")
  ```
- **`TopicChunk.objects.public_verified()`**:
  ```python
  filter(
      visibility="public_open",
      status="verified",
      book__visibility="public_open",
      book__status="verified",
  )
  ```
  *(Note: Slice 002's `TopicChunkQuerySet.public_verified()` is tightened to also assert `book__visibility="public_open"` and `book__status="verified"` so even a transient desync or unverified book can never leak a chunk publicly — matching Clarification #1 Option A.)*

---

## 4. State Transitions & Side Effects

| Trigger | Synchronous / Async | Side Effects |
|---|---|---|
| Book import completes (`execute_import_job`) | Inline during import job | Runs `enrich_topic_chunk(chunk, force=False)` on every created/updated chunk (populating keywords, Hinglish `search_aliases`, summaries, `content_signals`, `suggest_text`, `search_vector`). |
| Staff updates metadata (`PATCH /api/studio/chunks/{id}/metadata`) | Synchronous | Updates requested metadata/aliases/tags/taxonomy, records edited keys in `_manual_overrides`, syncs `tag_slugs` & denormalized taxonomy IDs, refreshes `suggest_text` & `search_vector`, increments `version += 1`, and if `status == "verified"`, enqueues `index_topic_chunk` (embedding refresh) and bumps public search cache generation. |
| Staff verifies a chunk (`POST /api/studio/chunks/{id}/verify`) | Sync status + Sync/Async index | Validates required fields (`title`, `language`, `body_markdown`), sets `status = "verified"`, refreshes `suggest_text` + `search_vector`, computes/stores 384-dim `embedding` (sync if `sync=true` or fast deterministic provider, else via Celery `index_topic_chunk` task), and bumps public search cache generation. |
| Book visibility downgraded (`public_open` → `internal_only`) or status changed off `verified` | Synchronous | `sync_book_denormalized_fields(book)` propagates `visibility` to all chunks and immediately bumps the Redis public search cache generation so cached public search/suggest results are invalidated instantly. |

---

## 5. Redis Keyspace Layout (Isolated under `KEY_PREFIX = "moc_study_db"`)

| Key Pattern | TTL | Purpose |
|---|---|---|
| `search:gen` | Persistent (int, default `1`) | Monotonic generation counter bumped on verify/unverify/visibility change to invalidate stale public search & suggest caches in O(1). |
| `qemb:v1:<provider>:<sha256>` | `86400s` (24h) | Cached 384-dim float vector for normalized query strings. |
| `suggest:v1:<gen>:<sha256>` | `300s` (5m) | Cached compact typeahead suggestion payload. |
| `search:v1:<gen>:<sha256>` | `600s` (10m) | Cached compact search results + facet counts. |
