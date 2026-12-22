"""Before a send, the countdown says what leaves and to whom: what was typed, and what the screen shows."""
import json

import pytest

from talaria import live, live_rtc
from talaria.driver import Driver, parse_capture
from talaria.safety import Policy

SLACK = """capture mode=ax 1000x500 app=Slack window='Paul Martin (DM) - Slack'
  #1 AXTextField 'Message Paul Martin' @ (300, 400, 300, 30)
  #2 AXButton 'Envoyer' @ (900, 450, 80, 40)
"""
TEAM = SLACK.replace("Paul Martin (DM)", "Équipe").replace("Message Paul Martin", "Message Équipe")


def sends(summary, *steps, lang="fr", monkeypatch=None, looks=False):
    """The countdowns shown while these steps run, a turn each when `looks`."""
    shown, clock = [], {"t": 0.0}
    monkeypatch.setenv("TALARIA_LANG", lang)
    d = Driver(lambda a: summary if a["action"] == "capture" else json.dumps({"ok": True}), Policy.from_settings(lambda k, v: v),
               show=shown.append, sleep=lambda s: clock.__setitem__("t", clock["t"] + s), clock=lambda: clock["t"], platform="linux",
               browser=lambda u: None)
    d.look()
    for step in steps:
        d.run([{"call_id": "c", "name": step[0], "args": step[1]}], lambda: False)
        if looks:
            d.look()
    return [m["text"] for m in shown if m["type"] == "countdown"]


SEND = ("click", {"element": 2, "label": "Envoyer", "intent": "send", "to": "Paul Martin"})
TEXT = ("type_text", {"element": 1, "text": "ok pour demain"})


@pytest.mark.parametrize("looks", [False, True])
def test_a_send_says_the_words_and_the_person(monkeypatch, looks):
    assert sends(SLACK, TEXT, SEND, monkeypatch=monkeypatch, looks=looks) == ["J'envoie à Paul Martin : « ok pour demain »"]


def test_a_person_the_screen_does_not_show_is_not_named(monkeypatch):
    assert sends(TEAM, TEXT, SEND, monkeypatch=monkeypatch) == ["J'envoie dans « Équipe » : « ok pour demain »"]


def test_the_send_button_alone_and_the_return_key_say_it_too(monkeypatch):
    quiet = ("click", {"element": 2, "label": "Envoyer"})   # the model did not say it sends: the button does
    key = ("press_keys", {"keys": "return", "intent": "send"})
    for step in (quiet, key, ("press_keys", {"keys": "cmd+return"})):
        assert sends(SLACK, TEXT, step, monkeypatch=monkeypatch) == ["J'envoie dans « Paul Martin (DM) » : « ok pour demain »"]


def test_one_message_typed_and_sent_at_once_counts_down_once(monkeypatch):
    step = ("type_text", {"element": 1, "text": "ok pour demain", "submit": True, "intent": "send", "to": "Paul Martin"})
    assert sends(SLACK, step, monkeypatch=monkeypatch) == ["J'envoie à Paul Martin : « ok pour demain »"]


def test_nothing_typed_by_talaria_the_window_says_what_leaves(monkeypatch):
    mail = SLACK.replace("Paul Martin (DM) - Slack", "Re: Billet - Thunderbird").replace("app=Slack", "app=Thunderbird")
    assert sends(mail, SEND, monkeypatch=monkeypatch) == ["J'envoie à Paul Martin : « Re: Billet »"]
    assert sends(mail, TEXT, SEND, monkeypatch=monkeypatch) == ["J'envoie à Paul Martin, dans « Re: Billet » : « ok pour demain »"]
    bare = ("click", {"element": 2, "label": "Envoyer", "intent": "send"})
    assert sends(mail, bare, monkeypatch=monkeypatch) == ["J'envoie : « Re: Billet »"]
    assert sends(mail.replace(" window='Re: Billet - Thunderbird'", ""), bare, monkeypatch=monkeypatch) == ["Envoyer"]


def test_a_message_typed_as_a_send_then_sent_is_still_said(monkeypatch):
    typed = ("type_text", {"element": 1, "text": "ok pour demain", "intent": "send"})
    said = "J'envoie dans « Paul Martin (DM) » : « ok pour demain »"
    assert sends(SLACK, typed, ("click", {"element": 2, "label": "Envoyer"}), monkeypatch=monkeypatch) == [said, said]


def test_words_already_sent_or_searched_are_not_said_again(monkeypatch):
    bare = ("click", {"element": 2, "label": "Envoyer", "intent": "send"})
    assert sends(SLACK, TEXT, bare, bare, monkeypatch=monkeypatch)[1] == "J'envoie : « Paul Martin (DM) »"
    search = ("type_text", {"element": 1, "text": "SNCF", "submit": True})
    assert sends(SLACK, search, bare, monkeypatch=monkeypatch) == ["J'envoie : « Paul Martin (DM) »"]


def test_long_words_are_cut_and_a_deletion_is_not_a_message(monkeypatch):
    long = ("type_text", {"element": 1, "text": "Bonjour Paul,\n" + "je te confirme le rendez-vous de vendredi " * 5})
    said = sends(SLACK, long, SEND, monkeypatch=monkeypatch)[0]
    assert said.startswith("J'envoie à Paul Martin : « Bonjour Paul, je te confirme") and said.endswith("… »") and len(said) < 100
    bin_ = SLACK.replace("Envoyer", "Supprimer")
    assert sends(bin_, TEXT, ("click", {"element": 2, "label": "Supprimer", "intent": "delete"}), monkeypatch=monkeypatch) == ["Supprimer"]


def test_in_the_four_languages(monkeypatch):
    assert [sends(SLACK, TEXT, SEND, lang=code, monkeypatch=monkeypatch)[0] for code in ("en", "es", "de")] == [
        "I'm sending to Paul Martin: “ok pour demain”", "Envío a Paul Martin: «ok pour demain»", "Ich sende an Paul Martin: „ok pour demain“"]


def test_the_window_title_is_read_from_both_forms_of_capture():
    assert parse_capture(SLACK).title == "Paul Martin (DM) - Slack"
    assert parse_capture(json.dumps({"app": "Slack", "window_title": "Équipe - Slack", "elements": []})).title == "Équipe - Slack"


def test_the_model_is_asked_who_gets_it():
    tools = {t["name"]: t["parameters"]["properties"] for t in live_rtc.function_tools()}
    assert all("to" in tools[name] for name in ("click", "type_text", "press_keys"))
    assert "`to`" in next(line for line in live.SYSTEM_INSTRUCTION.replace("\\\n", "").splitlines() if "Set `intent`" in line)
