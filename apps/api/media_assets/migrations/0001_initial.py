import uuid

from django.db import migrations, models
from django.db.models import Q

import media_assets.models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("core", "0001_enable_extensions"),
    ]

    operations = [
        migrations.CreateModel(
            name="MediaAsset",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("source_pdf", "Source PDF"),
                            ("page_image", "Page Image"),
                            ("cropped_figure", "Cropped Figure"),
                            ("diagram", "Diagram"),
                            ("attachment_pdf", "Attachment PDF"),
                        ],
                        db_index=True,
                        max_length=32,
                    ),
                ),
                (
                    "sha256",
                    models.CharField(
                        max_length=64,
                        unique=True,
                        validators=[media_assets.models.sha256_hex_validator],
                    ),
                ),
                (
                    "storage_path",
                    models.CharField(
                        max_length=512,
                        validators=[media_assets.models.validate_relative_storage_path],
                    ),
                ),
                ("mime_type", models.CharField(max_length=128)),
                ("size_bytes", models.BigIntegerField()),
                ("width", models.PositiveIntegerField(blank=True, null=True)),
                ("height", models.PositiveIntegerField(blank=True, null=True)),
                ("alt_text_en", models.CharField(blank=True, default="", max_length=512)),
                ("alt_text_hi", models.CharField(blank=True, default="", max_length=512)),
                (
                    "visibility",
                    models.CharField(
                        choices=[
                            ("internal_only", "Internal Only"),
                            ("public_open", "Public Open"),
                        ],
                        db_index=True,
                        default="internal_only",
                        max_length=32,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(fields=["visibility", "kind"], name="idx_media_vis_kind"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=Q(size_bytes__gte=0),
                        name="chk_media_size_non_negative",
                    ),
                ],
            },
        ),
    ]
