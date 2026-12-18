"""Tests for Owner-Controlled Scoped RBAC, Instant Revocation, Separation of Duties & Append-Only AuditLog."""

from __future__ import annotations

import base64
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone

from accounts.models import AuditLog, Role, UserScopeAssignment
from accounts.rbac import can_user_self_publish
from library.models import SourceBook, TopicChunk
from taxonomy.models import TaxonomyNode

User = get_user_model()


def _basic(user, password="password123") -> dict[str, str]:
    token = base64.b64encode(f"{user.username}:{password}".encode()).decode("ascii")
    return {"HTTP_AUTHORIZATION": f"Basic {token}"}


@pytest.mark.django_db
def test_scoped_rbac_inheritance_expiry_and_instant_revocation():
    client = Client()
    admin = User.objects.create_user(
        username="sa_rbac", email="sa_rbac@example.com", password="password123", is_staff=True, is_superuser=True
    )
    op = User.objects.create_user(
        username="op_rbac", email="op_rbac@example.com", password="password123", is_staff=True
    )

    board = TaxonomyNode.objects.create(kind=TaxonomyNode.Kind.BOARD, slug="cbse-r", code="cbse-r", name_en="CBSE")
    cls10 = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.CLASS_LEVEL, parent=board, slug="c10-r", code="cbse-r-10", name_en="Class 10"
    )
    physics = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.SUBJECT, parent=cls10, slug="phy-r", code="cbse-r-10-phy", name_en="Physics"
    )
    math = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.SUBJECT, parent=cls10, slug="math-r", code="cbse-r-10-math", name_en="Math"
    )

    phy_book = SourceBook.objects.create(slug="phy-book-r", title="Physics 10")
    phy_book.taxonomy_nodes.set([physics])
    math_book = SourceBook.objects.create(slug="math-book-r", title="Math 10")
    math_book.taxonomy_nodes.set([math])

    # 1. Least privilege by default: 0 scopes -> 0 books & 403 on book detail / admin
    r_list = client.get("/api/studio/books", **_basic(op))
    assert r_list.status_code == 200
    assert r_list.json() == []
    assert client.get(f"/api/studio/books/{phy_book.id}", **_basic(op)).status_code == 403
    assert client.get("/api/studio/admin/users", **_basic(op)).status_code == 403
    assert client.get("/api/studio/admin/audit-logs", **_basic(op)).status_code == 403

    # 2. Super Admin grants ingestion_operator scoped to Physics via Admin API
    r_grant = client.post(
        f"/api/studio/admin/users/{op.id}/assignments",
        data={"role_slug": "ingestion_operator", "taxonomy_node_id": str(physics.id)},
        content_type="application/json",
        **_basic(admin),
    )
    assert r_grant.status_code == 201
    assignment_id = r_grant.json()["id"]

    # Allowed on Physics, denied on Math
    assert client.get(f"/api/studio/books/{phy_book.id}", **_basic(op)).status_code == 200
    assert client.get(f"/api/studio/books/{math_book.id}", **_basic(op)).status_code == 403
    visible_slugs = [b["slug"] for b in client.get("/api/studio/books", **_basic(op)).json()]
    assert visible_slugs == ["phy-book-r"]

    # 3. Instant revocation -> next request denied immediately
    r_revoke = client.post(
        f"/api/studio/admin/assignments/{assignment_id}/revoke",
        data={"reason": "Role ended"},
        content_type="application/json",
        **_basic(admin),
    )
    assert r_revoke.status_code == 200
    assert r_revoke.json()["is_active"] is False
    assert client.get(f"/api/studio/books/{phy_book.id}", **_basic(op)).status_code == 403

    # 4. Hierarchical inheritance: granting parent Class 10 covers both Physics & Math
    UserScopeAssignment.objects.create(
        user=op,
        role=Role.objects.get(slug=Role.Slug.INGESTION_OPERATOR),
        taxonomy_node=cls10,
    )
    assert client.get(f"/api/studio/books/{phy_book.id}", **_basic(op)).status_code == 200
    assert client.get(f"/api/studio/books/{math_book.id}", **_basic(op)).status_code == 200

    # 5. Expired assignment denies access
    expired_op = User.objects.create_user(
        username="exp_op", email="exp_op@example.com", password="password123", is_staff=True
    )
    UserScopeAssignment.objects.create(
        user=expired_op,
        role=Role.objects.get(slug=Role.Slug.INGESTION_OPERATOR),
        taxonomy_node=cls10,
        expires_at=timezone.now() - timedelta(minutes=1),
    )
    assert client.get(f"/api/studio/books/{phy_book.id}", **_basic(expired_op)).status_code == 403

    # 6. Audit logs recorded grant & revoke and are append-only
    logs = client.get("/api/studio/admin/audit-logs", **_basic(admin)).json()["items"]
    actions = {row["action"] for row in logs}
    assert "rbac.scope.granted" in actions
    assert "rbac.scope.revoked" in actions

    first_log = AuditLog.objects.first()
    assert first_log is not None
    with pytest.raises(ValueError, match="append-only"):
        first_log.action = "tampered"
        first_log.save()
    with pytest.raises(ValueError, match="append-only"):
        first_log.delete()


@pytest.mark.django_db
def test_subject_expert_reviewer_union_and_self_lockout():
    client = Client()
    admin = User.objects.create_user(
        username="sole_sa", email="sole_sa@example.com", password="password123", is_staff=True, is_superuser=True
    )
    expert = User.objects.create_user(
        username="exp_u", email="exp_u@example.com", password="password123", is_staff=True
    )
    reviewer = User.objects.create_user(
        username="rev_u", email="rev_u@example.com", password="password123", is_staff=True
    )

    cls10 = TaxonomyNode.objects.create(kind=TaxonomyNode.Kind.CLASS_LEVEL, slug="c10-u", code="c10-u", name_en="Class 10")
    phy = TaxonomyNode.objects.create(kind=TaxonomyNode.Kind.SUBJECT, parent=cls10, slug="phy-u", code="phy-u", name_en="Physics")

    internal_book = SourceBook.objects.create(slug="int-phy", title="Internal Phy", visibility="internal_only")
    internal_book.taxonomy_nodes.set([phy])
    public_book = SourceBook.objects.create(
        slug="pub-other", title="Public Other", license="ncert_oer", visibility="public_open"
    )
    chunk = TopicChunk.objects.create(
        book=internal_book, slug="c1", title_en="Optics", body_markdown="Light rays.", status=TopicChunk.Status.VERIFIED
    )

    UserScopeAssignment.objects.create(
        user=expert, role=Role.objects.get(slug=Role.Slug.SUBJECT_EXPERT), taxonomy_node=phy, can_self_publish=False
    )
    UserScopeAssignment.objects.create(
        user=reviewer, role=Role.objects.get(slug=Role.Slug.REVIEWER), taxonomy_node=phy
    )

    # Subject Expert: reads scoped internal book + public_open V1, cannot edit, cannot self-publish
    assert client.get(f"/api/studio/books/{internal_book.id}", **_basic(expert)).status_code == 200
    assert client.get(f"/api/studio/books/{public_book.id}", **_basic(expert)).status_code == 200
    assert client.patch(
        f"/api/studio/chunks/{chunk.id}",
        data={"title_en": "Hacked"},
        content_type="application/json",
        **_basic(expert),
    ).status_code == 403
    assert can_user_self_publish(expert, [phy.id]) is False

    # Reviewer: can read & flag needs_review, cannot edit body
    assert client.get(f"/api/studio/books/{internal_book.id}", **_basic(reviewer)).status_code == 200
    r_flag = client.post(
        f"/api/studio/chunks/{chunk.id}/flag",
        data={"reason": "Typo in formula"},
        content_type="application/json",
        **_basic(reviewer),
    )
    assert r_flag.status_code == 200
    assert r_flag.json()["status"] == TopicChunk.Status.NEEDS_REVIEW
    assert client.patch(
        f"/api/studio/chunks/{chunk.id}",
        data={"body_markdown": "Direct edit"},
        content_type="application/json",
        **_basic(reviewer),
    ).status_code == 403

    # Self-lockout protection: sole Super Admin cannot deactivate themselves
    r_lockout = client.patch(
        f"/api/studio/admin/users/{admin.id}",
        data={"is_active": False},
        content_type="application/json",
        **_basic(admin),
    )
    assert r_lockout.status_code == 422
