"""Automated tests for idempotent seed_superadmin and seed_taxonomy commands."""
from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError

from taxonomy.models import Tag, TaxonomyNode


@pytest.mark.django_db
def test_seed_superadmin_fails_fast_without_credentials(monkeypatch):
    monkeypatch.delenv("SUPERADMIN_USERNAME", raising=False)
    monkeypatch.delenv("SUPERADMIN_EMAIL", raising=False)
    monkeypatch.delenv("SUPERADMIN_PASSWORD", raising=False)

    with pytest.raises(CommandError):
        call_command("seed_superadmin")


@pytest.mark.django_db
def test_seed_superadmin_is_idempotent():
    User = get_user_model()
    call_command(
        "seed_superadmin",
        username="rootadmin",
        email="root@moc-study-db.local",
        password="StrongTestPassword123!",
    )
    first_user = User.objects.get(username="rootadmin")
    assert first_user.is_superuser is True
    assert first_user.is_staff is True
    assert first_user.check_password("StrongTestPassword123!")

    # Re-run with updated password — preserves UUID, no duplicate
    call_command(
        "seed_superadmin",
        username="rootadmin",
        email="root@moc-study-db.local",
        password="UpdatedTestPassword456!",
    )
    assert User.objects.filter(username="rootadmin").count() == 1
    second_user = User.objects.get(username="rootadmin")
    assert second_user.id == first_user.id
    assert second_user.check_password("UpdatedTestPassword456!")


@pytest.mark.django_db
def test_seed_taxonomy_is_idempotent_and_bilingual():
    call_command("seed_taxonomy")
    first_node_ids = set(TaxonomyNode.objects.values_list("id", flat=True))
    first_tag_ids = set(Tag.objects.values_list("id", flat=True))

    # 2 boards + (2 * 7 classes) + (2 * 7 * 6 subjects) = 2 + 14 + 84 = 100 nodes
    assert len(first_node_ids) == 100
    assert len(first_tag_ids) == 6

    cbse = TaxonomyNode.objects.get(parent=None, slug="cbse")
    assert "सीबीएसई" in cbse.name_hi
    rbse = TaxonomyNode.objects.get(parent=None, slug="rbse")
    assert "आरबीएसई" in rbse.name_hi

    # Second run preserves exact counts and UUIDs
    call_command("seed_taxonomy")
    assert set(TaxonomyNode.objects.values_list("id", flat=True)) == first_node_ids
    assert set(Tag.objects.values_list("id", flat=True)) == first_tag_ids
