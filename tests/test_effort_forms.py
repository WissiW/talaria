"""Each service reads the effort in a field of its own: Hermes's provider profiles know it, and Talaria asks them. Hermes is played here."""
import sys
from types import SimpleNamespace as NS

import pytest

from talaria import brain

USUAL = {"extra_body": {"reasoning": {"effort": "low"}}}
OFF = {"extra_body": {"reasoning": {"effort": "none"}}}
SENT = ("extra_body", "reasoning_effort", "verbosity", "extra_headers")


class Refused(Exception):
    status_code = 400


def client(says=lambda body: None, base_url="https://api.example.com/v1/", kind="Client", module="openai"):
    """A provider's client. `says`: the words of its refusal for these effort fields, or nothing."""
    calls = []

    def create(**kw):
        calls.append({k: v for k, v in kw.items() if k in SENT})
        if words := says(calls[-1]):
            raise Refused(words)
        return NS(choices=[NS(message=NS(content="ok", tool_calls=[]))])
    made = type(kind, (), {"__module__": module})()
    made.chat, made.base_url = NS(completions=NS(create=create)), base_url
    return made, calls


def hermes(monkeypatch, extras=None, body=None):
    """Hermes's profile of the provider: `extras(config, model)` is its answer, the config it was asked with is kept."""
    asked = []

    class Profile:
        def build_api_kwargs_extras(self, *, reasoning_config=None, supports_reasoning=False, model=None, base_url=None, **rest):
            asked.append({**reasoning_config, **rest})
            return extras(reasoning_config, model) if extras else ({}, {})

        def build_extra_body(self, *, session_id=None, **context):
            return body(context["reasoning_config"], context["model"]) if body else {}
    monkeypatch.setitem(sys.modules, "providers", NS(get_provider_profile=lambda name: Profile() if extras or body else None))
    return asked


def ask(made, provider, effort, model="m", times=1):
    complete = brain.hermes_complete(model, provider, resolve=lambda *a, **k: (made, model), effort=effort)
    for _ in range(times):
        complete([], [])


def top(config, _model):
    return {}, {"reasoning_effort": config["effort"]}


def toggle(config, _model):   # DeepSeek's and Z.AI's way
    if not config["enabled"]:
        return {"thinking": {"type": "disabled"}}, {}
    return {"thinking": {"type": "enabled", "clear_thinking": False}}, {"reasoning_effort": config["effort"]}


@pytest.mark.parametrize("extras, effort, sent", [
    (top, "low", {"reasoning_effort": "low"}),
    (top, "none", {"reasoning_effort": "none"}),
    (toggle, "low", {"reasoning_effort": "low"}),   # nothing asks it to think, nor to keep old thoughts
    (toggle, "none", {"extra_body": {"thinking": {"type": "disabled"}}}),
])
def test_the_effort_is_written_the_way_the_service_reads_it(monkeypatch, extras, effort, sent):
    hermes(monkeypatch, extras)
    made, calls = client()
    ask(made, "custom:mine", effort)
    assert calls == [sent]


@pytest.mark.parametrize("provider, url", [("nous", "https://inference-api.nousresearch.com/v1/"), ("openrouter", "https://openrouter.ai/api/v1/"),
                                           ("custom:router", "https://openrouter.ai/api/v1/")])
@pytest.mark.parametrize("effort, sent", [("low", USUAL), ("none", OFF)])
def test_nous_and_openrouter_get_what_they_always_got(monkeypatch, provider, url, effort, sent):
    asked = hermes(monkeypatch, top)
    made, calls = client(base_url=url)
    ask(made, provider, effort)
    assert calls == [sent] and asked == []


def test_a_profile_that_reads_the_usual_form_never_gets_enabled(monkeypatch):
    """« enabled » turns the adaptive thinking of a Claude subscription on: Talaria never asked for it."""
    hermes(monkeypatch, lambda config, _m: ({"reasoning": dict(config)}, {"hermes_auxiliary": True}))
    for effort, sent in (("low", USUAL), ("none", OFF)):
        made, calls = client()
        ask(made, "claude-subscription", effort)
        assert calls == [sent]


def test_only_the_effort_is_taken_from_a_profile(monkeypatch):
    hermes(monkeypatch, lambda config, _m: ({"tags": ["x"], "reasoning_split": True}, {"reasoning_effort": "low", "verbosity": "low", "extra_headers": {}}))
    made, calls = client()
    ask(made, "custom:mine", "low")
    assert calls == [{"reasoning_effort": "low"}]


@pytest.mark.parametrize("said, sent", [
    ({"thinking_config": {"includeThoughts": True, "thinkingLevel": "low"}, "max_output_tokens": 9}, {"thinking_config": {"thinkingLevel": "low"}}),
    ({"extra_body": {"google": {"thinking_config": {"include_thoughts": True, "thinking_level": "low"}}}},
     {"extra_body": {"google": {"thinking_config": {"thinking_level": "low"}}}}),
])
def test_gemini_reads_a_thinking_level(monkeypatch, said, sent):
    hermes(monkeypatch, body=lambda config, _m: said)
    made, calls = client()
    ask(made, "gemini", "low")
    assert calls == [{"extra_body": sent}]


def broken(*_a, **_k):
    raise TypeError("another Hermes")


@pytest.mark.parametrize("module", [None, NS(), NS(get_provider_profile=broken), NS(get_provider_profile=lambda name: NS()),
                                    NS(get_provider_profile=lambda name: NS(build_api_kwargs_extras=broken, build_extra_body=broken)),
                                    NS(get_provider_profile=lambda name: None)])
def test_another_hermes_leaves_the_form_as_it_was(monkeypatch, module):
    monkeypatch.setitem(sys.modules, "providers", module)
    made, calls = client()
    ask(made, "custom:mine", "low")
    assert calls == [USUAL]


def test_a_profile_with_no_word_on_the_effort_leaves_the_form_as_it_was(monkeypatch):
    for said, effort, sent in (({"preserve_thinking": True}, "none", OFF), ({"thinking": {"type": "adaptive"}}, "low", USUAL)):
        hermes(monkeypatch, lambda config, _m, said=said: (said, {}))
        made, calls = client()
        ask(made, "alibaba", effort)
        assert calls == [sent]


@pytest.mark.parametrize("url", ["https://api.openai.com/v1/", "https://api.x.ai/v1/"])
def test_a_service_hermes_has_no_words_for_is_asked_in_its_documented_ones(monkeypatch, url):
    hermes(monkeypatch)
    made, calls = client(base_url=url)
    ask(made, "openai-api", "low")
    assert calls == [{"reasoning_effort": "low"}]


def test_groq_gets_the_level_asked_for(monkeypatch):
    """Hermes writes « default » for any level there, from the time Groq had no levels: the longest one now."""
    hermes(monkeypatch, lambda config, _m: ({}, {"reasoning_effort": "default" if config["enabled"] else "none"}))
    made, calls = client(base_url="https://api.groq.com/openai/v1/")
    ask(made, "custom:groq", "low")
    assert calls == [{"reasoning_effort": "low"}]


def test_lm_studio_is_asked_without_its_list_of_levels(monkeypatch):
    asked = hermes(monkeypatch, top)
    made, calls = client(base_url="http://127.0.0.1:1234/v1/")
    ask(made, "lmstudio", "none")
    assert calls == [{"reasoning_effort": "none"}] and asked[0]["lmstudio_reasoning_options"] == []


@pytest.mark.parametrize("model, effort, sent", [
    ("kimi-k3", "none", {"reasoning_effort": "low"}),   # it knows no « thinking »: an « off » there would be lost, and it thinks at its longest
    ("k3", "none", {"reasoning_effort": "low"}),        # its name on Kimi Code
    ("kimi-k3", "low", {"reasoning_effort": "low"}),
    ("kimi-k2.6", "none", {"extra_body": {"thinking": {"type": "disabled"}}}),
    ("kimi-k2.6", "low", USUAL),                        # a switch, no levels: nothing to write
])
def test_kimi_has_levels_or_a_switch_never_both(monkeypatch, model, effort, sent):
    hermes(monkeypatch, toggle)
    made, calls = client(base_url="https://api.moonshot.ai/v1/")
    ask(made, "kimi-coding", effort, model=model)
    assert calls == [sent]


@pytest.mark.parametrize("model, effort, sent", [
    ("glm-5.4", "low", {"reasoning_effort": "low"}),
    ("glm-5.4", "none", {"reasoning_effort": "low"}),   # it always thinks, and refuses « disabled »
    ("glm-5.2", "none", {"extra_body": {"thinking": {"type": "disabled"}}}),
])
def test_glm_5_4_has_the_levels_of_5_3(monkeypatch, model, effort, sent):
    """Its documentation says so; this Hermes knows GLM up to 5.3."""
    def said(config, name):
        if "glm-5.3" in name:
            return {"thinking": {"type": "enabled"}}, {"reasoning_effort": config["effort"] if config["enabled"] else "low"}
        return {"thinking": {"type": "enabled" if config["enabled"] else "disabled"}}, {}
    hermes(monkeypatch, said)
    made, calls = client(base_url="https://api.z.ai/api/paas/v4/")
    ask(made, "zai", effort, model=model)
    assert calls == [sent]


@pytest.mark.parametrize("effort, sent", [("low", USUAL), ("none", OFF)])
def test_hermes_own_translators_keep_the_usual_form(monkeypatch, effort, sent):
    hermes(monkeypatch, top)
    made, calls = client(kind="CodexAuxiliaryClient", module="agent.auxiliary_client")
    ask(made, "openai-codex", effort)
    assert calls == [sent]


@pytest.mark.parametrize("model, effort, adapts, off, sent", [
    ("claude-sonnet-5", "low", True, {}, USUAL),
    ("claude-sonnet-5", "none", True, {"thinking": {"type": "disabled"}}, {"extra_body": {"reasoning": {"enabled": False, "effort": "none"}}}),
    ("claude-fable-5", "none", True, {}, USUAL),   # it always thinks: its lowest level
    ("claude-sonnet-4-5", "none", False, {}, {"extra_body": {"reasoning": {"enabled": False, "effort": "none"}}}),   # it thinks only when asked
    ("MiniMax-M3", "none", False, {}, OFF),   # nobody says what it does when nothing is asked
])
def test_none_stops_the_thinking_of_a_claude_key(monkeypatch, model, effort, adapts, off, sent):
    monkeypatch.setitem(sys.modules, "agent", NS())
    monkeypatch.setitem(sys.modules, "agent.anthropic_adapter",
                        NS(_thinking_kwargs=lambda config, model, limit: off, _supports_adaptive_thinking=lambda model: adapts))
    made, calls = client(kind="AnthropicAuxiliaryClient", module="agent.auxiliary_client")
    ask(made, "anthropic", effort, model=model)
    assert calls == [sent]


@pytest.mark.parametrize("extras, effort, tried", [
    (top, "minimal", ["minimal", "low", None]),
    (top, "low", ["low", None]),
    (top, "none", ["none", "low", None]),
    (toggle, "none", [{"type": "disabled"}, "low", None]),
    (lambda config, _m: ({}, {"reasoning_effort": "low"}), "none", ["low", None]),   # the same words are not sent twice
])
def test_a_refused_effort_is_left_out_in_every_form_and_never_sent_again(monkeypatch, extras, effort, tried):
    hermes(monkeypatch, extras)
    made, calls = client(lambda body: "property 'reasoning_effort' is unsupported" if body else None)
    ask(made, "custom:mine", effort, times=2)
    assert [c.get("reasoning_effort") or c.get("extra_body", {}).get("thinking") for c in calls] == [*tried, None]


def test_openai_with_tools_is_asked_again_without_thinking(monkeypatch):
    """Its older form of request runs tools at « none » only, on some models: without any level it would be refused for good."""
    hermes(monkeypatch)
    made, calls = client(lambda body: None if body.get("reasoning_effort") == "none" else
                         "Function tools with reasoning_effort are not supported for this model. Use /v1/responses or set reasoning_effort to 'none'.",
                         base_url="https://api.openai.com/v1/")
    ask(made, "openai-api", "low", times=2)
    assert [c.get("reasoning_effort") for c in calls] == ["low", "none", "none"]


def test_a_service_that_refuses_everything_is_not_asked_for_ever(monkeypatch):
    hermes(monkeypatch)
    made, calls = client(lambda body: "set reasoning_effort to 'none'" if body.get("reasoning_effort") != "none" else "reasoning_effort is unsupported",
                         base_url="https://api.openai.com/v1/")
    with pytest.raises(Refused):
        ask(made, "openai-api", "low")
    assert [c.get("reasoning_effort") for c in calls] == ["low", "none", None]


def test_the_profile_is_asked_once_not_at_every_turn(monkeypatch):
    asked = hermes(monkeypatch, top)
    made, calls = client()
    ask(made, "custom:mine", "low", times=3)
    assert len(calls) == 3 and len(asked) == 1
