import uuid

import django.db.models.deletion
from django.db import migrations, models
from django.db.models import F, Q


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("core", "0001_enable_extensions"),
    ]

    operations = [
        migrations.CreateModel(
            name="TaxonomyNode",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("board", "Board"),
                            ("exam", "Exam"),
                            ("class_level", "Class Level"),
                            ("subject", "Subject"),
                            ("stream", "Stream"),
                            ("unit", "Unit"),
                            ("topic", "Topic"),
                        ],
                        db_index=True,
                        max_length=32,
                    ),
                ),
                ("slug", models.SlugField(max_length=128)),
                ("code", models.CharField(blank=True, max_length=128, null=True)),
                ("name_en", models.CharField(max_length=255)),
                ("name_hi", models.CharField(blank=True, default="", max_length=255)),
                ("names_i18n", models.JSONField(blank=True, default=dict)),
                ("sort_order", models.IntegerField(default=0)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "parent",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="children",
                        to="taxonomy.taxonomynode",
                    ),
                ),
            ],
            options={
                "ordering": ["sort_order", "name_en"],
                "indexes": [
                    models.Index(fields=["kind", "is_active", "sort_order"], name="idx_tax_kind_act_sort"),
                    models.Index(fields=["parent", "is_active", "sort_order"], name="idx_tax_par_act_sort"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=Q(parent__isnull=False),
                        fields=("parent", "slug"),
                        name="uq_taxonomy_parent_slug",
                    ),
                    models.UniqueConstraint(
                        condition=Q(parent__isnull=True),
                        fields=("slug",),
                        name="uq_taxonomy_root_slug",
                    ),
                    models.UniqueConstraint(
                        condition=Q(code__isnull=False) & ~Q(code=""),
                        fields=("code",),
                        name="uq_taxonomy_code",
                    ),
                    models.CheckConstraint(
                        condition=~Q(id=F("parent_id")),
                        name="chk_taxonomy_not_self_parent",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="Tag",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("slug", models.SlugField(max_length=128, unique=True)),
                ("name_en", models.CharField(max_length=255)),
                ("name_hi", models.CharField(blank=True, default="", max_length=255)),
                (
                    "category",
                    models.CharField(
                        choices=[
                            ("exam_focus", "Exam Focus"),
                            ("format", "Format"),
                            ("difficulty", "Difficulty"),
                            ("custom", "Custom"),
                        ],
                        db_index=True,
                        default="custom",
                        max_length=32,
                    ),
                ),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["category", "slug"],
                "indexes": [
                    models.Index(fields=["category", "is_active", "slug"], name="idx_tag_cat_act_slug"),
                ],
            },
        ),
    ]
