"""Claude keeps the fixed rules in its prompt cache; the rules of one request stay outside; a refusal drops the marker."""
from types import SimpleNamespace as NS

from talaria import brain


class Refused(Exception):
    status_code = 400


def fake_client(refuse=False):
    calls = []

    def create(**kw):
        calls.append(kw)
        if refuse and isinstance(kw["messages"][0]["content"], list):
            raise Refused("cache_control is not permitted here")
        return NS(choices=[NS(message=NS(content="ok", tool_calls=[]))])
    return NS(chat=NS(completions=NS(create=create)), models=NS(list=lambda: None)), calls


def messages(extra=""):
    system = "fixed rules" + (brain.REQUEST_RULES + extra if extra else "")
    return [{"role": "system", "content": system}, {"role": "user", "content": "hi"}]


def test_claude_caches_the_fixed_rules_only():
    made, calls = fake_client()
    brain.hermes_complete("anthropic/claude-sonnet-5.5", resolve=lambda *a, **k: (made, "anthropic/claude-sonnet-5.5"))(
        messages(" Blender."), [])
    parts = calls[0]["messages"][0]["content"]
    assert parts[0] == {"type": "text", "text": "fixed rules", "cache_control": {"type": "ephemeral"}}
    assert parts[1] == {"type": "text", "text": brain.REQUEST_RULES + " Blender."}
    assert calls[0]["messages"][1] == {"role": "user", "content": "hi"}


def test_without_request_rules_there_is_one_part():
    made, calls = fake_client()
    brain.hermes_complete("claude-x", resolve=lambda *a, **k: (made, "claude-x"))(messages(), [])
    assert len(calls[0]["messages"][0]["content"]) == 1


def test_other_models_get_the_plain_text():
    made, calls = fake_client()
    brain.hermes_complete("gpt-6", resolve=lambda *a, **k: (made, "gpt-6"))(messages(" x"), [])
    assert isinstance(calls[0]["messages"][0]["content"], str)


def test_a_refusal_drops_the_marker_for_good():
    made, calls = fake_client(refuse=True)
    complete = brain.hermes_complete("claude-x", resolve=lambda *a, **k: (made, "claude-x"))
    complete(messages(), []); complete(messages(), [])
    assert [isinstance(c["messages"][0]["content"], list) for c in calls] == [True, False, False]
