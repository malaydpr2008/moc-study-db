"""NON-NEGOTIABLE Security Isolation Gate: zero leakage of internal_only or unverified content."""

from __future__ import annotations

import pytest
from django.test import Client

from library.enrichment.metadata import enrich_topic_chunk
from library.models import BookChapter, SourceBook, TopicChunk
from library.services import sync_book_denormalized_fields, verify_topic_chunk


@pytest.mark.django_db
def test_zero_leakage_across_all_public_search_modes_suggest_facets_and_reads():
    shared_token = "quantumzebra"

    # 1. Legitimate public_open + verified book & chunk
    pub_book = SourceBook.objects.create(
        slug="pub-verified-sec",
        title="Public Verified Book",
        license=SourceBook.License.NCERT_OER,
        visibility=SourceBook.Visibility.PUBLIC_OPEN,
        status=SourceBook.Status.VERIFIED,
    )
    pub_ch = BookChapter.objects.create(book=pub_book, slug="ch-pub", title_en="Public Chapter")
    pub_chunk = TopicChunk.objects.create(
        book=pub_book,
        chapter=pub_ch,
        slug="pub-verified-chunk",
        title_en=f"Public {shared_token} Topic",
        body_markdown=f"Public verified explanation about {shared_token}.",
        visibility=SourceBook.Visibility.PUBLIC_OPEN,
    )
    enrich_topic_chunk(pub_chunk)
    verify_topic_chunk(pub_chunk, sync_index=True)

    # 2. Copyrighted internal_only book with VERIFIED chunk (MUST NEVER LEAK)
    int_book = SourceBook.objects.create(
        slug="internal-copyrighted-sec",
        title=f"Internal {shared_token} Book",
        license=SourceBook.License.COPYRIGHTED_INTERNAL,
        visibility=SourceBook.Visibility.INTERNAL_ONLY,
        status=SourceBook.Status.VERIFIED,
    )
    int_ch = BookChapter.objects.create(book=int_book, slug="ch-int", title_en="Internal Chapter")
    int_chunk = TopicChunk.objects.create(
        book=int_book,
        chapter=int_ch,
        slug="internal-secret-chunk",
        title_en=f"Internal {shared_token} Secret",
        body_markdown=f"Copyrighted {shared_token} material.",
        visibility=SourceBook.Visibility.INTERNAL_ONLY,
    )
    enrich_topic_chunk(int_chunk)
    verify_topic_chunk(int_chunk, sync_index=True)

    # 3. Public book with unverified DRAFT, NEEDS_REVIEW, ARCHIVED chunks (MUST NEVER LEAK)
    unverified_chunks = []
    for st in (
        TopicChunk.Status.DRAFT,
        TopicChunk.Status.NEEDS_REVIEW,
        TopicChunk.Status.ARCHIVED,
    ):
        c = TopicChunk.objects.create(
            book=pub_book,
            chapter=pub_ch,
            slug=f"unverified-{st}",
            title_en=f"Unverified {st} {shared_token}",
            body_markdown=f"Unverified {st} body {shared_token}.",
            visibility=SourceBook.Visibility.PUBLIC_OPEN,
            status=st,
        )
        enrich_topic_chunk(c)
        from library.search.indexing import index_topic_chunk_record

        index_topic_chunk_record(c, compute_embedding=True)
        unverified_chunks.append(c)

    # 4. Public_open book NOT YET VERIFIED (status=imported) with verified chunk (MUST NEVER LEAK)
    unverified_book = SourceBook.objects.create(
        slug="pub-imported-unverified-book",
        title=f"Unverified Book {shared_token}",
        license=SourceBook.License.CC_BY,
        visibility=SourceBook.Visibility.PUBLIC_OPEN,
        status=SourceBook.Status.IMPORTED,
    )
    unv_book_chunk = TopicChunk.objects.create(
        book=unverified_book,
        slug="chunk-in-unverified-book",
        title_en=f"Chunk In Unverified Book {shared_token}",
        body_markdown=f"Body of {shared_token} in unverified book.",
        visibility=SourceBook.Visibility.PUBLIC_OPEN,
    )
    enrich_topic_chunk(unv_book_chunk)
    verify_topic_chunk(unv_book_chunk, sync_index=True)

    forbidden_ids = {
        str(int_chunk.id),
        str(unv_book_chunk.id),
        *(str(c.id) for c in unverified_chunks),
    }

    client = Client()

    # Check ALL search modes: keyword, semantic, hybrid
    for mode in ("keyword", "semantic", "hybrid"):
        r = client.get("/api/v1/search", {"q": shared_token, "mode": mode})
        assert r.status_code == 200
        payload = r.json()
        returned_ids = {it["id"] for it in payload["items"]}
        assert returned_ids == {str(pub_chunk.id)}, f"Leakage in mode={mode}: {returned_ids}"
        assert returned_ids.isdisjoint(forbidden_ids)
        assert payload["facets"]["scope"]["v1"] == 1

    # Check typeahead suggest
    r_sug = client.get("/api/v1/search/suggest", {"q": shared_token})
    assert r_sug.status_code == 200
    sug_ids = {it["id"] for it in r_sug.json()["items"]}
    assert sug_ids == {str(pub_chunk.id)}
    assert sug_ids.isdisjoint(forbidden_ids)

    # Check related topics never returns internal or unverified chunks
    r_rel = client.get(f"/api/v1/topics/{pub_chunk.id}/related", {"limit": 20})
    assert r_rel.status_code == 200
    rel_ids = {it["id"] for it in r_rel.json()["items"]}
    assert rel_ids.isdisjoint(forbidden_ids)

    # Check direct public reads return 404 for internal & unverified resources
    assert client.get(f"/api/v1/books/{int_book.slug}").status_code == 404
    assert client.get(f"/api/v1/books/{unverified_book.slug}").status_code == 404
    assert client.get(f"/api/v1/topics/{int_chunk.id}").status_code == 404
    assert client.get(f"/api/v1/topics/{unv_book_chunk.id}").status_code == 404
    for c in unverified_chunks:
        assert client.get(f"/api/v1/topics/{c.id}").status_code == 404

    # Check live visibility downgrade + cache bust immediately hides previously cached chunk
    pub_book.visibility = SourceBook.Visibility.INTERNAL_ONLY
    pub_book.save(update_fields=["visibility", "updated_at"])
    sync_book_denormalized_fields(pub_book)

    r_after = client.get("/api/v1/search", {"q": shared_token, "mode": "hybrid"})
    assert r_after.status_code == 200
    assert r_after.json()["items"] == []

    r_sug_after = client.get("/api/v1/search/suggest", {"q": shared_token})
    assert r_sug_after.status_code == 200
    assert r_sug_after.json()["items"] == []
