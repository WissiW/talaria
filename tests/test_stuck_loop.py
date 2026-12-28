"""Regression tests: _stuck_on stops repeated unchanged / seen=False loops without aborting valid progress."""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

from talaria.brain import Brain, _stuck_on, spoken


def _call(n: int, name: str, args: dict):
    return NS(id=f"c{n}", function=NS(name=name, arguments=json.dumps(args)))


def test_stuck_on_counts_repeated_unchanged_click():
    failed: dict[str, int] = {}
    calls = [{"call_id": "c1", "name": "click", "args": {"label": "Dark mode"}}]
    assert _stuck_on(failed, {"c1": {"ok": True, "unchanged": True}}, calls) == ""
    assert _stuck_on(failed, {"c1": {"ok": True, "unchanged": True}}, calls) == "dark mode"


def test_stuck_on_counts_repeated_unseen_open():
    failed: dict[str, int] = {}
    calls = [{"call_id": "c1", "name": "open_app", "args": {"name": "Notes"}}]
    assert _stuck_on(failed, {"c1": {"ok": True, "seen": False}}, calls) == ""
    assert _stuck_on(failed, {"c1": {"ok": True, "seen": False}}, calls) == "notes"


def test_stuck_on_ignores_skipped_cancelled_and_plain_ok():
    failed: dict[str, int] = {}
    calls = [{"call_id": "c1", "name": "open_app", "args": {"name": "Notes"}}]
    assert _stuck_on(failed, {"c1": {"ok": True, "seen": False, "skipped": True}}, calls) == ""
    assert _stuck_on(failed, {"c1": {"ok": True, "seen": False, "cancelled": True}}, calls) == ""
    assert _stuck_on(failed, {"c1": {"ok": True, "unchanged": True, "skipped": True}}, calls) == ""
    assert _stuck_on(failed, {"c1": {"ok": True, "unchanged": True, "cancelled": True}}, calls) == ""
    assert _stuck_on(failed, {"c1": {"ok": True, "unchanged": False, "seen": None}}, calls) == ""
    assert _stuck_on(failed, {"c1": {"ok": True, "seen": True}}, calls) == ""
    assert _stuck_on(failed, {"c1": {"ok": True}}, calls) == ""
    assert failed == {}


def test_stuck_on_allows_two_unchanged_clicks_in_one_batch_and_stops_on_next_turn():
    failed: dict[str, int] = {}
    batch = [
        {"call_id": "c1", "name": "click", "args": {"label": "Next"}},
        {"call_id": "c2", "name": "click", "args": {"label": "Next"}},
    ]
    res = {"c1": {"ok": True, "unchanged": True}, "c2": {"ok": True, "unchanged": True}}
    # One reply with repeated presses must still let the model look at the screen before stopping.
    assert _stuck_on(failed, res, batch) == ""
    assert _stuck_on(failed, res, batch) == "next"


def test_stuck_on_does_not_abort_when_later_step_in_turn_succeeds():
    failed: dict[str, int] = {}
    turn1 = [
        {"call_id": "c1", "name": "open_url", "args": {"url": "https://example.com"}},
        {"call_id": "c2", "name": "click", "args": {"label": "Item 1"}},
    ]
    turn2 = [
        {"call_id": "c3", "name": "open_url", "args": {"url": "https://example.com"}},
        {"call_id": "c4", "name": "click", "args": {"label": "Item 2"}},
    ]
    assert _stuck_on(failed, {"c1": {"ok": True, "seen": False}, "c2": {"ok": True}}, turn1) == ""
    assert _stuck_on(failed, {"c3": {"ok": True, "seen": False}, "c4": {"ok": True}}, turn2) == ""


def test_stuck_on_clears_soft_count_after_clean_success():
    failed: dict[str, int] = {}
    calls = [{"call_id": "c1", "name": "open_app", "args": {"name": "Notes"}}]
    assert _stuck_on(failed, {"c1": {"ok": True, "seen": False}}, calls) == ""
    assert _stuck_on(failed, {"c1": {"ok": True, "seen": True}}, calls) == ""
    assert _stuck_on(failed, {"c1": {"ok": True, "seen": False}}, calls) == ""


def test_stuck_on_distinguishes_case_sensitive_url_paths():
    failed: dict[str, int] = {}
    c1 = [{"call_id": "c1", "name": "open_url", "args": {"url": "https://example.org/Guide"}}]
    c2 = [{"call_id": "c2", "name": "open_url", "args": {"url": "https://example.org/guide"}}]
    assert _stuck_on(failed, {"c1": {"ok": True, "seen": False}}, c1) == ""
    assert _stuck_on(failed, {"c2": {"ok": True, "seen": False}}, c2) == ""


def test_brain_stops_after_two_unchanged_clicks_including_mac_element_fallback(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "en")
    turns = 0

    def complete(messages, tools):
        nonlocal turns
        turns += 1
        # macOS click by renumbered element with empty label; hand returns resolved `clicked` label.
        return NS(content="", tool_calls=[_call(turns, "click", {"element": 3 + turns, "label": ""})])

    sent: list[dict] = []

    def receive(task_id):
        return {
            "results": [{"call_id": f"c{turns}", "result": {"ok": True, "unchanged": True, "clicked": "Dark mode"}}],
            "elements": "",
        }

    Brain(complete, stream=None, max_steps=6).run({"id": "t1", "text": "Toggle dark mode"}, sent.append, receive)
    done = [m for m in sent if m["type"] == "done"]
    assert turns == 2
    assert done and done[-1]["text"] == spoken("stuck_on", what="dark mode")


def test_brain_stops_after_two_unseen_open_app_attempts(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "en")
    turns = 0

    def complete(messages, tools):
        nonlocal turns
        turns += 1
        return NS(content="", tool_calls=[_call(turns, "open_app", {"name": "Notes"})])

    sent: list[dict] = []

    def receive(task_id):
        return {"results": [{"call_id": f"c{turns}", "result": {"ok": True, "seen": False}}], "elements": ""}

    Brain(complete, stream=None, max_steps=6).run({"id": "t1", "text": "Open Notes"}, sent.append, receive)
    done = [m for m in sent if m["type"] == "done"]
    assert turns == 2
    assert done and done[-1]["text"] == spoken("stuck_on", what="notes")


def _played(turns):
    """Runs a request whose screens and results are given: how many replies the model gave, and the last words."""
    replies, sent = [0], []

    def complete(messages, tools):
        t = replies[0]
        replies[0] += 1
        if t >= len(turns):
            return NS(content="All done.", tool_calls=[])
        name, args, _, _ = turns[t]
        return NS(content="", tool_calls=[_call(t, name, args)])

    def receive(_):
        _, _, result, elements = turns[replies[0] - 1]
        return {"results": [{"call_id": f"c{replies[0] - 1}", "result": result}], "elements": elements}

    Brain(complete, stream=None).run({"id": "t1", "text": "go"}, sent.append, receive)
    return replies[0], [m for m in sent if m["type"] in ("done", "error")][-1]["text"]


def test_unconfirmed_clicks_go_on_while_the_screen_moves():
    unsure = {"ok": True, "clicked": "Next", "unchanged": True}
    slides = [("click", {"label": "Next"}, unsure, f"[1] button Next\n[2] text Slide {n}") for n in (2, 3, 4)]
    assert _played(slides) == (4, "All done.")
    still = [("click", {"label": "Dark mode"}, unsure, "[1] switch Dark mode")] * 3
    assert _played(still)[0] == 2   # nothing moved between the two: stopped, as before


def test_a_slow_app_and_a_page_opened_again_later_are_not_a_loop():
    unseen, ok = {"ok": True, "seen": False}, {"ok": True}
    slow = [("open_app", {"name": "Photos"}, unseen, "[1] desktop"), ("wait", {"seconds": 5}, ok, "[1] splash"),
            ("open_app", {"name": "Photos"}, unseen, "[1] splash 2"), ("click", {"label": "New"}, ok, "[1] document")]
    assert _played(slow) == (5, "All done.")
    a, b = {"url": "https://a.example/x"}, {"url": "https://b.example/y"}
    pages = [("open_url", a, unseen, "[1] page A"), ("click", {"label": "Copy"}, ok, "[1] page A"),
             ("open_url", b, unseen, "[1] page B"), ("open_url", a, unseen, "[1] page A")]
    assert _played(pages) == (5, "All done.")


def test_real_failures_still_count_when_the_screen_moves():
    failed = {"ok": False, "error": "not there"}
    lost = [("click", {"label": "Send"}, failed, f"[1] clock {n}") for n in range(4)]
    assert _played(lost)[0] == 2
