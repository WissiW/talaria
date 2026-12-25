"""Tests for narrow 4-language scroll + browser back/forward FastPath wired into `brain.serve()` and `Driver`."""

from __future__ import annotations

import json
import queue
import threading
from pathlib import Path
from types import SimpleNamespace as NS

from talaria import brain
from talaria.driver import Driver
from talaria.fastpath import END_SCROLL_STEPS, TABLE_PATH, FastPath, is_question, load_table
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
            return json.dumps({"windows": [{"window_id": 1, "app_name": app, "title": title, "z_index": 1}]})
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

    # Direct mutant-pinning inputs for comma, Unicode, bracket, hard-punct, >160-char bounds, and dotted-I noise drift
    for bad in (
        "scroll, down", "go, back", "descends, clique sur Envoyer",
        "scroll\ndown", "scroll\u200bdown", "g\u043e back",
        "[] scroll down", "[ok] scroll down",
        "scroll. down", "go; back",
        "scroll" + (" " * 160) + "down",
        "\u0130" * 10 + "[cough] scroll down",
    ):
        assert fp.parse(bad) is None, f"guard failed on {bad!r}"

    # ECMAScript whitespace parity with companion words.js isQuestion() (U+FEFF matches, U+0085 does not)
    assert is_question("Which?\ufeff") is True
    assert is_question("Which?\u0085") is False
    assert is_question("Pick one.", [{"title": "A"}, {"title": "B"}]) is True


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
        ("Razer Chroma.exe", "Lighting"),
        ("chromatic", "Tuner"),
        ("msedgewebview2.exe", "Embedded"),
        ("electron.exe", "Talaria overlay"),
    ):
        for phrase in ("retour", "go forward"):
            non_web_calls: list[dict] = []
            drv_app = _make_driver(app_name, title, non_web_calls)
            t_nav = {"id": f"nw-{app_name}-{phrase}", "text": phrase}
            assert fp.instead(t_nav, drv_app, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is t_nav
            assert non_web_calls == [], f"{phrase} fired on non-browser {app_name} ({title})"

    # Companion's own windows ("Talaria overlay") never receive scroll either
    own_calls: list[dict] = []
    drv_own = _make_driver("electron.exe", "Talaria overlay", own_calls)
    t_own = {"id": "own-scroll", "text": "descends"}
    assert fp.instead(t_own, drv_own, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is t_own
    assert own_calls == []

    # Exact browser aliases (Windows/Linux) succeed for back/forward
    for browser_app in ("firefox-esr", "Google Chrome", "brave-browser"):
        b_calls: list[dict] = []
        drv_b = _make_driver(browser_app, "Docs", b_calls)
        assert fp.instead({"id": f"ok-{browser_app}", "text": "go back"}, drv_b, lambda: False, sent.append, lambda a, b: kept.append((a, b))) is None
        assert b_calls == [{"action": "key", "keys": "alt+left"}]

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
            return json.dumps({"windows": [{"window_id": 1, "app_name": front["app"], "title": front["title"], "z_index": 1}]})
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
    finally:
        lines.put(None)
        th.join(5)
        assert not th.is_alive()


def test_fastpath_hermes_asks_timeout_emits_countdown_result_done(monkeypatch):
    """Real Driver.hermes_asks timeout exercises countdown -> result(ok=False) -> done(ended=True) with 0 model calls."""
    monkeypatch.setenv("TALARIA_LANG", "fr")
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
            return json.dumps({"windows": [{"window_id": 1, "app_name": "msedge.exe", "title": "Wikipedia - Edge", "z_index": 1}]})
        # Trigger real Driver.hermes_asks approval path using the production signature and let it time out without yes
        drv_real.hermes_asks("computer_use: scroll", "Scroll?", allow_session=True)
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


def test_fastpath_recapture_and_hidden_drift_never_dispatches_to_wrong_window(monkeypatch):
    """Driver refreshes (_renumber / hidden screen) and capture-time handoff mismatches must never dispatch input to a drifted window."""
    monkeypatch.setenv("TALARIA_LANG", "fr")

    # 1. First-session approval recapture drift: initial capture sees Edge, _renumber sees Notepad -> 0 inputs on Notepad!
    dispatched: list[dict] = []
    captures = iter([
        {"app": "msedge.exe", "window_title": "Docs - Edge"},
        {"app": "Notepad.exe", "window_title": "Notes.txt - Notepad"},
    ])
    events: list[dict] = []

    def _drift_cua(args: dict):
        act = args.get("action")
        if act == "capture":
            c = next(captures)
            return json.dumps({
                **c, "width": 1000, "height": 1000,
                "elements": [{"index": 1, "role": "button", "label": "Next", "bounds": [100, 100, 60, 24]}],
            })
        if act == "list_windows":
            return json.dumps({"windows": [{"window_id": 1, "app_name": "Notepad.exe", "title": "Notes.txt - Notepad", "z_index": 1}]})
        dispatched.append(dict(args))
        return {"ok": True}

    drv = Driver(_drift_cua, Policy(), show=events.append, sleep=lambda _s: None)
    drv.platform = "win32"
    drv.new_session()  # sets _allowed = False so Driver.call invokes _renumber before input
    kept: list[tuple[str, str]] = []
    assert FastPath().instead({"id": "dr1", "text": "go back"}, drv, lambda: False, events.append, lambda a, b: kept.append((a, b))) is None
    assert dispatched == []
    done = [e for e in events if e["type"] == "done"]
    assert done and done[-1].get("ended") is True

    # 2. Protected Edge -> TextInputHost transition: immediate hidden refusal prevents Driver.step refresh and dispatches 0 inputs.
    dispatched2: list[dict] = []
    captures2 = iter([
        {"app": "msedge.exe", "window_title": "Fortuneo - Mes comptes - Edge"},
        {"app": "TextInputHost.exe", "window_title": ""},
    ])
    events2: list[dict] = []

    def _hidden_drift_cua(args: dict):
        act = args.get("action")
        if act == "capture":
            c = next(captures2)
            return json.dumps({**c, "width": 1000, "height": 1000, "elements": []})
        if act == "list_windows":
            return json.dumps({"windows": [{"window_id": 1, "app_name": "TextInputHost.exe", "title": "", "z_index": 1}]})
        dispatched2.append(dict(args))
        return {"ok": True}

    drv2 = Driver(_hidden_drift_cua, Policy(), show=events2.append, sleep=lambda _s: None)
    drv2.platform = "win32"
    kept2: list[tuple[str, str]] = []
    assert FastPath().instead({"id": "dr2", "text": "go back"}, drv2, lambda: False, events2.append, lambda a, b: kept2.append((a, b))) is None
    assert dispatched2 == []
    done2 = [e for e in events2 if e["type"] == "done"]
    assert done2 and "fenêtre protégée" in done2[-1]["text"]

    # 3. Bubble handoff capture mismatch: confirmed Page A, captured Page B -> window_gone, 0 inputs on Page B.
    dispatched3: list[dict] = []
    events3: list[dict] = []
    drv3 = _make_driver("msedge.exe", "Page B - Edge", dispatched3)
    assert FastPath().instead(
        {"id": "dr3", "text": "descends", "window": {"app": "msedge.exe", "title": "Page A - Edge"}},
        drv3, lambda: False, events3.append, lambda a, b: None,
    ) is None
    assert dispatched3 == []
    assert events3[-1]["type"] == "done" and events3[-1]["text"] == brain.SPOKEN["window_gone"]["fr"]


def test_serve_fastpath_bubble_isolation_and_handoff(monkeypatch):
    """v0.18.0 background bubble (`behind`) turns never clobber capsule question state, and handoffs respect `before` and `window`."""
    monkeypatch.setenv("TALARIA_LANG", "fr")
    lines: queue.Queue = queue.Queue()
    out: queue.Queue = queue.Queue()
    model_calls: list[list] = []
    backend_calls: list[dict] = []
    front = {"app": "msedge.exe", "title": "Wikipedia - Edge"}

    replies = iter([
        NS(content="", tool_calls=[NS(id="q1", function=NS(name="finish", arguments=json.dumps({"text": "Suite ou retour ?"})))]),
        NS(content="Vingt heures.", tool_calls=[]),
        NS(content="", tool_calls=[NS(id="a1", function=NS(name="finish", arguments=json.dumps({"text": "Compris."})))],),
        NS(content="Tu veux ouvrir le lien ?", tool_calls=[]),
        NS(content="", tool_calls=[NS(id="b1", function=NS(name="finish", arguments=json.dumps({"text": "Choix pris."})))],),
        NS(content="", tool_calls=[NS(id="b2", function=NS(name="finish", arguments=json.dumps({"text": "Encore quoi ?"})))],),
        NS(content="", tool_calls=[NS(id="b3", function=NS(name="finish", arguments=json.dumps({"text": "Toujours pas."})))],),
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
            return json.dumps({"windows": [{"window_id": 1, "app_name": front["app"], "title": front["title"], "z_index": 1}]})
        backend_calls.append(dict(args))
        return {"ok": True}

    def _complete(messages, _tools, *_):
        model_calls.append(messages)
        return next(replies)

    class _Out:
        write = staticmethod(lambda text: out.put(json.loads(text)))
        flush = staticmethod(lambda: None)

    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])
    monkeypatch.setattr(brain, "profile_memory", lambda: "")
    monkeypatch.setattr(brain, "thread", lambda _setting: "")
    drv = Driver(_cua, Policy(), sleep=lambda _s: None)
    drv.platform = "win32"

    th = threading.Thread(
        target=brain.serve,
        args=(lambda _k, d: d,),
        daemon=True,
        kwargs=dict(
            stdin=iter(lines.get, None),
            stdout=_Out(),
            complete=_complete,
            dispatch=lambda _n, _a: {"ok": True},
            driver=drv,
            drive=True,
        ),
    )
    th.start()

    def _wait(kind: str, task_id: str | None = None) -> dict:
        while True:
            msg = out.get(timeout=5)
            if msg["type"] == kind and (task_id is None or msg.get("id") == task_id):
                return msg

    try:
        ready = _wait("ready")
        assert ready.get("behind") is True and ready.get("drive") is True

        # 1. Capsule asks a question -> bubble answers a non-question -> capsule reply "retour" MUST still reach the brain!
        lines.put(json.dumps({"type": "task", "id": "c1", "session": "s1", "text": "Que faire"}))
        assert "Suite ou retour ?" in _wait("done", "c1")["text"]
        lines.put(json.dumps({"type": "task", "id": "behind-1", "behind": True, "text": "Quelle heure est-il ?"}))
        assert "Vingt heures." in _wait("done", "behind-1")["text"]
        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "c2", "session": "s1", "text": "retour"}))
        assert _wait("done", "c2")["text"] == "Compris."
        assert len(model_calls) == mc_before + 1 and backend_calls == []

        # 2. Bubble asks a question -> capsule "descends" MUST NOT be blocked by the bubble's question!
        lines.put(json.dumps({"type": "task", "id": "behind-2", "behind": True, "text": "Parle du lien"}))
        assert "?" in _wait("done", "behind-2")["text"]
        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "c3", "session": "s1", "text": "descends"}))
        assert _wait("done", "c3")["quiet"] is True
        assert len(model_calls) == mc_before and len(backend_calls) == 1

        # 3. Bubble handoff with non-empty `before` (even numbered choices without '?') yields to brain, never hijacks "retour".
        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({
            "type": "task", "id": "h1", "session": "s1", "text": "retour",
            "window": dict(front),
            "before": {"said": "Choisis", "asked": "Choisis :\n1. Retour\n2. Continuer", "personal": False},
        }))
        assert _wait("done", "h1")["text"] == "Choix pris."
        assert len(model_calls) == mc_before + 1 and backend_calls == []

        # 4. Bubble handoff with matching `window` and NO `before` clears prior scroll memory ("encore" goes to brain),
        #    and resets any waiting capsule question (h2 leaves '?' pending -> h3 still runs via FastPath with 0 model calls).
        lines.put(json.dumps({"type": "task", "id": "c4", "session": "s1", "text": "descends"}))
        assert _wait("done", "c4")["quiet"] is True
        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "h2", "session": "s1", "text": "encore", "window": dict(front)}))
        h2_done = _wait("done", "h2")
        assert h2_done["text"] == "Encore quoi ?" and "?" in h2_done["text"]
        assert len(model_calls) == mc_before + 1 and backend_calls == []

        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "h3", "session": "s1", "text": "descends", "window": dict(front)}))
        assert _wait("done", "h3")["quiet"] is True
        assert len(model_calls) == mc_before and len(backend_calls) == 1

        # 5. Bubble handoff with wrong `window` returns window_gone (0 model & 0 backend calls) and clears _last_scroll.
        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({
            "type": "task", "id": "h4", "session": "s1", "text": "descends",
            "window": {"app": "Thunderbird", "title": "Inbox"},
        }))
        assert _wait("done", "h4")["text"] == brain.SPOKEN["window_gone"]["fr"]
        assert len(model_calls) == mc_before and backend_calls == []
        lines.put(json.dumps({"type": "task", "id": "c5", "session": "s1", "text": "encore"}))
        assert _wait("done", "c5")["text"] == "Toujours pas."
        assert len(model_calls) == mc_before + 1 and backend_calls == []
    finally:
        lines.put(None)
        th.join(5)
        assert not th.is_alive()


def test_serve_pending_question_guards_pin_announce_choices_quiet_session_error_and_window_gone(monkeypatch):
    """Independently pins every pending_question transition in brain._serve()."""
    monkeypatch.setenv("TALARIA_LANG", "fr")
    lines: queue.Queue = queue.Queue()
    out: queue.Queue = queue.Queue()
    model_calls: list[list] = []
    backend_calls: list[dict] = []
    front = {"app": "msedge.exe", "title": "Wikipedia - Edge"}
    announce_cb: list = []

    def _fake_agent_runner(cb):
        announce_cb.append(cb)
        runner = lambda _order: {"ok": True}
        runner.stop = lambda: None
        runner.busy = lambda: False
        return runner

    import sys
    from talaria import gestures
    from tests.test_sound import Device

    monkeypatch.setitem(gestures.PROVEN, sys.platform, ("sound",))
    monkeypatch.setattr(brain, "agent_runner", _fake_agent_runner)
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])
    monkeypatch.setattr(brain, "profile_memory", lambda: "")
    monkeypatch.setattr(brain, "thread", lambda _setting: "")

    replies = iter([
        # 1. finish with non-'?' text + 2 choices -> pending_question becomes True
        NS(content="", tool_calls=[NS(id="ch1", function=NS(name="finish", arguments=json.dumps({
            "text": "Choisis une option.",
            "choices": [{"title": "Retour"}, {"title": "Continuer"}],
        })))]),
        # 2. answer "retour" after choices + quiet gesture + window_gone -> still reaches brain!
        NS(content="", tool_calls=[NS(id="ch2", function=NS(name="finish", arguments=json.dumps({"text": "Option prise."})))]),
        # 3. reply to agent announce question -> reaches brain!
        NS(content="", tool_calls=[NS(id="an1", function=NS(name="finish", arguments=json.dumps({"text": "Agent répondu."})))]),
        # 4. question in s1 before session switch to s2
        NS(content="", tool_calls=[NS(id="ss1", function=NS(name="finish", arguments=json.dumps({"text": "Continuer ?"})))]),
        # 5. question before foreground error
        NS(content="", tool_calls=[NS(id="er1", function=NS(name="finish", arguments=json.dumps({"text": "Tu confirmes ?"})))]),
        # 6. foreground error raises RuntimeError
        RuntimeError("boom"),
        # 7. post-fresh "encore" must reach model
        NS(content="", tool_calls=[NS(id="fr1", function=NS(name="finish", arguments=json.dumps({"text": "Rien à répéter."})))]),
        # 8. question before second fresh
        NS(content="", tool_calls=[NS(id="fr2", function=NS(name="finish", arguments=json.dumps({"text": "On continue ?"})))]),
        # 9. explicit non-human source="screen" reaches model
        NS(content="", tool_calls=[NS(id="sc1", function=NS(name="finish", arguments=json.dumps({"text": "Vu."})))])
    ])

    def _cua(args: dict):
        act = args.get("action")
        if act == "capture":
            return json.dumps({
                "app": front["app"], "window_title": front["title"],
                "width": 1000, "height": 1000,
                "elements": [{"index": 1, "role": "button", "label": "Next", "bounds": [100, 100, 60, 24]}],
            })
        if act == "list_windows":
            return json.dumps({"windows": [{"window_id": 1, "app_name": front["app"], "title": front["title"], "z_index": 1}]})
        backend_calls.append(dict(args))
        return {"ok": True}

    def _complete(messages, _tools, *_):
        model_calls.append(messages)
        nxt = next(replies)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    class _Out:
        write = staticmethod(lambda text: out.put(json.loads(text)))
        flush = staticmethod(lambda: None)

    drv = Driver(_cua, Policy(), sleep=lambda _s: None)
    drv.platform = "win32"

    th = threading.Thread(
        target=brain.serve,
        args=(lambda _k, d: d,),
        daemon=True,
        kwargs=dict(
            stdin=iter(lines.get, None),
            stdout=_Out(),
            complete=_complete,
            dispatch=lambda _n, _a: {"ok": True},
            driver=drv,
            drive=True,
            sound=Device(),
        ),
    )
    th.start()

    def _wait(kind: str, task_id: str | None = None) -> dict:
        while True:
            msg = out.get(timeout=5)
            if msg["type"] == kind and (task_id is None or msg.get("id") == task_id):
                return msg

    try:
        _wait("ready")

        # A. Structured choices (without '?') set pending_question; quiet sound gesture AND failed window_gone preserve it.
        lines.put(json.dumps({"type": "task", "id": "p1", "session": "s1", "text": "Montre les choix"}))
        d1 = _wait("done", "p1")
        assert d1.get("choices") and "?" not in d1["text"]
        lines.put(json.dumps({"type": "task", "id": "g1", "session": "s1", "text": "monte le son"}))
        dg = _wait("done", "g1")
        assert dg.get("quiet") is True
        lines.put(json.dumps({"type": "task", "id": "wg1", "session": "s1", "text": "descends", "window": {"app": "Other", "title": "Gone"}}))
        assert _wait("done", "wg1")["text"] == brain.SPOKEN["window_gone"]["fr"]
        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "p2", "session": "s1", "text": "retour"}))
        assert _wait("done", "p2")["text"] == "Option prise."
        assert len(model_calls) == mc_before + 1 and backend_calls == []

        # B. Agent announce ending in '?' sets pending_question -> "retour" routes to brain (0 backend calls).
        announce_cb[0]({"type": "announce", "task": "check", "text": "Veux-tu la suite ou le retour ?"})
        assert _wait("announce")["text"].endswith("?")
        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "p3", "session": "s1", "text": "retour"}))
        assert _wait("done", "p3")["text"] == "Agent répondu."
        assert len(model_calls) == mc_before + 1 and backend_calls == []

        # C. Session change (s1 -> s2) clears pending_question -> "descends" takes FastPath with 0 model calls.
        lines.put(json.dumps({"type": "task", "id": "p4", "session": "s1", "text": "Et ensuite"}))
        assert "?" in _wait("done", "p4")["text"]
        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "p5", "session": "s2", "text": "descends"}))
        assert _wait("done", "p5")["quiet"] is True
        assert len(model_calls) == mc_before and len(backend_calls) == 1

        # D. Foreground error clears stale pending_question -> next "descends" takes FastPath with 0 model calls.
        lines.put(json.dumps({"type": "task", "id": "p6", "session": "s2", "text": "Pose une question"}))
        assert "?" in _wait("done", "p6")["text"]
        lines.put(json.dumps({"type": "task", "id": "p7", "session": "s2", "text": "oui"}))
        assert _wait("error", "p7")["type"] == "error"
        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "p8", "session": "s2", "text": "descends"}))
        assert _wait("done", "p8")["quiet"] is True
        assert len(model_calls) == mc_before and len(backend_calls) == 1

        # E. fresh clears both pending_question and scroll repeat window even when session ID is unchanged.
        lines.put(json.dumps({"type": "task", "id": "p9", "session": "s2", "text": "descends"}))
        assert _wait("done", "p9")["quiet"] is True
        lines.put(json.dumps({"type": "fresh"}))
        assert _wait("ready")["type"] == "ready"
        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "p10", "session": "s2", "text": "encore"}))
        assert _wait("done", "p10")["type"] == "done"
        assert len(model_calls) == mc_before + 1 and backend_calls == []

        lines.put(json.dumps({"type": "task", "id": "p11", "session": "s2", "text": "Pose une question"}))
        assert "?" in _wait("done", "p11")["text"]
        lines.put(json.dumps({"type": "fresh"}))
        assert _wait("ready")["type"] == "ready"
        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "p12", "session": "s2", "text": "retour"}))
        assert _wait("done", "p12")["quiet"] is True
        assert len(model_calls) == mc_before and len(backend_calls) == 1

        # F. Explicit non-human task sources (screen/tool) bypass FastPath and reach the model.
        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "p13", "session": "s2", "source": "screen", "text": "descends"}))
        assert _wait("done", "p13")["type"] == "done"
        assert len(model_calls) == mc_before + 1 and backend_calls == []
    finally:
        lines.put(None)
        th.join(5)
        assert not th.is_alive()


def test_serve_pending_question_serialized_with_stdout_lock(monkeypatch):
    """Concurrent announce(question) and foreground done must serialize wire order with pending_question."""
    import time
    from talaria import brain
    from talaria.driver import Driver, Policy

    backend_calls = []

    def fake_backend(args):
        if args.get("action") == "capture":
            return json.dumps({
                "app": "msedge.exe", "window_title": "Docs",
                "width": 1000, "height": 1000,
                "elements": [{"index": 1, "role": "button", "label": "Next", "bounds": [100, 100, 60, 24]}],
            })
        backend_calls.append(dict(args))
        return {"ok": True}

    drv = Driver(fake_backend, Policy(), sleep=lambda _s: None)
    drv.platform = "win32"
    lines = queue.Queue()
    emitted = queue.Queue()
    announce_cb = []
    done_writing = threading.Event()
    release_done = threading.Event()
    announce_queued = threading.Event()

    class _SyncOut:
        def write(self, s):
            msg = json.loads(s)
            if msg.get("type") == "done" and msg.get("id") == "r1":
                done_writing.set()
                assert release_done.wait(timeout=5)
            emitted.put(msg)
            return len(s)

        def flush(self):
            pass

    def fake_agent_runner(announce, **_kw):
        announce_cb.append(announce)

        def runner(_task):
            return {"ok": True}

        runner.stop = lambda: None
        runner.busy = lambda: False
        return runner

    monkeypatch.setattr(brain, "agent_runner", fake_agent_runner)
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])
    monkeypatch.setattr(brain, "profile_memory", lambda: "")
    monkeypatch.setattr(brain, "thread", lambda _setting: "")

    model_calls = []

    def fake_complete(messages, _tools=None, *_):
        model_calls.append(messages)
        return NS(content="", tool_calls=[NS(id=f"c{len(model_calls)}", function=NS(name="finish", arguments=json.dumps({"text": "Terminé."})))])

    def _stdin_iter():
        while True:
            item = lines.get()
            if item is None:
                return
            yield item

    def _wait(kind, task_id=None):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            msg = emitted.get(timeout=5)
            if msg.get("type") == kind and (task_id is None or msg.get("id") == task_id):
                return msg
        raise AssertionError(f"timed out waiting for {kind}/{task_id}")

    th = threading.Thread(
        target=brain.serve,
        args=(lambda k, d=None: d,),
        kwargs=dict(stdin=_stdin_iter(), stdout=_SyncOut(), complete=fake_complete, dispatch=lambda *a: {}, driver=drv, drive=True),
        daemon=True,
    )
    th.start()
    checked_while_locked = []
    orig_is_question = brain.is_question

    def _spy_is_question(text, choices=None):
        if text == "Back or forward?":
            checked_while_locked.append(not release_done.is_set())
        return orig_is_question(text, choices)

    monkeypatch.setattr(brain, "is_question", _spy_is_question)
    try:
        assert _wait("ready")["type"] == "ready"
        lines.put(json.dumps({"type": "task", "id": "r1", "session": "s1", "text": "Fais quelque chose"}))
        assert done_writing.wait(timeout=5)

        def _post_announce():
            announce_queued.set()
            announce_cb[0]({"type": "announce", "task": "bg", "text": "Back or forward?"})

        bg = threading.Thread(target=_post_announce, daemon=True)
        bg.start()
        assert announce_queued.wait(timeout=5)
        time.sleep(0.05)  # bg blocks on stdout lock until r1 finishes writing
        release_done.set()
        assert _wait("done", "r1")["text"] == "Terminé."
        assert _wait("announce")["text"] == "Back or forward?"
        bg.join(timeout=5)
        assert not bg.is_alive()
        assert checked_while_locked == [False]

        mc_before = len(model_calls)
        backend_calls.clear()
        lines.put(json.dumps({"type": "task", "id": "r2", "session": "s1", "text": "back"}))
        assert _wait("done", "r2")["text"] == "Terminé."
        assert len(model_calls) == mc_before + 1 and backend_calls == []
    finally:
        release_done.set()
        lines.put(None)
        th.join(5)
        assert not th.is_alive()
