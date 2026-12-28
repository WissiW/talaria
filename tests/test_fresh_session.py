"""« fresh »: between two sessions on a Mac, the same process goes on, with a new mind."""
import io
import json
import threading
import time
from types import SimpleNamespace as NS

import pytest

from talaria import brain, commands, journal, live_rtc

A = {"type": "task", "id": "typed-1", "text": "Range la facture ZEBRE", "image": "AAAA", "marks": True}
B = {"type": "task", "id": "typed-2", "text": "oui", "image": "AAAA", "marks": True}


@pytest.fixture
def drive(monkeypatch):
    """Each line once what it waits for has come: a request its answer, « fresh » its « ready »."""
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])

    def go(lines, settings=None, memory=lambda: ""):
        asked, out, settings = [], io.StringIO(), {} if settings is None else settings
        monkeypatch.setattr(brain, "profile_memory", memory)

        def complete(messages, tools, *a, **k):
            asked.append(json.dumps([messages, tools], ensure_ascii=False))
            return NS(content="", tool_calls=[NS(id="c0", function=NS(name="finish", arguments=json.dumps({"text": "Je le confie à ton agent ?"})))])

        def answers():
            return sum(json.loads(line)["type"] in ("done", "error", "ready") for line in out.getvalue().splitlines(keepends=True) if line.endswith("\n"))

        def feed():
            for line in lines:
                if callable(line):
                    line()
                    continue
                before, limit = answers(), time.monotonic() + 5
                yield json.dumps(line) + "\n"
                while line["type"] in ("task", "fresh") and answers() == before and time.monotonic() < limit:
                    time.sleep(0.01)
        brain.serve(lambda key, default: settings.get(key, default), stdin=feed(), stdout=out, complete=complete, dispatch=lambda name, args: "{}")
        go.said = [json.loads(line) for line in out.getvalue().splitlines()]
        return asked, [m for m in go.said if m["type"] == "ready"]
    return go


def test_the_next_session_knows_nothing_of_the_last_one_and_says_again_what_is_protected(drive):
    settings, notes = {}, ["Aime le thé"]

    def change():
        settings["blocked_apps"], notes[0] = ["Banque Test"], "Aime le café"
    asked, readies = drive([A, change, {"type": "fresh"}, B], settings, lambda: notes[0])
    assert ["Banque Test" in json.dumps(ready["guard"]) for ready in readies] == [False, True]
    assert "ZEBRE" in asked[0] and "ZEBRE" not in asked[-1] and "Je le confie" not in asked[-1]
    assert "Aime le café" in asked[-1] and "Aime le thé" not in asked[-1]


def test_it_goes_on_only_while_it_is_the_plugin_of_today(drive, monkeypatch):
    written = [1]
    monkeypatch.setattr(brain, "_written", lambda: written[0])
    assert [r["fresh"] for r in drive([{"type": "fresh"}])[1]] == [True, True]
    assert [r["fresh"] for r in drive([lambda: written.append(written.pop() + 1), {"type": "fresh"}])[1]] == [True, False]   # updated since
    monkeypatch.setattr(brain, "LIVES_S", -1)
    assert [r["fresh"] for r in drive([])[1]] == [False]


def test_with_one_long_conversation_the_next_session_knows_how_the_last_one_ended(drive, monkeypatch):
    """The Mac writes a session down a little after its end, and « fresh » comes before."""
    told = ["Toi : le début"]
    monkeypatch.setattr(journal, "recent", lambda: told[0])
    asked, _ = drive([A, {"type": "fresh"}, lambda: told.__setitem__(0, "Toi : la toute fin"), B, {**B, "id": "typed-3"}], {"journal_one": True})
    assert "le début" in asked[0] and [("la toute fin" in a, a.count("Plus tôt, dans la discussion")) for a in asked[-2:]] == [(True, 1)] * 2


def test_approvals_turned_back_on_after_a_session_are_told_in_the_next(drive, monkeypatch):
    mode = ["manual"]
    monkeypatch.setattr(commands, "approvals_mode", lambda: mode[0])
    drive([A, lambda: mode.__setitem__(0, "off"), {"type": "fresh"}, lambda: mode.__setitem__(0, "manual"), B])
    told = [m.get("mode") or m.get("approvals") for m in drive.said if m["type"] in ("ready", "approvals")]
    assert told == ["manual", "off", "manual"]


def test_a_tool_set_up_in_hermes_is_there_at_the_next_session(drive, monkeypatch):
    tools = []
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: list(tools))
    search = {"type": "function", "function": {"name": "web_search", "description": "CHERCHE", "parameters": {"type": "object", "properties": {}}}}
    asked, _ = drive([A, lambda: tools.append(search), {"type": "fresh"}, B])
    assert "CHERCHE" not in asked[0] and "CHERCHE" in asked[-1]


def test_it_does_not_go_on_while_an_agent_that_was_stopped_has_not_ended(drive, monkeypatch):
    """Its last word would be said in the next session, which knows nothing of it."""
    working = [False]
    runner = lambda order: {"ok": True}
    runner.stop, runner.busy = lambda: None, lambda: working[0]
    monkeypatch.setattr(brain, "agent_runner", lambda send, **k: runner)
    assert [r["fresh"] for r in drive([A, lambda: working.__setitem__(0, True), {"type": "fresh"}])[1]] == [True, False]


def test_an_agent_is_busy_until_it_has_ended():
    ended, told = threading.Event(), []
    start = brain.agent_runner(told.append, run=lambda argv: (ended.wait(5), NS(returncode=0, stdout="fini", stderr=""))[1])
    assert not start.busy()
    start("range")
    start.stop()
    assert start.busy()
    ended.set()
    limit = time.monotonic() + 5
    while start.busy() and time.monotonic() < limit:
        time.sleep(0.01)
    assert told and not start.busy()


def test_the_voice_of_the_last_session_is_closed_once_and_the_next_one_opens(monkeypatch):
    opened, closed = [], []
    monkeypatch.setattr(live_rtc, "exchange", lambda sdp, setting, rules=False: (opened.append(sdp), {"ok": True, "sdp": "r", "release_id": f"id-{sdp}"})[1])
    monkeypatch.setattr(live_rtc, "nous_voice", NS(close=lambda rid: (closed.append(rid), {"ok": True})[1], signed_in=lambda: True))
    monkeypatch.setattr(live_rtc, "_online", lambda: True)
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])
    monkeypatch.setattr(brain, "profile_memory", lambda: "")

    def feed():
        for line in ({"type": "rtc", "sdp": "un", "rules": True}, {"type": "rtc_close"}, {"type": "fresh"}, {"type": "rtc", "sdp": "deux", "rules": True}):
            yield json.dumps(line) + "\n"
            time.sleep(0.15)
        closed.append("quit")
    brain.serve(lambda key, default: default, stdin=feed(), stdout=io.StringIO(), complete=lambda *a, **k: None, dispatch=lambda n, a: "{}")
    assert opened == ["un", "deux"] and closed == ["id-un", "quit", "id-deux"]
