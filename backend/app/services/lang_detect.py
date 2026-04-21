"""Script-based source language detection.

Cheap, deterministic, no model call. Good enough for auto-detecting the
source language of short chat messages. Falls back to 'en' for plain Latin.

We classify by Unicode script presence. If a message mixes scripts, we pick
the script that holds the majority of its letter-codepoints.
"""
from __future__ import annotations

import unicodedata
from collections import Counter


# Script tag → canonical ISO-ish lang code we report.
# Keep these coarse — we're guessing the reader's intent, not the exact locale.
SCRIPT_TO_LANG = {
    "HAN": "zh",
    "HIRAGANA": "ja",
    "KATAKANA": "ja",
    "HANGUL": "ko",
    "CYRILLIC": "ru",
    "ARABIC": "ar",
    "HEBREW": "he",
    "DEVANAGARI": "hi",
    "THAI": "th",
    "GREEK": "el",
}


def detect_lang(text: str) -> str:
    """Return a coarse ISO language code for `text`. Defaults to 'en'."""
    if not text or not text.strip():
        return "en"

    counts: Counter[str] = Counter()
    for ch in text:
        if not ch.isalpha():
            continue
        try:
            name = unicodedata.name(ch, "")
        except ValueError:
            continue
        if not name:
            continue
        # name looks like "CJK UNIFIED IDEOGRAPH-…", "HIRAGANA LETTER A", etc.
        first = name.split(" ", 1)[0]
        if first == "CJK":
            counts["HAN"] += 1
            continue
        if first in SCRIPT_TO_LANG:
            counts[first] += 1
            continue
        if first == "LATIN":
            counts["LATIN"] += 1

    if not counts:
        return "en"

    top, _ = counts.most_common(1)[0]
    if top == "LATIN":
        return "en"
    return SCRIPT_TO_LANG.get(top, "en")


# Human-readable labels used in prompts to the translation model.
LANG_LABELS = {
    "en": "English",
    "zh": "Chinese",
    "zh-Hans": "Simplified Chinese",
    "zh-Hant": "Traditional Chinese",
    "ja": "Japanese",
    "ko": "Korean",
    "ru": "Russian",
    "ar": "Arabic",
    "he": "Hebrew",
    "hi": "Hindi",
    "th": "Thai",
    "el": "Greek",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "pt": "Portuguese",
    "it": "Italian",
    "nl": "Dutch",
    "tr": "Turkish",
    "pl": "Polish",
    "vi": "Vietnamese",
    "id": "Indonesian",
}


def lang_label(code_or_label: str) -> str:
    """Resolve a code to a human label; passthrough if already a label."""
    if not code_or_label:
        return "English"
    return LANG_LABELS.get(code_or_label, code_or_label)


# Reverse map from lowercased label → code, e.g. "spanish" → "es".
_LABEL_TO_CODE: dict[str, str] = {v.lower(): k for k, v in LANG_LABELS.items()}


def lang_code(label_or_code: str) -> str:
    """Resolve a human label to a code; passthrough if already a code."""
    if not label_or_code:
        return "en"
    lc = label_or_code.lower()
    if lc in _LABEL_TO_CODE:
        return _LABEL_TO_CODE[lc]
    return label_or_code


def detect_lang_with_hint(text: str, reader_lang: str) -> str:
    """Detect source language, falling back to the sender's reading language
    when the script-based detector only sees Latin characters.

    The script-based detector can't distinguish English from Spanish / French /
    Portuguese / German — they all use the Latin alphabet. When its fallback
    kicks in ("en") but the sender reads in a different language, assume they
    typed in the language they read.
    """
    detected = detect_lang(text)
    if detected == "en":
        reader_code = lang_code(reader_lang)
        if reader_code and reader_code != "en":
            return reader_code
    return detected
