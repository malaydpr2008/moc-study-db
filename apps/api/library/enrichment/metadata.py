"""Automated bilingual metadata enrichment for V1 TopicChunks with manual override protection."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from library.enrichment.transliterate import contains_devanagari, generate_hinglish_aliases
from library.ingestion.splitter import extract_blocks_and_signals
from library.models import TopicChunk

MANUAL_OVERRIDES_KEY = "_manual_overrides"

_EN_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "with",
        "from",
        "this",
        "these",
        "those",
        "have",
        "has",
        "had",
        "are",
        "was",
        "were",
        "been",
        "being",
        "will",
        "would",
        "could",
        "should",
        "into",
        "onto",
        "about",
        "also",
        "then",
        "than",
        "when",
        "where",
        "which",
        "while",
        "each",
        "such",
        "their",
        "there",
        "here",
        "what",
        "when",
        "how",
        "can",
        "not",
        "but",
        "all",
        "any",
        "one",
        "two",
        "use",
        "used",
        "using",
        "find",
        "given",
        "let",
        "show",
        "following",
        "chapter",
        "section",
        "example",
        "exercise",
        "figure",
    }
)

_HI_STOPWORDS: frozenset[str] = frozenset(
    {
        "और",
        "का",
        "के",
        "की",
        "को",
        "में",
        "से",
        "पर",
        "है",
        "हैं",
        "था",
        "थे",
        "थी",
        "यह",
        "वह",
        "एक",
        "इस",
        "उस",
        "तथा",
        "या",
        "भी",
        "तो",
        "नहीं",
        "होता",
        "होती",
        "होते",
        "कर",
        "करना",
        "लिए",
        "द्वारा",
        "जाता",
        "जाती",
        "अध्याय",
        "उदाहरण",
        "अभ्यास",
    }
)

_LATEX_BLOCK_RE = re.compile(r"\$\$[\s\S]*?\$\$|\$[^$\n]+\$")
_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_HTML_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
_BOLD_TERM_RE = re.compile(r"\*\*([^*\n]{2,60})\*\*")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+)$", re.MULTILINE)
_EXERCISE_RE = re.compile(
    r"\b(exercise|exercises|practice|questions|problems)\b|अभ्यास|प्रश्नावली|प्रश्न",
    re.IGNORECASE,
)
_SYLLABUS_CODE_RE = re.compile(r"\b[A-Z]{2,6}(?:-[A-Z0-9]{1,8}){2,5}\b")
_WORD_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9\-]{2,}|[\u0900-\u097F]{2,}", re.UNICODE)


def _strip_markdown_to_plain(markdown: str) -> str:
    text = _HTML_COMMENT_RE.sub(" ", markdown or "")
    text = _IMAGE_RE.sub(" ", text)
    text = _LINK_RE.sub(r"\1", text)
    text = _LATEX_BLOCK_RE.sub(" ", text)
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("|") or line.startswith("```"):
            continue
        line = re.sub(r"^[-*+]\s+", "", line)
        line = re.sub(r"[*_`~]+", "", line)
        if line:
            lines.append(line)
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


def _extract_summary(markdown: str, *, max_chars: int = 240) -> str:
    plain = _strip_markdown_to_plain(markdown)
    if not plain:
        return ""
    sentences = re.split(r"(?<=[.!?।])\s+", plain)
    picked: list[str] = []
    total = 0
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if picked and total + len(sent) + 1 > max_chars:
            break
        picked.append(sent)
        total += len(sent) + 1
        if len(picked) >= 2:
            break
    result = " ".join(picked).strip()
    if len(result) > max_chars:
        result = result[: max_chars - 1].rstrip() + "…"
    return result


def _extract_keywords_and_concepts(
    *,
    title_en: str,
    title_hi: str,
    heading_path: list[str],
    body_markdown: str,
) -> tuple[list[str], list[str]]:
    keywords: list[str] = []
    seen_kw: set[str] = set()

    def _add_kw(term: str) -> None:
        cleaned = re.sub(r"\s+", " ", term.strip(" .,:;()[]{}")).strip()
        if len(cleaned) < 2:
            return
        key = cleaned.lower()
        if key in seen_kw or key in _EN_STOPWORDS or key in _HI_STOPWORDS:
            return
        seen_kw.add(key)
        keywords.append(cleaned)

    for seed in [title_en, title_hi, *(heading_path or [])]:
        if seed:
            _add_kw(seed)

    # Bold terms & subheadings are high-signal concepts
    concepts: list[str] = []
    seen_concepts: set[str] = set()
    for match in _BOLD_TERM_RE.findall(body_markdown or ""):
        term = match.strip(" .,:;")
        low = term.lower()
        if len(term) >= 2 and low not in seen_concepts and low not in _EN_STOPWORDS:
            seen_concepts.add(low)
            concepts.append(term)
            _add_kw(term)

    for heading in _HEADING_RE.findall(body_markdown or ""):
        term = heading.strip(" .,:;")
        low = term.lower()
        if len(term) >= 2 and low not in seen_concepts:
            seen_concepts.add(low)
            concepts.append(term)

    # Top frequent terms from plain body text
    plain = _strip_markdown_to_plain(body_markdown)
    counts: Counter[str] = Counter()
    for token in _WORD_RE.findall(plain):
        low = token.lower()
        if low in _EN_STOPWORDS or low in _HI_STOPWORDS or low.isdigit():
            continue
        counts[low] += 1

    for token, _ in counts.most_common(12):
        _add_kw(token)
        if len(keywords) >= 16:
            break

    return keywords[:16], concepts[:12]


def extract_chunk_metadata(chunk: TopicChunk) -> dict[str, Any]:
    """Compute automated metadata dictionary + Hinglish aliases for a TopicChunk."""
    body = chunk.body_markdown or ""
    blocks, signals = extract_blocks_and_signals(body)
    has_formulas = bool(signals.get("has_formulas", False))
    has_examples = bool(signals.get("has_examples", False))
    diagram_count = int(
        signals.get("diagram_count", sum(1 for blk in blocks if blk.get("type") == "figure"))
    )
    has_exercises = bool(_EXERCISE_RE.search(body))

    keywords, concepts = _extract_keywords_and_concepts(
        title_en=chunk.title_en or "",
        title_hi=chunk.title_hi or "",
        heading_path=list(chunk.heading_path or []),
        body_markdown=body,
    )

    summary_text = _extract_summary(body)
    is_hi = (chunk.language or "").startswith("hin") or (
        contains_devanagari(summary_text) and not (chunk.title_en or "").strip()
    )
    summary_en = "" if is_hi else summary_text
    summary_hi = summary_text if is_hi or contains_devanagari(summary_text) else ""

    # Collect syllabus codes from taxonomy nodes and text
    syllabus_codes_set: set[str] = set()
    for code in _SYLLABUS_CODE_RE.findall(f"{chunk.title_en} {body}"):
        syllabus_codes_set.add(code)
    if chunk.pk:
        for node_code in chunk.taxonomy_nodes.exclude(code="").values_list("code", flat=True):
            syllabus_codes_set.add(node_code)
    if chunk.book_id:
        for node_code in chunk.book.taxonomy_nodes.exclude(code="").values_list("code", flat=True):
            syllabus_codes_set.add(node_code)

    hinglish_sources = [chunk.title_hi or "", *(chunk.heading_path or []), *keywords, *concepts]
    search_aliases = generate_hinglish_aliases(hinglish_sources)

    return {
        "keywords": keywords,
        "concepts": concepts,
        "summary_en": summary_en,
        "summary_hi": summary_hi,
        "syllabus_codes": sorted(syllabus_codes_set),
        "content_signals": {
            "has_formulas": has_formulas,
            "has_examples": has_examples,
            "has_exercises": has_exercises,
            "diagram_count": diagram_count,
        },
        "search_aliases": search_aliases,
        "difficulty": chunk.difficulty or TopicChunk.Difficulty.STANDARD,
        "has_formulas": has_formulas,
        "has_examples": has_examples,
    }


def enrich_topic_chunk(
    chunk: TopicChunk,
    *,
    force: bool = False,
    save: bool = True,
) -> TopicChunk:
    """Enrich a TopicChunk with automated metadata while respecting manual overrides."""
    extracted = extract_chunk_metadata(chunk)
    meta: dict[str, Any] = dict(chunk.metadata or {})
    manual_overrides: set[str] = set() if force else set(meta.get(MANUAL_OVERRIDES_KEY) or [])

    for key in ("keywords", "concepts", "summary_en", "summary_hi", "syllabus_codes"):
        if key not in manual_overrides:
            meta[key] = extracted[key]

    # Always refresh objective content_signals from body_markdown
    meta["content_signals"] = extracted["content_signals"]

    if force:
        meta.pop(MANUAL_OVERRIDES_KEY, None)
    elif manual_overrides:
        meta[MANUAL_OVERRIDES_KEY] = sorted(manual_overrides)

    chunk.metadata = meta
    chunk.has_formulas = extracted["has_formulas"]
    chunk.has_examples = extracted["has_examples"]

    if "search_aliases" not in manual_overrides:
        chunk.search_aliases = extracted["search_aliases"]
    if "difficulty" not in manual_overrides and not chunk.difficulty:
        chunk.difficulty = extracted["difficulty"]

    if save:
        chunk.save(
            update_fields=[
                "metadata",
                "search_aliases",
                "difficulty",
                "has_formulas",
                "has_examples",
                "updated_at",
            ]
        )
    return chunk
