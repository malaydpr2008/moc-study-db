# Phase 0 Research: Metadata Enrichment & Hybrid Search API

**Feature**: `003-metadata-hybrid-search` | **Date**: 2026-12-18

---

## 1. Weighted Bilingual FTS (`simple` + `unaccent`) inside PostgreSQL

- **Decision**: Compute and persist `TopicChunk.search_vector` using PostgreSQL's `simple` text-search configuration wrapped with an `IMMUTABLE` `moc_unaccent(text)` SQL wrapper (or Python-normalized `unaccent` before `to_tsvector('simple', ...)`), with explicit `setweight` tiers:
  - **Weight `A` (1.0)**: `title_en`, `title_hi`, `metadata.keywords`, `search_aliases`
  - **Weight `B` (0.4)**: `heading_path`, `metadata.concepts`, `metadata.syllabus_codes`
  - **Weight `C` (0.2)**: `metadata.summary_en`, `metadata.summary_hi`
  - **Weight `D` (0.1)**: `body_markdown` (stripped of Markdown syntax/URLs)
- **Rationale**: PostgreSQL's `english` stemmer mangles Devanagari and Romanized Hinglish tokens, whereas `simple` preserves Devanagari words, syllabus codes (`CBSE-10-M-04`), and Hinglish verbatim. Applying `unaccent` handles diacritics cleanly. Using `ts_rank_cd` or `ts_rank` with `{0.1, 0.2, 0.4, 1.0}` guarantees title/keyword/alias matches always outrank body-only mentions.
- **Alternatives considered**:
  - `english` dictionary: Rejected because it breaks Hindi/Hinglish and syllabus code tokenization.
  - External search engine (Meilisearch/Typesense): Deferred behind `SearchBackend` ABC so Postgres handles up to 500K–1M rows with zero extra RAM-hungry containers on the home server.

---

## 2. Fast Typo-Tolerant Typeahead (`< 20ms` p95 on 50K rows)

- **Decision**: Add a denormalized `suggest_text` (`TextField`, indexed with a **partial GIN `gin_trgm_ops` index** `WHERE visibility = 'public_open' AND status = 'verified'`) combining `title_en`, `title_hi`, `keywords`, and `search_aliases`, plus a **partial `varchar_pattern_ops` / `text_pattern_ops` B-tree prefix index** on lowercased `title_en` and `title_hi` (or `suggest_prefix`). Execute `/api/v1/search/suggest` strictly against this narrow projection (never touching `body_markdown`, `blocks`, or `embedding`), with Redis read-through caching (`ttl = 5 min`, keyed by normalized query + filters + cache generation).
- **Rationale**: On 50,000 rows, scanning `body_markdown` or running vector inference exceeds 20ms. A partial `gin_trgm_ops` index on `suggest_text` scoped to `public_open` + `verified` rows keeps index size compact in Postgres shared buffers, supports 1–2 character typos (`quadratc`, `trignometry`, `dwighat`) via `%` / `word_similarity` / `similarity`, and delivers `< 10ms` uncached and `< 2ms` Redis-cached p95 latency.
- **Alternatives considered**:
  - Full-table trigram scan across `title_en || title_hi || array_to_string(search_aliases, ' ')` without a materialized column: Rejected because expression indexes on `array_to_string` are not `IMMUTABLE` in PostgreSQL without a custom wrapper function, and maintaining `suggest_text` on save is simpler, clearer, and Django-migration friendly.

---

## 3. Partial `pgvector` HNSW Index + Iterative Scans (pgvector 0.8+)

- **Decision**: Create a **partial HNSW index** (`HnswIndex` with `vector_cosine_ops`, `m=16`, `ef_construction=64`) on `TopicChunk.embedding` with condition `Q(visibility="public_open", status="verified", embedding__isnull=False)`. Inside filtered semantic/hybrid queries, run `SET LOCAL hnsw.iterative_scan = relaxed_order;` inside `transaction.atomic()` before ordering by `CosineDistance("embedding", query_vector)` and fetching top-50 candidates.
- **Rationale**:
  1. **Security**: `internal_only` and unverified rows are physically absent from the public HNSW index.
  2. **Latency & Recall**: Combined with denormalized filter columns (`board_id`, `class_level_id`, `subject_id`, `language`, `has_formulas`, `has_examples`, `difficulty`, `tag_slugs`), `hnsw.iterative_scan = relaxed_order` prevents post-filtering starvation on selective queries (e.g., *Class 10 + Mathematics + Hindi + has_formulas*) without falling back to a full sequential scan.
- **Alternatives considered**:
  - Unfiltered HNSW index: Rejected because `internal_only` rows would reside in the public vector graph and cause wasted hops/leakage risk.
  - IVFFlat index: Rejected because IVFFlat requires manual `ANALYZE`/re-training as data grows and has worse recall-vs-latency on 50K–500K rows.

---

## 4. Hybrid Fusion (Reciprocal Rank Fusion — RRF) & Graceful Degradation

- **Decision**: Implement `PostgresHybridSearchBackend` behind an abstract `SearchBackend` base class:
  - `mode=keyword`: Weighted FTS (`search_vector`) + `pg_trgm` fallback/boost on `suggest_text`.
  - `mode=semantic`: `pgvector` cosine distance over partial HNSW index (`iterative_scan = relaxed_order`).
  - `mode=hybrid` (default for multi-word queries; single-word queries default to `keyword` unless `mode=hybrid` is explicitly requested): Fetch top-50 lexical candidates (`rank_lexical`) + top-50 semantic candidates (`rank_semantic`), merge with `score = 1 / (60 + rank_lexical) + 1 / (60 + rank_semantic)`.
  - If a query's semantic search returns 0 candidates (e.g., embeddings not yet computed), gracefully return lexical candidates without error.
  - Compute **single-round-trip facet counts** (`subjects`, `classes`, `boards`, `languages`, `scope`) via conditional SQL aggregation over the filtered candidate set (cached in Redis alongside normalized results for 10 min, busted via a Redis cache-generation counter on publish/verify/visibility change).
- **Rationale**: Matches `docs/07-search-architecture.md` verbatim, keeps p95 `< 100ms` on 50K rows, and provides a zero-rewrite escape hatch if Meilisearch/Typesense is ever added.

---

## 5. Pluggable CPU-Native Embedding Provider (`multilingual-e5-small`)

- **Decision**: Define `EmbeddingProvider` interface (`embed_document(text) -> list[float]`, `embed_query(text) -> list[float]`, `dimensions = 384`) with two built-in implementations controlled by `EMBEDDING_PROVIDER` env var:
  1. `onnx` (`FastEmbedProvider`): Uses `fastembed` (`onnxruntime` on CPU, `intfloat/multilingual-e5-small`, 384-dim, ~120MB quantized ONNX, zero PyTorch dependency), prepending E5's `"passage: "` for documents and `"query: "` for queries, L2-normalized.
  2. `deterministic` (`DeterministicEmbeddingProvider`): Pure-Python L2-normalized 384-dim feature-hashing vector over Unicode word + character 3-grams (supports English, Devanagari, and Hinglish tokens with cosine similarity proportional to lexical/subword overlap; `< 0.5ms`, zero downloads). Default in `pytest` and offline dev when `fastembed` is not enabled.
- **Query Embedding Cache**: Cache `embed_query(normalized_query)` in Redis (`key = moc_study_db:qemb:v1:<provider>:<sha256>`, `ttl = 86400s` / 24h) so repeated queries skip CPU inference completely.
- **Rationale**: Satisfies Clarification #2 (Option A): small CPU-only Docker footprint, real multilingual EN/HI semantic embeddings in production/staging, and fast deterministic offline tests without downloading 120MB+ weights on every CI run.

---

## 6. Deterministic Automated Metadata Enrichment & Devanagari → Hinglish Transliteration

- **Decision**: Implement pure-Python, zero-external-API metadata enrichment in `apps/api/library/enrichment/`:
  - **`transliterate.py`**: Deterministic Devanagari-to-Romanized-Hinglish transliterator handling vowels, matras, consonants, halant/virama (`्`), anusvara (`ं` → `n`/`m`), chandrabindu (`ँ`), nukta variants (`क़/ख़/ग़/ज़/ड़/ढ़/फ़`), and common Indian phonetic spelling variants (e.g., `द्विघात समीकरण` → `["dvighat samikaran", "dwighat samikaran"]`, `प्रकाश परावर्तन` → `["prakash paravartan", "prakash pravartan"]`). Strips LaTeX commands (`\frac`, `$...$`) and punctuation before transliterating.
  - **`metadata.py`**: Extracts bilingual `keywords` (top TF/heading/bold-term phrases, stopword-filtered for EN + HI), `concepts` (subheading/definition terms), `summary_en` / `summary_hi` (first 2 clean prose sentences capped at ~240 chars, stripping Markdown/LaTeX noise), `content_signals` (`has_formulas`, `has_examples`, `has_exercises`, `diagram_count`), `syllabus_codes` (from taxonomy node `code`s + regex patterns like `CBSE-10-M-04`), and default `difficulty` (`standard` if unset).
  - **Manual Override Preservation**: Store a `manual_overrides` list inside `TopicChunk.metadata["_manual_overrides"]` (e.g., `["keywords", "search_aliases", "summary_en"]`). Whenever staff PATCH metadata via Studio endpoints, edited fields are recorded in `_manual_overrides`. Automated re-enrichment skips fields present in `_manual_overrides` unless `force=True`.
- **Rationale**: Fast, deterministic, offline-capable, zero-OCR, zero paid-API dependency, and directly fulfills FR-001, FR-002, FR-003, and SC-007.

---

## 7. Cursor Pagination, Language Resolution & Edge Caching

- **Decision**:
  - **Cursor Pagination**: Base64url-encoded JSON cursor (`{"o": offset}` for score-ranked search results or `{"s": sort_key, "id": uuid}` for deterministic book listings). Invalid/tampered cursors raise `HttpError(400, "Invalid cursor.")` → RFC 7807 `application/problem+json`.
  - **Language Resolution**: Reuse `core.i18n.resolve_requested_lang` and `localize_pair` (from Slice 001) across `/api/v1/books`, `/api/v1/books/{slug}`, `/api/v1/books/{slug}/chapters/{chapter_slug}`, `/api/v1/topics/{id}`, `/api/v1/search/suggest`, and `/api/v1/search`.
  - **Caching Headers**: Reuse `core.caching.EdgeCachingMiddleware`:
    - Public catalog reads (`/api/v1/taxonomy`, `/api/v1/tags`, `/api/v1/books*`, `/api/v1/topics*`): default `Cache-Control: public, s-maxage=3600, stale-while-revalidate=86400, stale-if-error=604800` + strong `ETag` + `304 Not Modified` + `X-Content-License: <book.license>` on book/chapter/topic endpoints.
    - Public search endpoints (`/api/v1/search`, `/api/v1/search/suggest`): `Cache-Control: public, s-maxage=300, stale-while-revalidate=3600, stale-if-error=604800` + strong `ETag`.
    - Studio endpoints (`/api/studio/*`): `Cache-Control: private, no-store` (no `ETag`).
- **Rationale**: Zero duplication with Slice 001/002 `core/caching.py` and `core/i18n.py`; full compliance with Constitution Principle V and `docs/05-api-and-caching.md`.
