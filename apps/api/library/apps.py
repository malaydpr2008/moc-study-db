"""Django AppConfig for V1 Structured Source Library."""

from __future__ import annotations

from django.apps import AppConfig


class LibraryConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "library"
    verbose_name = "V1 Source Library"
