"""V1 Structured Source Library models: SourceBook, ImportJob, BookPage, BookChapter, TopicChunk."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from pgvector.django import HnswIndex, VectorField


class SourceBookQuerySet(models.QuerySet):
    def public(self) -> SourceBookQuerySet:
        return self.filter(visibility=SourceBook.Visibility.PUBLIC_OPEN)

    def public_verified(self) -> SourceBookQuerySet:
        return self.filter(
            visibility=SourceBook.Visibility.PUBLIC_OPEN,
            status=SourceBook.Status.VERIFIED,
        )


class SourceBook(models.Model):
    class License(models.TextChoices):
        PUBLIC_DOMAIN = "public_domain", "Public Domain"
        CC_BY = "cc_by", "CC BY"
        CC_BY_SA = "cc_by_sa", "CC BY-SA"
        NCERT_OER = "ncert_oer", "NCERT OER"
        OWN_ORIGINAL = "own_original", "Own Original"
        COPYRIGHTED_INTERNAL = "copyrighted_internal", "Copyrighted (Internal Only)"

    class Visibility(models.TextChoices):
        INTERNAL_ONLY = "internal_only", "Internal Only"
        PUBLIC_OPEN = "public_open", "Public Open"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        IMPORTED = "imported", "Imported"
        IN_REVIEW = "in_review", "In Review"
        VERIFIED = "verified", "Verified"
        ARCHIVED = "archived", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=160, unique=True)
    title = models.CharField(max_length=512)
    subtitle = models.CharField(max_length=512, blank=True, default="")
    authors = ArrayField(models.CharField(max_length=255), default=list, blank=True)
    publisher = models.CharField(max_length=255, blank=True, default="")
    edition = models.CharField(max_length=128, blank=True, default="")
    publication_year = models.PositiveSmallIntegerField(null=True, blank=True)
    isbn = models.CharField(max_length=32, blank=True, default="")
    languages = ArrayField(models.CharField(max_length=16), default=list, blank=True)
    primary_lang = models.CharField(max_length=16, default="eng", db_index=True)
    pdf_asset = models.ForeignKey(
        "media_assets.MediaAsset",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="source_books",
    )
    page_count = models.PositiveIntegerField(null=True, blank=True)
    license = models.CharField(
        max_length=32,
        choices=License.choices,
        default=License.COPYRIGHTED_INTERNAL,
    )
    visibility = models.CharField(
        max_length=32,
        choices=Visibility.choices,
        default=Visibility.INTERNAL_ONLY,
        db_index=True,
    )
    taxonomy_nodes = models.ManyToManyField(
        "taxonomy.TaxonomyNode",
        blank=True,
        related_name="source_books",
    )
    metadata = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_books",
    )
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="verified_books",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SourceBookQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["visibility", "status", "primary_lang"], name="idx_book_vis_st_lang"
            ),
        ]
        constraints = [
            CheckConstraint(
                condition=~(Q(license="copyrighted_internal") & Q(visibility="public_open")),
                name="chk_sourcebook_copyright_internal_only",
            ),
        ]

    def clean(self) -> None:
        super().clean()
        if self.slug:
            self.slug = self.slug.strip().lower()
        if (
            self.license == self.License.COPYRIGHTED_INTERNAL
            and self.visibility == self.Visibility.PUBLIC_OPEN
        ):
            raise ValidationError(
                {"visibility": "Copyrighted internal books cannot be set to public_open."}
            )

    def save(self, *args, **kwargs):
        if self.slug:
            self.slug = self.slug.strip().lower()
        if not self.languages and self.primary_lang:
            self.languages = [self.primary_lang]
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.slug} ({self.title})"


class ImportJob(models.Model):
    class SourceFormat(models.TextChoices):
        MARKDOWN = "markdown", "Markdown"
        JSON_BUNDLE = "json_bundle", "JSON Bundle"
        ZIP_BUNDLE = "zip_bundle", "ZIP Bundle"

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    book = models.ForeignKey(
        SourceBook,
        on_delete=models.CASCADE,
        related_name="import_jobs",
    )
    source_format = models.CharField(max_length=32, choices=SourceFormat.choices)
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.QUEUED,
        db_index=True,
    )
    progress_items = models.PositiveIntegerField(default=0)
    total_items = models.PositiveIntegerField(default=0)
    warnings_count = models.PositiveIntegerField(default=0)
    source_checksum = models.CharField(max_length=64, db_index=True)
    error_log = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="import_jobs",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["book", "source_checksum", "status"],
                name="idx_importjob_book_chk_st",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.source_checksum:
            self.source_checksum = self.source_checksum.strip().lower()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"ImportJob({self.id}, {self.source_format}, {self.status})"


class BookPage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    book = models.ForeignKey(
        SourceBook,
        on_delete=models.CASCADE,
        related_name="pages",
    )
    page_number = models.PositiveIntegerField()
    page_image = models.ForeignKey(
        "media_assets.MediaAsset",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="book_pages",
    )
    raw_markdown = models.TextField(blank=True, default="")
    cleaned_markdown = models.TextField(blank=True, default="")
    is_verified = models.BooleanField(default=False)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="verified_pages",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["book", "page_number"]
        constraints = [
            UniqueConstraint(
                fields=["book", "page_number"],
                name="uq_bookpage_book_page_number",
            ),
            CheckConstraint(
                condition=Q(page_number__gte=1),
                name="chk_bookpage_page_number_pos",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.book.slug} p.{self.page_number}"


class BookChapter(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    book = models.ForeignKey(
        SourceBook,
        on_delete=models.CASCADE,
        related_name="chapters",
    )
    chapter_number = models.CharField(max_length=32, blank=True, default="")
    slug = models.SlugField(max_length=160)
    title_en = models.CharField(max_length=512, blank=True, default="")
    title_hi = models.CharField(max_length=512, blank=True, default="")
    page_start = models.PositiveIntegerField(null=True, blank=True)
    page_end = models.PositiveIntegerField(null=True, blank=True)
    sort_order = models.IntegerField(default=0)
    summary = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["book", "sort_order", "slug"]
        indexes = [
            models.Index(fields=["book", "sort_order"], name="idx_chapter_book_sort"),
        ]
        constraints = [
            UniqueConstraint(
                fields=["book", "slug"],
                name="uq_bookchapter_book_slug",
            ),
            CheckConstraint(
                condition=(
                    Q(page_start__isnull=True)
                    | Q(page_end__isnull=True)
                    | Q(page_end__gte=F("page_start"))
                ),
                name="chk_bookchapter_page_range",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.slug:
            self.slug = self.slug.strip().lower()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        label = self.title_en or self.title_hi or self.slug
        return f"{self.book.slug} / {label}"


class TopicChunkQuerySet(models.QuerySet):
    def public_verified(self) -> TopicChunkQuerySet:
        return self.filter(
            visibility=SourceBook.Visibility.PUBLIC_OPEN,
            status=TopicChunk.Status.VERIFIED,
            book__visibility=SourceBook.Visibility.PUBLIC_OPEN,
            book__status=SourceBook.Status.VERIFIED,
        )


class TopicChunk(models.Model):
    class Difficulty(models.TextChoices):
        FOUNDATIONAL = "foundational", "Foundational"
        STANDARD = "standard", "Standard"
        ADVANCED = "advanced", "Advanced"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        NEEDS_REVIEW = "needs_review", "Needs Review"
        VERIFIED = "verified", "Verified"
        ARCHIVED = "archived", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    book = models.ForeignKey(
        SourceBook,
        on_delete=models.CASCADE,
        related_name="topic_chunks",
    )
    chapter = models.ForeignKey(
        BookChapter,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="topic_chunks",
    )
    slug = models.SlugField(max_length=160)
    sort_order = models.IntegerField(default=0)
    version = models.PositiveIntegerField(default=1)
    title_en = models.CharField(max_length=512, blank=True, default="")
    title_hi = models.CharField(max_length=512, blank=True, default="")
    heading_path = ArrayField(models.CharField(max_length=512), default=list, blank=True)
    page_start = models.PositiveIntegerField(null=True, blank=True)
    page_end = models.PositiveIntegerField(null=True, blank=True)
    language = models.CharField(max_length=16, default="eng", db_index=True)
    body_markdown = models.TextField()
    blocks = models.JSONField(default=list, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    search_aliases = ArrayField(models.CharField(max_length=255), default=list, blank=True)
    suggest_text = models.TextField(blank=True, default="")
    tag_slugs = ArrayField(models.CharField(max_length=128), default=list, blank=True)

    # Denormalized primary filter columns (fast pre-filtered search without M2M joins)
    visibility = models.CharField(
        max_length=32,
        choices=SourceBook.Visibility.choices,
        default=SourceBook.Visibility.INTERNAL_ONLY,
        db_index=True,
    )
    board_id = models.UUIDField(null=True, blank=True, db_index=True)
    class_level_id = models.UUIDField(null=True, blank=True, db_index=True)
    subject_id = models.UUIDField(null=True, blank=True, db_index=True)
    difficulty = models.CharField(
        max_length=32,
        choices=Difficulty.choices,
        blank=True,
        default="",
    )
    has_formulas = models.BooleanField(default=False)
    has_examples = models.BooleanField(default=False)

    tags = models.ManyToManyField("taxonomy.Tag", blank=True, related_name="topic_chunks")
    taxonomy_nodes = models.ManyToManyField(
        "taxonomy.TaxonomyNode",
        blank=True,
        related_name="topic_chunks",
    )

    # Search fields (populated/indexed in Slice 003)
    search_vector = SearchVectorField(null=True, blank=True)
    embedding = VectorField(dimensions=384, null=True, blank=True)

    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TopicChunkQuerySet.as_manager()

    class Meta:
        ordering = ["book", "sort_order", "slug"]
        indexes = [
            models.Index(
                fields=["visibility", "status", "language", "subject_id", "class_level_id"],
                name="idx_chunk_vis_st_lang_sub_cls",
            ),
            GinIndex(fields=["metadata"], name="idx_chunk_metadata_gin"),
            GinIndex(
                fields=["metadata"],
                opclasses=["jsonb_path_ops"],
                name="idx_chunk_metadata_path_gin",
            ),
            GinIndex(fields=["search_vector"], name="idx_chunk_search_vector_gin"),
            GinIndex(
                fields=["suggest_text"],
                opclasses=["gin_trgm_ops"],
                condition=Q(visibility="public_open", status="verified"),
                name="idx_chunk_suggest_trgm_pub",
            ),
            models.Index(
                fields=["suggest_text"],
                opclasses=["text_pattern_ops"],
                condition=Q(visibility="public_open", status="verified"),
                name="idx_chunk_suggest_prefix_pub",
            ),
            GinIndex(fields=["search_aliases"], name="idx_chunk_aliases_gin"),
            GinIndex(fields=["tag_slugs"], name="idx_chunk_tag_slugs_gin"),
            HnswIndex(
                fields=["embedding"],
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
                condition=Q(visibility="public_open", status="verified", embedding__isnull=False),
                name="idx_chunk_embedding_hnsw_pub",
            ),
        ]
        constraints = [
            UniqueConstraint(
                fields=["book", "slug"],
                name="uq_topicchunk_book_slug",
            ),
            CheckConstraint(
                condition=Q(version__gte=1),
                name="chk_topicchunk_version_pos",
            ),
            CheckConstraint(
                condition=(
                    Q(page_start__isnull=True)
                    | Q(page_end__isnull=True)
                    | Q(page_end__gte=F("page_start"))
                ),
                name="chk_topicchunk_page_range",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.slug:
            self.slug = self.slug.strip().lower()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        label = self.title_en or self.title_hi or self.slug
        return f"{self.book.slug} :: {label} (v{self.version})"
