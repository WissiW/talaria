"""Windows and Linux: the brain acts through Hermes's computer_use, with the same words and rails as on the Mac."""
import base64
import io
import json
import re
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from talaria import brain as b
from talaria.driver import (Control, Driver, Screen, best_name, extent_for, fold, keys_for, linux_apps, open_app, parse_capture,
                            windows_apps)
from talaria.safety import Policy

SUMMARY = """capture mode=ax 1000x500 app=Thunderbird window='Inbox'
3 interactable element(s):
  #1 AXButton 'Écrire' @ (10, 10, 80, 30)
  #2 AXTextField 'Rechercher' @ (300, 10, 300, 30)
  #3 push button 'Envoyer' @ (900, 450, 80, 40)
"""

POLICY = Policy.from_settings(lambda key, default: default)


class Hands:
    """A stand-in for computer_use: answers captures with SUMMARY and records every action."""

    def __init__(self, summary=SUMMARY):
        self.summary, self.calls = summary, []
        self.windows = [{"window_id": 1, "app_name": "Thunderbird", "title": "Inbox"}]

    def opens(self, name, **_):
        """An app that opens a window of its own in front, as `launch`."""
        self.windows = [{"window_id": len(self.windows) + 1, "app_name": "Thunderbird", "title": name}, *self.windows]
        return {"ok": True, "opened": name, "name": name}

    def __call__(self, args):
        if args["action"] == "list_windows":
            return json.dumps({"windows": self.windows})
        self.calls.append(args)
        if args["action"] == "capture":
            return self.summary
        return json.dumps({"ok": True, "action": args["action"]})


def driver(hands=None, **kw):
    clock = {"t": 0.0}

    def sleep(s):
        clock["t"] += s
    kw.setdefault("show", lambda message: message.get("ask") and d.yes(message["ask"]))   # whatever is asked, they agree
    kw.setdefault("launch", lambda name, **k: {"ok": True, "opened": name})
    d = Driver(hands or Hands(), POLICY, sleep=sleep, clock=lambda: clock["t"], platform="linux", browser=lambda u: None, **kw)
    d.look()
    return d


def test_the_capture_becomes_the_same_list_of_controls_as_on_the_mac():
    screen = parse_capture(SUMMARY)
    assert screen.app == "Thunderbird" and len(screen.controls) == 3
    lines = screen.listing().splitlines()
    assert lines[0].startswith("[Contrôles de la fenêtre")
    assert lines[1] == "1 bouton «Écrire» 50,50" and lines[2] == "2 champ «Rechercher» 450,50"
    assert lines[3] == "3 bouton «Envoyer» 940,940"


def test_the_json_capture_too():
    payload = json.dumps({"mode": "ax", "width": 100, "height": 100, "app": "Files",
                          "elements": [{"index": 4, "role": "button", "label": "Ouvrir", "bounds": [0, 0, 10, 10]}]})
    screen = parse_capture(payload)
    assert screen.app == "Files" and screen.controls[4].label == "Ouvrir" and screen.labels_at([5, 5]) == ["Ouvrir"]


def test_positions_follow_the_whole_screen_when_the_companion_sends_it():
    screen = parse_capture(SUMMARY)
    screen.extent = extent_for(screen, {"width": 2000, "height": 1000, "scale": 1})
    assert screen.listing().splitlines()[1] == "1 bouton «Écrire» 25,25"
    assert screen.to_native(500, 500) == [1000, 500]
    # Linux X11 with 150 % scaling: elements in physical pixels reach past the logical width
    wide = parse_capture("capture mode=ax 10x10\n  #1 AXButton 'X' @ (2800, 0, 50, 50)\n")
    assert extent_for(wide, {"width": 1920, "height": 1080, "scale": 1.5}, platform="linux") == (2880.0, 1620.0)
    # Windows 150 % scaling with a narrow or empty front window must still use physical pixels
    narrow = parse_capture("capture mode=ax 10x10\n  #1 Button 'Ok' @ (200, 100, 80, 40)\n")
    assert extent_for(narrow, {"width": 1664, "height": 1110, "scale": 1.5}, platform="win32") == (2496.0, 1665.0)
    assert extent_for(Screen(), {"width": 1664, "height": 1110, "scale": 1.5}, platform="win32") == (2496.0, 1665.0)
    # Driver._look() forwards self.platform so narrow Windows windows stay physical on any host OS
    hands_win = Hands("capture mode=ax 10x10\n  #1 Button 'Ok' @ (200, 100, 80, 40)\n")
    d_win = Driver(hands_win, Policy(), platform="win32", sleep=lambda _: None, approvals="off",
                   snap=lambda: {"image": "AA==", "mime": "image/jpeg", "width": 1664, "height": 1110, "scale": 1.5})
    d_win.look()
    assert d_win.screen.extent == (2496.0, 1665.0)
    d_win._look(with_image=False)
    assert d_win.screen.extent == (2496.0, 1665.0)
    # macOS Retina stays in logical points even if a control extends past width * 1.05
    assert extent_for(wide, {"width": 1920, "height": 1080, "scale": 2.0}, platform="darwin") == (1920.0, 1080.0)


def test_a_click_by_element_checks_the_label_and_follows_the_name():
    hands = Hands()
    d = driver(hands)
    out = d.run([{"call_id": "c", "name": "click", "args": {"element": 1, "label": "Rechercher"}}], lambda: False)
    assert out[0]["result"]["ok"] and hands.calls[-1] == {"action": "click", "element": 2}


SWIFT = Path(__file__).parents[1] / "talaria" / "app" / "Sources" / "TalariaLive"


def table(name):
    """A table of names written in the Mac app's self-test: the three systems answer the same."""
    text = (SWIFT / "SelfTest.swift").read_text(encoding="utf-8").split(f"private static let {name}:", 1)[1]
    rows = re.findall(r"^        \((.+)\),$", text.split("\n    ]\n", 1)[0], re.M)
    return [json.loads(f"[{row}]") for row in rows]


def among(*labels):
    return Screen(controls={n: Control(n, "button", label, (0, 40 * n, 80, 20)) for n, label in enumerate(labels, 1)})


@pytest.mark.parametrize("wanted, shown, expected", table("names"))
def test_a_name_never_takes_its_opposite(wanted, shown, expected):
    hit = among(*shown).find(wanted)
    assert (hit.label if hit else "") == expected


@pytest.mark.parametrize("wanted, shown, expected", table("numbered"))
def test_a_number_and_a_name_that_disagree(wanted, shown, expected):
    d = driver(Hands("capture mode=ax 100x200 app=X\n" + "".join(
        f"  #{n} AXButton {label!r} @ (0, {40 * n}, 80, 20)\n" for n, label in enumerate(shown, 1))))
    out = d.run([{"call_id": "c", "name": "click", "args": {"element": 1, "label": wanted}}], lambda: False)[0]["result"]
    assert out.get("clicked", "") == expected


@pytest.mark.parametrize("wanted, there, opposite", table("opposites"))
def test_a_number_or_a_place_given_with_the_opposite_name_is_not_clicked(wanted, there, opposite):
    for args in ({"element": 1, "label": wanted}, {"x": 100, "y": 200, "label": wanted}):
        hands = Hands(f"capture mode=ax 100x100 app=X\n  #1 AXButton {there!r} @ (0, 10, 80, 20)\n")
        out = driver(hands).run([{"call_id": "c", "name": "click", "args": args}], lambda: False)[0]["result"]
        assert out["ok"] is not opposite
        assert any(c["action"] == "click" for c in hands.calls) is not opposite
        assert not opposite or "is not on the screen" in out["error"]   # the brain gets a new list and picture, as for any name not found


def test_the_words_that_say_no_are_the_same_on_the_mac():
    import talaria.driver as module
    for words in (module._NOT_RE, module._UNDO_RE, module._STATE_RE):
        assert f'"{words.pattern}"' in (SWIFT / "Snapper.swift").read_text(encoding="utf-8")


def test_a_number_on_the_opposite_is_refused_at_once():
    hands = Hands("capture mode=ax 100x100 app=X\n  #1 AXButton 'Ne pas enregistrer' @ (0, 10, 80, 20)\n")
    d = driver(hands)
    seen, started = len(hands.calls), d.clock()
    out = d.run([{"call_id": "c", "name": "click", "args": {"element": 1, "label": "Enregistrer"}}], lambda: False)[0]["result"]
    assert "is not on the screen" in out["error"] and d.clock() == started and len(hands.calls) == seen


def test_an_app_is_never_its_opposite_either():
    apps = {fold(n): n for n in ("Désinstaller Zoom", "Uninstall Zoom", "Zoom", "Microsoft Word", "Google Chrome", "LibreOffice",
                                 "WhatsApp", "Systemeinstellungen")}
    assert best_name(apps, "install Zoom") is None and best_name(apps, "installer Zoom") is None
    assert best_name({"notes": "Notes"}, "notes pas safari") is None
    for said, name in (("Word", "Microsoft Word"), ("Chrome", "Google Chrome"), ("Office", "LibreOffice"), ("what's app", "WhatsApp"),
                       ("Einstellungen", "Systemeinstellungen"), ("zoom", "Zoom")):
        assert best_name(apps, said) == name


def test_a_control_named_only_is_waited_for():
    hands = Hands(summary="capture mode=ax 100x100 app=X\n")
    d = driver(hands)
    hands.summary = SUMMARY
    out = d.run([{"call_id": "c", "name": "click", "args": {"label": "Écrire"}}], lambda: False)
    assert out[0]["result"]["clicked"] == "Écrire" and hands.calls[-1] == {"action": "click", "element": 1}


def test_a_point_without_name_is_clicked_at_its_place():
    hands = Hands()
    d = driver(hands)
    d.run([{"call_id": "c", "name": "click", "args": {"label": "", "x": 500, "y": 500}}], lambda: False)
    assert hands.calls[-1] == {"action": "click", "coordinate": [500, 250]}


def test_a_send_waits_for_a_yes_whatever_hermes_approvals_are():
    shown = []
    hands = Hands()
    d = driver(hands, show=shown.append)
    d.run([{"call_id": "c", "name": "click", "args": {"element": 3, "label": "Envoyer"}}], lambda: False)
    assert shown[0]["type"] == "countdown" and shown[0]["ask"] and not [c for c in hands.calls if c["action"] == "click"]
    shown.clear()
    hands = Hands()
    d = driver(hands, show=shown.append, approvals="off")
    d.run([{"call_id": "c", "name": "click", "args": {"element": 3, "label": "Envoyer"}}], lambda: False)
    assert [m for m in shown if m["type"] == "countdown"][0]["ask"] and not [c for c in hands.calls if c["action"] == "click"]


def test_cancelled_during_the_countdown_nothing_is_clicked():
    hands = Hands()
    d = driver(hands)
    before = len(hands.calls)
    out = d.run([{"call_id": "c", "name": "click", "args": {"element": 3, "label": "Envoyer", "intent": "send"}},
                 {"call_id": "d", "name": "type_text", "args": {"text": "x"}}], lambda: True)
    assert out[0]["result"].get("skipped") and len(hands.calls) == before


def test_cancelled_while_it_types_the_send_is_not_even_announced():
    shown, gone = [], []

    class Typing(Hands):
        def __call__(self, args):
            if args["action"] == "type":
                gone.append(True)   # Esc, in the middle of the words
            return super().__call__(args)

    hands = Typing()
    d = driver(hands, show=shown.append)
    out = d.run([{"call_id": "c", "name": "type_text", "args": {"text": "Bonjour", "submit": True, "intent": "send"}}], lambda: bool(gone))
    assert out[0]["result"]["cancelled"] and hands.calls[-1]["action"] == "type"
    assert not [m for m in shown if m["type"] == "countdown"]


def test_the_three_refusals_hold():
    d = driver()
    out = d.run([{"call_id": "a", "name": "open_app", "args": {"name": "1Password"}}], lambda: False)
    assert out[0]["result"]["refused"]
    out = d.run([{"call_id": "b", "name": "type_text", "args": {"text": "4111 1111 1111 1111"}}], lambda: False)
    assert out[0]["result"]["refused"]
    out = d.run([{"call_id": "c", "name": "open_url", "args": {"url": "https://www.impots.gouv.fr"}}], lambda: False)
    assert out[0]["result"]["refused"]


def test_a_table_is_pasted_at_once_and_still_guarded(monkeypatch):
    import talaria.driver as module
    copied = []
    monkeypatch.setattr(module, "_copy", lambda text: copied.append(text) or True)
    hands = Hands()
    d = driver(hands)
    out = d.run([{"call_id": "a", "name": "type_text", "args": {"text": "Modèle\tVentes\nA\t1", "paste": True}}], lambda: False)
    assert out[0]["result"]["ok"] and copied == ["Modèle\tVentes\nA\t1"]
    assert hands.calls[-1].get("action") == "key" and "v" in hands.calls[-1].get("keys", "")
    out = d.run([{"call_id": "b", "name": "type_text", "args": {"text": "4111 1111 1111 1111", "paste": True}}], lambda: False)
    assert out[0]["result"]["refused"] and len(copied) == 1   # the rails hold for a paste too


def test_a_failed_step_stops_the_rest():
    hands = Hands()
    d = driver(hands)
    out = d.run([{"call_id": "a", "name": "click", "args": {"label": "Introuvable"}},
                 {"call_id": "b", "name": "type_text", "args": {"text": "x"}}], lambda: False)
    assert out[0]["result"]["ok"] is False and out[1]["result"]["skipped"]


def test_mac_shortcuts_become_ctrl():
    assert keys_for("cmd+s", "linux") == "ctrl+s" and keys_for("cmd+s", "darwin") == "cmd+s"
    assert keys_for("Enter", "win32") == "return"
    assert keys_for("shift+ArrowDown", "linux") == "shift+down"


def test_drawings_go_to_the_companion():
    shown = []
    d = driver(show=shown.append)
    d.run([{"call_id": "a", "name": "point", "args": {"element": 1, "label": "ici"}}], lambda: False)
    assert shown[-1]["type"] == "overlay" and round(shown[-1]["args"]["x"]) == 50
    assert [round(shown[-1]["args"][side]) for side in "yxwh"] == [50, 50, 80, 60]   # the whole control: x, y are its centre
    d.run([{"call_id": "b", "name": "point", "args": {"x": 500, "y": 400, "label": "ici"}}], lambda: False)
    assert shown[-1]["args"] == {"x": 500, "y": 400, "label": "ici"}
    d.screen.controls[1].box = None   # a control whose place is not known
    d.run([{"call_id": "c", "name": "point", "args": {"element": 1, "x": 500, "y": 400, "label": "ici"}}], lambda: False)
    assert shown[-1]["args"] == {"element": 1, "x": 500, "y": 400, "label": "ici"}


def test_what_is_pointed_at_is_what_its_number_meant_when_the_brain_saw_it():
    shown, hands = [], Hands("capture mode=ax 1000x500 app=Thunderbird\n  #1 AXButton 'Options' @ (10, 10, 80, 30)\n  #2 AXButton 'Exporter' @ (200, 10, 80, 30)\n")
    d = driver(hands, show=shown.append)
    hands.summary = "capture mode=ax 1000x500 app=Thunderbird\n  #1 AXButton 'Retour' @ (10, 10, 80, 30)\n  #2 AXButton 'Supprimer' @ (400, 10, 80, 30)\n  #3 AXButton 'Exporter' @ (200, 40, 80, 30)\n"
    wait, point = {"call_id": "a", "name": "wait", "args": {"seconds": 1}}, {"call_id": "b", "name": "point", "args": {"element": 2, "label": "ici"}}
    assert d.run([wait, point], lambda: False)[-1]["result"]["ok"]
    assert [round(shown[-1]["args"][side]) for side in "xy"] == [240, 110] and d.screen.controls[2].label == "Supprimer"
    hands.summary = hands.summary.replace("'Exporter'", "'Importer'")   # gone: nothing is framed in its place
    shown.clear()
    assert not d.run([wait, point], lambda: False)[-1]["result"]["ok"]
    assert not d.run([{**point, "args": {"element": 9}}], lambda: False)[-1]["result"]["ok"] and not [m for m in shown if m["type"] == "overlay"]


class Seen(Hands):
    """Hermes's own way: with no name, the first window of the list; with one, the first of that app."""

    def __init__(self, *windows):
        super().__init__()
        self.windows = [{"window_id": n, "app_name": app, "title": title, **more} for n, (app, title, more) in enumerate(windows, 1)]
        self.names = {}

    def __call__(self, args):
        if args["action"] == "capture":
            app = args.get("app") or self.windows[0]["app_name"]
            self.summary = f"capture mode=ax 1000x500 app={app}\n" + "".join(f"  #{n} AXButton '{name}' @ (10, {40 * n}, 80, 30)\n" for n, name in enumerate(self.names.get(app, ()), 1))
        return super().__call__(args)


def test_what_is_read_is_the_window_in_front_or_nothing():
    ours = [("Talaria.exe", "Talaria overlay", {"z_index": 9}), ("Talaria.exe", "Talaria", {"z_index": 8})]
    hands = Seen(*ours, ("winword.exe", "Cours", {"z_index": 5}), ("mailer.exe", "Inbox", {"z_index": 4}))
    d = driver(hands)
    hands.names = {"Talaria.exe": ["Fermer"], "winword.exe": ["Exporter"], "mailer.exe": ["Salaires"]}
    assert [c["name"] for c in d.there().places().values()] == ["Exporter"]   # ours are always on top
    hands.names["winword.exe"] = []
    assert not d.there().places() and d.screen.controls is not None   # it says nothing: never the window behind it
    hands.windows = [{**w, "z_index": 0} for w in hands.windows[2:]]   # X11, and nobody knows which one has the keyboard
    hands.names["winword.exe"] = ["Exporter"]
    assert not d.there().places()


def test_what_only_reads_the_window_in_front_leaves_the_hands_as_they_were():
    hands = Hands()
    d = driver(hands)
    d.target, d.wrote, d._ax_fresh_target = "Calculatrice", ("Thunderbird", "Inbox", "Je pars demain", "Message"), "Calculatrice"
    kept = d.screen, d.shown, d.target, d.wrote, d.typed, d.seen
    hands.calls.clear()
    seen = d.there()
    assert hands.calls == [{"action": "capture", "mode": "ax"}] and len(seen.controls) == 3 and seen is not d.screen
    assert all(now is before for now, before in zip((d.screen, d.shown, d.target, d.wrote, d.typed, d.seen), kept))
    assert d._ax_fresh_target is None   # the numbers of that list are not the ones computer_use knows any more

    def fails(args):
        raise RuntimeError("no")
    d.raw_call = fails
    with pytest.raises(RuntimeError):
        d.there()
    assert d.target == "Calculatrice"


def test_opening_an_app_sets_where_to_look():
    hands = Hands()
    d = driver(hands, launch=lambda name, **k: {"ok": True, "opened": "org.gnome.Calculator", "name": name})
    d.run([{"call_id": "a", "name": "open_app", "args": {"name": "Calculatrice"}}], lambda: False)
    d.look()
    assert hands.calls[-1] == {"action": "capture", "mode": "ax", "app": "Calculatrice"}


def test_linux_apps_are_found_by_any_of_their_names(tmp_path):
    (tmp_path / "org.gnome.Calculator.desktop").write_text(
        "[Desktop Entry]\nName=Calculator\nName[fr]=Calculatrice\nExec=gnome-calculator\n")
    (tmp_path / "hidden.desktop").write_text("[Desktop Entry]\nName=Hidden\nNoDisplay=true\n")
    (tmp_path / "wechat.desktop").write_text("[Desktop Entry]\nName=微信\n", encoding="utf-8")
    names = linux_apps([tmp_path])
    assert "" not in names   # a name with no Latin letter is found by none: « . » is not that app
    assert best_name(names, "calculatrice") == "org.gnome.Calculator" and best_name(names, "Hidden") is None
    assert best_name({"aside": "aside.desktop"}, "A-Side") == "aside.desktop"
    started = []
    out = open_app("Calculatrice", platform="linux", run=lambda argv, **k: started.append(argv), sleep=lambda s: None,
                   apps=lambda: names, which=lambda name: "/usr/bin/" + name)
    assert out["ok"] and started[0][-1] == "org.gnome.Calculator"


def test_windows_apps_come_from_the_start_menu():
    reply = NS(stdout=json.dumps([{"Name": "Bloc-notes", "AppID": "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App"}, {"Name": "微信", "AppID": "WeChat"}]))
    names = windows_apps(run=lambda *a, **k: reply)
    assert "" not in names
    started = []
    out = open_app("bloc notes", platform="win32", run=lambda argv, **k: started.append(argv), sleep=lambda s: None,
                   apps=lambda: names)
    assert out["ok"] and started[0] == ["explorer.exe", "shell:AppsFolder\\Microsoft.WindowsNotepad_8wekyb3d8bbwe!App"]


def test_the_rules_speak_of_the_computer_off_the_mac():
    text = b.instructions(platform="linux")
    assert "the computer" in text and "user's Mac" not in text
    assert "user's Mac" in b.instructions(platform="darwin")


def test_drive_mode_end_to_end():
    """The companion sends a request; the brain looks, acts here and answers, telling each step on the way."""
    hands = Hands()
    d = Driver(hands, POLICY, sleep=lambda s: None, platform="linux", browser=lambda u: None,
               launch=lambda name, **k: {"ok": True, "opened": name, "name": name})
    replies = iter([NS(content="", tool_calls=[NS(id="c1", function=NS(name="open_app", arguments='{"name": "Notes"}'))]),
                    NS(content="Notes est ouvert.", tool_calls=[])])
    seen = []

    def complete(messages, tools):
        seen.append(messages)
        return next(replies)
    stdin = io.StringIO(json.dumps({"type": "task", "id": "t1", "text": "Ouvre Notes"}) + "\n")
    stdout = io.StringIO()
    b.serve(lambda key, default: default, stdin=stdin, stdout=stdout, complete=complete, drive=True, driver=d)
    out = [json.loads(line) for line in stdout.getvalue().splitlines()]
    kinds = [m["type"] for m in out]
    assert kinds[0] == "ready" and out[0].get("drive") is True
    assert {"type": "action", "id": "t1"}.items() <= next(m for m in out if m["type"] == "action").items()
    assert next(m for m in out if m["type"] == "result")["ok"] is True
    assert out[-1] == {"type": "done", "id": "t1", "text": "Notes est ouvert."}
    first = seen[0][-1]["content"]
    assert any("Thunderbird" not in str(p) and "Contrôles" in str(p.get("text", "")) for p in first)


def test_each_step_is_told_as_it_ends_and_a_step_that_never_ran_is_not():
    """A Hermes errand can be stopped at any moment: what the app was told by then must be what was really done."""
    stdout = io.StringIO()
    told_before = []

    def launch(name, **k):
        told_before.append([json.loads(line)["ok"] for line in stdout.getvalue().splitlines() if '"result"' in line])
        return {"ok": name != "Mail", "error": "not found"}
    d = Driver(Hands(), POLICY, sleep=lambda s: None, platform="linux", browser=lambda u: None, launch=launch)
    plan = [NS(id=f"c{i}", function=NS(name="open_app", arguments=json.dumps({"name": name})))
            for i, name in enumerate(("Notes", "Mail", "Agenda"))]
    replies = iter([NS(content="", tool_calls=plan), NS(content="Mail manque.", tool_calls=[])])
    stdin = io.StringIO(json.dumps({"type": "task", "id": "t1", "text": "Ouvre tout"}) + "\n")
    b.serve(lambda key, default: default, stdin=stdin, stdout=stdout, complete=lambda m, t: next(replies), drive=True, driver=d)
    assert told_before == [[], [True]]
    results = [m for m in map(json.loads, stdout.getvalue().splitlines()) if m["type"] == "result"]
    assert [(m["call_id"], m["ok"], m.get("skipped", False)) for m in results] == [("c0", True, False), ("c1", False, False), ("c2", False, True)]


def test_the_companion_is_told_which_action_starts_and_which_never_ran():
    def call(i, name, args):
        return NS(id=f"c{i}", function=NS(name=name, arguments=json.dumps(args)))
    d = driver(launch=lambda name, **k: {"ok": name == "Mail", "opened": name})
    replies = iter([NS(content="", tool_calls=[call(1, "open_app", {"name": "Mail"}), call(2, "open_app", {"name": "Billets"}),
                                               call(3, "type_text", {"text": "x"})]),
                    NS(content="Billets ne s'ouvre pas.", tool_calls=[])])
    stdout = io.StringIO()
    b.serve(lambda key, default: default, stdin=io.StringIO(json.dumps({"type": "task", "id": "t1", "text": "Note le billet"}) + "\n"),
            stdout=stdout, complete=lambda m, t: next(replies), drive=True, driver=d)
    out = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert [m for m in out if m["type"] == "stage"] == [{"type": "stage", "id": "t1", "call_id": c, "state": "start"} for c in ("c1", "c2")]
    results = [(m["call_id"], m["ok"], m.get("skipped", False)) for m in out if m["type"] == "result"]
    assert results == [("c1", True, False), ("c2", False, False), ("c3", False, True)]


def test_a_drawn_cursor_glides_to_each_click():
    shown = []
    d = driver(show=shown.append)
    d.run([{"call_id": "a", "name": "click", "args": {"element": 1, "label": "Écrire"}}], lambda: False)
    cursor = [m for m in shown if m.get("name") == "cursor"]
    assert cursor and cursor[0]["args"]["x"] == 50 and cursor[0]["args"]["y"] == 50
    assert shown[-1]["name"] == "cursor_click"


def test_glide_preserves_warning_and_aborts_click_type_and_drag_mid_glide():
    from talaria import driver as drv

    shown = []
    sleeps = []
    hands = Hands()
    d = driver(hands, show=shown.append)
    d.sleep = sleeps.append

    # 1. Full GLIDE visual warning is preserved across GLIDE_SLICES when not cancelled
    expected_slices = getattr(drv, "GLIDE_SLICES", 7)
    out = d.run([{"call_id": "c1", "name": "click", "args": {"element": 1}}], lambda: False)
    assert out[0]["result"]["ok"]
    assert round(sum(sleeps), 6) == drv.GLIDE and len(sleeps) == expected_slices

    # 2. Pre-cancelled direct step raises Stopped before drawing any cursor overlay or sleeping
    shown.clear(); sleeps.clear()
    with pytest.raises(drv.Stopped):
        d.step("click", {"element": 1}, lambda: True)
    assert shown == [] and sleeps == []

    # 3. Cancelling on slice 2 stops click early without cursor_click or dispatching click
    shown.clear(); sleeps.clear()
    clicks_before = sum(1 for c in hands.calls if c.get("action") == "click")
    stop_flag = [False]

    def sleep_and_cancel(s):
        sleeps.append(s)
        if len(sleeps) >= 2:
            stop_flag[0] = True

    d.sleep = sleep_and_cancel
    out2 = d.run([{"call_id": "c2", "name": "click", "args": {"element": 1}}], lambda: stop_flag[0])
    assert out2[0]["result"].get("cancelled") is True
    assert len(sleeps) == 2 and sum(1 for c in hands.calls if c.get("action") == "click") == clicks_before
    assert not any(m.get("name") == "cursor_click" for m in shown)

    # 4. Cancelling mid-glide on targeted type_text aborts without clicking or typing
    shown.clear(); sleeps.clear(); stop_flag[0] = False
    types_before = sum(1 for c in hands.calls if c.get("action") == "type")
    out_t = d.run([{"call_id": "t1", "name": "type_text", "args": {"element": 2, "text": "secret"}}],
                  lambda: stop_flag[0])
    assert out_t[0]["result"].get("cancelled") is True
    assert len(sleeps) == 2 and sum(1 for c in hands.calls if c.get("action") == "click") == clicks_before
    assert sum(1 for c in hands.calls if c.get("action") == "type") == types_before

    # 5. Cancelling mid-glide on drag aborts before destination cursor overlay or dispatching drag
    shown.clear(); sleeps.clear(); stop_flag[0] = False
    drags_before = sum(1 for c in hands.calls if c.get("action") == "drag")
    out3 = d.run([{"call_id": "d1", "name": "drag", "args": {"x": 100, "y": 100, "to_x": 400, "to_y": 400}}],
                 lambda: stop_flag[0])
    assert out3[0]["result"].get("cancelled") is True
    assert len(sleeps) == 2 and sum(1 for c in hands.calls if c.get("action") == "drag") == drags_before
    assert [m["args"]["x"] for m in shown if m.get("name") == "cursor"] == [100]


def test_drive_mode_skips_the_last_look_when_the_closing_sentence_is_ready():
    hands = Hands()
    d = Driver(hands, POLICY, sleep=lambda s: None, platform="linux", browser=lambda u: None, launch=hands.opens)
    replies = iter([NS(content="", tool_calls=[NS(id="c1", function=NS(name="open_app", arguments='{"name": "Notes"}')),
                                               NS(id="c2", function=NS(name="finish", arguments='{"text": "Notes est ouvert."}'))])])
    stdin = io.StringIO(json.dumps({"type": "task", "id": "t1", "text": "Ouvre Notes"}) + "\n")
    stdout = io.StringIO()
    b.serve(lambda key, default: default, stdin=stdin, stdout=stdout, complete=lambda m, t: next(replies), drive=True, driver=d)
    out = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert out[-1] == {"type": "done", "id": "t1", "text": "Notes est ouvert."}
    captures = [c for c in hands.calls if c["action"] == "capture"]
    assert len(captures) == 2   # the first look, and the open_app watching its window: none after


def test_the_running_brain_keeps_a_choice_itself():
    saved = {}
    stdout = io.StringIO()
    import time as clock
    stdin_lines = [json.dumps({"type": "choose", "ref": 7, "effort": "medium"})]

    class Slow(io.StringIO):   # the reply comes from a thread: keep the input open a moment
        def __iter__(self):
            for line in stdin_lines:
                yield line + "\n"
            clock.sleep(0.3)
    b.serve(lambda key, default: default, stdin=Slow(), stdout=stdout, complete=lambda m, t: None,
            save=lambda key, value: saved.__setitem__(key, value))
    out = [json.loads(line) for line in stdout.getvalue().splitlines()]
    chosen = next(m for m in out if m["type"] == "chosen")
    assert chosen["ref"] == 7 and chosen["ok"] is True and saved == {"brain_effort": "medium"}


def test_a_click_can_hold_keys_and_cmd_becomes_ctrl():
    hands = Hands()
    d = driver(hands)
    d.run([{"call_id": "c", "name": "click", "args": {"element": 2, "label": "Rechercher", "modifiers": "cmd+shift"}}],
          lambda: False)
    assert hands.calls[-1] == {"action": "click", "element": 2, "modifiers": ["ctrl", "shift"]}


def test_a_plain_click_holds_nothing():
    hands = Hands()
    driver(hands).run([{"call_id": "c", "name": "click", "args": {"element": 2, "label": "Rechercher"}}], lambda: False)
    assert "modifiers" not in hands.calls[-1]


def test_the_click_tool_offers_held_keys():
    from talaria import live
    click = next(d for d in live.function_declarations() if d["name"] == "click")
    assert "modifiers" in click["parameters"]["properties"]


class Loading(Hands):
    """The window's controls change after two captures, then hold."""

    def __init__(self):
        super().__init__()
        self.captures = 0

    def __call__(self, args):
        if args["action"] == "capture":
            self.captures += 1
            return SUMMARY if self.captures < 3 else SUMMARY.replace("Écrire", "Nouveau message")
        return super().__call__(args)


def test_a_wait_ends_once_the_window_has_changed_and_settled():
    d = driver(Loading())
    out = d.run([{"call_id": "w", "name": "wait", "args": {"seconds": 5}}], lambda: False)
    assert out[0]["result"]["ok"] and out[0]["result"]["waited"] < 1.5


def test_a_wait_on_a_window_that_never_changes_lasts_its_time():
    d = driver(Hands())
    out = d.run([{"call_id": "w", "name": "wait", "args": {"seconds": 2}}], lambda: False)
    assert out[0]["result"]["waited"] >= 2


def test_an_update_restarts_the_open_app(tmp_path, monkeypatch):
    from talaria import commands
    calls = []
    state = {"open": True}

    def run(argv):
        calls.append(argv[0])
        if argv[0] == "/usr/bin/pgrep":
            return 0 if state["open"] else 1
        if argv[0] == "/usr/bin/osascript":
            state["open"] = False
        return 0
    monkeypatch.setattr(commands.sys, "platform", "darwin")
    assert commands.build_app(str(tmp_path), open_after=False, runner=run, out=lambda s: None, pause=lambda s: None) == 0
    assert "/usr/bin/osascript" in calls and calls[-1] == "/usr/bin/open"


def test_an_update_waits_for_the_old_app_and_opens_the_new_one_again_when_macos_refuses(tmp_path, monkeypatch):
    # 21/12: the old app took more than 10 s to close, `open` failed (-600) and Talaria stayed closed.
    from talaria import commands
    calls, lines = [], []

    def run(argv):
        calls.append(argv[0])
        if argv[0] == "/usr/bin/pgrep":
            return 0 if calls.count("/usr/bin/pgrep") <= 25 else 1  # still closing after 12 s
        if argv[0] == "/usr/bin/open":
            return 1 if calls.count("/usr/bin/open") == 1 else 0  # refused once
        return 0
    monkeypatch.setenv("TALARIA_LANG", "en")
    monkeypatch.setattr(commands.sys, "platform", "darwin")
    commands.build_app(str(tmp_path), open_after=False, runner=run, out=lines.append, pause=lambda s: None)
    assert calls.count("/usr/bin/pgrep") == 26 and calls.count("/usr/bin/open") == 2
    assert lines[-1] == "Talaria Live restarted on the new version."


def test_the_same_app_restarted_is_not_called_a_new_version(tmp_path, monkeypatch):
    from talaria import commands
    lines, state = [], {"open": True, "asked": 0}

    def ask(message):
        if message["cmd"] == "quit":
            state["open"] = False
            return {"ok": True}
        state["asked"] += 1
        return {"state": {"phase": "live" if state["asked"] == 1 else "idle"}}
    monkeypatch.setenv("TALARIA_LANG", "en")
    monkeypatch.setattr(commands.sys, "platform", "darwin")
    monkeypatch.setattr(commands.link, "ask", ask)
    monkeypatch.setattr(commands.mac_app, "install", lambda *a, **k: {"ok": True, "same": True})
    commands.build_app(str(tmp_path), open_after=False, out=lines.append, pause=lambda s: None,
                       runner=lambda a: int(a[0] == "/usr/bin/pgrep" and not state["open"]))
    assert lines == ["✓ Talaria Live is already up to date.", "Talaria is in use: it restarts as soon as you close it.", "Talaria Live restarted."]


def test_an_update_says_so_when_the_app_does_not_reopen(tmp_path, monkeypatch):
    from talaria import commands
    lines = []

    def run(argv):
        return {"/usr/bin/pgrep": 0, "/usr/bin/open": 1}.get(argv[0], 0)
    monkeypatch.setenv("TALARIA_LANG", "en")
    monkeypatch.setattr(commands.sys, "platform", "darwin")
    commands.build_app(str(tmp_path), open_after=False, runner=run, out=lines.append, pause=lambda s: None)
    assert "did not reopen" in lines[-1]


def test_an_install_leaves_a_closed_app_closed(tmp_path, monkeypatch):
    from talaria import commands
    calls = []
    monkeypatch.setattr(commands.sys, "platform", "darwin")
    commands.build_app(str(tmp_path), open_after=False, runner=lambda a: calls.append(a[0]) or (1 if a[0] == "/usr/bin/pgrep" else 0),
                       out=lambda s: None, pause=lambda s: None)
    assert "/usr/bin/open" not in calls and "/usr/bin/osascript" not in calls


CALC_BEFORE = """capture mode=ax 1000x500 app=Calculator
2 interactable element(s):
  #1 AXButton 'Égal' @ (10, 10, 80, 30)
  #2 AXStaticText '0' @ (300, 10, 300, 30)
"""
CALC_AFTER = """capture mode=ax 1000x500 app=Calculator
3 interactable element(s):
  #1 AXButton 'Égal' @ (10, 10, 80, 30)
  #2 AXStaticText '15 × 7' @ (300, 10, 300, 30)
  #3 AXStaticText '105' @ (300, 60, 300, 30)
"""


def test_a_read_step_gives_the_value_that_appeared_never_the_typed_text():
    hands = Hands(summary=CALC_BEFORE)
    d = driver(hands)
    hands.summary = CALC_AFTER
    out = d.run([{"call_id": "t", "name": "type_text", "args": {"text": "15*7="}},
                 {"call_id": "r", "name": "read", "args": {}}], lambda: False)
    assert out[1]["result"]["value"] == "105"


def test_a_read_with_only_the_echo_of_the_typing_asks_for_a_look():
    hands = Hands(summary=SUMMARY)
    d = driver(hands)
    hands.summary = SUMMARY.replace("3 interactable", "4 interactable") + "  #4 AXStaticText 'météo tokyo' @ (300, 60, 300, 30)\n"
    out = d.run([{"call_id": "t", "name": "type_text", "args": {"text": "Météo Tokyo"}},
                 {"call_id": "r", "name": "read", "args": {}}], lambda: False)
    assert "value" not in out[1]["result"] and out[1]["result"]["found"] is False


def test_an_element_number_means_the_control_the_brain_saw_even_after_a_new_read():
    hands = Hands()
    d = driver(hands)   # the brain saw #3 « Envoyer »
    hands.summary = SUMMARY.replace("3 interactable", "4 interactable").replace(
        "  #3 push button 'Envoyer'", "  #3 AXButton 'Supprimer' @ (500, 450, 80, 40)\n  #4 push button 'Envoyer'")
    d.run([{"call_id": "w", "name": "wait", "args": {"seconds": 0.5}},
           {"call_id": "c", "name": "click", "args": {"element": 3}}], lambda: False)
    clicks = [c for c in hands.calls if c["action"] == "click"]
    assert clicks and clicks[-1].get("element") == 4


def test_the_typed_text_is_never_read_back_even_when_its_field_had_to_be_waited_for():
    hands = Hands(summary=CALC_BEFORE)
    d = driver(hands)
    field = "  #3 AXTextField 'Recherche' @ (300, 100, 300, 30)\n"
    hands.summary = CALC_BEFORE.replace("2 interactable", "3 interactable") + field
    out = d.run([{"call_id": "t", "name": "type_text", "args": {"text": "Météo Tokyo", "label": "Recherche"}}], lambda: False)
    assert out[0]["result"]["ok"]
    hands.summary = CALC_BEFORE.replace("2 interactable", "4 interactable") + field + \
        "  #4 AXStaticText 'météo tokyo' @ (300, 160, 300, 30)\n"
    out = d.run([{"call_id": "r", "name": "read", "args": {}}], lambda: False)
    assert "value" not in out[0]["result"]


def test_a_second_read_gives_what_is_new_since_the_first():
    hands = Hands(summary=CALC_BEFORE)
    d = driver(hands)
    hands.summary = CALC_AFTER
    first = d.run([{"call_id": "r", "name": "read", "args": {}}], lambda: False)[0]["result"]
    hands.summary = CALC_AFTER.replace("'105'", "'108'")
    second = d.run([{"call_id": "r", "name": "read", "args": {}}], lambda: False)[0]["result"]
    assert first["value"] == "105" and second["value"] == "108"


def test_windows_clipboard_reads_stdin_as_utf8_without_flashing_a_console(monkeypatch):
    from talaria import driver as drv
    seen = []

    def fake_run(command, **kw):
        seen.append((command, kw))
        return NS(returncode=0)

    monkeypatch.setattr(drv.sys, "platform", "win32")
    monkeypatch.setattr(drv.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    monkeypatch.setattr(drv.subprocess, "run", fake_run)
    sample = "café « Paramètres » €\nligne 2"
    assert drv._copy(sample) is True
    command, kw = seen[0]
    script = command[-1]
    assert command[:3] == ["powershell", "-NoProfile", "-NonInteractive"]
    assert "ErrorActionPreference" in script
    assert "UTF8Encoding" in script and script.index("InputEncoding") < script.index("ReadToEnd")
    assert kw["input"] == sample.encode("utf-8") and not kw["input"].startswith(b"\xef\xbb\xbf")
    assert kw["creationflags"] == 0x08000000
    assert kw["stdout"] is drv.subprocess.DEVNULL and kw["stderr"] is drv.subprocess.DEVNULL


def test_the_powershell_that_talaria_starts_gets_none_of_hermes_keys(monkeypatch):
    """Hermes loads its profile's keys in the environment: the clipboard and the list of apps have no use for them."""
    from talaria import driver as drv
    seen = []

    def fake_run(command, **kw):
        seen.append(kw.get("env"))
        return NS(returncode=0, stdout=b"" if not kw.get("text") else "[]")

    monkeypatch.setenv("OPENAI_API_KEY", "sk-essai")
    monkeypatch.setenv("SystemRoot", r"C:\Windows")
    monkeypatch.setattr(drv.sys, "platform", "win32")
    monkeypatch.setattr(drv.subprocess, "run", fake_run)
    drv._copy("a")
    drv._clipboard()
    drv.windows_apps(run=fake_run)
    assert len(seen) == 3
    assert all(env and "OPENAI_API_KEY" not in env and "SYSTEMROOT" in map(str.upper, env) for env in seen)


def test_linux_clipboard_does_not_pass_windows_creationflags(monkeypatch):
    from talaria import driver as drv
    seen = []

    monkeypatch.setattr(drv.sys, "platform", "linux")
    monkeypatch.setattr(drv.shutil, "which", lambda name: "/usr/bin/wl-copy" if name == "wl-copy" else None)
    monkeypatch.setattr(drv.subprocess, "run", lambda command, **kw: seen.append((command, kw)) or NS(returncode=0))
    assert drv._copy("café") is True
    assert seen[0][0] == ["wl-copy"] and "creationflags" not in seen[0][1]


def test_open_app_caches_listing_and_refetches_only_on_miss_or_empty(monkeypatch):
    from talaria import driver as drv
    calls = 0
    catalog = {"notepad": "Microsoft.WindowsNotepad!App", "1password": "AgileBits.1Password"}

    def fake_win_apps():
        nonlocal calls
        calls += 1
        return dict(catalog)

    monkeypatch.setattr(drv, "windows_apps", fake_win_apps)
    monkeypatch.setattr(drv, "_APP_CACHE", {})
    monkeypatch.setattr(drv, "_APPS_FAILED", {})

    r1 = open_app("Notepad", platform="win32", run=lambda *a, **k: None, sleep=lambda _: None, refuse=POLICY.app_blocked)
    r2 = open_app("Notepad", platform="win32", run=lambda *a, **k: None, sleep=lambda _: None, refuse=POLICY.app_blocked)
    assert r1["ok"] and r2["ok"] and calls == 1

    # Loose password-manager query still refused using the cached display name, without refetching.
    refused = open_app("1Pass", platform="win32", run=lambda *a, **k: None, sleep=lambda _: None, refuse=POLICY.app_blocked)
    assert refused.get("refused") is True and calls == 1

    # Unknown app invalidates cache and retries once; empty result is never cached.
    miss = open_app("BrandNewApp", platform="win32", run=lambda *a, **k: None, sleep=lambda _: None, refuse=POLICY.app_blocked)
    assert not miss["ok"] and calls == 2

    catalog.clear()
    drv._APP_CACHE.clear()
    empty = open_app("Notepad", platform="win32", run=lambda *a, **k: None, sleep=lambda _: None, refuse=POLICY.app_blocked)
    assert not empty["ok"] and "win32" not in drv._APP_CACHE


@pytest.fixture
def start_menu(monkeypatch):
    """The apps of a stand-in Windows, and how many times it was asked for them."""
    from talaria import driver as drv
    menu = NS(apps={"notepad": "Microsoft.WindowsNotepad!App"}, asked=0, now=1000.0, wait=lambda: None)

    def listing():
        menu.asked += 1
        menu.wait()
        return dict(menu.apps)
    monkeypatch.setattr(drv, "windows_apps", listing)
    monkeypatch.setattr(drv, "_APP_CACHE", {})
    monkeypatch.setattr(drv, "_APPS_FAILED", {})
    monkeypatch.setattr(drv, "time", NS(monotonic=lambda: menu.now, sleep=time.sleep))
    menu.open = lambda name: open_app(name, platform="win32", run=lambda *a, **k: None, sleep=lambda _: None)["ok"]
    return menu


def test_two_who_ask_for_the_apps_at_once_wait_for_one_listing(start_menu):
    from talaria import driver as drv
    begun, given, got = threading.Event(), threading.Event(), []
    start_menu.wait = lambda: (begun.set(), given.wait(5))
    asking = [threading.Thread(target=lambda: got.append(drv._cached_apps("win32"))) for _ in range(3)]
    for one in asking:
        one.start()
    assert begun.wait(5)
    time.sleep(0.05)   # the others are there too
    given.set()
    for one in asking:
        one.join(5)
    assert got == [start_menu.apps] * 3 and start_menu.asked == 1


def test_a_listing_that_failed_is_not_asked_for_again_at_once(start_menu):
    from talaria import driver as drv
    apps, start_menu.apps = start_menu.apps, {}
    assert not start_menu.open("Notepad") and not start_menu.open("Paint") and not drv.app_called("Notepad", "win32")
    assert start_menu.asked == 1   # 20 seconds each, at worst
    start_menu.apps, start_menu.now = apps, start_menu.now + drv.APPS_AGAIN
    assert start_menu.open("Notepad") and start_menu.asked == 2


def test_an_app_just_installed_is_found_and_a_failed_listing_loses_none(start_menu):
    assert start_menu.open("Notepad")
    start_menu.apps = {}
    assert not start_menu.open("Paint") and start_menu.asked == 2
    assert start_menu.open("Notepad") and start_menu.asked == 2   # still known
    start_menu.now += 60
    start_menu.apps = {"notepad": "Microsoft.WindowsNotepad!App", "paint": "Microsoft.Paint!App"}
    assert start_menu.open("Paint") and start_menu.asked == 3
    start_menu.apps["krita"] = "KDE.Krita"   # right after another one
    assert start_menu.open("Krita") and start_menu.asked == 4


def test_a_protected_app_is_looked_for_again_even_after_a_failed_listing(start_menu):
    from talaria import driver as drv
    start_menu.apps, apps = {}, {"photos": "Contoso.Darkroom!App"}
    mine = lambda: drv.their_policy(lambda key, default: ["Photos", "Notes"] if key == "blocked_apps" else default, "win32")  # noqa: E731
    assert not mine().app_blocked("darkroom", running=True) and start_menu.asked == 1
    start_menu.apps = apps
    assert mine().app_blocked("darkroom", running=True) and start_menu.asked == 2


def test_a_protection_added_during_a_listing_that_fails_asks_for_another(start_menu):
    from talaria import driver as drv
    begun, given, got = threading.Event(), threading.Event(), []
    start_menu.apps, apps = {}, {"photos": "Contoso.Darkroom!App"}
    start_menu.wait = lambda: (begun.set(), given.wait(5)) if start_menu.asked == 1 else start_menu.apps.update(apps)
    mine = lambda: got.append(drv.their_policy(lambda key, default: ["Photos"] if key == "blocked_apps" else default, "win32"))  # noqa: E731
    asking = [threading.Thread(target=one) for one in (lambda: drv._cached_apps("win32"), mine)]
    asking[0].start()
    assert begun.wait(5)
    asking[1].start()
    time.sleep(0.05)   # it waits for that listing too
    given.set()
    for one in asking:
        one.join(5)
    assert got[0].app_blocked("darkroom", running=True) and start_menu.asked == 2


def test_control_polling_skips_snaps_and_preserves_display_extent():
    hands = Hands()
    snaps = 0

    def fake_snap():
        nonlocal snaps
        snaps += 1
        return {"image": "AA==", "mime": "image/jpeg", "width": 2000, "height": 1000, "scale": 1}

    d = driver(hands, snap=fake_snap)
    assert snaps == 1
    out = d.run([
        {"call_id": "a", "name": "open_app", "args": {"name": "Notepad"}},
        {"call_id": "b", "name": "click", "args": {"label": "", "x": 500, "y": 500}},
    ], lambda: False)
    assert out[0]["result"]["ok"] and out[1]["result"]["ok"]
    assert snaps == 1  # open_app polling did not waste an Electron screenshot
    assert hands.calls[-1] == {"action": "click", "coordinate": [1000, 500]}  # extent preserved


def test_look_after_reuses_fresh_open_app_ax_scan_until_another_action_or_target_change():
    hands = Hands()
    snaps = 0

    def fake_snap():
        nonlocal snaps
        snaps += 1
        return {"image": "AA==", "mime": "image/jpeg", "width": 2000, "height": 1000, "scale": 1}

    d = driver(hands, snap=fake_snap, launch=hands.opens)
    captures_before = sum(1 for c in hands.calls if c["action"] == "capture")
    d.run([{"call_id": "a", "name": "open_app", "args": {"name": "Notepad"}}], lambda: False)
    captures_after_open = sum(1 for c in hands.calls if c["action"] == "capture")
    assert captures_after_open == captures_before + 1 and snaps == 1

    # Single open_app batch: look_after reuses AX controls, updates shown, and takes one fresh screenshot.
    obs = d.look_after()
    assert sum(1 for c in hands.calls if c["action"] == "capture") == captures_after_open
    assert snaps == 2 and obs["image"] == "AA==" and "Écrire" in obs["elements"]
    assert d.shown is d.screen

    # Second look_after without another open_app must capture fresh AX controls.
    d.look_after()
    assert sum(1 for c in hands.calls if c["action"] == "capture") == captures_after_open + 1

    # Target change invalidates fresh AX reuse.
    d.run([{"call_id": "b", "name": "open_app", "args": {"name": "Notepad"}}], lambda: False)
    c_mid = sum(1 for c in hands.calls if c["action"] == "capture")
    d.target = ""
    d.look_after()
    assert sum(1 for c in hands.calls if c["action"] == "capture") == c_mid + 1


class Opening(Hands):
    """A window that changes `after` seconds after a gesture: a folder opens, a page arrives."""

    def __init__(self, after, name="Facture mars.pdf"):
        super().__init__(SUMMARY.replace("Écrire", "Documents"))
        self.after, self.then, self.at, self.clock = after, SUMMARY.replace("Écrire", name), None, None

    def __call__(self, args):
        if args["action"] not in ("capture", "list_windows"):
            self.at = self.clock()
        elif self.at is not None and self.clock() - self.at >= self.after:
            self.summary = self.then
        return super().__call__(args)


def after(hands, *steps, **kw):
    """What the brain is shown once these steps ran, and how long after the last gesture."""
    hands.clock = lambda: 0.0
    d = driver(hands, **kw)
    hands.clock = d.clock
    out = d.run([{"call_id": str(i), "name": name, "args": args} for i, (name, args) in enumerate(steps)], lambda: False)
    assert all(r["result"]["ok"] for r in out)
    start = d.clock()
    return d.look_after()["elements"], d.clock() - start


DOCUMENTS = ("click", {"element": 1, "label": "Documents"})


def test_the_screen_shown_after_a_click_is_the_one_it_opened():
    for late in (0.0, 0.4):
        seen, waited = after(Opening(late), DOCUMENTS)
        assert "Facture mars" in seen and waited <= 0.8


def test_what_moved_while_the_model_was_thinking_is_not_the_effect_of_the_click():
    class Counting(Opening):
        def __call__(self, args):
            if args["action"] == "click":   # a mail came since the look
                self.summary = self.summary.replace("Rechercher", "Rechercher dans 4 messages")
            return super().__call__(args)
    for late in (0.4, 0.6):
        seen, waited = after(Counting(late), DOCUMENTS)
        assert "Facture mars" in seen and waited <= late + 0.6


class Layered(Opening):
    """The window that changes is behind an invisible shell layer (Windows' Click to Do)."""

    def __init__(self, after, controls):
        super().__init__(after)
        self.layer = "capture mode=ax 1000x500 app=ClickToDo.exe window=''\n" + controls

    def __call__(self, args):
        if args["action"] == "list_windows":
            return json.dumps({"windows": [{"app_name": "ClickToDo.exe"}, {"app_name": "Thunderbird"}]})
        if args["action"] == "capture" and not args.get("app"):
            return self.layer
        return super().__call__(args)


@pytest.mark.parametrize("controls", ["", "  #1 AXButton 'Fermer' @ (0, 0, 9, 9)\n"], ids=["empty layer", "layer with a control"])
def test_behind_a_shell_layer_the_window_the_user_sees_is_the_one_waited_for(controls):
    seen, _ = after(Layered(0.4, controls), DOCUMENTS)
    assert "Facture mars" in seen
    seen, waited = after(Layered(99, controls), DOCUMENTS)   # nothing opens: no longer than without the layer
    assert "Documents" in seen and waited <= 0.8


def test_a_click_that_changes_nothing_is_not_waited_for_long():
    seen, waited = after(Hands(), ("click", {"element": 1, "label": "Écrire"}))
    assert "Écrire" in seen and waited <= 0.8


@pytest.mark.parametrize("late", [1.4, 2.8], ids=["slow page", "browser that starts"])
def test_a_page_that_comes_late_after_an_address_is_waited_for(late):
    hands = Opening(late)
    hands.clock = lambda: 0.0
    d = driver(hands)
    hands.clock = d.clock
    d.browser = lambda url: setattr(hands, "at", d.clock())
    d.run([{"call_id": "u", "name": "open_url", "args": {"url": "example.org"}}], lambda: False)
    assert "Facture mars" in d.look_after()["elements"]


class Desk(Hands):
    """A desktop: its windows, frontmost first (id, app, title), and those that come in front, each so long after something is opened.
    `order`: the system says which one is in front (not on X11: there the last one opened is the last of the list). `names`: it says
    whose they are. `lists`: how many times it can list them. `empty`: seconds a window that comes has no controls yet."""

    def __init__(self, *windows, order=True, names=True, lists=999, empty=0.0):
        super().__init__()
        self.windows, self.order, self.names, self.lists, self.empty = list(windows), order, names, lists, empty
        self.coming, self.at, self.drawn, self.clock = [], None, 0.0, lambda: 0.0
        self.nothing = "capture mode=ax 0x0\n0 interactable element(s):\n"

    def opened(self, *_, **__):
        self.at = self.clock()
        return {"ok": True, "opened": "x"}

    def __call__(self, args):
        self.calls.append(args)
        for one in [one for one in self.coming if self.at is not None and self.clock() - self.at >= one[0]]:
            self.coming.remove(one)
            others, self.drawn = [w for w in self.windows if w[0] != one[1][0]], self.clock() + self.empty
            self.windows = sorted([one[1], *others], key=lambda w: w[1] != "Talaria.exe") if self.order else [*others, one[1]]
        if args["action"] == "list_windows":
            self.lists -= 1
            if self.lists < 0:
                return json.dumps({"error": "Computer Use is unavailable."})
            return json.dumps({"windows": [{"window_id": w[0], "app_name": w[1] if self.names else "", "title": w[2], "off_screen": "off" in w[3:],
                                            "z_index": len(self.windows) - i if self.order else 0} for i, w in enumerate(self.windows)]})
        front = next((w for w in self.windows if args.get("app") in (None, w[1])), None)
        if front is None or self.clock() < self.drawn:
            return self.nothing
        return SUMMARY.replace("Thunderbird", front[1] if self.names else "").replace("Inbox", front[2] or "-")


CAPSULE, MAIL, PAPER, WEB = (9, "Talaria.exe", "Talaria"), (1, "thunderbird.exe", "Inbox"), (2, "notepad.exe", "Sans titre – Bloc-notes"), (3, "chrome.exe", "Agenda - Google Chrome")


def opens(desk, tool, *coming, **args):
    """What opening it gave, and how long it took."""
    desk.coming = list(coming)
    d = driver(desk, launch=desk.opened)
    desk.clock, d.browser = d.clock, desk.opened
    start = d.clock()
    out = d.run([{"call_id": "o", "name": tool, "args": args}], lambda: False)[0]["result"]
    assert out["ok"] and out.get("seen", True) is not None
    return out.get("seen"), d.clock() - start   # None: not sent


def app_opens(desk, *coming, name="notepad.exe"):
    return opens(desk, "open_app", *coming, name=name)


@pytest.mark.parametrize("order", [True, False], ids=["Windows", "X11"])
def test_an_app_is_ready_as_soon_as_its_window_is_in_front(order):
    for late in (0.0, 0.1, 0.8, 2.5):
        seen, waited = app_opens(Desk(CAPSULE, MAIL, order=order), (late, PAPER))
        assert seen is True and waited <= late + 0.16, late


def test_an_app_is_ready_once_its_window_has_its_controls():
    unread, bare = Desk(MAIL, empty=0.8), Desk(MAIL, empty=0.8)
    bare.nothing = "capture mode=ax 1000x500 app=notepad.exe window=''\n0 interactable element(s):\n"
    for desk in (unread, bare):
        seen, waited = app_opens(desk, (0.2, PAPER))
        assert seen is True and 1.0 <= waited <= 1.3   # what follows finds something there


def test_neither_a_shell_layer_nor_a_window_put_away_is_the_one_in_front():
    layer, away = (8, "ClickToDo.exe", ""), (7, "slack.exe", "Slack", "off")
    for hides in (layer, away):
        class Under(Desk):   # what comes in front stays under it
            def __call__(self, args):
                out = super().__call__(args)
                self.windows.sort(key=lambda w: w is not hides)
                return out
        seen, waited = app_opens(Under(hides, MAIL), (0.4, PAPER))
        assert seen is True and waited <= 0.56, hides


def test_an_app_whose_window_does_not_come_is_not_said_open():
    seen, waited = app_opens(Desk(MAIL))
    assert seen is False and 3.2 <= waited <= 3.5   # no longer than before
    seen, waited = app_opens(Desk(MAIL, PAPER))     # open, but behind the mail
    assert seen is False and waited <= 1.2
    assert app_opens(Desk(MAIL), (0.2, (4, "slack.exe", "Slack")))[0] is False   # another one came
    assert app_opens(Desk(MAIL), (0.2, (4, "ShellExperienceHost.exe", "")))[0] is False


def test_an_app_that_was_open_already():
    assert app_opens(Desk(MAIL, PAPER), (0.3, PAPER)) == (True, pytest.approx(0.3, abs=0.16))   # it comes in front
    seen, waited = app_opens(Desk(PAPER, MAIL))                                                 # it was in front
    assert seen is True and waited <= 0.46
    desk = Desk(PAPER, MAIL)
    assert app_opens(desk, (0.2, (5, "notepad.exe", "Sans titre 2 – Bloc-notes")))[0] and desk.windows[0][0] == 5   # its second window is waited for


def test_an_app_known_by_another_name_is_recognised_by_its_window():
    seen, waited = app_opens(Desk(MAIL), (0.4, (6, "ApplicationFrameHost.exe", "Calculatrice")), name="calculatrice")
    assert seen is True and waited <= 0.6


@pytest.mark.parametrize("desk", [
    lambda: Desk(MAIL, PAPER, order=False),                   # X11: open already, and nothing tells which one is in front
    lambda: Desk(MAIL, PAPER, order=False, names=False),
    lambda: Desk(MAIL, PAPER, names=False), lambda: Desk(MAIL, names=False),
    lambda: Desk(MAIL, PAPER, lists=0), lambda: Desk(MAIL, lists=0), lambda: Desk(MAIL, PAPER, lists=1)],
    ids=["no order", "neither order nor names", "no names", "no names, not there", "no list", "no list, not there", "no list any more"])
def test_what_cannot_be_known_is_not_said_not_seen(desk):
    """« seen » false makes the model look again: only what was really looked at says so. The rest is as if it was never asked."""
    seen, waited = app_opens(desk())
    assert seen is None and waited <= 3.5
    seen, waited = opens(desk(), "open_url", url="https://example.com")
    assert waited == pytest.approx(1.0) and (seen is None or desk().names and desk().lists > 1)


def test_an_app_that_opens_where_the_windows_have_no_name_takes_no_longer_than_before():
    for late in (0.0, 0.6):
        seen, waited = app_opens(Desk(MAIL, names=False), (late, PAPER))
        assert seen is None and waited <= late + 0.16


def page(late, title="Exemple - Google Chrome", id=3):
    return late, (id, "chrome.exe", title)


@pytest.mark.parametrize("order", [True, False], ids=["Windows", "X11"])
def test_an_address_is_opened_as_soon_as_the_browser_shows_it(order):
    for before in ((WEB, MAIL), (MAIL, WEB), (MAIL,)):   # in front, behind, not running
        for late in (0.0, 0.5):
            seen, waited = opens(Desk(*before, order=order), "open_url", page(late), url="https://example.com")
            assert seen is True and waited <= late + 0.11, (before, late)


def test_an_address_no_browser_shows_is_not_said_open():
    for coming in ((), [(0.2, (4, "slack.exe", "Slack"))], [page(1.5)]):
        seen, waited = opens(Desk(MAIL, WEB), "open_url", *coming, url="https://example.com")
        assert seen is False and waited == pytest.approx(1.0)


def test_a_settings_page_is_waited_for_the_same_way(monkeypatch):
    import os
    for coming, seen, most in (((0.3, (7, "SystemSettings.exe", "Paramètres")),), True, 0.41), ((), False, 1.01):
        desk = Desk(MAIL)
        desk.coming = list(coming)
        d = driver(desk)
        desk.clock, d.platform, start = d.clock, "win32", d.clock()
        monkeypatch.setattr(os, "startfile", desk.opened, raising=False)
        out = d.run([{"call_id": "s", "name": "open_url", "args": {"url": "ms-settings:sound"}}], lambda: False)[0]["result"]
        assert out["seen"] is seen and d.clock() - start <= most


def test_what_follows_a_page_just_opened_waits_as_long_as_before():
    """Its window is there before the page is: nothing in it can be aimed at yet, not even by a name."""
    for step in (("press_keys", {"keys": "tab"}), ("type_text", {"text": "Lyon"}), ("click", {"x": 500, "y": 500}), ("read", {}),
                 ("click", {"element": 1, "label": "Écrire"}), ("click", {"label": "Abonnement"})):
        desk = Desk(WEB)
        desk.coming = [page(0.0)]
        d, at = driver(desk), []
        desk.clock, d.browser = d.clock, desk.opened
        start = d.clock()
        d.raw_call = lambda args: at.append((args["action"], d.clock() - start)) or desk(args).replace("Envoyer", "Abonnement")
        assert d.run([{"call_id": "u", "name": "open_url", "args": {"url": "example.com"}}, {"call_id": "s", "name": step[0], "args": step[1]}], lambda: False)[1]["result"]["ok"]
        assert min(when for what, when in at if what != "list_windows") >= 1.0, step
    late = Desk(WEB)
    late.coming = [page(0.0)]
    d = driver(late)
    late.clock, d.browser = d.clock, late.opened
    d.raw_call = lambda args: late(args).replace("Écrire", "Abonnement" if d.clock() >= 3.9 else "Écrire")
    assert d.run([{"call_id": "u", "name": "open_url", "args": {"url": "example.com"}}, {"call_id": "s", "name": "click", "args": {"label": "Abonnement"}}], lambda: False)[1]["result"]["ok"]


def test_the_browser_s_own_button_is_not_taken_for_the_page_s_field():
    for loaded in (0.3, 0.6, 0.9, 1.2):
        desk = Desk(PAPER, WEB)
        desk.coming = [page(0.1, "YouTube - Google Chrome")]
        d = driver(desk)
        desk.clock, d.browser, start = d.clock, desk.opened, d.clock()

        def shown(args):
            out = desk(args)
            if args["action"] != "capture" or desk.windows[0][1] != "chrome.exe":
                return out.replace("'Rechercher'", "'Texte'")
            out = out.replace("'Écrire'", "'Rechercher dans les onglets'").replace("'Envoyer'", "'Profil'")
            return out if d.clock() - start >= loaded else out.replace("'Rechercher'", "'Adresse'")
        d.raw_call = shown
        d.look()
        d.run([{"call_id": "u", "name": "open_url", "args": {"url": "https://www.youtube.com"}},
               {"call_id": "s", "name": "type_text", "args": {"label": "Rechercher", "text": "brassage"}}], lambda: False)
        assert [c["element"] for c in desk.calls if c["action"] == "click"] == [2], loaded


def test_a_stop_while_the_page_comes_is_heard():
    for step in (("press_keys", {"keys": "tab"}), ("type_text", {"text": "Lyon"}), ("scroll", {"direction": "down"})):
        desk = Desk(WEB)
        desk.coming = [page(0.0)]
        d = driver(desk)
        desk.clock, d.browser, start = d.clock, desk.opened, d.clock()
        d.run([{"call_id": "u", "name": "open_url", "args": {"url": "example.com"}}, {"call_id": "s", "name": step[0], "args": step[1]}],
              lambda: d.clock() - start >= 0.5)
        assert {c["action"] for c in desk.calls} == {"capture", "list_windows"}, step


def test_an_empty_tab_is_not_shown_for_the_page_it_is_loading():
    desk = Desk(WEB)
    desk.coming = [page(0.0, "Nouvel onglet - Google Chrome"), page(1.4)]
    d = driver(desk)
    desk.clock, d.browser = d.clock, desk.opened
    d.raw_call = lambda args: desk(args).replace("Écrire", desk.windows[0][2].split(" - ")[0])
    d.run([{"call_id": "u", "name": "open_url", "args": {"url": "example.com"}}], lambda: False)
    assert "Exemple" in d.look_after()["elements"]


def test_after_several_gestures_the_last_one_is_waited_for():
    """What the first one changed must not pass for the effect of the second."""
    class Twice(Opening):
        def __call__(self, args):
            if args["action"] == "click" and args["element"] == 1:
                out = super().__call__(args)
                self.summary, self.at = SUMMARY.replace("Écrire", "Barre ouverte"), None
                return out
            return super().__call__(args)
    seen, _ = after(Twice(0.4), DOCUMENTS, ("click", {"element": 2, "label": "Rechercher"}))
    assert "Facture mars" in seen


def test_a_picture_is_never_older_than_its_controls():
    order = []

    class Noted(Opening):
        def __call__(self, args):
            if args["action"] != "list_windows":
                order.append(args["action"])
            return super().__call__(args)
    pictures = iter(["avant", None])

    def snap():
        order.append("snap")
        return {"image": picture, "width": 1000, "height": 500} if (picture := next(pictures)) else {}
    hands = Noted(0.4)
    hands.clock = lambda: 0.0
    d = driver(hands, snap=snap)
    hands.clock = d.clock
    d.run([{"call_id": "c", "name": DOCUMENTS[0], "args": DOCUMENTS[1]}], lambda: False)
    seen = d.look_after()
    assert "Facture mars" in seen["elements"] and order[-2:] == ["capture", "snap"]   # taken once settled, with no read more
    assert not seen["image"]   # none came: the one from before the click is not shown in its place


def drive(hands, complete, *messages, **kw):
    """`serve` in drive mode with real time; `hands.tell(message)` plays the companion. Returns what it was sent, timed."""
    import queue
    import time
    lines, out = queue.Queue(), []
    hands.tell = lambda message: lines.put(json.dumps(message))

    class Out:
        def write(self, line):
            out.append((time.monotonic(), json.loads(line)))
            if out[-1][1]["type"] in ("done", "error"):
                lines.put(None)

        def flush(self):
            pass
    for message in messages:
        hands.tell(message)
    d = Driver(hands, POLICY, platform="linux", browser=lambda u: None,
               launch=lambda name, **k: {"ok": True, "opened": name, "name": name}, **kw)
    b.serve(lambda key, default: default, stdin=iter(lines.get, None), stdout=Out(), complete=complete, drive=True, driver=d)
    return out


def test_a_stop_while_the_window_settles_asks_the_model_nothing_more():
    asked = []

    class Stopping(Hands):
        def __call__(self, args):
            if args["action"] == "click":
                self.tell({"type": "cancel", "id": "t1"})
                self.tell({"type": "task", "id": "t2", "text": "Et là ?"})
            return super().__call__(args)

    def complete(messages, tools):
        asked.append(messages[-1]["content"][0]["text"])
        if len(asked) == 1:
            return NS(content="", tool_calls=[NS(id="c1", function=NS(name="click", arguments='{"element": 1, "label": "Écrire"}'))])
        return NS(content="Voilà.", tool_calls=[])
    out = drive(Stopping(), complete, {"type": "task", "id": "t1", "text": "Écris"})
    assert [m["id"] for _, m in out if m["type"] == "done"] == ["t2"]
    assert len(asked) == 2 and asked[1].startswith("Et là ?")


def test_a_stop_during_the_first_look_asks_the_model_nothing():
    """The companion says the second half of a sentence as a stop and a new request, often within the first second."""
    import time
    asked = []

    class Stopping(Hands):
        def __call__(self, args):
            if not self.calls:
                self.tell({"type": "cancel", "id": "t1"})
                self.tell({"type": "task", "id": "t2", "text": "Ouvre Notes et écris bonjour"})
                time.sleep(0.2)
            return super().__call__(args)

    def complete(messages, tools):
        asked.append(messages[-1]["content"][0]["text"])
        return NS(content="Voilà.", tool_calls=[])
    out = drive(Stopping(), complete, {"type": "task", "id": "t1", "text": "Ouvre Notes"})
    assert [m["id"] for _, m in out if m["type"] == "done"] == ["t2"]
    assert len(asked) == 1 and asked[0].startswith("Ouvre Notes et écris bonjour")


def test_the_controls_and_the_picture_are_taken_together():
    import time

    def slow(answer):
        def give(*_):
            time.sleep(0.5)
            return answer
        return give
    controls = slow(SUMMARY)
    d = Driver(lambda args: Hands()(args) if args["action"] == "list_windows" else controls(), POLICY, platform="linux", snap=slow({"image": "AA==", "width": 1000, "height": 500}))
    start = time.monotonic()
    seen = d.look()
    assert time.monotonic() - start < 0.9 and seen["image"] == "AA==" and "Écrire" in seen["elements"]


def writing(*acts, pace=0.01):
    """A model that writes each of `acts` as it goes, `pace` seconds every few characters, then says it is done."""
    import time
    turns = iter(acts)

    def stream(messages, tools):
        act = next(turns, None)
        if act is None:
            yield ("call", NS(id="f", function=NS(name="finish", arguments='{"text": "Vu."}')))
            return
        raw = json.dumps(act, ensure_ascii=False)
        for end in range(4, len(raw) + 4, 4):
            time.sleep(pace)
            yield ("partial", NS(id="a", function=NS(name="act", arguments=raw[:end])))
        yield ("call", NS(id="a", function=NS(name="act", arguments=raw)))

    def complete(messages, tools):
        raise AssertionError("streamed only")
    complete.stream = stream
    return complete


class Timed(Hands):
    """Notes when each gesture is really done; a click on `fails` is refused by computer_use."""

    def __init__(self, fails=None):
        super().__init__()
        self.fails, self.done = fails, []

    def __call__(self, args):
        import time
        out = super().__call__(args)
        if args["action"] != "capture":
            self.done.append((time.monotonic(), args["action"], args.get("element")))
            if self.fails is not None and args.get("element") == self.fails:
                return json.dumps({"ok": False, "error": "gone"})
        return out


def steps(*names):
    return [{"tool": "click", "args": {"element": {"Écrire": 1, "Rechercher": 2}[n], "label": n}} for n in names]


def test_a_step_is_done_as_soon_as_it_is_written():
    hands = Timed()
    act = {"steps": [*steps("Écrire"), {"tool": "type_text", "args": {"text": "Bonjour, " * 40}}], "say": ""}
    out = drive(hands, writing(act), {"type": "task", "id": "t1", "text": "Écris une lettre"})
    told = next(at for at, m in out if m["type"] == "action")
    assert hands.done[0][1] == "click" and hands.done[0][0] - told < 1   # the cursor's glide, no more: 1.8 s before
    assert [d[1] for d in hands.done] == ["click", "type"]                  # each once
    assert [(m["type"], m["name"]) for _, m in out if m["type"] == "result"] == [("result", "click"), ("result", "type_text")]


def test_steps_written_after_a_failed_one_are_not_done():
    hands = Timed(fails=1)
    seen = []
    model = writing({"steps": steps("Écrire", "Rechercher"), "say": "C'est fait."})
    stream = model.stream
    model.stream = lambda messages, tools: (seen.append(messages), stream(messages, tools))[1]
    out = drive(hands, model, {"type": "task", "id": "t1", "text": "Écris"})
    assert [d[2] for d in hands.done] == [1]
    assert [m["ok"] for _, m in out if m["type"] == "result"] == [False, False]
    assert out[-1][1]["text"] == "Vu." and "Not run" in json.dumps(seen[1])   # the model is told, and « C'est fait. » never said


def test_a_stop_reaches_the_steps_still_being_written():
    class Stopping(Timed):
        def __call__(self, args):
            out = super().__call__(args)
            if args.get("element") == 1:
                self.tell({"type": "cancel", "id": "t1"})
                self.tell({"type": "task", "id": "t2", "text": "Et là ?"})
            return out
    hands = Stopping()
    filler = {"tool": "point", "args": {"x": 1, "y": 1, "label": "x" * 80}}
    out = drive(hands, writing({"steps": [*steps("Écrire"), filler, *steps("Rechercher")], "say": ""}),
                {"type": "task", "id": "t1", "text": "Écris"})
    assert [d[2] for d in hands.done] == [1]
    assert [m["id"] for _, m in out if m["type"] == "done"] == ["t2"]


# ── Cards, IBANs, keys and passwords stay on this computer ───────────────────
CARD, IBAN = "4242 4242 4242 4242", "FR76 3000 6000 0112 3456 7890 189"


def paper(*controls, title="Notes", **more):
    """A capture as Hermes gives it without a picture: name and frame of each control."""
    return json.dumps({"mode": "ax", "width": 1000, "height": 500, "app": "Notes", "window_title": title, "elements": [
        {"index": i, "role": "button", "label": label, "bounds": box and list(box)} for i, (label, box) in enumerate(controls, 1)], **more})


def at(n):
    return (60, 40 * n, 300, 24)


def clicks(hands, *steps):
    d = driver(hands)
    out = [d.run([{"call_id": "c", "name": "click", "args": args}], lambda: False)[0]["result"] for args in steps]
    return out, [c.get("element", c.get("coordinate")) for c in hands.calls if c["action"] == "click"]


ACCOUNTS = paper(("Compte", at(1)), (f"Compte {IBAN}", at(2)), (f"Carte {CARD}", at(3)), ("Carte", at(4)))


def test_a_covered_name_is_clicked_where_it_stands():
    for args, number in (({"element": 2, "label": "Compte [masqué]"}, 2), ({"element": 3, "label": "Carte [masqué]"}, 3), ({"label": "Carte (masqué)"}, 3),
                         ({"element": 1, "label": "Compte [masqué]"}, 2), ({"element": 1, "label": "Compte"}, 1)):
        out, hit = clicks(Hands(ACCOUNTS), args)
        assert out[0]["ok"] and hit == [number], args
    out, _ = clicks(Hands(ACCOUNTS), {"element": 2, "label": "Compte [masqué]"})
    assert out[0]["clicked"] == "Compte [masqué]"


def test_two_accounts_with_the_same_covered_name_are_told_apart_by_their_number():
    other = "DE89 3704 0044 0532 0130 00"
    two = paper((f"Compte {IBAN}", at(1)), (f"Compte {other}", at(2)))
    assert clicks(Hands(two), {"element": 2, "label": "Compte [masqué]"})[1] == [2]
    out, hit = clicks(Hands(two), {"label": "Compte [masqué]", "x": 100, "y": 100})
    assert not hit and "is not on the screen" in out[0]["error"], "with no number nothing says which: the list goes again"
    # The list has changed since: the number is the account that was seen there, and never the one that took its place.
    for now, number in ((paper(("Solde", at(1)), (f"Compte {IBAN}", at(2)), (f"Compte {other}", at(3))), [3]), (paper((f"Compte {IBAN}", at(1))), [])):
        hands = Hands(two)
        d = driver(hands)
        hands.summary = now
        d._look(with_image=False)
        d.run([{"call_id": "c", "name": "click", "args": {"element": 2, "label": "Compte [masqué]"}}], lambda: False)
        assert [c["element"] for c in hands.calls if c["action"] == "click"] == number


def test_a_name_that_says_hidden_is_an_ordinary_name():
    names = paper(("Canal (masqué)", at(1)), ("Masquer", at(2)), ("Éléments masqués", at(3)))
    for n, label in enumerate(("Canal (masqué)", "Masquer", "Éléments masqués"), 1):
        assert clicks(Hands(names), {"element": n, "label": label})[1] == [n]


def test_the_list_a_reading_an_error_and_a_note_are_covered():
    boxes = [("4242", (60 + 80 * i, 100, 64, 24)) for i in range(4)]
    hands = Hands(paper(*boxes, ("Total 4242", at(8))))
    d = driver(hands)
    listed = d.screen.listing()
    assert listed.count("«[masqué]»") == 4 and "«Total 4242»" in listed
    assert d.run([{"call_id": "c", "name": "click", "args": {"element": 2, "label": "[masqué]"}}], lambda: False)[0]["result"]["clicked"] == "[masqué]"
    hands.summary = paper(*boxes, ("Total 4242", at(8)), (f"Compte {IBAN}", at(10)))
    assert d.run([{"call_id": "r", "name": "read", "args": {}}], lambda: False)[0]["result"] == {"ok": True, "changed": ["Compte [masqué]"], "value": "Compte [masqué]"}
    broken = Driver(lambda a: json.dumps({"ok": False, "error": "x" * 390 + f" {CARD}"}), POLICY, platform="linux", sleep=lambda s: None)
    assert "4242" not in str(broken.step("press_keys", {"keys": "tab"}, lambda: False))
    empty = Driver(lambda a: "x" * 290 + f" {CARD}", POLICY, platform="linux", sleep=lambda s: None)
    assert "4242" not in empty.look()["note"]


def test_a_name_that_the_reader_cut_short_is_covered_at_the_cut():
    lead = "Merci de régler avant vendredi sur le compte de l'atelier, à l'ordre de Atelier Exemple, 12 rue de l'Exemple, 75000 Paris, "
    for start in (100, 108, 116):
        text = lead[:start - 1].ljust(start) + IBAN
        assert re.search(r"3000|6000", parse_capture(paper((text[:120], at(1)))).listing()) is None, start
    for start in (40, 48, 56):   # 60 in the lines that come with a picture
        text = lead[:start - 1].ljust(start) + IBAN
        said = parse_capture(f"capture mode=som 1000x500 app=Notes\n  #1 AXButton {text[:60]!r} @ (10, 10, 80, 30)\n").listing()
        assert re.search(r"3000|6000", said) is None, start


def spilled(tmp_path, count=101):
    """Hermes's own file: every control, its name whole."""
    file = tmp_path / "elements_0123.json"
    names = [f"Ligne {i}" for i in range(1, count)]
    names[99] = "Compte de l'atelier " * 5 + IBAN + ", merci"
    rows = [{"index": i, "role": "button", "label": label, "bounds": [60, 4 * i, 300, 4]} for i, label in enumerate([*names, f"Carte {CARD}"], 1)]
    file.write_text(json.dumps({"elements": rows}), encoding="utf-8")
    return paper(*[(r["label"][:120], r["bounds"]) for r in rows[:100]], total_elements=count, elements_file=str(file))


def test_the_file_of_whole_names_covers_what_the_list_cut(tmp_path):
    screen = parse_capture(spilled(tmp_path))
    listed = screen.listing()
    assert "3000 6000" not in listed and "«" + "Compte de l'atelier " * 5 + "[masqué], merci»" in listed
    assert len(screen.controls) == 100 and screen.covered() == [(60, 400, 300, 4), (60, 404, 300, 4)], "the control 101 is known, to be painted"


def shot(size=(500, 250)):
    Image = pytest.importorskip("PIL.Image")
    out = io.BytesIO()
    Image.new("RGB", size, "white").save(out, "JPEG")
    return base64.b64encode(out.getvalue()).decode()


def looked(summary, image="AAAA", **more):
    hands = Hands(summary)
    d = Driver(hands, POLICY, platform="linux", sleep=lambda s: None, browser=lambda u: None,
               snap=lambda: {"image": image, "mime": "image/jpeg", "width": 1000, "height": 500, "scale": 1, **more})
    return d, d.look()


def test_a_covered_control_is_a_grey_box_in_the_picture():
    Image = pytest.importorskip("PIL.Image")
    _, seen = looked(paper(("Facture", (100, 100, 200, 40)), (f"Carte {CARD}", (600, 300, 200, 40))), shot())
    picture = Image.open(io.BytesIO(base64.b64decode(seen["image"])))
    grey = lambda x, y: all(abs(v - 128) < 12 for v in picture.getpixel((x, y)))   # noqa: E731
    assert picture.size == (500, 250) and all(grey(x, y) for x in (301, 350, 399) for y in (151, 160, 169))
    assert min(picture.getpixel((100, 60))) > 240 and min(picture.getpixel((280, 160))) > 240 and "note" not in seen
    # The screen shown is the second of two: its left edge is not the desktop's.
    _, seen = looked(paper((f"Carte {CARD}", (1600, 300, 200, 40))), shot(), x=1000, y=0)
    picture = Image.open(io.BytesIO(base64.b64decode(seen["image"])))
    assert grey(350, 160) and min(picture.getpixel((100, 160))) > 240


def test_a_password_shown_under_its_title_is_covered():
    """Its eye was pressed: the app gives it as the field's name, or its value, and the title is a text of its own."""
    def form(title, field, role="edit", place=(60, 126, 200, 24)):
        rows = [("text", title, (60, 100, 120, 24)), (role, field, place), ("button", "Se connecter", (60, 160, 120, 24)), ("edit", "12 rue de l'Exemple", (60, 300, 200, 24))]
        return json.dumps({"width": 1000, "height": 500, "app": "Notes", "window_title": "Notes", "elements": [
            {"index": i, "role": role, "label": label, "bounds": list(box)} for i, (role, label, box) in enumerate(rows, 1)]})
    for summary in (form("Mot de passe", "Tulipe-Bleue42!"), form("Confirm password", "cheval batterie agrafe"), form("Contraseña", "Tulipe-Bleue42!", place=(200, 100, 200, 24))):
        screen = parse_capture(summary)
        listed = screen.listing()
        assert "2 champ «[masqué]»" in listed and "«Se connecter»" in listed and "«12 rue de l'Exemple»" in listed and len(screen.covered()) == 1, listed
    for title, field, role in (("Mot de passe", "••••••", "edit"), ("Mot de passe", "Confirmer le mot de passe", "edit"), ("Mot de passe", "Afficher", "button"), ("Mot de passe oublié ?", "Adresse e-mail", "edit"),
                               ("Mots de passe", "Rechercher", "edit"), ("Mot de passe", "", "edit")):
        assert not parse_capture(form(title, field, role)).covered(), (title, field)


def test_no_picture_when_the_number_cannot_be_covered_in_it():
    fine = paper(("Facture", at(1)))
    assert looked(fine)[1]["image"] == "AAAA", "nothing to cover: the picture leaves as it came"
    for summary in (paper((f"Carte {CARD}", None)), paper((f"Carte {CARD}", (0, 0, 0, 0))), paper((f"Carte {CARD}", at(1)))):   # no place; a picture that cannot be read
        _, seen = looked(summary)
        assert seen["image"] == "" and "n'est donc pas joint" in seen["note"] and "Carte [masqué]" in seen["elements"]


def test_no_picture_of_hermes_own_with_a_number_in_it():
    """It shows the window alone, and the places are the screen's: nothing says where its corner is."""
    for label, left in ((f"Carte {CARD}", False), ("Facture", True)):
        text = f"capture mode=som 500x250 app=Notes\n  #1 AXButton '{label}' @ (100, 100, 200, 40)\n"
        part = {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{shot()}"}}
        d = Driver(lambda a: {"_multimodal": True, "content": [{"type": "text", "text": text}, part], "text_summary": text, "meta": {}}, POLICY,
                   platform="linux", sleep=lambda s: None)
        seen = d.look()
        assert bool(seen["image"]) is left and ("n'est donc pas joint" in seen.get("note", "")) is not left, label


def test_no_picture_when_a_windows_title_holds_the_number():
    hands = Hands(paper(("Facture", at(1))))
    hands.windows = [{"window_id": 1, "app_name": "Notes", "title": f"Compte {IBAN}"}]
    d = Driver(hands, POLICY, platform="linux", sleep=lambda s: None, snap=lambda: {"image": "AAAA", "width": 1000, "height": 500, "scale": 1})
    seen = d.look()
    assert seen["image"] == "" and "n'est donc pas joint" in seen["note"]
    shown = []
    d.show = shown.append
    d.look(), d.look()
    assert not shown, "said once"
    hands.windows = [{"window_id": 1, "app_name": "Notes", "title": "Facture"}]
    assert d.look()["image"] == "AAAA"
    hands.windows = [{"window_id": 1, "app_name": "Notes", "title": "Facture"}, {"window_id": 2, "app_name": "Mail", "title": f"Carte {CARD}"}]
    assert d.look()["image"] == "" and shown == [{"type": "notice", "what": "titled"}], "said, even for a window behind: the picture is missed for as long as it is there"


def test_no_picture_without_pillow(monkeypatch):
    image = shot()
    monkeypatch.setitem(sys.modules, "PIL", None)
    assert looked(paper((f"Carte {CARD}", at(1))), image)[1]["image"] == ""
    assert looked(paper(("Facture", at(1))), image)[1]["image"] == image


def _typed(d, text, **args):
    return d.run([{"call_id": "t", "name": "type_text", "args": {"text": text, **args}}], lambda: False)[0]["result"]


def test_a_card_given_box_after_box_is_never_completed():
    hands = Hands()
    d = driver(hands)
    assert all(_typed(d, "4242")["ok"] for _ in range(3))
    before = sum(c['action'] == 'type' for c in hands.calls)
    assert _typed(d, "4242")["refused"] and _typed(d, "4242")["refused"]   # nor when it is tried again
    assert sum(c['action'] == 'type' for c in hands.calls) == before == 3
    assert _typed(d, "Bonjour Sarah")["ok"] and _typed(d, "4242")["ok"]     # a word in between: these are other figures


def test_a_card_in_one_text_cut_by_tabs():
    assert _typed(driver(Hands()), "4242\t4242\t4242\t4242")["refused"]


def test_the_cells_of_a_sheet_are_not_a_card():
    d = driver(Hands(SUMMARY.replace("Thunderbird", "LibreOffice Calc")))
    assert all(_typed(d, "4242")["ok"] for _ in range(5))


def test_a_new_session_starts_with_no_piece():
    d = driver(Hands())
    assert all(_typed(d, "4242")["ok"] for _ in range(3))
    d.new_session()
    assert _typed(d, "4242")["ok"]
