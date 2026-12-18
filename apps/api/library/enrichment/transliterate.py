"""Deterministic Devanagari-to-Romanized-Hinglish transliterator for search_aliases."""

from __future__ import annotations

import re
import unicodedata

# Independent vowels
_VOWELS: dict[str, str] = {
    "अ": "a",
    "आ": "aa",
    "इ": "i",
    "ई": "ee",
    "उ": "u",
    "ऊ": "oo",
    "ऋ": "ri",
    "ए": "e",
    "ऐ": "ai",
    "ओ": "o",
    "औ": "au",
    "ऑ": "o",
    "ॲ": "a",
}

# Dependent vowel signs (matras)
_MATRAS: dict[str, str] = {
    "ा": "a",
    "ि": "i",
    "ी": "i",
    "ु": "u",
    "ू": "u",
    "ृ": "ri",
    "े": "e",
    "ै": "ai",
    "ो": "o",
    "ौ": "au",
    "ॉ": "o",
    "ॅ": "a",
}

# Consonants (base sound without inherent schwa 'a')
_CONSONANTS: dict[str, str] = {
    "क": "k",
    "ख": "kh",
    "ग": "g",
    "घ": "gh",
    "ङ": "ng",
    "च": "ch",
    "छ": "chh",
    "ज": "j",
    "झ": "jh",
    "ञ": "ny",
    "ट": "t",
    "ठ": "th",
    "ड": "d",
    "ढ": "dh",
    "ण": "n",
    "त": "t",
    "थ": "th",
    "द": "d",
    "ध": "dh",
    "न": "n",
    "प": "p",
    "फ": "ph",
    "ब": "b",
    "भ": "bh",
    "म": "m",
    "य": "y",
    "र": "r",
    "ल": "l",
    "व": "v",
    "श": "sh",
    "ष": "sh",
    "स": "s",
    "ह": "h",
    "ळ": "l",
    "क़": "q",
    "ख़": "kh",
    "ग़": "gh",
    "ज़": "z",
    "ड़": "r",
    "ढ़": "rh",
    "फ़": "f",
}

_NUKTA_MAP: dict[str, str] = {
    "क": "q",
    "ख": "kh",
    "ग": "gh",
    "ज": "z",
    "ड": "r",
    "ढ": "rh",
    "फ": "f",
}

_DEVANAGARI_DIGITS: dict[str, str] = {
    "०": "0",
    "१": "1",
    "२": "2",
    "३": "3",
    "४": "4",
    "५": "5",
    "६": "6",
    "७": "7",
    "८": "8",
    "९": "9",
}

_HALANT = "्"
_NUKTA = "़"
_ANUSVARA = "ं"
_CHANDRABINDU = "ँ"
_VISARGA = "ः"

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATEX_BLOCK_RE = re.compile(r"\$\$[\s\S]*?\$\$|\$[^$\n]+\$")
_LATEX_CMD_RE = re.compile(r"\\[a-zA-Z]+")
_NON_WORD_RE = re.compile(r"[^\w\s\u0900-\u097F]+", re.UNICODE)


def contains_devanagari(text: str) -> bool:
    return bool(_DEVANAGARI_RE.search(text or ""))


def _clean_for_transliteration(text: str) -> str:
    cleaned = unicodedata.normalize("NFC", text or "")
    cleaned = _LATEX_BLOCK_RE.sub(" ", cleaned)
    cleaned = _LATEX_CMD_RE.sub(" ", cleaned)
    cleaned = _NON_WORD_RE.sub(" ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _transliterate_word(word: str) -> str:
    """Convert a single Devanagari word to clean lowercase Romanized Hinglish."""
    out: list[str] = []
    n = len(word)
    i = 0

    while i < n:
        ch = word[i]

        if ch in _DEVANAGARI_DIGITS:
            out.append(_DEVANAGARI_DIGITS[ch])
            i += 1
            continue

        if ch in _VOWELS:
            out.append(_VOWELS[ch])
            i += 1
            continue

        if ch in _CONSONANTS:
            base = _CONSONANTS[ch]
            # Handle nukta immediately after consonant
            if i + 1 < n and word[i + 1] == _NUKTA:
                base = _NUKTA_MAP.get(ch, base)
                i += 1

            nxt = word[i + 1] if i + 1 < n else ""
            if nxt == _HALANT:
                out.append(base)
                i += 2
                continue
            if nxt in _MATRAS:
                out.append(base + _MATRAS[nxt])
                i += 2
                continue

            # Schwa deletion at word end (except very short single-consonant words)
            is_word_end = i + 1 == n
            if is_word_end and len(out) > 0:
                out.append(base)
            else:
                out.append(base + "a")
            i += 1
            continue

        if ch in (_ANUSVARA, _CHANDRABINDU):
            nxt = word[i + 1] if i + 1 < n else ""
            # Labial consonants prefer 'm' (e.g., samikaran / sambandh)
            out.append("m" if nxt in {"प", "फ", "ब", "भ", "म"} else "n")
            i += 1
            continue

        if ch == _VISARGA:
            out.append("h")
            i += 1
            continue

        if ch in _MATRAS:
            out.append(_MATRAS[ch])
            i += 1
            continue

        if ch.isascii() and ch.isalnum():
            out.append(ch.lower())
        i += 1

    return "".join(out)


def transliterate_devanagari(text: str) -> str:
    """Transliterate a Devanagari (or mixed) phrase into clean lowercase Hinglish."""
    cleaned = _clean_for_transliteration(text)
    if not cleaned:
        return ""
    words = []
    for token in cleaned.split():
        if contains_devanagari(token):
            roman = _transliterate_word(token)
            if roman:
                words.append(roman)
        else:
            low = token.lower()
            if low:
                words.append(low)
    return " ".join(words).strip()


def generate_hinglish_aliases(phrases: list[str], *, max_aliases: int = 24) -> list[str]:
    """Generate deduplicated Romanized Hinglish phonetic aliases for Devanagari phrases.

    Produces both canonical transliteration (e.g., ``dvighat samikaran``) and common
    Indian phonetic spelling variants (e.g., ``dwighat samikaran``, ``ee``/``i``, ``oo``/``u``).
    """
    seen: set[str] = set()
    aliases: list[str] = []

    def _add(candidate: str) -> None:
        cand = re.sub(r"\s+", " ", candidate.strip().lower())
        if len(cand) < 2 or cand in seen:
            return
        seen.add(cand)
        aliases.append(cand)

    for phrase in phrases:
        if not phrase or not contains_devanagari(phrase):
            continue
        primary = transliterate_devanagari(phrase)
        if not primary:
            continue
        _add(primary)

        # Common Indian phonetic variants (v <-> w in consonant clusters like dv/dw, sv/sw)
        if "v" in primary:
            _add(re.sub(r"\b([dkst])v", r"\1w", primary))
            _add(primary.replace("v", "w"))
        if "aa" in primary:
            _add(primary.replace("aa", "a"))
        if "ee" in primary:
            _add(primary.replace("ee", "i"))
        if "oo" in primary:
            _add(primary.replace("oo", "u"))
        if "paravartan" in primary:
            _add(primary.replace("paravartan", "pravartan"))
        if "vigyan" in primary or "vijnan" in primary:
            _add(primary.replace("vijnan", "vigyan"))

        if len(aliases) >= max_aliases:
            break

    return aliases[:max_aliases]
