"""The brain's effort reaches the model; a model that refuses it is asked again without; choose keeps it."""
from types import SimpleNamespace as NS

from talaria import brain, commands


class Refused(Exception):
    status_code = 400


def fake_client(refuse=False):
    calls = []

    def create(**kw):
        calls.append(kw)
        if refuse and "extra_body" in kw:
            raise Refused("reasoning is not supported for this model")
        return NS(choices=[NS(message=NS(content="ok", tool_calls=[]))])
    made = NS(chat=NS(completions=NS(create=create)), models=NS(list=lambda: None))
    return made, calls


def test_the_effort_is_sent():
    made, calls = fake_client()
    complete = brain.hermes_complete("m", "nous", resolve=lambda *a, **k: (made, "m"), effort="low")
    complete([], [])
    assert calls[0]["extra_body"] == {"reasoning": {"effort": "low"}}


def test_a_model_that_refuses_it_is_asked_again_without_and_never_again():
    made, calls = fake_client(refuse=True)
    complete = brain.hermes_complete("m", "nous", resolve=lambda *a, **k: (made, "m"), effort="minimal")
    complete([], []); complete([], [])
    assert ["extra_body" in c for c in calls] == [True, True, False, False]   # minimal, low, then without


def test_no_effort_sends_nothing():
    made, calls = fake_client()
    brain.hermes_complete("m", "nous", resolve=lambda *a, **k: (made, "m"))([], [])
    assert "extra_body" not in calls[0]


def test_choose_keeps_the_effort_and_refuses_an_unknown_one():
    saved = {}
    out = commands.choose(lambda k, d: d, saved.__setitem__, effort="medium")
    assert out["ok"] and saved == {"brain_effort": "medium"} and out["effort"] == "medium"
    assert not commands.choose(lambda k, d: d, saved.__setitem__, effort="max")["ok"]


def test_default_clears_the_effort():
    saved = {}
    assert commands.choose(lambda k, d: d, saved.__setitem__, effort="default")["ok"] and saved == {"brain_effort": ""}


def test_colour_is_kept_and_checked():
    saved = {}
    assert commands.choose(lambda k, d: d, saved.__setitem__, color="#8B5CF6")["color"] == "#8b5cf6"
    assert commands.choose(lambda k, d: d, saved.__setitem__, color="theme")["ok"] and saved["color"] == ""
    assert not commands.choose(lambda k, d: d, saved.__setitem__, color="red; x")["ok"]
