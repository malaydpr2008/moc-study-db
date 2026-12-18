"""Integration tests for /api/v1/search and /api/v1/search/suggest."""

from __future__ import annotations

import pytest
from django.test import Client

from library.enrichment.metadata import enrich_topic_chunk
from library.models import BookChapter, SourceBook, TopicChunk
from library.services import verify_topic_chunk
from taxonomy.models import Tag, TaxonomyNode


@pytest.fixture
def seeded_search_catalog(db):
    board = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.BOARD,
        slug="cbse-s",
        code="CBSE-S",
        name_en="CBSE",
        name_hi="सीबीएसई",
    )
    cls = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.CLASS_LEVEL,
        parent=board,
        slug="class-10-s",
        code="CBSE-10-S",
        name_en="Class 10",
        name_hi="कक्षा 10",
    )
    subj_m = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.SUBJECT,
        parent=cls,
        slug="mathematics-s",
        code="CBSE-10-M-S",
        name_en="Mathematics",
        name_hi="गणित",
    )
    subj_p = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.SUBJECT,
        parent=cls,
        slug="physics-s",
        code="CBSE-10-P-S",
        name_en="Physics",
        name_hi="भौतिकी",
    )
    tag_f = Tag.objects.create(slug="exam-important", name_en="Exam Important")

    book = SourceBook.objects.create(
        slug="ncert-10-maths-s",
        title="NCERT Class 10 Mathematics",
        primary_lang="hin+eng",
        license=SourceBook.License.NCERT_OER,
        visibility=SourceBook.Visibility.PUBLIC_OPEN,
        status=SourceBook.Status.VERIFIED,
    )
    book.taxonomy_nodes.set([board, cls, subj_m])
    ch = BookChapter.objects.create(
        book=book, slug="ch-4", title_en="Quadratic Equations", title_hi="द्विघात समीकरण"
    )

    c1 = TopicChunk.objects.create(
        book=book,
        chapter=ch,
        slug="quadratic-formula",
        title_en="Quadratic Formula",
        title_hi="द्विघात समीकरण सूत्र",
        language="hin+eng",
        visibility=book.visibility,
        board_id=board.id,
        class_level_id=cls.id,
        subject_id=subj_m.id,
        page_start=73,
        page_end=76,
        body_markdown=(
            "Use the **quadratic formula** $x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}$ to find roots. "
            "**Example 1:** Solve $x^2 - 5x + 6 = 0$."
        ),
    )
    c1.taxonomy_nodes.set([board, cls, subj_m])
    c1.tags.set([tag_f])
    enrich_topic_chunk(c1)
    verify_topic_chunk(c1, sync_index=True)

    c2 = TopicChunk.objects.create(
        book=book,
        chapter=ch,
        slug="light-reflection-hi",
        title_en="Reflection of Light",
        title_hi="प्रकाश का परावर्तन",
        language="hin",
        visibility=book.visibility,
        board_id=board.id,
        class_level_id=cls.id,
        subject_id=subj_p.id,
        page_start=101,
        page_end=105,
        body_markdown="प्रकाश का परावर्तन और गोलीय दर्पण के नियम। समतल दर्पण में प्रतिबिंब।",
    )
    c2.taxonomy_nodes.set([board, cls, subj_p])
    enrich_topic_chunk(c2)
    verify_topic_chunk(c2, sync_index=True)

    return {"board": board, "cls": cls, "subj_m": subj_m, "subj_p": subj_p, "c1": c1, "c2": c2}


@pytest.mark.django_db
def test_public_search_en_hi_hinglish_typo_facets_and_compact_payload(seeded_search_catalog):
    client = Client()

    # 1. Hybrid multi-word EN search
    resp = client.get(
        "/api/v1/search",
        {"q": "quadratic formula roots", "has_formulas": "true", "tags": "exam-important"},
    )
    assert resp.status_code == 200
    assert "s-maxage=300" in resp["Cache-Control"]
    assert "ETag" in resp
    assert len(resp.content) < 15 * 1024

    data = resp.json()
    assert data["mode"] == "hybrid"
    assert len(data["items"]) >= 1
    first = data["items"][0]
    assert first["slug"] == "quadratic-formula"
    assert "<mark>" in first["snippet"].lower()
    assert "body_markdown" not in first
    assert "blocks" not in first
    assert data["facets"]["scope"]["v1"] >= 1
    assert data["facets"]["scope"]["v2"] == 0
    assert any(s["slug"] == "mathematics-s" for s in data["facets"]["subjects"])

    # 2. Hinglish query finds Hindi Devanagari topic
    resp_hi = client.get("/api/v1/search", {"q": "dwighat samikaran", "lang": "hi"})
    assert resp_hi.status_code == 200
    items_hi = resp_hi.json()["items"]
    assert any(it["slug"] == "quadratic-formula" for it in items_hi)
    assert items_hi[0]["lang"] == "hi"
    assert items_hi[0]["fallback"] is False

    # 3. Typo-tolerant search (quadratc -> Quadratic Formula)
    resp_typo = client.get("/api/v1/search", {"q": "quadratc", "mode": "keyword"})
    assert resp_typo.status_code == 200
    assert any(it["slug"] == "quadratic-formula" for it in resp_typo.json()["items"])

    # 4. scope=v2 forward-compatible empty response
    resp_v2 = client.get("/api/v1/search", {"q": "quadratic", "scope": "v2"})
    assert resp_v2.status_code == 200
    assert resp_v2.json()["items"] == []
    assert resp_v2.json()["facets"]["scope"]["v2"] == 0

    # 5. Cursor pagination + invalid cursor 400 RFC 7807
    resp_page1 = client.get("/api/v1/search", {"limit": 1})
    assert resp_page1.status_code == 200
    next_cursor = resp_page1.json()["next_cursor"]
    assert next_cursor is not None
    resp_page2 = client.get("/api/v1/search", {"limit": 1, "cursor": next_cursor})
    assert resp_page2.status_code == 200
    assert resp_page2.json()["items"][0]["id"] != resp_page1.json()["items"][0]["id"]

    resp_bad = client.get("/api/v1/search", {"cursor": "not-valid-base64!!!"})
    assert resp_bad.status_code == 400
    assert resp_bad["Content-Type"].startswith("application/problem+json")


@pytest.mark.django_db
def test_public_search_suggest_en_hinglish_typo_and_short_query(seeded_search_catalog):
    client = Client()

    # Short query (< 2 chars) returns empty list immediately
    resp_short = client.get("/api/v1/search/suggest", {"q": "q"})
    assert resp_short.status_code == 200
    assert resp_short.json()["items"] == []

    # EN prefix
    resp_en = client.get("/api/v1/search/suggest", {"q": "quad"})
    assert resp_en.status_code == 200
    assert "s-maxage=300" in resp_en["Cache-Control"]
    items = resp_en.json()["items"]
    assert any(it["slug"] == "quadratic-formula" for it in items)
    assert items[0]["kind"] == "topic"
    assert items[0]["breadcrumb"] == ["CBSE", "Class 10", "Mathematics"]

    # Hinglish prefix
    resp_hinglish = client.get("/api/v1/search/suggest", {"q": "prakash", "lang": "hi"})
    assert resp_hinglish.status_code == 200
    assert any(it["slug"] == "light-reflection-hi" for it in resp_hinglish.json()["items"])

    # Typo prefix
    resp_typo = client.get("/api/v1/search/suggest", {"q": "quadratc"})
    assert resp_typo.status_code == 200
    assert any(it["slug"] == "quadratic-formula" for it in resp_typo.json()["items"])
