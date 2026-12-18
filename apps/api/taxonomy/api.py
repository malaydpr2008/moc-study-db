"""Public V1 endpoints for hierarchical curriculum taxonomy and metadata tags."""
from __future__ import annotations

from uuid import UUID

from django.http import HttpRequest
from ninja import Router
from ninja.errors import HttpError

from core.i18n import localize_pair, resolve_requested_lang
from taxonomy.models import Tag, TaxonomyNode
from taxonomy.schemas import (
    LangCode,
    TagCategory,
    TagListResponse,
    TagOut,
    TaxonomyKind,
    TaxonomyListResponse,
    TaxonomyNodeOut,
)

router = Router(tags=["Taxonomy & Tags"])


@router.get("/taxonomy", response=TaxonomyListResponse)
def list_taxonomy(
    request: HttpRequest,
    kind: TaxonomyKind | None = None,
    parent: str | None = None,
    lang: LangCode | None = None,
) -> TaxonomyListResponse:
    requested_lang = resolve_requested_lang(request, lang)
    qs = TaxonomyNode.objects.filter(is_active=True)

    if kind is not None:
        qs = qs.filter(kind=kind)

    if parent is not None:
        if parent.strip().lower() == "root":
            qs = qs.filter(parent__isnull=True)
        else:
            try:
                parent_uuid = UUID(parent)
            except ValueError as exc:
                raise HttpError(
                    400, "Invalid 'parent' query parameter: expected a UUID or 'root'."
                ) from exc
            qs = qs.filter(parent_id=parent_uuid)

    nodes = list(qs.order_by("sort_order", "name_en"))
    items: list[TaxonomyNodeOut] = []
    for node in nodes:
        resolved_name, served_lang, fallback = localize_pair(
            name_en=node.name_en,
            name_hi=node.name_hi,
            requested_lang=requested_lang,
        )
        items.append(
            TaxonomyNodeOut(
                id=node.id,
                parent_id=node.parent_id,
                kind=node.kind,  # type: ignore[arg-type]
                slug=node.slug,
                code=node.code,
                name=resolved_name,
                name_en=node.name_en,
                name_hi=node.name_hi,
                names_i18n=node.names_i18n or {},
                lang=served_lang,
                fallback=fallback,
                sort_order=node.sort_order,
            )
        )

    return TaxonomyListResponse(items=items, total=len(items))


@router.get("/tags", response=TagListResponse)
def list_tags(
    request: HttpRequest,
    category: TagCategory | None = None,
    lang: LangCode | None = None,
) -> TagListResponse:
    requested_lang = resolve_requested_lang(request, lang)
    qs = Tag.objects.filter(is_active=True)
    if category is not None:
        qs = qs.filter(category=category)

    tags = list(qs.order_by("category", "slug"))
    items: list[TagOut] = []
    for tag in tags:
        resolved_name, served_lang, fallback = localize_pair(
            name_en=tag.name_en,
            name_hi=tag.name_hi,
            requested_lang=requested_lang,
        )
        items.append(
            TagOut(
                id=tag.id,
                slug=tag.slug,
                name=resolved_name,
                name_en=tag.name_en,
                name_hi=tag.name_hi,
                category=tag.category,  # type: ignore[arg-type]
                lang=served_lang,
                fallback=fallback,
            )
        )

    return TagListResponse(items=items, total=len(items))
