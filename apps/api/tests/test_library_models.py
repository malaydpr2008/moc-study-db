"""Unit tests for V1 library models, constraints, visibility propagation, and chunk versioning."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from library.models import BookChapter, BookPage, ImportJob, SourceBook, TopicChunk
from library.services import sync_book_denormalized_fields, update_topic_chunk
from taxonomy.models import TaxonomyNode


@pytest.mark.django_db
def test_sourcebook_defaults_and_copyright_guardrail():
    book = SourceBook.objects.create(slug="test-ref-book", title="Reference Book")
    assert book.visibility == SourceBook.Visibility.INTERNAL_ONLY
    assert book.license == SourceBook.License.COPYRIGHTED_INTERNAL
    assert book.status == SourceBook.Status.DRAFT

    book.visibility = SourceBook.Visibility.PUBLIC_OPEN
    with pytest.raises(ValidationError):
        book.full_clean()

    with pytest.raises(IntegrityError):
        book.save()


@pytest.mark.django_db
def test_bookpage_and_chapter_constraints():
    book = SourceBook.objects.create(
        slug="open-book",
        title="Open Math",
        license=SourceBook.License.NCERT_OER,
        visibility=SourceBook.Visibility.PUBLIC_OPEN,
    )
    BookPage.objects.create(book=book, page_number=1, raw_markdown="p1")
    with pytest.raises(IntegrityError), transaction.atomic():
        BookPage.objects.create(book=book, page_number=1, raw_markdown="dup")

    with pytest.raises(IntegrityError), transaction.atomic():
        BookChapter.objects.create(book=book, slug="bad-range", page_start=10, page_end=5)


@pytest.mark.django_db
def test_denormalized_sync_and_topicchunk_version_increment():
    board = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.BOARD, slug="cbse-t", code="cbse-t", name_en="CBSE"
    )
    cls = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.CLASS_LEVEL,
        parent=board,
        slug="c10-t",
        code="c10-t",
        name_en="Class 10",
    )
    subj = TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.SUBJECT, parent=cls, slug="math-t", code="math-t", name_en="Math"
    )

    book = SourceBook.objects.create(
        slug="sync-book",
        title="Sync Test",
        license=SourceBook.License.NCERT_OER,
        visibility=SourceBook.Visibility.INTERNAL_ONLY,
    )
    book.taxonomy_nodes.set([board, cls, subj])

    chunk = TopicChunk.objects.create(
        book=book,
        slug="chunk-1",
        body_markdown="Initial text",
        status=TopicChunk.Status.VERIFIED,
    )
    assert chunk.version == 1
    assert TopicChunk.objects.public_verified().filter(id=chunk.id).count() == 0

    book.visibility = SourceBook.Visibility.PUBLIC_OPEN
    book.status = SourceBook.Status.VERIFIED
    book.save()
    sync_book_denormalized_fields(book)
    chunk.refresh_from_db()

    assert chunk.visibility == SourceBook.Visibility.PUBLIC_OPEN
    assert chunk.board_id == board.id
    assert chunk.class_level_id == cls.id
    assert chunk.subject_id == subj.id
    assert TopicChunk.objects.public_verified().filter(id=chunk.id).count() == 1

    updated = update_topic_chunk(
        chunk,
        body_markdown="Worked Example: Solve $x^2 = 4$.",
        title_en="Updated Title",
    )
    assert updated.version == 2
    assert updated.has_formulas is True
    assert updated.has_examples is True
    assert updated.metadata["formula_count"] == 1

    job = ImportJob.objects.create(
        book=book,
        source_format=ImportJob.SourceFormat.MARKDOWN,
        source_checksum="A" * 64,
    )
    assert job.source_checksum == "a" * 64
