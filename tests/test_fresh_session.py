"""« fresh »: between two sessions on a Mac, the same process goes on, with a new mind."""
import io
import json
import time
from types import SimpleNamespace as NS

import pytest

from talaria import brain, live_rtc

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
            asked.append(json.dumps(messages, ensure_ascii=False))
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
        return asked, [m for m in map(json.loads, out.getvalue().splitlines()) if m["type"] == "ready"]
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


def test_the_voice_of_the_last_session_is_closed_once_and_the_next_one_opens(monkeypatch):
    opened, closed = [], []
    monkeypatch.setattr(live_rtc, "exchange", lambda sdp, setting, rules=False: (opened.append(sdp), {"ok": True, "sdp": "r", "release_id": f"id-{sdp}"})[1])
    monkeypatch.setattr(live_rtc, "close", lambda rid: (closed.append(rid), {"ok": True})[1])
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
