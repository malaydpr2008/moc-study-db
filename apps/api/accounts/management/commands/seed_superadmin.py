"""Idempotent management command to provision or update the initial Super Admin user."""

from __future__ import annotations

import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from accounts.models import Role, UserScopeAssignment


class Command(BaseCommand):
    help = "Idempotently create or update the initial Super Admin user from env vars or CLI flags."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--username", default=None, help="Super Admin username (or SUPERADMIN_USERNAME)")
        parser.add_argument("--email", default=None, help="Super Admin email (or SUPERADMIN_EMAIL)")
        parser.add_argument("--password", default=None, help="Super Admin password (or SUPERADMIN_PASSWORD)")

    def handle(self, *args, **options) -> None:
        username = (options["username"] or os.environ.get("SUPERADMIN_USERNAME") or "").strip()
        email = (options["email"] or os.environ.get("SUPERADMIN_EMAIL") or "").strip()
        password = (options["password"] or os.environ.get("SUPERADMIN_PASSWORD") or "").strip()

        missing = [
            name
            for name, val in (
                ("SUPERADMIN_USERNAME/--username", username),
                ("SUPERADMIN_EMAIL/--email", email),
                ("SUPERADMIN_PASSWORD/--password", password),
            )
            if not val
        ]
        if missing:
            raise CommandError("Missing required Super Admin credentials: " + ", ".join(missing))

        User = get_user_model()
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "email": email,
                "is_staff": True,
                "is_superuser": True,
                "is_active": True,
            },
        )
        user.email = email
        user.is_staff = True
        user.is_superuser = True
        user.is_active = True
        user.set_password(password)
        user.save()

        super_role = Role.objects.filter(slug=Role.Slug.SUPER_ADMIN).first()
        if super_role is not None:
            has_active_global = UserScopeAssignment.objects.active().filter(
                user=user,
                role=super_role,
                taxonomy_node__isnull=True,
                course_id__isnull=True,
            ).exists()
            if not has_active_global:
                UserScopeAssignment.objects.create(
                    user=user,
                    role=super_role,
                    can_self_publish=True,
                    granted_by=user,
                    notes="Seeded initial Super Admin assignment",
                )

        action = "Created" if created else "Updated"
        self.stdout.write(self.style.SUCCESS(f"{action} Super Admin user '{user.username}' ({user.email})."))
