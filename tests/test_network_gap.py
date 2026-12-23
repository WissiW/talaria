"""The computer loses its network for a minute while the voice, opened before, goes on: the question to the model waits and
leaves again by itself. A provider that answers, even to say no, is not that."""
import io
import json
import queue
import socket
import threading
import time
from types import SimpleNamespace as NS

import pytest

from talaria import brain, live_rtc
from talaria.driver import Driver
from tests.test_behind import App, reply
from tests.test_driver import POLICY, Hands

LANGS = ("fr", "en", "es", "de")
OFFLINE = {"fr": "connexion Internet", "en": "Internet connection", "es": "conexión a Internet", "de": "Internetverbindung"}
PROBE_S = brain.GAP_PROBE_S   # the real one
CHAT = """capture mode=ax 1000x500 app=Slack window='#equipe'
2 interactable element(s):
  #1 AXTextField 'Message à #equipe' @ (10, 450, 800, 40)
  #2 AXButton 'Ajouter' @ (900, 450, 80, 40)
"""


class ClaudeAPIError(Exception):
    """As the Claude subscription's provider raises it: what its own program said, and no status."""
    status_code = None

    def __init__(self):
        super().__init__("Incomplete upstream response (first upstream attempt: status None, capture incomplete, relay failure gaierror during "
                         "upstream_connect, native retries denied: 0): API Error: Connection dropped (ECONNRESET). [getaddrinfo failed]")


class APIConnectionError(Exception):
    """As the OpenAI client raises it: the address asked, and the reason one step behind."""

    def __init__(self, url="https://inference.example.com/v1/chat/completions"):
        super().__init__("Connection error.")
        self.request = NS(url=url)


def no_name():
    try:
        try:
            raise socket.gaierror(8, "nodename nor servname provided, or not known")
        except OSError as exc:
            raise APIConnectionError() from exc
    except APIConnectionError as exc:
        return exc


class Refused(Exception):
    def __init__(self, status, text):
        super().__init__(f"Error code: {status} - {text}")
        self.status_code = status


class Net:
    """This computer's network, and a model at the other end. `up`: whether it is there; `replies`: what the model answers."""

    def __init__(self, *replies, error=ClaudeAPIError, up=False):
        self.up, self.error, self.replies, self.asked, self.streamed, self.looks = up, error, list(replies), [], 0, 0

    def online(self):
        self.looks += 1
        return self.up

    def answer(self, messages):
        self.asked.append(json.dumps(messages, ensure_ascii=False))
        if not self.up:
            raise self.error()
        found = self.replies.pop(0) if self.replies else reply("Voilà.")
        if isinstance(found, BaseException):
            raise found
        return found

    def complete(self, messages, tools, *choice):
        return self.answer(messages)

    def stream(self, messages, tools, *choice):
        self.streamed += 1
        found = self.answer(messages)
        if found.content:
            yield "text", found.content
        for call in found.tool_calls:
            yield "call", call


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    """A minute and a half in one second."""
    monkeypatch.setenv("TALARIA_LANG", "fr")
    for name, seconds in (("GAP_S", 1.0), ("GAP_LOOK_S", .02), ("GAP_ASK_S", .1), ("GAP_SAY_S", .3), ("GAP_FOUND_S", .3), ("GAP_PROBE_S", .1)):
        monkeypatch.setattr(brain, name, seconds, raising=False)


def start(monkeypatch, net, streamed=True, i="t1", results=None, **task):
    """One request on its own thread: (what the app is sent, the brain, the thread)."""
    monkeypatch.setattr(live_rtc, "_online", net.online)
    sent, mind = [], brain.Brain(net.complete, stream=net.stream if streamed else None)
    mind.cancelled = set()

    def receive(_):
        done = {c["call_id"] for m in sent for c in m.get("calls") or [m.get("call")] if c}
        if results:
            results()
        return {"results": [{"call_id": i, "result": {"ok": True}} for i in done]}
    thread = threading.Thread(target=mind.run, args=({"id": i, "text": "Ouvre la facture", **task}, sent.append, receive), daemon=True)
    thread.start()
    return sent, mind, thread


def until(what, seconds=3):
    limit = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < limit, "it never came"
        time.sleep(.005)


def waits(sent):
    return [m for m in sent if m["type"] == "wait"]


def ended(sent):
    return [m for m in sent if m["type"] in ("done", "error")]


@pytest.mark.parametrize("error", (ClaudeAPIError, no_name, lambda: socket.gaierror(8, "nodename nor servname provided, or not known"),
                                   lambda: OSError(51, "Network is unreachable"), APIConnectionError))
@pytest.mark.parametrize("streamed", (True, False))
def test_a_gap_is_waited_out_and_the_same_question_leaves_again(monkeypatch, streamed, error):
    net = Net(reply("C'est ouvert."), error=error)
    sent, _, thread = start(monkeypatch, net, streamed)
    until(lambda: waits(sent))
    assert waits(sent)[0] == {"type": "wait", "id": "t1", "text": brain.spoken("gap")}
    assert not ended(sent)
    net.up = True
    thread.join(3)
    assert [m["type"] for m in ended(sent)] == ["done"] and ended(sent)[0]["text"] == "C'est ouvert."
    assert len(set(net.asked)) == 1                        # word for word
    assert waits(sent)[-1]["text"] == "" and sent.index(waits(sent)[-1]) < sent.index(ended(sent)[0])


@pytest.mark.parametrize("i", ("t1", "typed-1", "hermes-1"))
@pytest.mark.parametrize("streamed", (True, False))
def test_in_the_middle_of_a_task_nothing_done_is_done_again(monkeypatch, streamed, i):
    net = Net(reply("", ("click", {"label": "Factures"})), reply("C'est ouvert."), up=True)
    sent, _, thread = start(monkeypatch, net, streamed, i, results=lambda: setattr(net, "up", False), **({"errand": True} if i == "hermes-1" else {}))
    until(lambda: waits(sent))
    net.up = True
    thread.join(3)
    assert [m["type"] for m in ended(sent)] == ["done"]
    clicks = [c for m in sent for c in m.get("calls") or [m.get("call")] if c]
    assert [c["name"] for c in clicks] == ["click"]
    assert all('"tool_call_id"' in asked or "Factures" in asked for asked in net.asked[1:])   # it knows what was done


def test_while_nothing_answers_it_is_asked_once_each_time_never_twice_in_a_row(monkeypatch):
    net = Net()
    sent, mind, _ = start(monkeypatch, net)
    until(lambda: net.streamed >= 3)
    mind.cancelled.add("t1")
    assert len(net.asked) == net.streamed   # each of them a program to start, for a Claude subscription


def test_the_portal_alone_out_of_reach_does_not_hold_the_model(monkeypatch):
    net = Net(reply("C'est ouvert."))
    sent, _, thread = start(monkeypatch, net)
    until(lambda: waits(sent))
    monkeypatch.setattr(live_rtc, "_online", lambda: False)
    net.up = True
    thread.join(3)
    assert ended(sent)[0]["type"] == "done"


@pytest.mark.parametrize("streamed", (True, False))
def test_stop_ends_the_wait_at_once(monkeypatch, streamed):
    sent, mind, thread = start(monkeypatch, Net(), streamed)
    until(lambda: waits(sent))
    monkeypatch.setattr(brain, "GAP_ASK_S", 9)
    monkeypatch.setattr(brain, "GAP_S", 9)
    mind.cancelled.add("t1")
    mind.abort()
    thread.join(.4)
    assert not thread.is_alive() and not ended(sent)
    assert waits(sent)[-1]["text"] == ""


def test_the_end_of_the_sentence_is_asked_with_it(monkeypatch):
    net = Net(reply("C'est ouvert."))
    sent, mind, thread = start(monkeypatch, net)
    until(lambda: waits(sent))
    mind.more["t1"] = "de mars"
    mind.abort()
    until(lambda: "de mars" in net.asked[-1])
    net.up = True
    thread.join(3)
    assert ended(sent)[0]["type"] == "done" and "Ouvre la facture de mars" in net.asked[-1]


def test_leaving_ends_the_wait_and_the_brain(monkeypatch):
    net = Net()
    app = App(monkeypatch, *[lambda: net.answer([])] * 99)
    monkeypatch.setattr(live_rtc, "_online", net.online)
    monkeypatch.setattr(brain, "GAP_S", 60)
    app.wait("ready")
    app.say(type="task", id="t1", text="Ouvre la facture")
    app.wait("wait")
    before = [t for t in threading.enumerate() if t._target is brain.serve]
    app.say(type="quit")
    before[-1].join(1)
    assert not before[-1].is_alive() and not [m for m in app.told if m["type"] == "error"]


def test_a_request_of_the_held_key_waits_too(monkeypatch):
    net = Net(reply("À 10 h."))
    app = App(monkeypatch, *[lambda: net.answer([])] * 99)
    monkeypatch.setattr(live_rtc, "_online", net.online)
    app.ask("À quelle heure ouvre le musée ?")
    assert app.wait("wait")["id"] == "behind-1"
    net.up = True
    assert app.wait("done", "error")["text"] == "À 10 h."


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("acted", (False, True))
def test_when_it_gives_up_it_says_what_is_true(monkeypatch, lang, acted):
    monkeypatch.setenv("TALARIA_LANG", lang)
    net = Net(*([reply("", ("click", {"label": "Factures"}))] if acted else []), up=acted)
    began = time.monotonic()
    sent, mind, thread = start(monkeypatch, net, results=lambda: setattr(net, "up", False))
    thread.join(4)
    assert time.monotonic() - began >= 1
    said = ended(sent)[0]
    assert said["error"] == brain.spoken("gap_half" if acted else "gap_over") and OFFLINE[lang] not in said["error"]
    assert "getaddrinfo" in said["detail"] and "getaddrinfo" not in said["error"]
    assert ("click" in json.dumps(mind.history) or "Factures" in json.dumps(mind.history)) == acted   # « continue » does not do it again


def test_the_words_exist_in_the_four_languages():
    for key in ("gap", "gap_said", "gap_over", "gap_half"):
        assert set(brain.SPOKEN[key]) == set(LANGS) and len(set(brain.SPOKEN[key].values())) == 4


def test_a_short_gap_is_only_shown_and_a_long_one_is_said_once(monkeypatch):
    net = Net()
    sent, _, thread = start(monkeypatch, net)
    until(lambda: waits(sent))
    assert "say" not in waits(sent)[0]
    until(lambda: any("say" in m for m in waits(sent)))
    net.up = True
    thread.join(3)
    assert [m["say"] for m in waits(sent) if "say" in m] == [brain.spoken("gap_said")]


@pytest.mark.parametrize("refusal, quota", ((Refused(503, "overloaded"), False), (Refused(429, "You exceeded your current quota"), True),
                                            (Refused(401, "expired"), False), (Refused(403, "forbidden"), False), (Refused(404, "no such model"), False)))
def test_a_provider_that_answers_keeps_its_sentence(monkeypatch, refusal, quota):
    net = Net(error=lambda: refusal)   # and yet the portal does not answer
    sent, _, thread = start(monkeypatch, net)
    thread.join(.9)
    assert not thread.is_alive() and not waits(sent)
    assert ended(sent)[0].get("quota", False) == quota and (quota or ended(sent)[0]["error"] == brain._plain_error(refusal))


def test_a_refusal_after_the_gap_keeps_its_sentence_too(monkeypatch):
    net = Net(Refused(401, "expired"), Refused(401, "expired"))
    sent, _, thread = start(monkeypatch, net)
    until(lambda: waits(sent))
    net.up = True
    thread.join(.9)
    assert ended(sent)[0]["error"] == brain.spoken("access")


def test_a_connection_the_provider_drops_is_not_the_network(monkeypatch):
    net = Net(error=APIConnectionError)
    net.online = lambda: True
    sent, _, thread = start(monkeypatch, net)
    thread.join(.9)
    assert not waits(sent) and ended(sent)[0]["error"] == brain.spoken("busy")


@pytest.mark.parametrize("url", ("http://127.0.0.1:8000/v1", "http://localhost:11434/v1", "http://192.168.1.20:1234/v1", "http://studio.local:8000/v1"))
def test_a_model_on_this_network_is_not_waited_for(monkeypatch, url):
    sent, _, thread = start(monkeypatch, Net(error=lambda: APIConnectionError(url)))
    thread.join(.9)
    assert not waits(sent) and ended(sent)[0]["error"] == brain.spoken("busy")


@pytest.mark.parametrize("streamed", (True, False))
def test_an_address_nobody_finds_while_the_rest_answers_is_soon_given_up(monkeypatch, streamed):
    net = Net(error=no_name)
    net.online = lambda: True   # a private address without its VPN, or a mistake in it
    monkeypatch.setattr(brain, "GAP_S", 60)
    sent, _, thread = start(monkeypatch, net, streamed)
    thread.join(2)
    assert ended(sent)[0]["error"] == brain.spoken("busy")


def test_a_look_at_the_network_that_hangs_holds_nothing_up(monkeypatch):
    net, hangs = Net(reply("C'est ouvert.")), threading.Event()
    net.online = lambda: hangs.wait(9)
    began = time.monotonic()
    sent, _, thread = start(monkeypatch, net)
    until(lambda: waits(sent))
    net.error = APIConnectionError   # nothing says it is the name
    net.up = True
    thread.join(3)
    hangs.set()
    assert time.monotonic() - began < 1 and ended(sent)[0]["type"] == "done"


def test_a_sign_in_that_cannot_be_renewed_without_network_waits(monkeypatch):
    up, made = [], NS(chat=NS(completions=NS(create=lambda **k: NS(choices=[NS(message=NS(content="C'est ouvert.", tool_calls=None), finish_reason="stop")],
                                                                  usage=None))))
    monkeypatch.setattr(live_rtc, "_online", lambda: bool(up))
    sent, mind = [], brain.Brain(brain.hermes_complete("m", "openai-codex", resolve=lambda *a, **k: (made, "m") if up else (None, None)))
    thread = threading.Thread(target=mind.run, args=({"id": "t1", "text": "Ouvre"}, sent.append, lambda i: None), daemon=True)
    thread.start()
    until(lambda: waits(sent))
    up.append(1)
    thread.join(3)
    assert ended(sent) == [{"type": "done", "id": "t1", "text": "C'est ouvert."}]


def test_no_account_and_a_slow_connection_is_no_gap(monkeypatch):
    """Hermes has no access to the model, and its portal takes 2.5 s to answer: the network is there."""
    monkeypatch.setattr(brain, "GAP_PROBE_S", PROBE_S)
    monkeypatch.setattr(live_rtc, "_online", lambda: time.sleep(2.5) or True)
    sent, mind = [], brain.Brain(brain.hermes_complete("m", "openai-codex", resolve=lambda *a, **k: (None, None)))
    mind.run({"id": "t1", "text": "Ouvre"}, sent.append, lambda i: None)
    assert not waits(sent) and ended(sent)[0]["error"] == brain.spoken("no_access", model="m")


def test_what_is_shown_of_the_gap_goes_as_soon_as_it_acts_again(monkeypatch):
    net = Net(reply("", ("click", {"label": "Factures"})), reply("C'est ouvert."))
    sent, _, thread = start(monkeypatch, net)
    until(lambda: waits(sent))
    net.up = True
    thread.join(3)
    kinds = [(m["type"], m.get("text")) for m in sent if m["type"] in ("wait", "action")]
    assert kinds.index(("wait", "")) < kinds.index(("action", None)) and kinds.count(("wait", "")) == 1


class Computer:
    """The real `serve` with the hands of Windows and Linux, asked for one thing while the network is gone."""

    def __init__(self, monkeypatch, net, streamed):
        monkeypatch.setattr(live_rtc, "_online", net.online)
        self.hands, self.lines, self.out = Hands(), queue.Queue(), io.StringIO()
        driver = Driver(self.hands, POLICY, platform="linux", browser=lambda url: None, launch=self.hands.opens, sleep=lambda s: time.sleep(min(s, .01)),
                        show=lambda m: m.get("ask") and driver.yes(m["ask"]))   # whatever is asked, they agree
        complete = lambda *a: net.complete(*a)   # noqa: E731
        complete.stream = net.stream if streamed else None
        threading.Thread(target=brain.serve, args=(lambda key, default: default,), daemon=True,
                         kwargs={"stdin": iter(self.lines.get, None), "stdout": self.out, "complete": complete, "drive": True, "driver": driver}).start()
        self.lines.put(json.dumps({"type": "task", "id": "t1", "text": "Écris « Je pars demain » dans mon brouillon"}) + "\n")
        until(lambda: waits(self.told))

    @property
    def told(self):
        return [json.loads(line) for line in self.out.getvalue().splitlines()]

    def another_in_front(self):
        self.hands.summary, self.hands.windows = CHAT, [{"window_id": 2, "app_name": "Slack", "title": "#equipe"}, *self.hands.windows]

    def did(self):
        until(lambda: ended(self.told), 5)
        return [call["action"] for call in self.hands.calls if call["action"] != "capture"]


@pytest.mark.parametrize("streamed", (True, False))
@pytest.mark.parametrize("step", (("type_text", {"text": "Je pars demain"}), ("type_text", {"text": "Je pars demain", "submit": True}),
                                  ("click", {"x": 940, "y": 940, "label": ""}), ("press_keys", {"keys": "return"})))
def test_nothing_goes_in_a_window_that_came_in_front_during_the_wait(monkeypatch, step, streamed):
    net = Net(reply("", step), reply("Une autre fenêtre est devant."))
    computer = Computer(monkeypatch, net, streamed)
    computer.another_in_front()
    net.up = True
    assert computer.did() == []
    assert "#equipe" not in net.asked[-2] and "Message à #equipe" in net.asked[-1]   # and it is asked again, on the screen of now
    assert not [m for m in computer.told if m["type"] == "result" and (m["ok"] or m.get("proved") is not False)]


@pytest.mark.parametrize("moved, steps, did", (
    (False, [("type_text", {"text": "Je pars demain"})], ["type"]),
    (True, [("open_app", {"name": "Thunderbird"}), ("type_text", {"text": "Je pars demain"})], ["type"])))
def test_the_same_window_or_the_one_it_opens_is_acted_on_after_the_wait(monkeypatch, moved, steps, did):
    net = Net(reply("", *steps), reply("C'est écrit."))
    computer = Computer(monkeypatch, net, True)
    if moved:
        computer.another_in_front()
    net.up = True
    assert computer.did() == did
