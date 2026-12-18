"""Management command to import structured textbook content bundles into V1 Source Library."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from library.ingestion.contract import (
    ContractValidationError,
    infer_source_format,
)
from library.ingestion.pipeline import import_bundle_from_bytes, parse_bundle_bytes
from library.ingestion.splitter import (
    split_explicit_chapters,
    split_single_markdown_into_chapters,
)


class Command(BaseCommand):
    help = "Import a structured textbook bundle (.zip, .json, or .md) conforming to Content Import Contract v1.0."

    def add_arguments(self, parser) -> None:
        parser.add_argument("path", type=str, help="Path to .zip bundle, .json bundle, or .md file")
        parser.add_argument(
            "--format",
            dest="source_format",
            choices=["zip_bundle", "json_bundle", "markdown"],
            default=None,
            help="Explicit source format (inferred from file extension if omitted)",
        )
        parser.add_argument("--slug", default=None, help="Override/provide SourceBook slug")
        parser.add_argument("--title", default=None, help="Override/provide SourceBook title")
        parser.add_argument(
            "--primary-lang", default=None, help="Override primary language (e.g., eng, hin)"
        )
        parser.add_argument("--license", default=None, help="Override book license")
        parser.add_argument("--visibility", default=None, help="Override book visibility")
        parser.add_argument(
            "--taxonomy",
            default=None,
            help="Comma-separated TaxonomyNode codes/slugs (e.g., cbse,class-10,mathematics)",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Force re-import even on identical checksum or verified TopicChunks",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Validate contract and preview chapters/chunks without writing to the database",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        file_path = Path(options["path"])
        if not file_path.is_file():
            raise CommandError(f"Input file not found: {file_path}")

        raw_bytes = file_path.read_bytes()
        source_format = options["source_format"] or infer_source_format(file_path.name)

        overrides: dict[str, Any] = {}
        if options.get("slug"):
            overrides["slug"] = options["slug"]
        if options.get("title"):
            overrides["title"] = options["title"]
        if options.get("primary_lang"):
            overrides["primary_lang"] = options["primary_lang"]
        if options.get("license"):
            overrides["license"] = options["license"]
        if options.get("visibility"):
            overrides["visibility"] = options["visibility"]
        if options.get("taxonomy"):
            overrides["taxonomy_codes"] = [
                c.strip() for c in options["taxonomy"].split(",") if c.strip()
            ]

        try:
            if options["dry_run"]:
                parsed = parse_bundle_bytes(
                    raw_bytes,
                    source_format=source_format,
                    book_overrides=overrides or None,
                )
                if parsed.chapters:
                    split_ch = split_explicit_chapters(
                        [
                            {
                                "chapter_number": c.chapter_number,
                                "slug": c.slug,
                                "title_en": c.title_en,
                                "title_hi": c.title_hi,
                                "markdown": c.markdown,
                            }
                            for c in parsed.chapters
                        ],
                        primary_lang=parsed.book.primary_lang,
                    )
                else:
                    split_ch = split_single_markdown_into_chapters(
                        parsed.full_markdown or "",
                        primary_lang=parsed.book.primary_lang,
                        book_title=parsed.book.title,
                    )
                total_topics = sum(len(c.topics) for c in split_ch)
                self.stdout.write(
                    self.style.SUCCESS(
                        f"[DRY RUN] Valid {source_format} for book={parsed.book.slug!r} "
                        f"(checksum={parsed.source_checksum[:12]}): "
                        f"{len(split_ch)} chapters, {total_topics} topic chunks, "
                        f"{len(parsed.assets_bytes)} assets."
                    )
                )
                return

            job, summary = import_bundle_from_bytes(
                raw_bytes,
                source_format=source_format,
                book_overrides=overrides or None,
                force=bool(options["force"]),
            )
        except ContractValidationError as exc:
            raise CommandError(f"Contract validation failed: {exc}") from exc
        except Exception as exc:
            raise CommandError(f"Import failed: {exc}") from exc

        if summary.get("idempotent_skip"):
            self.stdout.write(
                self.style.SUCCESS(
                    f"Idempotent skip: book={job.book.slug!r} already imported "
                    f"(job={job.id}, checksum={job.source_checksum[:12]})."
                )
            )
        else:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Imported book={job.book.slug!r} (job={job.id}, status={job.status}): "
                    f"{summary['chapters_count']} chapters, {summary['chunks_count']} topic chunks, "
                    f"{summary['pages_count']} pages, {job.warnings_count} warnings."
                )
            )
