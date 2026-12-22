"""The Mac app's own words: French is the key, and a key with no row would be read in French by everyone."""
import re
from pathlib import Path

SOURCES = Path(__file__).resolve().parent.parent / "talaria/app/Sources/TalariaLive"
TEXT = r'"((?:[^"\\]|\\.)*)"'


def rows():
    table = (SOURCES / "Language.swift").read_text(encoding="utf-8").split("private let words", 1)[1]
    return {m[1]: m.groups()[1:] for m in re.finditer(rf"^\s*{TEXT}\s*:\s*\(\s*{TEXT}\s*,\s*{TEXT}\s*,\s*{TEXT}\s*\)", table, re.M)}


def used():
    for path in sorted(SOURCES.glob("*.swift")):
        if path.name in ("Language.swift", "SelfTest.swift"):
            continue
        for call in re.finditer(rf"\bL\((?:{TEXT}|[^()\"]*\? {TEXT} : {TEXT})", path.read_text(encoding="utf-8")):
            yield from ((path.name, text) for text in call.groups() if text)


def shown_by_name():
    """The sentences that reach L() through a name: what the capsule says of an action, what a countdown announces."""
    activity = (SOURCES / "Activity.swift").read_text(encoding="utf-8")
    for pair in re.finditer(rf"\bon\({TEXT}, {TEXT}\)", activity):
        yield from (("Activity.swift", text) for text in pair.groups())
    for line in (SOURCES / "SafetyGuard.swift").read_text(encoding="utf-8").splitlines():
        if "declared" in line or re.match(r'\s*case ".*return "', line):
            yield from (("SafetyGuard.swift", text) for text in re.findall(TEXT, line) if "%@" in text)


def test_every_sentence_of_the_mac_app_is_in_the_four_languages():
    known = rows()
    assert len(known) > 100 and len(list(used())) > 100
    assert sorted({f"{name}: {text}" for name, text in [*used(), *shown_by_name()] if text not in known}) == []


def test_a_translation_keeps_the_blanks_of_its_sentence():
    assert [french for french, others in rows().items() if any(o.count("%@") != french.count("%@") or not o for o in others)] == []
