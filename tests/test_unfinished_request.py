"""A request that stops half-way leaves what it had done, so « continue » does not start it again."""
import json
from types import SimpleNamespace as NS

import pytest

from talaria import brain, commands
from test_plan_between_turns import CLICK, OPEN, PLAN, act, p

WRITE = {"tool": "type_text", "args": {"label": "Message", "text": "D'accord pour vendredi, à 12 h 45"}}


def session(replies, streamed=False, **kw):
    asked = []

    def complete(messages, tools, *_):
        asked.append(messages)
        reply = replies[min(len(asked), len(replies)) - 1]
        if isinstance(reply, Exception):
            raise reply
        return NS(content="", tool_calls=[NS(id=f"a{len(asked)}", function=NS(name=reply[0], arguments=json.dumps(reply[1])))])

    def stream(messages, tools, *_):
        for call in complete(messages, tools).tool_calls:
            yield ("call", call)
            yield ("text", "")   # the stop is seen between two pieces of the reply
    b = brain.Brain(complete, stream=stream if streamed else None, **kw)
    return b, asked


def ok(sent):
    calls = [c for m in sent for c in ([m["call"]] if m["type"] == "action" else m.get("calls") or [])]
    return {"results": [{"call_id": c["call_id"], "result": {"ok": True}} for c in calls], "elements": ""}


def memory(asked):
    """What the next request is told of the one before."""
    return next(m["content"] for m in asked[-1] if m["role"] == "assistant")


FINISH = ("finish", {"text": "Voilà."})


def test_a_request_stopped_while_it_acts_keeps_what_was_done():
    b, asked = session([act(PLAN, [p(1, OPEN), p(2, CLICK)], look=True), act([], [p(3, WRITE)]), FINISH])
    sent = []
    b.run({"id": "t1", "text": "Réponds à Sarah"}, sent.append, lambda i: ok(sent) if len(asked) == 1 else None)
    b.run({"id": "t2", "text": "continue"}, sent.append, lambda i: None)
    told = memory(asked)
    done, unsure = told.split("Peut-être fait")
    assert told.startswith("(interrompu") and "open_app Mail" in done and "click SNCF" in done
    assert "type_text" not in done and "type_text Message D'accord pour vendredi" in unsure
    assert "« Noter le prix »" in told


def test_a_request_stopped_while_the_model_writes_keeps_what_was_sent():
    b, asked = session([act([], [OPEN, CLICK], look=True), FINISH], streamed=True)

    def send(message):
        if message["type"] == "action":
            b.cancelled.add("t1")
    b.run({"id": "t1", "text": "Réponds à Sarah"}, send, lambda i: None)
    b.run({"id": "t2", "text": "continue"}, lambda m: None, lambda i: None)
    assert "Peut-être fait" in memory(asked) and "open_app Mail" in memory(asked)


def test_a_model_error_keeps_what_was_done():
    b, asked = session([act([], [OPEN, CLICK], look=True), ValueError("bad"), FINISH])
    sent = []
    b.run({"id": "t1", "text": "Réponds à Sarah"}, sent.append, lambda i: ok(sent))
    b.run({"id": "t2", "text": "continue"}, sent.append, lambda i: None)
    assert "Déjà fait : open_app Mail ; click SNCF" in memory(asked) and "Peut-être" not in memory(asked)


def test_too_many_steps_keeps_the_question_and_what_was_done(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    b, asked = session([act([], [OPEN], look=True), act([], [CLICK], look=True), FINISH], max_steps=2)
    sent = []
    b.run({"id": "t1", "text": "Trie mes mails"}, sent.append, lambda i: ok(sent))
    b.run({"id": "t2", "text": "oui"}, sent.append, lambda i: None)
    assert "Tu veux que je continue ?" in memory(asked) and "click SNCF" in memory(asked)


def test_a_step_that_failed_is_not_said_done():
    b, asked = session([act([], [OPEN, CLICK], look=True), act([], [CLICK], look=True), FINISH])

    def receive(_id):
        return {"results": [{"call_id": f"a{len(asked)}.0", "result": {"ok": len(asked) == 1}}, {"call_id": f"a{len(asked)}.1", "result": {"ok": False}}]}
    b.run({"id": "t1", "text": "Trouve le billet"}, lambda m: None, receive)
    b.run({"id": "t2", "text": "continue"}, lambda m: None, lambda i: None)
    assert memory(asked).startswith(brain.spoken("stuck_on", what="sncf"))   # what Talaria said, then what it did
    assert "Déjà fait : open_app Mail." in memory(asked)


def test_a_long_request_leaves_a_short_memory():
    long = {"tool": "type_text", "args": {"text": "mot " * 400}}
    b, asked = session([act([], [long] * 5, look=True)] * 6 + [ValueError("bad"), FINISH])
    sent = []
    b.run({"id": "t1", "text": "Écris"}, sent.append, lambda i: ok(sent))
    b.run({"id": "t2", "text": "continue"}, sent.append, lambda i: None)
    assert len(memory(asked)) < 1600


@pytest.mark.parametrize("name", ["web_search", "ask_agent"])
def test_a_hermes_tool_already_run_is_kept_too(monkeypatch, name):
    monkeypatch.setattr(commands, "approvals_mode", lambda: "off")
    b, asked = session([(name, {"query": "TVA billet"} if name == "web_search" else {"task": "Range mes factures"}), ValueError("bad"), FINISH],
                       hermes_tools=[{"type": "function", "function": {"name": name}}], run_tool=lambda n, a: "ok")
    b.run({"id": "t1", "text": "Fais-le"}, lambda m: None, lambda i: None)
    b.run({"id": "t2", "text": "continue"}, lambda m: None, lambda i: None)
    assert ("TVA billet" if name == "web_search" else "Range mes factures") in memory(asked)
