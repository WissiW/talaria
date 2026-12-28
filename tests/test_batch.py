"""talaria_batch: order, stopping, confirmation, and the capture at the end."""
import base64
import io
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


@pytest.mark.parametrize("hooks", [True, False])
def test_two_steps_that_ask_run_nothing_and_are_done_one_at_a_time(hooks):
    desk = Desk(labels={1: "Payer 45 €", 2: "Envoyer"})
    out = json.loads(run_batch({"steps": [{"action": "click", "element": 2}, {"action": "click", "element": 1}]}, dispatch=desk.dispatch, policy=Policy(), screen=lambda: desk.state,
                               record_capture=lambda r: None, interrupted=lambda: False, hooks_active=hooks))
    assert out["ok"] is False and "one at a time" in out["error"] and desk.calls == []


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


CARD, IBAN = "4242 4242 4242 4242", "FR76 3000 6000 0112 3456 7890 189"
CAPTURE = "\n".join(["capture mode=som 500x250 app=Notes window='Compte " + IBAN + "'", "2 interactable element(s):",
                     "  (shareable screenshot saved to /tmp/computer_use_1.png)",
                     "  (full element tree with untruncated labels saved to /tmp/elements_1.json — read_file/search_files it if you need dropped label text or elements beyond the cap)",
                     "  #1 AXStaticText 'Carte " + CARD + "' @ (300, 150, 100, 20)", "  #2 AXButton 'Envoyer' @ (10, 10, 80, 20)"])


def batch(result, answers=None):
    desk = Desk(answers=answers)
    inner = desk.dispatch
    return run_batch({"steps": STEPS[:1]}, dispatch=lambda tool, args: result if args["action"] == "capture" else inner(tool, args), policy=Policy(),
                     screen=lambda: desk.state, record_capture=lambda r: None, interrupted=lambda: False, hooks_active=True, sleep=lambda s: None)


def test_the_capture_at_the_end_is_covered_and_names_no_file():
    payload = {"mode": "ax", "app": "Notes", "window_title": f"Compte {IBAN}", "elements": [{"index": 1, "role": "AXStaticText", "label": f"Carte {CARD}", "bounds": [1, 1, 9, 9]}],
               "summary": CAPTURE + "\n  (response truncated to 1 of 2 elements; the full tree is in elements_file — read_file/search_files it, or pass app= to narrow scope)",
               "elements_file": "/tmp/elements_1.json", "screenshot_path": "/tmp/computer_use_1.png"}
    out = batch(json.dumps(payload), {1: {"ok": True, "message": f"clicked Carte {CARD}"}})
    assert not any(word in out for word in ("4242", "3000 6000", "elements_file", "elements_1", "screenshot_path", "computer_use_1", "read_file"))
    told = json.loads(out)
    assert told["capture"]["elements"][0]["label"] == "Carte [masqué]" and "Compte [masqué]" in told["capture"]["summary"] and "'Envoyer'" in told["capture"]["summary"]
    assert told["talaria_batch"]["steps"][0]["message"] == "clicked Carte [masqué]"


def picture(size=(500, 250)):
    Image = pytest.importorskip("PIL.Image")
    out = io.BytesIO()
    Image.new("RGB", size, "white").save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


def envelope(summary, image):
    return {"_multimodal": True, "content": [{"type": "text", "text": summary}, {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image}"}}],
            "text_summary": summary, "meta": {"mode": "som", "width": 500, "height": 250, "elements_file": "/tmp/elements_1.json", "screenshot_path": "/tmp/computer_use_1.png"}}


def test_no_picture_at_the_end_when_the_windows_title_holds_a_number():
    out = batch(envelope(CAPTURE, "AAAA"))
    assert not any(word in json.dumps(out) for word in ("4242", "3000 6000", "elements_1", "computer_use_1"))
    assert [part["type"] for part in out["content"]] == ["text", "text"] and "n'est donc pas joint" in out["content"][1]["text"]


def test_no_picture_at_the_end_when_a_control_holds_a_number():
    """Its place is the screen's, the picture is the window's, and nothing says where its corner is: a box would fall beside the number."""
    out = batch(envelope(CAPTURE.replace(IBAN, "courant"), picture()))
    assert [part["type"] for part in out["content"]] == ["text", "text"] and "n'est donc pas joint" in out["content"][1]["text"]
    assert "Carte [masqué]" in out["content"][0]["text"], "the list still leaves"
    same = envelope(CAPTURE.replace(IBAN, "courant").replace(CARD, "bleue"), picture())
    assert batch(same)["content"][1] == same["content"][1], "nothing to cover: the picture is Hermes's own"


def test_a_step_that_failed_is_covered_before_its_message_is_cut():
    out = batch("x" * 290 + f" {CARD}", {1: {"ok": False, "error": f"no {CARD}"}})
    assert "4242" not in out
