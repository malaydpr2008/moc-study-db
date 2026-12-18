"""Deterministic bilingual Markdown splitter, page-anchor parser, and structural signal extractor."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from django.utils.text import slugify

PAGE_ANCHOR_RE = re.compile(r"<!--\s*p(\d{1,6})\s*-->", re.IGNORECASE)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
DISPLAY_MATH_INLINE_RE = re.compile(r"^\s*\$\$.+\$\$\s*$")
DISPLAY_MATH_DELIM_RE = re.compile(r"^\s*\$\$\s*$")
INLINE_MATH_RE = re.compile(r"(?<!\$)\$(?!\$)(?:[^$\\]|\\.)+\$(?!\$)")
IMAGE_LINE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"([^\"]*)\")?\)")
TABLE_ROW_RE = re.compile(r"^\s*\|.+\|\s*$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")

CHAPTER_PATTERN_RE = re.compile(
    r"^(?:chapter|unit|ch\.?)\s*([0-9ivxlcdm]+)\b|^(?:अध्याय|पाठ|इकाई)\s*([0-9०-९]+)",
    re.IGNORECASE,
)
EXAMPLE_PATTERN_RE = re.compile(
    r"\b(?:worked\s+example|example|illustration|solved\s+example)\b|(?:उदाहरण|हल\s+किया\s+गया)",
    re.IGNORECASE,
)
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


@dataclass
class SplitTopic:
    slug: str
    sort_order: int
    title_en: str
    title_hi: str
    heading_path: list[str]
    page_start: int | None
    page_end: int | None
    language: str
    body_markdown: str
    blocks: list[dict[str, Any]]
    has_formulas: bool
    has_examples: bool
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class SplitChapter:
    chapter_number: str
    slug: str
    title_en: str
    title_hi: str
    page_start: int | None
    page_end: int | None
    sort_order: int
    summary: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    topics: list[SplitTopic] = field(default_factory=list)


def is_devanagari(text: str) -> bool:
    return bool(DEVANAGARI_RE.search(text or ""))


def make_unique_slug(raw_title: str, fallback_prefix: str, index: int, used: set[str]) -> str:
    """Generate a deterministic, Unicode-safe, non-empty ASCII slug unique within `used`."""
    ascii_candidate = slugify((raw_title or "").translate(DEVANAGARI_DIGITS))
    base = ascii_candidate[:140] if ascii_candidate else f"{fallback_prefix}-{index}"
    candidate = base
    suffix = 2
    while candidate in used:
        candidate = f"{base[:140]}-{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def extract_page_slices(markdown: str) -> dict[int, str]:
    """Split raw Markdown by `<!-- pNNNN -->` anchors into `{page_number: page_markdown}`."""
    matches = list(PAGE_ANCHOR_RE.finditer(markdown))
    if not matches:
        return {}

    pages: dict[int, list[str]] = {}
    for idx, match in enumerate(matches):
        page_num = int(match.group(1))
        if page_num < 1:
            continue
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(markdown)
        chunk = markdown[start:end].strip()
        pages.setdefault(page_num, []).append(chunk)

    return {num: "\n\n".join(parts).strip() for num, parts in pages.items()}


def extract_blocks_and_signals(markdown: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Parse Markdown into structured blocks and compute formula/example/diagram signals."""
    blocks: list[dict[str, Any]] = []
    lines = markdown.splitlines()
    n = len(lines)
    i = 0
    formula_count = 0
    diagram_count = 0
    has_examples = bool(EXAMPLE_PATTERN_RE.search(markdown))

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped or PAGE_ANCHOR_RE.fullmatch(stripped):
            i += 1
            continue

        # Fenced code block
        fence_match = FENCE_RE.match(line)
        if fence_match:
            fence = fence_match.group(1)
            buf = [line]
            i += 1
            while i < n:
                buf.append(lines[i])
                if lines[i].strip().startswith(fence):
                    i += 1
                    break
                i += 1
            blocks.append({"type": "code", "text": "\n".join(buf)})
            continue

        # Display math block ($$ ... $$)
        if DISPLAY_MATH_INLINE_RE.match(line):
            formula_count += 1
            blocks.append({"type": "formula", "text": stripped})
            i += 1
            continue
        if DISPLAY_MATH_DELIM_RE.match(line):
            buf = [line]
            i += 1
            while i < n:
                buf.append(lines[i])
                if DISPLAY_MATH_DELIM_RE.match(lines[i]):
                    i += 1
                    break
                i += 1
            formula_count += 1
            blocks.append({"type": "formula", "text": "\n".join(buf)})
            continue

        # Markdown table block
        if TABLE_ROW_RE.match(line) and i + 1 < n and TABLE_SEP_RE.match(lines[i + 1]):
            buf = [line, lines[i + 1]]
            i += 2
            while i < n and TABLE_ROW_RE.match(lines[i]):
                buf.append(lines[i])
                i += 1
            table_text = "\n".join(buf)
            formula_count += len(INLINE_MATH_RE.findall(table_text))
            blocks.append({"type": "table", "text": table_text})
            continue

        # Heading
        heading_match = HEADING_RE.match(line)
        if heading_match:
            level = len(heading_match.group(1))
            text = heading_match.group(2).strip()
            blocks.append({"type": "heading", "level": level, "text": text})
            i += 1
            continue

        # Standalone image / figure line
        img_match = IMAGE_LINE_RE.search(line)
        if img_match and stripped == img_match.group(0):
            diagram_count += 1
            blocks.append(
                {
                    "type": "figure",
                    "alt": img_match.group(1),
                    "url": img_match.group(2),
                }
            )
            i += 1
            continue

        # Paragraph (collect contiguous plain lines)
        buf = [line]
        i += 1
        while i < n:
            nxt = lines[i]
            nxt_stripped = nxt.strip()
            if (
                not nxt_stripped
                or PAGE_ANCHOR_RE.fullmatch(nxt_stripped)
                or FENCE_RE.match(nxt)
                or DISPLAY_MATH_DELIM_RE.match(nxt)
                or DISPLAY_MATH_INLINE_RE.match(nxt)
                or HEADING_RE.match(nxt)
                or (TABLE_ROW_RE.match(nxt) and i + 1 < n and TABLE_SEP_RE.match(lines[i + 1]))
            ):
                break
            buf.append(nxt)
            i += 1

        para_text = "\n".join(buf).strip()
        inline_formulas = len(INLINE_MATH_RE.findall(para_text))
        formula_count += inline_formulas
        inline_imgs = IMAGE_LINE_RE.findall(para_text)
        diagram_count += len(inline_imgs)
        block_type = "example" if EXAMPLE_PATTERN_RE.search(para_text) else "paragraph"
        blocks.append({"type": block_type, "text": para_text})

    signals = {
        "has_formulas": formula_count > 0,
        "has_examples": has_examples,
        "formula_count": formula_count,
        "diagram_count": diagram_count,
    }
    return blocks, signals


def _assign_bilingual_titles(
    heading_text: str,
    primary_lang: str,
    explicit_en: str = "",
    explicit_hi: str = "",
) -> tuple[str, str]:
    if explicit_en or explicit_hi:
        return explicit_en, explicit_hi
    if is_devanagari(heading_text) or primary_lang in {"hin", "san"}:
        return ("", heading_text) if is_devanagari(heading_text) else (heading_text, "")
    return heading_text, ""


def _extract_chapter_number(heading_text: str, fallback: int) -> str:
    match = CHAPTER_PATTERN_RE.search(heading_text or "")
    if match:
        raw = match.group(1) or match.group(2) or ""
        return raw.translate(DEVANAGARI_DIGITS)
    return str(fallback)


def _split_chapter_markdown_into_topics(
    *,
    chapter_title_label: str,
    markdown: str,
    primary_lang: str,
    used_topic_slugs: set[str],
    topic_order_start: int,
    initial_page: int | None = None,
) -> tuple[list[SplitTopic], int | None, int | None, int]:
    """Split a single chapter's Markdown into ordered SplitTopic records without breaking math/tables/code."""
    lines = markdown.splitlines()
    in_fence = False
    fence_marker = ""
    in_math = False

    current_page = initial_page
    sections: list[dict[str, Any]] = []
    active_section: dict[str, Any] | None = None
    h2_title: str | None = None

    def _start_section(title: str, level: int, heading_line: str | None) -> dict[str, Any]:
        nonlocal h2_title
        if level == 2:
            h2_title = title
            hpath = [chapter_title_label, title] if chapter_title_label else [title]
        elif level >= 3:
            hpath = [p for p in [chapter_title_label, h2_title, title] if p]
        else:
            hpath = [chapter_title_label] if chapter_title_label else [title]

        sec = {
            "title": title,
            "heading_path": hpath,
            "lines": [heading_line] if heading_line else [],
            "pages": [current_page] if current_page is not None else [],
        }
        sections.append(sec)
        return sec

    for line in lines:
        stripped = line.strip()

        # Track page anchors outside code blocks
        if not in_fence:
            for anchor in PAGE_ANCHOR_RE.finditer(line):
                pnum = int(anchor.group(1))
                if pnum >= 1:
                    current_page = pnum
                    if active_section is not None:
                        active_section["pages"].append(pnum)

        # Track fenced code blocks
        fence_match = FENCE_RE.match(line)
        if fence_match and not in_math:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif stripped.startswith(fence_marker):
                in_fence = False
                fence_marker = ""
            if active_section is None:
                active_section = _start_section(chapter_title_label or "Introduction", 1, None)
            active_section["lines"].append(line)
            continue

        # Track display math blocks
        if not in_fence and DISPLAY_MATH_DELIM_RE.match(line):
            in_math = not in_math
            if active_section is None:
                active_section = _start_section(chapter_title_label or "Introduction", 1, None)
            active_section["lines"].append(line)
            continue

        # Detect sub-headings (## or ###) only outside code fences and math blocks
        if not in_fence and not in_math:
            heading_match = HEADING_RE.match(line)
            if heading_match:
                level = len(heading_match.group(1))
                heading_text = heading_match.group(2).strip()
                if level == 1:
                    # Top-level chapter heading inside chapter file: record as preamble if no active section
                    if active_section is None:
                        active_section = _start_section(heading_text, 1, line)
                    else:
                        active_section["lines"].append(line)
                    continue
                if level in {2, 3}:
                    active_section = _start_section(heading_text, level, line)
                    continue

        if active_section is None:
            if not stripped or PAGE_ANCHOR_RE.fullmatch(stripped):
                continue
            active_section = _start_section(chapter_title_label or "Introduction", 1, None)
        active_section["lines"].append(line)

    topics: list[SplitTopic] = []
    sort_order = topic_order_start
    all_pages: list[int] = []

    # Drop H1-only heading preamble when real sub-topic sections exist in the chapter
    has_non_h1_sections = any(len(sec["heading_path"]) > 1 for sec in sections)

    for sec in sections:
        body = "\n".join(sec["lines"]).strip()
        if not body:
            continue
        non_anchor_lines = [
            ln.strip()
            for ln in sec["lines"]
            if ln.strip() and not PAGE_ANCHOR_RE.fullmatch(ln.strip())
        ]
        if not non_anchor_lines:
            continue
        if (
            has_non_h1_sections
            and len(sec["heading_path"]) == 1
            and len(non_anchor_lines) == 1
            and HEADING_RE.match(non_anchor_lines[0])
            and len(HEADING_RE.match(non_anchor_lines[0]).group(1)) == 1
        ):
            continue

        blocks, signals = extract_blocks_and_signals(body)
        sec_pages = [p for p in sec["pages"] if p is not None]
        # Also scan inline anchors inside body for safety
        for m in PAGE_ANCHOR_RE.finditer(body):
            pnum = int(m.group(1))
            if pnum >= 1:
                sec_pages.append(pnum)
        p_start = min(sec_pages) if sec_pages else None
        p_end = max(sec_pages) if sec_pages else None
        if p_start is not None:
            all_pages.append(p_start)
        if p_end is not None:
            all_pages.append(p_end)

        title_en, title_hi = _assign_bilingual_titles(sec["title"], primary_lang)
        slug = make_unique_slug(sec["title"], "topic", sort_order + 1, used_topic_slugs)
        topics.append(
            SplitTopic(
                slug=slug,
                sort_order=sort_order,
                title_en=title_en,
                title_hi=title_hi,
                heading_path=sec["heading_path"],
                page_start=p_start,
                page_end=p_end,
                language=primary_lang,
                body_markdown=body,
                blocks=blocks,
                has_formulas=signals["has_formulas"],
                has_examples=signals["has_examples"],
                metadata={
                    "formula_count": signals["formula_count"],
                    "diagram_count": signals["diagram_count"],
                },
            )
        )
        sort_order += 1

    ch_start = min(all_pages) if all_pages else None
    ch_end = max(all_pages) if all_pages else None
    return topics, ch_start, ch_end, sort_order


def split_single_markdown_into_chapters(
    markdown: str,
    *,
    primary_lang: str,
    book_title: str = "",
) -> list[SplitChapter]:
    """Split a single Markdown document into chapters (on `# ` headings) and topic chunks."""
    lines = markdown.splitlines()
    in_fence = False
    fence_marker = ""
    in_math = False

    raw_chapters: list[dict[str, Any]] = []
    current_chapter: dict[str, Any] | None = None
    current_page: int | None = None

    for line in lines:
        stripped = line.strip()
        if not in_fence:
            for m in PAGE_ANCHOR_RE.finditer(line):
                pnum = int(m.group(1))
                if pnum >= 1:
                    current_page = pnum

        fence_match = FENCE_RE.match(line)
        if fence_match and not in_math:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif stripped.startswith(fence_marker):
                in_fence = False
                fence_marker = ""
            if current_chapter is None:
                current_chapter = {
                    "title": book_title or "Chapter 1",
                    "lines": [],
                    "initial_page": current_page,
                }
            current_chapter["lines"].append(line)
            continue

        if not in_fence and DISPLAY_MATH_DELIM_RE.match(line):
            in_math = not in_math
            if current_chapter is None:
                current_chapter = {
                    "title": book_title or "Chapter 1",
                    "lines": [],
                    "initial_page": current_page,
                }
            current_chapter["lines"].append(line)
            continue

        if not in_fence and not in_math:
            heading_match = HEADING_RE.match(line)
            if heading_match and len(heading_match.group(1)) == 1:
                heading_text = heading_match.group(2).strip()
                current_chapter = {
                    "title": heading_text,
                    "lines": [line],
                    "initial_page": current_page,
                }
                raw_chapters.append(current_chapter)
                continue

        if current_chapter is None:
            if not stripped or PAGE_ANCHOR_RE.fullmatch(stripped):
                continue
            current_chapter = {
                "title": book_title or "Chapter 1",
                "lines": [],
                "initial_page": current_page,
            }
            raw_chapters.append(current_chapter)
        current_chapter["lines"].append(line)

    if not raw_chapters:
        return []

    used_chapter_slugs: set[str] = set()
    used_topic_slugs: set[str] = set()
    result: list[SplitChapter] = []
    topic_order = 0

    for idx, ch in enumerate(raw_chapters):
        ch_md = "\n".join(ch["lines"]).strip()
        if not ch_md:
            continue
        title_en, title_hi = _assign_bilingual_titles(ch["title"], primary_lang)
        ch_slug = make_unique_slug(ch["title"], "chapter", idx + 1, used_chapter_slugs)
        ch_num = _extract_chapter_number(ch["title"], idx + 1)

        topics, p_start, p_end, topic_order = _split_chapter_markdown_into_topics(
            chapter_title_label=ch["title"],
            markdown=ch_md,
            primary_lang=primary_lang,
            used_topic_slugs=used_topic_slugs,
            topic_order_start=topic_order,
            initial_page=ch["initial_page"],
        )
        result.append(
            SplitChapter(
                chapter_number=ch_num,
                slug=ch_slug,
                title_en=title_en,
                title_hi=title_hi,
                page_start=p_start,
                page_end=p_end,
                sort_order=idx,
                topics=topics,
            )
        )

    return result


def split_explicit_chapters(
    chapter_inputs: list[dict[str, Any]],
    *,
    primary_lang: str,
) -> list[SplitChapter]:
    """Split explicit manifest-defined chapters into SplitChapter + SplitTopic records."""
    used_chapter_slugs: set[str] = set()
    used_topic_slugs: set[str] = set()
    result: list[SplitChapter] = []
    topic_order = 0

    for idx, ch in enumerate(chapter_inputs):
        title_en = ch.get("title_en", "")
        title_hi = ch.get("title_hi", "")
        label = title_en or title_hi or f"Chapter {idx + 1}"
        raw_slug = ch.get("slug") or label
        ch_slug = make_unique_slug(raw_slug, "chapter", idx + 1, used_chapter_slugs)
        ch_num = ch.get("chapter_number") or _extract_chapter_number(label, idx + 1)
        ch_md = ch["markdown"]

        topics, p_start, p_end, topic_order = _split_chapter_markdown_into_topics(
            chapter_title_label=label,
            markdown=ch_md,
            primary_lang=primary_lang,
            used_topic_slugs=used_topic_slugs,
            topic_order_start=topic_order,
        )
        result.append(
            SplitChapter(
                chapter_number=ch_num,
                slug=ch_slug,
                title_en=title_en,
                title_hi=title_hi,
                page_start=p_start,
                page_end=p_end,
                sort_order=idx,
                summary=ch.get("summary", ""),
                metadata=ch.get("metadata", {}),
                topics=topics,
            )
        )

    return result
