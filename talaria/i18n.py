"""Messages the user reads, in their language: TALARIA_LANG (the Talaria page's, else the computer's), then the
locale. French, English, Spanish, German; English for any other, and where a Spanish or German line is missing."""
from __future__ import annotations

import os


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


def tr(fr: str, en: str, es: str = "", de: str = "") -> str:
    return {"fr": fr, "es": es or en, "de": de or en}.get(lang(), en)
