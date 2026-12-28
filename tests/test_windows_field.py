"""Reported from a Windows 11 ARM laptop: Click to Do taken for the app."""
import json

from talaria.driver import Driver, front_window_app, is_overlay
from talaria.safety import Policy

NOTEPAD = """capture mode=ax 1000x500 app=Notepad.exe window='Sans titre'
1 interactable element(s):
  #1 Edit 'Texte' @ (10, 40, 900, 400)
"""
OVERLAY = "capture mode=ax 1000x500 app=ClickToDo.exe window=''\n0 interactable element(s):\n"


def test_shell_layers_are_not_the_app_in_front():
    assert is_overlay("ClickToDo.exe") and is_overlay("SearchHost.exe") and is_overlay("explorer.exe", "Program Manager")
    assert not is_overlay("explorer.exe", "Documents") and not is_overlay("Notepad.exe")


def test_the_window_behind_click_to_do_is_the_one_looked_at():
    calls = []

    def hands(args):
        calls.append(args)
        if args["action"] == "list_windows":
            return json.dumps({"windows": [{"app_name": "ClickToDo.exe", "title": ""},
                                           {"app_name": "Notepad.exe", "title": "Sans titre"}], "count": 2})
        if args["action"] == "capture":
            return NOTEPAD if args.get("app") == "Notepad.exe" else OVERLAY
        return json.dumps({"ok": True})

    d = Driver(hands, Policy(), platform="win32", sleep=lambda _: None, browser=lambda u: None)
    out = d.look()
    assert d.screen.app.startswith("Notepad") and out["elements"] and "note" not in out


def test_front_window_skips_off_screen_and_overlays():
    rows = {"windows": [{"app_name": "TextInputHost.exe"}, {"app_name": "Word", "off_screen": True},
                        {"app_name": "Excel", "title": "Budget"}]}
    assert front_window_app(lambda a: json.dumps(rows)) == "Excel"
    assert front_window_app(lambda a: "not json") == ""
