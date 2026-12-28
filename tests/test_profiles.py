"""One app, one profile of Hermes: the one that installed it. Another profile reads nothing of it and moves nothing, until the
person attaches the app to it."""
import ast
import asyncio
import contextvars
import json
import os
import re
import socket
import sys
import threading
import types
from pathlib import Path

import pytest

from talaria import commands, companion_setup, errand, journal, link, setup_steps
from talaria.brain import agent_runner
from tests.test_companion_update import App as Companion, electron  # noqa: F401 - the fixture
from tests.test_journal import ITEMS, Fake
from tests.test_setup_steps import Steps, page_backend

PLUGIN = Path(commands.__file__).resolve().parent


@pytest.fixture
def serve(monkeypatch, tmp_path):
    """Hermes, with its profiles `default` and `work`; what this gives says which one is served, as Hermes does (in the context)."""
    root, served = tmp_path / "hermes", contextvars.ContextVar("served")
    names = {root: "default", root / "profiles" / "work": "work"}
    served.set(root)
    module = types.ModuleType("hermes_constants")
    module.get_hermes_home = lambda: served.get(Path(os.environ["HERMES_HOME"]))
    module.hermes_home_key = lambda path=None: str(path or served.get())
    module.profile_name_for_home = lambda path: names.get(Path(path))
    monkeypatch.setitem(sys.modules, "hermes_constants", module)
    monkeypatch.setenv("TALARIA_HOME", str(tmp_path / "Talaria"))
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "of the process"))

    def serve(name):
        home = next((home for home, its in names.items() if its == name), tmp_path / name)
        names.setdefault(home, name)
        served.set(home)
        return str(home)
    return serve


def noted():
    try:
        return json.loads((link.support_dir() / "origin.json").read_text(encoding="utf-8"))
    except OSError:
        return None


class Open:
    """The app of one profile, open, behind a real link. `busy`: how many times it still answers that it is in use."""

    def __init__(self, key, busy=0):
        self.key, self.busy, self.heard = key, busy, []
        self.door = socket.create_server(("127.0.0.1", 0))
        threading.Thread(target=self.serve, daemon=True).start()

    def endpoint(self, platform=""):
        return {"kind": "tcp", "port": self.door.getsockname()[1], "token": "t"} if self.door else {}

    def serve(self):
        while self.door:
            try:
                one, _ = self.door.accept()
            except (OSError, AttributeError):
                return
            with one, one.makefile("rwb") as line:
                asked = json.loads(line.readline() or b"{}")
                self.heard.append(asked)
                line.write(json.dumps(self.answer(asked)).encode() + b"\n")

    def answer(self, asked):
        if asked["cmd"] == "quit":
            door, self.door = self.door, None
            door.close()
            return {"ok": True}
        state = {"running": True, "phase": "idle", "items": ["SECRET"]}
        if asked.get("profile") == self.key:
            return {"ok": True, "state": state}
        self.busy -= 1
        return {"ok": False, "error": "other_profile", "busy": self.busy >= 0}


# ── Every `hermes` that Talaria starts ─────────────────────────────────────
def test_what_we_start_is_of_the_profile_that_is_served(serve):
    home = serve("work")
    assert companion_setup.own_environment()["HERMES_HOME"] == home
    assert companion_setup.hermes_command(["chat"], "/bin/hermes") == ["/bin/hermes", "-p", "work", "chat"]
    serve("default")   # by its name too: Hermes would follow the one last chosen with `hermes profile use`
    assert companion_setup.hermes_command(["chat"], "/bin/hermes")[1:3] == ["-p", "default"]


@pytest.mark.parametrize("name", ["--yolo", "a b", "../x", "x\n", ""])
def test_a_name_that_is_none_of_hermess_is_never_passed(serve, name):
    home = serve(name)
    assert companion_setup.hermes_command(["chat"], "hermes") == ["hermes", "chat"]
    assert companion_setup.own_environment()["HERMES_HOME"] == home   # which says it all the same


def test_each_of_them_names_its_profile_and_gets_none_of_the_keys(serve, monkeypatch):
    started = []

    def run(argv, **how):
        started.append((list(argv), how.get("env") or os.environ))
        return types.SimpleNamespace(returncode=0, stdout="Fait.", stderr="")

    class Child:
        returncode = 0

        def __init__(self, argv, **how):
            run(argv, **how)

        def wait(self, timeout=None):
            return 0
    home = serve("work")
    monkeypatch.setenv("GEMINI_API_KEY", "fictitious")
    monkeypatch.setattr("subprocess.run", run)
    setup_steps.enable_tools("hermes")
    setup_steps.install_driver("hermes")
    page = page_backend(monkeypatch)
    page._update()
    commands.run_cli(types.SimpleNamespace(talaria_command="setup", apply=True), out=lambda s: None)
    monkeypatch.setattr("subprocess.Popen", Child)
    monkeypatch.setenv("HERMES_HOME", home)   # the brain is a program of its profile
    told = threading.Event()
    agent_runner(lambda message: told.set(), hermes="hermes")("Prépare")
    assert told.wait(5)
    assert [" ".join(argv[3:5]) for argv, _ in started] == ["tools enable", "computer-use status", "talaria app", "tools enable", "chat --source"]
    assert all(argv[1:3] == ["-p", "work"] and env.get("HERMES_HOME") == home and "GEMINI_API_KEY" not in env for argv, env in started)


def test_no_other_line_starts_hermes():
    """A list that begins with the command `hermes`: only hermes_command writes one."""
    def is_hermes(node):
        said = ast.unparse(node.value if isinstance(node, ast.Starred) else node)
        return said in ("cli", "hermes", "'hermes'", "self.hermes", "found") or "hermes()" in said or "which('hermes')" in said
    found = []
    for path in sorted(PLUGIN.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.List, ast.Tuple)) and isinstance(node.ctx, ast.Load) and len(node.elts) > 1 and is_hermes(node.elts[0]):
                found.append(f"{path.name}: {ast.unparse(node)}")
    assert [line.split(":")[0] for line in found] == ["companion_setup.py"], found


def test_no_other_line_of_the_mac_app_starts_hermes():
    """HermesBridge.hermes writes the command; the other program of BrainProcess is the stand-in of the self-tests."""
    sources = [path for path in (PLUGIN / "app" / "Sources" / "TalariaLive").glob("*.swift") if not path.stem.endswith("Test")]
    found = {path.name: len(re.findall(r"(?<!\w)Process\(\)|(?<!func )hermesPath\(\)", path.read_text(encoding="utf-8"))) for path in sources}
    assert {name: count for name, count in found.items() if count} == {"HermesBridge.swift": 3, "BrainProcess.swift": 1}


# ── Another profile ────────────────────────────────────────────────────────
def test_another_profile_reads_nothing_moves_nothing_and_opens_nothing(serve, monkeypatch):
    a = serve("default")
    link.attach()
    app = Open(a)
    page = page_backend(monkeypatch)
    for one in (link, page.link):
        monkeypatch.setattr(one, "endpoint", app.endpoint)
    assert asyncio.run(page.state())["items"] == ["SECRET"]   # its own

    serve("work")
    app.heard.clear()
    monkeypatch.setattr("subprocess.run", lambda *a, **k: pytest.fail("the app is opened"))
    page.installed, page.launch = lambda: Path("/app"), lambda: pytest.fail("the app is opened")
    assert link.ask({"cmd": "history"}) == {"ok": False, "error": "other_profile"}
    said = json.loads(errand.run_errand("Ouvre Notes", interrupted=lambda: False, wake=lambda *a: pytest.fail("the app is opened")))
    assert not said["ok"] and "default" in said["error"]
    state = asyncio.run(page.state())
    assert state["other_profile"] == "default" and state["items"] == [] and not state["running"]
    for cmd in ("start", "say", "history", "conversation", "forget", "quit", "autostart"):
        done = asyncio.run(page.command(types.SimpleNamespace(cmd=cmd, text="", which="on")))
        assert (done["ok"], done["error"], done["state"]["other_profile"]) == (False, "other_profile", "default"), cmd
    sent = []

    class Page:
        async def send_text(self, text):
            sent.append(json.loads(text))
            raise OSError("enough")
    with pytest.raises(OSError):
        asyncio.run(page._feed(Page()))
    assert sent[0]["other_profile"] == "default" and app.heard == []


def test_the_app_checks_too_and_only_says_whether_it_is_in_use(serve, monkeypatch):
    """The two that another profile may ask: its answer to `state` holds nothing else."""
    a = serve("default")
    link.attach()
    app = Open(a, busy=1)
    monkeypatch.setattr(link, "endpoint", app.endpoint)
    b = serve("work")
    assert link.ask({"cmd": "state"}) == {"ok": False, "error": "other_profile", "busy": True}
    assert link.ask({"cmd": "quit"}) == {"ok": True} and [one["profile"] for one in app.heard] == [b, b]


def test_an_app_nobody_noted_is_everyones(serve):
    serve("work")
    assert link.other() == "" and noted() is None


# ── Attached to the profile that installs ──────────────────────────────────
def test_the_companion_goes_to_the_profile_that_installs_it_once_free(serve, electron, monkeypatch, tmp_path):   # noqa: F811
    monkeypatch.setenv("TALARIA_HOME", str(tmp_path / "Talaria"))
    a, app = serve("default"), Companion(running=False)

    def install(app):
        return companion_setup.install("hermes", platform="win32", machine="amd64", run=lambda *a, **k: None, popen=app.popen, ask=app.ask, sleep=app.sleep)
    assert install(app)["ok"] and noted() == {"home": a, "key": a, "name": "default", "first": a}
    b, app = serve("work"), Companion()
    busy, ask = [True, True, False], app.ask

    def answers(request):
        assert noted()["key"] == a, "noted while the one before still runs"
        now = ask(request)
        return {"ok": False, "error": "other_profile", "busy": busy.pop(0) if busy else False} if now and request["cmd"] == "state" else now
    app.ask = answers
    assert install(app)["ok"] and busy == [] and app.opened
    assert noted() == {"home": b, "key": b, "name": "work", "first": a}


def test_the_mac_app_goes_to_the_profile_that_installs_it_even_unchanged(serve, monkeypatch, tmp_path):
    monkeypatch.setattr(commands.sys, "platform", "darwin")
    (tmp_path / "Talaria Live.app").mkdir()
    link.support_dir().mkdir()
    (link.support_dir() / "settings.json").write_text("{}")
    a = serve("default")
    link.attach()
    app, b, ran = Open(a, busy=2), serve("work"), []
    monkeypatch.setattr(link, "endpoint", app.endpoint)
    monkeypatch.setattr(commands.mac_app, "install", lambda dest, hermes, **k: k["leave"]() and {"ok": True, "same": True, "detail": ""})

    def run(argv):
        ran.append(argv[0])
        if argv[0] == "/usr/bin/open":
            assert noted()["key"] == b, "it reads whose it is as it opens"
        return int(argv[0] == "/usr/bin/pgrep" and app.door is None)
    assert commands.build_app(str(tmp_path), open_after=False, runner=run, out=lambda s: None, pause=lambda s: None) == 0
    assert app.busy < 0 and app.door is None and ran[-1] == "/usr/bin/open" and noted()["first"] == a
    a = serve("default")   # closed, and left closed
    assert commands.build_app(str(tmp_path), open_after=False, runner=run, out=lambda s: None, pause=lambda s: None) == 0
    assert noted()["key"] == a


@pytest.mark.parametrize("cmd", ["install", "update"])
def test_the_page_installs_for_the_profile_on_screen(serve, monkeypatch, cmd):
    """In another thread, which does not know by itself which profile is served."""
    page, env = page_backend(monkeypatch), []
    page.steps = Steps()
    page.mac_app.install = lambda *a, **k: {"ok": True, "detail": ""}
    page.installed = lambda: Path("/app") if cmd == "update" else None
    monkeypatch.setattr(page.sys, "platform", "darwin")
    monkeypatch.setattr("subprocess.run", lambda argv, **k: env.append((argv, k.get("env"))) or types.SimpleNamespace(returncode=0, stdout="", stderr=""))
    link_a = serve("default")
    link.attach()
    b = serve("work")

    async def press():
        assert (await page.command(types.SimpleNamespace(cmd=cmd, text="", which="")))["ok"]
        await (page.INSTALL if cmd == "install" else page.UPDATE)["task"]
    asyncio.run(press())
    argv, given = env[-1]
    assert given["HERMES_HOME"] == b
    if cmd == "install":
        assert noted()["key"] == b != link_a
    else:   # that command notes it, once the app is free
        assert argv == ["/bin/hermes", "-p", "work", "talaria", "app", "--open"]


# ── What was said ──────────────────────────────────────────────────────────
def test_the_history_of_one_profile_is_never_copied_into_another(serve, tmp_path):
    a = serve("default")
    link.attach()
    for sid, its in (("1", {"profile": a}), ("2", {})):   # the second: from before sessions said whose they are
        (tmp_path / f"{sid}.json").write_text(json.dumps({"id": sid, "items": ITEMS, **its}))
    serve("work")
    link.attach()
    for sid in ("1", "2"):
        assert journal.sync(sid, folder=tmp_path, writer_factory=lambda: pytest.fail("written")) == {"ok": False, "error": "other_profile"}
    serve("default")
    assert all(journal.sync(sid, folder=tmp_path, writer_factory=Fake)["written"] == 1 for sid in ("1", "2"))
