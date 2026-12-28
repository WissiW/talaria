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
                        ("littleWords", safety.LITTLE_WORDS), ("deleteKeys", safety.DELETE_KEYS), ("textKeys", safety.TEXT_KEYS),
                        ("orderWords", safety.ORDER_WORDS), ("pricedWords", safety.PRICED_WORDS), ("binNames", safety.BIN_NAMES), ("sendWords", safety.SEND_WORDS), ("publishWords", safety.PUBLISH_WORDS)):
        form = set(safety.FORM_WORDS) if name in ("amountWords", "answerWords") else set()   # added in the code there
        assert here[name] == set(words) - form, name
    # The questions are the ones the brain asks on Windows and Linux.
    table = rows()
    for key, french in (("ask_allow", "%@ J'autorise ?"), ("ask_allow_in", "« %@ » : j'autorise ?"), ("ask_delete", "Je supprime « %@ » ?"), ("ask_pay", "Je paie « %@ » ?"), ("ask_pay_any", "Je lance le paiement ?"), ("ask_click", "Je clique sur « %@ » ?"),
                        ("ask_keys", "Je supprime ce qui est sélectionné ?"), ("no_yes", "Je n'ai pas eu ton accord, alors je ne l'ai pas fait. Tu veux toujours que je le fasse ?"),
                        ("moved", "Quelque chose a changé entre-temps, alors je n'ai rien fait. Je recommence ?")):
        said = {code: re.sub(r"\{\w+\}", "%@", text) for code, text in brain.SPOKEN[key].items()}
        assert (said["fr"], said["en"], said["es"], said["de"]) == (french, *table[french]), key


def test_what_is_shown_of_a_gesture_is_said_the_same_on_the_mac():
    from talaria.brain import SPOKEN
    table = rows()
    for key, french in (("ask_send_keys", "J'appuie sur %@ pour envoyer ?"), ("ask_delete_keys", "J'appuie sur %@ pour supprimer ?"),
                        ("ask_return", "Ça peut cliquer sur « %@ » : j'appuie sur Entrée ?"), ("open_site", "J'ouvre %@"), ("ask_site", "J'ouvre « %@ » ?"),
                        ("run", "Dans le terminal : %@"), ("ask_run", "Je lance « %@ » ?"), ("ask_type", "Je tape « %@ » et j'appuie sur Entrée ?"), ("not_shown", SPOKEN["not_shown"]["fr"]),
                        ("unsaid_command", SPOKEN["unsaid_command"]["fr"]),
                        ("unsaid_paste", SPOKEN["unsaid_paste"]["fr"]), ("unsent", SPOKEN["unsent"]["fr"]), ("add_person", "J'ajoute %@"), ("window_gone", "Je ne retrouve plus la fenêtre dont tu parlais."),
                        ("ask_agent", "Je confie ça à ton agent ?"),
                        ("ask_paste_selected", "Je colle dans le terminal ce qui est sélectionné ?"), ("ask_run_any", "Je lance ce qui est écrit à l'écran ?")):
        said = {code: re.sub(r"\{\w+\}", "%@", text) for code, text in SPOKEN[key].items()}
        assert said["fr"] == french, key
        if key != "open_site":   # the capsule's own words for an address, there before
            assert (said["en"], said["es"], said["de"]) == table[french], key
    for where, french in ((SPOKEN["in_terminal"], "Je colle dans le terminal ce qui a été copié ?"), (dict.fromkeys(("fr", "en", "es", "de"), ""), "Je colle ce qui a été copié ?")):
        said = [SPOKEN["ask_paste"][code].format(place=where[code]) for code in ("fr", "en", "es", "de")]
        assert said == [french, *table[french]]


def test_the_opening_sound_is_not_played_at_the_press():
    """It says that Talaria listens: a word said before that would be lost."""
    session = (SOURCES / "SessionController.swift").read_text(encoding="utf-8")
    start = session.split("func start(resume:", 1)[1].split("\n    }\n", 1)[0]
    assert "pill.show()" in start and "Chime" not in start


def test_what_leaves_is_never_in_the_trace():
    """trace.log goes with bug reports. The countdown's sentence holds the message itself; the step's own words do not."""
    session = (SOURCES / "SessionController.swift").read_text(encoding="utf-8")
    assert [line.strip() for line in session.splitlines() if "Trace.log(" in line and re.search(r"\\\((?:what|written|wrote\.\w+|words\.text)\)", line)] == []
    # Nor what Talaria answers, offers or plans, which can quote it.
    assert [line.strip() for line in session.splitlines() if "Trace.log(" in line and re.search(r"\\\((?:kept \?\? text|text|said|why|items\.joined.*|\$?\w+\.title)\)", line)] == []


def test_what_is_said_aloud_is_never_in_the_trace():
    """A dictated message is said aloud: its length, like a typed one. The words stay in the history, on this Mac."""
    said = [f"{path.name}: {line.strip()}" for path in sorted(SOURCES.glob("*.swift")) for line in path.read_text(encoding="utf-8").splitlines()
            if "Trace.log(" in line and re.search(r"\\\((?:words|heard|spoken|utterance)\)", line)]
    assert said == []
