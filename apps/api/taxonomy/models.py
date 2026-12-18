"""Hierarchical bilingual curriculum TaxonomyNode and cross-cutting Tag models."""
from __future__ import annotations

import uuid

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint


class TaxonomyNode(models.Model):
    class Kind(models.TextChoices):
        BOARD = "board", "Board"
        EXAM = "exam", "Exam"
        CLASS_LEVEL = "class_level", "Class Level"
        SUBJECT = "subject", "Subject"
        STREAM = "stream", "Stream"
        UNIT = "unit", "Unit"
        TOPIC = "topic", "Topic"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="children",
    )
    kind = models.CharField(max_length=32, choices=Kind.choices, db_index=True)
    slug = models.SlugField(max_length=128)
    code = models.CharField(max_length=128, null=True, blank=True)
    name_en = models.CharField(max_length=255)
    name_hi = models.CharField(max_length=255, blank=True, default="")
    names_i18n = models.JSONField(default=dict, blank=True)
    sort_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name_en"]
        indexes = [
            models.Index(fields=["kind", "is_active", "sort_order"], name="idx_tax_kind_act_sort"),
            models.Index(
                fields=["parent", "is_active", "sort_order"], name="idx_tax_par_act_sort"
            ),
        ]
        constraints = [
            UniqueConstraint(
                fields=["parent", "slug"],
                condition=Q(parent__isnull=False),
                name="uq_taxonomy_parent_slug",
            ),
            UniqueConstraint(
                fields=["slug"],
                condition=Q(parent__isnull=True),
                name="uq_taxonomy_root_slug",
            ),
            UniqueConstraint(
                fields=["code"],
                condition=Q(code__isnull=False) & ~Q(code=""),
                name="uq_taxonomy_code",
            ),
            CheckConstraint(
                condition=~Q(id=F("parent_id")),
                name="chk_taxonomy_not_self_parent",
            ),
        ]

    def clean(self) -> None:
        super().clean()
        if self.slug:
            self.slug = self.slug.strip().lower()

        if self.parent_id is not None:
            if self.parent_id == self.id:
                raise ValidationError({"parent": "A taxonomy node cannot be its own parent."})

            visited: set[uuid.UUID] = {self.id}
            ancestor = self.parent
            while ancestor is not None:
                if ancestor.id in visited:
                    raise ValidationError(
                        {"parent": "Circular taxonomy hierarchy is not allowed."}
                    )
                visited.add(ancestor.id)
                ancestor = ancestor.parent

    def save(self, *args, **kwargs):
        if self.slug:
            self.slug = self.slug.strip().lower()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.kind}:{self.slug} ({self.name_en})"


class Tag(models.Model):
    class Category(models.TextChoices):
        EXAM_FOCUS = "exam_focus", "Exam Focus"
        FORMAT = "format", "Format"
        DIFFICULTY = "difficulty", "Difficulty"
        CUSTOM = "custom", "Custom"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=128, unique=True)
    name_en = models.CharField(max_length=255)
    name_hi = models.CharField(max_length=255, blank=True, default="")
    category = models.CharField(
        max_length=32,
        choices=Category.choices,
        default=Category.CUSTOM,
        db_index=True,
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "slug"]
        indexes = [
            models.Index(fields=["category", "is_active", "slug"], name="idx_tag_cat_act_slug"),
        ]

    def save(self, *args, **kwargs):
        if self.slug:
            self.slug = self.slug.strip().lower()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.slug} ({self.category})"
