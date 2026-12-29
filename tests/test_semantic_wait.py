"""Tests for Windows/Linux semantic local wait (`until` / `until_gone` on the existing `wait` tool)."""
from __future__ import annotations

import io
import json
import queue
from types import SimpleNamespace as NS
from typing import Any

from talaria import brain
from talaria.driver import Driver
from talaria.safety import Policy


def _ax(app: str, title: str, controls: list[tuple[int, str, str]], *, extra: str = "") -> str:
    head = f"capture mode=ax 1280x800 app={app} window='{title}'"
    if extra:
        head += " " + extra
    lines = [head, f"{len(controls)} interactable element(s):"]
    for idx, role, label in controls:
        lines.append(f"  #{idx} {role} '{label}' @ ({50 * idx}, 80, 120, 28)")
    return "\n".join(lines)


def _tc(cid: str, name: str, args: dict[str, Any]):
    return NS(id=cid, function=NS(name=name, arguments=json.dumps(args)))


def test_wait_until_matches_label_title_and_accents_and_preserves_extent_and_quick_confirm():
    # 1. Label + accent folding ('telecharge' -> 'Téléchargé'), preserves display extent for coordinate clicks.
    now = [0.0]
    reads = [0]
    sent_actions: list[dict[str, Any]] = []

    def call(args: dict[str, Any]):
        sent_actions.append(dict(args))
        if args.get("action") == "capture":
            reads[0] += 1
            if reads[0] == 1:
                return _ax("App", "Working", [(1, "text", "En cours")])
            if reads[0] < 4:
                return _ax("App", "Working", [(1, "text", "En cours 50%")])
            return _ax("App", "Terminé", [(1, "button", "Téléchargé")])
        if args.get("action") == "list_windows":
            return {"windows": [{"app": "App", "title": "Working"}]}
        return {"ok": True}

    drv = Driver(call, Policy(), platform="win32", sleep=lambda s: now.__setitem__(0, now[0] + s),
                 clock=lambda: now[0],
                 snap=lambda: {"image": "AA==", "width": 1920, "height": 1080, "scale": 1.0},
                 elevated=lambda *a: False)
    drv.look()
    assert drv.screen.extent == (1920.0, 1080.0)
    res = drv.step("wait", {"seconds": 8, "until": "telecharge"}, lambda: False)
    assert res["ok"] is True and res["matched"] is True and res["waited"] == 0.5
    # Extent & HiDPI coordinate scaling MUST survive semantic wait!
    assert drv.screen.extent == (1920.0, 1080.0)
    assert drv.screen.to_native(500, 500) == [960, 540]
    assert drv._stale is False and drv._moved is None

    # 2. Title-only match (kills M1).
    now_t = [0.0]
    t_reads = [0]

    def call_title(args: dict[str, Any]):
        if args.get("action") == "capture":
            t_reads[0] += 1
            title = "Export Complete" if t_reads[0] >= 2 else "Exporting"
            return _ax("App", title, [(1, "button", "OK")])
        return {"ok": True}

    drv_t = Driver(call_title, Policy(), platform="win32", sleep=lambda s: now_t.__setitem__(0, now_t[0] + s),
                   clock=lambda: now_t[0], elevated=lambda *a: False)
    res_t = drv_t.step("wait", {"seconds": 5, "until": "export complete"}, lambda: False)
    assert res_t["ok"] is True and res_t["matched"] is True and t_reads[0] == 2


def test_wait_until_gone_requires_two_valid_absent_reads_and_blocks_truncation_errors_and_app_switch():
    now = [0.0]
    seq: list[Any] = [
        _ax("App", "Work", [(1, "text", "Uploading...")]),       # present (sets start_app='App')
        RuntimeError("uia exception"),                           # raised exception -> unknown (kills M2)
        {"error": "uia busy"},                                   # error dict -> unknown
        _ax("App", "Work", []),                                  # empty controls -> unknown
        _ax("1Password", "Vault", [(1, "button", "Unlock")]),    # protected/hidden -> unknown
        _ax("Mail", "Inbox", [(1, "button", "Compose")]),        # different app -> unknown!
        _ax("App", "Work", [(1, "button", "Done")]),             # absent #1 (streak=1, not enough!)
        RuntimeError("transient"),                               # exception resets streak to 0!
        _ax("App", "Work", [(1, "button", "Done")]),             # absent #1
        _ax("App", "Work", [(1, "button", "Done")]),             # absent #2 -> MATCHED!
    ]
    idx = [0]

    def call(args: dict[str, Any]):
        if args.get("action") == "capture":
            out = seq[min(idx[0], len(seq) - 1)]
            idx[0] += 1
            if isinstance(out, Exception):
                raise out
            return out
        return {"ok": True}

    drv = Driver(call, Policy(blocked_apps=("1password",)), platform="win32",
                 sleep=lambda s: now.__setitem__(0, now[0] + s), clock=lambda: now[0], elevated=lambda *a: False)
    res = drv.step("wait", {"seconds": 10, "until_gone": "Uploading"}, lambda: False)
    assert res["ok"] is True and res["matched"] is True and idx[0] == 10

    # Truncated control list (missing > 0) MUST NOT report until_gone matched!
    now2 = [0.0]
    trunc_ax = (
        "capture mode=ax 1280x800 app=App window='Work'\n"
        "200 interactable element(s):\n"
        "  #1 button 'Done' @ (50, 80, 120, 28)"
    )
    drv2 = Driver(
        lambda a: trunc_ax if a.get("action") == "capture" else {"ok": True},
        Policy(), platform="win32", sleep=lambda s: now2.__setitem__(0, now2[0] + s),
        clock=lambda: now2[0], elevated=lambda *a: False,
    )
    res2 = drv2.step("wait", {"seconds": 0.6, "until_gone": "Uploading"}, lambda: False)
    assert res2["ok"] is False and res2["matched"] is False
    # Exact deadline clamp (kills M6 oversleep mutant).
    assert abs(now2[0] - 0.6) < 1e-6


def test_wait_security_blocks_protected_bypass_and_masked_secret_oracle():
    # 1. Protected window appearing mid-wait MUST be stored on self.screen so next click/type is REFUSED!
    now = [0.0]
    reads = [0]
    inputs: list[dict[str, Any]] = []

    def call(args: dict[str, Any]):
        act = args.get("action")
        if act == "capture":
            reads[0] += 1
            if reads[0] == 1:
                return _ax("App", "Main", [(1, "button", "OK")])
            return _ax("1Password", "Vault", [(1, "button", "Unlock")])
        if act in ("click", "type"):
            inputs.append(dict(args))
        return {"ok": True}

    drv = Driver(call, Policy(blocked_apps=("1password",)), platform="win32",
                 sleep=lambda s: now.__setitem__(0, now[0] + s), clock=lambda: now[0], elevated=lambda *a: False)
    drv.look()
    w = drv.step("wait", {"seconds": 0.4, "until": "Ready"}, lambda: False)
    assert w["ok"] is False and drv.screen.hidden is True
    c_res = drv.step("click", {"element": 1, "label": "OK"}, lambda: False)
    t_res = drv.step("type_text", {"text": "hello"}, lambda: False)
    assert c_res["ok"] is False and t_res["ok"] is False and inputs == []

    # 2. Covered card number cannot be guessed via wait(until='4111 1'), while masked name matches!
    now2 = [0.0]
    drv2 = Driver(
        lambda a: _ax("Notes", "Note", [(1, "text", "Card 4111 1111 1111 1111")])
        if a.get("action") == "capture" else {"ok": True},
        Policy(), platform="win32", sleep=lambda s: now2.__setitem__(0, now2[0] + s),
        clock=lambda: now2[0], elevated=lambda *a: False,
    )
    guess = drv2.step("wait", {"seconds": 0.3, "until": "4111 1"}, lambda: False)
    assert guess["ok"] is False and guess["matched"] is False
    masked = drv2.step("wait", {"seconds": 0.5, "until": "Card [masqué]"}, lambda: False)
    assert masked["ok"] is True and masked["matched"] is True
    gone_masked = drv2.step("wait", {"seconds": 0.5, "until_gone": "Card [masqué]"}, lambda: False)
    assert gone_masked["ok"] is False and gone_masked["matched"] is False


def test_wait_validation_caps_cancel_and_serve_timeout_blocks_blind_done(monkeypatch):
    # 1. Validation: non-string until/until_gone and both set -> ok=False.
    now = [0.0]
    drv = Driver(
        lambda a: _ax("App", "Work", [(1, "text", "Still loading")]) if a.get("action") == "capture" else {"ok": True},
        Policy(), platform="win32", sleep=lambda s: now.__setitem__(0, now[0] + s),
        clock=lambda: now[0], elevated=lambda *a: False,
    )
    assert drv.step("wait", {"seconds": 2, "until": "A", "until_gone": "B"}, lambda: False)["ok"] is False
    for bad_val in (True, ["x"], {"a": 1}, 42):
        assert drv.step("wait", {"seconds": 1, "until": bad_val}, lambda: False)["ok"] is False
        assert drv.step("wait", {"seconds": 1, "until_gone": bad_val}, lambda: False)["ok"] is False

    # 2. Caps: conditional wait honors >5s (seconds=8 -> 8.0s) and clamps >10s (seconds=20 -> 10.0s) (kills M4/M5).
    now[0] = 0.0
    r8 = drv.step("wait", {"seconds": 8, "until": "Never"}, lambda: False)
    assert r8["ok"] is False and abs(now[0] - 8.0) < 1e-6
    now[0] = 0.0
    r20 = drv.step("wait", {"seconds": 20, "until": "Never"}, lambda: False)
    assert r20["ok"] is False and abs(now[0] - 10.0) < 1e-6

    # 3. Plain unconditional wait still capped at 5.0 s and returns ok=True without 'matched'.
    now[0] = 0.0
    plain = drv.step("wait", {"seconds": 12}, lambda: False)
    assert plain["ok"] is True and "matched" not in plain and abs(now[0] - 5.0) < 1e-6

    # 4. Cancel during capture stops immediately without extra sleep.
    now_c = [0.0]
    polls = [0]

    def call_c(args: dict[str, Any]):
        if args.get("action") == "capture":
            polls[0] += 1
            return _ax("App", "Work", [(1, "text", "Loading")])
        return {"ok": True}

    drv_c = Driver(call_c, Policy(), platform="win32",
                   sleep=lambda s: now_c.__setitem__(0, now_c[0] + s), clock=lambda: now_c[0], elevated=lambda *a: False)
    rc = drv_c.step("wait", {"seconds": 10, "until": "Never"}, lambda: polls[0] >= 1)
    assert rc["ok"] is False and polls[0] == 1 and now_c[0] == 0.0

    # 5. End-to-end serve(): timed-out wait in act() stops later steps AND prevents blind 'Done!'.
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])
    monkeypatch.setattr(brain, "profile_memory", lambda: "")
    now_s = [0.0]
    clicks = [0]

    def call_s(args: dict[str, Any]):
        if args.get("action") == "capture":
            return _ax("App", "Work", [(1, "text", "Uploading"), (2, "button", "Next")])
        if args.get("action") == "click":
            clicks[0] += 1
        if args.get("action") == "list_windows":
            return {"windows": [{"app": "App", "title": "Work"}]}
        return {"ok": True}

    drv_s = Driver(call_s, Policy(), platform="win32",
                   sleep=lambda s: now_s.__setitem__(0, now_s[0] + s), clock=lambda: now_s[0], elevated=lambda *a: False)
    turns = [0]
    q: queue.Queue = queue.Queue()
    q.put(json.dumps({"type": "task", "id": "t1", "text": "Wait then click Next"}) + "\n")
    sent: list[dict[str, Any]] = []

    def comp_s(messages, tools):
        turns[0] += 1
        if turns[0] == 1:
            return NS(content="", tool_calls=[_tc("a1", "act", {
                "plan": [],
                "steps": [
                    {"tool": "wait", "args": {"seconds": 0.5, "until": "Download ready"}},
                    {"tool": "click", "args": {"element": 2, "label": "Next"}},
                ],
                "say": "BLIND DONE",
            })])
        q.put(json.dumps({"type": "quit"}) + "\n")
        q.put(None)
        return NS(content="", tool_calls=[_tc("f1", "finish", {"text": "Still uploading."})])

    class _Out:
        def write(self, s):
            sent.append(json.loads(s))
            return len(s)
        def flush(self): pass

    def _feed():
        while True:
            item = q.get()
            if item is None:
                return
            yield item

    brain.serve(lambda k, d=None: d, stdin=_feed(), stdout=_Out(), complete=comp_s,
                dispatch=lambda n, a: "{}", drive=True, driver=drv_s)
    assert turns[0] == 2 and clicks[0] == 0
    assert [m for m in sent if m.get("type") == "done"][-1]["text"] == "Still uploading."


def test_wait_schema_exposes_until_fields_and_10s_hint_only_when_drive_is_enabled(monkeypatch):
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])
    monkeypatch.setattr(brain, "profile_memory", lambda: "")
    seen_tools: dict[str, list[dict[str, Any]]] = {}

    def _run(tag: str, drv: Any):
        q: queue.Queue = queue.Queue()
        q.put(json.dumps({"type": "task", "id": "t1", "text": "Click OK", "image": "AA==", "elements": "1 button 'OK'"}) + "\n")

        def comp(messages, tools):
            seen_tools[tag] = tools
            q.put(json.dumps({"type": "quit"}) + "\n")
            q.put(None)
            return NS(content="Done.", tool_calls=[])

        def _feed():
            while True:
                item = q.get()
                if item is None:
                    return
                yield item

        brain.serve(lambda k, d=None: d, stdin=_feed(), stdout=io.StringIO(),
                    complete=comp, dispatch=lambda n, a: "{}", drive=drv is not None, driver=drv)

    _run("mac", None)
    mac_wait = next(t for t in seen_tools["mac"] if t["function"]["name"] == "wait")
    assert "until" not in mac_wait["function"]["parameters"]["properties"]
    assert "until_gone" not in mac_wait["function"]["parameters"]["properties"]

    drv = Driver(lambda a: _ax("App", "Main", [(1, "button", "OK")]) if a.get("action") == "capture" else {"windows": []},
                 Policy(), platform="win32", sleep=lambda _: None, elevated=lambda *a: False)
    _run("win", drv)
    win_wait = next(t for t in seen_tools["win"] if t["function"]["name"] == "wait")
    props = win_wait["function"]["parameters"]["properties"]
    assert "until" in props and "until_gone" in props and "10" in props["seconds"]["description"]
