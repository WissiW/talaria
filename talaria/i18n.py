"""Command-line and build messages: English, or French when the user's locale is French."""
from __future__ import annotations

import os


def french() -> bool:
    for name in ("TALARIA_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(name, "")
        if value:
            return value.lower().startswith("fr")
    return False


def tr(fr: str, en: str) -> str:
    return fr if french() else en
