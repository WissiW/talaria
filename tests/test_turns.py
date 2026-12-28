"""« Turn by turn »: Hermes writes down what they say and says the answers, with what is set there (`ctx.media`)."""
import base64
import threading
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
import yaml

from talaria import brain, commands, live_rtc
from tests.hermes_voice import Hermes
from tests.test_behind import VOICE, App, hears, reply
from tests.test_brain_tools import CARD
from tests.test_voice_accounts import App as Plain

ROOT = Path(__file__).resolve().parent.parent
LANGS = ("fr", "en", "es", "de")
HUSH = {"type": "hush"}


class Speaker:
    """`ctx.media`, for what is said. `pieces`: what the service streams, None for one that cannot. `files`: what it writes. `holds`: it stays
    there until `go`, once the first sound is given, or before it writes. `breaks`: raised at the end."""

    def __init__(self, *, pieces=(b"\x01\x02",), files=(), holds=False, breaks=None):
        self.pieces, self.files, self.breaks = pieces, files, breaks
        self.begun, self.go = threading.Event(), threading.Event()
        self.texts, self.written, self.took = [], [], []
        if not holds:
            self.go.set()

    def stream_pcm(self, text, receive):
        self.texts.append(text)
        for piece in self.pieces or ():
            self.took.append(receive(piece, 24000))
            self.begun.set()
            self.go.wait(5)
            if self.took[-1] is not True:
                break
        if self.breaks:
            raise self.breaks
        return bool(self.pieces)

    def synthesize(self, text):
        self.written.append(text)
        self.begun.set()
        self.go.wait(5)
        for path in self.files:
            path.write_bytes(path.name.encode())
        return NS(paths=tuple(map(str, self.files)))


@pytest.fixture
def talks(monkeypatch):
    def start(media, *turns):
        monkeypatch.setattr(App, "media", media)
        return App(monkeypatch, *turns)
    return start


def sounds(app, name="say-1"):
    return [m for m in app.told if m["type"] in ("sound", "said") and m["id"] == name]


def until(test):
    limit = time.monotonic() + 5
    while not test():
        assert time.monotonic() < limit
        time.sleep(0.005)


# ── What is said ─────────────────────────────────────────────────────────────
def test_the_sound_leaves_as_it_comes_in_whole_samples_and_a_number_is_covered(talks):
    media = Speaker(pieces=(b"\x01\x02\x03", b"\x04", b"\x05", b"\x06\x07\x08"))
    app = talks(media)
    app.say(type="say", id="say-1", text=f"Ta carte : {CARD}.")
    said = app.wait("said")
    pieces = [base64.b64decode(m["pcm"]) for m in sounds(app)[:-1]]
    assert pieces == [b"\x01\x02", b"\x03\x04", b"\x05\x06\x07\x08"] and {m["rate"] for m in sounds(app)[:-1]} == {24000}
    assert said == {"type": "said", "id": "say-1", "ok": True} and media.took == [True] * 4
    assert media.texts == ["Ta carte : [masqué]."] and not media.written


def test_a_service_that_cannot_stream_gives_its_files_and_they_are_erased(talks, tmp_path):
    (tmp_path / "theirs.mp3").write_bytes(b"theirs")
    media = Speaker(pieces=None, files=[tmp_path / "a.mp3", tmp_path / "b.mp3"])
    app = talks(media)
    app.say(type="say", id="say-1", text=f"Ta carte : {CARD}.")
    assert app.wait("said")["ok"] is True
    assert [base64.b64decode(m["file"]) for m in sounds(app)[:-1]] == [b"a.mp3", b"b.mp3"] and media.written == ["Ta carte : [masqué]."]
    until(lambda: [path.name for path in tmp_path.iterdir()] == ["theirs.mp3"])


@pytest.mark.parametrize("cut", (HUSH, {"type": "say", "id": "say-2", "text": "Autre chose."}))
@pytest.mark.parametrize("streams", (True, False))
def test_cut_a_slow_voice_says_nothing_more_and_holds_nothing_up(talks, tmp_path, cut, streams):
    slow = Speaker(pieces=(b"\x01\x02",) * 3 if streams else None, files=[tmp_path / "a.mp3"], holds=True)
    app = talks(slow, reply("Vingt heures."))
    app.say(type="say", id="say-1", text="Une longue réponse.")
    assert slow.begun.wait(5)
    app.say(type="task", id="t1", text="Quelle heure est-il à Tokyo ?")
    app.wait("done", task_id="t1")
    app.say(**cut)
    app.say(type="guard")
    app.wait("guard")   # what came before it was read
    before = len(sounds(app))
    slow.go.set()
    if cut is not HUSH:
        assert app.wait("said", task_id="say-2")["ok"] is True
    until(lambda: False in slow.took if streams else slow.written and not list(tmp_path.iterdir()))
    time.sleep(0.05)
    assert len(sounds(app)) == before == (1 if streams else 0)


@pytest.mark.parametrize("media, ok", ((None, False), (Speaker(pieces=None, breaks=ValueError("no voice")), False), (Speaker(breaks=ValueError("cut")), True)))
def test_a_voice_that_fails_is_told_once_and_not_tried_again(talks, media, ok):
    app = talks(media)
    app.say(type="say", id="say-1", text="Voilà.")
    said = app.wait("said")
    assert said["ok"] is ok and len(sounds(app)) == 1 + ok and (media is None or not media.written)


def test_why_it_failed_holds_no_key(talks):
    app = talks(Speaker(pieces=None, breaks=ValueError("sk-abcdefghijklmnop refused")))
    app.say(type="say", id="say-1", text="Voilà.")
    assert app.wait("said") == {"type": "said", "id": "say-1", "ok": False, "detail": "[redacted] refused"}


# ── What is heard (Windows, Linux) ───────────────────────────────────────────
def test_a_sentence_is_written_down_beside_a_request_and_one_withdrawn_answers_nothing(monkeypatch, tmp_path):
    begun, ends = threading.Event(), threading.Event()

    def transcribe(path):
        if not begun.is_set():
            begun.set()
            ends.wait(5)
            return "Trop tard"
        return " Ouvre Notes. "
    hears(monkeypatch, tmp_path, transcribe)
    app = App(monkeypatch, reply("Vingt heures."))
    app.say(type="hear", id="hear-1", audio=VOICE, mime="audio/webm")
    assert begun.wait(5)
    app.say(type="task", id="t1", text="Quelle heure est-il à Tokyo ?")
    app.wait("done", task_id="t1")
    app.say(type="cancel", id="hear-1")
    app.say(type="hear", id="hear-2", audio=VOICE, mime="audio/webm")
    assert app.wait("heard") == {"type": "heard", "id": "hear-2", "text": "Ouvre Notes."}
    ends.set()
    until(lambda: not list(tmp_path.iterdir()))
    assert not [m for m in app.told if m.get("id") == "hear-1"]


def test_without_hermes_s_tools_a_sentence_is_not_heard_and_it_is_said(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    app = Plain()
    app.say(type="hear", id="hear-1", audio=VOICE, mime="audio/webm")
    app.until(lambda: any(m["type"] == "error" for m in app.told))
    assert app.told[-1] == {"type": "error", "id": "hear-1", "error": brain.SPOKEN["unheard"]["fr"]}
    app.say(type="quit")
    assert app.over.wait(5)


# ── The choice of it ─────────────────────────────────────────────────────────
@pytest.mark.parametrize("lang", LANGS)
def test_an_app_not_updated_is_told_to_be(monkeypatch, lang):
    """It takes this voice for Gemini's, without a ticket, and shows `error`."""
    monkeypatch.setenv("TALARIA_LANG", lang)
    Hermes(monkeypatch, source=None, nous=False)
    told = commands.token_payload(lambda key, default: default, mint=lambda **kw: pytest.fail("no ticket is needed"))
    assert told["ok"] and told["engine"] == "turns" and {"guard", "approvals"} <= set(told) and "token" not in told
    assert "hermes talaria app" in told["error"]
    if live_rtc.nous_voice:
        assert told["error"] == live_rtc.nous_voice._old_app()["error"]


def test_the_app_asks_which_voice_it_is_by_now(monkeypatch):
    Hermes(monkeypatch, source=None, nous=False)
    app = Plain()
    assert app.told[0]["engine"] == "turns"
    app.say(type="token", id="7")
    app.until(lambda: any(m["type"] == "token" for m in app.told))
    assert app.told[-1]["id"] == "7" and app.told[-1]["ticket"]["engine"] == "turns"
    app.say(type="quit")
    assert app.over.wait(5)


@pytest.mark.parametrize("lang, said", zip(LANGS, (
    "Avec « Chacun son tour », la voix se règle dans Hermes.", "With “Turn by turn”, the voice is set in Hermes.",
    "Con «Por turnos», la voz se elige en Hermes.", "Mit „Abwechselnd“ stellst du die Stimme in Hermes ein.")))
def test_its_voice_is_chosen_in_hermes(monkeypatch, lang, said):
    monkeypatch.setenv("TALARIA_LANG", lang)
    kept = {}
    read = lambda key, default: kept.get(key, default)
    now = commands.choose(read, kept.__setitem__, voice="turns")
    assert now["ok"] and kept == {"live_engine": "turns"}
    assert (now["engine"], now["heard"], now["heard_start"], now["voices"]) == ("turns", "", "", [])
    assert commands.choose(read, kept.__setitem__, heard="cedar") == {"ok": False, "error": said} and kept == {"live_engine": "turns"}


def test_the_settings_of_hermes_offer_the_same_voices():
    offered = yaml.safe_load((ROOT / "talaria" / "plugin.yaml").read_text(encoding="utf-8"))["config_schema"]["live_engine"]
    assert offered["choices"] == ["", *commands.ENGINES] and offered["default"] == ""
