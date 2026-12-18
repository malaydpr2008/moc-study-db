"""Weighted A/B/C/D PostgreSQL search_vector, suggest_text, tag_slugs, and embedding indexer."""

from __future__ import annotations

import re
import unicodedata

from django.contrib.postgres.search import SearchVector
from django.db.models import Value

from library.models import TopicChunk
from library.search.embeddings import get_embedding_provider

_MD_NOISE_RE = re.compile(r"<!--[\s\S]*?-->|!\[[^\]]*\]\([^)]+\)|[#*_`~>|]")


def _strip_accents(text: str) -> str:
    """Apply ASCII-safe diacritic folding while preserving Devanagari characters intact."""
    if not text:
        return ""
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if 0x0900 <= code <= 0x097F:
            out.append(ch)
        else:
            decomposed = unicodedata.normalize("NFKD", ch)
            out.append("".join(c for c in decomposed if unicodedata.category(c) != "Mn"))
    return re.sub(r"\s+", " ", "".join(out)).strip()


def build_suggest_text(chunk: TopicChunk) -> str:
    """Build narrow typeahead text from titles, keywords, and Hinglish search_aliases only."""
    meta = chunk.metadata or {}
    parts: list[str] = [
        chunk.title_en or "",
        chunk.title_hi or "",
        " ".join(str(k) for k in (meta.get("keywords") or [])),
        " ".join(str(a) for a in (chunk.search_aliases or [])),
    ]
    combined = " ".join(p for p in parts if p)
    return _strip_accents(combined).lower()[:512]


def build_embedding_passage(chunk: TopicChunk) -> str:
    """Build concise bilingual passage text for 384-dim semantic embedding."""
    meta = chunk.metadata or {}
    parts = [
        chunk.title_en or "",
        chunk.title_hi or "",
        " ".join(chunk.heading_path or []),
        " ".join(str(k) for k in (meta.get("keywords") or [])),
        " ".join(str(a) for a in (chunk.search_aliases or [])),
        str(meta.get("summary_en") or ""),
        str(meta.get("summary_hi") or ""),
        _MD_NOISE_RE.sub(" ", chunk.body_markdown or "")[:1200],
    ]
    return re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()


def index_topic_chunk_record(
    chunk: TopicChunk,
    *,
    compute_embedding: bool = True,
) -> TopicChunk:
    """Refresh suggest_text, tag_slugs, weighted A/B/C/D search_vector, and optional embedding."""
    meta = chunk.metadata or {}

    weight_a = _strip_accents(
        " ".join(
            filter(
                None,
                [
                    chunk.title_en or "",
                    chunk.title_hi or "",
                    " ".join(str(k) for k in (meta.get("keywords") or [])),
                    " ".join(str(a) for a in (chunk.search_aliases or [])),
                ],
            )
        )
    )
    weight_b = _strip_accents(
        " ".join(
            filter(
                None,
                [
                    " ".join(chunk.heading_path or []),
                    " ".join(str(c) for c in (meta.get("concepts") or [])),
                    " ".join(str(s) for s in (meta.get("syllabus_codes") or [])),
                ],
            )
        )
    )
    weight_c = _strip_accents(
        " ".join(
            filter(
                None,
                [
                    str(meta.get("summary_en") or ""),
                    str(meta.get("summary_hi") or ""),
                ],
            )
        )
    )
    weight_d = _strip_accents(_MD_NOISE_RE.sub(" ", chunk.body_markdown or ""))

    suggest_text = build_suggest_text(chunk)
    tag_slugs = list(chunk.tags.filter(is_active=True).values_list("slug", flat=True))

    search_vector_expr = (
        SearchVector(Value(weight_a), config="simple", weight="A")
        + SearchVector(Value(weight_b), config="simple", weight="B")
        + SearchVector(Value(weight_c), config="simple", weight="C")
        + SearchVector(Value(weight_d), config="simple", weight="D")
    )

    update_kwargs: dict[str, object] = {
        "suggest_text": suggest_text,
        "tag_slugs": tag_slugs,
        "search_vector": search_vector_expr,
    }
    if compute_embedding:
        provider = get_embedding_provider()
        passage = build_embedding_passage(chunk)
        update_kwargs["embedding"] = provider.embed_document(passage)

    TopicChunk.objects.filter(pk=chunk.pk).update(**update_kwargs)
    chunk.refresh_from_db()
    return chunk
