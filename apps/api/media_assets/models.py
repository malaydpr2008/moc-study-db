"""Content-addressed MediaAsset model with fail-closed internal_only visibility."""
from __future__ import annotations

import posixpath
import uuid
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import CheckConstraint, Q

sha256_hex_validator = RegexValidator(
    regex=r"^[0-9a-f]{64}$",
    message="sha256 must be a 64-character lowercase hexadecimal digest.",
)


def validate_relative_storage_path(value: str) -> None:
    if not value or not value.strip():
        raise ValidationError("storage_path must not be empty.")
    normalized = value.replace("\\", "/")
    if normalized.startswith("/") or ".." in normalized.split("/"):
        raise ValidationError(
            "storage_path must be a relative path inside the media root without '..' traversal."
        )
    if posixpath.isabs(normalized):
        raise ValidationError("storage_path must be relative.")


class MediaAssetQuerySet(models.QuerySet):
    def public(self) -> "MediaAssetQuerySet":
        return self.filter(visibility=MediaAsset.Visibility.PUBLIC_OPEN)


class MediaAsset(models.Model):
    class Kind(models.TextChoices):
        SOURCE_PDF = "source_pdf", "Source PDF"
        PAGE_IMAGE = "page_image", "Page Image"
        CROPPED_FIGURE = "cropped_figure", "Cropped Figure"
        DIAGRAM = "diagram", "Diagram"
        ATTACHMENT_PDF = "attachment_pdf", "Attachment PDF"

    class Visibility(models.TextChoices):
        INTERNAL_ONLY = "internal_only", "Internal Only"
        PUBLIC_OPEN = "public_open", "Public Open"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=32, choices=Kind.choices, db_index=True)
    sha256 = models.CharField(
        max_length=64,
        unique=True,
        validators=[sha256_hex_validator],
    )
    storage_path = models.CharField(
        max_length=512,
        validators=[validate_relative_storage_path],
    )
    mime_type = models.CharField(max_length=128)
    size_bytes = models.BigIntegerField()
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    alt_text_en = models.CharField(max_length=512, blank=True, default="")
    alt_text_hi = models.CharField(max_length=512, blank=True, default="")
    visibility = models.CharField(
        max_length=32,
        choices=Visibility.choices,
        default=Visibility.INTERNAL_ONLY,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = MediaAssetQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["visibility", "kind"], name="idx_media_vis_kind"),
        ]
        constraints = [
            CheckConstraint(
                condition=Q(size_bytes__gte=0),
                name="chk_media_size_non_negative",
            ),
        ]

    def clean(self) -> None:
        super().clean()
        if self.sha256:
            self.sha256 = self.sha256.strip().lower()
        validate_relative_storage_path(self.storage_path)

    def save(self, *args, **kwargs):
        if self.sha256:
            self.sha256 = self.sha256.strip().lower()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.kind}:{self.sha256[:12]} ({self.visibility})"
