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
    return sent


def test_a_hermes_tool_runs_here_and_the_mac_is_not_asked():
    ran = []
    complete = model(NS(content="", tool_calls=[call(1, "web_search", {"query": "météo Paris"})]),
                     NS(content="Il pleuvra.", tool_calls=[]))
    brain = Brain(complete, stream=None, hermes_tools=[WEB], run_tool=lambda n, a: ran.append((n, a)) or {"r": "pluie"},
                  memory="Otsoa tutoie.")
    sent = go(brain)
    assert ran == [("web_search", {"query": "météo Paris"})]
    assert [m["type"] for m in sent] == ["done"] and sent[0]["text"] == "Il pleuvra."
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
