"""Tests for automated bilingual metadata enrichment, Hinglish transliteration, and override protection."""

from __future__ import annotations

import pytest

from library.enrichment.metadata import MANUAL_OVERRIDES_KEY, enrich_topic_chunk
from library.enrichment.transliterate import generate_hinglish_aliases, transliterate_devanagari
from library.models import BookChapter, SourceBook, TopicChunk
from library.services import override_chunk_metadata, verify_topic_chunk
from taxonomy.models import Tag, TaxonomyNode


def test_devanagari_to_hinglish_transliteration_and_variants():
    assert "samikaran" in transliterate_devanagari("द्विघात समीकरण")
    aliases = generate_hinglish_aliases(["द्विघात समीकरण", "प्रकाश परावर्तन $E=mc^2$"])
    assert any("dvighat samikaran" in a for a in aliases)
    assert any("dwighat samikaran" in a for a in aliases)
    assert any("prakash paravartan" in a or "prakash pravartan" in a for a in aliases)
    # LaTeX formula stripped cleanly
    assert all("$" not in a for a in aliases)


@pytest.mark.django_db
def test_enrich_english_and_hindi_chunks_and_preserve_manual_overrides():
    board = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.BOARD, slug="cbse-enr", code="CBSE-ENR", name_en="CBSE"
    )
    cls = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.CLASS_LEVEL,
        parent=board,
        slug="class-10-enr",
        code="CBSE-10-ENR",
        name_en="Class 10",
    )
    subj = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.SUBJECT,
        parent=cls,
        slug="maths-enr",
        code="CBSE-10-M-04",
        name_en="Mathematics",
    )
    tag = Tag.objects.create(slug="formulas", name_en="Formulas", category=Tag.Category.CUSTOM)

    book = SourceBook.objects.create(
        slug="enr-book-bilingual",
        title="Bilingual Maths",
        primary_lang="hin+eng",
        license=SourceBook.License.NCERT_OER,
        visibility=SourceBook.Visibility.PUBLIC_OPEN,
        status=SourceBook.Status.VERIFIED,
    )
    book.taxonomy_nodes.set([board, cls, subj])
    chapter = BookChapter.objects.create(
        book=book, slug="ch-1", title_en="Quadratic Equations", title_hi="द्विघात समीकरण"
    )

    chunk = TopicChunk.objects.create(
        book=book,
        chapter=chapter,
        slug="quadratic-formula",
        title_en="Quadratic Formula",
        title_hi="द्विघात समीकरण सूत्र",
        heading_path=["Chapter 4", "द्विघात समीकरण"],
        language="hin+eng",
        visibility=book.visibility,
        board_id=board.id,
        class_level_id=cls.id,
        subject_id=subj.id,
        body_markdown=(
            "The **discriminant** determines the nature of roots.\n\n"
            "$$x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}$$\n\n"
            "**Example 1:** Solve $x^2 - 5x + 6 = 0$.\n\n"
            "Exercise 4.2: Find the roots of the following equations.\n"
        ),
    )
    chunk.taxonomy_nodes.set([board, cls, subj])

    enrich_topic_chunk(chunk)
    chunk.refresh_from_db()

    meta = chunk.metadata
    assert "discriminant" in [k.lower() for k in meta["keywords"]]
    assert "CBSE-10-M-04" in meta["syllabus_codes"]
    assert meta["content_signals"]["has_formulas"] is True
    assert meta["content_signals"]["has_examples"] is True
    assert meta["content_signals"]["has_exercises"] is True
    assert any("dvighat" in a or "dwighat" in a for a in chunk.search_aliases)
    assert chunk.difficulty == TopicChunk.Difficulty.STANDARD

    # Apply manual editorial overrides
    override_chunk_metadata(
        chunk,
        keywords=["custom-kw-only"],
        search_aliases=["my custom hinglish alias"],
        summary_en="Custom staff summary.",
        tag_slugs=[tag.slug],
    )
    chunk.refresh_from_db()
    assert chunk.version == 2
    assert chunk.metadata["keywords"] == ["custom-kw-only"]
    assert chunk.search_aliases == ["my custom hinglish alias"]
    assert chunk.tag_slugs == ["formulas"]
    assert set(chunk.metadata[MANUAL_OVERRIDES_KEY]) >= {
        "keywords",
        "search_aliases",
        "summary_en",
    }

    # Re-enrich with force=False must preserve manual overrides
    enrich_topic_chunk(chunk, force=False)
    chunk.refresh_from_db()
    assert chunk.metadata["keywords"] == ["custom-kw-only"]
    assert chunk.search_aliases == ["my custom hinglish alias"]
    assert chunk.metadata["summary_en"] == "Custom staff summary."

    # Re-enrich with force=True resets overrides
    enrich_topic_chunk(chunk, force=True)
    chunk.refresh_from_db()
    assert MANUAL_OVERRIDES_KEY not in chunk.metadata
    assert "custom-kw-only" not in chunk.metadata["keywords"]
    assert any("dvighat" in a or "dwighat" in a for a in chunk.search_aliases)

    # Verify populates embedding & search_vector
    verify_topic_chunk(chunk, sync_index=True)
    chunk.refresh_from_db()
    assert chunk.status == TopicChunk.Status.VERIFIED
    assert chunk.search_vector is not None
    assert chunk.embedding is not None
    assert len(chunk.embedding) == 384
    assert "quadratic formula" in chunk.suggest_text
