"""Data migration to seed the 4 canonical Slice 004 staff roles idempotently."""

from __future__ import annotations

from django.db import migrations

CANONICAL_ROLES = [
    {
        "slug": "super_admin",
        "name": "Super Admin",
        "description": "Full owner access across V1/V2 content, visibility controls, users, scoped roles, and audit logs.",
        "capabilities": [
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
    },
    {
        "slug": "ingestion_operator",
        "name": "Ingestion Operator",
        "description": "Import structured books, edit chapters & topic chunks, split/merge, enrich metadata, and mark V1 content verified within assigned scopes.",
        "capabilities": [
            "v1.read",
            "v1.import",
            "v1.edit",
            "v1.split_merge",
            "v1.enrich",
            "v1.verify",
            "v1.rollback",
            "v1.flag",
        ],
    },
    {
        "slug": "subject_expert",
        "name": "Subject Expert",
        "description": "Search & read V1 content in assigned scopes plus public V1; author V2 curated course drafts (Slice 005).",
        "capabilities": [
            "v1.read",
        ],
    },
    {
        "slug": "reviewer",
        "name": "Reviewer / Approver",
        "description": "Read V1 content in assigned scopes, flag V1 topics needing review, and approve/publish V2 course snapshots (Slice 005).",
        "capabilities": [
            "v1.read",
            "v1.flag",
        ],
    },
]


def seed_roles(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    for role_data in CANONICAL_ROLES:
        Role.objects.update_or_create(
            slug=role_data["slug"],
            defaults={
                "name": role_data["name"],
                "description": role_data["description"],
                "capabilities": role_data["capabilities"],
                "is_system": True,
            },
        )


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_role_alter_user_groups_auditlog_userscopeassignment"),
    ]

    operations = [
        migrations.RunPython(seed_roles, noop),
    ]
