"""Append-only AuditLog helper with safe client IP extraction."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.http import HttpRequest

from accounts.models import AuditLog


def extract_client_ip(request: HttpRequest | None) -> str | None:
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    remote = request.META.get("REMOTE_ADDR", "").strip()
    return remote or None


def record_audit_log(
    *,
    actor: Any,
    action: str,
    target_type: str,
    target_id: UUID | str | None = None,
    metadata: dict[str, Any] | None = None,
    request: HttpRequest | None = None,
) -> AuditLog:
    actor_obj = actor if (actor is not None and getattr(actor, "is_authenticated", False)) else None
    actor_email = getattr(actor_obj, "email", "") or ""
    normalized_target_id: UUID | None = None
    if target_id is not None:
        normalized_target_id = target_id if isinstance(target_id, UUID) else UUID(str(target_id))

    return AuditLog.objects.create(
        actor=actor_obj,
        actor_email=actor_email,
        action=action,
        target_type=target_type,
        target_id=normalized_target_id,
        metadata=metadata or {},
        ip_address=extract_client_ip(request),
    )
