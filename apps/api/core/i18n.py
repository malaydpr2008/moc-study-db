"""Deterministic bilingual localization (?lang=en|hi or Accept-Language)."""
from __future__ import annotations

from typing import Literal

from django.http import HttpRequest

SupportedLang = Literal["en", "hi"]


def resolve_requested_lang(
    request: HttpRequest, lang_param: str | None = None
) -> SupportedLang:
    """Resolve requested language from explicit ?lang param, then Accept-Language, default 'en'."""
    if lang_param:
        normalized = lang_param.strip().lower()
        if normalized in {"en", "hi"}:
            return normalized  # type: ignore[return-value]

    accept = request.headers.get("Accept-Language", "")
    for part in accept.split(","):
        code = part.split(";")[0].strip().lower()
        if code.startswith("hi"):
            return "hi"
        if code.startswith("en"):
            return "en"

    return "en"


def localize_pair(
    *,
    name_en: str,
    name_hi: str,
    requested_lang: SupportedLang,
) -> tuple[str, SupportedLang, bool]:
    """Return (resolved_name, served_lang, fallback) deterministically."""
    clean_en = (name_en or "").strip()
    clean_hi = (name_hi or "").strip()

    if requested_lang == "hi":
        if clean_hi:
            return clean_hi, "hi", False
        return clean_en, "en", True

    if clean_en:
        return clean_en, "en", False
    return clean_hi, "hi", True
