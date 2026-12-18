# Feature Specification: Metadata Enrichment & Hybrid Search API

**Feature Branch**: `003-metadata-hybrid-search`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "Slice 003: Metadata Enrichment & Hybrid Search API (/api/v1/) — automated metadata extraction (keywords, Hinglish search_aliases, summaries, content_signals, syllabus tags) + manual override endpoints; SearchBackend abstraction with weighted full-text search, typo tolerance, semantic/cross-lingual search, and hybrid fusion; public V1 browsing and search endpoints with compact cards, snippets, facet counts, cursor pagination, and edge caching; security isolation proving internal_only and unverified rows never leak; and 50K-row performance verification gate."

## Clarifications

### Session 2026-12-18

- Q: Should public book browsing (`GET /api/v1/books` and `GET /api/v1/books/{slug}`) expose a `public_open` book as soon as it has at least one `verified` topic chunk, or only after the entire book itself is marked `verified`? → A: Only expose books with `visibility = public_open` AND `book.status = verified` (and within them, only `verified` topic chunks).
- Q: How should the system generate 384-dimensional multilingual semantic embeddings on the CPU-only home server and in local development/automated tests? → A: Use a pluggable embedding provider with lightweight CPU-native neural inference (`multilingual-e5-small`) for production/staging and a fast deterministic zero-download provider for automated tests and offline development.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Automated Metadata Enrichment & Editorial Override (Priority: P1)

When structured textbooks and topics are imported into the library, the system automatically extracts search-ready metadata for every topic—including bilingual keywords, Romanized Hinglish phonetic aliases for Hindi/Devanagari terms, plain-language summaries, content signals (formulas, worked examples, exercises, diagram counts), and syllabus tags—while allowing editorial staff to review, override, and re-enrich metadata without losing manual corrections.

**Why this priority**: High-recall bilingual and Hinglish search depends on rich, consistent metadata on every topic. Automating extraction removes tedious manual tagging for non-technical staff while preserving human editorial control.

**Independent Test**: Can be fully tested by importing an English and a Hindi topic, verifying that automated enrichment populates keywords, Hinglish aliases, summaries, and content signals, overriding a keyword/alias via the editorial endpoint, and confirming the override persists and updates search discoverability.

**Acceptance Scenarios**:

1. **Given** a newly imported English topic containing mathematical formulas, a worked example, and a figure, **When** metadata enrichment runs, **Then** the topic receives extracted keywords, a concise plain-language summary, accurate content signals (`has_formulas`, `has_examples`, `diagram_count`), and syllabus/taxonomy associations.
2. **Given** a Hindi (Devanagari) topic titled `"द्विघात समीकरण"` (Quadratic Equations), **When** metadata enrichment runs, **Then** the system automatically generates Romanized Hinglish search aliases (e.g., `"dwighat samikaran"`, `"dvighat samikaran"`) alongside Devanagari keywords so learners typing in Latin script can discover it.
3. **Given** an editorial staff member manually edits a topic's keywords, search aliases, summary, difficulty, or tags, **When** the update is saved, **Then** the manual overrides are persisted, the topic's search representation is refreshed, and subsequent automated re-enrichment does not silently overwrite manually edited fields unless explicitly forced.
4. **Given** a topic transitions to `verified` status, **When** verification completes, **Then** its search index representation and semantic meaning representation are automatically updated so it becomes immediately discoverable in public search (if its book is `public_open`).

---

### User Story 2 - Unified Bilingual & Hinglish Hybrid Search with Security Isolation (Priority: P1)

Learners, educators, and external consumer applications can search verified public study material using English, Hindi (Devanagari), or Romanized Hinglish queries, combining exact term matching, typo tolerance, and meaning-based cross-lingual discovery, with faceted filtering, highlighted snippets, and strict exclusion of internal or unverified material.

**Why this priority**: Unified search is the primary discovery surface for both public learners and future course authors, and enforcing the `internal_only` / unverified security boundary is a non-negotiable licensing requirement.

**Independent Test**: Can be fully tested by populating verified public topics (English and Hindi), unverified draft topics, and `internal_only` copyrighted topics, then executing keyword, semantic, and hybrid searches with filters and verifying relevance ranking, facet counts, compact card payloads, and zero leakage of restricted items.

**Acceptance Scenarios**:

1. **Given** verified public topics in English and Hindi, **When** a learner searches with an exact term, a misspelled term (e.g., `"quadratc"`, `"trignometry"`), or a Hinglish query (e.g., `"dwighat samikaran"`), **Then** relevant verified public topics are returned ranked by relevance with highlighted matching snippets and compact card metadata (never full topic body text).
2. **Given** a multi-word conceptual or cross-lingual query (e.g., `"how to find roots of a second degree equation"`), **When** searched in hybrid or semantic mode, **Then** conceptually matching verified public topics (including cross-lingual matches) are returned alongside exact matches.
3. **Given** search filters are applied (board, class level, subject, language, tags, difficulty, formulas, examples, or scope), **When** the search executes, **Then** only matching verified public items are returned, along with accurate single-round-trip facet counts and a cursor for fetching the next page.
4. **Given** the library contains copyrighted `internal_only` books and unverified `draft` or `needs_review` topics containing the exact search term, **When** any public search is executed in `keyword`, `semantic`, or `hybrid` mode, **Then** zero `internal_only` or non-verified items appear in the results or affect facet counts.

---

### User Story 3 - Instant Typeahead Suggestions (Priority: P1)

As a learner types the first few characters of a query in English, Hindi, or Hinglish, the system returns instant, typo-tolerant autocomplete suggestions with curriculum breadcrumbs so they can jump straight to a matching topic or book.

**Why this priority**: Fast typeahead (`< 20ms` p95) is a core user-experience and performance gate for the public study library and mobile clients.

**Independent Test**: Can be fully tested by sending partial prefixes and misspelled prefixes (English, Devanagari, and Hinglish) to the suggestion endpoint and confirming compact suggestion items with breadcrumbs are returned rapidly with zero restricted content.

**Acceptance Scenarios**:

1. **Given** verified public topics exist for Class 10 Mathematics, **When** a learner types `"quad"` or `"dwigh"`, **Then** the suggestion endpoint returns up to the requested limit (default 8) of compact items containing identifier, slug, kind, localized title, and curriculum breadcrumb.
2. **Given** an `internal_only` book or unverified draft topic has a title starting with `"quad"`, **When** a public learner requests suggestions for `"quad"`, **Then** the restricted item is never suggested.

---

### User Story 4 - Public V1 Study Library Browsing & Related Topics (Priority: P2)

Public study applications and external consumers can browse the curriculum taxonomy tree, active tags, verified public books, book chapters, full verified topic details (with Markdown, structured blocks, figure references, metadata, and page citations), and semantically related verified topics, with deterministic bilingual language fallback and edge-caching headers.

**Why this priority**: After discovering a topic via search or browsing by class/subject, learners need clean read endpoints to inspect full study material and navigate to related topics, with resilient caching to survive home-server outages.

**Independent Test**: Can be fully tested by navigating from the taxonomy tree → filtered book list → book detail with chapter outline → chapter topics → full topic detail → related topics, verifying language fallback (`en`/`hi`), caching/validation headers, and 404/exclusion for `internal_only` or unverified resources.

**Acceptance Scenarios**:

1. **Given** a public taxonomy tree (boards, class levels, subjects) and active tags, **When** a client queries the public taxonomy or tags endpoints (optionally filtered by kind or parent), **Then** the ordered curriculum hierarchy or active tags are returned with localized names and caching headers.
2. **Given** verified `public_open` books and `internal_only` books exist, **When** a client browses books, book details, chapter topics, or a specific topic by ID, **Then** only `public_open` verified content is accessible, and requesting an `internal_only` or unverified book/topic returns a not-found error.
3. **Given** a bilingual topic exists with English and Hindi titles/summaries (or only one language), **When** a client requests it with `?lang=hi` (or `Accept-Language: hi`), **Then** the Hindi content is returned when present, or the available fallback language is returned with an explicit `fallback: true` indicator.
4. **Given** a verified public topic has a semantic representation, **When** a client requests related topics for it, **Then** top-N semantically similar verified public topics (excluding the topic itself and excluding all `internal_only` or unverified topics) are returned as compact cards.
5. **Given** a client sends a conditional request with a previously received `ETag` (`If-None-Match`), **When** the underlying resource has not changed, **Then** the system returns `304 Not Modified` alongside public edge-caching headers (`s-maxage`, `stale-while-revalidate`, `stale-if-error`).

---

### User Story 5 - Private Studio Search for Editorial Staff (Priority: P2)

Authorized editorial staff can search across *all* books and topics inside the private editorial workspace—including `internal_only` copyrighted reference books and unverified drafts—so they can locate source material for review and future course authoring without exposing it publicly.

**Why this priority**: Copyrighted reference books are intentionally kept `internal_only` so subject experts can study them internally to author original V2 courses; without private Studio search, staff cannot discover internal material.

**Independent Test**: Can be fully tested by authenticating as editorial staff, searching for a term present only in an `internal_only` draft topic via the Studio search endpoint, confirming it is returned with visibility/status metadata and non-cacheable headers, and confirming unauthenticated callers receive `401`.

**Acceptance Scenarios**:

1. **Given** an authenticated editorial staff member, **When** they search the private Studio search endpoint with optional visibility and status filters, **Then** matching `internal_only`, `draft`, `needs_review`, and `verified` topics are returned with `Cache-Control: private, no-store`.
2. **Given** an unauthenticated caller, **When** they request the private Studio search or metadata override endpoints, **Then** the system rejects the request with an RFC 7807 `401` error.

---

### Edge Cases

- What happens when a search query is empty or whitespace-only? If filters (e.g., `subject`, `class_level`) are provided, return filtered verified public topics ordered deterministically; if neither query nor filters are provided, return a paginated list of verified public topics without error.
- What happens when a typeahead query is shorter than 2 characters or empty? Return an empty suggestion list immediately (`[]`) rather than scanning the full catalog.
- What happens when a query requests `scope=v2` before V2 Curated Courses exist (Slice 005)? Return an empty result set (`items: []`, `facets.scope.v2: 0`) with HTTP `200` so the unified search contract remains forward-compatible.
- What happens when a topic has no semantic embedding yet (e.g., newly verified while async indexing is still in progress) and a user runs `mode=hybrid`? Hybrid search gracefully degrades to lexical + typo-tolerant results without failing or returning an error.
- What happens when a search cursor is malformed or tampered with? Return an RFC 7807 `400 Bad Request` problem response rather than an unhandled server error.
- What happens when a book's visibility is downgraded from `public_open` to `internal_only` or a topic's status is changed from `verified` to `needs_review`? Its topics are immediately excluded from all public read, search, suggest, and related-topic responses.
- What happens when a Devanagari string contains punctuation, nukta characters, or mixed English/LaTeX math formulas? Transliteration ignores LaTeX commands/symbols and produces clean, deduplicated lowercase ASCII Hinglish aliases.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST automatically enrich each `TopicChunk` with structured metadata—including extracted bilingual keywords, concepts, Romanized Hinglish `search_aliases` (for Hindi/Devanagari text), concise plain-language summaries (`summary_en`/`summary_hi`), content signals (`has_formulas`, `has_examples`, `has_exercises`, `diagram_count`), syllabus codes, and default difficulty—without requiring external paid API calls or raw PDF OCR dependencies.
- **FR-002**: System MUST run automated metadata enrichment during content ingestion (or on explicit re-enrichment trigger) while preserving manually overridden editorial metadata fields unless an explicit force-overwrite flag is provided.
- **FR-003**: System MUST provide authenticated Studio endpoints allowing editorial staff to view and override a topic's metadata (`keywords`, `concepts`, `search_aliases`, `summary_en`, `summary_hi`, `difficulty`, `tags`, `taxonomy_nodes`), trigger automated re-enrichment for a topic or book, and transition a topic to `verified` status (which triggers search/semantic indexing).
- **FR-004**: System MUST maintain a weighted full-text search index per topic prioritizing titles, keywords, and Hinglish `search_aliases` highest (Weight A), followed by heading path, concepts, and syllabus codes (Weight B), summaries (Weight C), and body text (Weight D), using accent-insensitive and Devanagari-safe tokenization.
- **FR-005**: System MUST support typo-tolerant prefix and fuzzy matching on titles, keywords, and `search_aliases` for both instant typeahead suggestions and full search.
- **FR-006**: System MUST generate and store 384-dimensional multilingual semantic embeddings for verified topics behind a pluggable embedding provider (supporting lightweight CPU-native multilingual inference in production/staging and a deterministic zero-download local provider for offline development and automated tests) to support semantic (`mode=semantic`), cross-lingual, hybrid (`mode=hybrid` via Reciprocal Rank Fusion), and related-topic discovery, and MUST cache normalized query embeddings so repeated queries avoid redundant computation.
- **FR-007**: System MUST encapsulate search and suggestion execution behind a pluggable `SearchBackend` interface so the default implementation can be replaced in the future without breaking API contracts or consumers.
- **FR-008**: System MUST expose public discovery and search endpoints under `/api/v1/`:
  - `GET /api/v1/taxonomy` (curriculum tree filterable by `kind` and `parent`)
  - `GET /api/v1/tags` (active metadata tags)
  - `GET /api/v1/search/suggest` (compact typeahead suggestions with `q`, `scope`, `lang`, `limit`)
  - `GET /api/v1/search` (unified hybrid search with `q`, `scope`, `board`, `class_level`, `subject`, `lang`, `tags`, `difficulty`, `has_formulas`, `has_examples`, `mode`, `cursor`, `limit`, returning compact cards, highlighted snippets, single-round-trip facet counts, and cursor pagination)
- **FR-009**: System MUST expose public V1 library read endpoints under `/api/v1/`, strictly exposing only books with `visibility = public_open` AND `status = verified` (and within them, only `verified` topic chunks):
  - `GET /api/v1/books` (list `public_open` + `verified` books with facets: `board`, `class_level`, `subject`, `lang`, `license`, cursor pagination)
  - `GET /api/v1/books/{slug}` (book metadata and ordered chapter table of contents for a `public_open` + `verified` book)
  - `GET /api/v1/books/{slug}/chapters/{chapter_slug}` (chapter details and ordered `verified` topic summaries)
  - `GET /api/v1/topics/{id}` (full `verified` topic in a `public_open` book with Markdown, typed blocks, figure references, metadata, and source page citations)
  - `GET /api/v1/topics/{id}/related` (top-N semantically similar `verified` `public_open` topics)
- **FR-010**: Public search responses (`GET /api/v1/search`) MUST return compact cards only (never full `body_markdown` or raw `blocks`), keeping typical 20-item responses under 15 KB.
- **FR-011**: System MUST enforce strict visibility and verification isolation at both the query and index levels: rows with `visibility != 'public_open'` OR `status != 'verified'` MUST NEVER appear in any public `/api/v1/*` endpoint, any search mode (`keyword`, `semantic`, `hybrid`), typeahead suggestions, facet counts, or related-topic results.
- **FR-012**: System MUST support deterministic language resolution via `?lang=en|hi` or `Accept-Language` header across public endpoints, returning the requested language when available and falling back deterministically with `fallback: true` when unavailable.
- **FR-013**: Public `/api/v1/*` endpoints MUST emit edge-caching headers (`Cache-Control` with `public`, `s-maxage`, `stale-while-revalidate`, `stale-if-error`) and strong `ETag` headers with `If-None-Match` (`304 Not Modified`) support, plus attribution headers (`X-Content-License`) on book/topic reads; Studio endpoints (`/api/studio/*`) MUST emit `Cache-Control: private, no-store`.
- **FR-014**: System MUST provide an authenticated Studio search endpoint (`GET /api/studio/search`) allowing editorial staff to search across all visibility levels and statuses (including `internal_only` and `draft` topics) with the same bilingual/Hinglish and filter capabilities.
- **FR-015**: All error responses across `/api/v1/*` and `/api/studio/*` MUST follow RFC 7807 `application/problem+json`.

### Key Entities

- **TopicChunk (Enriched & Indexed)**: Existing V1 topic unit extended with automated/overridable metadata (`keywords`, `concepts`, `summary_en`, `summary_hi`, `content_signals`, `syllabus_codes`, manual override tracking), Romanized Hinglish `search_aliases`, weighted full-text search representation, and 384-dimensional semantic vector representation.
- **SearchQuery & SearchResultCard**: Normalized user query (text, mode, scope, language, curriculum/signal filters, cursor) producing compact ranked cards (`id`, `scope`, `slug`, `title`, `breadcrumb`, `snippet`, `language`, `badges`, `score`) and aggregated facet counts (`subjects`, `classes`, `boards`, `languages`, `scope`).
- **TypeaheadSuggestion**: Compact autocomplete item (`id`, `slug`, `kind`, `title`, `breadcrumb`) derived exclusively from verified public titles, keywords, and Hinglish aliases.
- **TaxonomyNode & Tag (Public Discovery)**: Curriculum hierarchy nodes (Board → Class Level → Subject → Chapter/Topic) and metadata tags exposed for public browsing and faceted filtering.
- **SourceBook & BookChapter (Public Read Views)**: Open-license verified source books and their ordered chapter outlines exposed for public browsing with source citations and license attribution.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Typeahead Speed Gate)**: On a 50,000-topic synthetic catalog benchmark, 95% of typeahead suggestion requests (`GET /api/v1/search/suggest`) complete in under **20 ms**.
- **SC-002 (Hybrid Search Speed Gate)**: On a 50,000-topic synthetic catalog benchmark, 95% of keyword + facet searches complete in under **60 ms**, and 95% of hybrid + facet searches (with warm query-embedding cache) complete in under **100 ms**.
- **SC-003 (Zero-Leakage Security Gate)**: 100% of automated security regression tests pass, proving zero `internal_only` or non-verified (`draft`, `needs_review`, `archived`) records ever appear in public search (`keyword`, `semantic`, `hybrid`), typeahead suggestions, facet counts, related topics, or public book/chapter/topic reads.
- **SC-004 (Bilingual & Hinglish Recall)**: Imported English and Hindi (Devanagari) textbooks are discoverable via English queries, Devanagari queries, misspelled queries (1–2 character typos), and Romanized Hinglish queries (e.g., `"dwighat samikaran"` finding `"द्विघात समीकरण"`), with exact title matches outranking body-only mentions.
- **SC-005 (Compact Payload Efficiency)**: Typical 20-result public search responses stay under **15 KB** and never include full topic body text or raw block arrays.
- **SC-006 (Edge Caching & Validation)**: 100% of public `/api/v1/*` read responses include valid edge-caching headers and return `304 Not Modified` on matching `If-None-Match` requests; 100% of `/api/studio/*` responses include `Cache-Control: private, no-store`.
- **SC-007 (Editorial Override Preservation)**: Manual metadata overrides made by editorial staff survive automated re-enrichment runs unless an explicit force-overwrite option is requested.

## Assumptions

- V2 Curated Courses (`CuratedCourse`, `CourseSnapshot`) are introduced in Slice 005; in Slice 003, unified search accepts `scope=v1|v2|all` and returns V1 results (with `scope.v2 = 0`) so the public API contract does not change when Slice 005 lands.
- API key management, tiered rate limiting, and webhook delivery are scheduled for Slice 006; in Slice 003, `/api/v1/*` endpoints are publicly accessible without authentication and strictly restricted to `public_open` + `verified` content.
- Scoped RBAC and `AuditLog` are scheduled for Slice 004; in Slice 003, `/api/studio/*` endpoints continue using the reusable staff authentication guard introduced in Slice 002.
- The home server operates on CPU without a dedicated GPU, so semantic embedding generation must run efficiently on CPU without requiring heavy GPU-only toolchains, and automated unit tests can run deterministically without downloading multi-hundred-megabyte models on every test run.
- Existing `TopicChunk` schema from Slice 002 already includes denormalized filter columns (`visibility`, `board_id`, `class_level_id`, `subject_id`, `has_formulas`, `has_examples`), `search_aliases`, `search_vector`, and `embedding` (384-dim), so Slice 003 builds directly on these fields.
