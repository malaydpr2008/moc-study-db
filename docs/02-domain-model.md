# 02 · Domain Model & Database Schema

Database: PostgreSQL (`moc_study_db`) with `pg_trgm`, `unaccent`, and `pgvector` extensions.

---

## 1. Shared Taxonomy & Media

### `TaxonomyNode` (Hierarchical Curriculum Tree)
Supports flexible hierarchies without rigid hardcoded tables:
- `id` (UUID), `parent_id` (FK self, nullable)
- `kind`: `board` | `exam` | `class_level` | `subject` | `stream` | `unit` | `topic`
- `slug` (unique per parent), `code` (e.g., `cbse-10-math-ch04`)
- `name_en`, `name_hi` (plus JSONB `names_i18n` for future languages)
- `sort_order`, `is_active`

### `Tag`
Cross-cutting metadata labels (`ncert`, `board-exam`, `formula-sheet`, `numericals`, `beginner`, `pyq`).
- `id`, `slug` (unique), `name_en`, `name_hi`, `category` (`exam_focus` | `format` | `difficulty` | `custom`)

### `MediaAsset`
Immutable files stored on the media volume (content-addressed by SHA-256).
- `id`, `kind`: `source_pdf` | `page_image` | `cropped_figure` | `diagram` | `attachment_pdf`
- `sha256` (unique), `storage_path`, `mime_type`, `size_bytes`, `width`, `height`
- `alt_text_en`, `alt_text_hi`, `visibility`: `internal_only` | `public_open`

---

## 2. Version 1 Layer — Structured Source Library (`v1`)

### `SourceBook`
Represents one uploaded textbook or reference book.
- `id` (UUID), `slug` (unique)
- `title`, `subtitle`, `authors` (text[]), `publisher`, `edition`, `publication_year`, `isbn`
- `languages` (text[], e.g. `['hin', 'eng']`), `primary_lang`
- `pdf_asset_id` (FK `MediaAsset`), `page_count`
- `license`: `public_domain` | `cc_by` | `cc_by_sa` | `ncert_oer` | `own_original` | `copyrighted_internal`
- `visibility`: `public_open` | `internal_only` *(enforced by API—copyrighted books never leak to public V1 endpoints)*
- `taxonomy_nodes` (M2M `TaxonomyNode` — e.g., Board=CBSE, Class=10, Subject=Science)
- `metadata` (JSONB — flexible bibliographic & syllabus fields)
- `status`: `uploaded` | `extracting` | `extracted` | `in_review` | `verified` | `archived`
- `created_by`, `verified_by`, `created_at`, `updated_at`

### `ExtractionJob`
Tracks every PDF extraction/OCR run (resumable by page range).
- `id`, `book_id` (FK `SourceBook`), `page_range` (e.g. `1-50` or `all`)
- `mode`: `auto` | `force_ocr` | `glyph_map`
- `status`: `queued` | `running` | `completed` | `failed` | `cancelled`
- `progress_pages`, `total_pages`, `flagged_words_count`
- `engine_version`, `error_log`, `started_at`, `finished_at`

### `BookPage`
Per-page extraction record (bridges raw PDF pages and topic chunks).
- `id`, `book_id`, `page_number` (unique per book)
- `extraction_method`: `exact` | `glyph_map` | `ocr_3pass`
- `page_image_id` (FK `MediaAsset`, nullable)
- `raw_markdown`, `cleaned_markdown`
- `flagged_words` (JSONB — doubtful words from 3-pass OCR voting with alternatives & context)
- `is_verified` (bool), `verified_by`, `verified_at`

### `BookChapter`
- `id`, `book_id`, `chapter_number`, `slug`, `title_en`, `title_hi`
- `page_start`, `page_end`, `sort_order`
- `summary`, `metadata` (JSONB)

### `TopicChunk` (The Core Searchable Unit of V1)
- `id` (UUID), `book_id`, `chapter_id` (FK `BookChapter`, nullable)
- `slug`, `sort_order`, `version` (int, increments on edit)
- `title_en`, `title_hi`, `heading_path` (text[], e.g. `["Ch 4: Quadratic Equations", "4.3 Solution by Factorisation"]`)
- `page_start`, `page_end`, `language`
- `body_markdown` (clean Markdown + LaTeX)
- `blocks` (JSONB — structured paragraphs, tables, formulas, figure refs)
- `metadata` (JSONB — `keywords[]`, `concepts[]`, `learning_outcomes[]`, `formula_count`, `syllabus_codes[]`)
- `search_aliases` (text[] — Hinglish / Romanized Hindi phonetic aliases for search recall)
- **Denormalized filter columns** (for fast pre-filtered search without M2M joins): `visibility`, `board_id`, `class_level_id`, `subject_id`, `difficulty`, `has_formulas` (bool), `has_examples` (bool)
- `tags` (M2M `Tag`), `taxonomy_nodes` (M2M `TaxonomyNode`)
- `search_vector` (weighted `tsvector` A/B/C/D, GIN indexed)
- `embedding` (`vector(384)`, partial HNSW indexed on public verified rows — `multilingual-e5-small`)
- `status`: `draft` | `needs_review` | `verified` | `archived`
- **Key indexes:** composite `(visibility, status, language, subject_id, class_level_id)`, GIN on `metadata`, GIN `pg_trgm` on titles/keywords/`search_aliases` (see [07-search-architecture.md](07-search-architecture.md))

---

## 3. Version 2 Layer — Curated Readymade Guided Courses (`v2`)

### `CuratedCourse`
- `id` (UUID), `slug` (unique)
- `title_en`, `title_hi`, `subtitle_en`, `subtitle_hi`, `description_en`, `description_hi`
- `language`: `en` | `hi` | `bilingual`
- `level`: `beginner` | `intermediate` | `advanced` | `all`
- `taxonomy_nodes` (M2M `TaxonomyNode`), `tags` (M2M `Tag`)
- `search_aliases` (text[] — Hinglish / Romanized Hindi aliases)
- **Denormalized filter columns:** `board_id`, `class_level_id`, `subject_id`, `has_formulas` (bool), `has_examples` (bool)
- `outcomes` (JSONB), `prerequisites` (JSONB), `estimated_minutes` (int)
- `visibility`: `public_open` | `internal_only` | `unlisted`
- `status`: `draft` | `in_review` | `published` | `archived`
- `published_version` (int, nullable), `published_snapshot_id` (FK `CourseSnapshot`, nullable)
- `owner_id`, `assigned_reviewers` (M2M User)
- `search_vector` (weighted `tsvector` A/B/C/D, GIN indexed), `embedding` (`vector(384)`, partial HNSW indexed)

### `CourseModule` → `StudyUnit` → `StudyBlock`
- `CourseModule`: ordered sections inside a `CuratedCourse` (`title_en`, `title_hi`, `summary`, `sort_order`).
- `StudyUnit`: one guided study item inside a module:
  - `kind`: `concept_guide` | `worked_examples` | `formula_sheet` | `summary_notes` | `practice_set`
  - `slug`, `title_en`, `title_hi`, `estimated_minutes`, `sort_order`
  - `metadata` (JSONB — keywords, exam weightage, difficulty)
- `StudyBlock` (ordered typed blocks inside a `StudyUnit`):
  - `block_type`: `explanation` | `definition` | `formula` | `worked_example` | `key_takeaway` | `common_mistake` | `diagram` | `table` | `checkpoint_question` | `callout`
  - `content_en` (JSONB), `content_hi` (JSONB)
  - `media_asset_id` (FK `MediaAsset`, nullable)
  - **Provenance (Copy-on-Curate):** `source_topic_chunk_id` (FK `TopicChunk`, `SET NULL`), `source_chunk_version` (int, nullable), `source_citation` (text, e.g. `"NCERT Class 10 Math, p. 74"`).

### `CourseSnapshot` (Immutable Published Release)
When a Reviewer approves & publishes a V2 course, the full tree (`CuratedCourse` + `CourseModule` + `StudyUnit` + `StudyBlock`) is serialized into an immutable `CourseSnapshot(course_id, version, payload_jsonb, changelog, published_by, published_at)`.
- **Why:** Live public APIs read directly from published snapshots—fast, cacheable, and completely insulated from ongoing draft edits.

---

## 4. Governance, Audit & Public API Tables

- `Role` & `UserScopeAssignment(user_id, role_id, taxonomy_node_id nullable, course_id nullable, granted_by, expires_at)`
- `Revision(entity_type, entity_id, version, diff_jsonb, snapshot_jsonb, edited_by, reason, created_at)`
- `ReviewComment(entity_type, entity_id, block_id nullable, author_id, body, resolved_by, resolved_at)`
- `AuditLog(actor_id, action, target_type, target_id, metadata_jsonb, ip_address, created_at)` *(append-only)*
- `ApiKey(id, name, key_prefix, key_hash, owner_email, tier, scopes, rate_limit_per_min, is_active, last_used_at)`
- `WebhookSubscription(id, url, secret_hash, events[], is_active)`
