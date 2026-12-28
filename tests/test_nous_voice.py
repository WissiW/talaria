"""GPT-Live on the Nous account (talaria/nous_voice.py): opened by Hermes on that account alone, and closed when it ends."""
import datetime as dt
import json
import signal
import subprocess
import sys
import threading
import time
from types import SimpleNamespace as NS

import pytest

from talaria import brain, commands, live_rtc
from tests.hermes_voice import ANSWER, CHATGPT, KEY, NOUS, Hermes, MissingLiveCredential, VendorRefusal, VendorUnreachable, other_voice
from tests.test_voice_accounts import LANGS, OFFER, ROOT, App, call

pytest.importorskip("talaria.nous_voice")


def test_hermes_opens_the_session_on_the_nous_account(monkeypatch):
    hermes = Hermes(monkeypatch)
    done = call()
    assert done["ok"] and done["sdp"] == ANSWER and done["release_id"] == "live_1"
    assert [(r.engine, r.sdp) for r in hermes.asked] == [("gpt-live", OFFER)] and not hermes.sent


def test_talarias_own_rules_come_with_it_small_enough_for_one_message_each(monkeypatch):
    Hermes(monkeypatch)
    words = "Réponds court. " * 200   # written in Hermes's settings: longer than the page allows
    parts = call(live_instructions=words)["instructions"]
    assert all(0 < len(part) <= 1400 for part in parts)   # 500 tokens at most, the limit Hermes Desktop keeps
    first, whole = parts[0], "\n\n".join(parts)
    assert "you are Talaria" in first and "not Hermes" in first
    assert live_rtc.VOICE_INSTRUCTIONS in whole and whole.index("way of speaking") < whole.index("You are the voice of Talaria")
    theirs = [part for part in parts if "Réponds court" in part]
    assert len(theirs) > 1 and all("way of speaking only" in part for part in theirs)   # never read as rules of ours
    assert "Réponds court" not in "".join(call()["instructions"])


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("auth", ("nous", "auto"))
def test_an_app_older_than_the_plugin_is_to_be_updated_first(monkeypatch, lang, auth):
    """It would send no rules, so the voice would call itself Hermes, and it would never say that the voice is over."""
    monkeypatch.setenv("TALARIA_LANG", lang)
    hermes = Hermes(monkeypatch, keys={"OPENAI_API_KEY": "sk-one"})
    said = call(rules=False, rtc_auth=auth)
    assert not said["ok"] and not hermes.asked and not hermes.sent and "hermes talaria app" in said["error"]
    assert call(rules=False, rtc_auth="api_key")["ok"]   # there the rules are in the session, and nothing is left to close
    Hermes(monkeypatch, source=None, nous=False)
    assert "hermes auth add nous" in call(rules=False)["error"]   # what is missing first


def test_the_app_says_whether_it_can_send_the_rules(monkeypatch):
    hermes, app = Hermes(monkeypatch), App()
    app.say(type="rtc", sdp=OFFER)
    app.until(app.answers)
    assert "hermes talaria app" in app.answers()[0]["error"] and not hermes.asked
    app.say(type="quit")
    assert app.over.wait(5)


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("auth", ("nous", "auto"))
@pytest.mark.parametrize("source, hermes_auth", ((CHATGPT, "auto"), (KEY, "auto"), (None, "subscription"), (KEY, "api_key")))
def test_another_account_is_never_billed_by_surprise(monkeypatch, lang, auth, source, hermes_auth):
    monkeypatch.setenv("TALARIA_LANG", lang)
    hermes = Hermes(monkeypatch, source=source, auth=hermes_auth, keys={"OPENAI_API_KEY": "sk-one"})
    said = call(rtc_auth=auth)
    assert not said["ok"] and not hermes.asked and not hermes.sent
    assert "hermes config set voice.gpt_live.auth nous" in said["error"] and "sdp" not in said


@pytest.mark.parametrize("taken", (CHATGPT, KEY))
def test_an_account_hermes_took_after_all_is_not_used(monkeypatch, taken):
    """What Hermes says before a call is only what it knows without asking: a sign-in it renews can come first after all."""
    hermes = Hermes(monkeypatch, opens=[taken])
    said = call()
    assert hermes.asked and not said["ok"] and "sdp" not in said and "voice.gpt_live.auth nous" in said["error"]


@pytest.mark.parametrize("transport", ({}, {"transport": None}, {"transport": {"type": "webrtc"}}, {"transport": {"sdp": "nothing"}}))
def test_a_session_opened_without_an_answer_for_the_app_is_closed(monkeypatch, transport):
    hermes = Hermes(monkeypatch, opens=[{"session": {"id": "live_1"}, "release_id": "live_1", **transport}])
    assert not call()["ok"] and hermes.released == ["live_1"]


def test_without_a_nous_account_the_setting_of_hermes_is_not_blamed(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "en")
    hermes = Hermes(monkeypatch, source=KEY, nous=False)
    said = call()
    assert not hermes.asked and "hermes auth add nous" in said["error"] and "gpt_live.auth" not in said["error"]


@pytest.mark.parametrize("lang, words", (("fr", "pas de compte Nous payant connecté"), ("en", "no paid Nous account signed in"),
                                         ("es", "ninguna cuenta Nous de pago conectada"), ("de", "kein bezahltes Nous-Konto angemeldet")))
def test_signed_out_it_says_how_to_sign_in(monkeypatch, lang, words):
    monkeypatch.setenv("TALARIA_LANG", lang)
    Hermes(monkeypatch, source=None, nous=False, opens=[MissingLiveCredential("GPT-Live needs a credential: Sign in…")] * 2)
    said = call()
    assert words in said["error"] and "hermes auth add nous" in said["error"] and "Sign in…" not in said["error"]
    assert "Internet" in call(online=False)["error"]   # the sign-in could not be checked


def test_an_account_without_paid_access_hears_hermes_s_own_reason(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "en")
    Hermes(monkeypatch, source=None, nous=False, opens=[RuntimeError("GPT-Live could not verify your Nous login: sign in again (hermes auth add nous).")])
    said = call()["error"]
    assert "sign in again (hermes auth add nous)." in said and not said.endswith("..")


@pytest.mark.parametrize("lang", LANGS)
def test_a_used_up_quota_is_said_with_its_hour(monkeypatch, lang):
    monkeypatch.setenv("TALARIA_LANG", lang)
    tomorrow = dt.datetime.now().astimezone().replace(hour=10, minute=50) + dt.timedelta(days=1)
    gauges = [{"id": "day", "scope": "account", "label": "Day", "used_bp": 10000, "resets_at_ms": int(tomorrow.timestamp() * 1000)}]
    hermes = Hermes(monkeypatch, opens=[VendorRefusal(402, '{"error": {"code": "usage_window_exhausted"}}')] * 2, gauges=gauges)
    said = call()
    assert said["quota"] and "50" in said["error"] and other_voice(said["error"])
    assert hermes.portal == [("nous", "GET", "https://portal.nousresearch.com/api/oauth/account")]
    hermes.gauges = None   # Hermes refuses, or the page does not answer: the sentence stays, without the hour
    assert "Keep going on credits" in call()["error"]


@pytest.mark.parametrize("lang", LANGS)
def test_what_goes_wrong_on_nous_is_said_plainly(monkeypatch, lang):
    monkeypatch.setenv("TALARIA_LANG", lang)
    cut = VendorUnreachable("[Errno 8] nodename nor servname provided")
    Hermes(monkeypatch, opens=[VendorRefusal(401, '{"error": "invalid_token"}'), VendorRefusal(503, "overloaded"), cut, cut,
                               VendorRefusal(400, "Voice 'fable' is not supported by model gpt-live-1.1"), TypeError("unexpected keyword 'sdp'")])
    refused, later, unreachable = call(), call(), call()
    offline, voice, changed = call(online=False), call(), call()
    said = [m["error"] for m in (refused, later, unreachable, offline, voice, changed)]
    assert "Nous" in said[0] and other_voice(said[0]) and said[1] == said[2] and "Internet" in said[3]
    assert "hermes config set voice.gpt_live.voice cedar" in said[4] and brain.spoken("hermes_changed") in said[5]
    assert len(set(said)) == 5
    for words in ("invalid_token", "overloaded", "nodename", "fable", "keyword"):
        assert not any(words in s for s in said)
    assert "overloaded" in later["detail"] and "nodename" in offline["detail"] and "fable" in voice["detail"]


def test_a_key_given_to_talaria_is_a_choice_and_no_other_key_is(monkeypatch):
    """Nobody chose who pays: a key Hermes has for other work is never billed for the voice."""
    hermes = Hermes(monkeypatch, keys={"OPENAI_API_KEY": "sk-one", "VOICE_TOOLS_OPENAI_KEY": "sk-voice"})
    assert call()["ok"] and hermes.asked and not hermes.sent
    hermes.keys["TALARIA_OPENAI_API_KEY"] = "sk-talaria"
    assert call()["ok"] and [s.key for s in hermes.sent] == ["sk-talaria"] and len(hermes.asked) == 1
    assert call(rtc_auth="nous")["ok"] and len(hermes.asked) == 2   # chosen all the same


def test_first_nous_then_the_key(monkeypatch):
    hermes = Hermes(monkeypatch, opens=[VendorRefusal(503, "overloaded")], keys={"OPENAI_API_KEY": "sk-one"})
    done = call(rtc_auth="auto")
    assert done["ok"] and "release_id" not in done and hermes.sent[0].key == "sk-one"
    alone = Hermes(monkeypatch, source=None, nous=False, opens=[MissingLiveCredential("GPT-Live needs a credential")], keys={"OPENAI_API_KEY": "sk-one"})
    assert call(rtc_auth="auto")["ok"] and len(alone.sent) == 1
    spent = Hermes(monkeypatch, opens=[VendorRefusal(402, "")], keys={"OPENAI_API_KEY": "sk-one"})
    assert call(rtc_auth="auto")["quota"] and not spent.sent


def test_the_app_hangs_up_and_the_brain_closes_the_session(monkeypatch):
    hermes, app = Hermes(monkeypatch), App()
    app.say(type="rtc", sdp=OFFER, rules=True)
    app.until(app.answers)
    app.say(type="rtc_close")
    app.until(lambda: hermes.released == ["live_1"])
    app.until(lambda: any(m["type"] == "rtc_closed" for m in app.told))
    assert {"type": "rtc_closed", "ok": True, "outcome": "confirmed", "usage": {"seconds": 12}} in app.told
    app.say(type="quit")
    assert app.over.wait(5) and hermes.released == ["live_1"]


def test_hung_up_while_hermes_is_still_opening_it_a_session_is_closed_and_not_handed_over(monkeypatch):
    opening, go = threading.Event(), threading.Event()

    def slow():
        opening.set()
        assert go.wait(5)
        return NOUS
    hermes, app = Hermes(monkeypatch, opens=[slow]), App()
    app.say(type="rtc", sdp=OFFER, rules=True)
    assert opening.wait(5)
    app.say(type="rtc_close")
    app.until(app.lines.empty)
    time.sleep(0.05)   # the brain has read it
    go.set()
    app.until(lambda: hermes.released == ["live_1"])   # the brain itself goes on
    assert not app.answers() and not app.over.is_set()
    app.say(type="quit")
    assert app.over.wait(5) and hermes.released == ["live_1"]


@pytest.mark.parametrize("end", ("quit", "gone"))
def test_a_session_left_open_is_closed_before_the_brain_ends(monkeypatch, end):
    hermes, app = Hermes(monkeypatch), App()
    app.say(type="rtc", sdp=OFFER, rules=True)
    app.until(app.answers)
    app.say(type="quit") if end == "quit" else app.leave()
    assert app.over.wait(5) and hermes.released == ["live_1"]


def test_a_session_still_opening_when_the_app_goes_is_closed_too(monkeypatch):
    opening, go = threading.Event(), threading.Event()

    def slow():
        opening.set()
        assert go.wait(5)
        return NOUS
    hermes, app = Hermes(monkeypatch, opens=[slow]), App()
    app.say(type="rtc", sdp=OFFER, rules=True)
    assert opening.wait(5)
    app.say(type="quit")
    assert not app.over.wait(0.2)
    go.set()
    assert app.over.wait(5) and hermes.released == ["live_1"] and not app.answers()


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_session_whose_answer_never_reached_the_app_is_closed(monkeypatch):
    """The app is gone, and its pipe with it: the brain ends on the first thing it says."""
    def complete(messages, tools, **kw):
        raise TimeoutError
    hermes, app = Hermes(monkeypatch), App(broken=True, complete=complete)
    app.say(type="rtc", sdp=OFFER, rules=True)
    app.until(lambda: hermes.opened)
    app.say(type="task", id="t1", text="Ouvre Notes")
    assert app.over.wait(10) and hermes.released == ["live_1"]


def test_a_new_call_closes_the_one_left_open(monkeypatch):
    hermes, app = Hermes(monkeypatch), App()
    app.say(type="rtc", sdp=OFFER, rules=True)
    app.until(app.answers)
    app.say(type="rtc", sdp=OFFER, rules=True)
    app.until(lambda: len(app.answers()) == 2)
    app.until(lambda: hermes.released == ["live_1"])
    assert hermes.opened == ["live_2"]
    app.say(type="quit")
    assert app.over.wait(5) and hermes.released == ["live_1", "live_2"]


@pytest.mark.parametrize("quits", (False, True))
def test_a_voice_that_dropped_with_the_network_is_closed_once_it_is_back(monkeypatch, quits):
    """Hermes tries once and forgets the session: offline, that try would be lost, and the session billed on."""
    hermes, app = Hermes(monkeypatch), App()
    monkeypatch.setattr(live_rtc, "_online", lambda: hermes.online)
    app.say(type="rtc", sdp=OFFER, rules=True)
    app.until(app.answers)
    hermes.online = False
    app.say(type="rtc_close")
    if quits:
        app.say(type="quit")
    time.sleep(0.3)
    assert hermes.opened == ["live_1"] and not app.over.is_set()
    hermes.online = True
    app.until(lambda: hermes.released == ["live_1"])
    app.say(type="quit")
    assert app.over.wait(5)
    assert [m["outcome"] for m in app.told if m["type"] == "rtc_closed"] == ["confirmed"]


def test_a_network_that_does_not_come_back_does_not_keep_the_brain_alive(monkeypatch):
    monkeypatch.setattr(brain.Calls, "BACK_S", 0.1)   # by then the Nous gateway has closed the session itself
    hermes, app = Hermes(monkeypatch), App()
    monkeypatch.setattr(live_rtc, "_online", lambda: hermes.online)
    app.say(type="rtc", sdp=OFFER, rules=True)
    app.until(app.answers)
    hermes.online = False
    app.say(type="quit")
    assert app.over.wait(5) and not hermes.opened


ENDED = """
import sys
sys.path.insert(0, sys.argv[1])
import pytest
from talaria import brain, live_rtc, sound
from tests.hermes_voice import Hermes
hermes = Hermes(pytest.MonkeyPatch())
sound.find = lambda platform=None: None
def online():
    return hermes.online
live_rtc._online = online
real = live_rtc.exchange
def exchange(*args, **kw):
    done = real(*args, **kw)
    hermes.online = sys.argv[2] == "online"
    return done
live_rtc.exchange = exchange
brain.serve(lambda key, default: default)
"""


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends a program without a word")
@pytest.mark.parametrize("network, outcome", (("online", "confirmed"), ("offline", "unconfirmed")))
def test_ended_by_the_system_the_brain_closes_the_voice_first(network, outcome):
    """The computer shuts down, or the user logs out: the app says nothing, and offline nobody can wait for the network."""
    child = subprocess.Popen([sys.executable, "-c", ENDED, str(ROOT), network], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        child.stdin.write(json.dumps({"type": "rtc", "sdp": OFFER, "rules": True}) + "\n")
        child.stdin.flush()
        while json.loads(child.stdout.readline())["type"] != "rtc":
            pass
        child.send_signal(signal.SIGTERM)
        assert child.wait(10) != 0
        assert [json.loads(line)["outcome"] for line in child.stdout] == [outcome]
    finally:
        child.kill()
        child.stdin.close()
        child.stdout.close()


def test_nothing_goes_on_once_the_app_has_said_quit(monkeypatch):
    """The brain may take a while to close the voice: what it was doing stops at once, and what waited never starts."""
    asked, thinking, go = [], threading.Event(), threading.Event()
    opening = threading.Event()

    def complete(messages, tools, **kw):
        asked.append(messages[-1])
        thinking.set()
        go.wait(5)
        return NS(content="", tool_calls=[NS(id="c1", function=NS(name="open_app", arguments='{"name": "Notes"}'))])
    hermes, app = Hermes(monkeypatch, opens=[lambda: opening.wait(5) and NOUS]), App(complete=complete)
    app.say(type="rtc", sdp=OFFER, rules=True)
    app.say(type="task", id="t1", text="Ouvre Notes")
    assert thinking.wait(5)
    app.say(type="task", id="t2", text="Ouvre Mail")
    app.say(type="quit")
    time.sleep(0.1)
    go.set()
    time.sleep(0.2)
    opening.set()
    assert app.over.wait(5) and hermes.released == ["live_1"]
    assert len(asked) == 1 and not {"action", "actions", "done"} & {m["type"] for m in app.told}


SAID = {"fr": "la voix est celle que tu as choisie dans Hermes", "en": "the voice is the one you chose in Hermes",
        "es": "la voz es la que elegiste en Hermes", "de": "die Stimme, die du in Hermes gewählt hast"}


@pytest.mark.parametrize("settings, nous, own", (({}, True, False), ({"rtc_auth": "api_key"}, True, True), ({"rtc_auth": "auto"}, True, False),
                                                 ({"rtc_auth": "auto"}, False, True), ({"live_engine": "gemini"}, True, True)))
@pytest.mark.parametrize("lang", LANGS)
def test_a_voice_is_offered_only_where_the_choice_counts(monkeypatch, lang, settings, nous, own):
    monkeypatch.setenv("TALARIA_LANG", lang)
    Hermes(monkeypatch, nous=nous)
    kept = {"live_engine": "gpt-live", **settings}
    read = lambda key, default: kept.get(key, default)
    now = commands.choices(read)
    assert bool(now["voices"]) is own and isinstance(now["voices"], list)   # an empty list: said on the page, instead of a choice without effect
    if not own:
        done = commands.choose(read, kept.__setitem__, heard="quartz")
        assert not done["ok"] and SAID[lang] in done["error"] and "rtc_voice" not in kept


@pytest.mark.parametrize("lang, words", (("fr", "mets Hermes à jour"), ("en", "update Hermes"), ("es", "actualiza Hermes"), ("de", "aktualisiere Hermes")))
def test_a_hermes_without_its_live_voice_asks_for_its_update(monkeypatch, lang, words):
    monkeypatch.setenv("TALARIA_LANG", lang)
    Hermes(monkeypatch)
    monkeypatch.setitem(sys.modules, "speech.voice.live_engines", None)
    assert words in call(rtc_auth="nous")["error"]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("status, body", ((401, "invalid_api_key"), (403, "model_not_found"), (404, "model_not_found")))
def test_an_account_refused_is_checked_not_tried_again(monkeypatch, status, body, lang):
    monkeypatch.setenv("TALARIA_LANG", lang)
    Hermes(monkeypatch, opens=[VendorRefusal(503, ""), VendorRefusal(status, body)])
    later, said = call()["error"].partition(":")[2], call()   # « try again in a moment »
    assert later not in said["error"] and "Nous" in said["error"] and other_voice(said["error"]) and "OpenAI" not in said["error"]
    assert body in said["detail"] and "_" not in said["error"]


@pytest.mark.parametrize("keys, voice", (({}, "gpt-live"), ({"TALARIA_GEMINI_API_KEY": "AIza-1"}, "gemini"),
                                         ({"GEMINI_API_KEY": "AIza-2"}, "gpt-live")))   # there for other work: neither the voice nor who pays changes
def test_with_an_account_signed_in_the_voice_changes_only_for_a_key_given_to_talaria(monkeypatch, keys, voice):
    Hermes(monkeypatch, keys=keys)
    assert commands.engine(lambda key, default: default) == voice


def test_a_sign_in_that_could_not_be_read_blames_neither_hermes_nor_talaria(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "en")

    class ConnectError(Exception):   # httpx's: not an OSError
        pass
    Hermes(monkeypatch, opens=[ConnectError("no route")] * 2)
    said = call()
    assert "ConnectError" not in said["error"] and "update" not in said["error"] and "ConnectError" in said["detail"]
    assert "No Internet connection" in call(online=False)["error"]


@pytest.mark.parametrize("lang", LANGS)
def test_a_hermes_whose_voice_changed_asks_for_an_update(monkeypatch, lang):
    monkeypatch.setenv("TALARIA_LANG", lang)
    Hermes(monkeypatch)
    sys.modules["speech.voice.live"].gpt_live_status = lambda: {}   # it takes the settings no more
    said = call()
    assert "TypeError" not in said["error"] and brain.spoken("hermes_changed") in said["error"] and "TypeError" in said["detail"]


def test_a_voice_refused_is_not_a_missing_connection(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "en")
    Hermes(monkeypatch, opens=[VendorUnreachable("nodename")], keys={"OPENAI_API_KEY": "sk-one"}, posts=[(503, '{"error": {"code": "overloaded"}}')])
    said = call(online=False, rtc_auth="auto")
    assert "Internet" not in said["error"] and "GPT-Live" in said["error"]
    assert "overloaded" not in said["error"] and "503" not in said["error"]   # for the trace only
    assert "overloaded" in said["detail"] and "nodename" in said["detail"]
