"""Tests for Visual Chunk Split, Soft-Archive Merge, Optimistic Concurrency, Append-Only Revisions & Rollback."""

from __future__ import annotations

import base64

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from accounts.models import AuditLog, Role, UserScopeAssignment
from core.models import Revision
from library.models import BookChapter, SourceBook, TopicChunk

User = get_user_model()


def _basic(user, password="password123") -> dict[str, str]:
    token = base64.b64encode(f"{user.username}:{password}".encode()).decode("ascii")
    return {"HTTP_AUTHORIZATION": f"Basic {token}"}


@pytest.mark.django_db
def test_chunk_split_merge_revisions_concurrency_and_rollback():
    client = Client()
    op = User.objects.create_user(
        username="ed_op", email="ed_op@example.com", password="password123", is_staff=True
    )
    UserScopeAssignment.objects.create(
        user=op, role=Role.objects.get(slug=Role.Slug.INGESTION_OPERATOR)
    )

    book = SourceBook.objects.create(slug="ch-ops-book", title="Algebra Book")
    ch = BookChapter.objects.create(book=book, chapter_number="1", slug="ch-1", title_en="Chapter 1", sort_order=0)
    c1 = TopicChunk.objects.create(
        book=book,
        chapter=ch,
        slug="topic-1",
        sort_order=0,
        title_en="Quadratic Formula",
        body_markdown="Part A: $ax^2+bx+c=0$.\n\nPart B: Worked example.",
        page_start=10,
        page_end=11,
        language="eng",
    )
    c2 = TopicChunk.objects.create(
        book=book,
        chapter=ch,
        slug="topic-2",
        sort_order=1,
        title_en="Discriminant",
        body_markdown="$D = b^2 - 4ac$.",
        page_start=12,
        page_end=13,
        language="eng",
    )

    # 1. Optimistic concurrency mismatch -> 409 Conflict
    r_conflict = client.patch(
        f"/api/studio/chunks/{c1.id}",
        data={"title_en": "Stale Edit", "expected_version": 99},
        content_type="application/json",
        **_basic(op),
    )
    assert r_conflict.status_code == 409

    # 2. Valid edit increments version and writes append-only Revisions (v1 baseline + v2 edit)
    r_edit = client.patch(
        f"/api/studio/chunks/{c1.id}",
        data={"title_en": "Quadratic Formula Updated", "expected_version": 1, "reason": "Clarified title"},
        content_type="application/json",
        **_basic(op),
    )
    assert r_edit.status_code == 200
    assert r_edit.json()["version"] == 2

    revs = client.get(f"/api/studio/chunks/{c1.id}/revisions", **_basic(op)).json()
    assert [r["version"] for r in revs] == [2, 1]
    v1_rev_id = revs[-1]["id"]

    # Revision immutability check
    rev_obj = Revision.objects.get(id=v1_rev_id)
    with pytest.raises(ValueError, match="append-only"):
        rev_obj.reason = "hacked"
        rev_obj.save()
    with pytest.raises(ValueError, match="append-only"):
        rev_obj.delete()

    # 3. 1-click Rollback to v1 creates v3 matching v1 without deleting v1-v2
    r_rb = client.post(
        f"/api/studio/chunks/{c1.id}/revisions/{v1_rev_id}/rollback",
        data={"expected_version": 2, "reason": "Undo title change"},
        content_type="application/json",
        **_basic(op),
    )
    assert r_rb.status_code == 200
    assert r_rb.json()["version"] == 3
    assert r_rb.json()["title_en"] == "Quadratic Formula"
    revs_after = client.get(f"/api/studio/chunks/{c1.id}/revisions", **_basic(op)).json()
    assert [r["version"] for r in revs_after] == [3, 2, 1]
    assert AuditLog.objects.filter(action="chunk.rolled_back", target_id=c1.id).exists()

    # 4. Split c1 into left & right (sort orders: 0, 1, and c2 shifted to 2)
    r_bad_split = client.post(
        f"/api/studio/chunks/{c1.id}/split",
        data={"left_body_markdown": "   ", "right_body_markdown": "Only right"},
        content_type="application/json",
        **_basic(op),
    )
    assert r_bad_split.status_code == 422

    r_split = client.post(
        f"/api/studio/chunks/{c1.id}/split",
        data={
            "expected_version": 3,
            "left_body_markdown": "Part A: $ax^2+bx+c=0$.",
            "right_body_markdown": "Part B: Worked example.",
            "left_title_en": "Quadratic Formula",
            "right_title_en": "Quadratic Worked Example",
            "reason": "Separate example",
        },
        content_type="application/json",
        **_basic(op),
    )
    assert r_split.status_code == 200
    right_id = r_split.json()["right_chunk"]["id"]
    active_list = client.get(f"/api/studio/books/{book.id}/chunks", **_basic(op)).json()
    assert len(active_list) == 3
    assert [item["sort_order"] for item in active_list] == [0, 1, 2]
    assert AuditLog.objects.filter(action="chunk.split", target_id=c1.id).exists()

    # 5. Merge non-adjacent (c1 + c2 skipping right_id) -> 422
    r_bad_merge = client.post(
        f"/api/studio/chunks/{c1.id}/merge",
        data={"source_chunk_id": str(c2.id)},
        content_type="application/json",
        **_basic(op),
    )
    assert r_bad_merge.status_code == 422

    # 6. Merge c1 + right_id -> soft-archives right_id, active list back to 2 contiguous chunks
    r_merge = client.post(
        f"/api/studio/chunks/{c1.id}/merge",
        data={"source_chunk_id": right_id, "reason": "Re-combine example"},
        content_type="application/json",
        **_basic(op),
    )
    assert r_merge.status_code == 200
    assert r_merge.json()["archived_chunk_id"] == right_id
    assert "Part B: Worked example." in r_merge.json()["merged_chunk"]["body_markdown"]

    archived_row = TopicChunk.objects.get(id=right_id)
    assert archived_row.status == TopicChunk.Status.ARCHIVED

    active_after_merge = client.get(f"/api/studio/books/{book.id}/chunks", **_basic(op)).json()
    assert len(active_after_merge) == 2
    assert [item["sort_order"] for item in active_after_merge] == [0, 1]
    assert AuditLog.objects.filter(action="chunk.merged", target_id=c1.id).exists()
