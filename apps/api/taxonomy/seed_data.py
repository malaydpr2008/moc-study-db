"""Baseline bilingual CBSE & RBSE curriculum taxonomy and starter metadata tags."""
from __future__ import annotations

BOARDS = [
    {
        "slug": "cbse",
        "code": "cbse",
        "name_en": "CBSE",
        "name_hi": "सीबीएसई (केंद्रीय माध्यमिक शिक्षा बोर्ड)",
        "sort_order": 1,
    },
    {
        "slug": "rbse",
        "code": "rbse",
        "name_en": "RBSE",
        "name_hi": "आरबीएसई (राजस्थान माध्यमिक शिक्षा बोर्ड)",
        "sort_order": 2,
    },
]

CLASS_LEVELS = [
    {"slug": f"class-{n}", "num": n, "name_en": f"Class {n}", "name_hi": f"कक्षा {n}", "sort_order": n}
    for n in range(6, 13)
]

JUNIOR_SUBJECTS = [
    {"slug": "mathematics", "short": "math", "name_en": "Mathematics", "name_hi": "गणित", "sort_order": 1},
    {"slug": "science", "short": "sci", "name_en": "Science", "name_hi": "विज्ञान", "sort_order": 2},
    {"slug": "social-science", "short": "sst", "name_en": "Social Science", "name_hi": "सामाजिक विज्ञान", "sort_order": 3},
    {"slug": "english", "short": "eng", "name_en": "English", "name_hi": "अंग्रेज़ी", "sort_order": 4},
    {"slug": "hindi", "short": "hin", "name_en": "Hindi", "name_hi": "हिंदी", "sort_order": 5},
    {"slug": "sanskrit", "short": "san", "name_en": "Sanskrit", "name_hi": "संस्कृत", "sort_order": 6},
]

SENIOR_SUBJECTS = [
    {"slug": "mathematics", "short": "math", "name_en": "Mathematics", "name_hi": "गणित", "sort_order": 1},
    {"slug": "physics", "short": "phy", "name_en": "Physics", "name_hi": "भौतिक विज्ञान", "sort_order": 2},
    {"slug": "chemistry", "short": "chem", "name_en": "Chemistry", "name_hi": "रसायन विज्ञान", "sort_order": 3},
    {"slug": "biology", "short": "bio", "name_en": "Biology", "name_hi": "जीव विज्ञान", "sort_order": 4},
    {"slug": "english", "short": "eng", "name_en": "English", "name_hi": "अंग्रेज़ी", "sort_order": 5},
    {"slug": "hindi", "short": "hin", "name_en": "Hindi", "name_hi": "हिंदी", "sort_order": 6},
]

STARTER_TAGS = [
    {"slug": "ncert", "name_en": "NCERT", "name_hi": "एनसीईआरटी", "category": "exam_focus"},
    {"slug": "board-exam", "name_en": "Board Exam", "name_hi": "बोर्ड परीक्षा", "category": "exam_focus"},
    {"slug": "pyq", "name_en": "Previous Year Questions", "name_hi": "पिछले वर्षों के प्रश्न", "category": "exam_focus"},
    {"slug": "formula-sheet", "name_en": "Formula Sheet", "name_hi": "सूत्र पत्रक", "category": "format"},
    {"slug": "numericals", "name_en": "Numericals", "name_hi": "संख्यात्मक प्रश्न", "category": "format"},
    {"slug": "beginner", "name_en": "Beginner", "name_hi": "प्रारंभिक स्तर", "category": "difficulty"},
]
