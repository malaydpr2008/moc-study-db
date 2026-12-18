"""API tests for GET /api/v1/taxonomy and GET /api/v1/tags (filtering, bilingual fallback, errors)."""
from __future__ import annotations

import pytest

from taxonomy.models import Tag, TaxonomyNode


@pytest.mark.django_db
def test_taxonomy_filtering_ordering_and_active_only(api_client):
    cbse = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.BOARD,
        slug="cbse",
        code="cbse",
        name_en="CBSE",
        name_hi="सीबीएसई",
        sort_order=1,
    )
    rbse = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.BOARD,
        slug="rbse",
        code="rbse",
        name_en="RBSE",
        name_hi="",
        sort_order=2,
    )
    TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.BOARD,
        slug="archived-board",
        name_en="Archived Board",
        is_active=False,
        sort_order=3,
    )
    cls10 = TaxonomyNode.objects.create(
        parent=cbse,
        kind=TaxonomyNode.Kind.CLASS_LEVEL,
        slug="class-10",
        code="cbse-10",
        name_en="Class 10",
        name_hi="कक्षा 10",
        sort_order=10,
    )

    # Unfiltered returns active nodes only
    resp = api_client.get("/api/v1/taxonomy")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 3
    assert [n["slug"] for n in data["items"]] == ["cbse", "rbse", "class-10"]

    # Filter by kind=board
    boards_resp = api_client.get("/api/v1/taxonomy?kind=board")
    assert boards_resp.status_code == 200
    assert [n["slug"] for n in boards_resp.json()["items"]] == ["cbse", "rbse"]

    # Filter by parent=root
    roots_resp = api_client.get("/api/v1/taxonomy?parent=root")
    assert roots_resp.status_code == 200
    assert [n["slug"] for n in roots_resp.json()["items"]] == ["cbse", "rbse"]

    # Filter by parent UUID
    children_resp = api_client.get(f"/api/v1/taxonomy?parent={cbse.id}")
    assert children_resp.status_code == 200
    assert [n["id"] for n in children_resp.json()["items"]] == [str(cls10.id)]

    # Bilingual Hindi with deterministic fallback when name_hi is empty
    hi_resp = api_client.get("/api/v1/taxonomy?kind=board&lang=hi")
    assert hi_resp.status_code == 200
    items = {n["slug"]: n for n in hi_resp.json()["items"]}
    assert items["cbse"]["name"] == "सीबीएसई"
    assert items["cbse"]["lang"] == "hi"
    assert items["cbse"]["fallback"] is False
    assert items["rbse"]["name"] == "RBSE"
    assert items["rbse"]["lang"] == "en"
    assert items["rbse"]["fallback"] is True

    # Accept-Language header respected when ?lang omitted
    hdr_resp = api_client.get("/api/v1/taxonomy?kind=board", HTTP_ACCEPT_LANGUAGE="hi-IN,hi;q=0.9")
    assert hdr_resp.status_code == 200
    hdr_items = {n["slug"]: n for n in hdr_resp.json()["items"]}
    assert hdr_items["cbse"]["name"] == "सीबीएसई"
    assert hdr_items["cbse"]["fallback"] is False


@pytest.mark.django_db
def test_taxonomy_invalid_parent_returns_rfc_7807_400(api_client):
    resp = api_client.get("/api/v1/taxonomy?parent=not-a-uuid")
    assert resp.status_code == 400
    assert resp["Content-Type"].startswith("application/problem+json")
    body = resp.json()
    assert body["status"] == 400
    assert "parent" in body["detail"].lower()


@pytest.mark.django_db
def test_tags_endpoint_filtering_and_bilingual_fallback(api_client):
    Tag.objects.create(
        slug="ncert",
        name_en="NCERT",
        name_hi="एनसीईआरटी",
        category=Tag.Category.EXAM_FOCUS,
    )
    Tag.objects.create(
        slug="formula-sheet",
        name_en="Formula Sheet",
        name_hi="",
        category=Tag.Category.FORMAT,
    )
    Tag.objects.create(
        slug="inactive-tag",
        name_en="Inactive",
        category=Tag.Category.CUSTOM,
        is_active=False,
    )

    resp = api_client.get("/api/v1/tags?lang=hi")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    by_slug = {t["slug"]: t for t in data["items"]}
    assert by_slug["ncert"]["name"] == "एनसीईआरटी"
    assert by_slug["ncert"]["fallback"] is False
    assert by_slug["formula-sheet"]["name"] == "Formula Sheet"
    assert by_slug["formula-sheet"]["fallback"] is True

    filtered = api_client.get("/api/v1/tags?category=format")
    assert filtered.status_code == 200
    assert [t["slug"] for t in filtered.json()["items"]] == ["formula-sheet"]
