"""What the user is told when something is missing: what happened and the one thing to do, in their language; the
raw error goes to the trace only."""
import sys
from types import SimpleNamespace as NS

import pytest

from talaria import brain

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
