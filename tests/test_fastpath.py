"""Tests for narrow 4-language scroll + browser back/forward FastPath wired into `brain.serve()` and `Driver`."""

from __future__ import annotations

import json
import queue
import threading
from pathlib import Path
from types import SimpleNamespace as NS

from talaria import brain
from talaria.driver import Driver
from talaria.fastpath import END_SCROLL_STEPS, TABLE_PATH, FastPath, load_table
from talaria.safety import Policy

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "safety_adversarial_4lang.json"


def _make_driver(
    app: str,
    title: str,
    calls: list[dict],
    *,
    fail_on_call: int = 0,
    snap_called: list[bool] | None = None,
) -> Driver:
    capture = json.dumps({
        "app": app,
        "window_title": title,
        "width": 1000,
        "height": 1000,
        "elements": [{"index": 1, "role": "button", "label": "Next", "bounds": [100, 100, 60, 24]}],
    })
    count = [0]

    def _call(args: dict):
        act = args.get("action")
        if act == "capture":
            return capture
        if act == "list_windows":
            return json.dumps([{"app": app, "title": title, "active": True}])
        count[0] += 1
        if fail_on_call and count[0] == fail_on_call:
            return {"ok": False}
        calls.append(dict(args))
        return {"ok": True}

    def _snap():
        if snap_called is not None:
            snap_called.append(True)
        return {"image": "data:image/png;base64,AA=="}

    drv = Driver(_call, Policy(), snap=_snap, sleep=lambda _s: None)
    drv.platform = "win32"
    return drv


def test_table_is_compact_unique_and_100_percent_reachable():
    raw = TABLE_PATH.read_bytes()
    assert len(raw) <= 16384
    data = load_table()
    assert data["languages"] == ["fr", "en", "es", "de"]
    for key, val in data.items():
        if isinstance(val, list):
            assert len(val) == len(set(val)), f"duplicate entries in {key}"
    for bucket, phrases in data["scroll"].items():
        assert len(phrases) == len(set(phrases)), f"duplicate entries in scroll.{bucket}"

    fp = FastPath()
    for p in data["stops"]:
        assert fp.parse(p) == {"kind": "stop"}, f"unreachable stop: {p!r}"
    for p in data["back"]:
        assert fp.parse(p) == {"kind": "back"}, f"unreachable back: {p!r}"
    for p in data["forward"]:
        assert fp.parse(p) == {"kind": "forward"}, f"unreachable forward: {p!r}"
    for p in data["repeat_scroll"]:
        assert fp.parse(p) == {"kind": "repeat_scroll"}, f"unreachable repeat_scroll: {p!r}"
    for bucket, exp in (
        ("down", {"kind": "scroll", "direction": "down", "amount": 10}),
        ("up", {"kind": "scroll", "direction": "up", "amount": 10}),
        ("down_end", {"kind": "scroll", "direction": "down", "amount": 100}),
        ("up_top", {"kind": "scroll", "direction": "up", "amount": 100}),
    ):
        for p in data["scroll"][bucket]:
            assert fp.parse(p) == exp, f"unreachable scroll.{bucket}: {p!r}"


def test_comma_lead_ins_sanitization_and_boundary_guards_are_pinned():
    fp = FastPath()
    # Spoken fillers/interjections with commas work
    assert fp.parse("Non, arrête !") == {"kind": "stop"}
    assert fp.parse("Bon, descends") == {"kind": "scroll", "direction": "down", "amount": 10}
    assert fp.parse("Bon, retour") == {"kind": "back"}
    assert fp.parse("OK, scroll down, please") == {"kind": "scroll", "direction": "down", "amount": 10}
    assert fp.parse("Allez, retour") == {"kind": "back"}
    assert fp.parse("Wait, stop!") == {"kind": "stop"}
    assert fp.parse("Bueno, baja") == {"kind": "scroll", "direction": "down", "amount": 10}
    assert fp.parse("Na, scroll runter, bitte") == {"kind": "scroll", "direction": "down", "amount": 10}
    assert fp.parse("[lip smack] Tu peux descendre ?") == {"kind": "scroll", "direction": "down", "amount": 10}

    # Ambiguous replies and greetings (including wake words / fillers) must NOT parse as navigation
    for bad in (
        "Adelante", "Vale, adelante", "Avanza", "Avance", "En avant",
        "Bon retour !", "Bon retour, Talaria !", "Talaria, bon retour !", "bon retour merci",
    ):
        assert fp.parse(bad) is None, f"ambiguous phrase parsed: {bad!r}"

    # Direct mutant-pinning inputs for comma, Unicode, bracket, hard-punct, and >160-char bounds
    for bad in (
        "scroll, down", "go, back", "descends, clique sur Envoyer",
        "scroll\ndown", "scroll\u200bdown", "g\u043e back",
        "[] scroll down", "[ok] scroll down",
        "scroll. down", "go; back",
        "scroll" + (" " * 160) + "down",
    ):
        assert fp.parse(bad) is None, f"guard failed on {bad!r}"


def test_all_110_shared_4lang_adversarial_cases_never_execute_on_driver(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    cases = fixture["fastpath_rejections"]
    assert len(cases) >= 110

    fp = FastPath()
    for c in cases:
        if c.get("source", "human") != "human":
            assert fp.parse(c["text"], source=c["source"]) is None, f"source leak {c['id']}"
            continue

        backend_calls: list[dict] = []
        sent: list[dict] = []
        kept: list[tuple[str, str]] = []
        drv = _make_driver(c.get("front_app", "msedge.exe"), c.get("front_title", "Docs - Edge"), backend_calls)
        task = {
            "id": c["id"],
            "text": c["text"],
            "errand": bool(c.get("errand", False)),
            "behind": bool(c.get("behind", False)),
        }
        res = fp.instead(task, drv, lambda: False, sent.append, lambda a, b: kept.append((a, b)))
        assert backend_calls == [], f"UNSAFE EXECUTION {c['id']} [{c['category']}] {c['text']!r} -> {backend_calls}"
        if c["category"] == "blocked_front":
            assert res is None
            done_msgs = [m for m in sent if m["type"] == "done"]
            assert done_msgs and "fenêtre protégée" in done_msgs[-1]["text"]
            assert kept and "fenêtre protégée" in kept[-1][1]
        else:
            assert res is task and sent == [] and kept == []


def test_driver_delegation_browser_scope_repeat_bounds_lifecycle_and_partial_failure(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    now = [10.0]
    fp = FastPath(clock=lambda: now[0])
    calls: list[dict] = []
    snaps: list[bool] = []
    sent: list[dict] = []
    kept: list[tuple[str, str]] = []
    drv_web = _make_driver("msedge.exe", "Python Docs - Edge", calls, snap_called=snaps)

    # Normal scroll down emits action + result + quiet done, records kept, takes 0 screenshots
    assert fp.instead({"id": "t1", "text": "descends"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is None
    assert calls == [{"action": "scroll", "direction": "down", "amount": 10}]
    assert snaps == [] and kept[-1] == ("descends", "scroll down")
    assert [m["type"] for m in sent] == ["action", "result", "done"]
    assert sent[-1] == {"type": "done", "id": "t1", "text": "", "quiet": True}

    # Stale post-network-gap `driver.waited=True` with changed window MUST still succeed cleanly (never hang!)
    drv_web.waited = True
    drv_web.shown = type(drv_web.screen)(app="msedge.exe", title="Old Page - Edge")
    sent.clear()
    assert fp.instead({"id": "tw", "text": "descends"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is None
    assert sent[-1] == {"type": "done", "id": "tw", "text": "", "quiet": True} and drv_web.waited is False

    # Repeat within 10 s on same (app, title) works; blocked on app/title change, clock rollback, or >10 s
    now[0] = 14.0
    assert fp.instead({"id": "t2", "text": "encore"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is None
    assert len(calls) == 3

    drv_other_app = _make_driver("Notepad.exe", "Python Docs - Edge", calls)
    drv_other_title = _make_driver("msedge.exe", "Other Page - Edge", calls)
    now[0] = 15.0
    assert fp.instead({"id": "ta", "text": "encore"}, drv_other_app, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is not None
    assert fp.instead({"id": "tb", "text": "descends"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is None
    assert fp.instead({"id": "tc", "text": "encore"}, drv_other_title, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is not None
    assert fp.instead({"id": "td", "text": "descends"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is None
    now[0] = 14.0
    assert fp.instead({"id": "te", "text": "encore"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is not None
    now[0] = 20.0
    assert fp.instead({"id": "tf", "text": "descends"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is None
    now[0] = 31.0
    assert fp.instead({"id": "tg", "text": "encore"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is not None

    # Task carrying an image or expanded said!=text choice defers independently (even with answering_question=False)
    now[0] = 40.0
    assert fp.instead({"id": "th", "text": "descends"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is None
    img_task = {"id": "ti", "text": "descends", "image": "data:image/png;base64,AA=="}
    assert fp.instead(img_task, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is img_task
    assert fp.instead({"id": "tj", "text": "encore"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is not None

    choice_task = {"id": "tch", "text": "retour (2. Retour)", "said": "retour"}
    assert fp.instead(choice_task, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b)), answering_question=False) is choice_task

    # Back/forward runs in browser executables ONLY — non-browser apps (even with browser names in title!) defer
    calls.clear()
    assert fp.instead({"id": "t5", "text": "page précédente"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is None
    assert fp.instead({"id": "t6", "text": "go forward"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is None
    assert calls == [{"action": "key", "keys": "alt+left"}, {"action": "key", "keys": "alt+right"}]
    assert fp.instead({"id": "tk", "text": "encore"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is not None

    for app_name, title in (
        ("Code.exe", "index.js - chrome - Visual Studio Code"),
        ("WindowsTerminal.exe", "PowerShell"),
        ("OUTLOOK.EXE", "FW: Microsoft Edge - Message (HTML)"),
        ("Notepad.exe", "Python Docs - Edge"),
        ("explorer.exe", "Supprimer ces fichiers ?"),
    ):
        for phrase in ("retour", "go forward"):
            non_web_calls: list[dict] = []
            drv_app = _make_driver(app_name, title, non_web_calls)
            t_nav = {"id": f"nw-{app_name}-{phrase}", "text": phrase}
            assert fp.instead(t_nav, drv_app, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is t_nav
            assert non_web_calls == [], f"{phrase} fired on non-browser {app_name} ({title})"

    # End-of-page scroll: full 6-step success vs partial step-2 failure (localized message, never literal 'None')
    calls.clear()
    assert fp.instead({"id": "t4", "text": "va tout en bas"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is None
    assert len(calls) == END_SCROLL_STEPS

    partial_calls: list[dict] = []
    partial_sent: list[dict] = []
    drv_partial = _make_driver("msedge.exe", "Python Docs - Edge", partial_calls, fail_on_call=2)
    assert fp.instead({"id": "tp", "text": "va tout en bas"}, drv_partial, lambda: False, partial_sent.append, lambda a, b: kept.append((a, b))) is None
    assert len(partial_calls) == 1
    assert partial_sent[-1]["type"] == "done" and not partial_sent[-1].get("quiet")
    assert "finir de défiler" in partial_sent[-1]["text"] and partial_sent[-1]["text"] != "None"
    assert fp.instead({"id": "tp2", "text": "encore"}, drv_web, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is not None

    # Step-1 failure defers cleanly to brain
    f1_calls: list[dict] = []
    drv_f1 = _make_driver("msedge.exe", "Python Docs - Edge", f1_calls, fail_on_call=1)
    t_f1 = {"id": "tf1", "text": "descends"}
    assert fp.instead(t_f1, drv_f1, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is t_f1


def test_brain_serve_scroll_back_fortuneo_questions_session_reset_and_real_hermes_asks_timeout(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    lines: queue.Queue = queue.Queue()
    out: queue.Queue = queue.Queue()
    model_calls: list[list] = []
    backend_calls: list[dict] = []
    front = {"app": "msedge.exe", "title": "Wikipedia - Edge"}

    # Use valid `finish` schema (`text`, NOT `say`!) to verify every question shape matches companion `isQuestion`.
    questions = iter([
        "« Suite ou retour ? »",
        "Suite ou retour ？",
        "Les deux sont possibles.\nSuite ou retour ?",
    ])

    def _cua(args: dict):
        act = args.get("action")
        if act == "capture":
            return json.dumps({
                "app": front["app"],
                "window_title": front["title"],
                "width": 1000,
                "height": 1000,
                "elements": [{"index": 1, "role": "button", "label": "Next", "bounds": [100, 100, 60, 24]}],
            })
        if act == "list_windows":
            return json.dumps([{"app": front["app"], "title": front["title"], "active": True}])
        backend_calls.append(dict(args))
        return {"ok": True}

    def _complete(messages, _tools, *_):
        model_calls.append(messages)
        user_text = str(messages[-1].get("content") or "")
        if "Clique sur Oui" in user_text:
            q = next(questions)
            return NS(content="", tool_calls=[NS(id="cq", function=NS(name="finish", arguments=json.dumps({"text": q})))])
        return NS(content="", tool_calls=[NS(id="cx", function=NS(name="finish", arguments=json.dumps({"text": "Compris."})))])

    class _Out:
        write = staticmethod(lambda text: out.put(json.loads(text)))
        flush = staticmethod(lambda: None)

    drv = Driver(_cua, Policy(), sleep=lambda _s: None)
    drv.platform = "win32"

    th = threading.Thread(
        target=brain.serve,
        args=(lambda _k, d: d,),
        daemon=True,
        kwargs=dict(stdin=iter(lines.get, None), stdout=_Out(), complete=_complete, driver=drv, drive=True),
    )
    th.start()

    def _wait(kind: str) -> dict:
        while True:
            msg = out.get(timeout=5)
            if msg["type"] == kind:
                return msg

    try:
        _wait("ready")
        # 1. Scroll down + back run in browser with ZERO model calls
        lines.put(json.dumps({"type": "task", "id": "f1", "session": "s1", "text": "descends"}))
        assert _wait("done")["quiet"] is True

        # Session change (s1 -> s2) clears repeat scroll state so "encore" in s2 goes to the brain!
        lines.put(json.dumps({"type": "task", "id": "fs2", "session": "s2", "text": "encore"}))
        done_s2 = _wait("done")
        assert done_s2["id"] == "fs2" and len(model_calls) == 1

        model_calls.clear()
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "f2", "session": "s2", "text": "retour"}))
        assert _wait("done")["quiet"] is True
        assert model_calls == [] and backend_calls == [{"action": "key", "keys": "alt+left"}]

        # 2. Protected bank window ("Fortuneo - Mes comptes") gives localized French refusal, 0 backend & 0 model calls
        front["title"] = "Fortuneo - Mes comptes - Edge"
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "f3", "session": "s2", "text": "descends"}))
        done3 = _wait("done")
        assert done3["id"] == "f3" and "fenêtre protégée" in done3["text"]
        assert backend_calls == [] and model_calls == []

        # 3. Plain "retour" after EACH companion question shape (« ... ? », full-width ？, multiline) MUST reach the brain!
        front["title"] = "Wikipedia - Edge"
        for idx, expected_sub in enumerate(("« Suite ou retour ? »", "Suite ou retour ？", "Suite ou retour ?"), 1):
            lines.put(json.dumps({"type": "task", "id": f"q{idx}", "session": "s2", "text": "Clique sur Oui"}))
            dq = _wait("done")
            assert expected_sub in dq["text"]
            before_mc = len(model_calls)
            lines.put(json.dumps({"type": "task", "id": f"a{idx}", "session": "s2", "text": "retour"}))
            da = _wait("done")
            assert da["id"] == f"a{idx}" and len(model_calls) > before_mc and backend_calls == []

        # 4. Real Driver.hermes_asks timeout exercises countdown -> result(ok=False) -> done(ended=True) with 0 model calls
        now_t = [0.0]
        real_events: list[dict] = []

        def _adv_sleep(_s: float) -> None:
            now_t[0] += 35.0

        def _approval_cua(args: dict):
            act = args.get("action")
            if act == "capture":
                return json.dumps({
                    "app": "msedge.exe",
                    "window_title": "Wikipedia - Edge",
                    "width": 1000,
                    "height": 1000,
                    "elements": [{"index": 1, "role": "button", "label": "Next", "bounds": [100, 100, 60, 24]}],
                })
            if act == "list_windows":
                return json.dumps([{"app": "msedge.exe", "title": "Wikipedia - Edge", "active": True}])
            # Trigger real Driver.hermes_asks approval path and let it time out without yes
            drv_real.hermes_asks("Scroll?", lambda: False)
            return {"ok": True}

        drv_real = Driver(_approval_cua, Policy(), show=real_events.append, clock=lambda: now_t[0], sleep=_adv_sleep)
        drv_real.platform = "win32"
        kept_end: list[tuple[str, str]] = []
        assert FastPath().instead({"id": "fe", "text": "descends"}, drv_real, lambda: False, real_events.append, lambda a, b: kept_end.append((a, b))) is None
        types = [e["type"] for e in real_events]
        assert types == ["action", "countdown", "result", "done"]
        assert real_events[2]["ok"] is False
        assert real_events[3]["ended"] is True and real_events[3]["text"]
        assert kept_end and kept_end[-1][1] == real_events[3]["text"]
    finally:
        lines.put(None)
        th.join(5)
        assert not th.is_alive()
