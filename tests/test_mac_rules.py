"""What a gesture touches is judged the same on the three systems. The examples are in the Mac app's self-test, which runs
them with the lists the plugin sends."""
import re

import pytest
from test_driver import table

from talaria import commands, driver as hands, safety
from talaria.driver import Driver, Ended, Screen
from talaria.safety import Policy


def test_the_mac_gets_every_list_it_judges_with():
    sent = commands._guard(lambda key, default: default)
    assert sent["code_editors"] == safety._CODE and sent["bank_apps"] == list(safety.BANK_APPS)
    assert {"terminals", "editors", "receives", "erases", "risky"} <= set(sent)
    assert sent["consent"] == safety.CONSENT
    # What tells a site that was named: the Gemini voice has no brain to do it.
    assert set(sent["little"]) >= {"mail", "le"} and set(sent["owners"]) == safety._OWNERS and set(sent["shared_hosts"]) == safety._SHARED_HOSTS
    assert sent["known_as"] == safety._KNOWN_AS and re.search(sent["goes"] + "gmail", "ouvre mon gmail")


def test_what_erases_sends_out_or_runs_something_downloaded_or_hidden():
    examples = table("commands")
    assert len(examples) > 100 and [command for command, wrong in examples if bool(safety.risky(command)) is not wrong] == []


def test_an_app_is_known_by_its_name():
    assert [row for row in table("apps") if [safety.is_terminal(row[0]), safety.is_editor(row[0]), safety.is_code_editor(row[0])] != row[1:]] == []


def test_a_field_is_known_by_its_name():
    def found(label):
        name = hands.fold(label)
        return [safety.receives(label), hands._SEARCH_FIELD_RE.search(name) is not None, hands._looks_for(label), hands._MESSAGE_BOX_RE.search(name) is not None]
    assert [(row[0], found(row[0])) for row in table("fields") if found(row[0]) != row[1:]] == []


def test_where_the_delete_key_puts_something_away():
    assert [place for place, erases in table("places") if (safety._ERASES_RE.search(safety._fold(place)) is not None) is not erases] == []


@pytest.mark.parametrize("script, shown", table("typed"))
def test_what_is_shown_of_a_line_typed_and_changed_key_by_key(monkeypatch, script, shown):
    """« npm test<ctrl+a><return> »: a text, then keys. The Mac app's hands play the same."""
    monkeypatch.setenv("TALARIA_LANG", "fr")
    said, now = [], [0.0]

    def sleep(seconds):
        now[0] += seconds
        if said and said[-1].get("ask"):
            driver.yes(said[-1]["ask"])
    driver = Driver(lambda args: '{"ok": true}', Policy(), show=said.append, platform="darwin", sleep=sleep, clock=lambda: now[0])
    driver.screen = Screen(app="Terminal", title="Terminal")
    monkeypatch.setattr(driver, "_look_again", lambda: None)
    for text, keys in re.findall(r"([^<>]+)|<([^<>]+)>", script):
        name, args = ("type_text", {"text": text}) if text else ("press_keys", {"keys": keys})
        assert driver.step(name, args, lambda: False)["ok"], script
    asked = [("? " if m.get("ask") else "") + m["text"] + (f" — {m['control']}" if m.get("control") else "") for m in said if m["type"] == "countdown"]
    assert " ; ".join(asked) == shown


@pytest.mark.parametrize("app, text, whose, pasted, shown", table("lines"))
def test_what_is_shown_of_a_line_before_it_runs(monkeypatch, app, text, whose, pasted, shown):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    monkeypatch.setattr(hands, "_clipboard", lambda: text)
    said, now = [], [0.0]
    driver = Driver(lambda args: '{"ok": true}', Policy(), show=said.append, platform="darwin", sleep=lambda s: now.append(now.pop() + s), clock=lambda: now[0])
    driver.screen = Screen(app=app, title=app)
    try:
        if pasted:   # "": asked for, in a terminal that Talaria opened itself
            driver.target = "" if whose else app
            driver._paste_there({"_mark": {"asked": whose != "paste"}}, lambda: False)
        else:
            driver._write(text, whose, driver._runs(), lambda: False, ends=True)
    except Ended:
        pass
    asked = [("? " if m.get("ask") else "") + m["text"] + (f" — {m['control']}" if m.get("ask") and m.get("control") else "") for m in said if m["type"] == "countdown"]
    assert (asked or [""]) == [shown]
