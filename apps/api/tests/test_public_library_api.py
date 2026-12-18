"""Integration tests for public /api/v1/books, /chapters, /topics, /related, lang fallback, and ETag 304."""

from __future__ import annotations

import pytest
from django.test import Client

from library.enrichment.metadata import enrich_topic_chunk
from library.models import BookChapter, SourceBook, TopicChunk
from library.services import override_chunk_metadata, verify_topic_chunk
from taxonomy.models import TaxonomyNode


@pytest.mark.django_db
def test_public_library_browsing_related_lang_fallback_and_etag_304():
    board = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.BOARD,
        slug="cbse-lib",
        code="CBSE-LIB",
        name_en="CBSE",
        name_hi="सीबीएसई",
    )
    cls = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.CLASS_LEVEL,
        parent=board,
        slug="class-10-lib",
        code="CBSE-10-LIB",
        name_en="Class 10",
        name_hi="कक्षा 10",
    )
    subj = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.SUBJECT,
        parent=cls,
        slug="maths-lib",
        code="CBSE-10-M-LIB",
        name_en="Mathematics",
        name_hi="गणित",
    )

    book = SourceBook.objects.create(
        slug="ncert-maths-lib",
        title="NCERT Class 10 Maths",
        primary_lang="eng",
        license=SourceBook.License.NCERT_OER,
        visibility=SourceBook.Visibility.PUBLIC_OPEN,
        status=SourceBook.Status.VERIFIED,
    )
    book.taxonomy_nodes.set([board, cls, subj])
    chapter = BookChapter.objects.create(
        book=book,
        chapter_number="4",
        slug="ch-4-quad",
        title_en="Quadratic Equations",
        title_hi="",
        sort_order=1,
    )

    c1 = TopicChunk.objects.create(
        book=book,
        chapter=chapter,
        slug="roots-by-formula",
        title_en="Roots by Quadratic Formula",
        title_hi="",
        language="eng",
        visibility=book.visibility,
        board_id=board.id,
        class_level_id=cls.id,
        subject_id=subj.id,
        page_start=73,
        page_end=75,
        body_markdown="Find roots of quadratic equations using $x = (-b \\pm \\sqrt{D}) / 2a$.",
    )
    c2 = TopicChunk.objects.create(
        book=book,
        chapter=chapter,
        slug="nature-of-roots",
        title_en="Nature of Roots and Discriminant",
        title_hi="मूलों की प्रकृति",
        language="hin+eng",
        visibility=book.visibility,
        board_id=board.id,
        class_level_id=cls.id,
        subject_id=subj.id,
        page_start=76,
        page_end=78,
        body_markdown="The discriminant $D = b^2 - 4ac$ determines the nature of quadratic roots.",
    )
    for c in (c1, c2):
        enrich_topic_chunk(c)
        verify_topic_chunk(c, sync_index=True)

    override_chunk_metadata(c1, keywords=["quadratic formula"])
    client = Client()

    # 1. /api/v1/books with facets & edge cache headers
    r_books = client.get("/api/v1/books", {"board": "cbse-lib"})
    assert r_books.status_code == 200
    assert "s-maxage=3600" in r_books["Cache-Control"]
    assert "stale-if-error=604800" in r_books["Cache-Control"]
    assert "ETag" in r_books
    books_data = r_books.json()
    assert books_data["total"] == 1
    assert books_data["items"][0]["slug"] == "ncert-maths-lib"
    assert books_data["items"][0]["verified_topic_count"] == 2

    # 2. /api/v1/books/{slug} + X-Content-License + language fallback
    r_detail = client.get("/api/v1/books/ncert-maths-lib", {"lang": "hi"})
    assert r_detail.status_code == 200
    assert r_detail["X-Content-License"] == "ncert_oer"
    detail = r_detail.json()
    assert detail["chapters"][0]["title"] == "Quadratic Equations"
    assert detail["chapters"][0]["lang"] == "en"
    assert detail["chapters"][0]["fallback"] is True

    # 3. /api/v1/books/{slug}/chapters/{chapter_slug}
    r_ch = client.get("/api/v1/books/ncert-maths-lib/chapters/ch-4-quad")
    assert r_ch.status_code == 200
    assert r_ch["X-Content-License"] == "ncert_oer"
    assert len(r_ch.json()["topics"]) == 2

    # 4. /api/v1/topics/{id} strips _manual_overrides & supports If-None-Match -> 304
    r_topic = client.get(f"/api/v1/topics/{c1.id}")
    assert r_topic.status_code == 200
    assert r_topic["X-Content-License"] == "ncert_oer"
    topic_data = r_topic.json()
    assert "_manual_overrides" not in topic_data["metadata"]
    assert topic_data["body_markdown"]
    etag = r_topic["ETag"]

    r_304 = client.get(f"/api/v1/topics/{c1.id}", HTTP_IF_NONE_MATCH=etag)
    assert r_304.status_code == 304
    assert r_304["ETag"] == etag

    # 5. /api/v1/topics/{id}/related returns c2 (excluding c1 itself)
    r_rel = client.get(f"/api/v1/topics/{c1.id}/related", {"limit": 5})
    assert r_rel.status_code == 200
    rel_ids = [it["id"] for it in r_rel.json()["items"]]
    assert str(c1.id) not in rel_ids
    assert str(c2.id) in rel_ids
