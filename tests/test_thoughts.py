"""DeepSeek and Kimi want back, with every reply, the thoughts that came before it (their documentation: error 400 without them)."""
import json
import sys
from types import SimpleNamespace as NS

import pytest

from talaria import brain

STEP = {"steps": [{"tool": "open_app", "args": {"name": "Notes"}}]}


class Refused(Exception):
    status_code = 400


def hermes(wants):
    return NS(reasoning_replay_route=lambda _mode, provider, _model, _url: NS(pad=wants(provider)))


def service(monkeypatch, *replies, wants=lambda provider: provider == "deepseek", streamed=True):
    """A service that thinks, then calls a tool: `replies` are (thought, id, tool, arguments). It checks what comes back, as DeepSeek says it does."""
    monkeypatch.setitem(sys.modules, "agent", NS())
    monkeypatch.setitem(sys.modules, "agent.message_sanitization", hermes(wants))
    script, asked = list(replies), []

    def create(**kw):
        asked.append(kw["messages"])
        if wants("deepseek") and any(m["role"] == "assistant" and not m.get("reasoning_content") for m in kw["messages"]):
            raise Refused("The reasoning_content in the thinking mode must be passed back to the API.")
        thought, i, name, args = script.pop(0)
        made = NS(index=0, id=i, function=NS(name=name, arguments=json.dumps(args)))
        if not streamed:
            return NS(choices=[NS(message=NS(content=None, reasoning_content=thought, tool_calls=[made]), finish_reason="tool_calls")], usage=None)

        def chunk(end=None, **delta):
            return NS(choices=[NS(delta=NS(**{"content": None, "tool_calls": None, **delta}), finish_reason=end)], usage=None)
        half = len(thought) // 2
        return iter([chunk(reasoning_content=thought[:half]), chunk(reasoning_content=thought[half:]), chunk(tool_calls=[made]), chunk("tool_calls")])
    return NS(chat=NS(completions=NS(create=create)), models=NS(list=lambda: [])), asked


def run(made, provider, times=1):
    sent = []
    mind = brain.Brain(brain.hermes_complete("m", provider, resolve=lambda *a, **k: (made, "m"), effort="low"), provider=provider)
    for n in range(times):
        mind.run({"id": f"t{n}", "text": "Ouvre Notes"}, sent.append, lambda _i: {"results": [
            {"call_id": c["call_id"], "result": {"ok": True, "landed": True}} for m in sent for c in m.get("calls") or [m.get("call")] if c]})
    return sent


FIRST = ("I open Notes first.", "c1", "act", STEP)
LAST = ("It is open.", "c2", "finish", {"text": "C'est ouvert."})


@pytest.mark.parametrize("streamed", [True, False])
def test_the_thoughts_go_back_with_the_reply_they_led_to(monkeypatch, streamed):
    made, asked = service(monkeypatch, FIRST, LAST, streamed=streamed)
    sent = run(made, "deepseek")
    assert [m for m in sent if m["type"] in ("done", "error")][-1]["type"] == "done"
    assert [m["reasoning_content"] for m in asked[1] if m["role"] == "assistant"] == ["I open Notes first."]


def test_the_thoughts_go_back_under_the_other_name_too(monkeypatch):
    """Kimi Code speaks Claude's form: Hermes's translator hands its thoughts over as `reasoning`, and reads them as `reasoning_content`."""
    asked = []

    def create(**kw):
        asked.append(kw["messages"])
        call = NS(id="c1", function=NS(name="act", arguments=json.dumps(STEP)))
        return NS(choices=[NS(message=NS(content=None, reasoning="I open Notes first.", tool_calls=[call]), finish_reason="tool_calls")], usage=None)
    monkeypatch.setitem(sys.modules, "agent", NS())
    monkeypatch.setitem(sys.modules, "agent.message_sanitization", hermes(lambda provider: True))
    complete = brain.hermes_complete("k3", "kimi-coding", resolve=lambda *a, **k: (NS(chat=NS(completions=NS(create=create))), "k3"))
    said = [{"role": "assistant", "tool_calls": [{"id": "c1"}]}]
    list(complete.stream([], []))
    list(complete.stream(said, []))
    assert asked[1][0]["reasoning_content"] == "I open Notes first."


def test_an_earlier_request_has_none_left_and_still_passes(monkeypatch):
    made, asked = service(monkeypatch, FIRST, LAST, ("Again.", "c3", "act", STEP), ("Done.", "c4", "finish", {"text": "Voilà."}))
    sent = run(made, "deepseek", times=2)
    assert [m["type"] for m in sent if m["type"] in ("done", "error")] == ["done", "done"]
    assert all(m["reasoning_content"] for m in asked[-1] if m["role"] == "assistant")


@pytest.mark.parametrize("provider, wants", [("nous", lambda *a: True), ("openrouter", lambda *a: True), ("custom:mine", lambda *a: False)])
def test_nobody_else_gets_them(monkeypatch, provider, wants):
    made, asked = service(monkeypatch, FIRST, LAST, wants=wants)
    monkeypatch.setitem(sys.modules, "agent.message_sanitization", hermes(wants))
    complete = brain.hermes_complete("m", provider, resolve=lambda *a, **k: (made, "m"))
    said = [{"role": "assistant", "content": "ok"}]
    try:
        list(complete.stream(said, []))
    except Refused:
        pass
    assert asked[0] is said


def test_bedrock_never_gets_them(monkeypatch):
    """Its documentation takes the thoughts of DeepSeek out before the reply goes back."""
    monkeypatch.setitem(sys.modules, "agent", NS())
    monkeypatch.setitem(sys.modules, "agent.message_sanitization", hermes(lambda provider: True))
    made, asked = type("BedrockAuxiliaryClient", (), {})(), []
    made.chat = NS(completions=NS(create=lambda **kw: asked.append(kw["messages"]) or NS(choices=[NS(message=NS(content="ok", tool_calls=[]))])))
    said = [{"role": "assistant", "content": "ok"}]
    brain.hermes_complete("us.deepseek.v3-v1:0", "bedrock", resolve=lambda *a, **k: (made, "us.deepseek.v3-v1:0"))(said, [])
    assert asked[0] is said


def test_a_gateway_that_does_not_know_the_field_is_asked_again_without_it(monkeypatch):
    """DeepSeek behind a strict gateway: the name of the model says « thoughts », the gateway says « unknown field »."""
    made, asked = service(monkeypatch, FIRST, LAST, ("", "c3", "act", STEP), ("", "c4", "finish", {"text": "Voilà."}),
                          wants=lambda *a: False)
    answer, tried = made.chat.completions.create, []

    def create(**kw):
        tried.append(kw["extra_body"])
        if any("reasoning_content" in m for m in kw["messages"]):
            raise Refused("messages.2.assistant.reasoning_content: Extra inputs are not permitted")
        return answer(**kw)
    made.chat.completions.create = create
    monkeypatch.setitem(sys.modules, "agent.message_sanitization", hermes(lambda provider: True))
    sent = run(made, "custom:gateway", times=2)
    assert [m["type"] for m in sent if m["type"] in ("done", "error")] == ["done", "done"]
    assert len(tried) == 5 and all(t == {"reasoning": {"effort": "low"}} for t in tried)   # one refusal in all, and the effort stays


@pytest.mark.parametrize("module", [None, NS()])
def test_a_hermes_that_does_not_say_leaves_the_messages_alone(monkeypatch, module):
    made, asked = service(monkeypatch, FIRST, wants=lambda *a: False)
    monkeypatch.setitem(sys.modules, "agent.message_sanitization", module)
    said = [{"role": "assistant", "content": "ok"}]
    list(brain.hermes_complete("m", "deepseek", resolve=lambda *a, **k: (made, "m")).stream(said, []))
    assert asked[0] is said
