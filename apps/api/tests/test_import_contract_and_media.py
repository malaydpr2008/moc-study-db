"""Unit tests for Content Import Contract v1.0, ZIP safety, SHA-256 MediaAsset dedupe, and link rewriting."""

from __future__ import annotations

import base64
import io
import json
import zipfile

import pytest

from library.ingestion.contract import (
    ContractValidationError,
    load_json_bundle,
    load_markdown_input,
    load_zip_bundle,
)
from library.ingestion.media import (
    canonical_media_url,
    ingest_media_bytes,
    rewrite_markdown_image_links,
)
from media_assets.models import MediaAsset
from tests.fixtures.bundles.builder import (
    EN_UNIQUE_PNG,
    build_english_quadratic_bundle_bytes,
    build_zip_bytes,
)


def test_zip_contract_rejects_bad_version_and_path_traversal():
    bad_ver_zip = build_zip_bytes(
        {
            "manifest.json": json.dumps(
                {
                    "contract_version": "2.0",
                    "book": {"slug": "b1", "title": "B1"},
                    "markdown": "# Hello",
                }
            )
        }
    )
    with pytest.raises(ContractValidationError, match="contract_version"):
        load_zip_bundle(bad_ver_zip)

    traversal_zip = build_zip_bytes(
        {
            "manifest.json": "{}",
            "../evil.png": b"nope",
        }
    )
    with pytest.raises(ContractValidationError, match="traversal"):
        load_zip_bundle(traversal_zip)

    # Symlink rejection
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo("assets/link.png")
        info.external_attr = 0o120777 << 16
        zf.writestr(info, b"/etc/passwd")
    with pytest.raises(ContractValidationError, match="Symlink"):
        load_zip_bundle(buf.getvalue())


def test_json_and_markdown_contract_loaders():
    json_payload = json.dumps(
        {
            "contract_version": "1.0",
            "book": {
                "slug": "json-book",
                "title": "JSON Book",
                "license": "cc_by",
                "visibility": "public_open",
            },
            "chapters": [
                {"chapter_number": "1", "title_en": "Ch 1", "markdown": "## Topic\n$a+b=c$"}
            ],
            "assets": [
                {
                    "path": "assets/fig.png",
                    "kind": "cropped_figure",
                    "data_base64": base64.b64encode(EN_UNIQUE_PNG).decode("ascii"),
                }
            ],
        }
    ).encode("utf-8")
    parsed = load_json_bundle(json_payload)
    assert parsed.book.slug == "json-book"
    assert "assets/fig.png" in parsed.assets_bytes

    md_parsed = load_markdown_input(
        b"# Ch 1\n\n## Intro\nHello",
        book_overrides={"slug": "md-book", "title": "MD Book"},
    )
    assert md_parsed.book.slug == "md-book"

    with pytest.raises(ContractValidationError):
        load_markdown_input(b"# Ch 1\nHello", book_overrides={"slug": "only-slug"})


@pytest.mark.django_db
def test_sha256_media_deduplication_and_link_rewriting(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path

    asset1 = ingest_media_bytes(
        data=EN_UNIQUE_PNG,
        filename="assets/fig1.png",
        kind=MediaAsset.Kind.CROPPED_FIGURE,
        visibility=MediaAsset.Visibility.INTERNAL_ONLY,
    )
    asset2 = ingest_media_bytes(
        data=EN_UNIQUE_PNG,
        filename="other/renamed.png",
        kind=MediaAsset.Kind.CROPPED_FIGURE,
        visibility=MediaAsset.Visibility.INTERNAL_ONLY,
    )
    assert asset1.id == asset2.id
    assert asset1.width == 24 and asset1.height == 16
    assert MediaAsset.objects.count() == 1

    warnings: list[str] = []
    md = "![Graph](../assets/fig1.png)\n![Missing](assets/nope.png)"
    rewritten = rewrite_markdown_image_links(
        md,
        {"assets/fig1.png": asset1},
        base_dir="chapters",
        warnings=warnings,
    )
    assert canonical_media_url(asset1) in rewritten
    assert "![Missing](assets/nope.png)" in rewritten
    assert len(warnings) == 1

    # Disallowed MIME type rejected
    with pytest.raises(ContractValidationError, match="Unsupported media MIME type"):
        ingest_media_bytes(data=b"#!/bin/sh\nrm -rf /", filename="evil.sh")

    # Valid bundle loads cleanly
    parsed_en = load_zip_bundle(build_english_quadratic_bundle_bytes())
    assert len(parsed_en.chapters) == 2
    assert "assets/fig-parabola.png" in parsed_en.assets_bytes
