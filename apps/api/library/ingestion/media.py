"""Content-addressed SHA-256 MediaAsset ingestion and canonical Markdown link rewriting."""

from __future__ import annotations

import hashlib
import mimetypes
import posixpath
import re
import struct
from pathlib import Path

from django.conf import settings

from library.ingestion.contract import ContractValidationError, normalize_archive_path
from media_assets.models import MediaAsset

ALLOWED_MIME_TYPES: dict[str, str] = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
    "application/pdf": ".pdf",
}

MARKDOWN_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"([^\"]*)\")?\)")


def detect_mime_type(filename: str, data: bytes, explicit_mime: str | None = None) -> str:
    """Detect and validate MIME type against the allowed media allowlist."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        detected = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        detected = "image/jpeg"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        detected = "image/webp"
    elif data.startswith(b"%PDF-"):
        detected = "application/pdf"
    elif b"<svg" in data[:512].lower():
        detected = "image/svg+xml"
    else:
        guessed, _ = mimetypes.guess_type(filename)
        detected = explicit_mime or guessed or ""

    if detected not in ALLOWED_MIME_TYPES:
        raise ContractValidationError(
            f"Unsupported media MIME type {detected!r} for {filename!r}; "
            f"allowed: {sorted(ALLOWED_MIME_TYPES)}."
        )
    return detected


def inspect_image_dimensions(data: bytes, mime_type: str) -> tuple[int | None, int | None]:
    """Pure-Python PNG/JPEG/WebP dimension reader with zero native dependencies."""
    try:
        if mime_type == "image/png" and len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
            width, height = struct.unpack(">II", data[16:24])
            return int(width), int(height)

        if mime_type == "image/jpeg" and data.startswith(b"\xff\xd8"):
            idx = 2
            length = len(data)
            while idx + 4 < length:
                if data[idx] != 0xFF:
                    idx += 1
                    continue
                marker = data[idx + 1]
                idx += 2
                if marker in {0xD8, 0xD9, 0x01}:
                    continue
                if idx + 2 > length:
                    break
                seg_len = struct.unpack(">H", data[idx : idx + 2])[0]
                if marker in {0xC0, 0xC1, 0xC2, 0xC3} and idx + 7 < length:
                    height, width = struct.unpack(">HH", data[idx + 3 : idx + 7])
                    return int(width), int(height)
                idx += seg_len

        if mime_type == "image/webp" and len(data) >= 30 and data[:4] == b"RIFF":
            chunk_type = data[12:16]
            if chunk_type == b"VP8X":
                width = 1 + int.from_bytes(data[24:27], "little")
                height = 1 + int.from_bytes(data[27:30], "little")
                return width, height
            if chunk_type == b"VP8 " and len(data) >= 30:
                width = struct.unpack("<H", data[26:28])[0] & 0x3FFF
                height = struct.unpack("<H", data[28:30])[0] & 0x3FFF
                return int(width), int(height)
    except Exception:
        return None, None
    return None, None


def canonical_media_url(asset: MediaAsset) -> str:
    base = settings.MEDIA_URL.rstrip("/")
    return f"{base}/{asset.storage_path.lstrip('/')}"


def ingest_media_bytes(
    *,
    data: bytes,
    filename: str,
    kind: str = MediaAsset.Kind.CROPPED_FIGURE,
    visibility: str = MediaAsset.Visibility.INTERNAL_ONLY,
    alt_text_en: str = "",
    alt_text_hi: str = "",
    mime_type: str | None = None,
) -> MediaAsset:
    """Persist bytes under MEDIA_ROOT and deduplicate into MediaAsset by SHA-256."""
    resolved_mime = detect_mime_type(filename, data, explicit_mime=mime_type)
    ext = ALLOWED_MIME_TYPES[resolved_mime]
    digest = hashlib.sha256(data).hexdigest()

    existing = MediaAsset.objects.filter(sha256=digest).first()
    if existing is not None:
        return existing

    storage_path = f"assets/{kind}/{digest[:2]}/{digest}{ext}"
    full_path = Path(settings.MEDIA_ROOT) / storage_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    if not full_path.exists():
        full_path.write_bytes(data)

    width, height = inspect_image_dimensions(data, resolved_mime)
    asset, _ = MediaAsset.objects.get_or_create(
        sha256=digest,
        defaults={
            "kind": kind,
            "storage_path": storage_path,
            "mime_type": resolved_mime,
            "size_bytes": len(data),
            "width": width,
            "height": height,
            "alt_text_en": alt_text_en[:512],
            "alt_text_hi": alt_text_hi[:512],
            "visibility": visibility,
        },
    )
    return asset


def _resolve_relative_link(raw_target: str, base_dir: str) -> str | None:
    if raw_target.startswith(("http://", "https://", "data:", "/")):
        return None
    joined = posixpath.normpath(posixpath.join(base_dir, raw_target)) if base_dir else raw_target
    try:
        return normalize_archive_path(joined)
    except ContractValidationError:
        return None


def rewrite_markdown_image_links(
    markdown: str,
    asset_map: dict[str, MediaAsset],
    *,
    base_dir: str = "",
    warnings: list[str] | None = None,
) -> str:
    """Rewrite relative Markdown figure links to canonical MediaAsset URLs."""

    def _replace(match: re.Match[str]) -> str:
        alt_text = match.group(1)
        target = match.group(2)
        title = match.group(3)

        if target.startswith(("http://", "https://", "data:", "/")):
            return match.group(0)

        resolved_key = _resolve_relative_link(target, base_dir)
        asset = asset_map.get(resolved_key) if resolved_key else None
        if asset is None:
            # Fallback: try direct match against unprefixed target
            try:
                direct_key = normalize_archive_path(target)
                asset = asset_map.get(direct_key)
            except ContractValidationError:
                asset = None

        if asset is None:
            if warnings is not None:
                warnings.append(f"Missing referenced figure asset: {target!r}")
            return match.group(0)

        new_url = canonical_media_url(asset)
        if title is not None:
            return f'![{alt_text}]({new_url} "{title}")'
        return f"![{alt_text}]({new_url})"

    return MARKDOWN_IMAGE_RE.sub(_replace, markdown)
