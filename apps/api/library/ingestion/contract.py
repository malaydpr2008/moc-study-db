"""Content Import Contract v1.0 Pydantic schemas and bundle loaders (ZIP, JSON, Markdown)."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import posixpath
import zipfile
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from library.models import ImportJob, SourceBook
from media_assets.models import MediaAsset

SUPPORTED_CONTRACT_VERSIONS = {"1.0"}
MAX_ZIP_UNCOMPRESSED_BYTES = 250 * 1024 * 1024  # 250 MB
MAX_ASSET_BYTES = 25 * 1024 * 1024  # 25 MB


class ContractValidationError(ValueError):
    """Raised when an import payload violates Content Import Contract v1.0."""


def normalize_archive_path(path: str) -> str:
    """Validate and normalize a relative archive path, rejecting traversal or absolute paths."""
    if not path or not path.strip():
        raise ContractValidationError("Archive entry path must not be empty.")
    cleaned = path.replace("\\", "/").strip()
    if cleaned.startswith("/") or ":" in cleaned.split("/")[0]:
        raise ContractValidationError(f"Unsafe absolute archive path rejected: {path!r}")
    parts = [p for p in cleaned.split("/") if p not in {"", "."}]
    if any(p == ".." for p in parts):
        raise ContractValidationError(f"Path traversal rejected in archive entry: {path!r}")
    normalized = posixpath.normpath("/".join(parts))
    if normalized in {"", ".", ".."} or normalized.startswith("../") or normalized.startswith("/"):
        raise ContractValidationError(f"Unsafe archive path rejected: {path!r}")
    return normalized


class BookMetaV1(BaseModel):
    slug: str = Field(..., min_length=1, max_length=160)
    title: str = Field(..., min_length=1, max_length=512)
    subtitle: str = Field(default="", max_length=512)
    authors: list[str] = Field(default_factory=list)
    publisher: str = Field(default="", max_length=255)
    edition: str = Field(default="", max_length=128)
    publication_year: int | None = Field(default=None, ge=1000, le=2100)
    isbn: str = Field(default="", max_length=32)
    primary_lang: str = Field(default="eng", min_length=2, max_length=16)
    languages: list[str] = Field(default_factory=list)
    license: str = Field(default=SourceBook.License.COPYRIGHTED_INTERNAL)
    visibility: str = Field(default=SourceBook.Visibility.INTERNAL_ONLY)
    taxonomy_codes: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("slug")
    @classmethod
    def _clean_slug(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("license")
    @classmethod
    def _validate_license(cls, v: str) -> str:
        valid = {choice[0] for choice in SourceBook.License.choices}
        if v not in valid:
            raise ValueError(f"Invalid license {v!r}; expected one of {sorted(valid)}.")
        return v

    @field_validator("visibility")
    @classmethod
    def _validate_visibility(cls, v: str) -> str:
        valid = {choice[0] for choice in SourceBook.Visibility.choices}
        if v not in valid:
            raise ValueError(f"Invalid visibility {v!r}; expected one of {sorted(valid)}.")
        return v

    @model_validator(mode="after")
    def _check_license_visibility(self) -> BookMetaV1:
        if (
            self.license == SourceBook.License.COPYRIGHTED_INTERNAL
            and self.visibility == SourceBook.Visibility.PUBLIC_OPEN
        ):
            raise ValueError("Copyrighted internal books cannot be set to public_open.")
        if not self.languages:
            self.languages = [self.primary_lang]
        return self


class ChapterInputV1(BaseModel):
    chapter_number: str = Field(default="", max_length=32)
    slug: str = Field(default="", max_length=160)
    title_en: str = Field(default="", max_length=512)
    title_hi: str = Field(default="", max_length=512)
    markdown_file: str | None = None
    markdown: str | None = None
    summary: str = Field(default="")
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _require_markdown_source(self) -> ChapterInputV1:
        if not self.markdown_file and self.markdown is None:
            raise ValueError(
                "Each chapter must provide either 'markdown_file' or inline 'markdown'."
            )
        if self.markdown_file:
            self.markdown_file = normalize_archive_path(self.markdown_file)
        return self


class PageInputV1(BaseModel):
    page_number: int = Field(..., ge=1)
    image_file: str | None = None

    @field_validator("image_file")
    @classmethod
    def _normalize_image_file(cls, v: str | None) -> str | None:
        return normalize_archive_path(v) if v else None


class AssetInputV1(BaseModel):
    path: str
    kind: str = Field(default=MediaAsset.Kind.CROPPED_FIGURE)
    alt_text_en: str = Field(default="", max_length=512)
    alt_text_hi: str = Field(default="", max_length=512)
    mime_type: str | None = None
    data_base64: str | None = None

    @field_validator("path")
    @classmethod
    def _normalize_path(cls, v: str) -> str:
        return normalize_archive_path(v)

    @field_validator("kind")
    @classmethod
    def _validate_kind(cls, v: str) -> str:
        valid = {choice[0] for choice in MediaAsset.Kind.choices}
        if v not in valid:
            raise ValueError(f"Invalid asset kind {v!r}; expected one of {sorted(valid)}.")
        return v


class ManifestV1(BaseModel):
    contract_version: str
    book: BookMetaV1
    markdown_file: str | None = None
    markdown: str | None = None
    chapters: list[ChapterInputV1] = Field(default_factory=list)
    pages: list[PageInputV1] = Field(default_factory=list)
    assets: list[AssetInputV1] = Field(default_factory=list)

    @field_validator("contract_version")
    @classmethod
    def _check_version(cls, v: str) -> str:
        if v not in SUPPORTED_CONTRACT_VERSIONS:
            raise ValueError(
                f"Unsupported contract_version {v!r}; supported versions: {sorted(SUPPORTED_CONTRACT_VERSIONS)}."
            )
        return v

    @model_validator(mode="after")
    def _require_content_source(self) -> ManifestV1:
        if self.markdown_file:
            self.markdown_file = normalize_archive_path(self.markdown_file)
        if not self.chapters and not self.markdown_file and self.markdown is None:
            raise ValueError(
                "Manifest must provide either non-empty 'chapters', 'markdown_file', or inline 'markdown'."
            )
        return self


@dataclass
class ResolvedChapterPayload:
    chapter_number: str
    slug: str
    title_en: str
    title_hi: str
    markdown: str
    source_path: str = ""
    summary: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedBundle:
    source_format: str
    source_checksum: str
    book: BookMetaV1
    chapters: list[ResolvedChapterPayload] = field(default_factory=list)
    full_markdown: str | None = None
    full_markdown_path: str = ""
    pages: list[PageInputV1] = field(default_factory=list)
    assets_bytes: dict[str, bytes] = field(default_factory=dict)
    asset_metas: dict[str, AssetInputV1] = field(default_factory=dict)


def compute_sha256(raw_bytes: bytes) -> str:
    return hashlib.sha256(raw_bytes).hexdigest()


def _apply_book_overrides(book: BookMetaV1, overrides: dict[str, Any] | None) -> BookMetaV1:
    if not overrides:
        return book
    data = book.model_dump()
    for key, val in overrides.items():
        if val is not None and val != "" and val != []:
            data[key] = val
    try:
        return BookMetaV1.model_validate(data)
    except Exception as exc:
        raise ContractValidationError(f"Invalid book metadata: {exc}") from exc


def load_zip_bundle(
    raw_bytes: bytes,
    *,
    book_overrides: dict[str, Any] | None = None,
) -> ParsedBundle:
    """Validate and load a `.zip` content bundle conforming to Contract v1.0."""
    if not raw_bytes:
        raise ContractValidationError("Empty ZIP bundle provided.")
    checksum = compute_sha256(raw_bytes)

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise ContractValidationError(f"Corrupt or invalid ZIP archive: {exc}") from exc

    entries: dict[str, bytes] = {}
    total_uncompressed = 0

    with zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            # Reject symlinks inside ZIP archives (Unix S_IFLNK = 0o120000)
            unix_mode = (info.external_attr >> 16) & 0o170000
            if unix_mode == 0o120000:
                raise ContractValidationError(
                    f"Symlink entry rejected in ZIP archive: {info.filename!r}"
                )

            norm_path = normalize_archive_path(info.filename)
            total_uncompressed += info.file_size
            if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                raise ContractValidationError(
                    "ZIP archive exceeds maximum uncompressed size limit."
                )
            if info.file_size > MAX_ASSET_BYTES:
                raise ContractValidationError(
                    f"Archive entry {norm_path!r} exceeds maximum single-file size limit."
                )
            data = zf.read(info)
            if len(data) > MAX_ASSET_BYTES:
                raise ContractValidationError(
                    f"Archive entry {norm_path!r} exceeds maximum single-file size limit."
                )
            entries[norm_path] = data

    if "manifest.json" not in entries:
        raise ContractValidationError("ZIP bundle is missing required root 'manifest.json'.")

    try:
        manifest_raw = json.loads(entries["manifest.json"].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContractValidationError(f"Invalid UTF-8 JSON in manifest.json: {exc}") from exc

    try:
        manifest = ManifestV1.model_validate(manifest_raw)
    except Exception as exc:
        raise ContractValidationError(f"Manifest validation failed: {exc}") from exc

    book = _apply_book_overrides(manifest.book, book_overrides)

    resolved_chapters: list[ResolvedChapterPayload] = []
    for ch in manifest.chapters:
        if ch.markdown is not None:
            md_text = ch.markdown
            src_path = ch.markdown_file or ""
        else:
            assert ch.markdown_file is not None
            if ch.markdown_file not in entries:
                raise ContractValidationError(
                    f"Chapter markdown_file {ch.markdown_file!r} not found in ZIP archive."
                )
            try:
                md_text = entries[ch.markdown_file].decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ContractValidationError(
                    f"Chapter markdown_file {ch.markdown_file!r} is not valid UTF-8: {exc}"
                ) from exc
            src_path = ch.markdown_file
        resolved_chapters.append(
            ResolvedChapterPayload(
                chapter_number=ch.chapter_number,
                slug=ch.slug,
                title_en=ch.title_en,
                title_hi=ch.title_hi,
                markdown=md_text,
                source_path=src_path,
                summary=ch.summary,
                metadata=ch.metadata,
            )
        )

    full_markdown: str | None = manifest.markdown
    full_markdown_path = manifest.markdown_file or ""
    if full_markdown is None and manifest.markdown_file:
        if manifest.markdown_file not in entries:
            raise ContractValidationError(
                f"Root markdown_file {manifest.markdown_file!r} not found in ZIP archive."
            )
        try:
            full_markdown = entries[manifest.markdown_file].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ContractValidationError(
                f"Root markdown_file {manifest.markdown_file!r} is not valid UTF-8: {exc}"
            ) from exc

    if not resolved_chapters and (full_markdown is None or not full_markdown.strip()):
        raise ContractValidationError("ZIP bundle contains no non-empty Markdown content.")

    asset_metas = {a.path: a for a in manifest.assets}
    assets_bytes = {
        path: data
        for path, data in entries.items()
        if path != "manifest.json" and not path.lower().endswith(".md")
    }

    return ParsedBundle(
        source_format=ImportJob.SourceFormat.ZIP_BUNDLE,
        source_checksum=checksum,
        book=book,
        chapters=resolved_chapters,
        full_markdown=full_markdown,
        full_markdown_path=full_markdown_path,
        pages=manifest.pages,
        assets_bytes=assets_bytes,
        asset_metas=asset_metas,
    )


def load_json_bundle(
    raw_bytes: bytes,
    *,
    book_overrides: dict[str, Any] | None = None,
) -> ParsedBundle:
    """Validate and load a standalone JSON bundle conforming to Contract v1.0."""
    if not raw_bytes:
        raise ContractValidationError("Empty JSON bundle provided.")
    checksum = compute_sha256(raw_bytes)

    try:
        payload = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContractValidationError(f"Invalid UTF-8 JSON bundle: {exc}") from exc

    try:
        manifest = ManifestV1.model_validate(payload)
    except Exception as exc:
        raise ContractValidationError(f"JSON bundle validation failed: {exc}") from exc

    book = _apply_book_overrides(manifest.book, book_overrides)

    resolved_chapters: list[ResolvedChapterPayload] = []
    for ch in manifest.chapters:
        if ch.markdown is None:
            raise ContractValidationError(
                "JSON bundle chapters must include inline 'markdown' text."
            )
        resolved_chapters.append(
            ResolvedChapterPayload(
                chapter_number=ch.chapter_number,
                slug=ch.slug,
                title_en=ch.title_en,
                title_hi=ch.title_hi,
                markdown=ch.markdown,
                source_path=ch.markdown_file or "",
                summary=ch.summary,
                metadata=ch.metadata,
            )
        )

    if not resolved_chapters and (manifest.markdown is None or not manifest.markdown.strip()):
        raise ContractValidationError("JSON bundle contains no non-empty Markdown content.")

    assets_bytes: dict[str, bytes] = {}
    asset_metas: dict[str, AssetInputV1] = {}
    for asset in manifest.assets:
        asset_metas[asset.path] = asset
        if asset.data_base64:
            try:
                decoded = base64.b64decode(asset.data_base64, validate=True)
            except Exception as exc:
                raise ContractValidationError(
                    f"Invalid base64 data for asset {asset.path!r}: {exc}"
                ) from exc
            if len(decoded) > MAX_ASSET_BYTES:
                raise ContractValidationError(f"Asset {asset.path!r} exceeds size limit.")
            assets_bytes[asset.path] = decoded

    return ParsedBundle(
        source_format=ImportJob.SourceFormat.JSON_BUNDLE,
        source_checksum=checksum,
        book=book,
        chapters=resolved_chapters,
        full_markdown=manifest.markdown,
        pages=manifest.pages,
        assets_bytes=assets_bytes,
        asset_metas=asset_metas,
    )


def load_markdown_input(
    raw_bytes: bytes,
    *,
    book_overrides: dict[str, Any] | None = None,
) -> ParsedBundle:
    """Validate and load a standalone UTF-8 Markdown file with supplied book metadata."""
    if not raw_bytes:
        raise ContractValidationError("Empty Markdown file provided.")
    checksum = compute_sha256(raw_bytes)
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ContractValidationError(f"Markdown file is not valid UTF-8: {exc}") from exc
    if not text.strip():
        raise ContractValidationError("Markdown file contains no content.")

    overrides = dict(book_overrides or {})
    if not overrides.get("slug") or not overrides.get("title"):
        raise ContractValidationError(
            "Standalone Markdown import requires 'slug' (book_slug) and 'title' (book_title)."
        )

    try:
        book = BookMetaV1.model_validate(overrides)
    except Exception as exc:
        raise ContractValidationError(f"Invalid book metadata for Markdown import: {exc}") from exc

    return ParsedBundle(
        source_format=ImportJob.SourceFormat.MARKDOWN,
        source_checksum=checksum,
        book=book,
        full_markdown=text,
    )


def infer_source_format(filename: str) -> str:
    lower = (filename or "").lower()
    if lower.endswith(".zip"):
        return ImportJob.SourceFormat.ZIP_BUNDLE
    if lower.endswith(".json"):
        return ImportJob.SourceFormat.JSON_BUNDLE
    if lower.endswith(".md") or lower.endswith(".markdown"):
        return ImportJob.SourceFormat.MARKDOWN
    raise ContractValidationError(
        f"Cannot infer source_format from filename {filename!r}; expected .zip, .json, or .md."
    )
