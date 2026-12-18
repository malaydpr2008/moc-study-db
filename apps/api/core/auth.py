"""Reusable Studio staff authentication guards (Slice 004 Scoped RBAC seam)."""

from __future__ import annotations

from typing import Any

from django.contrib.auth import authenticate, get_user_model
from django.http import HttpRequest
from ninja.errors import HttpError
from ninja.security import HttpBasicAuth, SessionAuth


def _require_active_staff(user: Any) -> Any:
    if not user or not getattr(user, "is_authenticated", False):
        return None
    if not getattr(user, "is_active", False):
        raise HttpError(403, "User account is inactive.")
    if not (getattr(user, "is_staff", False) or getattr(user, "is_superuser", False)):
        raise HttpError(403, "Staff permissions are required to access Studio endpoints.")
    return user


class StudioSessionAuth(SessionAuth):
    """Django session authentication for active staff/superuser accounts."""

    def authenticate(self, request: HttpRequest, key: str | None) -> Any:
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return None
        return _require_active_staff(user)


class StudioBasicAuth(HttpBasicAuth):
    """HTTP Basic authentication for active staff/superuser accounts (email or username + password)."""

    def authenticate(self, request: HttpRequest, username: str, password: str) -> Any:
        user = authenticate(request, username=username, password=password)
        if user is None and "@" in username:
            User = get_user_model()
            candidate = User.objects.filter(email__iexact=username).first()
            if candidate is not None and candidate.check_password(password):
                user = candidate
        if user is None:
            return None
        return _require_active_staff(user)


# Pass this list to Ninja Router(..., auth=STUDIO_STAFF_AUTH) so Slice 004 can
# extend it with Role/UserScopeAssignment checks in one central place.
STUDIO_STAFF_AUTH = [StudioSessionAuth(), StudioBasicAuth()]
