"""Django Admin registrations for V1 Source Library models."""

from __future__ import annotations

from django.contrib import admin

from library.models import BookChapter, BookPage, ImportJob, SourceBook, TopicChunk


@admin.register(SourceBook)
class SourceBookAdmin(admin.ModelAdmin):
    list_display = (
        "slug",
        "title",
        "primary_lang",
        "license",
        "visibility",
        "status",
        "updated_at",
    )
    list_filter = ("visibility", "status", "license", "primary_lang")
    search_fields = ("slug", "title", "isbn", "publisher")


@admin.register(ImportJob)
class ImportJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "book",
        "source_format",
        "status",
        "progress_items",
        "total_items",
        "warnings_count",
        "created_at",
    )
    list_filter = ("source_format", "status")
    search_fields = ("book__slug", "source_checksum")


@admin.register(BookPage)
class BookPageAdmin(admin.ModelAdmin):
    list_display = ("book", "page_number", "is_verified", "verified_at")
    list_filter = ("is_verified",)
    search_fields = ("book__slug",)


@admin.register(BookChapter)
class BookChapterAdmin(admin.ModelAdmin):
    list_display = (
        "book",
        "chapter_number",
        "slug",
        "title_en",
        "title_hi",
        "page_start",
        "page_end",
        "sort_order",
    )
    search_fields = ("book__slug", "slug", "title_en", "title_hi")


@admin.register(TopicChunk)
class TopicChunkAdmin(admin.ModelAdmin):
    list_display = (
        "book",
        "chapter",
        "slug",
        "language",
        "visibility",
        "status",
        "version",
        "has_formulas",
        "has_examples",
    )
    list_filter = ("visibility", "status", "language", "has_formulas", "has_examples")
    search_fields = ("book__slug", "slug", "title_en", "title_hi")
