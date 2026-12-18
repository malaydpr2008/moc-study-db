"""Integration tests for Studio search, metadata override, enrichment, and verification endpoints."""

from __future__ import annotations

import base64
import json

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from accounts.models import Role, UserScopeAssignment
from library.enrichment.metadata import enrich_topic_chunk
from library.models import SourceBook, TopicChunk
from library.search.indexing import index_topic_chunk_record

User = get_user_model()


def _basic_auth_header(username: str, password: str) -> str:
    token = base64.b64encode(f"{username}:{password}".encode()).decode("ascii")
    return f"Basic {token}"


@pytest.mark.django_db
def test_studio_search_metadata_override_enrich_and_verify():
    staff = User.objects.create_user(
        username="editor_s3",
        email="editor_s3@example.com",
        password="strong-password-123",
        is_staff=True,
    )
    UserScopeAssignment.objects.create(
        user=staff,
        role=Role.objects.get(slug=Role.Slug.INGESTION_OPERATOR),
    )
    auth = _basic_auth_header(staff.username, "strong-password-123")
    client = Client()

    internal_book = SourceBook.objects.create(
        slug="copyrighted-ref-s3",
        title="Copyrighted Reference Book",
        license=SourceBook.License.COPYRIGHTED_INTERNAL,
        visibility=SourceBook.Visibility.INTERNAL_ONLY,
        status=SourceBook.Status.IMPORTED,
    )
    chunk = TopicChunk.objects.create(
        book=internal_book,
        slug="secret-calculus",
        title_en="Secret Calculus Notes",
        title_hi="अवकलन नोट्स",
        language="hin+eng",
        visibility=SourceBook.Visibility.INTERNAL_ONLY,
        status=TopicChunk.Status.DRAFT,
        body_markdown="Internal reference notes on **derivatives** and limits.",
    )
    enrich_topic_chunk(chunk)
    index_topic_chunk_record(chunk, compute_embedding=True)

    # 1. Unauthenticated caller rejected with 401 RFC 7807
    r_unauth = client.get("/api/studio/search", {"q": "secret calculus"})
    assert r_unauth.status_code == 401
    assert r_unauth["Cache-Control"] == "private, no-store"

    # 2. Authenticated staff finds internal_only draft via /api/studio/search
    r_search = client.get(
        "/api/studio/search",
        {"q": "secret calculus", "visibility": "internal_only", "status": "draft"},
        HTTP_AUTHORIZATION=auth,
    )
    assert r_search.status_code == 200
    assert r_search["Cache-Control"] == "private, no-store"
    assert "ETag" not in r_search
    items = r_search.json()["items"]
    assert len(items) == 1
    assert items[0]["slug"] == "secret-calculus"
    assert items[0]["visibility"] == "internal_only"
    assert items[0]["status"] == "draft"

    # 3. PATCH /api/studio/chunks/{id}/metadata overrides & protects fields
    r_meta = client.patch(
        f"/api/studio/chunks/{chunk.id}/metadata",
        data=json.dumps({"keywords": ["staff-override-kw"], "search_aliases": ["avkalan notes"]}),
        content_type="application/json",
        HTTP_AUTHORIZATION=auth,
    )
    assert r_meta.status_code == 200
    assert r_meta.json()["metadata"]["keywords"] == ["staff-override-kw"]
    assert r_meta.json()["search_aliases"] == ["avkalan notes"]

    # 4. POST /api/studio/chunks/{id}/enrich (force=false) preserves overrides
    r_enrich = client.post(
        f"/api/studio/chunks/{chunk.id}/enrich",
        data=json.dumps({"force": False}),
        content_type="application/json",
        HTTP_AUTHORIZATION=auth,
    )
    assert r_enrich.status_code == 200
    assert r_enrich.json()["metadata"]["keywords"] == ["staff-override-kw"]

    # 5. POST /api/studio/chunks/{id}/verify marks verified & indexes
    r_verify = client.post(
        f"/api/studio/chunks/{chunk.id}/verify",
        data=json.dumps({"sync_index": True}),
        content_type="application/json",
        HTTP_AUTHORIZATION=auth,
    )
    assert r_verify.status_code == 200
    assert r_verify.json()["status"] == "verified"

    # 6. POST /api/studio/books/{id}/enrich?sync=true
    r_book_enrich = client.post(
        f"/api/studio/books/{internal_book.id}/enrich",
        data=json.dumps({"force": False, "sync": True}),
        content_type="application/json",
        HTTP_AUTHORIZATION=auth,
    )
    assert r_book_enrich.status_code == 200
    assert r_book_enrich.json()["chunks_enriched"] == 1
    assert r_book_enrich.json()["queued"] is False
