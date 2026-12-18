# Content Import Contract (`v1.0`)

**Feature**: `002-v1-content-ingestion`  
**Supported `source_format` values**: `zip_bundle` | `json_bundle` | `markdown`

Any external document-conversion / OCR tool can target this contract to feed structured study material into `moc-study-db` with zero OCR dependencies inside `moc-study-db`.

---

## 1. `.zip` Content Bundle (`source_format = "zip_bundle"`)

A standard UTF-8 ZIP archive containing:

```text
book-bundle.zip
├── manifest.json           # Required, contract_version: "1.0"
├── chapters/               # Or single book.md referenced by manifest
│   ├── ch01.md
│   └── ch02.md
└── assets/                 # Optional figures, diagrams, and page images
    ├── fig-01-quad.png
    └── page-0001.png
```

### `manifest.json` Schema (`contract_version: "1.0"`)

```json
{
  "contract_version": "1.0",
  "book": {
    "slug": "ncert-class-10-math-en",
    "title": "Mathematics — Class X",
    "subtitle": "Textbook for Class X",
    "authors": ["NCERT"],
    "publisher": "NCERT",
    "edition": "2024",
    "publication_year": 2024,
    "isbn": "81-7450-634-9",
    "primary_lang": "eng",
    "languages": ["eng"],
    "license": "ncert_oer",
    "visibility": "internal_only",
    "taxonomy_codes": ["cbse", "class-10", "mathematics"],
    "metadata": {
      "curriculum": "CBSE",
      "source_tool": "external-doc-converter-v1"
    }
  },
  "markdown_file": null,
  "chapters": [
    {
      "chapter_number": "4",
      "slug": "ch04-quadratic-equations",
      "title_en": "Quadratic Equations",
      "title_hi": "द्विघात समीकरण",
      "markdown_file": "chapters/ch04.md",
      "summary": "Introduction to quadratic equations and solution methods."
    }
  ],
  "pages": [
    {
      "page_number": 73,
      "image_file": "assets/page-0073.png"
    }
  ],
  "assets": [
    {
      "path": "assets/fig-01-quad.png",
      "kind": "cropped_figure",
      "alt_text_en": "Parabola intersecting x-axis",
      "alt_text_hi": "x-अक्ष को काटता परवलय"
    }
  ]
}
```

**Rules**:
- `contract_version` MUST be `"1.0"` (other versions rejected with `422` / failed `ImportJob`).
- Either `chapters` (non-empty list of chapter descriptors with `markdown_file` or inline `markdown`) OR top-level `markdown_file` MUST be provided.
- `book.visibility` defaults to `"internal_only"` if omitted; `"public_open"` with `license == "copyrighted_internal"` is rejected.
- All archive paths MUST be relative, normalized, and contain no `..`, leading `/`, or symlinks.
- Allowed asset MIME types: `image/png`, `image/jpeg`, `image/webp`, `image/svg+xml`, `application/pdf`.

---

## 2. JSON Bundle (`source_format = "json_bundle"`)

Single UTF-8 JSON payload following the same `manifest.json` schema, except:
- Chapters carry inline `"markdown": "..."` (or top-level `"markdown": "..."`).
- Optional `assets[]` entries may include `"data_base64": "..."` + `"filename": "..."` + `"mime_type": "..."` for inline figure ingestion.

---

## 3. Standalone Markdown (`source_format = "markdown"`)

UTF-8 Markdown file with:
- Optional `<!-- pNNNN -->` page anchors (e.g., `<!-- p0073 -->`).
- Standard Markdown headings (`#` for chapter, `##`/`###` for topic chunks), LaTeX math (`$...$`, `$$...$$`), Markdown tables, and Devanagari/English text.
- Book metadata (`slug`, `title`, `primary_lang`, `license`, `visibility`, `taxonomy_codes`) supplied via CLI flags or Studio API request fields.

---

## 4. Page Anchors & Canonical Media Links

- **Page Anchor Format**: `<!-- pNNNN -->` (regex: `<!--\s*p(\d{1,6})\s*-->`, case-insensitive).
- **Figure Link Rewriting**: Relative Markdown image links such as `![Alt text](assets/fig-01-quad.png)` or `![Alt text](../assets/fig-01-quad.png)` are resolved against the bundle root, ingested into `MediaAsset` by SHA-256, and rewritten to:
  `![Alt text](/study-media/assets/cropped_figure/<sha256[:2]>/<sha256>.png)`
- Missing referenced figures do not crash the entire import by default; they increment `ImportJob.warnings_count` and log a warning in `ImportJob.error_log` while preserving the original reference for Studio review.
