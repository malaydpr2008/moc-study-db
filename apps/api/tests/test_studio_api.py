"""Integration tests for authenticated /api/studio/* endpoints, guardrails, and async/sync imports."""

from __future__ import annotations

import base64
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from accounts.models import Role, UserScopeAssignment
from library.models import ImportJob, SourceBook, TopicChunk
from taxonomy.models import TaxonomyNode
from tests.fixtures.bundles.builder import build_english_quadratic_bundle_bytes

User = get_user_model()


def _basic_auth_header(username: str, password: str) -> str:
    token = base64.b64encode(f"{username}:{password}".encode()).decode("ascii")
    return f"Basic {token}"


@pytest.mark.django_db
def test_studio_auth_and_no_store_headers():
    client = Client()
    # Unauthenticated -> 401 + private, no-store
    resp = client.get("/api/studio/books")
    assert resp.status_code == 401
    assert resp["Cache-Control"] == "private, no-store"

    # Non-staff user -> 403
    regular = User.objects.create_user(
        email="student@example.com", username="student", password="password123", is_staff=False
    )
    resp_forbidden = client.get(
        "/api/studio/books",
        HTTP_AUTHORIZATION=_basic_auth_header(regular.email, "password123"),
    )
    assert resp_forbidden.status_code == 403
    assert resp_forbidden["Content-Type"].startswith("application/problem+json")
    assert resp_forbidden["Cache-Control"] == "private, no-store"


@pytest.mark.django_db
def test_studio_books_chapters_chunks_crud_and_guardrails():
    staff = User.objects.create_user(
        email="editor@example.com", username="editor", password="password123", is_staff=True, is_superuser=True
    )
    auth_headers = {"HTTP_AUTHORIZATION": _basic_auth_header(staff.email, "password123")}
    client = Client()

    board = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.BOARD, slug="cbse-api", code="cbse-api", name_en="CBSE"
    )

    # Copyrighted internal + public_open -> 422 RFC 7807
    bad_resp = client.post(
        "/api/studio/books",
        data={
            "slug": "bad-copy-book",
            "title": "Copyrighted Book",
            "license": "copyrighted_internal",
            "visibility": "public_open",
        },
        content_type="application/json",
        **auth_headers,
    )
    assert bad_resp.status_code == 422
    assert bad_resp["Content-Type"].startswith("application/problem+json")
    assert bad_resp["Cache-Control"] == "private, no-store"

    # Valid book creation (defaults to internal_only)
    create_resp = client.post(
        "/api/studio/books",
        data={
            "slug": "ncert-open-book",
            "title": "NCERT Open Book",
            "license": "ncert_oer",
            "taxonomy_codes": ["cbse-api"],
        },
        content_type="application/json",
        **auth_headers,
    )
    assert create_resp.status_code == 201
    book_data = create_resp.json()
    assert book_data["visibility"] == "internal_only"
    book_id = book_data["id"]

    # Create chapter & chunk
    ch_resp = client.post(
        f"/api/studio/books/{book_id}/chapters",
        data={"chapter_number": "1", "slug": "ch-1", "title_en": "Chapter 1"},
        content_type="application/json",
        **auth_headers,
    )
    assert ch_resp.status_code == 201
    chapter_id = ch_resp.json()["id"]

    ck_resp = client.post(
        f"/api/studio/books/{book_id}/chunks",
        data={
            "chapter_id": chapter_id,
            "slug": "topic-1",
            "title_en": "Topic 1",
            "body_markdown": "Formula: $E = mc^2$",
        },
        content_type="application/json",
        **auth_headers,
    )
    assert ck_resp.status_code == 201
    chunk_data = ck_resp.json()
    assert chunk_data["version"] == 1
    assert chunk_data["has_formulas"] is True
    assert chunk_data["board_id"] == str(board.id)
    chunk_id = chunk_data["id"]

    # PATCH chunk increments version
    patch_ck = client.patch(
        f"/api/studio/chunks/{chunk_id}",
        data={"body_markdown": "Worked Example: $a^2 + b^2 = c^2$"},
        content_type="application/json",
        **auth_headers,
    )
    assert patch_ck.status_code == 200
    assert patch_ck.json()["version"] == 2
    assert patch_ck.json()["has_examples"] is True

    # PATCH book visibility propagates to child chunks
    patch_book = client.patch(
        f"/api/studio/books/{book_id}",
        data={"visibility": "public_open"},
        content_type="application/json",
        **auth_headers,
    )
    assert patch_book.status_code == 200
    assert TopicChunk.objects.get(id=chunk_id).visibility == SourceBook.Visibility.PUBLIC_OPEN


@pytest.mark.django_db
def test_studio_import_async_and_sync_modes(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    staff = User.objects.create_user(
        email="ops@example.com", username="ops", password="password123", is_staff=True
    )
    UserScopeAssignment.objects.create(
        user=staff,
        role=Role.objects.get(slug=Role.Slug.INGESTION_OPERATOR),
    )
    auth_headers = {"HTTP_AUTHORIZATION": _basic_auth_header(staff.email, "password123")}
    client = Client()

    bundle_bytes = build_english_quadratic_bundle_bytes(slug="studio-sync-book")

    # Synchronous import -> 201 Created + completed ImportJob
    upload_sync = SimpleUploadedFile("en.zip", bundle_bytes, content_type="application/zip")
    resp_sync = client.post(
        "/api/studio/imports",
        data={"file": upload_sync, "sync": "true"},
        **auth_headers,
    )
    assert resp_sync.status_code == 201
    job_sync = resp_sync.json()
    assert job_sync["status"] == ImportJob.Status.COMPLETED
    assert job_sync["book_slug"] == "studio-sync-book"

    # Inspect job via GET /api/studio/imports/{id}
    get_job = client.get(f"/api/studio/imports/{job_sync['id']}", **auth_headers)
    assert get_job.status_code == 200
    assert get_job.json()["progress_items"] >= 4

    # Default asynchronous import -> 202 Accepted + queued ImportJob + Celery dispatch
    bundle_async = build_english_quadratic_bundle_bytes(slug="studio-async-book")
    upload_async = SimpleUploadedFile("en_async.zip", bundle_async, content_type="application/zip")
    with patch("library.api.run_import_job.delay") as mock_delay:
        resp_async = client.post(
            "/api/studio/imports",
            data={"file": upload_async},
            **auth_headers,
        )
    assert resp_async.status_code == 202
    assert resp_async.json()["status"] == ImportJob.Status.QUEUED
    assert mock_delay.called
