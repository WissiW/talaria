"""talaria_batch: order, stopping, confirmation, and the capture at the end."""
import json

import pytest

from talaria.batch import run_batch, validate_steps
from talaria.safety import Policy
from talaria.tracker import ScreenState


class Desk:
    """Stand-in for Hermes's computer_use."""

    def __init__(self, app="Notes", labels=None, answers=None, device=""):
        self.state = ScreenState(app=app, labels=labels or {1: "Search", 2: "Envoyer"}, device=device)
        self.answers, self.calls = answers or {}, []

    def dispatch(self, tool, args):
        assert tool == "computer_use"
        self.calls.append(args)
        return json.dumps(self.answers.get(len(self.calls), {"ok": True}))

    def run(self, steps, hooks=True, interrupted=lambda: False, **args):
        out = run_batch({"steps": steps, **args}, dispatch=self.dispatch, policy=Policy(), screen=lambda: self.state,
                        record_capture=lambda r: None, interrupted=interrupted, hooks_active=hooks, sleep=lambda s: None)
        return json.loads(out)["talaria_batch"]

    @property
    def actions(self):
        return [c["action"] for c in self.calls]


STEPS = [{"action": "click", "element": 1}, {"action": "type", "text": "facture"}, {"action": "key", "keys": "return"}]


def test_steps_run_in_order_then_one_capture_of_the_same_app_and_device():
    desk = Desk(device="user")
    summary = desk.run(STEPS)
    assert summary["ok"] and summary["completed"] == 3
    assert desk.actions == ["click", "type", "key", "capture"]
    assert desk.calls[-1]["app"] == "Notes" and all(c["device"] == "user" for c in desk.calls)


def test_stops_at_the_first_failure():
    desk = Desk(answers={2: {"ok": False, "error": "nope"}})
    summary = desk.run(STEPS)
    assert summary["stopped"] == "step_failed" and summary["completed"] == 1
    assert desk.actions == ["click", "type", "capture"]


def test_a_blocked_step_never_reaches_the_screen():
    desk = Desk(app="1Password")
    assert desk.run(STEPS, verify="none")["stopped"] == "blocked"
    assert desk.calls == []


def test_a_send_stops_the_batch_when_hermes_cannot_ask():
    desk = Desk()
    assert desk.run([{"action": "click", "element": 2}], hooks=False, verify="none")["stopped"] == "needs_confirmation"
    assert desk.calls == []


def test_the_stop_button_runs_nothing_more():
    desk = Desk()
    summary = desk.run(STEPS, interrupted=lambda: len(desk.calls) >= 1)
    assert summary["stopped"] == "stopped_by_user" and desk.actions == ["click"]


def test_a_lost_window_is_not_clicked_blindly():
    desk = Desk(answers={1: {"ok": False, "error": "No active window"}})
    original = desk.dispatch

    def moved(tool, args):
        out = original(tool, args)
        if args["action"] == "capture":
            desk.state = ScreenState(app="Notes", labels={1: "Delete everything"})
        return out
    desk.dispatch = moved
    summary = desk.run([{"action": "click", "element": 1}], verify="none")
    assert summary["steps"][0]["code"] == "stale_target" and desk.actions == ["click", "capture"]


@pytest.mark.parametrize("steps", [None, [], ["click"], [{"action": "capture"}], [{"action": "click", "app": "Mail"}],
                                   [{"action": "wait"}] * 13])
def test_bad_plans_are_refused(steps):
    assert validate_steps(steps, 12)
