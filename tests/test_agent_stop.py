"""« Stop » ends the Hermes agent Talaria sent on a task: that child only, and it is said once it is over."""
import io
import json
import os
import sys
import time
from types import SimpleNamespace as NS

import pytest

from talaria import brain, companion_setup
from talaria.brain import agent_runner

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="a script stands in for hermes")
GRANTS = ("HERMES_YOLO_MODE", "HERMES_ACCEPT_HOOKS", "HERMES_SESSION_SOURCE", "HERMES_SESSION_SOURCE_EXPLICIT",
          "HERMES_SINGLE_QUERY_SESSION", "HERMES_CRON_SESSION")


@pytest.fixture(autouse=True)
def french(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")


@pytest.fixture
def agent(tmp_path):
    """A stand-in `hermes`: writes its pid, then runs the given lines."""
    def make(body):
        script = tmp_path / "hermes"
        script.write_text(f"#!{sys.executable}\nimport os, signal, subprocess, sys, time\nfrom pathlib import Path\n"
                          f"here = Path({str(tmp_path)!r})\n{body}\n")
        script.chmod(0o755)
        return str(script)
    make.folder = tmp_path
    return make


def until(check, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


def has_started(agent):
    """The child runs, and has said its number: the file is there before what it holds."""
    path = agent.folder / "pid"
    return path.exists() and path.read_text() != ""


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


READY = "(here / 'pid').write_text(str(os.getpid()))\n"


def test_the_answer_of_the_agent_still_comes_back(agent):
    sent = []
    agent_runner(sent.append, hermes=agent("print('Rapport prêt.'); print('session_id: x'); print(sys.argv[1:], file=sys.stderr)"))("Prépare")
    assert until(lambda: sent) and sent == [{"type": "announce", "text": "Rapport prêt.", "task": "Prépare"}]


def test_a_stop_ends_the_child_says_so_and_takes_another_task(agent):
    sent = []
    start = agent_runner(sent.append, hermes=agent(READY + "time.sleep(60)"))
    assert start("compte les fichiers")["ok"] and until(lambda: has_started(agent))
    pid = int((agent.folder / "pid").read_text())
    begun = time.monotonic()
    start.stop()
    assert time.monotonic() - begun < 0.5, "it does not wait: the capsule goes on"
    assert until(lambda: sent, 2) and not alive(pid)
    assert sent == [{"type": "announce", "failed": True, "task": "compte les fichiers", "text": "J'ai arrêté ton agent."}]
    assert until(lambda: start("autre chose")["ok"], 1)
    start.stop()
    assert until(lambda: len(sent) == 2)


def test_a_child_that_does_not_listen_is_ended_a_little_later(agent):
    sent = []
    start = agent_runner(sent.append, hermes=agent("signal.signal(signal.SIGTERM, signal.SIG_IGN)\n" + READY + "time.sleep(60)"), grace=0.4)
    start("x")
    assert until(lambda: has_started(agent))
    start.stop()
    assert until(lambda: sent, 3) and sent[0]["text"] == "J'ai arrêté ton agent."


def test_what_the_agent_left_running_is_not_touched_nor_waited_for(agent):
    """A background process holds the agent's output open: the answer and the stop do not wait for it."""
    body = "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(8)'])\n(here / 'left').write_text(str(p.pid))\n"
    for end, said in (("print('Lancé.')", "Lancé."), ("time.sleep(60)", "J'ai arrêté ton agent.")):
        sent = []
        start = agent_runner(sent.append, hermes=agent(body + READY + end))
        (agent.folder / "pid").unlink(missing_ok=True)
        start("x")
        assert until(lambda: has_started(agent))
        if "sleep" in end:
            start.stop()
        assert until(lambda: sent, 2) and sent[0]["text"] == said
        left = int((agent.folder / "left").read_text())
        assert alive(left)
        os.kill(left, 9)   # started by this test


def test_a_stop_before_the_child_exists_starts_nothing(agent, monkeypatch):
    import threading
    sent, held = [], []
    monkeypatch.setattr(brain.threading, "Thread", lambda target, args, daemon: NS(start=lambda: held.append(lambda: target(*args))))
    start = agent_runner(sent.append, hermes=agent(READY))
    start("x")
    start.stop()
    held[0]()
    assert not (agent.folder / "pid").exists() and sent[0]["text"] == "J'ai arrêté ton agent."
    assert threading.active_count() >= 1


def test_a_stop_with_no_agent_does_nothing_and_the_next_task_runs(agent):
    sent = []
    start = agent_runner(sent.append, hermes=agent("print('fait')"))
    start.stop()
    time.sleep(0.05)
    assert not sent and start("x")["ok"] and until(lambda: sent) and sent[0]["text"] == "fait"


def test_the_agent_never_inherits_a_yes_to_everything(agent, monkeypatch):
    for name in GRANTS:
        monkeypatch.setenv(name, "1")
    monkeypatch.setenv("HERMES_HOME", "/tmp/chez-moi")
    sent = []
    agent_runner(sent.append, hermes=agent("print(sorted(k for k in os.environ if k.startswith('HERMES_')))"))("x")
    assert until(lambda: sent) and sent[0]["text"] == "['HERMES_HOME']"


def test_the_companion_is_started_without_what_the_conversation_had_been_granted(monkeypatch):
    for name in GRANTS:
        monkeypatch.setenv(name, "1")
    monkeypatch.setenv("HERMES_HOME", "/tmp/chez-moi")
    monkeypatch.setattr(companion_setup, "installed", lambda platform: True)
    got = []
    assert companion_setup.launch("linux", popen=lambda argv, **kw: got.append(kw))
    assert not set(GRANTS) & set(got[0]["env"]) and got[0]["env"]["HERMES_HOME"] == "/tmp/chez-moi" and "PATH" in got[0]["env"]


@pytest.mark.parametrize("drive", [True, False])
def test_the_app_s_stop_reaches_the_agent_and_a_cancel_does_not(monkeypatch, drive):
    stopped = []

    def runner(send):
        start = lambda task: {"ok": True}  # noqa: E731
        start.stop = lambda: stopped.append(1)
        return start
    monkeypatch.setattr(brain, "agent_runner", runner)

    def serve(*lines):
        brain.serve(lambda key, default: default, stdin=io.StringIO("".join(json.dumps(m) + "\n" for m in lines)), stdout=io.StringIO(),
                    complete=lambda *a: NS(content="", tool_calls=[]), dispatch=lambda name, args: "{}", drive=drive,
                    driver=NS(hold=lambda: None) if drive else None)
    serve({"type": "cancel", "id": "a"}, {"type": "quit"})
    assert not stopped
    serve({"type": "stop_agent"}, {"type": "quit"})
    assert stopped == [1]


class Pipe:
    """The app's lines, written while `serve` runs."""

    def __init__(self):
        import queue
        self.lines = queue.Queue()

    def say(self, *messages):
        for message in messages:
            self.lines.put(json.dumps(message) + "\n")

    def __iter__(self):
        while (line := self.lines.get()) is not None:
            yield line


def calls(*named):
    return NS(content="", tool_calls=[NS(id=f"c{i}", function=NS(name=name, arguments=json.dumps(args))) for i, (name, args) in enumerate(named)])


def served(monkeypatch, runner, complete, dispatch=lambda name, args: "{}"):
    """The real `serve`, one request given: (its input, what it sent)."""
    import threading
    monkeypatch.setattr(brain, "agent_runner", runner)
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [{"type": "function", "function": {
        "name": "web_search", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}}])
    app, out = Pipe(), io.StringIO()
    threading.Thread(target=brain.serve, args=(lambda key, default: default,), daemon=True,
                     kwargs={"stdin": app, "stdout": out, "complete": complete, "dispatch": dispatch}).start()
    app.say({"type": "task", "id": "a", "text": "cherche puis demande à mon agent", "image": "AAAA", "marks": True},
            {"type": "results", "id": "a", "results": [{"call_id": f"c{i}", "result": {"ok": True}} for i in range(2)]})   # shown, and they said yes
    return app, lambda: [json.loads(line) for line in out.getvalue().splitlines()]


STOP = ({"type": "cancel", "id": "a"}, {"type": "stop_agent"})


@pytest.mark.parametrize("during", ["search", "thinking"])
def test_an_agent_never_starts_after_a_stop(monkeypatch, agent, during):
    """Two tools in one answer, stopped during the first; or an answer that comes in one piece, stopped before it."""
    import threading
    busy, go = threading.Event(), threading.Event()

    def held(value):
        busy.set()
        go.wait(5)
        return value
    ask = ("ask_agent", {"task": "Prépare"})
    complete = (lambda *a: calls(("web_search", {"query": "x"}), ask)) if during == "search" else (lambda *a: held(calls(ask)))
    app, sent = served(monkeypatch, lambda send: agent_runner(send, hermes=agent(READY + "time.sleep(20)")), complete,
                       lambda name, args: held("{}"))
    assert busy.wait(5)
    app.say(*STOP)
    time.sleep(0.2)
    go.set()
    started = until(lambda: (agent.folder / "pid").exists(), 1.5)
    if started:
        os.kill(int((agent.folder / "pid").read_text()), 9)
    app.say({"type": "quit"})
    assert not started and not [m for m in sent() if m.get("name") == "ask_agent"]


def test_an_agent_that_starts_at_the_very_moment_of_the_stop_is_stopped(monkeypatch):
    stopped, app = [], []

    def runner(send):
        def start(task):
            app[0].say(*STOP)   # `stop_agent` finds nothing at work yet
            assert until(lambda: stopped)
            return {"ok": True}
        start.stop = lambda: stopped.append(1)
        return start

    def complete(*a):
        assert until(lambda: app)
        return calls(("ask_agent", {"task": "Prépare"}))
    pipe, sent = served(monkeypatch, runner, complete)
    app.append(pipe)
    assert until(lambda: len(stopped) == 2)
    pipe.say({"type": "quit"})
    assert not [m for m in sent() if m["type"] == "tool"]


def test_an_agent_refused_is_not_shown_at_work(monkeypatch):
    answers = [calls(("ask_agent", {"task": ""})), NS(content="Quoi donc ?", tool_calls=[])]
    pipe, sent = served(monkeypatch, lambda send: agent_runner(send, hermes="/nowhere"), lambda *a: answers.pop(0) if len(answers) > 1 else answers[0])
    assert until(lambda: [m for m in sent() if m["type"] == "done"])
    pipe.say({"type": "quit"})
    assert not [m for m in sent() if m["type"] == "tool"]
