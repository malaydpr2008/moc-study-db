"""Model tests for TaxonomyNode hierarchy, uniqueness, cycle rejection, and Tag."""
from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from taxonomy.models import Tag, TaxonomyNode


@pytest.mark.django_db
def test_taxonomy_root_slug_must_be_unique():
    TaxonomyNode.objects.create(kind=TaxonomyNode.Kind.BOARD, slug="cbse", name_en="CBSE")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            TaxonomyNode.objects.create(
                kind=TaxonomyNode.Kind.BOARD, slug="cbse", name_en="CBSE Duplicate"
            )


@pytest.mark.django_db
def test_taxonomy_sibling_slug_unique_but_reusable_across_parents():
    board = TaxonomyNode.objects.create(kind=TaxonomyNode.Kind.BOARD, slug="cbse", name_en="CBSE")
    class9 = TaxonomyNode.objects.create(
        parent=board, kind=TaxonomyNode.Kind.CLASS_LEVEL, slug="class-9", name_en="Class 9"
    )
    class10 = TaxonomyNode.objects.create(
        parent=board, kind=TaxonomyNode.Kind.CLASS_LEVEL, slug="class-10", name_en="Class 10"
    )

    TaxonomyNode.objects.create(
        parent=class9, kind=TaxonomyNode.Kind.SUBJECT, slug="mathematics", name_en="Mathematics"
    )
    # Same slug under a different parent is allowed
    math10 = TaxonomyNode.objects.create(
        parent=class10, kind=TaxonomyNode.Kind.SUBJECT, slug="mathematics", name_en="Mathematics"
    )
    assert math10.slug == "mathematics"

    # Duplicate slug under the same parent fails
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            TaxonomyNode.objects.create(
                parent=class10,
                kind=TaxonomyNode.Kind.SUBJECT,
                slug="mathematics",
                name_en="Mathematics Duplicate",
            )


@pytest.mark.django_db
def test_taxonomy_code_uniqueness_when_set():
    TaxonomyNode.objects.create(
        kind=TaxonomyNode.Kind.BOARD, slug="cbse", code="cbse", name_en="CBSE"
    )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            TaxonomyNode.objects.create(
                kind=TaxonomyNode.Kind.BOARD, slug="rbse", code="cbse", name_en="RBSE"
            )


@pytest.mark.django_db
def test_taxonomy_rejects_self_parent_and_multi_hop_cycles():
    board = TaxonomyNode.objects.create(kind=TaxonomyNode.Kind.BOARD, slug="cbse", name_en="CBSE")
    cls = TaxonomyNode.objects.create(
        parent=board, kind=TaxonomyNode.Kind.CLASS_LEVEL, slug="class-10", name_en="Class 10"
    )
    subj = TaxonomyNode.objects.create(
        parent=cls, kind=TaxonomyNode.Kind.SUBJECT, slug="math", name_en="Mathematics"
    )

    # Self-parenting rejected by clean()
    board.parent = board
    with pytest.raises(ValidationError):
        board.clean()

    # Self-parenting rejected at DB level via CheckConstraint
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            TaxonomyNode.objects.filter(pk=board.pk).update(parent_id=board.pk)

    # Multi-hop cycle (board -> cls -> subj -> board) rejected by clean()
    board.refresh_from_db()
    board.parent = subj
    with pytest.raises(ValidationError):
        board.clean()


@pytest.mark.django_db
def test_tag_slug_uniqueness_and_categories():
    t = Tag.objects.create(
        slug="ncert",
        name_en="NCERT",
        name_hi="एनसीईआरटी",
        category=Tag.Category.EXAM_FOCUS,
    )
    assert t.slug == "ncert"

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Tag.objects.create(slug="ncert", name_en="Duplicate NCERT")
