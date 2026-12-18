"""Cross-layer append-only Revision history model (V1 TopicChunk + future V2 entities)."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class Revision(models.Model):
    """Append-only version history record supporting 1-click rollback."""

    class EntityType(models.TextChoices):
        TOPIC_CHUNK = "topic_chunk", "Topic Chunk"
        STUDY_UNIT = "study_unit", "Study Unit"
        STUDY_BLOCK = "study_block", "Study Block"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entity_type = models.CharField(max_length=48, choices=EntityType.choices)
    entity_id = models.UUIDField(db_index=True)
    version = models.PositiveIntegerField()
    diff = models.JSONField(default=dict, blank=True)
    snapshot = models.JSONField(default=dict, blank=True)
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="revisions",
    )
    reason = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["entity_type", "entity_id", "version"],
                name="uniq_revision_entity_version",
            ),
        ]
        indexes = [
            models.Index(
                fields=["entity_type", "entity_id", "-version"],
                name="idx_revision_entity_ver",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Revision entries are append-only and cannot be modified.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Revision entries are append-only and cannot be deleted.")

    def __str__(self) -> str:
        return f"{self.entity_type}:{self.entity_id}@v{self.version}"
