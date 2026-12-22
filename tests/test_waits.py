"""Waits and model calls the user never has to pay for."""
import json
import os
import socket
import threading
import time
from types import SimpleNamespace as NS

import pytest

from talaria import brain as b


def said(text):
    """One chunk of a streamed reply: the whole `finish` call."""
    return NS(choices=[NS(delta=NS(content=None, tool_calls=[NS(index=0, id="f", function=NS(
        name="finish", arguments=json.dumps({"text": text})))]))])


class Provider:
    """A model over a real socket: its first reply thinks for `think` seconds, the next ones come at once. A stand-in
    whose close() wakes the thread that reads would hide what a real connection does."""

    def __init__(self, think=3.0, silent=False):
        self.think, self.silent, self.asked = think, silent, []
        self.server = socket.create_server(("127.0.0.1", 0))
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        first = True
        while True:
            try:
                wire, _ = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self.answer, args=(wire, self.think if first else 0), daemon=True).start()
            first = False

    def answer(self, wire, think):
        try:
            if not self.silent:
                wire.sendall(b"200\n")
            end = time.monotonic() + think
            while time.monotonic() < end:   # reasoning: nothing but a sign of life
                time.sleep(0.1)
                if not self.silent:
                    wire.sendall(b": processing\n")
            wire.sendall((b"200\n" if self.silent else b"") + b"data\n")
            wire.close()
        except OSError:
            pass

    def create(self, **kw):
        self.asked.append(kw)
        wire = socket.create_connection(self.server.getsockname(), timeout=20)

        def lines():
            left = b""
            while data := wire.recv(4096):
                *whole, left = (left + data).split(b"\n")
                yield from whole
        reading = lines()
        next(reading)   # the headers

        class Reply:
            def __iter__(self):
                return (said("Fait.") for line in reading if line == b"data")

            def close(self):
                wire.close()
        return Reply()


def session(client, script):
    """`serve` on a pipe: plays `script` [(seconds to wait, message)…], returns what came out with its time."""
    made = NS(chat=NS(completions=NS(create=client)))
    inside, outside = os.pipe()
    out, begun = [], time.monotonic()

    class Out:
        def write(self, line):
            out.append((time.monotonic() - begun, json.loads(line)))

        def flush(self):
            pass
    with os.fdopen(inside, encoding="utf-8") as stdin, os.fdopen(outside, "w", encoding="utf-8") as pipe:
        brain = threading.Thread(target=b.serve, args=(lambda key, default: default,), daemon=True, kwargs={
            "stdin": stdin, "stdout": Out(), "complete": b.hermes_complete("m", resolve=lambda *a, **k: (made, "m"))})
        brain.start()
        for pause, message in script:
            time.sleep(pause)
            pipe.write(json.dumps(message) + "\n")
            pipe.flush()
        last = script[-1][1].get("id")
        end = time.monotonic() + 10
        while time.monotonic() < end and not any(m["type"] in ("done", "error") and m["id"] == last for _, m in out):
            time.sleep(0.01)
        pipe.write('{"type": "quit"}\n')
        pipe.flush()
        brain.join(5)
    return out


@pytest.mark.parametrize("silent", [False, True], ids=["thinking", "before the headers"])
def test_a_new_request_never_waits_for_the_reply_to_the_one_withdrawn(silent):
    provider = Provider(silent=silent)
    out = session(provider.create, [(0, {"type": "task", "id": "t1", "text": "ouvre Notes"}), (0.3, {"type": "cancel", "id": "t1"}),
                                    (0.1, {"type": "task", "id": "t2", "text": "ouvre Mail"})])
    done = [(at, m) for at, m in out if m["type"] == "done"]
    assert [m["id"] for _, m in done] == ["t2"] and done[0][0] < 1.5
    assert len(provider.asked) == 2


@pytest.mark.parametrize("silent", [False, True], ids=["thinking", "before the headers"])
def test_the_rest_of_a_sentence_never_waits_for_the_reply_to_its_first_half(silent):
    provider = Provider(silent=silent)
    out = session(provider.create, [(0, {"type": "task", "id": "t1", "text": "ouvre Notes"}),
                                    (0.3, {"type": "more", "id": "t1", "text": "et écris bonjour"})])
    done = [at for at, m in out if m["type"] == "done"]
    assert len(done) == 1 and done[0] < 1.5
    assert len(provider.asked) == 2 and "ouvre Notes et écris bonjour" in str(provider.asked[1]["messages"][-1])
    assert all(kw.get("stream") for kw in provider.asked)   # cut on purpose: the provider still streams


def call(name, args, i="c1"):
    return NS(id=i, function=NS(name=name, arguments=json.dumps(args)))


def client(create):
    """`hermes_complete` on a stand-in client."""
    return b.hermes_complete("m", resolve=lambda *a, **k: (NS(chat=NS(completions=NS(create=create))), "m"))


def run(brain, text="Ouvre Notes"):
    """One request to its end, every step a success; returns what the app was sent."""
    sent = []
    brain.run({"id": "t1", "text": text}, sent.append, lambda i: {"results": [
        {"call_id": c["call_id"], "result": {"ok": True, "landed": True}} for m in sent for c in m.get("calls") or [m.get("call")] if c]})
    return sent


OPEN = {"steps": [{"tool": "open_app", "args": {"name": "Notes"}}], "say": "Notes est ouvert."}


def test_a_client_that_answers_all_at_once_is_asked_once():
    """Hermes's clients for ChatGPT, Claude or Bedrock take stream=True and hand back the whole reply."""
    asked = []

    def create(**kw):
        asked.append(bool(kw.get("stream")))
        return NS(choices=[NS(message=NS(content=None, tool_calls=[call("act", OPEN)]))],
                  usage=NS(prompt_tokens=900, completion_tokens=40))
    brain = b.Brain(client(create))
    for _ in range(2):
        sent = run(brain)
        assert sent[-1] == {"type": "done", "id": "t1", "text": "Notes est ouvert."}
    assert len(asked) == 2                                                    # one per request
    assert next(m for m in sent if m["type"] == "timing")["tokens_in"] == 900   # what it cost is still in the trace


def test_a_plan_that_opens_an_app_and_reads_its_result_needs_no_second_trip():
    """The app must note what Calculator shows once open: else `read` cannot tell the result, and the model looks."""
    raw = json.dumps({"steps": [{"tool": "open_app", "args": {"name": "Calculatrice"}}, {"tool": "type_text", "args": {"text": "12*8="}},
                                {"tool": "read", "args": {}}], "say": "12 fois 8 font {read}."})
    pieces = [NS(choices=[NS(delta=NS(content=None, tool_calls=[NS(index=0, id="a" if i == 0 else None, function=NS(
        name="act" if i == 0 else None, arguments=raw[i:i + 9]))]))]) for i in range(0, len(raw), 9)]
    whole = NS(choices=[NS(message=NS(content=None, tool_calls=[call("act", json.loads(raw))]))])
    apart = NS(choices=[NS(message=NS(content=None, tool_calls=[call("open_app", {"name": "Calculatrice"}), call("read", {}, "c2"),
                                                                call("finish", {"text": "Fait."}, "c3")]))])
    for reply in (pieces, whole, apart):
        sent = run(b.Brain(client(lambda **kw: reply)))
        opened = next(m["call"] for m in sent if m["type"] == "action")
        assert opened["name"] == "open_app" and opened["args"] == {"name": "Calculatrice", "_baseline": True}


def streams(asked, first):
    """A provider whose first streamed reply is `first()`; later ones, and plain ones, are fine."""
    def create(**kw):
        asked.append(bool(kw.get("stream")))
        if len(asked) == 1:
            return first()
        if kw.get("stream"):
            return iter([NS(choices=[NS(delta=NS(content="Salut.", tool_calls=None), finish_reason="stop")])])
        return NS(choices=[NS(message=NS(content="Salut.", tool_calls=None))])
    return create


def test_one_odd_error_does_not_turn_streaming_off_for_the_session():
    def broken():
        raise RuntimeError("An error occurred while processing your request. You can retry your request.")
        yield  # pragma: no cover
    asked = []
    brain = b.Brain(client(streams(asked, broken)))
    assert [run(brain, "Salut")[-1]["text"] for _ in range(2)] == ["Salut.", "Salut."]
    assert asked == [True, False, True]


def test_a_provider_that_refuses_to_stream_is_not_asked_to_again():
    def refused():
        raise type("BadRequest", (Exception,), {"status_code": 400})("streaming with tools is not supported")
    asked = []
    brain = b.Brain(client(streams(asked, refused)))
    assert [run(brain, "Salut")[-1]["text"] for _ in range(2)] == ["Salut.", "Salut."]
    assert asked == [True, False, False]


def test_a_turn_that_goes_on_after_a_success_is_told_the_truth():
    """The end of the sentence came while a quick plan ran: all went well, and the app took no screenshot."""
    asked = []

    def create(**kw):
        asked.append(kw["messages"])
        return NS(choices=[NS(message=NS(content=None, tool_calls=[
            call("act", OPEN) if len(asked) == 1 else call("finish", {"text": "C'est écrit."}, "c2")]))])
    brain = b.Brain(client(create))

    def receive(task_id):
        brain.more[task_id] = "et écris bonjour"
        return {"results": [{"call_id": "c1.0", "result": {"ok": True}}]}
    brain.run({"id": "t1", "text": "Ouvre Notes"}, lambda m: None, receive)
    after = json.dumps(asked[1][-2:], ensure_ascii=False)
    assert "et écris bonjour" in after and "every action succeeded" in after
    assert "not every action succeeded" not in after and "Écran après ces actions" not in after


def test_with_no_model_to_ask_the_call_is_not_paid_twice_and_the_end_of_a_sentence_starts_over():
    asked = []

    def gone(messages, tools, choice="auto"):
        asked.append("stream")
        raise b.Unavailable("Je n'ai pas accès à ce modèle.", "no client")
        yield  # noqa: unreachable - makes it a stream

    def complete(messages, tools, choice="auto"):
        asked.append("plain")
        return NS(content="", tool_calls=[])
    complete.stream = gone
    mind = b.Brain(complete)
    with pytest.raises(b.Unavailable):   # said at once: asking again the plain way would only fail again
        mind._ask([], "t1", lambda message: None)
    assert asked == ["stream"]
    mind.more["t2"] = "à Paul"
    with pytest.raises(b._Amended):      # the user went on: the whole sentence is asked, nothing passes for a reply
        mind._ask([], "t2", lambda message: None)
