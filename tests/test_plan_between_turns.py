"""The plan from one turn to the next: what the brain remembers of it, and what the capsule ends up showing."""
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from talaria import brain
from test_plan_streaming import chunks

PLAN = ["Ouvrir Mail", "Trouver le billet", "Noter le prix"]
OPEN = {"tool": "open_app", "args": {"name": "Mail"}}
CLICK = {"tool": "click", "args": {"label": "SNCF"}}
KEYS = {"tool": "press_keys", "args": {"keys": "return"}}
both = pytest.mark.parametrize("streamed", [True, False])
LIST = Path(__file__).parents[1] / "talaria" / "companion" / "lib" / "plan.js"
REPLAY = """const { Plan } = require(process.argv[1]); const p = new Plan(); const seen = []
for (const m of JSON.parse(process.argv[2])) {
  if (m.plan) m.plan.length ? p.update('t1', m.plan) : p.clear()
  else if (m.part) { p.begins(m.part); seen.push(p.stages.map(s => s.state).join(' ')); p.ended(true) } else if (m.done) p.finish()
}
console.log(JSON.stringify({ seen, end: p.stages.map(s => s.state).join(' ') }))"""


def p(part, step):
    return {"part": part, **step}


def act(plan, steps, say="C'est noté.", **more):
    return "act", {"plan": plan, "steps": steps, **({"look": True} if more.pop("look", False) else {"say": say}), **more}


def drive(replies, streamed, on=None, answer=None):
    """Runs one request on a stand-in model, a reply a turn (the last one again after that), every action worked."""
    asked, sent = [], []

    def reply():
        name, args = replies[min(len(asked), len(replies)) - 1]
        return NS(id=f"a{len(asked)}", function=NS(name=name, arguments=json.dumps(args, ensure_ascii=False)))

    def stream(messages, tools, *_):
        asked.append(messages)
        call = reply()
        if call.function.name != "act":
            yield ("call", call)
            return
        for kind, item in brain._stream_calls(chunks(call.function.arguments)):
            item.id = call.id
            yield (kind, item)

    def complete(messages, tools, *_):
        asked.append(messages)
        return NS(content="", tool_calls=[reply()])
    b = brain.Brain(complete, stream=stream if streamed else None)

    def send(message):
        sent.append(message)
        if on:
            on(b, message)

    def receive(_id):
        calls = [c for m in sent for c in ([m["call"]] if m["type"] == "action" else m.get("calls") or [])]
        return {"results": [{"call_id": c["call_id"], "result": {"ok": True}} for c in calls],
                "elements": answer(len(asked)) if answer else "", "image": "aW1n"}
    b.run({"id": "t1", "text": "Trouve le prix du billet et note-le"}, send, receive)
    return sent, asked, b


def actions(sent):
    return [c for m in sent for c in ([m["call"]] if m["type"] == "action" else m.get("calls") or [])]


def said(sent):
    return [m["text"] for m in sent if m["type"] == "done"]


def replay(sent):
    """What the companion's list goes through, and how it ends."""
    if not shutil.which("node"):
        pytest.skip("node is missing")
    told = [{"plan": m["items"]} if m["type"] == "plan" else {"done": True} if m["type"] == "done" else None for m in sent]
    told = [x for m, t in zip(sent, told) for x in ([t] if t else [{"part": c.get("part")} for c in actions([m])])]
    out = subprocess.run(["node", "-e", REPLAY, str(LIST), json.dumps(told)], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@both
def test_no_plan_on_a_later_turn_means_the_same_one(streamed):
    sent, _, _ = drive([act(PLAN, [p(1, OPEN)], look=True), act([], [p(2, CLICK)], look=True), act([], [p(3, KEYS)])], streamed)
    assert [c.get("part") for c in actions(sent)] == [1, 2, 3]
    assert replay(sent)["end"] == "done done done" and said(sent) == ["C'est noté."]


@both
def test_a_step_that_names_no_stage_stays_with_the_last_one(streamed):
    sent, _, _ = drive([act(PLAN, [p(1, OPEN), p(2, CLICK)], look=True), act(PLAN, [KEYS], look=True), act(PLAN, [p(3, KEYS)])], streamed)
    assert [c.get("part") for c in actions(sent)] == [1, 2, 2, 3]
    seen = replay(sent)["seen"]
    assert not [s for s in seen[1:] if s.startswith("doing")]


@both
def test_only_what_is_left_of_the_plan_sent_again(streamed):
    for later in (PLAN[1:], ["Trouver le billet", "Ajouter le prix"]):
        sent, _, _ = drive([act(PLAN, [p(1, OPEN)], look=True), act(later, [p(1, CLICK), p(2, KEYS)])], streamed)
        assert [m["items"] for m in sent if m["type"] == "plan"][-1] == PLAN[:1] + later
        assert [c.get("part") for c in actions(sent)] == [1, 2, 3]
        assert replay(sent)["end"] == "done done done"


@both
def test_an_action_called_alone_goes_with_the_stage_under_way(streamed):
    sent, _, _ = drive([act(PLAN, [p(1, OPEN)], look=True), ("click", {"label": "SNCF"}), act([], [p(2, CLICK), p(3, KEYS)])], streamed)
    assert [c.get("part") for c in actions(sent)] == [1, 1, 2, 3]
    assert replay(sent)["end"] == "done done done"


def test_the_rules_say_how_a_plan_goes_on():
    rule = next(line for line in brain.BRAIN_RULES.replace("\\\n", "").splitlines() if "give `act` a `plan`" in line)
    assert "even a single one" in rule and "plan=[]" in rule and "Send the plan again" not in rule


def test_a_stage_number_written_as_text_or_decimal():
    assert brain._parts([{"part": "1"}, {"part": 2.0}, {"part": "3"}], 3) == [1, 2, 3]
    assert brain._parts([{"part": 2.5}, {"part": True}, {"part": "deux"}, {"part": None}], 3) == [1, 1, 1, 1]


@both
def test_a_stage_named_twice_keeps_its_place(streamed):
    plan = ["Ouvrir Mail", "Copier le prix", "Ouvrir Notes", "Ouvrir Mail", "Archiver le message"]
    sent, _, _ = drive([act(plan, [p(i + 1, OPEN) for i in range(4)], look=True), act(plan, [p(5, KEYS)])], streamed)
    items = next(m["items"] for m in sent if m["type"] == "plan")
    assert [items[c["part"] - 1] for c in actions(sent)] == plan
    assert replay(sent)["end"] == "done done done done done"


def heard(messages):
    """What the model is told in its last message, and in the tool answers of the turn."""
    return json.dumps(messages, ensure_ascii=False)


@both
def test_a_sentence_said_with_stages_left_does_not_end_the_request(streamed):
    sent, asked, _ = drive([act(PLAN, [p(1, OPEN)], say="Mail est ouvert."), act([], [p(2, CLICK)], say="J'ouvre le billet."),
                            act([], [p(3, KEYS)])], streamed)
    assert said(sent) == ["C'est noté."] and len(asked) == 3
    assert [m.get("quick") for m in sent if m["type"] in ("actions", "actions_end")] == [None, None, True]   # the screen comes back
    assert "« Trouver le billet », « Noter le prix »" in heard(asked[1]) and asked[1][-1]["content"][-1]["type"] == "image_url"
    assert "« Trouver le billet »" not in heard(asked[2][-2:])


@both
def test_a_promise_with_no_action_is_asked_to_go_on(streamed):
    sent, asked, _ = drive([act(PLAN, [p(1, OPEN)], look=True), ("finish", {"text": "J'ouvre le message de Sarah."}),
                            act([], [p(2, CLICK), p(3, KEYS)])], streamed)
    assert said(sent) == ["C'est noté."] and len(asked) == 3
    last = asked[2][-1]
    assert last["role"] == "user" and "J'ouvre le message de Sarah." in heard(last) and "« Trouver le billet »" in heard(last)
    assert any(part["type"] == "image_url" for part in last["content"])


@both
def test_it_is_asked_twice_at_most_without_progress_then_believed(streamed):
    sent, asked, _ = drive([act(PLAN, [p(1, OPEN)], say="Mail est ouvert.")], streamed)
    assert len(asked) == 3 and said(sent) == ["Mail est ouvert."]
    sent, asked, _ = drive([act(PLAN, [p(1, OPEN)], look=True), ("finish", {"text": "Je ne trouve pas ce billet."})], streamed)
    assert len(asked) == 4 and said(sent) == ["Je ne trouve pas ce billet."]
    long = [f"Étape {i}" for i in range(1, 6)]   # each time a stage further: never counted
    sent, asked, _ = drive([act(long, [p(i, KEYS)], say=f"Étape {i} faite.") for i in range(1, 6)], streamed)
    assert len(asked) == 5 and said(sent) == ["Étape 5 faite."]


@both
def test_a_question_reaches_the_user_whatever_is_left(streamed):
    choices = [{"title": "Paris-Lyon"}, {"title": "Paris-Lille"}]
    sent, asked, _ = drive([act(PLAN, [p(1, OPEN)], look=True), ("finish", {"text": "Lequel ?", "choices": choices})], streamed)
    assert len(asked) == 2 and said(sent) == ["Lequel ?"]
    sent, asked, _ = drive([act(PLAN, [p(1, OPEN)], say="Je prends le billet de Lyon ?")], streamed)
    assert len(asked) == 1 and said(sent) == ["Je prends le billet de Lyon ?"]


@both
def test_going_back_to_an_earlier_stage_does_not_reopen_the_later_ones(streamed):
    sent, asked, _ = drive([act(PLAN, [p(1, OPEN), p(2, CLICK), p(3, KEYS)], look=True), act([], [p(2, CLICK)], say="C'est corrigé.")], streamed)
    assert len(asked) == 2 and said(sent) == ["C'est corrigé."]


def test_the_rules_say_that_the_sentence_ends_the_request():
    rule = next(line for line in brain.BRAIN_RULES.replace("\\\n", "").splitlines() if "call `act` ONCE" in line)
    assert "ends the request" in rule and "remains" in rule
