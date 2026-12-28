"""talaria_do: the errand goes to the app, the answer comes back, Stop cancels it."""
import json

import pytest

from talaria.brain import SPOKEN
from talaria.errand import run_errand


class App:
    def __init__(self, polls_before_done=2, running=True, takes=True):
        self.polls, self.running, self.takes, self.sent = polls_before_done, running, takes, []

    def ask(self, request):
        self.sent.append(request)
        if not self.running:
            return None
        cmd = request["cmd"]
        if cmd == "state":
            return {"ok": True}
        if cmd == "errand":
            return {"ok": True, "id": "hermes-1"} if self.takes else {"ok": False, "error": "busy"}
        if cmd == "errand_result":
            self.polls -= 1
            return {"ok": True, "done": self.polls <= 0, "text": "Done.", "steps": ["Opening Calendar"]}
        return {"ok": True}


def go(app, **kw):
    kw.setdefault("interrupted", lambda: False)
    return json.loads(run_errand("Move the call", ask=app.ask, sleep=lambda s: None, platform="darwin",
                                 wake=lambda a, s: False, **kw))


def test_the_answer_and_steps_come_back():
    out = go(App())
    assert out["ok"] and out["answer"] == "Done." and out["steps"] == ["Opening Calendar"]


def test_stop_cancels_the_errand_in_the_app():
    app = App(polls_before_done=99)
    out = go(app, interrupted=lambda: len(app.sent) > 3)
    assert out["stopped"] == "stopped_by_user" and app.sent[-1] == {"cmd": "errand_cancel", "which": "hermes-1"}


def test_a_session_that_ended_first_is_not_an_answer():
    app = App(polls_before_done=1)
    ask = app.ask
    app.ask = lambda request: {**ask(request), **({"failed": True, "text": "Screen sharing refused."} if request["cmd"] == "errand_result" else {})}
    out = go(app)
    assert not out["ok"] and "Screen sharing refused." in out["error"] and out["steps"] == ["Opening Calendar"]


def test_too_long_is_cancelled():
    app = App(polls_before_done=99)
    ticks = iter(range(0, 10000, 50))
    out = go(app, clock=lambda: next(ticks), limit=100)
    assert not out["ok"] and app.sent[-1]["cmd"] == "errand_cancel"


def test_no_app_points_to_computer_use():
    assert "computer_use" in go(App(running=False))["error"]


def test_a_busy_app_says_so():
    assert "busy" in go(App(takes=False))["error"]


def test_the_screen_is_not_given_to_an_agent_called_with_the_key_held():
    out = json.loads(run_errand("Clique sur Envoyer", ask=lambda r: {"ok": True} if r["cmd"] == "state" else {"ok": False, "error": "behind"},
                                interrupted=lambda: False, platform="darwin"))
    assert out["ok"] is False and "Use computer_use" not in out["error"] and "another way" in out["error"]


def test_an_unknown_system():
    out = json.loads(run_errand("x", interrupted=lambda: False, platform="sunos5", ask=lambda r: None,
                                wake=lambda a, s: False))
    assert "computer_use" in out["error"]


def test_linux_and_windows_use_the_companion():
    for system in ("linux", "win32"):
        app = App()
        out = json.loads(run_errand("Move the call", interrupted=lambda: False, ask=app.ask, sleep=lambda s: None,
                                    platform=system, wake=lambda a, s: False))
        assert out["ok"] is True


def test_empty_task():
    assert not json.loads(run_errand(" ", interrupted=lambda: False))["ok"]


class Stuck(App):
    """An app that did three things and is still at it."""
    steps = ["Opening Mail", "Typing", "Clicking “Send”"]

    def ask(self, request):
        if request["cmd"] == "errand_result" and len([r for r in self.sent if r["cmd"] == "errand_result"]) > 2:
            return super().ask(request) and None   # closed, or crashed
        answer = super().ask(request)
        return {**answer, "steps": self.steps} if request["cmd"] == "errand_result" else answer


def test_whatever_ends_it_early_the_agent_knows_what_was_already_done():
    ticks = iter(range(0, 10000, 50))
    app = Stuck(polls_before_done=99)
    stopped = go(app, interrupted=lambda: len(app.sent) > 3)
    late = go(Stuck(polls_before_done=99), clock=lambda: next(ticks), limit=100)
    gone = go(Stuck(polls_before_done=99))
    for out, words in ((stopped, "stopped"), (late, "No answer after"), (gone, "stopped answering")):
        assert not out["ok"] and words in json.dumps(out)
        assert out["steps"] == Stuck.steps and "do not repeat" in out["note"]


def test_nothing_done_yet_has_nothing_to_repeat():
    out = go(App(polls_before_done=99), interrupted=lambda: True)
    assert out["stopped"] == "stopped_by_user" and "steps" not in out


@pytest.mark.parametrize("why", ["no_yes", "unsent", "hands_first", "hermes_no", "moved", "not_shown", "unsaid_paste"])
def test_an_errand_that_was_not_done_says_why_to_the_agent_and_nothing_else(why):
    """Else the agent reads « ok » and a question, and may answer it itself, or delete the file its own way. Most of these waited for no yes."""
    app = App(polls_before_done=1)
    ask = app.ask
    app.ask = lambda request: {**ask(request), **({"ended": True, "text": SPOKEN[why]["en"]} if request["cmd"] == "errand_result" else {})}
    out = go(app)
    assert out["ok"] is True and out["done"] is False and "needs_yes" not in out and "their yes" not in out["note"]
    assert out["answer"] == SPOKEN[why]["en"] and out["steps"] == ["Opening Calendar"]
    assert "Do not do it another way" in out["note"]
    assert "done" not in go(App())


def test_the_time_a_question_waits_is_not_the_errand_s():
    app = App(polls_before_done=6)
    ask = app.ask
    app.ask = lambda request: {**ask(request), **({"asking": True} if request["cmd"] == "errand_result" and 1 < app.polls else {})}
    ticks = iter(range(0, 10000, 30))
    assert go(app, clock=lambda: next(ticks), limit=100)["answer"] == "Done."
    app = App(polls_before_done=6)
    ticks = iter(range(0, 10000, 30))
    assert "No answer after 100 s" in go(app, clock=lambda: next(ticks), limit=100)["error"]


def test_what_goes_back_to_the_agent_is_covered():
    app = App()
    ask = app.ask
    app.ask = lambda request: {**ask(request), **({"text": "Le compte FR76 3000 6000 0112 3456 7890 189 est ouvert.", "steps": ["Je clique sur « Carte 4242 4242 4242 4242 »"]}
                                                 if request["cmd"] == "errand_result" else {})}
    out = go(app)
    assert out["answer"] == "Le compte [masqué] est ouvert." and out["steps"] == ["Je clique sur « Carte [masqué] »"]
