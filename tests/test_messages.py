"""What the user is told when something is missing: what happened and the one thing to do, in their language; the
raw error goes to the trace only."""
import io
import json
import sys
import threading
import urllib.error
from types import ModuleType, SimpleNamespace as NS

import pytest

from talaria import brain, live_rtc

LANGS = ("fr", "en", "es", "de")


class Refused(Exception):
    def __init__(self, status, text):
        super().__init__(f"Error code: {status} - {text}")
        self.status_code = status


def failing(exc):
    def complete(messages, tools):
        raise exc
    return complete


def error_of(complete, **kw):
    sent = []
    brain.Brain(complete, stream=None, **kw).run({"id": "t1", "text": "Fais"}, sent.append, lambda i: None)
    return next(m for m in sent if m["type"] == "error")


@pytest.mark.parametrize("lang", LANGS)
def test_a_model_signed_out_is_never_a_request_to_rephrase(monkeypatch, lang):
    monkeypatch.setenv("TALARIA_LANG", lang)
    said = error_of(brain.hermes_complete("openai/gpt-5.4-mini", "openai-codex", resolve=lambda *a, **k: (None, None)))
    assert said["error"] != brain.spoken("refused")
    assert said["error"] == brain.spoken("no_access", model="gpt-5.4-mini")
    assert "openai-codex" in said["detail"]   # which account: for the trace


def no_client(monkeypatch, remaining=None):
    """Hermes gives no client for the model; `remaining`: the seconds left on the limit it wrote down for itself."""
    guard = ModuleType("agent.nous_rate_guard")
    guard.nous_rate_limit_remaining = lambda **k: remaining
    monkeypatch.setitem(sys.modules, "agent", ModuleType("agent"))
    monkeypatch.setitem(sys.modules, "agent.nous_rate_guard", guard)
    return lambda *a, **k: (None, None)


def test_a_quota_hermes_already_knows_is_used_up_never_reads_as_signed_out(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "en")
    none = no_client(monkeypatch, remaining=1800.0)
    said = error_of(brain.hermes_complete("openai/gpt-5.4-mini", "nous", resolve=none), provider="nous")
    assert "has no access" not in said["error"]
    assert said.get("quota") and "Hermes quota" in said["error"]
    other = error_of(brain.hermes_complete("gpt-5.4", "openai-codex", resolve=none), provider="openai-codex")
    assert other["error"] == brain.spoken("no_access", model="gpt-5.4")   # that limit is not ChatGPT's


def test_without_internet_the_brain_does_not_blame_the_account(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "en")
    monkeypatch.setattr(live_rtc, "_online", lambda: False)
    said = error_of(brain.hermes_complete("m", "nous", resolve=no_client(monkeypatch)))
    assert said["error"].startswith("No Internet connection")


def test_once_the_account_is_connected_the_next_request_still_streams():
    talaria = brain.Brain(brain.hermes_complete("m", resolve=lambda *a, **k: (None, None)))
    talaria.run({"id": "t1", "text": "Fais"}, lambda m: None, lambda i: None)
    assert talaria.stream is not None


@pytest.mark.parametrize("lang", LANGS)
def test_a_hermes_that_changed_asks_for_an_update(monkeypatch, lang):
    monkeypatch.setenv("TALARIA_LANG", lang)
    monkeypatch.setitem(sys.modules, "agent", None)   # `from agent.auxiliary_client import …` raises ImportError
    said = error_of(brain.hermes_complete("m"))
    assert said["error"] != brain.spoken("refused")
    assert said["error"] == brain.spoken("hermes_changed")
    assert "auxiliary_client" in said["detail"] and "auxiliary_client" not in said["error"]


@pytest.mark.parametrize("error", (TypeError("got an unexpected keyword argument 'is_vision'"), AttributeError("no attribute 'x'")))
def test_a_hermes_whose_client_is_asked_another_way_asks_for_an_update_too(error):
    def resolve(*a, **k):
        raise error
    said = error_of(brain.hermes_complete("m", resolve=resolve))
    assert said["error"] == brain.spoken("hermes_changed") and str(error) in said["detail"]


def hermes_voice(monkeypatch, **functions):
    """Hermes's GPT-Live module, with these functions only."""
    voice = ModuleType("speech.voice")
    voice.live = ModuleType("speech.voice.live")
    vars(voice.live).update(functions)
    monkeypatch.setitem(sys.modules, "speech", ModuleType("speech"))
    monkeypatch.setitem(sys.modules, "speech.voice", voice)
    return live_rtc.exchange("v=0\r\n", lambda key, default: default)


def test_a_sign_in_that_could_not_be_read_blames_neither_hermes_nor_talaria(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "en")

    class ConnectError(Exception):   # httpx's: not an OSError
        pass

    def login(read_only):
        raise ConnectError("no route")
    said = hermes_voice(monkeypatch, _nous_login=login)
    assert "ConnectError" not in said["error"] and "update" not in said["error"] and "ConnectError" in said["detail"]
    monkeypatch.setattr(live_rtc, "_online", lambda: False)
    assert hermes_voice(monkeypatch, _nous_login=login)["error"].startswith(OFFLINE["en"])


@pytest.mark.parametrize("lang", LANGS)
def test_a_hermes_whose_voice_changed_asks_for_an_update(monkeypatch, lang):
    monkeypatch.setenv("TALARIA_LANG", lang)
    said = hermes_voice(monkeypatch)   # no `_nous_login` in it any more
    assert "AttributeError" not in said["error"] and "_nous_login" not in said["error"]
    assert brain.spoken("hermes_changed") in said["error"]
    assert "_nous_login" in said["detail"]


@pytest.mark.parametrize("status, text", [
    (404, "{'error': {'message': 'No endpoints found that support image input', 'code': 404}}"),
    (404, "{'type': 'error', 'error': {'type': 'not_found_error', 'message': 'model: claude-old'}}"),
    (400, "{'error': {'message': 'The model `old` does not exist or you do not have access to it.'}}"),
    (400, "{'error': {'message': 'This model does not support image inputs'}}"),
    (400, "{'detail': \"The 'gpt-x' model is not supported when using Codex with a ChatGPT account.\"}"),
    (500, "{'error': {'message': 'image input is not supported - hint: you may need to provide the mmproj'}}"),
    (400, "{'error': {'message': 'registry.ollama.ai/library/gemma3:4b does not support tools'}}"),
    (400, "{'error': {'message': 'This model does not support tool use'}}"),
    (403, "{'error': {'code': 'model_not_supported_on_free_tier', 'message': 'Model is not available on the free tier'}}"),
    (404, "{'error': {'message': 'Model is not available on the free tier'}}"),
])
def test_a_model_that_cannot_do_it_is_changed_not_asked_again(status, text):
    said = brain._plain_error(Refused(status, text))
    assert said not in (brain.spoken("refused"), brain.spoken("busy"))
    assert said == brain.spoken("wrong_model")


@pytest.mark.parametrize("status, text, key", [
    (400, "{'error': {'message': 'Your request was flagged by our safety system'}}", "refused"),
    (400, "{'error': {'message': 'image exceeds 5 MB maximum'}}", "refused"),
    (401, "{'error': {'message': 'invalid api key'}}", "access"),
    (401, "Claude Code isn't signed in where Hermes runs it. Sign in with `/Users/x/.local/bin/claude auth login`, then send your message again.", "claude_code"),
    (502, "{'error': {'message': 'Bad gateway'}}", "busy"),
])
def test_the_other_refusals_keep_their_own_sentence(status, text, key):
    assert brain._plain_error(Refused(status, text)) == brain.spoken(key)


# ── A limit reached: whose, and what to do ─────────────────────────────────

LIMITS = [
    (429, "{'error': {'type': 'usage_limit_reached', 'message': 'The usage limit has been reached', 'resets_in_seconds': 9000}}"),
    (429, "{'error': {'code': 'insufficient_quota', 'message': 'You exceeded your current quota'}}"),
    (402, "{'error': {'message': 'Insufficient credits', 'code': 402}}"),
    (400, "{'error': {'message': 'Your credit balance is too low to access the Anthropic API'}}"),
    (403, "{'error': {'message': 'Key limit exceeded (total limit)', 'code': 403}}"),
    (429, "{'error': {'message': 'Rate limit exceeded: free-models-per-day', 'code': 429}}"),
    # Hermes's own list of them (agent/error_classifier.py)
    (400, "{'error': {'message': \"You're out of extra usage. Add more at claude.ai/settings/usage\"}}"),
    (403, "{'error': {'message': 'Budget limit exceeded (monthly limit)', 'code': 403}}"),
    (403, "{'error': {'code': 'personal-team-blocked:spending-limit', 'message': 'Forbidden'}}"),
    (429, "{'error': {'code': 'organization_spend_limit_exceeded', 'message': 'Limit reached'}}"),
    (429, "{'error': {'message': 'you have reached your weekly usage limit, upgrade for higher limits'}}"),
    (429, "{'error': {'message': 'You exceeded your current quota, please check your plan and billing details.'}}"),
    (429, "[{'error': {'message': 'You exceeded your current quota. Please retry in 33.5s.', 'details': [{'violations': "
          "[{'quotaId': 'GenerateRequestsPerDayPerProjectPerModel-FreeTier'}]}]}}]"),
]


@pytest.mark.parametrize("text", (
    "{'error': {'message': 'Rate limit reached, try again in 2 s'}}",
    "[{'error': {'message': 'You exceeded your current quota. Quota exceeded for metric: generate_content_free_tier_requests, "
    "limit: 10. Please retry in 12.4s.'}}]",   # Gemini, so many a minute
))
def test_a_passing_rate_limit_is_still_one(text):
    assert not live_rtc.is_quota_refusal(429, text)
    assert brain._plain_error(Refused(429, text)) == brain.spoken("busy")


def test_empty_hermes_credits_are_not_a_model_that_no_longer_exists(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "en")
    said = error_of(failing(Refused(404, "{'error': {'code': 'insufficient_credits_for_paid_model', 'message': 'Not Found'}}")))
    assert said.get("quota") and "Hermes quota" in said["error"]


def served(setting, *lines, **kw):
    """`hermes talaria brain` with these lines in: what it sends."""
    out = io.StringIO()
    brain.serve(lambda key, default: setting.get(key, default), stdin=io.StringIO("".join(json.dumps(l) + "\n" for l in lines)),
                stdout=out, **kw)
    return [json.loads(line) for line in out.getvalue().splitlines()]


@pytest.mark.parametrize("status, text", LIMITS)
def test_a_limit_reached_is_not_a_moment_to_wait(monkeypatch, status, text):
    monkeypatch.setenv("TALARIA_LANG", "en")
    sent = served({"brain_provider": "openai-codex", "brain_model": "m"}, {"type": "task", "id": "t1", "text": "Fais"},
                  complete=failing(Refused(status, text)))
    said = next(m for m in sent if m["type"] == "error")
    assert said["error"] not in (brain.spoken("busy"), brain.spoken("refused"))
    assert "ChatGPT" in said["error"] and "Hermes" not in said["error"]
    assert text[:40] in said["detail"]
    assert not brain._transient(Refused(status, text))   # no second try: it would only be refused again


def test_the_empty_account_named_is_the_one_in_use(monkeypatch):
    monkeypatch.setattr(live_rtc, "quota_message", lambda *a, **k: "Hermes quota used up.")
    empty = failing(Refused(402, "Insufficient credits"))
    for provider, words in (("openrouter", "openrouter"), ("nous", "Hermes quota")):
        sent = served({"brain_provider": provider, "brain_model": "m"}, {"type": "task", "id": "t1", "text": "Fais"}, complete=empty)
        assert words in next(m for m in sent if m["type"] == "error")["error"]


def test_a_model_picked_while_it_runs_brings_its_own_account(monkeypatch):
    monkeypatch.setattr(live_rtc, "quota_message", lambda *a, **k: "Hermes quota used up.")
    monkeypatch.setattr(brain, "hermes_complete", lambda *a, **k: failing(Refused(402, "Insufficient credits")))
    chosen = threading.Event()
    sent = []

    class Out:
        def write(self, line):
            sent.append(json.loads(line))
            if sent[-1]["type"] == "chosen":
                chosen.set()

        def flush(self): pass

    def typed():
        yield json.dumps({"type": "choose", "provider": "openrouter", "model": "m"})
        chosen.wait(5)
        yield json.dumps({"type": "task", "id": "t1", "text": "Fais"})
    brain.serve(lambda key, default: default, stdin=typed(), stdout=Out(), save=lambda key, value: None)
    assert "openrouter" in next(m for m in sent if m["type"] == "error")["error"]


def exchange(post, *creds, **settings):
    return live_rtc.exchange("v=0\r\n", lambda key, default: settings.get(key, default), post=post,
                             credentials=lambda order: (list(creds), "", ""))


def answering(status, body):
    def post(cred, sent, timeout):
        raise urllib.error.HTTPError("https://x", status, "", None, io.BytesIO(body))
    return post


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("status, body", ((401, b'{"error": {"code": "invalid_api_key"}}'), (403, b'{"error": {"code": "model_not_found"}}'),
                                          (404, b'{"error": {"code": "model_not_found"}}')))
def test_a_voice_account_refused_is_checked_not_tried_again(monkeypatch, status, body, lang):
    monkeypatch.setenv("TALARIA_LANG", lang)
    later = exchange(answering(503, b""), NOUS)["error"].partition(":")[2]   # « try again in a moment »
    mine = exchange(answering(status, body), NS(source="api_key", kind="api_key"))
    hermes = exchange(answering(status, body), NOUS)
    for said, account in ((mine, "OpenAI"), (hermes, "Nous")):
        assert later not in said["error"] and account in said["error"] and "Gemini Live" in said["error"]
        assert body.decode() in said["detail"] and "_" not in said["error"]
    assert "Nous" not in mine["error"] and "OpenAI" not in hermes["error"]


def test_the_voice_on_an_openai_key_never_blames_the_hermes_quota():
    def post(cred, body, timeout):
        raise urllib.error.HTTPError("https://x", 429, "", None, io.BytesIO(b'{"error": {"code": "insufficient_quota"}}'))
    said = exchange(post, NS(source="api_key", kind="api_key"))
    assert "Hermes quota" not in said["error"] and "OpenAI" in said["error"] and "insufficient_quota" not in said["error"]
    assert not said.get("quota")   # the model that acts may well answer: the session goes on in writing


# ── No Internet (a train) ──────────────────────────────────────────────────

OFFLINE = {"fr": "Pas de connexion Internet", "en": "No Internet connection", "es": "Sin conexión a Internet",
           "de": "Keine Internetverbindung"}
NOUS = NS(source="nous", kind="nous")


def unreachable(cred, body, timeout):
    raise urllib.error.URLError(OSError(8, "nodename nor servname provided, or not known"))


@pytest.mark.parametrize("lang", LANGS)
def test_without_internet_the_voice_says_so(monkeypatch, lang):
    monkeypatch.setenv("TALARIA_LANG", lang)
    monkeypatch.setattr(live_rtc, "_online", lambda: False)
    said = exchange(unreachable, NOUS)
    assert "injoignable" not in said["error"] and "urlopen" not in said["error"]
    assert said["error"].startswith(OFFLINE[lang]) and "nodename" in said["detail"]


def test_a_voice_out_of_reach_alone_is_not_a_missing_connection(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "en")
    said = exchange(unreachable, NOUS)   # the rest of the Internet answers
    assert "Internet" not in said["error"] and "in a moment" in said["error"] and "nodename" in said["detail"]


class APIConnectionError(Exception):
    """As the OpenAI client raises it: no status, and the address asked."""

    def __init__(self, url="https://inference.example.com/v1/chat/completions"):
        super().__init__("Connection error.")
        self.request = NS(url=url)


@pytest.mark.parametrize("lang", LANGS)
def test_without_internet_the_model_is_not_blamed(monkeypatch, lang):
    monkeypatch.setenv("TALARIA_LANG", lang)
    cut = APIConnectionError()
    assert error_of(failing(cut))["error"] == brain.spoken("busy")   # the connection works: the model alone
    monkeypatch.setattr(live_rtc, "_online", lambda: False)
    assert error_of(failing(cut))["error"].startswith(OFFLINE[lang])
    assert error_of(failing(TimeoutError("timed out")))["error"].startswith(OFFLINE[lang])
    assert error_of(failing(Refused(503, "overloaded")))["error"] == brain.spoken("busy")   # somebody answered


@pytest.mark.parametrize("url", ("http://127.0.0.1:8000/v1", "http://localhost:11434/v1", "http://192.168.1.20:1234/v1",
                                 "http://[::1]:8000/v1", "http://studio.local:8000/v1"))
def test_a_model_on_this_network_needs_no_internet(monkeypatch, url):
    monkeypatch.setattr(live_rtc, "_online", lambda: False)
    assert error_of(failing(APIConnectionError(url)))["error"] == brain.spoken("busy")


def test_a_voice_refused_is_not_a_missing_connection(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "en")

    def post(cred, body, timeout):
        if cred.kind == "nous":
            unreachable(cred, body, timeout)
        raise urllib.error.HTTPError("https://x", 503, "", None, io.BytesIO(b'{"error": {"code": "overloaded"}}'))
    said = exchange(post, NOUS, NS(source="api_key", kind="api_key"))
    assert "Internet" not in said["error"] and "GPT-Live" in said["error"]
    assert "overloaded" not in said["error"] and "503" not in said["error"]   # for the trace only
    assert "overloaded" in said["detail"] and "nodename" in said["detail"]


@pytest.mark.parametrize("online", (True, False))
def test_no_credential_blames_the_account_only_with_a_connection(monkeypatch, online):
    monkeypatch.setenv("TALARIA_LANG", "en")
    said = live_rtc.exchange("v=0\r\n", lambda key, default: default, online=lambda: online,
                             credentials=lambda order: ([], "GPT-Live could not verify your Nous login: sign in again.", ""))
    assert ("sign in again" in said["error"]) is online and not said["error"].endswith("..")
    assert said["error"].startswith(OFFLINE["en"]) is not online


# ── The Hermes agent fails a task handed to it ─────────────────────────────

@pytest.mark.parametrize("lang", LANGS)
def test_a_task_the_agent_failed_is_said_plainly(monkeypatch, lang):
    monkeypatch.setenv("TALARIA_LANG", lang)
    sent, told = [], threading.Event()

    def run(argv):
        raise FileNotFoundError(2, "No such file or directory", "hermes")
    brain.agent_runner(lambda m: (sent.append(m), told.set()), run=run)("Prépare le rapport")
    assert told.wait(5) and sent[0]["failed"]
    assert "Errno" not in sent[0]["text"] and (lang == "fr" or not sent[0]["text"].startswith("Ton agent"))
    assert sent[0]["text"] == brain.spoken("agent_failed") and "Errno" in sent[0]["detail"]
