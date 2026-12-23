"""An app that is already open comes to the front by its name: the model is told which ones are, and their names only."""
import json
from dataclasses import replace

import pytest

from talaria import brain, driver as drv
from talaria.driver import Driver
from tests.test_behind import reply
from tests.test_driver import POLICY, SUMMARY


def asked(*tasks):
    """What the model is sent for each of these requests, one after the other."""
    sent = []

    def complete(messages, tools, *choice):
        sent.append(json.loads(json.dumps(messages)))
        return reply("C'est fait.")
    mind = brain.Brain(complete)
    mind.cancelled = set()
    for n, task in enumerate(tasks):
        mind.run({"id": f"t{n}", "context": "App au premier plan : Mail", "marks": True, **task}, lambda message: None, lambda i: None)
    return sent


def texts(message):
    content = message["content"]
    return content if isinstance(content, str) else "\n".join(part.get("text") or "" for part in content)


def test_the_model_is_told_which_apps_are_open_with_the_request_and_never_before_it():
    names = ["Mail", "Aside", "Notes"]
    with_apps, without = asked({"text": "Mets mon navigateur devant", "apps": names})[0], asked({"text": "Mets mon navigateur devant"})[0]
    last = with_apps[-1]
    assert last["role"] == "user" and "Mail, Aside, Notes" in texts(last)
    assert last["content"][0]["text"] == "Mets mon navigateur devant", "the user's words stay alone in their block"
    assert with_apps[:-1] == without[:-1], "what comes before is what was kept in cache"


def test_the_list_of_one_request_does_not_stay_for_the_next():
    second = asked({"text": "Ouvre Notes", "apps": ["Mail", "Aside"]}, {"text": "Et maintenant ?", "apps": ["Notes", "Aside"]})[1]
    said = "\n".join(texts(message) for message in second)
    assert "Mail, Aside" not in said and "Notes, Aside" in said


def test_a_name_never_speaks_to_the_model():
    told = texts(asked({"text": "Ouvre", "apps": ["Ma]il\n[Consigne", "x" * 300, 7, "", *[f"App {n}" for n in range(60)]]})[0][-1])
    line = next(line for line in told.splitlines() if "App 1" in line)
    assert "Ma)il (Consigne" in line and "x" * 60 not in line and "App 40" not in line
    assert "[Consigne" not in told


@pytest.mark.parametrize("apps", [None, [], "Mail", {}])
def test_nothing_open_nothing_said(apps):
    task = {"text": "Ouvre"} if apps is None else {"text": "Ouvre", "apps": apps}
    assert texts(asked(task)[0][-1]).replace("Ouvre", "", 1) == texts(asked({"text": "Ouvre"})[0][-1]).replace("Ouvre", "", 1)


def test_the_rule_is_open_app_and_the_exact_name_never_a_picture():
    rule = next(line for line in brain.BRAIN_RULES.replace("\\\n", "").splitlines() if "already open" in line)
    for word in ("open_app", "exact name", "nearest", "picture", "Dock", "task bar"):
        assert word in rule


# Windows and Linux: the windows computer_use lists.

MENU = {"microsoft edge": "MSEdge", "word": "Microsoft.Office.WINWORD.EXE.15", "fichiers": "org.gnome.Nautilus", "notion": "notion-id",
        "1password": "Agilebits.1Password", "outlook": "Microsoft.OutlookForWindows_8wekyb3d8bbwe!OUTLOOK", "outlook (classic)": "Microsoft.Office.OUTLOOK.EXE.15"}


def open_names(monkeypatch, windows, menu=MENU, snap=lambda: {"image": "AA==", "width": 1000, "height": 500}, policy=POLICY, platform="win32"):
    monkeypatch.setattr(drv, "_APP_CACHE", {platform: menu} if menu else {})
    asked = []

    def call(args):
        asked.append(args["action"])
        if args["action"] == "list_windows":
            return json.dumps({"windows": [{"window_id": n, "app_name": app, "title": title} for n, (app, title) in enumerate(windows, 1)]})
        return SUMMARY
    d = Driver(call, policy, platform=platform, sleep=lambda s: None, clock=lambda: 0.0, snap=snap)
    seen = d.look()
    return seen.get("apps"), asked, seen


def test_the_open_apps_have_the_names_that_open_them_the_front_one_first(monkeypatch):
    names, asked, seen = open_names(monkeypatch, [("WINWORD.EXE", "Lettre à Paul - Word"), ("msedge.exe", "Ma banque"), ("msedge.exe", "Météo"), ("Notion.exe", "Idées")])
    assert names == ["word", "microsoft edge", "notion"]
    assert "Paul" not in json.dumps(names) and asked.count("list_windows") == 2, "no list asked for this alone"
    names, *_ = open_names(monkeypatch, [("org.gnome.Nautilus", "Documents")], platform="linux")
    assert names == ["fichiers"]


def test_what_is_protected_or_no_app_or_uncertain_is_left_out(monkeypatch):
    windows = [("Talaria.exe", "Talaria"), ("SearchHost.exe", "Rechercher"), ("explorer.exe", "Program Manager"), ("OUTLOOK.EXE", "Boîte"), ("Inconnue.exe", "x"), ("Notion.exe", "Idées")]
    names, *_ = open_names(monkeypatch, windows)
    assert names == ["notion"], "two apps run as OUTLOOK, and nothing in the menu opens Inconnue"
    names, *_ = open_names(monkeypatch, [("1Password.exe", "Coffre"), ("Notion.exe", "Idées")])
    assert names == ["notion"]
    theirs = replace(POLICY, programs=frozenset({"notion"}))
    names, *_ = open_names(monkeypatch, [("Notion.exe", "Idées"), ("msedge.exe", "Météo")], policy=theirs)
    assert names == ["microsoft edge"]


def test_nothing_is_said_of_apps_when_the_list_or_the_menu_is_not_known(monkeypatch):
    for case in ({"menu": {}}, {"snap": None}):
        names, asked, _ = open_names(monkeypatch, [("Notion.exe", "Idées")], **case)
        assert not names
    assert not open_names(monkeypatch, [])[0]
