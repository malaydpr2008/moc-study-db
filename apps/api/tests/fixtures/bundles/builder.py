"""Programmatic builders for Slice 002 English & Hindi (Devanagari) textbook bundles."""

from __future__ import annotations

import io
import json
import struct
import zipfile
import zlib
from pathlib import Path


def make_tiny_png(
    width: int = 8, height: int = 8, rgb: tuple[int, int, int] = (30, 120, 210)
) -> bytes:
    """Create a valid minimal PNG image in pure Python (zero Pillow/OCR deps)."""

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    raw_rows = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw_rows))
        + _chunk(b"IEND", b"")
    )


SHARED_DIAGRAM_PNG = make_tiny_png(16, 12, (20, 90, 180))
EN_UNIQUE_PNG = make_tiny_png(24, 16, (200, 60, 40))
HI_UNIQUE_PNG = make_tiny_png(20, 14, (40, 160, 80))


def build_zip_bytes(files: dict[str, bytes | str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            data = content.encode("utf-8") if isinstance(content, str) else content
            zf.writestr(name, data)
    return buf.getvalue()


def build_english_quadratic_bundle_bytes(
    *,
    slug: str = "ncert-class-10-math-en",
    extra_text: str = "",
) -> bytes:
    ch04_md = f"""<!-- p0073 -->
# Chapter 4: Quadratic Equations

## 4.1 Introduction
A quadratic equation in the variable $x$ is of the form $ax^2 + bx + c = 0$, where $a \\neq 0$.

| Coefficient | Meaning | Constraint |
|---|---|---|
| $a$ | Leading coefficient | $a \\neq 0$ |
| $b$ | Linear coefficient | $b \\in \\mathbb{{R}}$ |
| $c$ | Constant term | $c \\in \\mathbb{{R}}$ |

![Parabola graph](../assets/fig-parabola.png)

<!-- p0074 -->
## 4.2 Quadratic Formula
The roots of $ax^2 + bx + c = 0$ are given by:

$$
x = \\frac{{-b \\pm \\sqrt{{b^2 - 4ac}}}}{{2a}}
$$

**Worked Example 1:** Solve $x^2 - 5x + 6 = 0$.
Here $a = 1, b = -5, c = 6$, so $x = 2$ or $x = 3$.

![Shared coordinate grid](../assets/fig-shared-grid.png)
{extra_text}
"""
    ch05_md = """<!-- p0095 -->
# Chapter 5: Arithmetic Progressions

## 5.1 General Term
The $n$-th term of an AP is $a_n = a + (n - 1)d$.

## Exercises
Find the 10th term of the AP $2, 7, 12, \\dots$.
"""
    manifest = {
        "contract_version": "1.0",
        "book": {
            "slug": slug,
            "title": "Mathematics — Class X",
            "subtitle": "NCERT Textbook for Class X",
            "authors": ["NCERT"],
            "publisher": "NCERT",
            "edition": "2024",
            "publication_year": 2024,
            "primary_lang": "eng",
            "languages": ["eng"],
            "license": "ncert_oer",
            "visibility": "internal_only",
            "taxonomy_codes": ["cbse", "class-10", "mathematics"],
            "metadata": {"source_tool": "external-converter-v1"},
        },
        "chapters": [
            {
                "chapter_number": "4",
                "slug": "ch04-quadratic-equations",
                "title_en": "Quadratic Equations",
                "title_hi": "द्विघात समीकरण",
                "markdown_file": "chapters/ch04.md",
                "summary": "Quadratic equations, discriminant, and quadratic formula.",
            },
            {
                "chapter_number": "5",
                "slug": "ch05-arithmetic-progressions",
                "title_en": "Arithmetic Progressions",
                "title_hi": "समांतर श्रेढ़ियाँ",
                "markdown_file": "chapters/ch05.md",
            },
        ],
        "pages": [
            {"page_number": 73, "image_file": "assets/fig-parabola.png"},
        ],
        "assets": [
            {
                "path": "assets/fig-parabola.png",
                "kind": "cropped_figure",
                "alt_text_en": "Parabola graph",
            },
            {
                "path": "assets/fig-shared-grid.png",
                "kind": "diagram",
                "alt_text_en": "Shared coordinate grid",
            },
        ],
    }
    return build_zip_bytes(
        {
            "manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2),
            "chapters/ch04.md": ch04_md,
            "chapters/ch05.md": ch05_md,
            "assets/fig-parabola.png": EN_UNIQUE_PNG,
            "assets/fig-shared-grid.png": SHARED_DIAGRAM_PNG,
        }
    )


def build_hindi_vigyan_bundle_bytes(*, slug: str = "ncert-class-10-vigyan-hi") -> bytes:
    full_md = """<!-- p0001 -->
# अध्याय 1: रासायनिक अभिक्रियाएँ एवं समीकरण

## 1.1 रासायनिक समीकरण
मैग्नीशियम रिबन का वायु में दहन होने पर मैग्नीशियम ऑक्साइड बनता है:

$$
2\\text{Mg} + \\text{O}_2 \\rightarrow 2\\text{MgO}
$$

| अभिकारक | उत्पाद | अवस्था |
|---|---|---|
| $\\text{Mg}$ | $\\text{MgO}$ | ठोस |

![अभिक्रिया चित्र](assets/fig-reaction-hi.png)

<!-- p0002 -->
## 1.2 उदाहरण एवं अभ्यास
उदाहरण 1: संतुलित रासायनिक समीकरण लिखिए।

![साझा ग्रिड](assets/fig-shared-grid.png)

<!-- p0018 -->
# अध्याय 2: अम्ल, क्षारक एवं लवण

## 2.1 अम्ल और क्षारक के गुणधर्म
अम्ल स्वाद में खट्टे होते हैं तथा नीले लिटमस को लाल कर देते हैं।

## अभ्यास
निम्नलिखित अभिक्रियाओं को संतुलित कीजिए।
"""
    manifest = {
        "contract_version": "1.0",
        "book": {
            "slug": slug,
            "title": "विज्ञान — कक्षा 10",
            "authors": ["NCERT"],
            "publisher": "NCERT",
            "publication_year": 2024,
            "primary_lang": "hin",
            "languages": ["hin"],
            "license": "ncert_oer",
            "visibility": "internal_only",
            "taxonomy_codes": ["cbse", "class-10", "science"],
        },
        "markdown_file": "book.md",
        "assets": [
            {
                "path": "assets/fig-reaction-hi.png",
                "kind": "cropped_figure",
                "alt_text_hi": "रासायनिक अभिक्रिया चित्र",
            },
            {
                "path": "assets/fig-shared-grid.png",
                "kind": "diagram",
                "alt_text_hi": "साझा ग्रिड",
            },
        ],
    }
    return build_zip_bytes(
        {
            "manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2),
            "book.md": full_md,
            "assets/fig-reaction-hi.png": HI_UNIQUE_PNG,
            "assets/fig-shared-grid.png": SHARED_DIAGRAM_PNG,
        }
    )


def write_fixture_bundles(target_dir: Path) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "en_quadratic_bundle.zip").write_bytes(build_english_quadratic_bundle_bytes())
    (target_dir / "hi_vigyan_bundle.zip").write_bytes(build_hindi_vigyan_bundle_bytes())


if __name__ == "__main__":
    write_fixture_bundles(Path(__file__).resolve().parent)
