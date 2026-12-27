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
