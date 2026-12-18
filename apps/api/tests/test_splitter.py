"""Unit tests for deterministic bilingual Markdown splitter, page anchors, and structural signals."""

from __future__ import annotations

from library.ingestion.splitter import (
    extract_blocks_and_signals,
    extract_page_slices,
    split_single_markdown_into_chapters,
)


def test_splitter_preserves_code_fences_latex_tables_and_handles_duplicate_headings():
    md = """<!-- p0010 -->
# Chapter 1: Algebra

## 1.1 Code and Math Safety
Here is inline math $x^2 + y^2 = r^2$ and a fenced block:

```python
# This is a Python comment, NOT a chapter heading
## Not a topic heading either
```

$$
# Not a heading inside display math
\\int_0^1 x^2 dx = \\frac{1}{3}
$$

| Col A | Col B |
|---|---|
| 1 | 2 |

<!-- p0011 -->
## Exercises
First exercises section.

# Chapter 2: Geometry

<!-- p0020 -->
## Exercises
Second exercises section with duplicate heading name.
"""
    pages = extract_page_slices(md)
    assert set(pages.keys()) == {10, 11, 20}

    chapters = split_single_markdown_into_chapters(md, primary_lang="eng")
    assert len(chapters) == 2
    assert chapters[0].chapter_number == "1"
    assert chapters[0].page_start == 10 and chapters[0].page_end == 11
    assert chapters[1].chapter_number == "2"
    assert chapters[1].page_start == 20 and chapters[1].page_end == 20

    all_topics = [t for ch in chapters for t in ch.topics]
    slugs = [t.slug for t in all_topics]
    assert len(slugs) == len(set(slugs)), "Duplicate headings must get unique slugs"
    assert "exercises" in slugs and "exercises-2" in slugs

    t0 = chapters[0].topics[0]
    assert t0.has_formulas is True
    assert "# This is a Python comment" in t0.body_markdown
    block_types = [b["type"] for b in t0.blocks]
    assert "code" in block_types
    assert "formula" in block_types
    assert "table" in block_types


def test_splitter_handles_hindi_devanagari_and_unanchored_markdown():
    md = """# अध्याय 2: अम्ल, क्षारक एवं लवण

## 2.1 परिचय
उदाहरण 1: $\\text{HCl}$ एक प्रबल अम्ल है।

## अभ्यास
प्रश्न हल कीजिए।
"""
    chapters = split_single_markdown_into_chapters(md, primary_lang="hin")
    assert len(chapters) == 1
    assert chapters[0].chapter_number == "2"
    assert "अध्याय 2" in chapters[0].title_hi
    assert chapters[0].page_start is None and chapters[0].page_end is None
    assert len(chapters[0].topics) == 2
    assert all(t.slug for t in chapters[0].topics)
    assert chapters[0].topics[0].has_formulas is True
    assert chapters[0].topics[0].has_examples is True

    blocks, signals = extract_blocks_and_signals(chapters[0].topics[0].body_markdown)
    assert signals["formula_count"] >= 1
    assert signals["has_examples"] is True
    assert len(blocks) >= 2
