"""Studio Authentication (/api/studio/auth/*) and Super Admin RBAC/Audit (/api/studio/admin/*) APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.db import IntegrityError
from django.db.models import Q
from django.http import HttpRequest
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Query, Router
from ninja.errors import HttpError

from accounts.audit import record_audit_log
from accounts.models import AuditLog, Role, UserScopeAssignment
from accounts.rbac import (
    get_active_assignments,
    get_effective_capabilities,
    is_super_admin,
    require_super_admin,
)
from accounts.schemas import (
    AuditLogListOut,
    AuditLogOut,
    LoginIn,
    LogoutOut,
    RevokeAssignmentIn,
    RoleOut,
    ScopeAssignmentIn,
    ScopeAssignmentOut,
    StudioMeOut,
    StudioUserCreateIn,
    StudioUserListOut,
    StudioUserOut,
    StudioUserPatchIn,
)
from core.auth import STUDIO_STAFF_AUTH
from core.errors import ProblemDetail
from taxonomy.models import TaxonomyNode

User = get_user_model()

auth_router = Router(tags=["Studio — Auth"])
admin_router = Router(auth=STUDIO_STAFF_AUTH, tags=["Studio — RBAC & Audit Admin"])


def _serialize_assignment(assignment: UserScopeAssignment) -> dict[str, Any]:
    return {
        "id": assignment.id,
        "user_id": assignment.user_id,
        "role_slug": assignment.role.slug,
        "role_name": assignment.role.name,
        "taxonomy_node_id": assignment.taxonomy_node_id,
        "taxonomy_node_code": assignment.taxonomy_node.code if assignment.taxonomy_node_id else None,
        "taxonomy_node_name": assignment.taxonomy_node.name_en if assignment.taxonomy_node_id else None,
        "course_id": assignment.course_id,
        "can_self_publish": assignment.can_self_publish,
        "expires_at": assignment.expires_at,
        "granted_by_email": assignment.granted_by.email if assignment.granted_by_id else None,
        "revoked_at": assignment.revoked_at,
        "revoked_by_email": assignment.revoked_by.email if assignment.revoked_by_id else None,
        "notes": assignment.notes,
        "is_active": assignment.is_active,
        "created_at": assignment.created_at,
    }


def _serialize_me(user: Any) -> dict[str, Any]:
    assignments = get_active_assignments(user)
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "is_active": user.is_active,
        "is_superuser": user.is_superuser,
        "is_super_admin": is_super_admin(user),
        "capabilities": sorted(get_effective_capabilities(user)),
        "assignments": [_serialize_assignment(a) for a in assignments],
    }


def _serialize_user(user: Any) -> dict[str, Any]:
    assignments = list(
        user.scope_assignments.select_related("role", "taxonomy_node", "granted_by", "revoked_by").order_by("-created_at")
    )
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "is_active": user.is_active,
        "is_staff": user.is_staff,
        "is_superuser": user.is_superuser,
        "is_super_admin": is_super_admin(user),
        "date_joined": user.date_joined,
        "assignments": [_serialize_assignment(a) for a in assignments],
    }


def _count_active_super_admins(exclude_user_id: UUID | None = None, exclude_assignment_id: UUID | None = None) -> int:
    qs = User.objects.filter(is_active=True)
    if exclude_user_id is not None:
        qs = qs.exclude(id=exclude_user_id)
    count = 0
    for candidate in qs:
        if candidate.is_superuser:
            count += 1
            continue
        active_sa = UserScopeAssignment.objects.active().filter(
            user=candidate,
            role__slug=Role.Slug.SUPER_ADMIN,
            taxonomy_node__isnull=True,
            course_id__isnull=True,
        )
        if exclude_assignment_id is not None:
            active_sa = active_sa.exclude(id=exclude_assignment_id)
        if active_sa.exists():
            count += 1
    return count


# ---------------------------------------------------------------------------
# 1. Studio Auth Endpoints
# ---------------------------------------------------------------------------


@auth_router.post("/auth/login", response={200: StudioMeOut, 401: ProblemDetail, 403: ProblemDetail})
def studio_login(request: HttpRequest, payload: LoginIn):
    identifier = payload.identifier.strip()
    user = authenticate(request, username=identifier, password=payload.password)
    if user is None and "@" in identifier:
        candidate = User.objects.filter(email__iexact=identifier).first()
        if candidate is not None and candidate.check_password(payload.password):
            user = candidate

    if user is None:
        # Check if user exists but is inactive
        existing = User.objects.filter(Q(username__iexact=identifier) | Q(email__iexact=identifier)).first()
        if existing is not None and not existing.is_active and existing.check_password(payload.password):
            raise HttpError(403, "User account is inactive.")
        raise HttpError(401, "Invalid username/email or password.")

    if not user.is_active:
        raise HttpError(403, "User account is inactive.")
    if not (user.is_staff or user.is_superuser):
        raise HttpError(403, "Staff permissions are required to sign in to Studio.")

    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    get_token(request)
    return _serialize_me(user)


@auth_router.post("/auth/logout", auth=STUDIO_STAFF_AUTH, response=LogoutOut)
def studio_logout(request: HttpRequest):
    logout(request)
    return {"ok": True}


@auth_router.get("/auth/me", auth=STUDIO_STAFF_AUTH, response=StudioMeOut)
def studio_me(request: HttpRequest):
    get_token(request)
    return _serialize_me(request.auth)


# ---------------------------------------------------------------------------
# 2. Super Admin RBAC & Audit Log Endpoints
# ---------------------------------------------------------------------------


@admin_router.get("/admin/roles", response=list[RoleOut])
def list_roles(request: HttpRequest):
    require_super_admin(request.auth)
    return list(Role.objects.all().order_by("slug"))


@admin_router.get("/admin/users", response=StudioUserListOut)
def list_users(
    request: HttpRequest,
    q: str | None = Query(None),
    is_active: bool | None = Query(None),
    role: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    require_super_admin(request.auth)
    qs = User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)).order_by("-date_joined")
    if q:
        qs = qs.filter(
            Q(username__icontains=q)
            | Q(email__icontains=q)
            | Q(first_name__icontains=q)
            | Q(last_name__icontains=q)
        )
    if is_active is not None:
        qs = qs.filter(is_active=is_active)
    if role:
        qs = qs.filter(
            scope_assignments__role__slug=role,
            scope_assignments__revoked_at__isnull=True,
        ).distinct()

    total = qs.count()
    users = list(qs[offset : offset + limit])
    return {
        "items": [_serialize_user(u) for u in users],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@admin_router.post("/admin/users", response={201: StudioUserOut, 409: ProblemDetail, 422: ProblemDetail})
def create_user(request: HttpRequest, payload: StudioUserCreateIn):
    require_super_admin(request.auth)
    try:
        user = User.objects.create_user(
            username=payload.username.strip(),
            email=payload.email.strip().lower(),
            password=payload.password,
            first_name=payload.first_name.strip(),
            last_name=payload.last_name.strip(),
            is_staff=True,
            is_superuser=False,
            is_active=payload.is_active,
        )
    except IntegrityError as exc:
        raise HttpError(409, "A user with that username or email already exists.") from exc

    record_audit_log(
        actor=request.auth,
        action="user.created",
        target_type="user",
        target_id=user.id,
        metadata={"username": user.username, "email": user.email, "is_active": user.is_active},
        request=request,
    )
    return 201, _serialize_user(user)


@admin_router.patch("/admin/users/{user_id}", response={200: StudioUserOut, 422: ProblemDetail})
def patch_user(request: HttpRequest, user_id: UUID, payload: StudioUserPatchIn):
    require_super_admin(request.auth)
    user = get_object_or_404(User, id=user_id)

    changes: dict[str, Any] = {}
    if payload.is_active is not None and payload.is_active != user.is_active:
        if not payload.is_active and is_super_admin(user):
            remaining = _count_active_super_admins(exclude_user_id=user.id)
            if remaining == 0:
                raise HttpError(422, "Cannot deactivate the last active Super Admin.")
        changes["is_active"] = {"before": user.is_active, "after": payload.is_active}
        user.is_active = payload.is_active

    if payload.first_name is not None:
        user.first_name = payload.first_name.strip()
    if payload.last_name is not None:
        user.last_name = payload.last_name.strip()
    if payload.password:
        if len(payload.password) < 6:
            raise HttpError(422, "Password must be at least 6 characters.")
        user.set_password(payload.password)
        changes["password_reset"] = True

    user.save()
    if changes:
        record_audit_log(
            actor=request.auth,
            action="user.status_changed" if "is_active" in changes else "user.updated",
            target_type="user",
            target_id=user.id,
            metadata={"username": user.username, "changes": changes},
            request=request,
        )
    return _serialize_user(user)


@admin_router.post(
    "/admin/users/{user_id}/assignments",
    response={201: ScopeAssignmentOut, 422: ProblemDetail},
)
def grant_scope_assignment(request: HttpRequest, user_id: UUID, payload: ScopeAssignmentIn):
    require_super_admin(request.auth)
    target_user = get_object_or_404(User, id=user_id)
    role = Role.objects.filter(slug=payload.role_slug).first()
    if role is None:
        raise HttpError(422, f"Unknown role '{payload.role_slug}'.")

    if payload.taxonomy_node_id is not None and payload.course_id is not None:
        raise HttpError(422, "A scope assignment cannot specify both taxonomy_node_id and course_id.")

    taxonomy_node = None
    if payload.taxonomy_node_id is not None:
        taxonomy_node = get_object_or_404(TaxonomyNode, id=payload.taxonomy_node_id)

    assignment = UserScopeAssignment.objects.create(
        user=target_user,
        role=role,
        taxonomy_node=taxonomy_node,
        course_id=payload.course_id,
        can_self_publish=payload.can_self_publish,
        expires_at=payload.expires_at,
        granted_by=request.auth,
        notes=payload.notes.strip()[:255],
    )
    record_audit_log(
        actor=request.auth,
        action="rbac.scope.granted",
        target_type="user_scope_assignment",
        target_id=assignment.id,
        metadata={
            "target_user_id": str(target_user.id),
            "target_user_email": target_user.email,
            "role_slug": role.slug,
            "taxonomy_node_code": taxonomy_node.code if taxonomy_node else None,
            "course_id": str(payload.course_id) if payload.course_id else None,
            "can_self_publish": assignment.can_self_publish,
            "expires_at": assignment.expires_at.isoformat() if assignment.expires_at else None,
        },
        request=request,
    )
    return 201, _serialize_assignment(assignment)


@admin_router.post(
    "/admin/assignments/{assignment_id}/revoke",
    response={200: ScopeAssignmentOut, 422: ProblemDetail},
)
def revoke_scope_assignment(
    request: HttpRequest,
    assignment_id: UUID,
    payload: RevokeAssignmentIn | None = None,
):
    require_super_admin(request.auth)
    assignment = get_object_or_404(
        UserScopeAssignment.objects.select_related("user", "role", "taxonomy_node", "granted_by", "revoked_by"),
        id=assignment_id,
    )
    if assignment.revoked_at is not None:
        return _serialize_assignment(assignment)

    # Prevent revoking the sole active Super Admin's global super_admin assignment
    if (
        assignment.role.slug == Role.Slug.SUPER_ADMIN
        and assignment.taxonomy_node_id is None
        and assignment.course_id is None
        and not assignment.user.is_superuser
    ):
        remaining = _count_active_super_admins(exclude_assignment_id=assignment.id)
        if remaining == 0:
            raise HttpError(422, "Cannot revoke the last active Super Admin assignment.")

    assignment.revoked_at = timezone.now()
    assignment.revoked_by = request.auth
    assignment.save(update_fields=["revoked_at", "revoked_by", "updated_at"])

    record_audit_log(
        actor=request.auth,
        action="rbac.scope.revoked",
        target_type="user_scope_assignment",
        target_id=assignment.id,
        metadata={
            "target_user_id": str(assignment.user_id),
            "target_user_email": assignment.user.email,
            "role_slug": assignment.role.slug,
            "taxonomy_node_code": assignment.taxonomy_node.code if assignment.taxonomy_node_id else None,
            "reason": (payload.reason if payload else "") or "",
        },
        request=request,
    )
    return _serialize_assignment(assignment)


@admin_router.get("/admin/audit-logs", response=AuditLogListOut)
def list_audit_logs(
    request: HttpRequest,
    actor_id: UUID | None = Query(None),
    action: str | None = Query(None),
    target_type: str | None = Query(None),
    target_id: UUID | None = Query(None),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    require_super_admin(request.auth)
    qs = AuditLog.objects.all().order_by("-created_at")
    if actor_id is not None:
        qs = qs.filter(actor_id=actor_id)
    if action:
        qs = qs.filter(action__icontains=action)
    if target_type:
        qs = qs.filter(target_type=target_type)
    if target_id is not None:
        qs = qs.filter(target_id=target_id)
    if date_from is not None:
        qs = qs.filter(created_at__gte=date_from)
    if date_to is not None:
        qs = qs.filter(created_at__lte=date_to)

    total = qs.count()
    items = [
        AuditLogOut(
            id=row.id,
            actor_id=row.actor_id,
            actor_email=row.actor_email,
            action=row.action,
            target_type=row.target_type,
            target_id=row.target_id,
            metadata=row.metadata or {},
            ip_address=row.ip_address,
            created_at=row.created_at,
        )
        for row in qs[offset : offset + limit]
    ]
    return {"items": items, "total": total, "limit": limit, "offset": offset}
