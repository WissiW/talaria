"""A plan's first steps start while the model is still writing the rest; nothing is sent twice; the transcript holds."""
import json
from types import SimpleNamespace as NS

from talaria import brain as b
from talaria.brain import Brain

PLAN = {"steps": [{"tool": "open_app", "args": {"name": "Notes"}},
                  {"tool": "click", "args": {"label": "Nouvelle note {x}"}},
                  {"tool": "type_text", "args": {"text": 'acheter du "pain" ]'}}],
        "say": "C'est noté."}


def chunks(arguments, size=7):
    """The act call as a provider streams it: its arguments in small pieces."""
    yield NS(choices=[NS(delta=NS(content=None, tool_calls=[NS(index=0, id="a1", function=NS(name="act", arguments=""))]))])
    for i in range(0, len(arguments), size):
        yield NS(choices=[NS(delta=NS(content=None, tool_calls=[NS(index=0, id=None, function=NS(name=None, arguments=arguments[i:i + size]))]))])


def test_finished_steps_are_read_from_half_written_json():
    raw = json.dumps(PLAN, ensure_ascii=False)
    cut = raw.index('{"tool": "type_text"') + 10
    steps = b._finished_steps(raw[:cut])
    assert [s["tool"] for s in steps] == ["open_app", "click"] and steps[1]["args"]["label"] == "Nouvelle note {x}"
    assert b._finished_steps(raw) == PLAN["steps"]
    assert b._finished_steps('{"say": "steps: [{", "steps": [{"tool": "wait", "args": {}}') == [{"tool": "wait", "args": {}}]


def test_the_first_step_goes_out_before_the_plan_is_written():
    raw = json.dumps(PLAN, ensure_ascii=False)
    sent, events = [], []
    feed = list(b._stream_calls(chunks(raw)))
    progress = {"n": 0}

    calls = []

    def stream(messages, tools):
        calls.append(1)
        if len(calls) > 1:  # after the plan: the model says it is done
            yield ("call", NS(id="f", function=NS(name="finish", arguments='{"text": "Fait."}')))
            return
        for item in feed:
            progress["n"] += 1
            yield item
    brain = Brain(lambda m, t: None, stream=stream)

    def send(message):
        if message["type"] == "action":
            events.append((message["call"]["name"], progress["n"], len(feed)))
        sent.append(message)
    brain.run({"id": "t1", "text": "Note acheter du pain"}, send,
              lambda i: {"results": [{"call_id": f"a1.{k}", "result": {"ok": True}} for k in range(3)]})
    assert [e[0] for e in events] == ["open_app", "click", "type_text"]        # each once, in order
    assert events[0][1] < len(feed) / 2                                          # open_app left early
    assert not [m for m in sent if m["type"] == "error"]


def test_the_transcript_names_the_whole_act_once():
    raw = json.dumps({**PLAN, "say": ""}, ensure_ascii=False)
    feed = list(b._stream_calls(chunks(raw)))
    seen = []

    def stream(messages, tools):
        seen.append(messages)
        if len(seen) == 1:
            yield from feed
        else:
            yield ("call", NS(id="f", function=NS(name="finish", arguments='{"text": "Fait."}')))
    brain = Brain(lambda m, t: None, stream=stream)
    brain.run({"id": "t1", "text": "x"}, lambda m: None,
              lambda i: {"results": [{"call_id": f"a1.{k}", "result": {"ok": True}} for k in range(3)], "elements": ""})
    assistant = [m for m in seen[1] if m.get("role") == "assistant"][-1]
    assert [c["id"] for c in assistant["tool_calls"]] == ["a1"]
    assert json.loads(assistant["tool_calls"][0]["function"]["arguments"])["steps"] == PLAN["steps"]
    tools = [m for m in seen[1] if m.get("role") == "tool"]
    assert [m["tool_call_id"] for m in tools] == ["a1"]


def test_the_controls_of_the_named_app_open_behind_reach_the_model():
    seen = []

    def complete(messages, tools):
        seen.append(messages)
        return NS(content="", tool_calls=[NS(id="f", function=NS(name="finish", arguments='{"text": "Fait."}'))])
    Brain(complete, stream=None).run({"id": "t1", "text": "Ouvre Calendrier", "background": "[Calendrier est déjà ouvert "
                                      "derrière : «semaine prochaine»]"}, lambda m: None, lambda i: None)
    first = seen[0][-1]["content"]
    assert any("«semaine prochaine»" in p.get("text", "") for p in first)


def test_the_same_failing_gesture_twice_hands_back_at_once():
    calls = []

    def complete(messages, tools):
        calls.append(1)
        return NS(content="", tool_calls=[NS(id=f"c{len(calls)}", function=NS(
            name="click", arguments='{"element": 21, "label": "semaine prochaine"}'))])
    sent = []

    def receive(task_id):
        last = [m for m in sent if m.get("type") == "actions"][-1]
        return {"results": [{"call_id": c["call_id"], "result": {"ok": False, "error": "Not run: already clicked"}}
                            for c in last["calls"]]}
    Brain(complete, stream=None).run({"id": "t1", "text": "Semaine prochaine"}, sent.append, receive)
    assert len(calls) == 2
    done = [m for m in sent if m.get("type") == "done"][-1]
    assert "semaine prochaine" in done["text"]


def test_an_empty_answer_is_never_reported_as_done(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    seen = []

    def complete(messages, tools):
        seen.append(messages)
        return NS(content="", tool_calls=[])
    sent = []
    Brain(complete, stream=None).run({"id": "t1", "text": "Va dans Réglages"}, sent.append, lambda i: None)
    assert len(seen) == 2
    done = [m for m in sent if m.get("type") == "done"][-1]
    assert done["text"] != "C'est fait." and "rien" in done["text"]
    roles = [m["role"] for m in seen[1]]
    assert all(not (a == b == "user") for a, b in zip(roles, roles[1:]))


def _calc_plan(value):
    def complete(messages, tools):
        complete.n += 1
        if complete.n > 1:
            return NS(content="", tool_calls=[NS(id="f", function=NS(name="finish", arguments='{"text": "Regardé."}'))])
        return NS(content="", tool_calls=[NS(id="a", function=NS(name="act", arguments=json.dumps({
            "steps": [{"tool": "open_app", "args": {"name": "Calculatrice"}},
                      {"tool": "type_text", "args": {"text": "12*8="}},
                      {"tool": "read", "args": {}}],
            "say": "12 fois 8 font {read}."})))])
    complete.n = 0
    sent = []

    def receive(task_id):
        last = [m for m in sent if m.get("type") == "actions"][-1]
        out = []
        for c in last["calls"]:
            r = {"ok": True}
            if c["name"] == "read":
                r = {"ok": True, "changed": ["12×8", "96"], **({"value": value} if value else {})}
            out.append({"call_id": c["call_id"], "result": r})
        return {"results": out}
    Brain(complete, stream=None).run({"id": "t1", "text": "Calcule 12 fois 8"}, sent.append, receive)
    return complete.n, sent


def test_a_read_value_fills_the_sentence_with_no_second_trip():
    trips, sent = _calc_plan("96")
    assert trips == 1
    assert [m for m in sent if m.get("type") == "done"][-1]["text"] == "12 fois 8 font 96."
    first = [m for m in sent if m.get("type") == "actions"][0]
    assert any(c["name"] == "open_app" and c["args"].get("_baseline") for c in first["calls"])
    assert first.get("quick") is True   # the app looks only when the read found nothing


def test_an_unclear_read_lets_the_model_look():
    trips, sent = _calc_plan(None)
    assert trips == 2
    assert "{read}" not in [m for m in sent if m.get("type") == "done"][-1]["text"]


def _typing(landed):
    def complete(messages, tools):
        complete.n += 1
        if complete.n > 1:
            return NS(content="", tool_calls=[NS(id="f", function=NS(name="finish", arguments='{"text": "Vu."}'))])
        return NS(content="", tool_calls=[NS(id="a", function=NS(name="act", arguments=json.dumps({
            "steps": [{"tool": "type_text", "args": {"text": "acheter du pain"}}], "say": "C'est écrit."})))])
    complete.n = 0
    sent = []

    def receive(task_id):
        last = [m for m in sent if m.get("type") == "actions"][-1]
        return {"results": [{"call_id": c["call_id"], "result": {"ok": True, **({"landed": True} if landed else {})}}
                            for c in last["calls"]]}
    Brain(complete, stream=None).run({"id": "t1", "text": "Écris acheter du pain"}, sent.append, receive)
    return complete.n


def test_typed_text_found_in_the_field_needs_no_second_look():
    assert _typing(True) == 1


def test_typed_text_not_found_back_is_looked_at():
    assert _typing(False) == 2
