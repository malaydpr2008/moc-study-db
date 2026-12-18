# Data Model: V1 Structured Content Models & Ingestion Pipeline

**Feature**: `002-v1-content-ingestion`  
**App**: `apps/api/library/models.py`  
**Database**: PostgreSQL (`moc_study_db`) with `pg_trgm`, `unaccent`, `pgvector`

---

## Entity Overview

```mermaid
erDiagram
    SourceBook ||--o{ ImportJob : "tracks"
    SourceBook ||--o{ BookPage : "has optional"
    SourceBook ||--o{ BookChapter : "contains"
    SourceBook ||--o{ TopicChunk : "contains"
    BookChapter ||--o{ TopicChunk : "groups"
    MediaAsset ||--o{ SourceBook : "optional reference PDF"
    MediaAsset ||--o{ BookPage : "optional page image"
    SourceBook }o--o{ TaxonomyNode : "classified by"
    TopicChunk }o--o{ TaxonomyNode : "classified by"
    TopicChunk }o--o{ Tag : "labeled with"
```

---

## 1. `SourceBook`

Represents one imported textbook or reference book in the V1 Source Library.

| Field | Type / Constraint | Notes |
|---|---|---|
| `id` | `UUIDField(primary_key=True, default=uuid4, editable=False)` | |
| `slug` | `SlugField(max_length=160, unique=True)` | Lowercase, trimmed |
| `title` | `CharField(max_length=512)` | Required |
| `subtitle` | `CharField(max_length=512, blank=True, default="")` | |
| `authors` | `ArrayField(CharField(max_length=255), default=list, blank=True)` | Postgres `text[]` |
| `publisher` | `CharField(max_length=255, blank=True, default="")` | |
| `edition` | `CharField(max_length=128, blank=True, default="")` | |
| `publication_year` | `PositiveSmallIntegerField(null=True, blank=True)` | Optional |
| `isbn` | `CharField(max_length=32, blank=True, default="")` | |
| `languages` | `ArrayField(CharField(max_length=16), default=list, blank=True)` | e.g., `["eng"]`, `["hin", "eng"]` |
| `primary_lang` | `CharField(max_length=16, default="eng", db_index=True)` | e.g., `eng`, `hin`, `san` |
| `pdf_asset` | `ForeignKey(MediaAsset, null=True, blank=True, on_delete=SET_NULL)` | Optional reference PDF |
| `page_count` | `PositiveIntegerField(null=True, blank=True)` | Derived from anchors or manifest |
| `license` | `CharField(max_length=32, choices=License, default="copyrighted_internal")` | `public_domain`, `cc_by`, `cc_by_sa`, `ncert_oer`, `own_original`, `copyrighted_internal` |
| `visibility` | `CharField(max_length=32, choices=Visibility, default="internal_only", db_index=True)` | `internal_only` \| `public_open` |
| `taxonomy_nodes` | `ManyToManyField(TaxonomyNode, blank=True, related_name="source_books")` | Board, Class, Subject, etc. |
| `metadata` | `JSONField(default=dict, blank=True)` | Flexible bibliographic & syllabus JSONB |
| `status` | `CharField(max_length=32, choices=Status, default="draft", db_index=True)` | `draft`, `imported`, `in_review`, `verified`, `archived` |
| `created_by` | `ForeignKey(AUTH_USER_MODEL, null=True, blank=True, on_delete=SET_NULL, related_name="created_books")` | |
| `verified_by` | `ForeignKey(AUTH_USER_MODEL, null=True, blank=True, on_delete=SET_NULL, related_name="verified_books")` | |
| `created_at` | `DateTimeField(auto_now_add=True)` | |
| `updated_at` | `DateTimeField(auto_now=True)` | |

**Constraints & Validation Rules**:
- DB `CheckConstraint`: `chk_sourcebook_copyright_internal_only`: `~(Q(license="copyrighted_internal") & Q(visibility="public_open"))`.
- Model `clean()` also enforces the same rule and raises `ValidationError({"visibility": "Copyrighted internal books cannot be set to public_open."})`.
- Visibility/taxonomy synchronization helper `sync_book_denormalized_fields(book)` propagates `visibility`, `board_id`, `class_level_id`, and `subject_id` to all child `TopicChunk`s whenever the book's visibility or taxonomy nodes change.

---

## 2. `ImportJob`

Tracks every structured content import run.

| Field | Type / Constraint | Notes |
|---|---|---|
| `id` | `UUIDField(primary_key=True, default=uuid4, editable=False)` | |
| `book` | `ForeignKey(SourceBook, on_delete=CASCADE, related_name="import_jobs")` | |
| `source_format` | `CharField(max_length=32, choices=SourceFormat)` | `markdown`, `json_bundle`, `zip_bundle` |
| `status` | `CharField(max_length=32, choices=Status, default="queued", db_index=True)` | `queued`, `running`, `completed`, `failed`, `cancelled` |
| `progress_items` | `PositiveIntegerField(default=0)` | Processed chapters/chunks count |
| `total_items` | `PositiveIntegerField(default=0)` | Total items discovered |
| `warnings_count` | `PositiveIntegerField(default=0)` | Count of non-fatal warnings |
| `source_checksum` | `CharField(max_length=64, db_index=True)` | Lowercase SHA-256 hex digest of source payload |
| `error_log` | `TextField(blank=True, default="")` | Structured warning/error messages |
| `started_at` | `DateTimeField(null=True, blank=True)` | |
| `finished_at` | `DateTimeField(null=True, blank=True)` | |
| `created_by` | `ForeignKey(AUTH_USER_MODEL, null=True, blank=True, on_delete=SET_NULL, related_name="import_jobs")` | |
| `created_at` | `DateTimeField(auto_now_add=True)` | |
| `updated_at` | `DateTimeField(auto_now=True)` | |

**Indexes & Constraints**:
- Composite index `(book, source_checksum, status)` (`idx_importjob_book_chk_st`) for fast idempotency lookup.
- `CheckConstraint`: `progress_items <= total_items` when `total_items > 0` (or non-negative integers via `PositiveIntegerField`).

**State Transitions**:
- `queued` → `running` → `completed` | `failed` | `cancelled`
- `queued` → `cancelled`

---

## 3. `BookPage`

Optional per-page reference record bridging `<!-- pNNNN -->` anchors and topic chunks.

| Field | Type / Constraint | Notes |
|---|---|---|
| `id` | `UUIDField(primary_key=True, default=uuid4, editable=False)` | |
| `book` | `ForeignKey(SourceBook, on_delete=CASCADE, related_name="pages")` | |
| `page_number` | `PositiveIntegerField()` | 1-indexed page number from `<!-- pNNNN -->` |
| `page_image` | `ForeignKey(MediaAsset, null=True, blank=True, on_delete=SET_NULL, related_name="book_pages")` | Optional reference page image |
| `raw_markdown` | `TextField(blank=True, default="")` | Raw page slice from imported content |
| `cleaned_markdown` | `TextField(blank=True, default="")` | Link-rewritten/cleaned page Markdown |
| `is_verified` | `BooleanField(default=False)` | |
| `verified_by` | `ForeignKey(AUTH_USER_MODEL, null=True, blank=True, on_delete=SET_NULL, related_name="verified_pages")` | |
| `verified_at` | `DateTimeField(null=True, blank=True)` | |
| `created_at` | `DateTimeField(auto_now_add=True)` | |
| `updated_at` | `DateTimeField(auto_now=True)` | |

**Constraints**:
- `UniqueConstraint(fields=["book", "page_number"], name="uq_bookpage_book_page_number")`.
- `CheckConstraint(condition=Q(page_number__gte=1), name="chk_bookpage_page_number_pos")`.

---

## 4. `BookChapter`

Ordered structural chapter inside a `SourceBook`.

| Field | Type / Constraint | Notes |
|---|---|---|
| `id` | `UUIDField(primary_key=True, default=uuid4, editable=False)` | |
| `book` | `ForeignKey(SourceBook, on_delete=CASCADE, related_name="chapters")` | |
| `chapter_number` | `CharField(max_length=32, blank=True, default="")` | e.g., `"1"`, `"4"`, `"अध्याय 2"` |
| `slug` | `SlugField(max_length=160)` | Unique per book |
| `title_en` | `CharField(max_length=512, blank=True, default="")` | |
| `title_hi` | `CharField(max_length=512, blank=True, default="")` | |
| `page_start` | `PositiveIntegerField(null=True, blank=True)` | Derived from `<!-- pNNNN -->` |
| `page_end` | `PositiveIntegerField(null=True, blank=True)` | Derived from `<!-- pNNNN -->` |
| `sort_order` | `IntegerField(default=0)` | |
| `summary` | `TextField(blank=True, default="")` | |
| `metadata` | `JSONField(default=dict, blank=True)` | |
| `created_at` | `DateTimeField(auto_now_add=True)` | |
| `updated_at` | `DateTimeField(auto_now=True)` | |

**Constraints & Indexes**:
- `UniqueConstraint(fields=["book", "slug"], name="uq_bookchapter_book_slug")`.
- `CheckConstraint(condition=Q(page_start__isnull=True) | Q(page_end__isnull=True) | Q(page_end__gte=F("page_start")), name="chk_bookchapter_page_range")`.
- Index `(book, sort_order)`.

---

## 5. `TopicChunk`

The core searchable and curatable unit of V1.

| Field | Type / Constraint | Notes |
|---|---|---|
| `id` | `UUIDField(primary_key=True, default=uuid4, editable=False)` | |
| `book` | `ForeignKey(SourceBook, on_delete=CASCADE, related_name="topic_chunks")` | |
| `chapter` | `ForeignKey(BookChapter, null=True, blank=True, on_delete=SET_NULL, related_name="topic_chunks")` | Nullable |
| `slug` | `SlugField(max_length=160)` | Unique per book |
| `sort_order` | `IntegerField(default=0)` | |
| `version` | `PositiveIntegerField(default=1)` | Monotonically increments on every editorial update |
| `title_en` | `CharField(max_length=512, blank=True, default="")` | |
| `title_hi` | `CharField(max_length=512, blank=True, default="")` | |
| `heading_path` | `ArrayField(CharField(max_length=512), default=list, blank=True)` | e.g., `["Ch 4: Quadratic Equations", "4.3 Factorisation"]` |
| `page_start` | `PositiveIntegerField(null=True, blank=True)` | |
| `page_end` | `PositiveIntegerField(null=True, blank=True)` | |
| `language` | `CharField(max_length=16, default="eng", db_index=True)` | `eng`, `hin`, `san`, `hin+eng` |
| `body_markdown` | `TextField()` | Clean Markdown + LaTeX + canonical figure links |
| `blocks` | `JSONField(default=list, blank=True)` | Structured paragraphs, tables, formulas, figure refs |
| `metadata` | `JSONField(default=dict, blank=True)` | `keywords[]`, `concepts[]`, `formula_count`, `diagram_count`, etc. |
| `search_aliases` | `ArrayField(CharField(max_length=255), default=list, blank=True)` | Hinglish/Romanized aliases |
| `visibility` | `CharField(max_length=32, choices=SourceBook.Visibility, default="internal_only", db_index=True)` | Denormalized from `SourceBook` |
| `board_id` | `UUIDField(null=True, blank=True, db_index=True)` | Denormalized `TaxonomyNode(kind=board)` |
| `class_level_id` | `UUIDField(null=True, blank=True, db_index=True)` | Denormalized `TaxonomyNode(kind=class_level)` |
| `subject_id` | `UUIDField(null=True, blank=True, db_index=True)` | Denormalized `TaxonomyNode(kind=subject)` |
| `difficulty` | `CharField(max_length=32, choices=Difficulty, blank=True, default="")` | `foundational`, `standard`, `advanced` |
| `has_formulas` | `BooleanField(default=False)` | Computed from LaTeX math detection |
| `has_examples` | `BooleanField(default=False)` | Computed from example heading/marker detection |
| `tags` | `ManyToManyField(Tag, blank=True, related_name="topic_chunks")` | |
| `taxonomy_nodes` | `ManyToManyField(TaxonomyNode, blank=True, related_name="topic_chunks")` | |
| `search_vector` | `SearchVectorField(null=True, blank=True)` | Populated/indexed in Slice 003 |
| `embedding` | `VectorField(dimensions=384, null=True, blank=True)` | Populated/indexed in Slice 003 |
| `status` | `CharField(max_length=32, choices=Status, default="draft", db_index=True)` | `draft`, `needs_review`, `verified`, `archived` |
| `created_at` | `DateTimeField(auto_now_add=True)` | |
| `updated_at` | `DateTimeField(auto_now=True)` | |

**Constraints & Indexes**:
- `UniqueConstraint(fields=["book", "slug"], name="uq_topicchunk_book_slug")`.
- `CheckConstraint(condition=Q(version__gte=1), name="chk_topicchunk_version_pos")`.
- `CheckConstraint(condition=Q(page_start__isnull=True) | Q(page_end__isnull=True) | Q(page_end__gte=F("page_start")), name="chk_topicchunk_page_range")`.
- Composite B-tree index: `models.Index(fields=["visibility", "status", "language", "subject_id", "class_level_id"], name="idx_chunk_vis_st_lang_sub_cls")`.
- GIN index on `metadata`: `GinIndex(fields=["metadata"], name="idx_chunk_metadata_gin")`.
- Custom `TopicChunkQuerySet.public_verified()` filtering `visibility="public_open", status="verified"` (fail-closed helper for Slice 003).
