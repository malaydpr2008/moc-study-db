"""Append-only Revision recording, diff calculation, and 1-click rollback helpers."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from core.models import Revision
from library.models import TopicChunk

TOPIC_CHUNK_TRACKED_FIELDS = (
    "title_en",
    "title_hi",
    "heading_path",
    "body_markdown",
    "page_start",
    "page_end",
    "language",
    "difficulty",
    "status",
    "metadata",
    "search_aliases",
    "tag_slugs",
)


def serialize_topic_chunk_snapshot(chunk: TopicChunk) -> dict[str, Any]:
    return {
        "title_en": chunk.title_en,
        "title_hi": chunk.title_hi,
        "heading_path": list(chunk.heading_path or []),
        "body_markdown": chunk.body_markdown,
        "page_start": chunk.page_start,
        "page_end": chunk.page_end,
        "language": chunk.language,
        "difficulty": chunk.difficulty,
        "status": chunk.status,
        "metadata": deepcopy(chunk.metadata or {}),
        "search_aliases": list(chunk.search_aliases or []),
        "tag_slugs": list(chunk.tag_slugs or []),
    }


def compute_snapshot_diff(
    before: dict[str, Any] | None,
    after: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    if before is None:
        return {k: {"before": None, "after": v} for k, v in after.items()}
    diff: dict[str, dict[str, Any]] = {}
    for key in after:
        old_val = before.get(key)
        new_val = after.get(key)
        if old_val != new_val:
            diff[key] = {"before": old_val, "after": new_val}
    return diff


def record_topic_chunk_revision(
    *,
    chunk: TopicChunk,
    before_snapshot: dict[str, Any] | None,
    edited_by: Any = None,
    reason: str = "",
) -> Revision:
    after_snapshot = serialize_topic_chunk_snapshot(chunk)
    diff = compute_snapshot_diff(before_snapshot, after_snapshot)
    editor = edited_by if (edited_by is not None and getattr(edited_by, "is_authenticated", False)) else None

    # Ensure version slot is never collided if a pre-existing chunk was modified before Slice 004
    version = chunk.version
    while Revision.objects.filter(
        entity_type=Revision.EntityType.TOPIC_CHUNK,
        entity_id=chunk.id,
        version=version,
    ).exists():
        version += 1
        chunk.version = version
        TopicChunk.objects.filter(pk=chunk.pk).update(version=version)

    return Revision.objects.create(
        entity_type=Revision.EntityType.TOPIC_CHUNK,
        entity_id=chunk.id,
        version=version,
        diff=diff,
        snapshot=after_snapshot,
        edited_by=editor,
        reason=(reason or "")[:255],
    )
