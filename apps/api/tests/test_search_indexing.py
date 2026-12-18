"""Tests for weighted A/B/C/D FTS ranking, embedding providers, and Redis query-embedding cache."""

from __future__ import annotations

import math

import pytest
from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db.models import F

from library.models import SourceBook, TopicChunk
from library.search.embeddings import (
    DeterministicEmbeddingProvider,
    get_cached_query_embedding,
)
from library.search.indexing import index_topic_chunk_record


def test_deterministic_embedding_provider_normalized_and_similar():
    provider = DeterministicEmbeddingProvider()
    v1 = provider.embed_document("Quadratic equations and quadratic formula roots")
    v2 = provider.embed_query("quadratic formula roots")
    v3 = provider.embed_query("photosynthesis chlorophyll leaves")

    assert len(v1) == 384
    norm = math.sqrt(sum(x * x for x in v1))
    assert abs(norm - 1.0) < 1e-4

    sim_close = sum(a * b for a, b in zip(v1, v2))
    sim_far = sum(a * b for a, b in zip(v1, v3))
    assert sim_close > sim_far


@pytest.mark.django_db
def test_redis_query_embedding_cache_hit():
    import uuid

    nonce = uuid.uuid4().hex
    query = f"unique cache probe quadratic formula {nonce}"
    vec1, hit1 = get_cached_query_embedding(query)
    vec2, hit2 = get_cached_query_embedding(f"  UNIQUE   cache probe quadratic formula {nonce} ")
    assert len(vec1) == 384
    assert hit1 is False
    assert hit2 is True
    assert vec1 == vec2


@pytest.mark.django_db
def test_weighted_search_vector_title_outranks_body_mention():
    book = SourceBook.objects.create(
        slug="rank-book",
        title="Maths Rank Test",
        license=SourceBook.License.NCERT_OER,
        visibility=SourceBook.Visibility.PUBLIC_OPEN,
        status=SourceBook.Status.VERIFIED,
    )

    title_chunk = TopicChunk.objects.create(
        book=book,
        slug="title-match",
        title_en="Quadratic Equations",
        body_markdown="General introduction to algebra and polynomials.",
        visibility=SourceBook.Visibility.PUBLIC_OPEN,
        status=TopicChunk.Status.VERIFIED,
    )
    body_chunk = TopicChunk.objects.create(
        book=book,
        slug="body-match",
        title_en="Linear Graphs",
        body_markdown="Sometimes linear graphs intersect quadratic equations in coordinate geometry.",
        visibility=SourceBook.Visibility.PUBLIC_OPEN,
        status=TopicChunk.Status.VERIFIED,
    )

    index_topic_chunk_record(title_chunk, compute_embedding=True)
    index_topic_chunk_record(body_chunk, compute_embedding=True)

    sq = SearchQuery("quadratic equations", config="simple", search_type="plain")
    ranked = list(
        TopicChunk.objects.filter(book=book)
        .annotate(rank=SearchRank(F("search_vector"), sq, weights=[0.1, 0.2, 0.4, 1.0]))
        .order_by("-rank")
        .values_list("slug", "rank")
    )
    assert ranked[0][0] == "title-match"
    assert ranked[0][1] > ranked[1][1]
