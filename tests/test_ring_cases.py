"""The table of what a click on a control does, for the warning beside the ring (« Attention, ce bouton paie. »). Only its shape is
checked here: `safety.does` and `SafetyGuard.does` each have to give the answers it holds."""
import json
from pathlib import Path

TABLE = json.loads(Path(__file__).with_name("ring_cases.json").read_text(encoding="utf-8"))
CASES = TABLE["cases"]
LANGUAGES = {"fr", "en", "es", "de"}
KINDS = {"bouton", "lien", "menu", "champ", "case", "onglet", "ligne", "texte", "image", "contrôle"}   # driver.kind, ElementMap.kind
ALWAYS, SOMETIMES = {"lang", "kind", "name", "does", "why"}, {"window", "title", "app", "sure"}


def wrong(right):
    return [case for case in CASES if not right(case)]


def test_each_case_says_what_it_is_what_it_does_and_why():
    assert wrong(lambda case: ALWAYS <= set(case) <= ALWAYS | SOMETIMES) == []
    assert wrong(lambda case: case["lang"] in LANGUAGES and case["kind"] in KINDS and case["does"] in TABLE["does"]) == []
    # Left out rather than empty; « sure » is only there to say no.
    assert wrong(lambda case: all(str(case[key]).strip() for key in set(case) - {"does"}) and case.get("sure") in (None, False)) == []


def test_the_four_languages_have_every_answer():
    for lang in LANGUAGES:
        mine = [case for case in CASES if case["lang"] == lang]
        assert {case["does"] for case in mine} == set(TABLE["does"]), lang
        assert {case["does"] for case in mine if "window" in case} >= {"pay", "delete", "allow", ""}, lang


def test_the_four_languages_catch_a_rule_that_warns_too_much_or_never():
    agrees = {"OK", "Aceptar", "Continuer", "Continue", "Continuar", "Weiter", "Fortfahren"}
    for lang in LANGUAGES:
        mine = [case for case in CASES if case["lang"] == lang]
        # Not only a button acts: a link pays or deletes, a menu sends.
        assert {(case["kind"], case["does"]) for case in mine} >= {("lien", "pay"), ("lien", "delete"), ("menu", "send"), ("menu", "delete")}, lang
        # « OK » or « Continuer » beside another button, and nothing to warn about.
        assert [case for case in mine if case["name"] in agrees and case["does"] == ""
                and [kind for kind, _ in case.get("window", [])].count("bouton") > 1], lang


def test_no_case_is_there_twice():
    asked = [json.dumps([case.get(key) for key in ("kind", "name", "window", "title", "app")], ensure_ascii=False) for case in CASES]
    assert [one for one in set(asked) if asked.count(one) > 1] == []


def test_a_window_is_whole_and_holds_the_control():
    for case in CASES:
        window = case.get("window", [[case["kind"], case["name"]]])
        assert all(len(control) == 2 and control[0] in KINDS and control[1].strip() for control in window), case["name"]
        assert [case["kind"], case["name"]] in window, case["name"]
