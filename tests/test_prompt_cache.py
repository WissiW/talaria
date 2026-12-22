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
        messages(" Tables."), [])
    parts = calls[0]["messages"][0]["content"]
    assert parts[0] == {"type": "text", "text": "fixed rules", "cache_control": {"type": "ephemeral"}}
    assert parts[1] == {"type": "text", "text": brain.REQUEST_RULES + " Tables."}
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


def test_hermes_own_claude_subscription_client_refuses_before_sending_and_is_asked_again_its_way():
    """It takes the system text as one string and no required tool, and says so with a plain ValueError: no HTTP status."""
    calls = []

    def create(**kw):
        calls.append(kw)
        if not isinstance(kw["messages"][0]["content"], str):
            raise ValueError("System content must be text")
        if kw.get("tool_choice", "auto") != "auto":
            raise ValueError("Only n=1 and tool_choice=auto are supported")
        return NS(choices=[NS(message=NS(content="ok", tool_calls=[]))])
    made = NS(chat=NS(completions=NS(create=create)), models=NS(list=lambda: None))
    complete = brain.hermes_complete("claude-x", resolve=lambda *a, **k: (made, "claude-x"))
    tools = [{"type": "function", "function": {"name": "act", "parameters": {}}}]
    assert complete(messages(" x"), tools, "required").content == "ok"
    assert calls[-1]["messages"][0] == messages(" x")[0]
    assert "call finish" in calls[-1]["messages"][-1]["content"][-1]["text"]   # what it cannot require is said
    first = len(calls)
    assert complete(messages(), tools, "required").content == "ok"
    assert len(calls) == first + 1, "learned once: the next request goes straight through"
