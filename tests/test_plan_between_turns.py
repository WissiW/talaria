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


def act(plan, steps, say="C'est noté.", look=False, **why):
    return "act", {"plan": plan, **why, "steps": steps, **({"look": True} if look else {"say": say})}


def drive(replies, streamed, on=None, answer=None, fails=None):
    """Runs one request on a stand-in model, a reply a turn (the last one again after that). Every action works, but
    those of `fails` (call id: result), and what comes after them in the same turn is not run."""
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
            if kind in ("partial", "call"):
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
        results, turn = [], f"a{len(asked)}"
        for call in actions(sent):
            stopped = any(r["call_id"].startswith(turn) and not r["result"]["ok"] for r in results)
            skipped = call["call_id"].startswith(turn) and stopped
            results.append({"call_id": call["call_id"], "result":
                            {"ok": False, "skipped": True} if skipped else (fails or {}).get(call["call_id"], {"ok": True})})
        return {"results": results,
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
    assert len(asked) == 3 and said(sent) == ["Je ne trouve pas ce billet."]   # told so in answer to the reminder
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


NOT_THERE = {"ok": False, "error": "No control named «SNCF» appeared."}


@both
@pytest.mark.parametrize("then", [[act([], [p(2, CLICK)], say="J'ouvre le billet."), act([], [p(3, KEYS)])],
                                  [act([], [CLICK], say="J'ouvre le billet."), act([], [p(3, KEYS)])],
                                  [("finish", {"text": "J'ouvre le message de la SNCF."}), act([], [p(2, CLICK), p(3, KEYS)])]])
def test_a_stage_that_failed_or_never_ran_is_still_to_do(streamed, then):
    whole = act(PLAN, [p(1, OPEN), p(2, CLICK), p(3, KEYS)])
    sent, asked, _ = drive([whole, *then], streamed, fails={"a1.1": NOT_THERE})
    assert said(sent) == ["C'est noté."] and len(asked) == 3
    assert "« Noter le prix »" in heard(asked[2]) and [c["part"] for c in actions(sent)][3:] == [2, 3]


@both
def test_the_last_stage_failed_half_way_is_still_to_do(streamed):
    whole = act(PLAN, [p(1, OPEN), p(2, CLICK), p(3, OPEN), p(3, KEYS)])
    sent, asked, _ = drive([whole, ("finish", {"text": "J'écris le prix."}), act([], [p(3, KEYS)])], streamed, fails={"a1.3": {"ok": False}})
    assert said(sent) == ["C'est noté."] and len(asked) == 3


REPLY = ["Ouvrir Mail", "Répondre à Sarah", "Envoyer la réponse"]
SEND = {"tool": "press_keys", "args": {"keys": "cmd+shift+d", "intent": "send"}}


@both
def test_a_message_sent_by_a_step_with_no_number_is_not_asked_for_again(streamed):
    steps = [p(1, OPEN), p(2, CLICK), SEND]
    sent, asked, _ = drive([act(REPLY, steps, say="C'est envoyé.")], streamed)
    assert len(asked) == 1 and said(sent) == ["C'est envoyé."]
    sent, asked, _ = drive([act(REPLY, steps, look=True), ("finish", {"text": "C'est envoyé à Sarah."})], streamed)
    assert len(asked) == 2 and said(sent) == ["C'est envoyé à Sarah."]
    sent, asked, _ = drive([act(REPLY, steps, say="C'est envoyé."), ("finish", {"text": "J'envoie."}), act([], [p(3, SEND)], say="C'est envoyé.")],
                           streamed, fails={"a1.2": {"ok": False}})   # it did not leave
    assert len(asked) == 3 and said(sent) == ["C'est envoyé."]


@both
def test_what_the_steps_do_not_number_is_never_said_undone(streamed):
    sent, asked, _ = drive([act(PLAN, [OPEN, CLICK, KEYS]), ("finish", {"text": "C'est noté."})], streamed)
    assert len(asked) == 2 and said(sent) == ["C'est noté."]
    sent, others, _ = drive([act([*REPLY, "Archiver le message"], [p(1, OPEN), p(2, CLICK), p(3, SEND)], say="C'est envoyé.")], streamed)
    sent, words, _ = drive([act(PLAN, [p(1, OPEN)], look=True), ("finish", {"text": "J'ouvre le billet."})], streamed)
    for told in (asked[1], others[1], words[2]):
        assert "not done" not in heard(told) and "not finished" not in heard(told) and "never send or write again" in heard(told)
    assert "« Archiver le message »" in heard(others[1])


@both
def test_two_promises_in_a_row_are_not_enough(streamed):
    sent, asked, _ = drive([act(PLAN, [p(1, OPEN)], say="Mail est ouvert."), ("finish", {"text": "J'ouvre le billet."}),
                            act([], [p(2, CLICK), p(3, KEYS)])], streamed)
    assert len(asked) == 3 and said(sent) == ["C'est noté."]


@both
def test_what_the_model_says_of_a_refusal_is_said_at_once(streamed):
    whole, no = act(PLAN, [p(1, OPEN), p(2, CLICK), p(3, KEYS)]), ("finish", {"text": "C'est protégé : à toi de le faire."})
    for why in ("refused", "blocked", "cancelled"):
        sent, asked, _ = drive([whole, no], streamed, fails={"a1.0": {"ok": False, why: True, "error": "off limits"}})
        assert len(asked) == 2 and said(sent) == [no[1]["text"]]
    hand = {"ok": False, "cancelled": True, "error": "Not run: the user took over the mouse or keyboard."}   # not a no
    sent, asked, _ = drive([whole, ("finish", {"text": "Je reprends."}), act([], [p(1, OPEN), p(2, CLICK), p(3, KEYS)])], streamed, fails={"a1.0": hand})
    assert len(asked) == 3 and said(sent) == ["C'est noté."]


def test_the_rules_say_that_the_sentence_ends_the_request():
    rule = next(line for line in brain.BRAIN_RULES.replace("\\\n", "").splitlines() if "call `act` ONCE" in line)
    assert "ends the request" in rule and "remains" in rule


def corrected(*when):
    """The user corrects the request when the first message of one of these types leaves."""
    left = [True]

    def on(b, message):
        if message["type"] in when and left:
            left.clear()
            b.more["t1"] = "non, ouvre juste Mail"
    return on


@both
@pytest.mark.parametrize("when", [("actions", "actions_end"), ("plan",)])
def test_a_corrected_request_that_needs_no_plan_drops_it(streamed, when):
    sent, asked, _ = drive([act(PLAN, [p(1, OPEN)], look=True), act([], [OPEN], say="Mail est ouvert.")], streamed, corrected(*when))
    assert replay(sent)["end"] == "" and said(sent) == ["Mail est ouvert."] and len(asked) == 2
    assert "part" not in actions(sent)[-1]
    sent, _, _ = drive([act(PLAN, [p(1, OPEN)], look=True), ("open_app", {"name": "Mail"}), ("finish", {"text": "Mail est ouvert."})],
                       streamed, corrected(*when))   # called alone, it serves no stage either
    assert replay(sent)["end"] == "" and "part" not in actions(sent)[-1]
    sent, _, _ = drive([act(PLAN, [p(1, OPEN)], look=True), ("finish", {"text": "D'accord, j'arrête là."})], streamed, corrected(*when))
    assert replay(sent)["end"] == "" and said(sent) == ["D'accord, j'arrête là."]


@both
def test_a_corrected_request_that_still_needs_its_plan_keeps_its_ticks(streamed):
    longer = [*PLAN, "Fermer Mail"]
    sent, asked, _ = drive([act(PLAN, [p(1, OPEN)], look=True), act(longer, [p(2, CLICK), p(3, KEYS), p(4, KEYS)])], streamed,
                           corrected("actions", "actions_end"))
    assert replay(sent)["end"] == "done done done done" and "réécris-le en entier" in heard(asked[1][-1])
    assert not [m for m in sent if m["type"] == "plan" and not m["items"]]


def test_a_reply_that_breaks_after_its_plan_leaves_no_plan_behind():
    sent = []

    def stream(messages, tools, *_):
        raw = json.dumps({"plan": PLAN, "steps": [p(1, OPEN)]})
        call = NS(id="a1", function=NS(name="act", arguments=raw[:raw.index("[{") + 1]))
        yield ("partial", call)
        raise ConnectionError("cut")

    def complete(messages, tools, *_):
        name, args = act([], [OPEN], say="Mail est ouvert.")
        return NS(content="", tool_calls=[NS(id="a2", function=NS(name=name, arguments=json.dumps(args)))])
    brain.Brain(complete, stream=stream).run({"id": "t1", "text": "Ouvre Mail"}, sent.append,
                                             lambda _id: {"results": [{"call_id": "a2.0", "result": {"ok": True}}], "elements": ""})
    assert [m["type"] for m in sent if m["type"] == "plan"] and replay(sent)["end"] == ""


def test_a_plan_written_after_its_steps_is_not_shown_unticked():
    late = "act", {"steps": [p(1, OPEN), p(2, CLICK), p(3, KEYS)], "say": "C'est noté.", "plan": PLAN}
    assert replay(drive([late], True)[0])["end"] == ""
    late = "act", {"steps": [p(1, OPEN)], "say": "Mail est ouvert.", "plan": PLAN}   # nor is its promise believed
    sent, asked, _ = drive([late, act([], [p(2, CLICK), p(3, KEYS)])], True)
    assert replay(sent)["end"] == "" and said(sent) == ["C'est noté."]


@both
def test_long_words_end_on_a_word(streamed):
    why = "Trois billets correspondent au même voyage, je prends celui dont la date est la plus récente."
    long = "Rechercher le justificatif du voyage à Strasbourg dans la boîte"
    sent, _, _ = drive([act([long, *PLAN[1:]], [p(1, OPEN), p(2, CLICK), p(3, KEYS)], why=why)], streamed)
    told = next(m for m in sent if m["type"] == "plan")
    assert told["why"].endswith("la plus…") and told["items"][0].endswith("dans la…")
    assert "90 characters" in brain.ACT["function"]["parameters"]["properties"]["why"]["description"]
