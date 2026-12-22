"""The plan the capsule shows: cleaned, sent before the first action, each action tied to its step."""
import io
import json
from types import SimpleNamespace as NS

from talaria import brain
from test_plan_streaming import chunks

SCREEN = {"open_app", "click", "type_text", "read"}
STEPS = [{"part": 1, "tool": "open_app", "args": {"name": "Notes"}},
         {"tool": "click", "args": {"label": "Nouvelle note"}},
         {"part": 3, "tool": "type_text", "args": {"text": "lait"}}]
PLAN = ["Ouvrir Notes", "Trouver le prix", "Noter le résultat"]


def test_a_plan_is_cleaned_and_needs_three_steps():
    assert brain.plan_of(["  Ouvrir   Notes ", "ouvrir notes", "", 4, "Chercher", "Noter"]) == ["Ouvrir Notes", "ouvrir notes", "Chercher", "Noter"]
    assert brain.plan_of(["Ouvrir Notes", "ouvrir notes", "Écrire"]) == []
    assert brain.plan_of(["Ouvrir Notes", "Écrire"]) == []
    assert brain.plan_of("Ouvrir Notes") == [] and brain.plan_of(None) == []
    assert len(brain.plan_of([f"Étape {i}" for i in range(9)])) == 6
    assert max(map(len, brain.plan_of(["x" * 200, "y", "z"]))) == 60


def test_the_plan_is_read_before_the_steps_are_written():
    raw = json.dumps({"plan": PLAN, "why": "Le site est en anglais", "steps": STEPS, "say": "Fait."}, ensure_ascii=False)
    assert brain._written_plan(raw[:raw.index("[") + 8]) is None          # still being written
    seen = brain._written_plan(raw[:raw.index('"steps"') + 9])
    assert seen == {"plan": PLAN, "why": "Le site est en anglais"}
    tricky = json.dumps({"plan": ['Lire "steps": [', "Deux", "Trois"], "steps": []})
    assert brain._written_plan(tricky)["plan"][0] == 'Lire "steps": ['


def test_each_action_carries_its_step_and_the_arguments_do_not():
    wire = {"call_id": "a", "name": "act", "args": {"plan": PLAN, "steps": STEPS, "say": "Fait."}}
    calls = brain._expand(wire, SCREEN)
    assert [c.get("part") for c in calls] == [1, 1, 3, None]
    assert all("part" not in c["args"] for c in calls)
    inside = [{"tool": "open_app", "args": {"name": "Notes", "part": 2}}]
    assert brain._expand({**wire, "args": {"plan": PLAN, "steps": inside}}, SCREEN)[0] == {
        "call_id": "a.0", "name": "open_app", "args": {"name": "Notes"}, "part": 2, "_origin": {**wire, "args": {"plan": PLAN, "steps": inside}}}


def test_without_a_plan_nothing_changes():
    wire = {"call_id": "a", "name": "act", "args": {"steps": STEPS, "say": "Fait."}}
    assert all("part" not in c for c in brain._expand(wire, SCREEN))


def test_a_part_out_of_the_plan_is_the_one_before():
    steps = [{"part": 2, "tool": "click", "args": {}}, {"part": 9, "tool": "click", "args": {}}, {"part": "x", "tool": "click", "args": {}}]
    assert brain._parts(steps, 3) == [2, 2, 2]


def run(args, streamed):
    raw, asked, sent = json.dumps(args, ensure_ascii=False), [], []
    end = NS(id="f", function=NS(name="finish", arguments='{"text": "Fait."}'))

    def stream(messages, tools, *_):
        asked.append(1)
        yield from brain._stream_calls(chunks(raw)) if len(asked) == 1 else [("call", end)]

    def complete(messages, tools, *_):
        asked.append(1)
        return NS(content="", tool_calls=[NS(id="a1", function=NS(name="act", arguments=raw)) if len(asked) == 1 else end])
    ok = {"results": [{"call_id": f"a1.{k}", "result": {"ok": True}} for k in range(3)]}
    brain.Brain(complete, stream=stream if streamed else None).run({"id": "t1", "text": "x"}, sent.append, lambda i: ok)
    return [m for m in sent if m["type"] in ("plan", "action", "actions")]


def test_the_plan_goes_once_before_the_first_action():
    for streamed in (True, False):
        sent = run({"plan": PLAN, "why": "Le site est en anglais", "steps": STEPS, "say": "Fait."}, streamed)
        assert sent[0] == {"type": "plan", "id": "t1", "items": PLAN, "why": "Le site est en anglais"}
        assert [m["type"] for m in sent].count("plan") == 1
        calls = [m["call"] for m in sent if m["type"] == "action"] or sent[1]["calls"]
        assert [c["part"] for c in calls] == [1, 1, 3]


def test_a_short_plan_is_never_sent():
    for streamed in (True, False):
        assert not [m for m in run({"plan": PLAN[:2], "steps": STEPS, "say": "Fait."}, streamed) if m["type"] == "plan"]


def test_the_model_writes_the_plan_first():
    assert list(brain.ACT["function"]["parameters"]["properties"])[:3] == ["plan", "why", "steps"]
    # Models write what is required first: an optional plan came after its steps, too late to be read.
    assert brain.ACT["function"]["parameters"]["required"][:2] == ["plan", "steps"]
    shape = brain.instructions().split('act plan=["', 1)[1].split("\n")[0]
    assert '"part": 1' in shape and '"part": 2' in shape


def test_on_windows_and_linux_each_stage_is_told_as_it_really_runs():
    from talaria.driver import Stopped
    from test_driver import driver

    def told(*names, plan=("Ouvrir A", "Ouvrir B", "Conclure")):
        """What the app is told of each stage: it starts, then True, False, or None when it is neither done nor failed."""
        def step(name, args, cancelled):
            if name in ("scroll", "drag"):
                raise Stopped()
            if name in ("read", "open_app"):
                return {"ok": True, **({"value": "42 €", "seen": True} if args else {"found": False} if name == "read" else {"seen": False})}
            return {"ok": name != "press_keys", **({"ended": "Je n'ai rien payé."} if args.get("keys") else {})}
        steps = [{"part": i, "tool": name, "args": {"keys": "return"} if name == "press_keys" and ended else {"label": "Total", "name": "Mail"} if ended else {}} for i, (name, ended) in enumerate(names, 1)]
        reply = NS(content="", tool_calls=[NS(id="a", function=NS(name="act", arguments=json.dumps({"plan": plan, "steps": steps, "say": "Voilà."})))])
        d, out, replies = driver(), io.StringIO(), iter([reply, NS(content="Vu.", tool_calls=[])])
        d.step = step
        brain.serve(lambda key, default: default, stdin=io.StringIO(json.dumps({"type": "task", "id": "t1", "text": "Fais-le"}) + "\n"),
                    stdout=out, complete=lambda m, t: next(replies), drive=True, driver=d)
        lines = [m for m in map(json.loads, out.getvalue().splitlines()) if m["type"] in ("stage", "result") and not m.get("skipped")]
        return [(m.get("part"), m.get("state") or (None if m.get("proved") is False else m["ok"])) for m in lines]

    click, bad, no, stop = ("click", 0), ("press_keys", 0), ("press_keys", 1), ("scroll", 0)
    assert told(click, bad, click) == [(1, "start"), (1, True), (2, "start"), (2, False)]
    assert told(stop, click) == [(1, "start"), (1, None)] and told(no, click) == [(1, "start"), (1, None)]
    # Nothing to read there, an app whose window never came: neither done nor failed until something proves it.
    for name in ("read", "open_app"):
        assert told((name, 0)) == [(1, "start"), (1, None)] and told((name, 1)) == [(1, "start"), (1, True)]
    assert told(click, plan=()) == [(None, "start"), (None, True)]
