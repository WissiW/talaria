"""What gets ready before it is needed: what writes their words down, the connection to the model, the voice's ticket."""
import io
import json
import sys
import threading
import time
from types import ModuleType, SimpleNamespace as NS

from talaria import brain, commands


def talk(monkeypatch, lines, until, complete=None):
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])
    monkeypatch.setattr(brain, "profile_memory", lambda: "")
    out = io.StringIO()

    def feed():
        for line in lines:
            yield json.dumps(line) + "\n"
        limit = time.monotonic() + 5
        while not until(out.getvalue()) and time.monotonic() < limit:
            time.sleep(0.01)
    brain.serve(lambda key, default: default, stdin=feed(), stdout=out, complete=complete or (lambda *a, **k: None), dispatch=lambda name, args: "{}")
    return [json.loads(line) for line in out.getvalue().splitlines()]


def test_what_writes_their_words_down_loads_while_they_speak(monkeypatch):
    loaded, connected = threading.Event(), threading.Event()
    lease = ModuleType("speech.transcription.lease")
    lease.warm_stt_provider = loaded.set
    for name, module in (("speech", ModuleType("speech")), ("speech.transcription", ModuleType("speech.transcription")), ("speech.transcription.lease", lease)):
        monkeypatch.setitem(sys.modules, name, module)
    model = NS(warm=connected.set)
    talk(monkeypatch, [{"type": "warm"}], lambda out: connected.is_set(), model)
    assert connected.is_set() and not loaded.is_set()   # the conversation has its own voice: nothing to load
    talk(monkeypatch, [{"type": "warm", "hears": True}], lambda out: loaded.is_set(), model)
    assert loaded.is_set()


def test_without_that_in_hermes_it_loads_with_the_words_as_before(monkeypatch):
    monkeypatch.setitem(sys.modules, "speech", None)
    assert brain.warm_hearing() is None


def test_the_ticket_of_the_voice_comes_from_the_process_that_runs(monkeypatch):
    asked = []
    monkeypatch.setattr(commands, "token_payload", lambda setting, **given: (asked.append(given), {"ok": True, "token": "t"})[1])
    sent = talk(monkeypatch, [{"type": "token", "id": "ticket-1", "resume": "h"}], lambda out: "ticket-1" in out)
    assert sent[0]["tickets"] is True
    assert sent[-1] == {"type": "token", "id": "ticket-1", "ticket": {"ok": True, "token": "t"}} and asked == [{"resume": "h", "hands": "brain"}]


def test_a_ticket_that_cannot_be_had_says_why(monkeypatch):
    def refused(setting, **given):
        raise OSError("no network")
    monkeypatch.setattr(commands, "token_payload", refused)
    sent = talk(monkeypatch, [{"type": "token", "id": "ticket-1"}], lambda out: "ticket-1" in out)
    assert sent[-1]["ticket"]["ok"] is False and "no network" in sent[-1]["ticket"]["error"]


def test_the_ticket_is_made_with_the_key_kept_in_hermes_since(monkeypatch):
    """On Windows and Linux this process runs for days."""
    keys = {"now": "old"}
    config = ModuleType("hermes_cli.config")
    config.reload_env = lambda: keys.update(now="new")
    for name, module in (("hermes_cli", ModuleType("hermes_cli")), ("hermes_cli.config", config)):
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(commands, "token_payload", lambda setting, **given: {"ok": True, "token": keys["now"]})
    assert talk(monkeypatch, [{"type": "token", "id": "ticket-1"}], lambda out: "ticket-1" in out)[-1]["ticket"]["token"] == "new"
