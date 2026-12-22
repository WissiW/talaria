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
