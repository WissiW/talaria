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


def test_a_sentence_is_translated_once():
    """The same key twice stops the app at its first word; the compiler says nothing."""
    table = (SOURCES / "Language.swift").read_text(encoding="utf-8").split("private let words", 1)[1]
    keys = re.findall(rf"^\s*{TEXT}\s*:\s*\(", table, re.M)
    assert set(keys) >= set(rows()) and len(keys) > 100
    assert [key for key in set(keys) if keys.count(key) > 1] == []


def test_a_translation_keeps_the_blanks_of_its_sentence():
    assert [french for french, others in rows().items() if any(o.count("%@") != french.count("%@") or not o for o in others)] == []


def test_the_mac_asks_a_yes_on_the_very_same_words():
    from talaria import brain, safety
    swift = (SOURCES / "Consent.swift").read_text(encoding="utf-8")
    here = {name: set(re.findall(TEXT, body)) for name, body in re.findall(r"let (\w+)(?:: Set<String>)? = \[(.*?)\]", swift, re.S)}
    for name, words in (("formWords", safety.FORM_WORDS), ("payWords", safety.PAY_WORDS), ("deleteWords", safety.DELETE_WORDS), ("placeWords", safety.PLACE_WORDS),
                        ("amountWords", safety.AMOUNT_WORDS), ("totalWords", safety.TOTAL_WORDS), ("answerWords", safety.ANSWER_WORDS), ("noWords", safety.NO_WORDS),
                        ("littleWords", safety.LITTLE_WORDS), ("deleteKeys", safety.DELETE_KEYS), ("textKeys", safety.TEXT_KEYS)):
        form = set(safety.FORM_WORDS) if name in ("amountWords", "answerWords") else set()   # added in the code there
        assert here[name] == set(words) - form, name
    # The questions are the ones the brain asks on Windows and Linux.
    table = rows()
    for key, french in (("ask_delete", "Je supprime « %@ » ?"), ("ask_pay", "Je paie « %@ » ?"), ("ask_pay_any", "Je lance le paiement ?"), ("ask_click", "Je clique sur « %@ » ?"),
                        ("ask_keys", "Je supprime ce qui est sélectionné ?"), ("no_yes", "Je n'ai pas eu ton accord, alors je ne l'ai pas fait. Tu veux toujours que je le fasse ?"),
                        ("moved", "Quelque chose a changé entre-temps, alors je n'ai rien fait. Je recommence ?")):
        said = {code: re.sub(r"\{\w+\}", "%@", text) for code, text in brain.SPOKEN[key].items()}
        assert (said["fr"], said["en"], said["es"], said["de"]) == (french, *table[french]), key


def test_what_leaves_is_never_in_the_trace():
    """trace.log goes with bug reports. The countdown's sentence holds the message itself; the step's own words do not."""
    session = (SOURCES / "SessionController.swift").read_text(encoding="utf-8")
    assert [line.strip() for line in session.splitlines() if "Trace.log(" in line and re.search(r"\\\((?:what|written|wrote\.\w+|words\.text)\)", line)] == []
