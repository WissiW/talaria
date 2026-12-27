"""Regression tests: Windows/Linux quick click & allowlisted press_keys verify an AX change before saying Done."""
from __future__ import annotations

import json
from types import SimpleNamespace as NS
from typing import Any

from talaria import brain
from talaria.driver import Driver
from talaria.safety import Policy


def _ax(app: str, title: str, controls: list[tuple[int, str, str]]) -> str:
    lines = [f"capture mode=ax 1280x800 app={app} window='{title}'", f"{len(controls)} interactable element(s):"]
    for idx, role, label in controls:
        lines.append(f"  #{idx} {role} {label!r} @ (100, {50 + idx * 30}, 120, 28)")
    return "\n".join(lines)


def _run_serve(driver: Driver, complete_fn) -> list[dict[str, Any]]:
    import queue

    q: queue.Queue = queue.Queue()
    q.put(json.dumps({"type": "task", "id": "t1", "text": "Do the thing", "session": "s1"}) + "\n")
    sent: list[dict[str, Any]] = []

    def _feed():
        while True:
            item = q.get()
            if item is None:
                return
            yield item

    class _Out:
        def write(self, s: str) -> int:
            msg = json.loads(s)
            sent.append(msg)
            if msg.get("type") == "done":
                q.put(json.dumps({"type": "quit"}) + "\n")
                q.put(None)
            return len(s)

        def flush(self) -> None:
            pass

    brain.serve(
        lambda k, d=None: d,
        stdin=_feed(),
        stdout=_Out(),
        complete=complete_fn,
        dispatch=lambda name, args: "{}",
        drive=True,
        driver=driver,
    )
    return sent


def _tc(cid: str, name: str, args: dict[str, Any]):
    return NS(id=cid, function=NS(name=name, arguments=json.dumps(args)))


def test_quick_click_that_changes_ax_finishes_in_one_model_turn_without_screenshot():
    now = [0.0]
    snaps = [0]
    clicked = [False]

    def call(args: dict[str, Any]):
        act = args.get("action")
        if act == "capture":
            if clicked[0]:
                return _ax("Settings", "Settings", [(1, "button", "Open details"), (2, "button", "Close details")])
            return _ax("Settings", "Settings", [(1, "button", "Open details")])
        if act == "click":
            clicked[0] = True
            return {"ok": True}
        if act == "list_windows":
            return {"windows": [{"app": "Settings", "title": "Settings"}]}
        return {"ok": True}

    def snap():
        snaps[0] += 1
        return {"image": "ZmFrZQ==", "width": 1280, "height": 800, "scale": 1.0}

    drv = Driver(call, Policy(), platform="win32", sleep=lambda s: now.__setitem__(0, now[0] + s),
                 clock=lambda: now[0], snap=snap, elevated=lambda *a: False)
    turns = [0]

    def complete(messages, tools):
        turns[0] += 1
        return NS(content="", tool_calls=[
            _tc("c1", "click", {"element": 1, "label": "Open details"}),
            _tc("f1", "finish", {"text": "Opened details."}),
        ])

    sent = _run_serve(drv, complete)
    done = [m for m in sent if m.get("type") == "done"]
    assert turns[0] == 1
    assert snaps[0] == 1  # initial look() only; quick path took zero post-click screenshot
    assert done and done[-1]["text"] == "Opened details."


def test_quick_click_with_unchanged_ax_falls_back_to_look_after_instead_of_saying_done():
    now = [0.0]
    click_at = [0.0]
    snaps = [0]

    def call(args: dict[str, Any]):
        act = args.get("action")
        if act == "capture":
            return _ax("Settings", "Settings", [(1, "button", "Silent button")])
        if act == "click":
            click_at[0] = now[0]
            return {"ok": True}
        if act == "list_windows":
            return {"windows": [{"app": "Settings", "title": "Settings"}]}
        return {"ok": True}

    def snap():
        snaps[0] += 1
        return {"image": "ZmFrZQ==", "width": 1280, "height": 800, "scale": 1.0}

    drv = Driver(call, Policy(), platform="win32", sleep=lambda s: now.__setitem__(0, now[0] + s),
                 clock=lambda: now[0], snap=snap, elevated=lambda *a: False)
    turns = [0]
    seen_tool_results: list[dict[str, Any]] = []

    def complete(messages, tools):
        turns[0] += 1
        if turns[0] == 1:
            return NS(content="", tool_calls=[
                _tc("c1", "click", {"element": 1, "label": "Silent button"}),
                _tc("f1", "finish", {"text": "Done."}),
            ])
        for m in messages:
            if m.get("role") == "tool":
                try:
                    seen_tool_results.append(json.loads(m["content"]))
                except Exception:
                    pass
        return NS(content="", tool_calls=[_tc("f2", "finish", {"text": "Nothing moved on screen."})])

    sent = _run_serve(drv, complete)
    done = [m for m in sent if m.get("type") == "done"]
    assert turns[0] == 2
    assert snaps[0] == 2  # initial look() + look_after() fallback screenshot
    assert done and done[-1]["text"] == "Nothing moved on screen."
    # Must use confirmed=False (not unchanged=True) with factual neutral note & finish why reason.
    click_res = [r for r in seen_tool_results if r.get("clicked") == "Silent button"]
    assert click_res and click_res[-1].get("confirmed") is False and not click_res[-1].get("unchanged")
    assert "Could not confirm a change" in str(click_res[-1].get("note") or "")
    finish_res = [r for r in seen_tool_results if r.get("said") is False]
    assert finish_res and "could not confirm a change" in str(finish_res[-1].get("why") or "")
    # Companion result event must mark proved=False so the capsule does not settle the stage as done.
    res_events = [m for m in sent if m.get("type") == "result" and m.get("call_id") == "c1"]
    assert res_events and res_events[-1].get("proved") is False
    # Poll deadline must stay at 0.45s after click (not cumulative 0.15 + 0.45 = 0.60s).
    assert abs((now[0] - click_at[0]) - 0.45) < 1e-6


def test_open_app_does_not_mask_dead_click_in_same_quick_batch():
    now = [0.0]
    app_state = ["Desktop"]

    def call(args: dict[str, Any]):
        act = args.get("action")
        if act == "capture":
            if app_state[0] == "Calculator":
                return _ax("Calculator", "Calculator", [(1, "button", "5"), (2, "text", "0")])
            return _ax("Explorer", "Desktop", [(1, "button", "Start")])
        if act == "click":
            return {"ok": True}  # dead click: display stays "0"
        if act == "list_windows":
            if app_state[0] == "Calculator":
                return {"windows": [{"id": 2, "app": "Calculator", "title": "Calculator"}]}
            return {"windows": [{"id": 1, "app": "Explorer", "title": "Desktop"}]}
        return {"ok": True}

    def launch(name, **_kw):
        app_state[0] = "Calculator"
        return {"ok": True}

    drv = Driver(call, Policy(), platform="win32", sleep=lambda s: now.__setitem__(0, now[0] + s),
                 clock=lambda: now[0], launch=launch, elevated=lambda *a: False)
    turns = [0]

    def complete(messages, tools):
        turns[0] += 1
        if turns[0] == 1:
            return NS(content="", tool_calls=[
                _tc("c1", "open_app", {"name": "Calculator"}),
                _tc("c2", "click", {"label": "5"}),
                _tc("f1", "finish", {"text": "Pressed 5."}),
            ])
        return NS(content="", tool_calls=[_tc("f2", "finish", {"text": "5 did not register."})])

    sent = _run_serve(drv, complete)
    done = [m for m in sent if m.get("type") == "done"]
    assert turns[0] == 2
    assert done and done[-1]["text"] == "5 did not register."


def test_multistep_clicks_do_not_let_first_click_validate_dead_second_click():
    now = [0.0]
    clicks = [0]

    def call(args: dict[str, Any]):
        act = args.get("action")
        if act == "capture":
            if clicks[0] >= 1:
                return _ax("App", "Main", [(1, "button", "Menu"), (2, "button", "Dead item")])
            return _ax("App", "Main", [(1, "button", "Menu")])
        if act == "click":
            clicks[0] += 1
            return {"ok": True}
        if act == "list_windows":
            return {"windows": [{"app": "App", "title": "Main"}]}
        return {"ok": True}

    drv = Driver(call, Policy(), platform="win32", sleep=lambda s: now.__setitem__(0, now[0] + s),
                 clock=lambda: now[0], elevated=lambda *a: False)
    turns = [0]

    def complete(messages, tools):
        turns[0] += 1
        if turns[0] == 1:
            return NS(content="", tool_calls=[
                _tc("c1", "click", {"element": 1, "label": "Menu"}),
                _tc("c2", "click", {"x": 150, "y": 110, "label": "Dead item"}),
                _tc("f1", "finish", {"text": "Done."}),
            ])
        return NS(content="", tool_calls=[_tc("f2", "finish", {"text": "Checked after second click."})])

    sent = _run_serve(drv, complete)
    done = [m for m in sent if m.get("type") == "done"]
    assert turns[0] == 2
    assert done and done[-1]["text"] == "Checked after second click."


def test_press_keys_allowlist_verifies_return_but_skips_silent_shortcuts():
    def _run_key(keys: str) -> tuple[int, int]:
        now = [0.0]
        captures = [0]

        def call(args: dict[str, Any]):
            if args.get("action") == "capture":
                captures[0] += 1
                return _ax("Editor", "Doc", [(1, "edit", "Body")])
            if args.get("action") == "list_windows":
                return {"windows": [{"app": "Editor", "title": "Doc"}]}
            return {"ok": True}

        drv = Driver(call, Policy(), platform="win32", sleep=lambda s: now.__setitem__(0, now[0] + s),
                     clock=lambda: now[0], elevated=lambda *a: False)
        turns = [0]

        def complete(messages, tools):
            turns[0] += 1
            if turns[0] == 1:
                return NS(content="", tool_calls=[
                    _tc("c1", "press_keys", {"keys": keys}),
                    _tc("f1", "finish", {"text": "Done."}),
                ])
            return NS(content="", tool_calls=[_tc("f2", "finish", {"text": "Checked."})])

        _run_serve(drv, complete)
        return turns[0], captures[0]

    # Allowlisted key (return) with unchanged AX falls back to turn 2.
    assert _run_key("return")[0] == 2
    # Non-allowlisted silent shortcuts (cmd+c, cmd+s, space) stay on fast quick path with zero extra AX reads.
    for silent in ("cmd+c", "cmd+s", "space"):
        turns, captures = _run_key(silent)
        assert turns == 1 and captures == 1, f"{silent} should stay fast quick (turns={turns}, captures={captures})"


def test_quick_click_catches_delayed_change_on_second_poll_and_fails_closed_on_capture_error():
    # 1. Delayed change appears on the 2nd poll (~0.45s) -> still finishes in 1 model turn!
    now = [0.0]
    post_reads = [0]
    clicked = [False]

    def call_delayed(args: dict[str, Any]):
        act = args.get("action")
        if act == "capture":
            if clicked[0]:
                post_reads[0] += 1
                if post_reads[0] >= 2:
                    return _ax("Browser", "New Page", [(1, "button", "Loaded")])
            return _ax("Browser", "Old Page", [(1, "button", "Next page")])
        if act == "click":
            clicked[0] = True
            return {"ok": True}
        if act == "list_windows":
            return {"windows": [{"app": "Browser", "title": "Old Page"}]}
        return {"ok": True}

    drv1 = Driver(call_delayed, Policy(), platform="win32", sleep=lambda s: now.__setitem__(0, now[0] + s),
                  clock=lambda: now[0], elevated=lambda *a: False)
    turns1 = [0]

    def comp1(messages, tools):
        turns1[0] += 1
        return NS(content="", tool_calls=[
            _tc("c1", "click", {"element": 1, "label": "Next page"}),
            _tc("f1", "finish", {"text": "Opened next page."}),
        ])

    sent1 = _run_serve(drv1, comp1)
    assert turns1[0] == 1 and post_reads[0] == 2
    assert [m for m in sent1 if m.get("type") == "done"][-1]["text"] == "Opened next page."

    # 2. Capture error during quick check -> fails closed (falls back to turn 2, never blind Done)
    now2 = [0.0]
    clicked2 = [False]

    def call_err(args: dict[str, Any]):
        act = args.get("action")
        if act == "capture":
            if clicked2[0]:
                raise RuntimeError("UIA busy")
            return _ax("Settings", "Settings", [(1, "button", "Apply")])
        if act == "click":
            clicked2[0] = True
            return {"ok": True}
        if act == "list_windows":
            return {"windows": [{"app": "Settings", "title": "Settings"}]}
        return {"ok": True}

    drv2 = Driver(call_err, Policy(), platform="win32", sleep=lambda s: now2.__setitem__(0, now2[0] + s),
                  clock=lambda: now2[0], elevated=lambda *a: False)
    turns2 = [0]

    def comp2(messages, tools):
        turns2[0] += 1
        if turns2[0] == 1:
            return NS(content="", tool_calls=[
                _tc("c1", "click", {"element": 1, "label": "Apply"}),
                _tc("f1", "finish", {"text": "Applied."}),
            ])
        return NS(content="", tool_calls=[_tc("f2", "finish", {"text": "Could not verify."})])

    sent2 = _run_serve(drv2, comp2)
    assert turns2[0] == 2
    assert [m for m in sent2 if m.get("type") == "done"][-1]["text"] == "Could not verify."


def test_hidden_window_after_click_fails_closed_and_fallback_reuses_fresh_ax():
    # 1. Protected/hidden window appearing after click must NOT be treated as confirmed quick success.
    now = [0.0]
    clicked = [False]
    captures = [0]

    def call_bank(args: dict[str, Any]):
        act = args.get("action")
        if act == "capture":
            captures[0] += 1
            if clicked[0]:
                return _ax("1Password", "Vault", [(1, "button", "Unlock")])
            return _ax("Browser", "Portal", [(1, "button", "Sign in")])
        if act == "click":
            clicked[0] = True
            return {"ok": True}
        if act == "list_windows":
            return {"windows": [{"app": "Browser", "title": "Portal"}]}
        return {"ok": True}

    drv = Driver(call_bank, Policy(blocked_apps=("1password",)), platform="win32",
                 sleep=lambda s: now.__setitem__(0, now[0] + s), clock=lambda: now[0], elevated=lambda *a: False)
    turns = [0]

    def comp(messages, tools):
        turns[0] += 1
        if turns[0] == 1:
            return NS(content="", tool_calls=[
                _tc("c1", "click", {"element": 1, "label": "Sign in"}),
                _tc("f1", "finish", {"text": "Signed in."}),
            ])
        return NS(content="", tool_calls=[_tc("f2", "finish", {"text": "Stopped at protected window."})])

    sent = _run_serve(drv, comp)
    assert turns[0] == 2
    assert [m for m in sent if m.get("type") == "done"][-1]["text"] == "Stopped at protected window."

    # 2. Fallback to look_after() reuses the fresh AX tree (no 3rd AX read after the 2 quick polls).
    now2 = [0.0]
    cap2 = [0]

    def call_static(args: dict[str, Any]):
        act = args.get("action")
        if act == "capture":
            cap2[0] += 1
            return _ax("Settings", "Settings", [(1, "checkbox", "Dark mode")])
        if act == "list_windows":
            return {"windows": [{"app": "Settings", "title": "Settings"}]}
        return {"ok": True}

    drv2 = Driver(call_static, Policy(), platform="win32", sleep=lambda s: now2.__setitem__(0, now2[0] + s),
                  clock=lambda: now2[0], snap=lambda: {"image": "ZmFrZQ==", "width": 1280, "height": 800, "scale": 1.0},
                  elevated=lambda *a: False)
    t2 = [0]

    def comp2(messages, tools):
        t2[0] += 1
        if t2[0] == 1:
            return NS(content="", tool_calls=[
                _tc("c1", "click", {"element": 1, "label": "Dark mode"}),
                _tc("f1", "finish", {"text": "Dark mode on."}),
            ])
        return NS(content="", tool_calls=[_tc("f2", "finish", {"text": "Verified dark mode."})])

    _run_serve(drv2, comp2)
    assert t2[0] == 2
    # 1 initial look() + 2 quick polls (0.15s, 0.45s) + 0 redundant AX read inside look_after() = 3 captures total.
    assert cap2[0] == 3

    # 3. confirmed=False never poisons _stuck_on across repeated checkbox toggles.
    failed: dict[str, int] = {}
    calls = [{"call_id": "c1", "name": "click", "args": {"label": "Dark mode"}}]
    assert brain._stuck_on(failed, {"c1": {"ok": True, "confirmed": False}}, calls) == ""
    assert brain._stuck_on(failed, {"c1": {"ok": True, "confirmed": False}}, calls) == ""
    assert failed == {}


def test_allowlisted_press_keys_that_change_ax_finish_fast_and_non_click_scroll_skips_polling():
    # 1. Allowlisted keys (return, cmd+w, cmd+shift+t) that mutate AX finish in 1 turn, 1 snap, 2 captures (kills M14).
    for key in ("return", "cmd+w", "cmd+shift+t"):
        now = [0.0]
        snaps = [0]
        captures = [0]
        pressed = [False]

        def call(args: dict[str, Any], _pressed=pressed, _captures=captures):
            act = args.get("action")
            if act == "capture":
                _captures[0] += 1
                if _pressed[0]:
                    return _ax("Browser", "Tab 2", [(1, "button", "Reload")])
                return _ax("Browser", "Tab 1", [(1, "button", "Close")])
            if act == "key":
                _pressed[0] = True
                return {"ok": True}
            if act == "list_windows":
                return {"windows": [{"app": "Browser", "title": "Tab 1"}]}
            return {"ok": True}

        drv = Driver(call, Policy(), platform="win32", sleep=lambda s: now.__setitem__(0, now[0] + s),
                     clock=lambda: now[0], snap=lambda _s=snaps: (_s.__setitem__(0, _s[0] + 1) or {"image": "ZmFrZQ==", "width": 1280, "height": 800, "scale": 1.0}),
                     elevated=lambda *a: False)
        turns = [0]

        def comp(messages, tools, _k=key, _t=turns):
            _t[0] += 1
            return NS(content="", tool_calls=[
                _tc("c1", "press_keys", {"keys": _k}),
                _tc("f1", "finish", {"text": "Done key."}),
            ])

        sent = _run_serve(drv, comp)
        assert turns[0] == 1 and snaps[0] == 1 and captures[0] == 2, f"{key}: turns={turns[0]} snaps={snaps[0]} cap={captures[0]}"
        assert abs(now[0] - 0.15) < 1e-6
        assert [m for m in sent if m.get("type") == "done"][-1]["text"] == "Done key."

    # 2. Non-click / non-key SETTLE step (scroll) stays fast with 1 capture (kills M8).
    now_s = [0.0]
    cap_s = [0]

    def call_scroll(args: dict[str, Any]):
        if args.get("action") == "capture":
            cap_s[0] += 1
            return _ax("Reader", "Page", [(1, "button", "Top")])
        if args.get("action") == "list_windows":
            return {"windows": [{"app": "Reader", "title": "Page"}]}
        return {"ok": True}

    drv_s = Driver(call_scroll, Policy(), platform="win32", sleep=lambda s: now_s.__setitem__(0, now_s[0] + s),
                   clock=lambda: now_s[0], elevated=lambda *a: False)
    turns_s = [0]

    def comp_s(messages, tools):
        turns_s[0] += 1
        return NS(content="", tool_calls=[
            _tc("c1", "scroll", {"direction": "down", "amount": 5}),
            _tc("f1", "finish", {"text": "Scrolled."}),
        ])

    _run_serve(drv_s, comp_s)
    assert turns_s[0] == 1 and cap_s[0] == 1


def test_stale_guard_catches_coordinate_only_click_and_allowlisted_key_after_earlier_mutation():
    # Step 1 mutates AX (sets _stale=True); step 2 is coordinate-only click (no unseen label so _target does NOT re-look)
    # or press_keys('cmd+w') (does not trigger _look_before) — both MUST fail closed to turn 2 (kills M13 & M15).
    for second_call in (
        _tc("c2", "click", {"x": 150, "y": 110}),
        _tc("c2", "press_keys", {"keys": "cmd+w"}),
    ):
        now = [0.0]
        step1_ran = [False]

        def call(args: dict[str, Any], _s1=step1_ran):
            act = args.get("action")
            if act == "capture":
                if _s1[0]:
                    return _ax("App", "After Menu", [(1, "button", "Menu"), (2, "button", "Item")])
                return _ax("App", "Main", [(1, "button", "Menu")])
            if act == "click" and args.get("element") == 1:
                _s1[0] = True
            if act == "list_windows":
                return {"windows": [{"app": "App", "title": "Main"}]}
            return {"ok": True}

        drv = Driver(call, Policy(), platform="win32", sleep=lambda s: now.__setitem__(0, now[0] + s),
                     clock=lambda: now[0], elevated=lambda *a: False)
        turns = [0]

        def comp(messages, tools, _c2=second_call, _t=turns):
            _t[0] += 1
            if _t[0] == 1:
                return NS(content="", tool_calls=[
                    _tc("c1", "click", {"element": 1, "label": "Menu"}),
                    _c2,
                    _tc("f1", "finish", {"text": "Done."}),
                ])
            return NS(content="", tool_calls=[_tc("f2", "finish", {"text": "Verified."})])

        _run_serve(drv, comp)
        assert turns[0] == 2, f"stale guard missed {second_call.function.name}"


def test_ax_signature_ignores_ambient_noise_box_jitter_reordering_and_empty_baseline():
    # 1. Ambient clock tick + title counter + box-only jitter + reordered controls all MUST fail closed (turn 2).
    variants = [
        # Clock label ticks 10:00 -> 10:02
        (_ax("Mail", "Inbox", [(1, "button", "Dead"), (2, "text", "10:00")]),
         _ax("Mail", "Inbox", [(1, "button", "Dead"), (2, "text", "10:02")])),
        # Unread counter in title Inbox (2) -> Inbox (3)
        (_ax("Mail", "Inbox (2)", [(1, "button", "Dead")]),
         _ax("Mail", "Inbox (3)", [(1, "button", "Dead")])),
        # Reordered identical controls
        (_ax("App", "Main", [(1, "button", "Dead"), (2, "button", "Other")]),
         _ax("App", "Main", [(1, "button", "Other"), (2, "button", "Dead")])),
        # Box-only coordinate shift
        ("capture mode=ax 1280x800 app=App window='Main'\n1 interactable element(s):\n  #1 button 'Dead' @ (100, 80, 120, 28)",
         "capture mode=ax 1280x800 app=App window='Main'\n1 interactable element(s):\n  #1 button 'Dead' @ (105, 84, 120, 28)"),
        # Empty-controls baseline followed by late-loading controls on dead Escape
        (_ax("Settings", "Settings", []),
         _ax("Settings", "Settings", [(1, "button", "Loaded")])),
    ]
    for idx, (before_ax, after_ax) in enumerate(variants):
        now = [0.0]
        acted = [False]

        def call(args: dict[str, Any], _b=before_ax, _a=after_ax, _act=acted):
            if args.get("action") == "capture":
                return _a if _act[0] else _b
            if args.get("action") in ("click", "key"):
                _act[0] = True
                return {"ok": True}
            if args.get("action") == "list_windows":
                return {"windows": [{"app": "App", "title": "Main"}]}
            return {"ok": True}

        drv = Driver(call, Policy(), platform="win32", sleep=lambda s: now.__setitem__(0, now[0] + s),
                     clock=lambda: now[0], elevated=lambda *a: False)
        turns = [0]

        def comp(messages, tools, _i=idx, _t=turns):
            _t[0] += 1
            if _t[0] == 1:
                step = _tc("c1", "press_keys", {"keys": "escape"}) if _i == 4 else _tc("c1", "click", {"element": 1, "label": "Dead"})
                return NS(content="", tool_calls=[step, _tc("f1", "finish", {"text": "Done."})])
            return NS(content="", tool_calls=[_tc("f2", "finish", {"text": "Checked."})])

        _run_serve(drv, comp)
        assert turns[0] == 2, f"variant {idx} falsely confirmed a dead action"

    # 2. Genuine title-only, app-only and role-only changes confirm in 1 turn (kills M6).
    for after_ax in (
        _ax("App", "New Title", [(1, "button", "Action")]),
        _ax("OtherApp", "Main", [(1, "button", "Action")]),
        _ax("App", "Main", [(1, "menuitem", "Action")]),
    ):
        now = [0.0]
        acted = [False]

        def call_ok(args: dict[str, Any], _a=after_ax, _act=acted):
            if args.get("action") == "capture":
                return _a if _act[0] else _ax("App", "Main", [(1, "button", "Action")])
            if args.get("action") == "click":
                _act[0] = True
                return {"ok": True}
            if args.get("action") == "list_windows":
                return {"windows": [{"app": "App", "title": "Main"}]}
            return {"ok": True}

        drv = Driver(call_ok, Policy(), platform="win32", sleep=lambda s: now.__setitem__(0, now[0] + s),
                     clock=lambda: now[0], elevated=lambda *a: False)
        turns = [0]

        def comp_ok(messages, tools, _t=turns):
            _t[0] += 1
            return NS(content="", tool_calls=[
                _tc("c1", "click", {"element": 1, "label": "Action"}),
                _tc("f1", "finish", {"text": "Done."}),
            ])

        _run_serve(drv, comp_ok)
        assert turns[0] == 1


def test_cancel_during_poll_or_capture_never_emits_done_and_failed_read_still_checks_click():
    import queue

    # 1. Cancel arriving INSIDE post-click AX capture (even when AX changed!) must NOT emit Done or call snap() again.
    now = [0.0]
    snaps = [0]
    clicked = [False]
    q: queue.Queue = queue.Queue()
    q.put(json.dumps({"type": "task", "id": "t1", "text": "Click", "session": "s1"}) + "\n")
    sent: list[dict[str, Any]] = []

    def call_cancel(args: dict[str, Any]):
        act = args.get("action")
        if act == "capture":
            if clicked[0]:
                # Cancel arrives while post-click capture is running; wait briefly for reader thread to ingest it.
                q.put(json.dumps({"type": "cancel", "id": "t1"}) + "\n")
                q.put(json.dumps({"type": "quit"}) + "\n")
                q.put(None)
                import time
                time.sleep(0.05)
                return _ax("Settings", "Changed", [(1, "button", "New")])
            return _ax("Settings", "Settings", [(1, "button", "Go")])
        if act == "click":
            clicked[0] = True
            return {"ok": True}
        if act == "list_windows":
            return {"windows": [{"app": "Settings", "title": "Settings"}]}
        return {"ok": True}

    def snap():
        snaps[0] += 1
        return {"image": "ZmFrZQ==", "width": 1280, "height": 800, "scale": 1.0}

    drv = Driver(call_cancel, Policy(), platform="win32", sleep=lambda s: now.__setitem__(0, now[0] + s),
                 clock=lambda: now[0], snap=snap, elevated=lambda *a: False)

    def _feed():
        while True:
            item = q.get()
            if item is None:
                return
            yield item

    class _Out:
        def write(self, s: str) -> int:
            sent.append(json.loads(s))
            return len(s)
        def flush(self) -> None:
            pass

    brain.serve(
        lambda k, d=None: d,
        stdin=_feed(),
        stdout=_Out(),
        complete=lambda *a, **k: NS(content="", tool_calls=[
            _tc("c1", "click", {"element": 1, "label": "Go"}),
            _tc("f1", "finish", {"text": "Should not be said."}),
        ]),
        dispatch=lambda n, a: "{}",
        drive=True,
        driver=drv,
    )
    assert not [m for m in sent if m.get("type") == "done"]
    assert snaps[0] == 1

    # 2. Failed read (found=False) earlier in a quick batch must NOT bypass click confirmation.
    now2 = [0.0]

    def call_read_click(args: dict[str, Any]):
        if args.get("action") == "capture":
            return _ax("App", "Main", [(1, "button", "Dead")])
        if args.get("action") == "list_windows":
            return {"windows": [{"app": "App", "title": "Main"}]}
        return {"ok": True}

    drv2 = Driver(call_read_click, Policy(), platform="win32", sleep=lambda s: now2.__setitem__(0, now2[0] + s),
                  clock=lambda: now2[0], elevated=lambda *a: False)
    turns2 = [0]

    def comp2(messages, tools):
        turns2[0] += 1
        if turns2[0] == 1:
            return NS(content="", tool_calls=[
                _tc("c0", "read", {}),
                _tc("c1", "click", {"element": 1, "label": "Dead"}),
                _tc("f1", "finish", {"text": "Done."}),
            ])
        return NS(content="", tool_calls=[_tc("f2", "finish", {"text": "Checked after read+click."})])

    sent2 = _run_serve(drv2, comp2)
    assert turns2[0] == 2
    assert [m for m in sent2 if m.get("type") == "done"][-1]["text"] == "Checked after read+click."
