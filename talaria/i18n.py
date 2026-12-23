"""Messages the user reads, in their language: TALARIA_LANG (the Talaria page's, else the computer's), then the
locale. French, English, Spanish, German; English for any other, and where a Spanish or German line is missing."""
from __future__ import annotations

import os
import re


def french() -> bool:
    for name in ("TALARIA_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(name, "")
        if value:
            return value.lower().startswith("fr")
    return False


def lang() -> str:
    for name in ("TALARIA_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(name, "")
        if value:
            code = value[:2].lower()
            return code if code in ("fr", "en", "es", "de") else "en"
    return "en"


def short(text: str, limit: int) -> str:
    """On one line, and at most that long: cut after a whole word, with « … », never inside a number (« 4 250 € »)."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    head = text[:limit - 1]
    head = head if text[limit - 1] == " " else head.rsplit(" ", 1)[0]
    return (re.sub(r"\s[^\s\w]*\d[\d\s.,]*$", "", head) or head).rstrip() + "…"


def tr(fr: str, en: str, es: str = "", de: str = "") -> str:
    return {"fr": fr, "es": es or en, "de": de or en}.get(lang(), en)
