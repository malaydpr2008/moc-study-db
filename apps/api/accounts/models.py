"""Custom UUID User model, Scoped RBAC models, and append-only AuditLog."""

from __future__ import annotations

import uuid

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)

    def __str__(self) -> str:
        return self.username


class Role(models.Model):
    """Canonical authority profiles for owner-controlled Scoped RBAC."""

    class Slug(models.TextChoices):
        SUPER_ADMIN = "super_admin", "Super Admin"
        INGESTION_OPERATOR = "ingestion_operator", "Ingestion Operator"
        SUBJECT_EXPERT = "subject_expert", "Subject Expert"
        REVIEWER = "reviewer", "Reviewer / Approver"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.CharField(max_length=64, unique=True, choices=Slug.choices)
    name = models.CharField(max_length=128)
    description = models.TextField(blank=True, default="")
    capabilities = models.JSONField(default=list, blank=True)
    is_system = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["slug"]

    def __str__(self) -> str:
        return f"{self.name} ({self.slug})"


class UserScopeAssignmentQuerySet(models.QuerySet):
    def active(self, at=None) -> UserScopeAssignmentQuerySet:
        now = at or timezone.now()
        return self.filter(revoked_at__isnull=True).filter(
            Q(expires_at__isnull=True) | Q(expires_at__gt=now)
        )


class UserScopeAssignment(models.Model):
    """Links a staff User + Role to a global, TaxonomyNode, or Course scope."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="scope_assignments",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    taxonomy_node = models.ForeignKey(
        "taxonomy.TaxonomyNode",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="scope_assignments",
    )
    course_id = models.UUIDField(null=True, blank=True)
    can_self_publish = models.BooleanField(default=False)
    expires_at = models.DateTimeField(null=True, blank=True)
    granted_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="granted_assignments",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="revoked_assignments",
    )
    notes = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserScopeAssignmentQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=~(Q(taxonomy_node__isnull=False) & Q(course_id__isnull=False)),
                name="chk_scope_not_both_taxonomy_and_course",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "revoked_at"], name="idx_scope_user_revoked"),
            models.Index(fields=["role", "revoked_at"], name="idx_scope_role_revoked"),
            models.Index(fields=["taxonomy_node", "revoked_at"], name="idx_scope_node_revoked"),
            models.Index(fields=["expires_at"], name="idx_scope_expires_at"),
        ]

    @property
    def is_active(self) -> bool:
        if self.revoked_at is not None:
            return False
        if self.expires_at is not None and self.expires_at <= timezone.now():
            return False
        return True

    def clean(self) -> None:
        super().clean()
        if self.taxonomy_node_id is not None and self.course_id is not None:
            raise ValidationError("A scope assignment cannot specify both taxonomy_node and course_id.")

    def __str__(self) -> str:
        scope = self.taxonomy_node.code if self.taxonomy_node_id else (str(self.course_id) if self.course_id else "global")
        return f"{self.user.username}:{self.role.slug}@{scope}"


class AuditLog(models.Model):
    """Append-only governance and security audit trail."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
    )
    actor_email = models.CharField(max_length=254, blank=True, default="")
    action = models.CharField(max_length=96, db_index=True)
    target_type = models.CharField(max_length=64, db_index=True)
    target_id = models.UUIDField(null=True, blank=True, db_index=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["action", "-created_at"], name="idx_audit_action_created"),
            models.Index(fields=["target_type", "target_id", "-created_at"], name="idx_audit_target_created"),
            models.Index(fields=["actor", "-created_at"], name="idx_audit_actor_created"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("AuditLog entries are append-only and cannot be modified.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("AuditLog entries are append-only and cannot be deleted.")

    def __str__(self) -> str:
        return f"{self.action} ({self.target_type}:{self.target_id})"
