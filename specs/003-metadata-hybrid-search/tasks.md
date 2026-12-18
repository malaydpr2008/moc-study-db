# Tasks: Metadata Enrichment & Hybrid Search API (Slice 003)

**Input**: Design documents from `/specs/003-metadata-hybrid-search/`
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/public-v1-api.md`, `quickstart.md`

**Tests**: Included per Slice 003 acceptance gates (Constitution Principle III & V require automated zero-leakage security regression tests and a 50K-row performance benchmark gate).

**Organization**: Tasks are grouped by phase and user story so each story can be implemented and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Maps to user story in `spec.md` (`[US1]`–`[US5]`)
- All file paths are relative to the repository root (`z:\moc-study-db`)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Configure optional CPU ONNX embeddings extra, settings, and package scaffolding

- [ ] T001 Add optional `embeddings = ["fastembed>=0.4,<1.0"]` extra (zero PyTorch/OCR dependencies) in `apps/api/pyproject.toml`
- [ ] T002 Add `EMBEDDING_PROVIDER` (default `"deterministic"` in tests/dev, `"onnx"` in prod/staging), `EMBEDDING_MODEL_NAME` (`"intfloat/multilingual-e5-small"`), and `EMBEDDING_DIMENSIONS = 384` settings in `apps/api/config/settings.py`
- [ ] T003 [P] Create package `__init__.py` files for `apps/api/library/enrichment/__init__.py` and `apps/api/library/search/__init__.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core database schema, PostgreSQL search indexes, caching/pagination utilities, and pluggable `EmbeddingProvider` + `SearchBackend` interfaces required by all user stories

**⚠️ CRITICAL**: No user story implementation can begin until this phase is complete.

- [ ] T004 Extend `TopicChunk` (`suggest_text = TextField(blank=True, default="")`, `tag_slugs = ArrayField(CharField(max_length=128), default=list, blank=True)`), add `SourceBookQuerySet.public_verified()` (`visibility="public_open", status="verified"`), and tighten `TopicChunkQuerySet.public_verified()` (`visibility="public_open", status="verified", book__visibility="public_open", book__status="verified"`) in `apps/api/library/models.py`
- [ ] T005 Create migration `apps/api/library/migrations/0002_search_indexes_and_enrichment.py` adding `suggest_text`, `tag_slugs`, and PostgreSQL indexes: `idx_chunk_search_vector_gin` (GIN on `search_vector`), `idx_chunk_suggest_trgm_pub` (partial GIN `gin_trgm_ops` on `suggest_text` `WHERE visibility = 'public_open' AND status = 'verified'`), `idx_chunk_aliases_gin` (GIN on `search_aliases`), `idx_chunk_tag_slugs_gin` (GIN on `tag_slugs`), `idx_chunk_metadata_path_gin` (GIN `jsonb_path_ops` on `metadata`), and `idx_chunk_embedding_hnsw_pub` (partial HNSW `vector_cosine_ops` with `m=16, ef_construction=64` on `embedding` `WHERE visibility = 'public_open' AND status = 'verified' AND embedding IS NOT NULL`), and apply via `manage.py migrate`
- [ ] T006 [P] Implement base64url cursor pagination helpers (`encode_cursor`, `decode_cursor`, raising `HttpError(400, "Invalid cursor.")` on malformed/tampered cursors) in `apps/api/core/pagination.py`
- [ ] T007 [P] Extend `apps/api/core/caching.py` with `SEARCH_CACHE_CONTROL` (`"public, s-maxage=300, stale-while-revalidate=3600, stale-if-error=604800"`) and Redis search cache generation helpers (`get_search_cache_generation`, `bump_search_cache_generation` using `search:gen` key)
- [ ] T008 [P] Implement `EmbeddingProvider` ABC (`embed_document`, `embed_query`, `dimensions=384`), `DeterministicEmbeddingProvider` (384-dim L2-normalized Unicode word + char-3gram hashing), `FastEmbedProvider` (CPU ONNX `intfloat/multilingual-e5-small` with `"passage: "` / `"query: "` prefixes), `get_embedding_provider()` factory, and Redis query-embedding cache (`qemb:v1:<provider>:<sha256>`, TTL `86400s`) in `apps/api/library/search/embeddings.py`
- [ ] T009 [P] Define pluggable `SearchBackend` ABC (`search`, `suggest`, `related`) and typed request/response dataclasses (`SearchFilters`, `SearchCard`, `SuggestItem`, `FacetCounts`, `SearchResultPage`) in `apps/api/library/search/base.py`

**Checkpoint**: Foundation ready — schema migrated, indexes created, caching/pagination/embedding/search contracts in place.

---

## Phase 3: User Story 1 - Automated Metadata Enrichment & Editorial Override (Priority: P1) 🎯 MVP

**Goal**: Automatically extract bilingual keywords, concepts, Romanized Hinglish `search_aliases`, plain-language summaries, `content_signals`, syllabus codes, and default difficulty on import/enrichment; preserve manual staff overrides unless forced; refresh weighted `search_vector`, `suggest_text`, and `embedding` on verification.

**Independent Test**: Import EN + HI topics, assert automated metadata and Hinglish aliases are populated, PATCH manual overrides via `/api/studio/chunks/{id}/metadata`, re-run `/enrich` (`force=false`) and confirm overrides survive, then call `/verify` and assert `search_vector`, `suggest_text`, and 384-dim `embedding` are populated.

- [ ] T010 [P] [US1] Implement deterministic Devanagari-to-Romanized-Hinglish transliterator (handling vowels, matras, halant, anusvara, nukta, LaTeX/punctuation stripping, and phonetic variants like `dvighat`/`dwighat`) in `apps/api/library/enrichment/transliterate.py`
- [ ] T011 [US1] Implement automated bilingual metadata extractor (`extract_chunk_metadata`, `enrich_topic_chunk(chunk, force=False)`) extracting `keywords`, `concepts`, `search_aliases`, `summary_en`/`summary_hi`, `content_signals` (`has_formulas`, `has_examples`, `has_exercises`, `diagram_count`), `syllabus_codes`, and default `difficulty`, while preserving fields listed in `metadata["_manual_overrides"]` unless `force=True` in `apps/api/library/enrichment/metadata.py`
- [ ] T012 [US1] Implement weighted `A/B/C/D` `search_vector` builder (`simple` + `unaccent`), `suggest_text` builder (`title_en`, `title_hi`, `keywords`, `search_aliases`), `tag_slugs` sync, and `index_topic_chunk_record(chunk, compute_embedding=True)` in `apps/api/library/search/indexing.py`
- [ ] T013 [US1] Wire automated `enrich_topic_chunk` into `execute_import_job` in `apps/api/library/ingestion/pipeline.py` and extend `apps/api/library/services.py` with `override_chunk_metadata`, `verify_topic_chunk`, and `bump_search_cache_generation()` on visibility/status changes
- [ ] T014 [P] [US1] Add Celery tasks `index_topic_chunk` and `enrich_book_chunks` on the `default` queue in `apps/api/library/tasks.py`
- [ ] T015 [US1] Add Studio metadata override, enrichment, and verification schemas (`ChunkMetadataPatchIn`, `EnrichRequestIn`, `VerifyChunkIn`, `BookEnrichOut`) in `apps/api/library/schemas.py` and endpoints (`PATCH /api/studio/chunks/{chunk_id}/metadata`, `POST /api/studio/chunks/{chunk_id}/enrich`, `POST /api/studio/chunks/{chunk_id}/verify`, `POST /api/studio/books/{book_id}/enrich`) in `apps/api/library/api.py`
- [ ] T016 [P] [US1] Write automated tests for Devanagari→Hinglish transliteration, automated metadata extraction, manual override preservation, and weighted search indexing + Redis query-embedding cache in `apps/api/tests/test_enrichment.py` and `apps/api/tests/test_search_indexing.py`

**Checkpoint**: US1 complete — topics are automatically enriched on import, editable with override protection in Studio, and indexed on verification.

---

## Phase 4: User Story 2 - Unified Bilingual & Hinglish Hybrid Search with Security Isolation (Priority: P1)

**Goal**: Deliver `PostgresHybridSearchBackend` (weighted FTS + `pg_trgm` typo tolerance + partial HNSW `pgvector` iterative scans + RRF fusion + single-round-trip facets + Redis result cache) and public `GET /api/v1/search` with compact cards, highlighted snippets, cursor pagination, and zero leakage of `internal_only`/unverified content.

**Independent Test**: Execute `GET /api/v1/search` across `keyword`, `semantic`, and `hybrid` modes with EN, HI, Hinglish, and misspelled queries + filters (`board`, `class_level`, `subject`, `lang`, `tags`, `difficulty`, `has_formulas`, `has_examples`, `scope`), verifying compact payloads (`< 15 KB`, no `body_markdown`/`blocks`), facet counts, cursor pagination, and zero restricted leakage.

- [ ] T017 [US2] Implement `PostgresHybridSearchBackend.search()` (weighted FTS + `pg_trgm` lexical candidates, partial HNSW cosine candidates with `SET LOCAL hnsw.iterative_scan = relaxed_order` inside `transaction.atomic()`, RRF `k=60` fusion, graceful degradation when embeddings are missing, `ts_headline` `<mark>` snippets, single-round-trip SQL facet counts, `scope=v1|v2|all` forward-compatibility, and Redis result caching under `search:v1:<gen>:<sha256>` TTL `600s`) in `apps/api/library/search/postgres.py`
- [ ] T018 [P] [US2] Define public search response schemas (`SearchCardBadgesOut`, `SearchResultCardOut`, `FacetBucketOut`, `LanguageFacetOut`, `ScopeFacetOut`, `SearchFacetsOut`, `SearchResponseOut`) strictly omitting `body_markdown` and `blocks` in `apps/api/library/public_schemas.py`
- [ ] T019 [US2] Implement `GET /api/v1/search` endpoint (setting `SEARCH_CACHE_CONTROL`, deterministic `lang` fallback, cursor validation, and delegating to `get_search_backend()`) in `apps/api/library/public_api.py` and mount the public router under `/v1` in `apps/api/core/api.py`
- [ ] T020 [P] [US2] Write integration tests covering EN/HI/Hinglish/typo search, weighted title-over-body ranking, filters, facets, cursor pagination + invalid cursor `400` RFC 7807, `scope=v2` empty compatibility, and `< 15 KB` compact card payloads in `apps/api/tests/test_public_search_api.py`

**Checkpoint**: US2 complete — unified bilingual/Hinglish hybrid search live at `/api/v1/search`.

---

## Phase 5: User Story 3 - Instant Typeahead Suggestions (Priority: P1)

**Goal**: Deliver `< 20ms` typo-tolerant typeahead suggestions (`GET /api/v1/search/suggest`) querying only `suggest_text` via the partial `pg_trgm` GIN index + Redis cache, returning compact `{id, slug, kind, title, breadcrumb}` items strictly scoped to `public_open` + `verified` records.

**Independent Test**: Query `GET /api/v1/search/suggest` with EN prefixes (`"quad"`), typos (`"quadratc"`), Devanagari (`"द्विघा"`), Hinglish (`"dwigh"`), short queries (`"a"` → `[]`), and restricted-title prefixes, verifying compact shape, breadcrumbs, caching headers, and zero restricted leakage.

- [ ] T021 [US3] Implement `PostgresHybridSearchBackend.suggest()` (querying only `suggest_text` via partial `pg_trgm` index + prefix match, short-circuiting `len(q) < 2`, Redis caching under `suggest:v1:<gen>:<sha256>` TTL `300s`, and building curriculum breadcrumbs) in `apps/api/library/search/postgres.py`
- [ ] T022 [US3] Add `SuggestItemOut` and `SuggestResponseOut` schemas in `apps/api/library/public_schemas.py` and `GET /api/v1/search/suggest` endpoint (with `SEARCH_CACHE_CONTROL`) in `apps/api/library/public_api.py`
- [ ] T023 [P] [US3] Add typeahead suggestion tests (EN, HI, Hinglish, typos, short-query empty response, limit clamping, breadcrumbs, and caching headers) to `apps/api/tests/test_public_search_api.py`

**Checkpoint**: US3 complete — instant typeahead live at `/api/v1/search/suggest`.

---

## Phase 6: User Story 4 - Public V1 Study Library Browsing & Related Topics (Priority: P2)

**Goal**: Expose public V1 read endpoints (`/api/v1/books`, `/api/v1/books/{slug}`, `/api/v1/books/{slug}/chapters/{chapter_slug}`, `/api/v1/topics/{id}`, `/api/v1/topics/{id}/related`) strictly for `public_open` + `verified` books and `verified` chunks, with deterministic `?lang=en|hi` / `Accept-Language` fallback, `X-Content-License` header, Cloudflare `Cache-Control`, and strong `ETag` (`304 Not Modified`).

**Independent Test**: Browse `/api/v1/taxonomy` → `/api/v1/tags` → `/api/v1/books` → `/api/v1/books/{slug}` → `/api/v1/books/{slug}/chapters/{chapter_slug}` → `/api/v1/topics/{id}` → `/api/v1/topics/{id}/related`, confirming language fallback, `X-Content-License`, `ETag` `304`, stripped `_manual_overrides`, and `404` RFC 7807 for `internal_only` or unverified resources.

- [ ] T024 [US4] Implement `PostgresHybridSearchBackend.related()` (top-N semantically similar `public_open` + `verified` topics via partial HNSW cosine distance excluding self, with lexical fallback when source embedding is null) in `apps/api/library/search/postgres.py`
- [ ] T025 [P] [US4] Add public library schemas (`PublicBookCardOut`, `PublicBookListOut`, `PublicChapterSummaryOut`, `PublicBookDetailOut`, `PublicTopicSummaryOut`, `PublicChapterDetailOut`, `PublicTopicDetailOut`, `RelatedTopicsResponseOut`) in `apps/api/library/public_schemas.py`
- [ ] T026 [US4] Implement `GET /api/v1/books`, `GET /api/v1/books/{slug}`, `GET /api/v1/books/{slug}/chapters/{chapter_slug}`, `GET /api/v1/topics/{id}`, and `GET /api/v1/topics/{id}/related` (enforcing `public_verified()`, stripping internal `_manual_overrides`, setting `X-Content-License`, and supporting `?lang=en|hi` + `Accept-Language` fallback) in `apps/api/library/public_api.py`
- [ ] T027 [P] [US4] Write integration tests for public taxonomy/tags/books/chapters/topics/related endpoints, language fallback (`fallback: true/false`), `X-Content-License`, `Cache-Control`, and `ETag` `304 Not Modified` in `apps/api/tests/test_public_library_api.py`

**Checkpoint**: US4 complete — full public V1 study library browsing & related-topic navigation live.

---

## Phase 7: User Story 5 - Private Studio Search for Editorial Staff (Priority: P2)

**Goal**: Allow authenticated editorial staff to search across *all* books and topics (`internal_only`, `draft`, `needs_review`, `verified`, `archived`) via `GET /api/studio/search` with non-cacheable `Cache-Control: private, no-store` headers.

**Independent Test**: Authenticate as staff, query `GET /api/studio/search` for terms in `internal_only` and `draft` topics with `visibility` and `status` filters, confirm results include restricted items with `Cache-Control: private, no-store`, and confirm unauthenticated calls return `401` RFC 7807.

- [ ] T028 [US5] Extend `PostgresHybridSearchBackend.search(..., include_internal=False, visibility=None, status=None)` to support unfiltered/explicit visibility & status search (bypassing public Redis cache when `include_internal=True`) in `apps/api/library/search/postgres.py`
- [ ] T029 [US5] Add `StudioSearchCardOut` and `StudioSearchResponseOut` schemas in `apps/api/library/schemas.py` and `GET /api/studio/search` endpoint in `apps/api/library/api.py`
- [ ] T030 [P] [US5] Write integration tests for `/api/studio/search`, `/api/studio/chunks/{id}/metadata`, `/enrich`, `/verify`, `/api/studio/books/{id}/enrich`, `401` unauthenticated rejection, and `Cache-Control: private, no-store` in `apps/api/tests/test_studio_search_and_enrichment.py`

**Checkpoint**: US5 complete — editorial staff can search and enrich all internal and draft content safely.

---

## Phase 8: Security Gate, 50K-Row Benchmark & Polish

**Purpose**: Verify Constitution Principles III & V hard gates (zero-leakage security regression suite + 50,000-row p95 performance benchmark) and run full lint/test/OpenAPI verification

- [ ] T031 [P] Write dedicated zero-leakage security regression test suite proving `internal_only` books, unverified `draft`/`needs_review`/`archived` chunks, and chunks belonging to unverified `public_open` books NEVER leak across `GET /api/v1/search` (`keyword`, `semantic`, `hybrid`), `GET /api/v1/search/suggest`, facet counts, `GET /api/v1/books*`, `GET /api/v1/topics/{id}`, `GET /api/v1/topics/{id}/related`, or after live visibility downgrade + cache bust in `apps/api/tests/test_search_security_isolation.py`
- [ ] T032 Implement 50,000-row synthetic catalog benchmark management command (`--rows 50000 --iterations 30 --cleanup`) verifying p95 `< 20ms` for `/api/v1/search/suggest`, p95 `< 60ms` for keyword `/api/v1/search`, p95 `< 100ms` for hybrid `/api/v1/search` (warm query-embedding cache), and zero `internal_only` leakage in `apps/api/library/management/commands/benchmark_search.py`
- [ ] T033 Run full validation gate: `ruff format --check`, `ruff check`, full `pytest` suite (including zero-OCR assertion), live OpenAPI `/api/schema` check confirming all `/api/v1/*` and `/api/studio/*` routes, and `manage.py benchmark_search --rows 50000 --iterations 30 --cleanup` per `specs/003-metadata-hybrid-search/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: T001–T003 — no dependencies.
- **Phase 2 (Foundational)**: T004–T009 — depends on Phase 1; **blocks** all user stories.
- **Phase 3 (US1 — Enrichment & Indexing)**: T010–T016 — depends on Phase 2.
- **Phase 4 (US2 — Public Hybrid Search)**: T017–T020 — depends on Phase 2 (and uses T012 indexing helpers in tests).
- **Phase 5 (US3 — Instant Typeahead)**: T021–T023 — depends on Phase 2 + T019 router setup.
- **Phase 6 (US4 — Public Library & Related)**: T024–T027 — depends on Phase 2 + T019 router setup.
- **Phase 7 (US5 — Studio Search)**: T028–T030 — depends on T017 (`PostgresHybridSearchBackend`).
- **Phase 8 (Security, Benchmark & Polish)**: T031–T033 — depends on Phases 3–7.

### Parallel Opportunities

- Phase 2: T006 (`pagination.py`), T007 (`caching.py`), T008 (`embeddings.py`), and T009 (`base.py`) can all run in parallel after T004–T005.
- Phase 3: T010 (`transliterate.py`) and T014 (`tasks.py`) can run in parallel.
- Phases 4–6: T018/T025 (`public_schemas.py`) and tests (T020, T023, T027) can run in parallel with backend/endpoint tasks on separate files.
- Phase 8: T031 (`test_search_security_isolation.py`) and T032 (`benchmark_search.py`) can be written in parallel before running T033.

---

## Implementation Strategy

1. **MVP First**: Complete Phases 1–3 (Setup + Foundational + US1 Enrichment/Indexing) to establish enriched, indexed EN/HI content.
2. **Core Discovery**: Complete Phases 4–5 (US2 Hybrid Search + US3 Typeahead) to deliver the core `/api/v1/search*` surface.
3. **Full V1 Surface & Studio**: Complete Phases 6–7 (US4 Public Library Browsing/Related + US5 Studio Search).
4. **Hard Gates**: Execute Phase 8 (Zero-Leakage Security Gate + 50K-Row Benchmark Gate + full pytest & ruff).
