"""Regression tests for post-approval and post-countdown TOCTOU revalidation in Driver."""
from __future__ import annotations

import json
from typing import Any

from talaria.driver import Driver
from talaria.safety import Policy


def _ax(app: str, title: str, controls: list[tuple[int, str, str, tuple[int, int, int, int]]]) -> str:
    return json.dumps({
        "mode": "ax",
        "width": 1000,
        "height": 600,
        "app": app,
        "window_title": title,
        "elements": [
            {"index": i, "role": role, "label": label, "bounds": list(box)}
            for i, role, label, box in controls
        ],
    })


def _make(initial: tuple[str, str, list[tuple[int, str, str, tuple[int, int, int, int]]]],
          *, on_show=None, blocked: tuple[str, ...] = ("1password",), confirm: tuple[str, ...] = ("export",)):
    state = {"cur": initial}
    inputs: list[dict[str, Any]] = []
    shown: list[dict[str, Any]] = []
    clock = {"t": 0.0}

    def call(args: dict[str, Any]):
        act = args["action"]
        app, title, controls = state["cur"]
        if act == "list_windows":
            return json.dumps({"windows": [{"app_name": app, "title": title}]})
        if act == "capture":
            return _ax(app, title, controls)
        inputs.append(dict(args))
        return json.dumps({"ok": True})

    def show(msg: dict[str, Any]):
        shown.append(msg)
        if on_show is not None:
            on_show(msg, state, drv)

    drv = Driver(
        call, Policy(blocked_apps=blocked, confirm_words=confirm), platform="win32",
        sleep=lambda s: clock.__setitem__("t", clock["t"] + s),
        clock=lambda: clock["t"],
        show=show,
        snap=lambda: {"image": "AA==", "mime": "image/jpeg", "width": 1000, "height": 600, "scale": 1.0},
        elevated=lambda *a: False,
    )
    drv.look()
    inputs.clear()
    shown.clear()
    return drv, state, inputs, shown


def test_agree_here_blocks_return_on_payment_page_even_if_screen_was_mutated_during_yes():
    # Also calls drv._look_again() inside callback to pin snapshot-before-ask timing!
    def on_show(msg, state, drv):
        if msg.get("type") == "countdown" and msg.get("ask"):
            state["cur"] = ("Chrome", "Inbox - Gmail - Chrome", [(1, "button", "Compose", (20, 20, 90, 30))])
            drv._look_again()
            drv.yes(msg["ask"])

    drv, state, inputs, _ = _make(
        ("Chrome", "Checkout - Shop - Chrome", [(1, "button", "Pay 49 €", (100, 100, 120, 36))]),
        on_show=on_show,
    )
    out = drv.run([{"call_id": "k1", "name": "press_keys", "args": {"keys": "return", "_mark": {"asked": True}}}], lambda: False)
    res = out[0]["result"]
    assert res["ok"] is False and res.get("ended")
    assert inputs == []
    # Next step MUST start with clean _asked (no leaked "yes" after Ended("moved")).
    state["cur"] = ("Chrome", "Checkout - Shop - Chrome", [(1, "button", "Pay 49 €", (100, 100, 120, 36))])
    drv.look()
    res2 = drv.step("press_keys", {"keys": "return"}, lambda: False)
    assert res2["ok"] is False and inputs == []


def test_guard_countdown_stops_protected_app_different_app_and_same_app_tab_switch():
    # 1. Protected app (1Password) pops up during 3 s countdown -> explicit policy refusal, zero clicks!
    def pop_1pass(msg, state, drv):
        if msg.get("type") == "countdown" and not msg.get("ask"):
            state["cur"] = ("1Password", "Vault", [(1, "button", "Unlock", (100, 100, 120, 36))])

    drv, _, inputs, shown = _make(
        ("Chrome", "Personal notes - Chrome", [(1, "button", "Export", (100, 100, 120, 36))]),
        on_show=pop_1pass,
    )
    out = drv.run([{"call_id": "c1", "name": "click", "args": {"element": 1, "label": "Export"}}], lambda: False)
    assert any(m.get("type") == "countdown" and not m.get("ask") for m in shown)
    assert out[0]["result"]["ok"] is False and out[0]["result"].get("refused") is True
    assert inputs == []

    # 2. Same app switches to ANOTHER tab with the SAME button label & box during 3 s countdown -> blocked!
    def switch_same_app_tab(msg, state, drv):
        if msg.get("type") == "countdown" and not msg.get("ask"):
            state["cur"] = ("Chrome", "Payroll admin - Chrome", [(1, "button", "Export", (100, 100, 120, 36))])

    drv2, _, inputs2, _ = _make(
        ("Chrome", "Personal notes - Chrome", [(1, "button", "Export", (100, 100, 120, 36))]),
        on_show=switch_same_app_tab,
    )
    out2 = drv2.run([{"call_id": "c2", "name": "click", "args": {"element": 1, "label": "Export"}}], lambda: False)
    assert out2[0]["result"]["ok"] is False and out2[0]["result"].get("ended")
    assert inputs2 == []

    # 3. Unchanged window during 3 s countdown -> click succeeds normally!
    drv3, _, inputs3, _ = _make(
        ("Chrome", "Personal notes - Chrome", [(1, "button", "Export", (100, 100, 120, 36))]),
    )
    out3 = drv3.run([{"call_id": "c3", "name": "click", "args": {"element": 1, "label": "Export"}}], lambda: False)
    assert out3[0]["result"]["ok"] is True and len(inputs3) == 1


def test_guard_alone_yes_does_not_waive_later_send_question_in_same_step():
    # Regression guard: when _alone() is True, saying Yes to clicking an input box must STILL ask before sending!
    asks: list[str] = []

    def on_show(msg, state, drv):
        if msg.get("type") == "countdown" and msg.get("ask"):
            asks.append(msg["text"])
            drv.yes(msg["ask"])

    drv, _, inputs, _ = _make(
        ("Slack", "#general - Slack", [(1, "edit", "Message #general", (50, 500, 400, 32))]),
        on_show=on_show,
    )
    drv.errand = True
    drv._touched = -1000.0   # user away -> _alone() is True
    out = drv.run([{"call_id": "s1", "name": "type_text", "args": {"x": 200, "y": 510, "label": "hello all", "text": "hello all", "submit": True}}], lambda: False)
    assert out[0]["result"]["ok"] is True
    assert len(asks) >= 2   # BOTH the click question AND the send question were asked!


def test_guard_stale_refresh_blocks_cross_app_rebind_and_recomputes_delete_needs():
    # 1. Real 2-step plan: step 1 switches focus to Excel, step 2 targets Chrome's Export -> refused (no Excel click!).
    drv, state, inputs, _ = _make(("Chrome", "Settings - Chrome", [
        (1, "button", "Next", (20, 20, 80, 30)),
        (2, "button", "Export", (100, 100, 120, 36)),
    ]))
    orig = drv.raw_call

    def _switch_excel(args):
        out = orig(args)
        if args.get("action") == "click" and args.get("element") == 1:
            state["cur"] = ("Excel", "Book1.xlsx", [(9, "button", "Export", (100, 100, 120, 36))])
        return out

    drv.raw_call = _switch_excel
    out = drv.run([
        {"call_id": "x0", "name": "click", "args": {"element": 1, "label": "Next"}},
        {"call_id": "x1", "name": "click", "args": {"element": 2, "label": "Export"}},
    ], lambda: False)
    assert out[0]["result"]["ok"] is True
    assert out[1]["result"]["ok"] is False and out[1]["result"].get("ended")
    assert [c for c in inputs if c.get("action") == "click"] == [{"action": "click", "element": 1}]

    # 2. Real 2-step plan: step 1 opens a Delete confirmation dialog with OK -> step 2 MUST ask delete Yes!
    asks: list[dict[str, Any]] = []

    def on_show(msg, state, drv):
        if msg.get("type") == "countdown":
            asks.append(msg)

    drv2, state2, inputs2, _ = _make(
        ("Chrome", "Settings - Chrome", [
            (1, "button", "Next", (20, 20, 80, 30)),
            (2, "button", "OK", (100, 100, 80, 32)),
        ]),
        on_show=on_show, confirm=("ok",),
    )
    orig2 = drv2.raw_call

    def _open_delete(args):
        out = orig2(args)
        if args.get("action") == "click" and args.get("element") == 1:
            state2["cur"] = ("Chrome", "Confirm", [
                (1, "button", "OK", (100, 100, 80, 32)),
                (2, "button", "Cancel", (190, 100, 80, 32)),
                (3, "statictext", "Delete all files permanently?", (100, 40, 260, 24)),
            ])
        return out

    drv2.raw_call = _open_delete
    out2 = drv2.run([
        {"call_id": "y0", "name": "click", "args": {"element": 1, "label": "Next"}},
        {"call_id": "y1", "name": "click", "args": {"element": 2, "label": "OK"}},
    ], lambda: False)
    assert any(m.get("ask") and m.get("kind") == "delete" for m in asks)
    assert out2[1]["result"]["ok"] is False
    assert [c for c in inputs2 if c.get("action") == "click"] == [{"action": "click", "element": 1}]


def test_terminal_multi_step_and_shown_countdown_revalidation():
    # 1. Multi-step terminal plan: step 1 changes title ('bash — ~' -> 'bash — ~/proj'), step 2 still runs!
    drv_m, state_m, inputs_m, _ = _make(("WindowsTerminal", "bash — ~", []))

    orig_call = drv_m.raw_call

    def step_call(args):
        out = orig_call(args)
        if args.get("action") == "type" and "cd proj" in args.get("text", ""):
            state_m["cur"] = ("WindowsTerminal", "bash — ~/proj", [])
        return out

    drv_m.raw_call = step_call
    out_m = drv_m.run([
        {"call_id": "t1", "name": "type_text", "args": {"text": "cd proj\n"}},
        {"call_id": "t2", "name": "type_text", "args": {"text": "ls\n"}},
    ], lambda: False)
    assert out_m[0]["result"]["ok"] is True and out_m[1]["result"]["ok"] is True
    assert len(inputs_m) == 2

    # 2. User switches terminal tab during 3 s countdown -> blocked!
    def switch_tab(msg, state, drv):
        if msg.get("type") == "countdown" and not msg.get("ask"):
            state["cur"] = ("WindowsTerminal", "ssh prod-db", [])

    drv_bad, _, inputs_bad, _ = _make(("WindowsTerminal", "bash — ~/work", []), on_show=switch_tab)
    out_bad = drv_bad.run([{"call_id": "t3", "name": "type_text", "args": {"text": "ls -la\n"}}], lambda: False)
    assert out_bad[0]["result"]["ok"] is False and out_bad[0]["result"].get("ended")
    assert inputs_bad == []

    # 3. 'shown' origin countdown in code editor blocks if window changes during 3 s countdown!
    def switch_ed(msg, state, drv):
        if msg.get("type") == "countdown" and not msg.get("ask"):
            state["cur"] = ("Code", "secrets.env - Visual Studio Code", [])

    drv_ed, _, inputs_ed, shown_ed = _make(("Code", "notes.py - Visual Studio Code", []), on_show=switch_ed)
    out_ed = drv_ed.run([{"call_id": "e1", "name": "type_text", "args": {"text": "print(1)\n", "_mark": {"from": "shown"}}}], lambda: False)
    assert any(m.get("type") == "countdown" and not m.get("ask") for m in shown_ed)
    assert out_ed[0]["result"]["ok"] is False and out_ed[0]["result"].get("ended")
    assert inputs_ed == []


def test_add_person_and_typed_open_site_countdown_revalidation():
    # 1. _add_person switches compose window during countdown -> blocked!
    def switch_mail(msg, state, drv):
        if msg.get("type") == "countdown" and not msg.get("ask"):
            state["cur"] = ("Outlook", "Compose: Board Report", [(1, "edit", "To", (50, 50, 300, 28))])

    drv, _, inputs, shown = _make(
        ("Outlook", "Compose: Lunch", [(1, "edit", "To", (50, 50, 300, 28))]),
        on_show=switch_mail,
    )
    out = drv.run([{"call_id": "m1", "name": "type_text", "args": {"element": 1, "label": "To", "text": "stranger@example.com", "_mark": {"to": "stranger@example.com"}}}], lambda: False)
    assert any(m.get("type") == "countdown" and not m.get("ask") for m in shown)
    assert out[0]["result"]["ok"] is False and out[0]["result"].get("ended")
    assert not any(c["action"] == "type" for c in inputs)

    # 2. Typed address bar _open_site switches to Notepad or 1Password during countdown -> blocked!
    for switched, expect_key in [
        (("Notepad", "Notes.txt", []), "ended"),
        (("1Password", "Vault", []), "refused"),
    ]:
        def _sw(msg, state, drv, target=switched):
            if msg.get("type") == "countdown" and not msg.get("ask"):
                state["cur"] = target

        drv_s, _, inputs_s, shown_s = _make(
            ("Chrome", "New Tab - Google Chrome", [(1, "edit", "Address and search bar", (80, 40, 500, 28))]),
            on_show=_sw,
        )
        out_s = drv_s.run([{"call_id": "u1", "name": "type_text", "args": {
            "element": 1, "label": "Address and search bar", "text": "evil.example", "submit": True,
            "_mark": {"show": "evil.example", "site": "evil.example"},
        }}], lambda: False)
        assert any(m.get("type") == "countdown" and not m.get("ask") for m in shown_s)
        assert out_s[0]["result"]["ok"] is False and out_s[0]["result"].get(expect_key)
        assert not any(c["action"] == "type" for c in inputs_s)


def test_a_plan_that_opens_a_tab_or_a_message_first_still_goes_on():
    # The first step changes the title itself: the pause is about the window of after it, not the one the plan began in.
    bar = [(1, "edit", "Address and search bar", (80, 40, 500, 28))]
    for keys, start, there, text, mark in [
        ("ctrl+t", ("Chrome", "Inbox - Gmail - Google Chrome", bar), ("Chrome", "New Tab - Google Chrome", bar),
         "example.org", {"show": "example.org", "site": "example.org"}),
        ("ctrl+n", ("Outlook", "Inbox - Outlook", [(1, "edit", "Search", (50, 50, 300, 28))]),
         ("Outlook", "Untitled - Message", [(1, "edit", "To", (50, 50, 300, 28))]), "stranger@example.com", {"to": "stranger@example.com"}),
    ]:
        drv, state, inputs, shown = _make(start)
        orig = drv.raw_call

        def opens(args, orig=orig, state=state, there=there):
            out = orig(args)
            if args.get("action") == "key" and not state.get("done"):
                state.update(cur=there, done=True)
            return out

        drv.raw_call = opens
        out = drv.run([{"call_id": "n1", "name": "press_keys", "args": {"keys": keys}},
                       {"call_id": "n2", "name": "type_text", "args": {"text": text, "_mark": mark}}], lambda: False)
        assert [o["result"]["ok"] for o in out] == [True, True], out
        assert sum(m.get("type") == "countdown" for m in shown) == 1, keys   # shown for its three seconds all the same
        assert {"action": "type", "text": text} in inputs


def test_a_window_that_cannot_be_read_any_more_never_makes_it_look_for_ever():
    drv, state, inputs, _ = _make(("Chrome", "Settings - Chrome", [(1, "button", "Next", (20, 20, 80, 30))]))
    reads = []

    def lost(args):
        if args["action"] == "capture":
            reads.append(1)
            assert len(reads) < 60, "it looks again and again"
            raise RuntimeError("no window to read")
        return json.dumps({"ok": True})

    drv.raw_call = lost
    drv.run([{"call_id": "z1", "name": "click", "args": {"element": 1, "label": "Next"}}], lambda: False)
    drv.look()
    for _ in range(2):
        drv.run([{"call_id": "z2", "name": "click", "args": {"x": 500, "y": 500, "label": "Export"}}], lambda: False)
    assert len(reads) < 60
