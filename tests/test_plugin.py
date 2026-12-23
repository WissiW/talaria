"""Talaria adds to Hermes and stays out of the way when it is off."""
import json
from pathlib import Path

import pytest
import yaml

import talaria
from talaria import Talaria
from talaria.brain import spoken

ROOT = Path(__file__).resolve().parent.parent / "talaria"
CAPTURE = json.dumps({"app": "1Password", "elements": [{"index": 1, "label": "Copy"}]})


class Ctx:
    def __init__(self, **settings):
        self.settings = settings

    def get_config(self, key, default=None):
        return self.settings.get(key, default)


def see(plugin, session, capture=CAPTURE):
    plugin.post_tool_call("computer_use", {"action": "capture"}, capture, session_id=session)


def test_an_errand_waits_for_hermes_s_own_approval_and_always_covers_that_one_only(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    plugin = Talaria(Ctx())
    first = plugin.pre_tool_call("talaria_do", {"task": "Dans Mail, réponds à Paul : oui"}, session_id="a")
    assert first["action"] == "approve" and first["message"] == "Talaria va faire ça sur ton écran : Dans Mail, réponds à Paul : oui"
    keys = [plugin.pre_tool_call("talaria_do", {"task": task}, session_id=who)["rule_key"] for task, who in (
        ("Dans Mail, réponds à Paul : oui", "b"), ("dans mail,  réponds à Paul : oui ", "a"), ("Dans Mail, réponds à Paul : non", "a"))]
    assert first["rule_key"] == keys[0] == keys[1] != keys[2] and first["rule_key"].startswith("talaria:errand:")
    assert plugin.pre_tool_call("talaria_do", {"task": " "}) is None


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


def test_versions_agree():
    version = yaml.safe_load((ROOT / "plugin.yaml").read_text(encoding="utf-8"))["version"]
    assert json.loads((ROOT / "dashboard" / "manifest.json").read_text(encoding="utf-8"))["version"] == version
    assert f"<string>{version}</string>" in (ROOT / "app" / "build.sh").read_text(encoding="utf-8")
    assert talaria.__doc__
