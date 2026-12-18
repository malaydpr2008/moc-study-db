"""Tests for Studio session login/logout/me, Super-Admin-only visibility, and scoped media preview."""

from __future__ import annotations

import base64

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from accounts.models import AuditLog, Role, UserScopeAssignment
from library.models import BookPage, SourceBook
from media_assets.models import MediaAsset
from taxonomy.models import TaxonomyNode
from tests.fixtures.bundles.builder import build_english_quadratic_bundle_bytes

User = get_user_model()


def _basic(user, password="password123") -> dict[str, str]:
    token = base64.b64encode(f"{user.username}:{password}".encode()).decode("ascii")
    return {"HTTP_AUTHORIZATION": f"Basic {token}"}


@pytest.mark.django_db
def test_studio_session_auth_login_me_logout():
    client = Client()
    staff = User.objects.create_user(
        username="session_op", email="session_op@example.com", password="password123", is_staff=True
    )
    UserScopeAssignment.objects.create(
        user=staff, role=Role.objects.get(slug=Role.Slug.INGESTION_OPERATOR)
    )

    # Wrong password -> 401
    r_bad = client.post(
        "/api/studio/auth/login",
        data={"identifier": "session_op@example.com", "password": "wrong"},
        content_type="application/json",
    )
    assert r_bad.status_code == 401

    # Valid email login -> 200 + session cookie + capabilities
    r_ok = client.post(
        "/api/studio/auth/login",
        data={"identifier": "session_op@example.com", "password": "password123"},
        content_type="application/json",
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["email"] == "session_op@example.com"
    assert "v1.verify" in r_ok.json()["capabilities"]
    assert r_ok["Cache-Control"] == "private, no-store"

    # /auth/me works with session cookie
    r_me = client.get("/api/studio/auth/me")
    assert r_me.status_code == 200
    assert r_me.json()["username"] == "session_op"

    # Logout invalidates session
    assert client.post("/api/studio/auth/logout").status_code == 200
    assert client.get("/api/studio/auth/me").status_code == 401


@pytest.mark.django_db
def test_visibility_super_admin_only_and_scoped_media_preview(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    client = Client()

    admin = User.objects.create_user(
        username="sa_vis", email="sa_vis@example.com", password="password123", is_staff=True, is_superuser=True
    )
    op_sci = User.objects.create_user(
        username="op_sci", email="op_sci@example.com", password="password123", is_staff=True
    )
    op_math = User.objects.create_user(
        username="op_math", email="op_math@example.com", password="password123", is_staff=True
    )

    sci = TaxonomyNode.objects.create(kind=TaxonomyNode.Kind.SUBJECT, slug="sci-v", code="sci-v", name_en="Science")
    math = TaxonomyNode.objects.create(kind=TaxonomyNode.Kind.SUBJECT, slug="math-v", code="math-v", name_en="Math")
    UserScopeAssignment.objects.create(user=op_sci, role=Role.objects.get(slug=Role.Slug.INGESTION_OPERATOR), taxonomy_node=sci)
    UserScopeAssignment.objects.create(user=op_math, role=Role.objects.get(slug=Role.Slug.INGESTION_OPERATOR), taxonomy_node=math)

    # Operator trying to import with visibility=public_open -> 403
    bundle_bytes = build_english_quadratic_bundle_bytes(slug="op-import-vis")
    r_forbid = client.post(
        "/api/studio/imports",
        data={
            "file": SimpleUploadedFile("b.zip", bundle_bytes, content_type="application/zip"),
            "taxonomy_codes": "sci-v",
            "visibility": "public_open",
            "sync": "true",
        },
        **_basic(op_sci),
    )
    assert r_forbid.status_code == 403

    # Operator import without visibility defaults to internal_only
    r_imp = client.post(
        "/api/studio/imports",
        data={
            "file": SimpleUploadedFile("b2.zip", bundle_bytes, content_type="application/zip"),
            "taxonomy_codes": "sci-v",
            "sync": "true",
        },
        **_basic(op_sci),
    )
    assert r_imp.status_code == 201
    book = SourceBook.objects.get(slug="op-import-vis")
    assert book.visibility == SourceBook.Visibility.INTERNAL_ONLY

    # Operator can verify book, but CANNOT flip visibility to public_open
    r_verify = client.post(f"/api/studio/books/{book.id}/verify", data={}, content_type="application/json", **_basic(op_sci))
    assert r_verify.status_code == 200
    assert r_verify.json()["status"] == SourceBook.Status.VERIFIED

    r_op_vis = client.post(
        f"/api/studio/books/{book.id}/visibility",
        data={"visibility": "public_open"},
        content_type="application/json",
        **_basic(op_sci),
    )
    assert r_op_vis.status_code == 403

    # Super Admin flips visibility; copyrighted_internal is blocked (422) until license is open
    book.license = SourceBook.License.COPYRIGHTED_INTERNAL
    book.save(update_fields=["license"])
    r_no_confirm = client.post(
        f"/api/studio/books/{book.id}/visibility",
        data={"visibility": "public_open"},
        content_type="application/json",
        **_basic(admin),
    )
    assert r_no_confirm.status_code == 422

    # Once license is updated to open (ncert_oer), Super Admin can switch to public_open
    book.license = SourceBook.License.NCERT_OER
    book.save(update_fields=["license"])
    r_confirm = client.post(
        f"/api/studio/books/{book.id}/visibility",
        data={"visibility": "public_open", "reason": "Owner rights cleared"},
        content_type="application/json",
        **_basic(admin),
    )
    assert r_confirm.status_code == 200
    assert r_confirm.json()["visibility"] == SourceBook.Visibility.PUBLIC_OPEN
    assert AuditLog.objects.filter(action="book.visibility_changed", target_id=book.id).exists()

    # Scoped media preview for internal_only reference BookPage image
    img_rel = "pages/test_page_1.png"
    img_path = tmp_path / img_rel
    img_path.parent.mkdir(parents=True, exist_ok=True)
    img_path.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    asset = MediaAsset.objects.create(
        kind=MediaAsset.Kind.PAGE_IMAGE,
        sha256="a" * 64,
        storage_path=img_rel,
        mime_type="image/png",
        size_bytes=12,
        visibility=MediaAsset.Visibility.INTERNAL_ONLY,
    )
    BookPage.objects.update_or_create(book=book, page_number=1, defaults={"page_image": asset})

    r_pages = client.get(f"/api/studio/books/{book.id}/pages", **_basic(op_sci))
    assert r_pages.status_code == 200
    assert any(p["page_image_id"] == str(asset.id) for p in r_pages.json())

    r_media_ok = client.get(f"/api/studio/media/{asset.id}/file", **_basic(op_sci))
    assert r_media_ok.status_code == 200
    assert r_media_ok["Cache-Control"] == "private, no-store"

    # Out-of-scope operator denied internal media asset
    r_media_deny = client.get(f"/api/studio/media/{asset.id}/file", **_basic(op_math))
    assert r_media_deny.status_code == 403
