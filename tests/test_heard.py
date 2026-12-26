"""A name that no app has: the dictation wrote what it heard. The table is AppFinder.heard's too."""
import json
from pathlib import Path

import pytest

from talaria import gestures

TABLE = json.loads(Path(__file__).with_name("heard_cases.json").read_text(encoding="utf-8"))
APPS = {name: name for name in TABLE["apps"]}


@pytest.mark.parametrize("case", TABLE["cases"], ids=lambda case: f"{case['verb']} {case.get('app', '…')}")
def test_what_was_heard_opens_the_app_it_can_only_be_and_a_doubt_is_a_question(case):
    for does in ("open", "ask", "nothing"):
        for said in case.get(does, []):
            wanted = None if does == "nothing" else (case["app"], does == "open")
            assert gestures.heard(said, APPS, f"{case['verb']} {said}") == wanted, said


def test_the_end_of_the_verb_may_have_taken_the_beginning_of_the_name():
    """« Ouvrir Hermès » is « ouvrir Metz »; « ouvre Metz » is not."""
    assert gestures.heard("Metz", APPS, "Tu peux ouvrir Metz ?") == ("Hermes", False)
    assert gestures.heard("Metz", APPS, "Ouvre Metz") is None and gestures.heard("Metz", APPS) is None


def test_two_names_of_one_app_are_no_doubt_and_two_apps_are():
    said = "obsidienne"
    assert gestures.heard(said, {"Obsidian": "md.obsidian", "Obsidian Beta": "md.obsidian", "Obsidiane": "md.obsidian"})[1]
    assert not gestures.heard(said, {"Obsidian": "md.obsidian", "Obsidiana": "other"})[1]


def test_an_app_is_never_taken_for_another():
    """All of them installed but the one they name."""
    for name in APPS:
        found = gestures.heard(name, {app: app for app in APPS if app != name}, f"ouvre {name}")
        assert not (found and found[1]), (name, found)
    assert gestures.heard("Word", APPS, "ouvre Word") is None   # nor Passwords


@pytest.mark.parametrize("said", ["", "?", "a", "le", "日本", "x" * 400])
def test_what_is_no_name_is_none(said):
    assert gestures.heard(said, APPS, f"ouvre {said}") is None and gestures.heard(said or "Notes", {}) is None
