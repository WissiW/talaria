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


@pytest.fixture(autouse=True)
def _connected(monkeypatch):
    monkeypatch.setattr(live_rtc, "_online", lambda: True)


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


@pytest.mark.parametrize("status, text", [
    (404, "{'error': {'message': 'No endpoints found that support image input', 'code': 404}}"),
    (404, "{'type': 'error', 'error': {'type': 'not_found_error', 'message': 'model: claude-old'}}"),
    (400, "{'error': {'message': 'The model `old` does not exist or you do not have access to it.'}}"),
    (400, "{'error': {'message': 'This model does not support image inputs'}}"),
    (400, "{'detail': \"The 'gpt-x' model is not supported when using Codex with a ChatGPT account.\"}"),
    (500, "{'error': {'message': 'image input is not supported - hint: you may need to provide the mmproj'}}"),
])
def test_a_model_that_cannot_do_it_is_changed_not_asked_again(status, text):
    said = brain._plain_error(Refused(status, text))
    assert said not in (brain.spoken("refused"), brain.spoken("busy"))
    assert said == brain.spoken("wrong_model")


@pytest.mark.parametrize("status, text, key", [
    (400, "{'error': {'message': 'Your request was flagged by our safety system'}}", "refused"),
    (400, "{'error': {'message': 'image exceeds 5 MB maximum'}}", "refused"),
    (401, "{'error': {'message': 'invalid api key'}}", "access"),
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
]


def test_a_passing_rate_limit_is_still_one():
    assert brain._plain_error(Refused(429, "{'error': {'message': 'Rate limit reached, try again in 2 s'}}")) == brain.spoken("busy")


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
                             credentials=lambda order: (list(creds), ""))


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
    said = exchange(unreachable, NOUS)
    assert "injoignable" not in said["error"] and "urlopen" not in said["error"]
    assert said["error"].startswith(OFFLINE[lang]) and "nodename" in said["detail"]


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
                             credentials=lambda order: ([], "GPT-Live could not verify your Nous login: sign in again."))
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
