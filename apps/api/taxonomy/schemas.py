"""Pydantic v2 output schemas for TaxonomyNode and Tag endpoints."""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from ninja import Schema

TaxonomyKind = Literal["board", "exam", "class_level", "subject", "stream", "unit", "topic"]
TagCategory = Literal["exam_focus", "format", "difficulty", "custom"]
LangCode = Literal["en", "hi"]


class TaxonomyNodeOut(Schema):
    id: UUID
    parent_id: UUID | None = None
    kind: TaxonomyKind
    slug: str
    code: str | None = None
    name: str
    name_en: str
    name_hi: str
    names_i18n: dict[str, str]
    lang: LangCode
    fallback: bool
    sort_order: int


class TaxonomyListResponse(Schema):
    items: list[TaxonomyNodeOut]
    total: int


class TagOut(Schema):
    id: UUID
    slug: str
    name: str
    name_en: str
    name_hi: str
    category: TagCategory
    lang: LangCode
    fallback: bool


class TagListResponse(Schema):
    items: list[TagOut]
    total: int
