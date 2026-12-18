"""Idempotent management command to seed CBSE/RBSE curriculum taxonomy and starter tags."""
from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from taxonomy.models import Tag, TaxonomyNode
from taxonomy.seed_data import (
    BOARDS,
    CLASS_LEVELS,
    JUNIOR_SUBJECTS,
    SENIOR_SUBJECTS,
    STARTER_TAGS,
)


class Command(BaseCommand):
    help = "Idempotently seed baseline CBSE/RBSE curriculum taxonomy nodes and starter metadata tags."

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        nodes_created = 0
        nodes_updated = 0

        for board_spec in BOARDS:
            board, created = TaxonomyNode.objects.update_or_create(
                parent=None,
                slug=board_spec["slug"],
                defaults={
                    "kind": TaxonomyNode.Kind.BOARD,
                    "code": board_spec["code"],
                    "name_en": board_spec["name_en"],
                    "name_hi": board_spec["name_hi"],
                    "sort_order": board_spec["sort_order"],
                    "is_active": True,
                },
            )
            nodes_created += int(created)
            nodes_updated += int(not created)

            for cls_spec in CLASS_LEVELS:
                cls_code = f"{board.code}-{cls_spec['num']}"
                cls_node, created = TaxonomyNode.objects.update_or_create(
                    parent=board,
                    slug=cls_spec["slug"],
                    defaults={
                        "kind": TaxonomyNode.Kind.CLASS_LEVEL,
                        "code": cls_code,
                        "name_en": cls_spec["name_en"],
                        "name_hi": cls_spec["name_hi"],
                        "sort_order": cls_spec["sort_order"],
                        "is_active": True,
                    },
                )
                nodes_created += int(created)
                nodes_updated += int(not created)

                subjects = JUNIOR_SUBJECTS if cls_spec["num"] <= 10 else SENIOR_SUBJECTS
                for subj_spec in subjects:
                    subj_code = f"{cls_code}-{subj_spec['short']}"
                    _, created = TaxonomyNode.objects.update_or_create(
                        parent=cls_node,
                        slug=subj_spec["slug"],
                        defaults={
                            "kind": TaxonomyNode.Kind.SUBJECT,
                            "code": subj_code,
                            "name_en": subj_spec["name_en"],
                            "name_hi": subj_spec["name_hi"],
                            "sort_order": subj_spec["sort_order"],
                            "is_active": True,
                        },
                    )
                    nodes_created += int(created)
                    nodes_updated += int(not created)

        tags_created = 0
        tags_updated = 0
        for tag_spec in STARTER_TAGS:
            _, created = Tag.objects.update_or_create(
                slug=tag_spec["slug"],
                defaults={
                    "name_en": tag_spec["name_en"],
                    "name_hi": tag_spec["name_hi"],
                    "category": tag_spec["category"],
                    "is_active": True,
                },
            )
            tags_created += int(created)
            tags_updated += int(not created)

        self.stdout.write(
            self.style.SUCCESS(
                f"Taxonomy seed complete: nodes(created={nodes_created}, updated={nodes_updated}), "
                f"tags(created={tags_created}, updated={tags_updated})."
            )
        )
