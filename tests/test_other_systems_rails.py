"""Windows and Linux: what is hidden, refused or counted down there, as on the Mac."""
import json

import pytest

import talaria.driver as module
from talaria.driver import Driver
from talaria.safety import Policy

BOX = (10, 10, 80, 30)
CHAT = "Bonjour Paul,\nD'accord pour demain.\nCamille"


def make(app, title="", controls=(), **kw):
    """A driver in front of one window. Returns it with the calls that left, what the app was shown, and the look."""
    calls, shown, clock = [], [], {"t": 0.0}

    def hands(args):
        calls.append(args)
        if args["action"] != "capture":
            return json.dumps({"ok": True})
        return json.dumps({"mode": "ax", "width": 1000, "height": 500, "app": app, "window_title": title, "elements": [
            {"index": i, "role": role, "label": label, "bounds": list(box)} for i, role, label, box in controls]})
    kw.setdefault("snap", lambda: {"image": "AAAA", "mime": "image/jpeg", "width": 1000, "height": 500, "scale": 1})
    d = Driver(hands, Policy(), platform="linux", show=shown.append, browser=lambda url: None,
               sleep=lambda s: clock.__setitem__("t", clock["t"] + s), clock=lambda: clock["t"], **kw)
    seen = d.look()
    calls.clear()
    return d, calls, shown, seen


def run(d, *steps):
    out = d.run([{"call_id": str(i), "name": name, "args": args} for i, (name, args) in enumerate(steps)], lambda: False)
    return [r["result"] for r in out]


def countdowns(shown):
    return [m for m in shown if m["type"] == "countdown"]


FIELD = [(1, "Edit", "Message", BOX)]


@pytest.fixture
def clipboard(monkeypatch):
    """A clipboard in memory, and the give-back run by hand."""
    state = {"text": "ce que j'avais copié", "later": []}

    class Later:
        def __init__(self, seconds, then, args=()):
            state["later"].append(lambda: then(*args))

        def start(self):
            pass
    monkeypatch.setattr(module, "_copy", lambda text: state.__setitem__("text", text) or True)
    monkeypatch.setattr(module, "_clipboard", lambda: state["text"], raising=False)
    monkeypatch.setattr(module.threading, "Timer", Later)
    return state


# ── Several lines ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("app,title", [("WhatsApp", "WhatsApp"), ("chrome", "(3) WhatsApp - Google Chrome"), ("Word", "Lettre")])
def test_several_lines_are_pasted_never_typed_with_a_return_between_them(clipboard, app, title):
    d, calls, shown, _ = make(app, title, FIELD)
    assert run(d, ("type_text", {"text": CHAT}))[0]["ok"]
    assert calls == [{"action": "key", "keys": "ctrl+v"}] and clipboard["text"] == CHAT


@pytest.mark.parametrize("app,title", [("WhatsApp.Root", ""), ("ms-teams.exe", "Chat | Paul | Microsoft Teams"),
                                       ("firefox", "(3) WhatsApp — Mozilla Firefox"),
                                       ("chrome", "general (Canal) - Atelier - Slack - Google Chrome")])
def test_with_no_clipboard_a_chat_gets_one_line_that_nothing_sends(monkeypatch, app, title):
    monkeypatch.setattr(module, "_copy", lambda text: False)
    d, calls, shown, _ = make(app, title, FIELD)
    assert run(d, ("type_text", {"text": CHAT}))[0]["ok"]
    assert calls == [{"action": "type", "text": "Bonjour Paul, D'accord pour demain. Camille"}]


def test_a_terminal_takes_no_ctrl_v_so_its_lines_are_typed(clipboard):
    d, calls, *_ = make("gnome-terminal-server", "Terminal", [])
    run(d, ("type_text", {"text": "cd /tmp\nls"}))
    assert calls == [{"action": "type", "text": "cd /tmp\nls"}]


def test_what_the_user_had_copied_comes_back_after_the_last_paste(clipboard):
    d, *_ = make("WhatsApp", "", FIELD)
    run(d, ("type_text", {"text": "a\nb"}), ("type_text", {"text": "c\nd"}))
    first, last = clipboard["later"]
    first()
    assert clipboard["text"] == "c\nd"   # the second paste may still be read by its app
    last()
    assert clipboard["text"] == "ce que j'avais copié"


def test_what_the_user_copies_meanwhile_is_kept(clipboard):
    d, *_ = make("WhatsApp", "", FIELD)
    run(d, ("type_text", {"text": "a\nb"}))
    clipboard["text"] = "copié entre-temps"
    clipboard["later"][0]()
    assert clipboard["text"] == "copié entre-temps"


def test_the_windows_clipboard_is_read_as_utf8_without_flashing_a_console(monkeypatch):
    seen = []

    def fake_run(command, **kw):
        seen.append((command, kw))
        return type("Done", (), {"returncode": 0, "stdout": "café €\r\nligne 2".encode()})
    monkeypatch.setattr(module.sys, "platform", "win32")
    monkeypatch.setattr(module.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    monkeypatch.setattr(module.subprocess, "run", fake_run)
    assert module._clipboard() == "café €\nligne 2"
    assert seen[0][1]["creationflags"] == 0x08000000 and "UTF8Encoding" in seen[0][0][-1]
