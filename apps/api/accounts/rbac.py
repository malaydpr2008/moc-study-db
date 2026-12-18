"""Owner-controlled Scoped RBAC evaluation, taxonomy scope inheritance, and Studio guards."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from django.db import connection
from django.db.models import Q, QuerySet
from ninja.errors import HttpError

from accounts.models import Role, UserScopeAssignment

# Canonical role capability matrix (matches docs/04-roles-permissions-workflow.md)
ROLE_CAPABILITIES: dict[str, list[str]] = {
    Role.Slug.SUPER_ADMIN: [
        "rbac.manage",
        "audit.read",
        "book.visibility",
        "book.delete",
        "v1.read",
        "v1.import",
        "v1.edit",
        "v1.split_merge",
        "v1.enrich",
        "v1.verify",
        "v1.rollback",
        "v1.flag",
        "v2.publish",
    ],
    Role.Slug.INGESTION_OPERATOR: [
        "v1.read",
        "v1.import",
        "v1.edit",
        "v1.split_merge",
        "v1.enrich",
        "v1.verify",
        "v1.rollback",
        "v1.flag",
    ],
    Role.Slug.SUBJECT_EXPERT: [
        "v1.read",
    ],
    Role.Slug.REVIEWER: [
        "v1.read",
        "v1.flag",
    ],
}


def get_active_assignments(user: Any) -> list[UserScopeAssignment]:
    """Return active, non-expired, non-revoked scope assignments for an active user."""
    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return []
    return list(
        UserScopeAssignment.objects.active()
        .filter(user=user)
        .select_related("role", "taxonomy_node", "granted_by", "revoked_by")
    )


def is_super_admin(user: Any) -> bool:
    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return False
    if getattr(user, "is_superuser", False):
        return True
    return UserScopeAssignment.objects.active().filter(
        user=user,
        role__slug=Role.Slug.SUPER_ADMIN,
        taxonomy_node__isnull=True,
        course_id__isnull=True,
    ).exists()


def get_effective_capabilities(user: Any) -> set[str]:
    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return set()
    if is_super_admin(user):
        return set(ROLE_CAPABILITIES[Role.Slug.SUPER_ADMIN])
    caps: set[str] = set()
    for assignment in get_active_assignments(user):
        role_caps = assignment.role.capabilities or ROLE_CAPABILITIES.get(assignment.role.slug, [])
        caps.update(role_caps)
        if assignment.can_self_publish:
            caps.add("v2.self_publish")
    return caps


def can_user_self_publish(user: Any, taxonomy_node_ids: Iterable[UUID] | None = None, course_id: UUID | None = None) -> bool:
    """Evaluate separation-of-duties override (used by V2 publishing in Slice 005)."""
    if is_super_admin(user):
        return True
    assignments = get_active_assignments(user)
    target_nodes = set(taxonomy_node_ids or [])
    for assignment in assignments:
        if not assignment.can_self_publish:
            continue
        if assignment.taxonomy_node_id is None and assignment.course_id is None:
            return True
        if course_id is not None and assignment.course_id == course_id:
            return True
        if assignment.taxonomy_node_id is not None and target_nodes:
            descendants = expand_taxonomy_descendants([assignment.taxonomy_node_id])
            if descendants & target_nodes:
                return True
    return False


def expand_taxonomy_descendants(root_node_ids: Iterable[UUID]) -> set[UUID]:
    """Resolve all descendant TaxonomyNode UUIDs (inclusive) via PostgreSQL recursive CTE."""
    roots = list({nid for nid in root_node_ids if nid is not None})
    if not roots:
        return set()
    with connection.cursor() as cursor:
        cursor.execute(
            """
            WITH RECURSIVE tree AS (
                SELECT id FROM taxonomy_taxonomynode WHERE id = ANY(%s)
                UNION ALL
                SELECT child.id
                FROM taxonomy_taxonomynode child
                INNER JOIN tree ON child.parent_id = tree.id
            )
            SELECT DISTINCT id FROM tree
            """,
            [roots],
        )
        return {row[0] if isinstance(row[0], UUID) else UUID(str(row[0])) for row in cursor.fetchall()}


def _has_capability_for_nodes(user: Any, capability: str, target_node_ids: set[UUID], *, allow_public_open_read: bool = False, is_public_open: bool = False) -> bool:
    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return False
    if is_super_admin(user):
        return True

    assignments = get_active_assignments(user)
    if not assignments:
        return False

    matching_scope_roots: list[UUID] = []
    has_subject_expert_read = False

    for assignment in assignments:
        role_caps = set(assignment.role.capabilities or ROLE_CAPABILITIES.get(assignment.role.slug, []))
        if capability not in role_caps:
            continue
        if assignment.role.slug == Role.Slug.SUBJECT_EXPERT and capability == "v1.read":
            has_subject_expert_read = True
        # Global scope assignment (neither taxonomy_node nor course_id restricted)
        if assignment.taxonomy_node_id is None and assignment.course_id is None:
            return True
        if assignment.taxonomy_node_id is not None:
            matching_scope_roots.append(assignment.taxonomy_node_id)

    if allow_public_open_read and is_public_open and has_subject_expert_read:
        return True

    if not matching_scope_roots or not target_node_ids:
        return False

    allowed_nodes = expand_taxonomy_descendants(matching_scope_roots)
    return bool(allowed_nodes & target_node_ids)


def require_super_admin(user: Any) -> None:
    if not is_super_admin(user):
        raise HttpError(403, "Super Admin permissions are required for this action.")


def require_taxonomy_capability(user: Any, taxonomy_node_ids: Iterable[UUID], capability: str) -> None:
    node_set = {nid for nid in taxonomy_node_ids if nid is not None}
    if not _has_capability_for_nodes(user, capability, node_set):
        raise HttpError(403, f"You do not have '{capability}' permission for the selected curriculum scope.")


def require_book_capability(user: Any, book: Any, capability: str) -> None:
    if is_super_admin(user):
        return
    book_node_ids = set(book.taxonomy_nodes.values_list("id", flat=True))
    is_public = getattr(book, "visibility", "") == "public_open"
    allow_public_read = capability == "v1.read"
    if not _has_capability_for_nodes(
        user,
        capability,
        book_node_ids,
        allow_public_open_read=allow_public_read,
        is_public_open=is_public,
    ):
        raise HttpError(403, f"You do not have '{capability}' permission for this book.")


def filter_books_queryset_for_user(user: Any, qs: QuerySet) -> QuerySet:
    """Restrict a SourceBook queryset strictly to books visible to the staff user."""
    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return qs.none()
    if is_super_admin(user):
        return qs

    assignments = get_active_assignments(user)
    if not assignments:
        return qs.none()

    scoped_roots: list[UUID] = []
    allow_public_open = False

    for assignment in assignments:
        role_caps = set(assignment.role.capabilities or ROLE_CAPABILITIES.get(assignment.role.slug, []))
        if "v1.read" not in role_caps:
            continue
        if assignment.taxonomy_node_id is None and assignment.course_id is None:
            return qs
        if assignment.taxonomy_node_id is not None:
            scoped_roots.append(assignment.taxonomy_node_id)
        if assignment.role.slug == Role.Slug.SUBJECT_EXPERT:
            allow_public_open = True

    allowed_nodes = expand_taxonomy_descendants(scoped_roots) if scoped_roots else set()
    condition = Q(pk__in=[])
    if allowed_nodes:
        condition |= Q(taxonomy_nodes__id__in=allowed_nodes)
    if allow_public_open:
        condition |= Q(visibility="public_open")

    return qs.filter(condition).distinct()
