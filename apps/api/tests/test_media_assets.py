"""Tests for MediaAsset SHA-256 deduplication, path/size validation, and internal_only isolation."""
from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from media_assets.models import MediaAsset

SHA_A = "a" * 64
SHA_B = "b" * 64


@pytest.mark.django_db
def test_media_asset_defaults_to_internal_only_and_enforces_sha256_uniqueness():
    asset = MediaAsset.objects.create(
        kind=MediaAsset.Kind.SOURCE_PDF,
        sha256=SHA_A,
        storage_path="pdfs/a/sample.pdf",
        mime_type="application/pdf",
        size_bytes=1024,
    )
    assert asset.visibility == MediaAsset.Visibility.INTERNAL_ONLY

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            MediaAsset.objects.create(
                kind=MediaAsset.Kind.SOURCE_PDF,
                sha256=SHA_A,
                storage_path="pdfs/a/duplicate.pdf",
                mime_type="application/pdf",
                size_bytes=1024,
            )


@pytest.mark.django_db
def test_media_asset_validation_rejects_bad_sha256_traversal_and_negative_size():
    bad_hash = MediaAsset(
        kind=MediaAsset.Kind.DIAGRAM,
        sha256="not-a-valid-sha256",
        storage_path="diagrams/ok.png",
        mime_type="image/png",
        size_bytes=100,
    )
    with pytest.raises(ValidationError):
        bad_hash.full_clean()

    traversal = MediaAsset(
        kind=MediaAsset.Kind.DIAGRAM,
        sha256=SHA_B,
        storage_path="../etc/passwd",
        mime_type="image/png",
        size_bytes=100,
    )
    with pytest.raises(ValidationError):
        traversal.full_clean()

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            MediaAsset.objects.create(
                kind=MediaAsset.Kind.DIAGRAM,
                sha256=SHA_B,
                storage_path="diagrams/neg.png",
                mime_type="image/png",
                size_bytes=-1,
            )


@pytest.mark.django_db
def test_media_asset_public_queryset_strictly_excludes_internal_only():
    internal = MediaAsset.objects.create(
        kind=MediaAsset.Kind.SOURCE_PDF,
        sha256=SHA_A,
        storage_path="pdfs/internal.pdf",
        mime_type="application/pdf",
        size_bytes=500,
        visibility=MediaAsset.Visibility.INTERNAL_ONLY,
    )
    public = MediaAsset.objects.create(
        kind=MediaAsset.Kind.CROPPED_FIGURE,
        sha256=SHA_B,
        storage_path="figures/public.png",
        mime_type="image/png",
        size_bytes=250,
        visibility=MediaAsset.Visibility.PUBLIC_OPEN,
    )

    public_ids = list(MediaAsset.objects.public().values_list("id", flat=True))
    assert public.id in public_ids
    assert internal.id not in public_ids
