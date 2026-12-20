"""The brain runs Hermes tools itself (no trip to the Mac) and still hands screen actions to the app."""
import json
from types import SimpleNamespace as NS

from talaria.brain import Brain

WEB = {"type": "function", "function": {"name": "web_search", "description": "search", "parameters": {"type": "object"}}}


def call(i, name, args):
    return NS(id=f"c{i}", function=NS(name=name, arguments=json.dumps(args)))


def model(*replies):
    seen = []
    it = iter(replies)

    def complete(messages, tools):
        seen.append(messages)
        return next(it)
    complete.seen = seen
    return complete


def go(brain, results=None):
    sent = []
    brain.run({"id": "t1", "text": "Météo à Paris demain ?"}, sent.append,
              lambda i: {"results": results or [], "elements": ""})
    return [m for m in sent if m["type"] != "timing"]  # the model's timings are for the trace


def test_a_hermes_tool_runs_here_and_the_mac_is_not_asked():
    ran = []
    complete = model(NS(content="", tool_calls=[call(1, "web_search", {"query": "météo Paris"})]),
                     NS(content="Il pleuvra.", tool_calls=[]))
    brain = Brain(complete, stream=None, hermes_tools=[WEB], run_tool=lambda n, a: ran.append((n, a)) or {"r": "pluie"},
                  memory="Otsoa tutoie.")
    sent = go(brain)
    assert ran == [("web_search", {"query": "météo Paris"})]
    assert [m["type"] for m in sent] == ["tool", "done"] and sent[-1]["text"] == "Il pleuvra."
    assert sent[0]["name"] == "web_search" and sent[0]["about"] == "météo Paris"
    tool_msg = complete.seen[1][-1]
    assert tool_msg["role"] == "tool" and "pluie" in tool_msg["content"]
    assert "Otsoa tutoie." in complete.seen[0][0]["content"]


def test_screen_actions_still_go_to_the_mac_and_hermes_ones_do_not():
    complete = model(NS(content="", tool_calls=[call(1, "web_search", {"query": "x"}), call(2, "open_app", {"name": "Notes"})]),
                     NS(content="Fait.", tool_calls=[]))
    brain = Brain(complete, stream=None, hermes_tools=[WEB], run_tool=lambda n, a: "ok")
    sent = go(brain, [{"call_id": "c2", "result": {"ok": True}}])
    actions = [m for m in sent if m["type"] == "actions"]
    assert len(actions) == 1 and [c["name"] for c in actions[0]["calls"]] == ["open_app"]


def test_a_failing_tool_is_a_result_not_the_end():
    def boom(n, a):
        raise RuntimeError("offline")
    complete = model(NS(content="", tool_calls=[call(1, "web_search", {})]), NS(content="Je n'ai pas pu chercher.", tool_calls=[]))
    sent = go(Brain(complete, stream=None, hermes_tools=[WEB], run_tool=boom))
    assert sent[-1]["text"] == "Je n'ai pas pu chercher." and "offline" in complete.seen[1][-1]["content"]


def test_without_hermes_the_brain_offers_screen_tools_only():
    brain = Brain(model(), stream=None, hermes_tools=[WEB], run_tool=None)
    assert "web_search" not in [t["function"]["name"] for t in brain.tools]


def test_ask_agent_returns_at_once_and_announces_the_answer():
    import threading
    from talaria.brain import agent_runner
    sent, gate = [], threading.Event()

    def run(argv):
        assert argv[:3] == ["hermes", "chat", "-q"] and "--source" not in argv
        gate.wait(2)
        return NS(returncode=0, stdout="Rapport prêt dans Documents.\n\nsession_id: local-1\n", stderr="")
    start = agent_runner(sent.append, run=run)
    assert start("Prépare le rapport")["started"] and sent == []
    gate.set()
    for _ in range(100):
        if sent: break
        threading.Event().wait(0.02)
    assert sent == [{"type": "announce", "text": "Rapport prêt dans Documents.", "task": "Prépare le rapport"}]


def test_ask_agent_failure_is_announced_too():
    import threading
    from talaria.brain import agent_runner
    sent = []
    agent_runner(sent.append, run=lambda argv: NS(returncode=1, stdout="", stderr="boom"))("x")
    for _ in range(100):
        if sent: break
        threading.Event().wait(0.02)
    assert sent[0]["failed"] and "boom" in sent[0]["text"]


def test_agent_takes_one_task_at_a_time():
    import threading as th
    gate = th.Event()
    sent = []

    def run(argv):
        gate.wait(2)
        class Done: returncode = 0; stdout = "fait"; stderr = ""
        return Done()

    from talaria import brain as b
    start = b.agent_runner(sent.append, run=run)
    assert start("compte les compétences")["ok"]
    again = start("compte les compétences")
    assert again["ok"] is False and again["error"] == "already_running"
    gate.set()
    for _ in range(100):
        if sent: break
        th.Event().wait(0.02)
    assert sent and sent[0]["text"] == "fait"
    th.Event().wait(0.05)
    assert start("autre chose")["ok"]
    gate.set()


def test_finish_says_the_sentence_once_every_action_succeeded():
    complete = model(NS(content="", tool_calls=[call(1, "open_app", {"name": "Notes"}), call(2, "finish", {"text": "Notes est ouvert."})]))
    sent = []
    asked = []
    Brain(complete, stream=None).run({"id": "t1", "text": "Ouvre Notes"}, sent.append,
                                     lambda i: asked.append(i) or {"results": [{"call_id": "c1", "result": {"ok": True}}]})
    kinds = [m["type"] for m in sent if m["type"] != "timing"]
    assert kinds == ["actions", "done"] and sent[-1]["text"] == "Notes est ouvert."
    actions = next(m for m in sent if m["type"] == "actions")
    assert actions["quick"] is True and [c["name"] for c in actions["calls"]] == ["open_app"]   # finish stays here
    assert len(complete.seen) == 1   # no second trip to the model


def test_finish_after_a_failure_looks_again():
    complete = model(NS(content="", tool_calls=[call(1, "click", {"label": "Wi-Fi"}), call(2, "finish", {"text": "Voilà."})]),
                     NS(content="Je ne trouve pas le Wi-Fi.", tool_calls=[]))
    sent = []
    Brain(complete, stream=None).run({"id": "t1", "text": "Wi-Fi"}, sent.append,
                                     lambda i: {"results": [{"call_id": "c1", "result": {"ok": False, "error": "introuvable"}}], "elements": ""})
    assert sent[-1]["text"] == "Je ne trouve pas le Wi-Fi." and len(complete.seen) == 2
    told = [m for m in complete.seen[1] if m.get("role") == "tool" and m.get("tool_call_id") == "c2"]
    assert told and '"said": false' in told[0]["content"]


def test_typed_text_is_checked_on_screen_before_saying_it_is_done():
    complete = model(NS(content="", tool_calls=[call(1, "click", {"label": "Titre"}), call(2, "type_text", {"text": "Talaria"}),
                                                call(3, "finish", {"text": "Le titre est Talaria."})]),
                     NS(content="Le titre est maintenant Talaria.", tool_calls=[]))
    sent = []
    Brain(complete, stream=None).run({"id": "t1", "text": "Titre Talaria"}, sent.append,
                                     lambda i: {"results": [{"call_id": "c1", "result": {"ok": True}},
                                                            {"call_id": "c2", "result": {"ok": True}}], "elements": ""})
    actions = next(m for m in sent if m["type"] == "actions")
    assert "quick" not in actions                      # the app takes its screenshot
    assert len(complete.seen) == 2                     # and the model looks before saying it
    told = [m for m in complete.seen[1] if m.get("role") == "tool" and m.get("tool_call_id") == "c3"]
    assert told and "text was typed" in told[0]["content"]
    assert sent[-1]["text"] == "Le titre est maintenant Talaria."


def test_finish_alone_is_the_answer():
    complete = model(NS(content="", tool_calls=[call(1, "finish", {"text": "Salut !"})]))
    sent = []
    Brain(complete, stream=None).run({"id": "t1", "text": "Salut"}, sent.append, lambda i: None)
    assert [m["type"] for m in sent if m["type"] != "timing"] == ["done"] and sent[-1]["text"] == "Salut !"


def test_a_cut_stream_is_a_withdrawal_not_a_broken_provider():
    def stream(messages, tools):
        brain.cancelled.add("t1")
        raise ConnectionError("closed")   # what closing the HTTP stream looks like from inside
        yield  # pragma: no cover
    brain = Brain(model(), stream=stream)
    sent = []
    brain.run({"id": "t1", "text": "Ouvre Notes"}, sent.append, lambda i: None)
    assert brain.stream is stream   # still streaming for the next request
    assert not [m for m in sent if m["type"] in ("error", "done")]


def test_abort_closes_the_reply_under_way():
    closed = []
    stream = lambda m, t: iter(())  # noqa: E731
    stream.abort = lambda: closed.append(True)
    Brain(model(), stream=stream).abort()
    assert closed == [True]


def test_the_agents_notes_are_cut_short(tmp_path, monkeypatch):
    import sys
    import types
    from talaria import brain as b
    (tmp_path / "memories").mkdir()
    (tmp_path / "memories" / "USER.md").write_text("Otsoa tutoie.")
    (tmp_path / "memories" / "MEMORY.md").write_text("\n".join(f"note {i} " + "x" * 80 for i in range(200)))
    monkeypatch.setitem(sys.modules, "hermes_constants", types.SimpleNamespace(get_hermes_home=lambda: tmp_path))
    text = b.profile_memory()
    assert text.startswith("Otsoa tutoie.") and len(text) < b.USER_CHARS + b.MEMORY_CHARS and text.endswith("…")


def _act(i, steps, say=None):
    return call(i, "act", {"steps": steps, **({"say": say} if say else {})})


def test_act_runs_a_whole_plan_from_one_call_and_says_its_sentence():
    complete = model(NS(content="", tool_calls=[_act(1, [{"tool": "open_app", "args": {"name": "Notes"}},
                                                         {"tool": "click", "args": {"label": "Nouvelle note"}},
                                                         {"tool": "ask_agent", "args": {"task": "x"}}],   # not a screen tool: dropped
                                                     "C'est noté.")]))
    sent = []
    Brain(complete, stream=None).run({"id": "t1", "text": "Note"}, sent.append, lambda i: {"results": [
        {"call_id": "c1.0", "result": {"ok": True}}, {"call_id": "c1.1", "result": {"ok": True}}]})
    actions = next(m for m in sent if m["type"] == "actions")
    assert [c["name"] for c in actions["calls"]] == ["open_app", "click"] and actions["quick"] is True
    assert all("_origin" not in c for c in actions["calls"])
    assert sent[-1] == {"type": "done", "id": "t1", "text": "C'est noté."} and len(complete.seen) == 1


def test_a_failed_step_of_act_shows_the_screen_with_every_result():
    complete = model(NS(content="", tool_calls=[_act(1, [{"tool": "open_app", "args": {"name": "Notes"}},
                                                         {"tool": "click", "args": {"label": "Nouvelle note"}}], "Fait.")]),
                     NS(content="Je ne trouve pas le bouton Nouvelle note.", tool_calls=[]))
    sent = []
    Brain(complete, stream=None).run({"id": "t1", "text": "Note"}, sent.append, lambda i: {"results": [
        {"call_id": "c1.0", "result": {"ok": True}}, {"call_id": "c1.1", "result": {"ok": False, "error": "introuvable"}}],
        "elements": "[Contrôles de la fenêtre au premier plan]"})
    assert sent[-1]["text"] == "Je ne trouve pas le bouton Nouvelle note."
    second = complete.seen[1]
    assistant = next(m for m in second if m.get("role") == "assistant")
    assert [c["function"]["name"] for c in assistant["tool_calls"]] == ["act"]   # what the model called, once
    tool = [m for m in second if m.get("role") == "tool"]
    assert len(tool) == 1 and tool[0]["tool_call_id"] == "c1"
    body = json.loads(tool[0]["content"])
    assert [s["tool"] for s in body["steps"]] == ["open_app", "click"] and body["say"]["said"] is False


def test_act_without_steps_is_just_the_answer():
    complete = model(NS(content="", tool_calls=[_act(1, [], "Salut !")]))
    sent = []
    Brain(complete, stream=None).run({"id": "t1", "text": "Salut"}, sent.append, lambda i: None)
    assert [m["type"] for m in sent if m["type"] != "timing"] == ["done"] and sent[-1]["text"] == "Salut !"


def test_blender_code_stays_inside_blender():
    from talaria import blender
    assert blender.refusal("import bpy, math\nbpy.ops.mesh.primitive_uv_sphere_add()") == ""
    for bad in ("import os", "from subprocess import run", "open('/etc/passwd')", "__import__('os')",
                "bpy.ops.wm.save_as_mainfile(filepath='x')", "().__class__.__bases__"):
        assert blender.refusal(bad), bad



def test_a_blender_call_that_runs_ends_the_request_without_a_second_model_trip():
    blender = {"type": "function", "function": {"name": "blender", "parameters": {}}}
    complete = model(NS(content="", tool_calls=[call(1, "blender", {"code": "clear()", "say": "La scène est prête."})]))
    brain = Brain(complete, stream=None, hermes_tools=[blender], run_tool=lambda n, a: {"ok": True, "output": ""})
    sent = go(brain)
    assert len(complete.seen) == 1 and sent[-1]["type"] == "done" and sent[-1]["text"] == "La scène est prête."
    failing = model(NS(content="", tool_calls=[call(1, "blender", {"code": "x", "say": "Prête."})]),
                    NS(content="Je corrige.", tool_calls=[]))
    brain = Brain(failing, stream=None, hermes_tools=[blender], run_tool=lambda n, a: {"ok": False, "error": "boom"})
    sent = go(brain)
    assert len(failing.seen) == 2 and sent[-1]["text"] == "Je corrige."   # an error goes back to the model
