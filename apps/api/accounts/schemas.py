"""Pydantic/Ninja schemas for Studio authentication, Scoped RBAC, and Audit Logs."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from ninja import Schema
from pydantic import Field


class LoginIn(Schema):
    identifier: str = Field(..., min_length=1, description="Username or email address")
    password: str = Field(..., min_length=1)


class LogoutOut(Schema):
    ok: bool = True


class RoleOut(Schema):
    id: UUID
    slug: str
    name: str
    description: str
    capabilities: list[str]
    is_system: bool


class ScopeAssignmentIn(Schema):
    role_slug: str
    taxonomy_node_id: UUID | None = None
    course_id: UUID | None = None
    can_self_publish: bool = False
    expires_at: datetime | None = None
    notes: str = ""


class RevokeAssignmentIn(Schema):
    reason: str = ""


class ScopeAssignmentOut(Schema):
    id: UUID
    user_id: UUID
    role_slug: str
    role_name: str
    taxonomy_node_id: UUID | None
    taxonomy_node_code: str | None
    taxonomy_node_name: str | None
    course_id: UUID | None
    can_self_publish: bool
    expires_at: datetime | None
    granted_by_email: str | None
    revoked_at: datetime | None
    revoked_by_email: str | None
    notes: str
    is_active: bool
    created_at: datetime


class StudioMeOut(Schema):
    id: UUID
    username: str
    email: str
    first_name: str
    last_name: str
    is_active: bool
    is_superuser: bool
    is_super_admin: bool
    capabilities: list[str]
    assignments: list[ScopeAssignmentOut]


class StudioUserCreateIn(Schema):
    username: str = Field(..., min_length=2, max_length=150)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=6)
    first_name: str = ""
    last_name: str = ""
    is_active: bool = True


class StudioUserPatchIn(Schema):
    first_name: str | None = None
    last_name: str | None = None
    is_active: bool | None = None
    password: str | None = None


class StudioUserOut(Schema):
    id: UUID
    username: str
    email: str
    first_name: str
    last_name: str
    is_active: bool
    is_staff: bool
    is_superuser: bool
    is_super_admin: bool
    date_joined: datetime
    assignments: list[ScopeAssignmentOut]


class StudioUserListOut(Schema):
    items: list[StudioUserOut]
    total: int
    limit: int
    offset: int


class AuditLogOut(Schema):
    id: UUID
    actor_id: UUID | None
    actor_email: str
    action: str
    target_type: str
    target_id: UUID | None
    metadata: dict[str, Any]
    ip_address: str | None
    created_at: datetime


class AuditLogListOut(Schema):
    items: list[AuditLogOut]
    total: int
    limit: int
    offset: int
