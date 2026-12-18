# Data Model: Slice 001 — Foundation, Docker Stack & Taxonomy Core

**Branch**: `001-foundation-taxonomy-core` | **Database**: PostgreSQL 16 (`moc_study_db`)  
**Required PostgreSQL Extensions**: `pg_trgm`, `unaccent`, `vector` (`pgvector`)

## Entity Relationship Overview

```mermaid
erDiagram
    TaxonomyNode ||--o{ TaxonomyNode : "parent -> children"
    TaxonomyNode {
        uuid id PK
        uuid parent_id FK "nullable"
        varchar kind "board|exam|class_level|subject|stream|unit|topic"
        varchar slug "unique per parent (incl. root)"
        varchar code "nullable, unique when set"
        varchar name_en
        varchar name_hi
        jsonb names_i18n
        int sort_order
        bool is_active
        timestamptz created_at
        timestamptz updated_at
    }
    Tag {
        uuid id PK
        varchar slug UK
        varchar name_en
        varchar name_hi
        varchar category "exam_focus|format|difficulty|custom"
        bool is_active
        timestamptz created_at
        timestamptz updated_at
    }
    MediaAsset {
        uuid id PK
        varchar kind "source_pdf|page_image|cropped_figure|diagram|attachment_pdf"
        char64 sha256 UK
        varchar storage_path
        varchar mime_type
        bigint size_bytes
        int width "nullable"
        int height "nullable"
        varchar alt_text_en
        varchar alt_text_hi
        varchar visibility "internal_only|public_open (default internal_only)"
        timestamptz created_at
        timestamptz updated_at
    }
```

## 1. `TaxonomyNode` (`taxonomy.TaxonomyNode`)

Hierarchical curriculum tree node supporting boards, exams, class levels, subjects, streams, units, and topics.

| Field | Type | Constraints / Default | Notes |
|---|---|---|---|
| `id` | `UUIDField` | Primary key, `default=uuid4`, `editable=False` | Stable UUID identifier |
| `parent` | `ForeignKey('self')` | `null=True, blank=True, on_delete=PROTECT, related_name='children'` | `PROTECT` prevents accidental cascading deletion of subtrees |
| `kind` | `CharField(max_length=32)` | Choices: `board`, `exam`, `class_level`, `subject`, `stream`, `unit`, `topic` | Indexed |
| `slug` | `SlugField(max_length=128)` | Required, lowercase ASCII slug | Unique per parent (and unique among roots) |
| `code` | `CharField(max_length=128)` | `null=True, blank=True` | Optional canonical code (e.g., `cbse-10-math`); unique when non-null |
| `name_en` | `CharField(max_length=255)` | Required | Primary English label |
| `name_hi` | `CharField(max_length=255)` | `blank=True, default=""` | Hindi Devanagari label |
| `names_i18n` | `JSONField` | `default=dict, blank=True` | Extensible ISO-code map for future languages (e.g. `{"sa": "..."}`) |
| `sort_order` | `IntegerField` | `default=0` | Deterministic sibling ordering |
| `is_active` | `BooleanField` | `default=True` | Inactive nodes excluded from public `/api/v1/taxonomy` |
| `created_at` | `DateTimeField` | `auto_now_add=True` | UTC |
| `updated_at` | `DateTimeField` | `auto_now=True` | UTC |

### Database Constraints & Indexes
- `uq_taxonomy_parent_slug`: `UniqueConstraint(fields=["parent", "slug"], condition=Q(parent__isnull=False))`
- `uq_taxonomy_root_slug`: `UniqueConstraint(fields=["slug"], condition=Q(parent__isnull=True))`
- `uq_taxonomy_code`: `UniqueConstraint(fields=["code"], condition=Q(code__isnull=False) & ~Q(code=""))`
- `chk_taxonomy_not_self_parent`: `CheckConstraint(condition=~Q(id=F("parent_id")))`
- Composite index: `(kind, is_active, sort_order)` and `(parent, is_active, sort_order)`.

### Validation Rules
- `clean()` MUST reject `parent_id == id` and walk upward through `parent` references to reject any cycle (ancestor chain containing `self.pk`).
- `slug` MUST be normalized to lowercase.

---

## 2. `Tag` (`taxonomy.Tag`)

Cross-cutting metadata labels attached across V1 and V2 content.

| Field | Type | Constraints / Default | Notes |
|---|---|---|---|
| `id` | `UUIDField` | Primary key, `default=uuid4`, `editable=False` | |
| `slug` | `SlugField(max_length=128)` | `unique=True` | Globally unique (e.g., `ncert`, `board-exam`, `pyq`) |
| `name_en` | `CharField(max_length=255)` | Required | English label |
| `name_hi` | `CharField(max_length=255)` | `blank=True, default=""` | Hindi Devanagari label |
| `category` | `CharField(max_length=32)` | Choices: `exam_focus`, `format`, `difficulty`, `custom`; default `custom` | Indexed |
| `is_active` | `BooleanField` | `default=True` | Inactive tags excluded from public `/api/v1/tags` |
| `created_at` | `DateTimeField` | `auto_now_add=True` | UTC |
| `updated_at` | `DateTimeField` | `auto_now=True` | UTC |

### Database Indexes
- Composite index: `(category, is_active, slug)`.

---

## 3. `MediaAsset` (`media_assets.MediaAsset`)

Immutable, content-addressed file metadata stored on the media volume.

| Field | Type | Constraints / Default | Notes |
|---|---|---|---|
| `id` | `UUIDField` | Primary key, `default=uuid4`, `editable=False` | |
| `kind` | `CharField(max_length=32)` | Choices: `source_pdf`, `page_image`, `cropped_figure`, `diagram`, `attachment_pdf` | Indexed |
| `sha256` | `CharField(max_length=64)` | `unique=True`, lowercase 64-char hex validator | Content-addressed deduplication key |
| `storage_path` | `CharField(max_length=512)` | Required | Relative path inside `/study-media` volume (no `..` traversal) |
| `mime_type` | `CharField(max_length=128)` | Required | e.g., `application/pdf`, `image/png`, `image/webp` |
| `size_bytes` | `BigIntegerField` | `CheckConstraint(size_bytes >= 0)` | File byte length |
| `width` | `PositiveIntegerField` | `null=True, blank=True` | Optional pixel width (images/diagrams) |
| `height` | `PositiveIntegerField` | `null=True, blank=True` | Optional pixel height (images/diagrams) |
| `alt_text_en` | `CharField(max_length=512)` | `blank=True, default=""` | Accessibility alt text (EN) |
| `alt_text_hi` | `CharField(max_length=512)` | `blank=True, default=""` | Accessibility alt text (HI) |
| `visibility` | `CharField(max_length=32)` | Choices: `internal_only`, `public_open`; **default=`internal_only`** | Fail-closed security boundary |
| `created_at` | `DateTimeField` | `auto_now_add=True` | UTC |
| `updated_at` | `DateTimeField` | `auto_now=True` | UTC |

### Manager / QuerySet Security Contract
- `MediaAsset.objects.public()` MUST strictly filter `.filter(visibility=MediaAsset.Visibility.PUBLIC_OPEN)`.
- Any public serializer/endpoint MUST use `.public()` and NEVER expose `internal_only` records.

---

## 4. `User` (`accounts.User` — Custom User Model)

- Subclasses `AbstractUser` with `id = UUIDField(primary_key=True, default=uuid4, editable=False)` and unique `email` (`EmailField(unique=True)`), established in Slice 001 before any migrations run so Slice 004 RBAC (`Role`, `UserScopeAssignment`, `AuditLog`) attaches cleanly without painful user-model migrations later.
- Provisioned via idempotent `python manage.py seed_superadmin` reading `SUPERADMIN_USERNAME`, `SUPERADMIN_EMAIL`, and `SUPERADMIN_PASSWORD` (or explicit CLI flags) and failing fast if required credentials are missing.
