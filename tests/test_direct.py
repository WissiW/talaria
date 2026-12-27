"""Everyday gestures done without the model: the messages between the app and the brain, through the real serve()."""
import json
import queue
import sys
import threading
import time
from types import SimpleNamespace as NS

import pytest

from talaria import brain, gestures
from test_sound import Device


def call(tool, i=1, **args):
    return NS(id=f"c{i}", function=NS(name=tool, arguments=json.dumps(args)))


def reply(content="", *calls):
    return NS(content=content, tool_calls=list(calls))


class App:
    """The app at the other end of the brain. `model`: its replies, one after the other, or a function."""

    def __init__(self, device=None, model=(), driver=None, **more):
        self.lines, self.out, self.seen, self.tools = queue.Queue(), queue.Queue(), [], []
        self.told, self.brains, left = [], [], iter(model if not callable(model) else ())

        def complete(messages, tools, *_):
            self.seen.append(messages)
            self.tools.append([t["function"]["name"] for t in tools])
            return model(messages) if callable(model) else next(left)

        class Out:
            write = staticmethod(lambda text: self.out.put(json.loads(text)))
            flush = staticmethod(lambda: None)

        class Kept(brain.Brain):
            def __init__(kept, *a, **k):
                super().__init__(*a, **k)
                self.brains.append(kept)
        real, brain.Brain = brain.Brain, Kept
        try:
            self.thread = threading.Thread(target=brain.serve, args=(lambda key, default: default,), daemon=True, kwargs=dict(
                stdin=iter(self.lines.get, None), stdout=Out(), complete=complete, sound=device, driver=driver, drive=driver is not None, **more))
            self.thread.start()
            self.ready = self.wait("ready")
        finally:
            brain.Brain = real

    def send(self, type, **message):
        self.lines.put(json.dumps({"type": type, **message}))

    def wait(self, kind):
        """The next message of that kind; the ones before it stay in `told`."""
        while True:
            message = self.out.get(timeout=5)
            self.told.append(message)
            if message["type"] == kind:
                return message

    def ask(self, n, text):
        self.send("gesture", n=n, text=text)
        return self.wait("gesture")

    def do(self, n, **how):
        self.send("gesture_do", n=n, **(how or {"free": False}))
        return self.wait("gesture_said")

    def task(self, id, text, end="done", **more):
        self.send("task", id=id, text=text, **more)
        return self.wait(end)

    def close(self):
        self.lines.put(None)
        self.thread.join(5)
        assert not self.thread.is_alive()


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ("sound",))
    opened = []

    def start(*args, **how):
        opened.append(App(*args, **how))
        return opened[-1]
    yield start
    for one in opened:
        one.close()


def told(n, show, start, end, kind="done", say="", **more):
    return {"type": "gesture_said", "n": n, "kind": kind, "show": show, "say": say, "from": start, "to": end, **more}


DOWN, BIT = {"do": "sound", "by": -12}, {"do": "sound", "by": -6}


# ── The Mac: asked as the words come, done on its order ──────────────────────

def test_a_plain_gesture_is_told_at_once_and_done_when_the_app_says_so(app):
    device = Device(50)
    mac = app(device)
    assert mac.ready["gestures"] == ["sound"]
    assert mac.ask(1, "Baisse le") == {"type": "gesture", "n": 1, "gesture": None, "then": ""}
    assert mac.ask(2, "Baisse le son") == {"type": "gesture", "n": 2, "gesture": DOWN, "then": ""}
    assert device.orders == []
    assert mac.do(2) == told(2, "Son : 38 %", 50, 38)
    assert mac.do(2) == told(2, "Son : 38 %", 38, 38, "same")   # told twice, done once
    assert device.orders == [38]


def test_what_is_not_proven_here_is_never_offered(app, monkeypatch):
    mac = app(Device(50))
    for words in ("mets pause", "ouvre Notes", "chanson suivante"):
        assert mac.ask(1, words)["gesture"] is None
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ())
    device = Device(50)
    other = app(device)
    assert other.ready["gestures"] == [] and other.ask(1, "baisse le son")["gesture"] is None
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ("sound",))
    assert app(None).ready["gestures"] == []   # no way to the volume (Linux without wpctl)


def test_the_words_said_just_after(app):
    device = Device(50)
    mac = app(device)
    mac.ask(1, "baisse le son")
    mac.do(1)
    assert mac.ask(2, "s'il te plaît") == {"type": "gesture", "n": 2, "gesture": None, "then": "nothing"}
    assert mac.ask(3, "un peu") == {"type": "gesture", "n": 3, "gesture": BIT, "then": "change", "bare": True}
    assert mac.do(3) == told(3, "Son : 44 %", 50, 44)           # from the 50 of before
    assert mac.ask(4, "encore") == {"type": "gesture", "n": 4, "gesture": BIT, "then": "again", "bare": True}
    assert mac.do(4) == told(4, "Son : 38 %", 44, 38)           # from now
    assert mac.ask(5, "ouvre Notes") == {"type": "gesture", "n": 5, "gesture": None, "then": ""}   # another request, as today
    assert mac.ask(6, "coupe le son") == {"type": "gesture", "n": 6, "gesture": {"do": "sound", "act": "mute"}, "then": "new"}
    assert mac.do(6) == told(6, "Son de l'ordinateur coupé", 38, 0)
    assert mac.ask(7, "ce soir") == {"type": "gesture", "n": 7, "gesture": None, "then": "rest"}
    assert mac.do(7, undo=True) == told(7, "Son : 38 %", 0, 38)
    assert mac.ask(8, "non")["then"] == ""                      # nothing left to put back
    assert mac.do(8, undo=True)["kind"] == "same" and device.points == 38


def test_the_app_is_told_when_no_word_names_the_sound(app):
    """Just after a question of Talaria's, « moins fort » or « encore » may be the answer: the app then leaves them to the model."""
    mac = app(Device(50))
    assert [mac.ask(n, words).get("bare") for n, words in enumerate(["moins fort", "un peu plus fort", "baisse le son", "moins fort la musique", "la météo"])] == [True] * 2 + [None] * 3
    mac.ask(10, "baisse le son")
    mac.do(10)
    assert [mac.ask(n, words).get("bare") for n, words in ((11, "encore"), (12, "annule"), (13, "un peu"), (14, "baisse encore le son"), (15, "merci"))] == [True] * 3 + [None] * 2


def test_no_puts_it_back(app):
    device = Device(50)
    mac = app(device)
    mac.ask(1, "mets le son à 20")
    mac.do(1)
    assert mac.ask(2, "non")["then"] == "undo"
    assert mac.do(2, undo=True) == told(2, "Son : 50 %", 20, 50)
    mac.ask(3, "baisse le son")
    mac.do(3)
    device.points = 45   # the volume keys
    assert mac.do(3, undo=True) == told(3, "Son : 45 %", 45, 45, "same")


def test_a_raise_that_was_cut_is_finished_when_the_voice_hands_over_that_sentence(app):
    device = Device(5)
    mac = app(device)
    mac.ask(1, "mets le son à la moitié")
    assert mac.do(1) == told(1, "Son : 30 %", 5, 30, cut=True)
    assert mac.do(1, free=True) == told(1, "Son : 50 %", 5, 50)
    assert mac.do(1, free=True) == told(1, "Son : 50 %", 50, 50, "same")
    mac.ask(2, "mets le son à fond")
    assert mac.do(2)["cut"]
    mac.ask(3, "non, à 60")
    assert mac.do(3)["show"] == "Son : 60 %"
    assert mac.do(2, free=True)["kind"] == "same" and device.points == 60   # that sentence is no longer the last
    mac.ask(4, "mets le son à fond")
    assert mac.do(4, free=True) == told(4, "Son : 100 %", 60, 100)          # typed


@pytest.mark.parametrize("whole", [False, True], ids=["the new words", "the sentence again"])
@pytest.mark.parametrize("lang,first,after,finished", [
    ("fr", "mets le son à fond", "s'il te plaît", True), ("fr", "mets le son à fond", "s'il vous plaît.", True), ("en", "turn the volume to max", "please", True),
    ("es", "pon el volumen al máximo", "por favor", True), ("de", "stell den Ton auf Maximum", "bitte", True),
    ("fr", "mets le son à 100", "pour cent", True), ("fr", "mets le son à 100", "pour cent, s'il te plaît", True), ("fr", "mets le son à fond", "sur le Mac", True), ("en", "set the volume to 100", "percent", True),
    ("es", "pon el volumen al 100", "por ciento", True), ("de", "stell den Ton auf 100", "Prozent", True), ("fr", "mets le son à 100", "là", False), ("fr", "mets le son à 100", "pour cent, ça suffit", False),
    ("fr", "mets le son à fond", "ça suffit", False), ("fr", "mets le son à fond", "stop", False), ("fr", "mets le son à fond", "c'est bon", False),
    ("fr", "mets le son à fond", "c'est bon, s'il te plaît", False), ("fr", "mets le son à fond", "merci", False)])
def test_a_please_does_not_leave_a_raise_half_way_and_enough_does(app, monkeypatch, lang, first, after, finished, whole):
    monkeypatch.setenv("TALARIA_LANG", lang)
    for handed in (1, 2):   # the voice hands over the sentence as it was done, or with its last words
        device = Device(5)
        mac = app(device)
        mac.ask(1, first)
        assert mac.do(1)["to"] == 30
        assert mac.ask(2, f"{first} {after}" if whole else after)["gesture"] is None and device.points == 30
        assert mac.do(handed, free=True)["to"] == device.points == (100 if finished else 30), handed


@pytest.mark.parametrize("pieces,finished", [
    (["ça suffit", "s'il te plaît"], False), (["stop", "s'il te plaît"], False), (["non", "s'il te plaît"], False), (["ça", "ça suffit", "s'il", "s'il te plaît"], False),
    (["ça suffit", ""], False), (["mets le son à fond ça suffit", "s'il te plaît"], False), (["mets le son à fond ça suffit", "mets le son à fond ça suffit s'il te plaît"], False),
    (["s'il te plaît", "ça suffit"], False), (["s'il", "s'il te", "s'il te plaît"], True), (["s'il te plaît", ""], True), ([""], True),
    (["mets le son à fond.", "mets le son à fond. S'il te plaît"], True), (["s'il te plaît", "s'il te plaît"], True)])
def test_enough_said_apart_from_the_please_still_leaves_the_raise_where_it_is(app, pieces, finished):
    for handed in {1, max([n for n, words in enumerate(pieces, 2) if words], default=1)}:   # the first words, or the last ones
        device = Device(5)
        mac = app(device)
        mac.ask(1, "mets le son à fond")
        assert mac.do(1)["to"] == 30
        for n, words in enumerate(pieces, 2):
            mac.ask(n, words)
        assert mac.do(handed, free=True)["to"] == device.points == (100 if finished else 30), handed


def test_a_please_finishes_nothing_but_the_raise_it_follows(app):
    device = Device(5)
    mac = app(device, model=[reply("", call("set_sound", to=100))])
    mac.ask(1, "mets le son à fond")
    mac.do(1)
    mac.ask(2, "s'il te plaît")
    assert mac.do(2)["to"] == 30                          # not handed over yet
    mac.ask(3, "baisse le son")
    mac.do(3)
    mac.ask(4, "mets le son à fond")
    mac.do(4)
    was = device.points
    assert mac.do(2, free=True)["to"] == device.points == was   # said of another one
    mac.task("t1", "Mets le son au max")                  # the model's own raise keeps its limit
    was = device.points
    assert mac.ask(5, "s'il te plaît")["then"] == "nothing"
    assert mac.do(5, free=True)["to"] == device.points == was < 100


def test_a_level_said_in_two_pieces_is_reached_in_the_end(app):
    device = Device(10)
    mac = app(device)
    mac.ask(1, "mets le son à cinquante")
    assert mac.do(1) == told(1, "Son : 35 %", 10, 35, cut=True)
    assert mac.ask(2, "mets le son à cinquante-cinq")["then"] == "change"
    assert mac.do(2) == told(2, "Son : 35 %", 10, 35, "same", cut=True)
    assert mac.do(2, free=True) == told(2, "Son : 55 %", 10, 55)
    assert mac.ask(3, "non")["then"] == "undo"
    assert mac.do(3, undo=True) == told(3, "Son : 10 %", 55, 10)   # a no after the end of a raise puts back all of it


def test_what_was_so_already_is_told_as_it_is(app):
    for words, device, show in [("plus fort", Device(100), "Son : 100 %"), ("coupe le son", Device(40, muted=True), "Son de l'ordinateur coupé")]:
        mac = app(device)
        mac.ask(1, words)
        said = mac.do(1)
        assert (said["kind"], said["show"], said["say"]) == ("same", show, "")


def test_the_full_stop_that_comes_after_a_sentence_is_not_a_second_order(app):
    device = Device(50)
    mac = app(device)
    mac.ask(1, "Baisse le son")
    mac.do(1)
    assert mac.ask(2, "Baisse le son.") == {"type": "gesture", "n": 2, "gesture": None, "then": "nothing"}
    assert mac.ask(3, "Baisse le son encore")["then"] == "again"
    mac.do(3)
    assert mac.ask(4, "Baisse le son encore.")["then"] == "nothing"
    assert mac.ask(5, "Baisse le son encore, encore")["then"] == "again"
    assert mac.ask(6, "Baisse le son")["then"] == "new"   # said once more


def test_no_on_an_output_without_a_volume(app):
    device = Device(50)
    mac = app(device)
    mac.ask(1, "baisse le son")
    mac.do(1)
    device.points = device.muted = None   # the screen, now
    assert mac.ask(2, "non")["then"] == "undo"
    said = mac.do(2, undo=True)
    assert said["kind"] == "cannot" and said["show"] == said["say"] == brain.spoken("sound_cannot")


def test_what_did_not_work_is_said_and_no_later_word_speaks_of_it(app, monkeypatch):
    monkeypatch.setattr("talaria.sound.READ_BACK", 0.05)
    mac = app(Device(None, None))
    mac.ask(1, "baisse le son")
    none = mac.do(1)
    assert none["kind"] == "cannot" and none["show"] == none["say"] == brain.spoken("sound_cannot")
    assert mac.ask(2, "encore")["gesture"] is None
    mac = app(Device(50, stuck=True))
    mac.ask(1, "baisse le son")
    stuck = mac.do(1)
    assert stuck["kind"] == "failed" and stuck["say"] == "Le son n'a pas bougé."
    broken = Device(50)
    mac = app(broken)
    mac.ask(1, "baisse le son")
    broken.read = lambda: (_ for _ in ()).throw(OSError("gone"))
    assert mac.do(1)["kind"] == "failed"


class Slow(Device):
    """It answers an order only once `open` is set."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.open, self.ordered = threading.Event(), threading.Event()

    def set(self, points):
        self.ordered.set()
        self.open.wait(5)
        super().set(points)


def test_the_reader_never_waits_for_the_sound(app):
    device = Slow(50)
    mac = app(device)
    mac.ask(1, "baisse le son")
    mac.send("gesture_do", n=1, free=False)
    assert device.ordered.wait(2)
    assert mac.ask(2, "un peu") == {"type": "gesture", "n": 2, "gesture": BIT, "then": "change", "bare": True}   # it already speaks of the first
    mac.send("gesture_do", n=2, free=False)
    assert not any(m["type"] == "gesture_said" for m in mac.told)
    device.open.set()
    assert mac.wait("gesture_said") == told(1, "Son : 38 %", 50, 38)
    assert mac.wait("gesture_said") == told(2, "Son : 44 %", 50, 44)


@pytest.mark.parametrize("tick", [0, 0.2])   # the clock of Windows goes by steps: two moments may read the same
def test_orders_given_while_the_sound_does_not_answer_are_not_all_done_when_it_does(app, monkeypatch, tick):
    monkeypatch.setattr(brain, "SOUND_WAIT", 0.4)
    if tick:
        monkeypatch.setattr(brain, "time", NS(monotonic=lambda: time.monotonic() // tick * tick, sleep=time.sleep, time=time.time))
    device = Slow(20)
    mac = app(device)
    for n in (1, 2, 3):
        mac.ask(n, "monte le son")
        mac.send("gesture_do", n=n, free=False)
        assert device.ordered.wait(2)
    assert sorted((m["n"], m["kind"], m["say"]) for m in (mac.wait("gesture_said") for _ in range(3))) == [(n, "failed", "Le son n'a pas bougé.") for n in (1, 2, 3)]
    device.open.set()
    mac.ask(4, "baisse le son")
    assert mac.do(4)["kind"] == "done"
    assert device.orders == [32, 20]   # the one already on its way, and the one after
    assert not any(m["type"] == "gesture_said" and m["n"] < 4 and m["kind"] != "failed" for m in mac.told)   # told once each


def test_an_order_is_dropped_with_the_one_it_waited_for(app, monkeypatch):
    monkeypatch.setattr(brain, "SOUND_WAIT", 0.5)
    device = Slow(20)
    mac = app(device)
    mac.ask(1, "monte le son")
    mac.send("gesture_do", n=1, free=False)
    assert device.ordered.wait(2)
    time.sleep(0.35)
    mac.ask(2, "monte le son")
    mac.send("gesture_do", n=2, free=False)
    assert mac.wait("gesture_said")["n"] == 1
    device.open.set()   # it answers again before the second one has waited its time
    assert mac.wait("gesture_said") == {"type": "gesture_said", "n": 2, "kind": "failed", "show": "Le son n'a pas bougé.", "say": "Le son n'a pas bougé."}
    assert device.orders == [32]


def test_a_gesture_leaves_a_running_task_alone_and_is_in_the_history_after_it(app):
    thinking, go_on = threading.Event(), threading.Event()

    def model(messages):
        if len(mac.seen) == 1:
            thinking.set()
            go_on.wait(5)
            return reply("Le mail est prêt.")
        return reply("D'accord.")
    mac = app(Device(50), model)
    mac.send("task", id="t1", text="Prépare le mail")
    assert thinking.wait(2)
    mac.ask(1, "baisse le son")
    assert mac.do(1)["kind"] == "done"
    go_on.set()
    assert mac.wait("done") == {"type": "done", "id": "t1", "text": "Le mail est prêt."}
    mac.task("t2", "et maintenant ?")
    assert [m["content"] for m in mac.seen[1][1:5]] == ["Prépare le mail", "Le mail est prêt.", "baisse le son", "Son : 38 %"]


def test_a_question_that_waits_keeps_waiting(app):
    mac = app(Device(50), [reply("Je l'envoie ?"), reply("Je l'envoie ?"), reply("Envoyé.")])   # the first one is asked again, a tool required
    assert mac.task("t1", "Écris à Paul et envoie")["text"] == "Je l'envoie ?"
    talaria = mac.brains[0]
    before = talaria.last, talaria.said
    mac.ask(1, "baisse le son")
    mac.do(1)
    mac.send("remember", gesture=True, text="x", outcome="y")
    mac.task("t2", "oui")
    assert before[0] == ("Écris à Paul et envoie", "Je l'envoie ?") and "Écris à Paul et envoie\noui" == talaria.said
    assert "baisse le son" in [m["content"] for m in mac.seen[-1]]


def test_what_the_mac_opens_itself_is_remembered_the_same_way(app, monkeypatch):
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ("sound", "open"))
    mac = app(Device(50), [reply("D'accord.")])
    assert mac.ask(1, "ouvre les réglages")["gesture"] == {"do": "open", "settings": ""}
    mac.send("gesture_done", n=1, kind="done")
    assert mac.ask(2, "du son") == {"type": "gesture", "n": 2, "gesture": {"do": "open", "settings": "sound"}, "then": "new"}
    assert mac.do(2, undo=True)["kind"] == "same"   # nothing of the sound to put back
    mac.task("t1", "et maintenant ?")
    assert "ouvre les réglages" in [m["content"] for m in mac.seen[0]]


def test_words_said_while_the_mac_opens_it_already_speak_of_it(app, monkeypatch):
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ("sound", "open"))
    mac = app(Device(50), [reply("D'accord.")])
    mac.ask(1, "ouvre les réglages")
    mac.send("gesture_done", n=1, kind="begun")
    assert mac.ask(2, "s'il te plaît")["then"] == "nothing"
    assert mac.ask(3, "du son") == {"type": "gesture", "n": 3, "gesture": {"do": "open", "settings": "sound"}, "then": "new"}
    mac.send("gesture_done", n=1, kind="done", show="Les réglages sont ouverts.")
    mac.task("t1", "et maintenant ?")
    heard = [m["content"] for m in mac.seen[0]]
    assert heard.count("ouvre les réglages") == 1 and "Les réglages sont ouverts." in heard


def test_what_the_mac_could_not_open_is_not_the_last_one(app, monkeypatch):
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ("sound", "open"))
    mac = app(Device(50), [reply("D'accord.")])
    mac.ask(1, "ouvre les réglages")
    mac.send("gesture_done", n=1, kind="begun")
    assert mac.ask(2, "du son")["then"] == "new"
    mac.send("gesture_done", n=1, kind="failed")
    assert mac.ask(3, "du son") == {"type": "gesture", "n": 3, "gesture": None, "then": ""}
    mac.task("t1", "et maintenant ?")
    assert "ouvre les réglages" not in [m["content"] for m in mac.seen[0]]


def test_what_is_opened_has_no_undo(app, monkeypatch):
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ("sound", "open"))
    mac = app(Device(50))
    mac.ask(1, "baisse le son")
    mac.do(1)
    mac.ask(2, "ouvre Notes")
    mac.send("gesture_done", n=2, kind="begun")
    assert mac.ask(3, "annule") == {"type": "gesture", "n": 3, "gesture": None, "then": ""}   # and the sound before it is left alone
    assert mac.ask(4, ".")["then"] == "nothing"   # its full stop, that comes after it


def test_an_app_that_shows_up_late_does_not_take_the_place_of_the_sound(app, monkeypatch):
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ("sound", "open"))
    mac = app(Device(50), [reply("D'accord.")])
    mac.ask(1, "ouvre Notes")
    mac.send("gesture_done", n=1, kind="begun")
    mac.ask(2, "baisse le son")
    mac.do(2)
    mac.send("gesture_done", n=1, kind="done", show="Notes est ouvert.")
    assert mac.ask(3, "non")["then"] == "undo"
    mac.task("t1", "et maintenant ?")
    assert "ouvre Notes" in [m["content"] for m in mac.seen[0]]


def test_an_app_that_did_not_open_leaves_the_sound_set_meanwhile_the_last_one(app, monkeypatch):
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ("sound", "open"))
    mac = app(Device(50))
    mac.ask(1, "ouvre Notes")
    mac.send("gesture_done", n=1, kind="begun")
    mac.ask(2, "baisse le son")
    mac.do(2)
    mac.send("gesture_done", n=1, kind="failed")
    assert mac.ask(3, "non")["then"] == "undo"


def test_the_seconds_after_an_opening_count_from_the_moment_it_is_there(app, monkeypatch):
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ("sound", "open"))
    real, late = time.monotonic, [0.0]
    monkeypatch.setattr(brain.time, "monotonic", lambda: real() + late[0])
    mac = app(Device(50))
    mac.ask(1, "ouvre les réglages")
    mac.send("gesture_done", n=1, kind="begun")
    mac.ask(2, "")
    late[0] += gestures.AGAIN + 1   # slow to open
    mac.send("gesture_done", n=1, kind="done", show="Les réglages sont ouverts.")
    assert mac.ask(3, "du son")["then"] == "new" and mac.ask(4, ".")["then"] == "nothing"
    late[0] += gestures.NEAR + 1
    assert mac.ask(5, ".")["then"] == ""   # not its full stop any more


def test_openings_are_offered_apart_as_an_app_of_before_would_not_look_at_the_screen(app, monkeypatch):
    assert app(Device(50)).ready["opens"] is False
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ("sound", "open"))
    ready = app(Device(50)).ready
    assert ready["gestures"] == ["sound"] and ready["opens"] is True
    assert app(None).ready["opens"] is True   # no volume to reach changes nothing to them


def test_annule_still_puts_it_back_as_late_as_encore_would_repeat_it(app, monkeypatch):
    real, late = time.monotonic, [0.0]
    monkeypatch.setattr(brain.time, "monotonic", lambda: real() + late[0])
    mac = app(Device(50))
    mac.ask(1, "baisse le son")
    mac.do(1)
    late[0] += 6
    assert mac.ask(2, "non")["then"] == ""   # to something else, by now
    assert mac.ask(3, "annule")["then"] == "undo" and mac.do(3, undo=True) == told(3, "Son : 50 %", 38, 50)
    mac.ask(4, "baisse le son")
    mac.do(4)
    late[0] += gestures.AGAIN + 1
    assert mac.ask(5, "annule")["then"] == mac.ask(6, "encore")["then"] == ""


@pytest.mark.parametrize("message", [dict(type="remember", text="descends", outcome="C'est fait."), dict(type="task", id="t1", text="Range la facture")], ids=["by the app", "by the model"])
def test_once_something_else_was_asked_encore_and_annule_are_for_that(app, message):
    device = Device(50)
    mac = app(device, [reply("Voilà.")])
    mac.ask(1, "baisse le son")
    mac.do(1)
    mac.send(**message)
    assert [mac.ask(n, words)["then"] for n, words in enumerate(("encore", "annule", "un peu plus"), 2)] == ["", "", ""]
    assert mac.do(2)["kind"] == mac.do(3, undo=True)["kind"] == "same" and device.points == 38


# ── From one session to the next, on a Mac: the same process goes on ─────────

def test_the_next_session_does_not_speak_of_the_sound_of_the_last_one(app):
    """Its words may come while the last request of the one before still runs: « fresh » waits for its turn, they do not."""
    go, device = threading.Event(), Device(50)
    mac = app(device, lambda messages: go.wait(5) and reply("Voilà."))
    mac.ask(1, "baisse le son")
    mac.do(1)
    mac.send("task", id="t1", text="Range la facture")
    mac.ask(2, "baisse le son")
    mac.do(2)
    mac.send("fresh")
    try:
        assert [mac.ask(n, words)["then"] for n, words in enumerate(("encore", "annule", "non", "un peu"), 3)] == [""] * 4
        assert mac.do(2, free=True)["kind"] == mac.do(3, undo=True)["kind"] == "same" and device.points == 26   # nor does an order of that one
        assert mac.ask(7, "baisse le son")["gesture"] == DOWN and mac.do(7)["to"] == 14
    finally:
        go.set()
    mac.wait("ready")
    assert mac.ask(8, "encore")["then"] == "again"   # its own is still the last


def test_a_sound_still_moving_when_a_session_ends_is_not_in_the_next_one(app):
    device = Slow(50)
    mac = app(device, [reply("Voilà.")])
    mac.ask(1, "baisse le son")
    mac.send("gesture_do", n=1, free=False)
    assert device.ordered.wait(2)
    mac.send("fresh")
    mac.wait("ready")
    device.open.set()
    assert mac.ask(2, "encore")["then"] == "" and mac.do(2, free=False)["kind"] == "same"
    mac.task("t1", "et maintenant ?")
    assert device.points == 38 and "baisse le son" not in json.dumps(mac.seen, ensure_ascii=False)
    assert [m["n"] for m in mac.told if m["type"] == "gesture_said"] == [2]


def test_a_sound_the_model_sets_as_a_session_ends_is_not_the_last_one_of_the_next(app):
    go, device = threading.Event(), Device(50)
    mac = app(device, lambda messages: go.wait(5) and reply("", call("set_sound", by=-12)))
    mac.ask(1, "bonjour")   # an app that knows gestures
    mac.send("task", id="t1", text="moins fort, comme hier")
    mac.send("fresh")
    mac.ask(2, "bonjour")   # « fresh » was read
    go.set()
    mac.wait("done")
    mac.wait("ready")
    assert device.points == 38 and mac.ask(3, "encore")["then"] == mac.ask(4, "annule")["then"] == ""


# ── The key held down, on a Mac: neither the model nor a question ────────────

@pytest.fixture
def held(app, monkeypatch):
    """The brain of the held key. `hold`: what one hold says, and how it is answered."""
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])
    monkeypatch.setattr(brain, "profile_memory", lambda: "")
    count = iter(range(1, 100))

    def start(device, model=()):
        mac = app(device, model, dispatch=lambda name, args: "{}")
        assert mac.ready["behind"] and mac.ready["gestures"] == ["sound"]

        def hold(text, **more):
            task_id = f"behind-{next(count)}"
            done = mac.task(task_id, text, **{"behind": True, "acts": True, "opens": False, "shows": True, **more})
            assert done.pop("id") == task_id and done.pop("type") == "done"
            return done
        mac.hold = hold
        return mac
    return start


def shows(text, kind="done"):
    return {"text": text, "gesture": kind}


TURN = {"text": "", "needs": "turn"}


def test_with_the_key_held_the_sound_is_set_at_once_and_said_in_writing(held):
    device = Device(50)
    mac = held(device)
    assert mac.hold("Baisse le son") == shows("Son : 38 %")
    assert mac.hold("Encore.", after=True) == shows("Son : 26 %")
    assert mac.hold("un peu plus", after=True) == shows("Son : 20 %")
    assert mac.hold("annule", after=True) == shows("Son : 26 %")
    assert mac.hold("mets le son à 80") == shows("Son : 80 %")   # the whole sentence is there: no stop on the way
    assert mac.hold("coupe le son") == shows("Son de l'ordinateur coupé")
    assert mac.hold("non", after=True) == shows("Son : 80 %")
    assert mac.hold("mets le son à 80") == shows("Son : 80 %", "same")
    assert mac.hold("Tu peux baisser un peu le son s'il te plaît ?") == shows("Son : 74 %")
    assert mac.seen == [] and device.points == 74


@pytest.mark.parametrize("words", ["baisse le son de la vidéo", "coupe le son ce soir", "baisse le son de Spotify", "coupe le son dans dix minutes", "baisse le son puis ouvre Notes", "ne coupe pas le son",
                                   "pourquoi tu baisses le son", "la météo à Paris", "ce soir", "un peu", "merci", "à 20", "cinq", "encore une question", "annule la réunion"])
def test_with_the_key_held_any_other_word_leaves_it_to_the_model(held, words):
    device = Device(50)
    mac = held(device, [reply("Je regarde.")])
    mac.hold("mets le son à 40")
    assert mac.hold(words, after=True) == {"text": "Je regarde."} and len(mac.seen) == 1 and device.points == 40   # a whole sentence: never the end of that one
    said = json.dumps(mac.seen, ensure_ascii=False)
    assert f'"{words}"' in said and "mets le son" not in said


def test_with_the_key_held_encore_and_annule_speak_of_the_sound_only_right_after_it(held, monkeypatch):
    real, late = time.monotonic, [0.0]
    monkeypatch.setattr(brain.time, "monotonic", lambda: real() + late[0])
    device = Device(50)
    mac = held(device, lambda messages: reply("Je regarde."))
    mac.hold("baisse le son")
    assert mac.hold("encore") == mac.hold("encore", after=True) == {"text": "Je regarde."}   # the app did something else meanwhile; then the model did
    mac.hold("baisse le son")
    late[0] += gestures.AGAIN + 1
    assert mac.hold("annule", after=True, beside=True) == TURN and device.points == 26


@pytest.mark.parametrize("words", ["moins fort", "Turn it down.", "plus fort", "leiser"])
def test_with_the_key_held_words_that_may_answer_its_question_are_not_the_sound(held, monkeypatch, words):
    monkeypatch.setenv("TALARIA_LANG", {"T": "en", "l": "de"}.get(words[0], "fr"))
    device, question = Device(50), {"said": "lis mes invitations", "asked": "Paul t'invite. J'accepte ?", "personal": False}
    mac = held(device, lambda messages: reply("C'est noté."))
    assert mac.hold(words, before=question) == {"text": "C'est noté."} and device.points == 50
    assert mac.hold("baisse le son", before=question)["gesture"] == "done"   # that is no answer
    assert mac.hold(words, before=question, after=True)["gesture"] == "done"   # nor these, right after it


def test_with_the_key_held_the_sound_waits_for_nobody_and_the_rest_for_its_turn(held):
    go, device = threading.Event(), Device(50)
    mac = held(device, lambda messages: go.wait(5) and reply("À 10 h."))
    mac.send("task", id="behind-90", text="à quelle heure ouvre le musée", behind=True)
    try:
        assert mac.hold("baisse le son", beside=True) == shows("Son : 38 %")
        assert mac.hold("encore", beside=True, after=True) == shows("Son : 26 %")
        assert mac.hold("la météo à Paris", beside=True, after=True) == TURN
        assert mac.hold("encore", beside=True, after=True) == TURN   # of the weather
    finally:
        go.set()
    assert mac.wait("done") == {"type": "done", "id": "behind-90", "text": "À 10 h."} and len(mac.seen) == 1


def test_with_the_key_held_a_volume_out_of_reach_is_told_and_asks_nothing(held, monkeypatch):
    monkeypatch.setattr(brain, "SOUND_WAIT", 0.3)
    device = Device(None)
    mac = held(device)
    assert mac.hold("baisse le son") == shows("Je ne peux pas régler le son ici. Utilise les boutons de l'écran ou du casque.", "cannot")
    assert mac.hold("annule", after=True, beside=True) == TURN   # nothing was done
    stuck = Device(50, stuck=True)
    assert held(stuck).hold("baisse le son") == shows("Le son n'a pas bougé.", "failed")
    slow = Slow(50)
    began = time.monotonic()
    assert held(slow).hold("baisse le son") == shows("Le son n'a pas bougé.", "failed") and time.monotonic() - began < 2
    slow.open.set()


def test_with_the_key_held_their_yes_and_what_is_only_to_open_are_not_the_sound(held):
    device = Device(50)
    mac = held(device, [reply("Voilà.")])
    assert "gesture" not in mac.hold("baisse le son", agent="baisse le son") and "gesture" not in mac.hold("baisse le son", opens=True)
    assert device.points == 50


def test_with_the_key_held_nothing_changes_where_it_was_not_seen_to_work(app, monkeypatch):
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])
    monkeypatch.setattr(brain, "profile_memory", lambda: "")
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ())
    device = Device(50)
    mac = app(device, [reply("Je regarde.")], dispatch=lambda name, args: "{}")
    assert mac.ready["behind"] and mac.ready["gestures"] == [] and mac.task("behind-1", "baisse le son", behind=True)["text"] == "Je regarde." and device.orders == []


def test_where_each_was_seen_to_work():
    """A name comes here once a tester has tried it on a real machine (`python -m talaria.sound --try`)."""
    assert gestures.PROVEN == {"darwin": ("sound", "open"), "win32": ("sound",), "linux": ()}


def test_mac_explicit_annule_waits_for_again_and_later_requests_or_fast_commands_forget_the_sound(app, monkeypatch):
    real, late = time.monotonic, [0.0]
    monkeypatch.setattr(brain.time, "monotonic", lambda: real() + late[0])
    device = Device(50)
    mac = app(device, [reply("Le mail est prêt.")])
    mac.ask(1, "coupe le son")
    mac.do(1)
    late[0] += gestures.NEAR + 2.0   # 4.5 s: past NEAR (2.5 s), inside AGAIN (10 s)
    assert mac.ask(2, "non")["then"] == ""
    assert mac.ask(3, "annule")["then"] == "undo"
    assert mac.do(3, undo=True) == told(3, "Son : 50 %", 0, 50)
    # A local fast command (remember without gesture=True) forgets the prior sound gesture
    mac.ask(4, "baisse le son")
    mac.do(4)
    mac.send("remember", text="Colle", outcome="Collé.")
    late[0] += gestures.NEAR + 2.0
    assert mac.ask(5, "annule")["then"] == ""
    # A gesture=True history entry does not forget the sound gesture
    mac.ask(6, "baisse le son")
    mac.do(6)
    mac.send("remember", gesture=True, text="baisse le son", outcome="Son : 26 %")
    assert mac.ask(7, "annule")["then"] == "undo"
    # Starting a foreground task forgets any prior gesture
    assert mac.task("t1", "Prépare le mail")["text"] == "Le mail est prêt."
    assert mac.ask(8, "annule")["then"] == ""
    assert device.points == 26


def test_mac_queued_task_never_forgets_a_newer_gesture_or_strands_its_capped_raise(app, monkeypatch):
    from talaria import commands
    paused, resume = threading.Event(), threading.Event()
    device = Device(5)
    mac = app(device, [reply("Le mail est prêt.")])
    real_mode = commands.approvals_mode

    def slow_mode():
        paused.set()
        resume.wait(5)
        return real_mode()
    monkeypatch.setattr(commands, "approvals_mode", slow_mode)
    mac.send("task", id="t1", text="Prépare le mail")
    assert paused.wait(2)
    # Gesture arrives after t1 was queued, while t1 is still paused in worker setup
    mac.ask(1, "mets le son à fond")
    assert mac.do(1) == told(1, "Son : 30 %", 5, 30, cut=True)
    resume.set()
    assert mac.wait("done")["text"] == "Le mail est prêt."
    # The newer gesture must still belong to this turn and finish its raise on free=True
    assert mac.do(1, free=True) == told(1, "Son : 100 %", 5, 100)
    assert mac.ask(2, "annule")["then"] == "undo"


# ── An app from before, and the model's own tool ─────────────────────────────

def test_an_app_that_never_asks_sees_no_change(app, monkeypatch):
    def session():
        mac = app(Device(50), [reply("", call("open_app", name="Notes")), reply("Notes est ouvert."), reply("Salut !")])
        mac.send("task", id="t1", text="baisse le son")
        mac.wait("actions")
        mac.send("results", id="t1", results=[{"call_id": "c1", "result": {"ok": True}}])
        mac.wait("done")
        mac.send("remember", text="ouvre Mail", outcome="Mail est ouvert.")
        mac.task("t2", "salut")
        return [m for m in mac.told if m["type"] not in ("ready", "timing")], mac.tools, mac.seen
    new = session()
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ())
    assert new == session()
    assert not any("set_sound" in tools for tools in new[1]) and "set_sound" not in new[2][0][0]["content"]


def model_sets(app, args, *more, device=None, task="t1", text="c'est vraiment trop fort chez moi", asks=True, **about):
    """The model answers with `set_sound`; what follows is its next replies."""
    mac = app(device or Device(50), [reply("", call("set_sound", **args)), *more])
    if asks:
        mac.ask(1, text)
    return mac, mac.task(task, text, **about)


def test_set_sound_alone_ends_the_request_without_a_word(app):
    mac, end = model_sets(app, {"by": -12})
    assert end == {"type": "done", "id": "t1", "text": "Son : 38 %", "quiet": True}
    assert "set_sound" in mac.tools[0] and "Never drag a volume slider" in mac.seen[0][0]["content"] and len(mac.seen) == 1
    assert mac.brains[0].last == ("", "")   # a question that waited still waits
    assert model_sets(app, {"mute": True})[1]["text"] == "Son de l'ordinateur coupé"
    assert model_sets(app, {"to": 20, "by": 0, "mute": False, "more": False})[1]["text"] == "Son : 20 %"   # every field filled in
    assert model_sets(app, {"to": 0, "by": -12, "mute": False})[1]["text"] == "Son : 38 %"
    assert model_sets(app, {"mute": False}, device=Device(40, muted=True))[1]["text"] == "Son : 40 %"


def test_set_sound_with_more_to_do_goes_on(app):
    mac, end = model_sets(app, {"by": -12, "more": True}, reply("Il est midi."))
    assert end == {"type": "done", "id": "t1", "text": "Il est midi."}
    assert json.loads(mac.seen[1][-1]["content"]) == {"ok": True, "sound": "Son : 38 %"}
    mac = app(Device(50), [reply("", call("set_sound", by=-12, more=True), call("finish", 2, text="Il est midi."))])
    mac.ask(1, "x")
    assert mac.task("t1", "moins de bruit, et quelle heure est-il ?") == {"type": "done", "id": "t1", "text": "Il est midi."}


def test_set_sound_that_did_not_work_is_said_and_not_tried_again(app):
    mac, end = model_sets(app, {"to": 20}, device=Device(None, None))
    assert end == {"type": "done", "id": "t1", "text": brain.spoken("sound_cannot")} and len(mac.seen) == 1
    mac, end = model_sets(app, {"volume": 20}, reply("À combien ?", call("finish", 2, text="À combien ?")))   # nothing it can do
    assert end["text"] == "À combien ?" and json.loads(mac.seen[1][-1]["content"])["ok"] is False


def test_what_was_opened_beside_a_sound_that_did_not_move_does_not_claim_both(app):
    plan = reply("", call("set_sound", by=-12, more=True), call("open_app", 2, name="Notes"), call("finish", 3, text="Notes est ouvert et le son est baissé."))
    for device, end in [(Device(None, None), "Notes est ouvert, mais pas de réglage du son ici."), (Device(50), "Notes est ouvert et le son est baissé.")]:
        mac = app(device, [plan, reply("", call("finish", 4, text="Notes est ouvert, mais pas de réglage du son ici."))])
        mac.ask(1, "x")
        mac.send("task", id="t1", text="ouvre Notes et baisse le son")
        mac.wait("actions")
        mac.send("results", id="t1", results=[{"call_id": "c2", "result": {"ok": True}}])
        assert mac.wait("done")["text"] == end
    assert len(mac.seen) == 1


def test_words_that_come_while_the_model_sets_the_sound_are_not_lost(app):
    device = Slow(50)
    mac = app(device, [reply("", call("set_sound", by=-12)), reply("", call("finish", 2, text="Et il est midi."))])
    mac.ask(1, "x")
    mac.send("task", id="t1", text="c'est vraiment trop fort chez moi")
    assert device.ordered.wait(2)
    mac.send("more", id="t1", text="et quelle heure est-il ?")
    mac.ask(2, "x")   # it has read that
    device.open.set()
    assert mac.wait("done")["text"] == "Et il est midi."
    assert "quelle heure est-il" in json.dumps(mac.seen[1], ensure_ascii=False)


def test_a_closing_sentence_beside_a_set_sound_that_made_no_sense_is_answered_too(app):
    mac = app(Device(50), [reply("", call("set_sound"), call("finish", 2, text="C'est moins fort.")), reply("À combien ?", call("finish", 3, text="À combien ?"))])
    mac.ask(1, "x")
    assert mac.task("t1", "le son, là")["text"] == "À combien ?"   # and never the sentence of a thing not done
    assert [m["tool_call_id"] for m in mac.seen[1] if m["role"] == "tool"] == ["c1", "c2"]   # a call left without an answer is refused by the model


def test_on_the_mac_a_spoken_request_raises_25_points_at_most_whatever_the_model_does(app):
    device = Device(10)
    mac = app(device, [reply("", call("set_sound", to=100, more=True)), reply("", call("set_sound", to=100))])
    mac.ask(1, "x")
    assert mac.task("spec-1", "plus fort que ça")["text"] == "Son : 35 %"
    mac = app(Device(10), [reply("", call("set_sound", to=100))])
    mac.ask(1, "x")
    assert mac.task("typed-1", "plus fort que ça")["text"] == "Son : 100 %"
    mac = app(Device(10), [reply("", call("set_sound", to=100))] * 2)
    mac.ask(1, "x")
    assert [mac.task(id, "plus fort que ça")["text"] for id in ("spec-1", "spec-2")] == ["Son : 35 %", "Son : 60 %"]   # each request has its own


def test_an_errand_of_the_agent_raises_25_points_at_most_too(app):
    pc = app(Device(10), [reply("", call("set_sound", to=100))] * 2, Hands())
    assert pc.task("hermes-1", "plus fort que ça", errand=True)["text"] == "Son : 35 %"
    assert pc.task("d1", "plus fort que ça")["text"] == "Son : 100 %"


# ── Windows and Linux: when the voice hands over ─────────────────────────────

class Hands:
    """The driver, which only says whether the screen was looked at."""

    def __init__(self):
        self.looks, self.screen = 0, NS(app="", title="")

    def look(self, *_):
        self.looks += 1
        return {"elements": ""}

    def person(self, *_, **__): pass
    def new_session(self): pass


def test_the_sound_there_is_done_before_anything_is_looked_at(app):
    hands, device = Hands(), Device(50)
    pc = app(device, [], hands)
    assert pc.task("d1", "baisse le son") == {"type": "done", "id": "d1", "text": "Son : 38 %", "quiet": True}
    assert pc.task("d2", "encore")["text"] == "Son : 26 %"
    assert pc.task("d3", "non")["text"] == "Son : 38 %"
    assert pc.task("d4", "mets le son à fond")["text"] == "Son : 100 %"   # handed over: no limit
    assert pc.task("d5", "merci") == {"type": "done", "id": "d5", "text": "Son : 100 %", "quiet": True}
    assert hands.looks == 0 and pc.seen == []


def test_there_only_the_user_s_own_words_count(app):
    hands, device = Hands(), Device(50)
    pc = app(device, lambda messages: reply("D'accord."), hands)
    assert pc.task("g1", "baisse le son", said="baisse le son de la vidéo")["text"] == "D'accord."
    assert pc.task("g2", "baisse le son", said="")["text"] == "D'accord."          # the words have not come: the model
    assert pc.task("hermes-1", "baisse le son", errand=True)["text"] == "D'accord."
    assert device.orders == [] and hands.looks == 3
    assert pc.task("g3", "Baisser le volume du système", said="baisse le son")["quiet"]


def test_there_the_end_of_a_sentence_gives_the_model_all_of_it(app):
    hands, device = Hands(), Device(50)
    pc = app(device, lambda messages: reply("D'accord."), hands)
    pc.task("d1", "coupe le son")
    pc.task("d2", "ce soir", own=False)
    assert device.muted is False and pc.seen[-1][-1]["content"][0]["text"] == "coupe le son ce soir"
    pc.task("d3", "coupe le son")
    pc.task("g4", "Couper le son ce soir", said="ce soir", own=False)
    assert pc.brains[0].said == "coupe le son ce soir"


def test_there_another_request_leaves_the_sound_where_it_is(app):
    device = Device(50)
    pc = app(device, lambda messages: reply("D'accord."), Hands())
    for i, (words, own) in enumerate([("envoie un mail à Paul", True), ("coupe la vidéo", False), ("quelle heure est-il ?", None)]):
        pc.task(f"a{i}", "mets le son à 40")
        pc.task(f"b{i}", words, **({} if own is None else {"own": own}))
        assert round(device.points) == 40 and pc.seen[-1][-1]["content"][0]["text"] == words, words
    assert pc.task("c1", "non")["text"] == "D'accord." and round(device.points) == 40   # of the last request, no longer of the sound


def test_there_the_words_after_a_sound_the_model_set_speak_of_it_too(app):
    device = Device(50)
    pc = app(device, [reply("", call("set_sound", by=-6), call("set_sound", 2, by=-6)), reply("", call("set_sound", by=-12)),
                      reply("", call("set_sound", by=-12, more=True)), reply("Lequel ?", call("finish", 2, text="Lequel ?")), reply("D'accord.")], Hands())
    assert pc.task("d1", "c'est vraiment trop fort chez moi")["quiet"]
    assert pc.task("d2", "annule") == {"type": "done", "id": "d2", "text": "Son : 50 %", "quiet": True}
    pc.task("d3", "c'est vraiment trop fort chez moi")
    assert pc.task("d4", "encore un peu")["text"] == "Son : 32 %"
    assert pc.task("d5", "non")["text"] == "Son : 38 %" and len(pc.seen) == 2
    pc.task("d6", "moins de bruit, et ouvre le fichier de Paul")
    assert pc.task("d7", "non")["text"] == "D'accord." and round(device.points) == 26   # it answers the question


def test_there_a_failure_is_said_and_a_sound_out_of_reach_goes_to_the_model(app, monkeypatch):
    monkeypatch.setattr("talaria.sound.READ_BACK", 0.05)
    pc = app(Device(50, stuck=True), [], Hands())
    assert pc.task("d1", "baisse le son") == {"type": "done", "id": "d1", "text": "Le son n'a pas bougé."}
    device = Device(50)
    pc = app(device, [reply("D'accord.")], Hands())
    device.read = lambda: (_ for _ in ()).throw(OSError("gone"))
    assert pc.task("d1", "baisse le son")["text"] == "D'accord."


def test_a_sound_that_does_not_answer_is_not_given_to_the_model_as_well(app, monkeypatch):
    monkeypatch.setattr(brain, "SOUND_WAIT", 0.05, raising=False)
    device = Slow(50)
    pc = app(device, [reply("D'accord.")], Hands())
    assert pc.task("d1", "baisse le son") == {"type": "done", "id": "d1", "text": "Le son n'a pas bougé."}   # it may still move: not twice
    device.open.set()


def test_there_nothing_changes_until_a_tester_has_seen_it_work(app, monkeypatch):
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ())
    hands, device = Hands(), Device(50)
    pc = app(device, [reply("D'accord.")], hands)
    assert pc.task("d1", "baisse le son") == {"type": "done", "id": "d1", "text": "D'accord."}
    assert hands.looks == 1 and device.orders == [] and "set_sound" not in pc.tools[0]


def test_the_sentences_are_there_in_four_languages(monkeypatch):
    for key in ("sound", "sound_off", "sound_failed", "sound_cannot"):
        assert set(brain.SPOKEN[key]) == {"fr", "en", "es", "de"}
    monkeypatch.setenv("TALARIA_LANG", "de")
    assert brain.spoken("sound", n="38") == "Ton: 38 %"


def test_a_sound_at_the_end_of_a_request_that_wrote_in_the_memory_closes_it_again():
    talks = brain.Brain(lambda *_: None)
    talks.said, talks.saved = "Retiens que je préfère le train et baisse le son", True
    talks._remember(talks.said, "Son : 38 %", gesture=True)
    assert talks.served == len(talks.said) and not talks.saved, "the next request has no right to write in it"


def test_a_new_session_forgets_the_previous_sessions_sound_gesture(app):
    for follow_up in ("encore", "annule", "bonjour"):
        device, hands = Device(50), Hands()
        pc = app(device, [reply("Réponse modèle.")], hands)
        assert pc.task("d1", "baisse le son", session=1) == {"type": "done", "id": "d1", "text": "Son : 38 %", "quiet": True}
        assert pc.task("d2", follow_up, session=2) == {"type": "done", "id": "d2", "text": "Réponse modèle."}
        assert device.points == 38 and hands.looks == 1, f"{follow_up!r} must not act on session 1's gesture"
    # Sentence-continuation (own=False) in a new session must not undo session 1 or prepend its words
    device, hands = Device(50), Hands()
    pc = app(device, [reply("Réponse modèle.")], hands)
    assert pc.task("d1", "baisse le son", session=1)["text"] == "Son : 38 %"
    assert pc.task("d2", "ce soir", own=False, session=2)["text"] == "Réponse modèle."
    assert device.points == 38 and hands.looks == 1 and pc.seen[-1][-1]["content"][0]["text"] == "ce soir"
    # Model-driven set_sound in session 1 is also forgotten on session 2
    device, hands = Device(50), Hands()
    pc = app(device, [reply("", call("set_sound", by=-12)), reply("Réponse modèle.")], hands)
    assert pc.task("d1", "la musique me casse les oreilles", session=1)["text"] == "Son : 38 %"
    assert pc.task("d2", "annule", session=2)["text"] == "Réponse modèle."
    assert device.points == 38 and hands.looks == 2
    # Same session still handles follow-ups as before
    device, hands = Device(50), Hands()
    pc = app(device, [], hands)
    assert pc.task("d1", "baisse le son", session=1)["text"] == "Son : 38 %"
    assert pc.task("d2", "encore", session=1)["text"] == "Son : 26 %"
    assert device.points == 26 and hands.looks == 0


def test_dictated_encore_with_question_mark_repeats_the_gesture_even_when_marked_own(app):
    device, hands = Device(50), Hands()
    pc = app(device, [], hands)
    assert pc.task("d1", "Baisse le son un peu.", session=1) == {"type": "done", "id": "d1", "text": "Son : 44 %", "quiet": True}
    assert pc.task("d2", "Encore?", own=True, session=1) == {"type": "done", "id": "d2", "text": "Son : 38 %", "quiet": True}
    assert device.points == 38 and hands.looks == 0 and pc.seen == []
