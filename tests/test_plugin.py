"""Talaria adds to Hermes and stays out of the way when it is off."""
import hashlib
import json
import re
import sys
import types
from pathlib import Path

import pytest
import yaml

import talaria
from talaria import Talaria, mac_app
from talaria.brain import spoken
from talaria.errand import run_errand

ROOT = Path(__file__).resolve().parent.parent / "talaria"
CAPTURE = json.dumps({"app": "1Password", "elements": [{"index": 1, "label": "Copy"}]})


class Ctx:
    def __init__(self, **settings):
        self.settings = settings

    def get_config(self, key, default=None):
        return self.settings.get(key, default)


def see(plugin, session, capture=CAPTURE):
    plugin.post_tool_call("computer_use", {"action": "capture"}, capture, session_id=session)


def test_the_hooks_it_takes_are_the_ones_it_declares():
    hooks = []
    ctx = Ctx()
    for name in ("register_tool", "register_command", "register_cli_command", "register_skill"):
        setattr(ctx, name, lambda *a, **k: None)
    ctx.register_hook = lambda name, _: hooks.append(name)
    talaria.register(ctx)
    assert hooks == yaml.safe_load((ROOT / "plugin.yaml").read_text(encoding="utf-8"))["provides_hooks"] and "pre_transcription" in hooks


def test_an_errand_waits_for_hermes_s_own_approval_and_always_covers_that_very_text_only(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    plugin = Talaria(Ctx())
    task = "Dans Mail, réponds à Paul :\n  « Oui »"

    def asked(text, who="a"):
        return plugin.pre_tool_call("talaria_do", {"task": text}, session_id=who)
    assert asked(task)["action"] == "approve" and asked(task)["message"] == f"Talaria va faire ça sur ton écran : {task}"
    assert asked(task)["rule_key"] == asked(f" {task}\n", "b")["rule_key"] == "talaria:errand:" + hashlib.sha256(task.encode()).hexdigest()
    for other in (task.lower(), task.replace("\n  ", " "), task.replace("Oui", "Non"), task.replace("Oui", "O\u200bui")):
        assert asked(other)["rule_key"] != asked(task)["rule_key"] and asked(other)["message"].endswith(other)
    assert plugin.pre_tool_call("talaria_do", {"task": " "}) is None


def test_the_errand_that_was_approved_is_the_one_that_leaves():
    left, task = [], " Réponds à Paul :\n\n  « Oui  »\n"
    ask = lambda request: left.append(request) or ({"ok": True, "id": "h-1"} if request["cmd"] == "errand" else {"ok": True, "done": True, "text": "Fait."})  # noqa: E731
    run_errand(task, interrupted=lambda: False, ask=ask, sleep=lambda s: None, platform="darwin")
    [sent] = [r["text"] for r in left if r["cmd"] == "errand"]
    assert Talaria(Ctx()).pre_tool_call("talaria_do", {"task": task})["message"].endswith(sent)


@pytest.mark.parametrize("language", ["fr", "en", "es", "de"])
def test_the_agent_called_with_the_key_held_has_no_hands_on_the_screen(monkeypatch, language):
    monkeypatch.setenv("TALARIA_LANG", language)
    order = "Compare les trois devis\n\n" + spoken("behind")
    monkeypatch.setenv("TALARIA_LANG", "en")   # Hermes runs it elsewhere, and does not know the app's language
    plugin = Talaria(Ctx())
    plugin.pre_llm_call(session_id="a", user_message=order)
    hands = [("talaria_do", {"task": "Clique sur Envoyer"}), ("talaria_batch", {"steps": []}), ("computer_use", {"action": "click", "element": 1})]
    assert [plugin.pre_tool_call(tool, args, session_id="a")["action"] for tool, args in hands] == ["block"] * 3
    assert plugin.pre_tool_call("web_search", {"query": "x"}, session_id="a") is None
    assert [(plugin.pre_tool_call(tool, args, session_id="b") or {}).get("action") for tool, args in hands] == ["approve", None, None]
    plugin.pre_llm_call(session_id="a", user_message="Vas-y, clique")   # they came to that conversation, and ask it there
    assert plugin.pre_tool_call("talaria_do", {"task": "Clique sur Envoyer"}, session_id="a")["action"] == "approve"


def hermes(monkeypatch, *, finite=False, **bound):
    """What a turn of Hermes says of itself, bound to it and not in the environment."""
    session = types.ModuleType("gateway.session_context")
    session.get_session_env = lambda name, default="": bound.get(name, default)
    turn = types.ModuleType("gateway.session_finite")
    turn.is_finite_turn = lambda: finite
    for name, module in (("gateway", types.ModuleType("gateway")), ("gateway.session_context", session), ("gateway.session_finite", turn)):
        monkeypatch.setitem(sys.modules, name, module)


def asks(**accessors):
    ctx = Ctx()
    for name, value in accessors.items():
        setattr(ctx, name, value if callable(value) else lambda value=value: value)
    return ctx


def lost(*_):
    raise RuntimeError("no session here")


ERRAND = {"task": "Dans Mail, réponds à Paul : oui"}
NOBODY = {
    "a cron job": (dict(HERMES_CRON_SESSION="1"), {}, {}),
    "a cron job, by the plugin's own way": ({}, {}, dict(current_cron_execution=object())),
    "hermes chat -q": ({}, dict(HERMES_SINGLE_QUERY_SESSION="1"), {}),
    "hermes chat -q, taken in by a gateway": (dict(finite=True), {}, {}),
    "a webhook": ({}, {}, dict(session_surface="webhook")),
    "a program's call": ({}, {}, dict(session_surface="api_server")),
    "a turn Hermes starts by itself": ({}, {}, dict(turn_origin="kanban_wake")),
    "a helper of another agent": ({}, {}, dict(in_delegated_child=True)),
    "a detached fork": ({}, {}, dict(fork_origin="background_review")),
    "nobody knows": ({}, {}, dict(session_surface=lost)),
}


@pytest.mark.parametrize("bound, environment, accessors", NOBODY.values(), ids=NOBODY.keys())
def test_an_errand_never_starts_where_nobody_can_say_yes(monkeypatch, bound, environment, accessors):
    """Whatever Hermes's approvals are set to there: off, or `cron_mode: approve`, Hermes would say yes to its own question."""
    started = []
    monkeypatch.setattr(talaria, "run_errand", lambda task, **_: started.append(task) or "{}")
    if bound:
        hermes(monkeypatch, **bound)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    plugin = Talaria(asks(**accessors))
    verdict = plugin.pre_tool_call("talaria_do", ERRAND, session_id="a")
    assert verdict["action"] == "block" and "nobody" in verdict["message"].lower()
    refused = json.loads(plugin.errand_handler(ERRAND))   # reached without the hook
    assert refused == {"ok": False, "error": verdict["message"]} and not started


def test_in_the_isolated_host_the_question_goes_through_the_plugin_s_own_way_only(monkeypatch):
    """There, this process belongs to no turn: what it finds in itself says nothing."""
    monkeypatch.setitem(sys.modules, "hermes_cli.plugin_host_child", types.ModuleType("hermes_cli.plugin_host_child"))
    hermes(monkeypatch, HERMES_CRON_SESSION="1")
    assert Talaria(asks(session_source="desktop")).pre_tool_call("talaria_do", ERRAND)["action"] == "approve"
    for source in ("oneshot", "tool"):   # a script's `hermes chat -q`, or one that another program starts
        assert Talaria(asks(session_source=source)).pre_tool_call("talaria_do", ERRAND)["action"] == "block", source


def test_an_errand_of_a_person_in_a_conversation_still_goes_to_hermes_s_approval(monkeypatch):
    started = []
    monkeypatch.setattr(talaria, "run_errand", lambda task, **_: started.append(task) or "{}")
    hermes(monkeypatch)
    plugin = Talaria(asks(current_cron_execution=None, session_surface="desktop", turn_origin=None, in_delegated_child=False, fork_origin="", session_source="oneshot"))
    assert plugin.pre_tool_call("talaria_do", ERRAND)["action"] == "approve"
    plugin.errand_handler(ERRAND)
    assert started == [ERRAND["task"]]


def test_other_conversations_are_untouched():
    plugin = Talaria(Ctx())
    see(plugin, "a")
    assert plugin.pre_tool_call("computer_use", {"action": "click", "element": 1}, session_id="a") is None
    assert plugin.pre_llm_call(session_id="a") is None


def test_live_mode_is_per_conversation():
    plugin = Talaria(Ctx())
    plugin.slash("on", session_id="a")
    see(plugin, "a")
    see(plugin, "b")
    assert plugin.pre_tool_call("computer_use", {"action": "click", "element": 1}, session_id="a")["action"] == "block"
    assert plugin.pre_tool_call("computer_use", {"action": "click", "element": 1}, session_id="b") is None
    assert "Talaria live control" in plugin.pre_llm_call(session_id="a")["context"]
    plugin.slash("off", session_id="a")
    assert plugin.pre_llm_call(session_id="a") is None


def test_the_rails_hold_inside_a_batch_even_when_live_mode_is_off():
    seen = []

    def pipeline(tool, args, **ids):
        seen.append(plugin.pre_tool_call(tool, args, session_id="a"))
        return json.dumps({"ok": True})
    plugin = Talaria(Ctx(), pipeline=pipeline, interrupted=lambda: False)
    see(plugin, "a", json.dumps({"app": "Mail", "elements": [{"index": 1, "label": "Envoyer"}]}))
    plugin.batch_handler({"steps": [{"action": "click", "element": 1}], "verify": "none"}, session_id="a")
    assert seen[0]["action"] == "approve"


def test_one_yes_never_covers_another_button():
    plugin = Talaria(Ctx(guard_scope="everywhere"))
    keys = set()
    for label in ("Envoyer", "Supprimer"):
        see(plugin, "a", json.dumps({"app": "Mail", "elements": [{"index": 1, "label": label}]}))
        keys.add(plugin.pre_tool_call("computer_use", {"action": "click", "element": 1}, session_id="a")["rule_key"])
    assert len(keys) == 2


def test_one_yes_to_an_access_never_covers_another_access():
    """The button has the same name in every dialog: its window tells them apart, and « Always » is for that one."""
    plugin = Talaria(Ctx(guard_scope="everywhere"))

    def key(sentence, **click):
        labels = [sentence, "Ne pas autoriser", "Autoriser"]
        see(plugin, "a", json.dumps({"app": "Alerte", "elements": [{"index": i, "label": label, "bounds": [0, 40 * i, 100, 30]} for i, label in enumerate(labels, 1)]}))
        return plugin.pre_tool_call("computer_use", {"action": "click", **click}, session_id="a")["rule_key"]
    for click in ({"element": 3}, {"coordinate": [50, 130]}, {"action": "key", "keys": "return"}, {"action": "key", "keys": "space"}, {"action": "type", "text": "\n"}):
        micro = key("« Zoom » souhaite utiliser le micro.", **click)
        assert micro == key("« Zoom » souhaite utiliser le micro.", **click) != key("« Zoom » souhaite contrôler cet ordinateur.", **click)


def test_what_the_catalogue_says_is_what_happens():
    """Inside Hermes its approvals decide; in the app a yes is always waited for. And a first install turns two of Hermes's tools on."""
    said = " ".join(yaml.safe_load((ROOT / "plugin.yaml").read_text(encoding="utf-8"))["description"].split())
    for text in (said, " ".join(talaria.__doc__.split())):
        assert "deletions confirmed" not in text and "Hermes's approvals" in text
    assert "waits for your yes, and no answer means no, whatever Hermes's approvals are set to" in said
    assert "changes none of Hermes's own settings" not in said and "turns on Hermes's computer_use and browser tools" in said


def test_versions_agree():
    version = yaml.safe_load((ROOT / "plugin.yaml").read_text(encoding="utf-8"))["version"]
    assert json.loads((ROOT / "dashboard" / "manifest.json").read_text(encoding="utf-8"))["version"] == version
    assert json.loads((ROOT / "companion" / "package.json").read_text(encoding="utf-8"))["version"] == version
    its = re.search(r"CFBundleShortVersionString</key><string>([\d.]+)<", (ROOT / "app" / "build.sh").read_text(encoding="utf-8"))[1]
    # The Mac app keeps the number of the version that last changed it: the one already built and published is still the good one.
    assert its == version or mac_app.ready() and [int(n) for n in its.split(".")] < [int(n) for n in version.split(".")]
    assert talaria.__doc__
