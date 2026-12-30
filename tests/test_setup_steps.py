"""One press (Install on the Talaria page) or one command (`hermes talaria app`) does a whole first install."""
import importlib.util
import sys
import types
from pathlib import Path

import pytest

from talaria import commands, setup_steps

ROOT = Path(__file__).resolve().parent.parent / "talaria"


def recorder(codes=None):
    calls = []

    def runner(argv, timeout):
        calls.append(list(argv))
        for prefix, code in (codes or {}).items():
            if " ".join(argv[1:]).startswith(prefix):
                return code
        return 0
    return calls, runner


def test_tools_are_turned_on_through_hermes_itself():
    calls, runner = recorder()
    assert setup_steps.enable_tools("/bin/hermes", runner)
    assert calls == [["/bin/hermes", "tools", "enable", "computer_use", "browser"]]
    assert not setup_steps.enable_tools("", runner)


def test_the_driver_is_installed_only_when_missing():
    calls, runner = recorder()
    assert setup_steps.install_driver("/bin/hermes", runner) and calls == [["/bin/hermes", "computer-use", "status"]]
    state = {"ready": False}

    def missing(argv, timeout):
        calls.append(list(argv))
        if argv[1:] == ["computer-use", "install"]:
            state["ready"] = True
        return 0 if argv[1:] != ["computer-use", "status"] or state["ready"] else 1
    calls.clear()
    assert setup_steps.install_driver("/bin/hermes", missing)
    assert [c[1:] for c in calls] == [["computer-use", "status"], ["computer-use", "install"], ["computer-use", "status"]]


def test_apple_tools_are_read_from_their_folder_never_through_xcrun(tmp_path):
    (tmp_path / "usr" / "bin").mkdir(parents=True)
    assert not setup_steps.apple_tools_ready(developer=lambda: str(tmp_path))
    (tmp_path / "usr" / "bin" / "swiftc").write_text("")
    assert setup_steps.apple_tools_ready(developer=lambda: str(tmp_path))
    assert not setup_steps.apple_tools_ready(developer=lambda: "")


def test_apples_window_opens_once_then_the_install_waits_for_the_tools():
    calls, runner = recorder()
    clock = {"t": 0.0}
    checks = iter([False, False, False, True])
    waited = []
    ok = setup_steps.get_apple_tools(ready=lambda: next(checks), runner=runner, sleep=lambda s: clock.update(t=clock["t"] + s),
                                     clock=lambda: clock["t"], on_wait=lambda: waited.append(True))
    assert ok and waited == [True] and calls == [["/usr/bin/xcode-select", "--install"]]
    never = setup_steps.get_apple_tools(ready=lambda: False, runner=runner, sleep=lambda s: clock.update(t=clock["t"] + s),
                                        clock=lambda: clock["t"], wait=20)
    assert never is False


class Steps:
    """setup_steps, recorded."""

    def __init__(self, *, tools=True, driver=True, apple=True, apple_after=True):
        self.done, self.tools, self.driver, self.apple, self.apple_after = [], tools, driver, apple, apple_after

    def hermes(self):
        return "/bin/hermes"

    def hands_missing(self):
        return None

    def enable_tools(self, cli, *a):
        self.done.append("tools")
        return self.tools

    def install_driver(self, cli, *a):
        self.done.append("driver")
        return self.driver

    def apple_tools_ready(self, *a, **k):
        return self.apple

    def get_apple_tools(self, *a, **k):
        self.done.append("apple")
        return self.apple_after


def test_a_first_install_from_a_terminal_prepares_hermes_and_the_system(monkeypatch):
    monkeypatch.setattr(commands.sys, "platform", "darwin")
    steps = Steps(apple=False)
    assert commands.prepare_first_install(out=lambda s: None, steps=steps)
    assert steps.done == ["tools"]   # Apple's are asked for later, and only if the app is built here
    monkeypatch.setattr(commands.sys, "platform", "win32")
    steps = Steps(driver=False)
    assert not commands.prepare_first_install(out=lambda s: None, steps=steps) and steps.done == ["tools", "driver"]


def test_turning_the_tools_on_can_fail_without_stopping_the_install(monkeypatch):
    monkeypatch.setattr(commands.sys, "platform", "darwin")
    said = []
    assert commands.prepare_first_install(out=said.append, steps=Steps(tools=False))
    assert any("setup --apply" in line for line in said)


def test_an_update_never_touches_hermess_settings_again(tmp_path, monkeypatch):
    monkeypatch.setattr(commands.sys, "platform", "darwin")
    (tmp_path / "Talaria Live.app").mkdir()
    prepared = []
    monkeypatch.setattr(commands, "prepare_first_install", lambda **k: prepared.append(True) or True)
    monkeypatch.setattr(commands.subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=1))
    commands.build_app(str(tmp_path), open_after=False, out=lambda s: None, pause=lambda s: None)
    assert prepared == []


# ── The Mac app, already built or not ──────────────────────────────────────
WRONG = ["download", "bad_download", "quarantined"]


def terminal(monkeypatch, tmp_path, ready, *, tools, present=False):
    """`hermes talaria app` on a Mac, every program a stand-in. What was asked of Apple and run, what was said, and its exit code."""
    monkeypatch.setenv("TALARIA_LANG", "en")
    monkeypatch.setattr(commands.sys, "platform", "darwin")
    steps, ran, said = Steps(apple=tools), [], []
    for name in ("hermes", "enable_tools", "apple_tools_ready", "get_apple_tools"):
        monkeypatch.setattr(setup_steps, name, getattr(steps, name))
    monkeypatch.setattr(commands.mac_app, "install", lambda dest, hermes, **k: k["on_get"]() or {"detail": "", **ready})
    monkeypatch.setattr(commands.subprocess, "run", lambda argv, **k: ran.append(argv[0]) or types.SimpleNamespace(returncode=int(argv[0] == "/usr/bin/pgrep")))
    if present:
        (tmp_path / "Talaria Live.app").mkdir()
    code = commands.build_app(str(tmp_path), open_after=True, out=said.append, pause=lambda s: None)
    return types.SimpleNamespace(code=code, steps=steps.done, ran=ran, said="\n".join(said))


def test_a_first_install_from_a_terminal_asks_apple_nothing_when_the_app_is_ready(monkeypatch, tmp_path):
    done = terminal(monkeypatch, tmp_path, {"ok": True}, tools=False)
    assert done.code == 0 and done.steps == ["tools"] and done.ran == ["/usr/bin/pgrep", "/usr/bin/open"]
    assert str(tmp_path / "Talaria Live.app") in done.said and "uild" not in done.said


def test_the_permissions_are_only_spoken_of_when_macos_asks_for_them_again(monkeypatch, tmp_path):
    """The very same app keeps them: taken off the lists for nothing, it would lose them."""
    assert "permission lists with −" in terminal(monkeypatch, tmp_path, {"ok": True, "same": False}, tools=True, present=True).said
    (tmp_path / "Talaria Live.app").rmdir()
    assert "permission" not in terminal(monkeypatch, tmp_path, {"ok": True, "same": True}, tools=True, present=True).said


def test_other_sources_are_still_built_with_apples_tools(monkeypatch, tmp_path):
    done = terminal(monkeypatch, tmp_path, {"ok": False, "error": ""}, tools=False)
    assert done.code == 0 and done.steps == ["tools", "apple"] and done.ran == ["/bin/bash", "/usr/bin/pgrep", "/usr/bin/open"]


@pytest.mark.parametrize("error", WRONG)
def test_a_ready_app_that_does_not_come_is_built_here_or_said(monkeypatch, tmp_path, error):
    """Without Apple's tools, their window would open for a network that is down, and the wait last forty-five minutes."""
    built = terminal(monkeypatch, tmp_path, {"ok": False, "error": error}, tools=True)
    assert built.code == 0 and built.ran[0] == "/bin/bash" and built.steps == ["tools"]
    stopped = terminal(monkeypatch, tmp_path, {"ok": False, "error": error}, tools=False)
    assert stopped.code == commands.mac_app.STOPPED[error] and stopped.ran == [] and stopped.steps == ["tools"]
    assert "xcode-select --install" in stopped.said and "The build failed" not in stopped.said
    why = [line for line in stopped.said.splitlines() if line in built.said]
    assert any(word in why[-1] for word in ("downloaded", "expected", "internet")), why


@pytest.mark.parametrize("error, detail, words", [("old_macos", "", "macOS 14"), ("failed", "No space left on device", "No space left on device")])
@pytest.mark.parametrize("tools", [True, False])
def test_what_a_build_would_not_mend_stops_there(monkeypatch, tmp_path, capsys, error, detail, words, tools):
    done = terminal(monkeypatch, tmp_path, {"ok": False, "error": error, "detail": detail}, tools=tools, present=True)
    assert done.code == commands.mac_app.STOPPED[error] and done.ran == [] and done.steps == []
    assert words in capsys.readouterr().err.splitlines()[-1] and "xcode-select" not in done.said   # the page reads that line


def test_the_copy_that_runs_is_told_which_app_is_replaced(monkeypatch, tmp_path):
    told = []
    monkeypatch.setattr(commands.sys, "platform", "darwin")
    monkeypatch.setattr(commands.link, "ask", lambda request, **k: told.append(request))
    monkeypatch.setattr(commands.mac_app, "install", lambda dest, hermes, **k: k["leave"]() or {"ok": True})
    commands.build_app(str(tmp_path), open_after=False, runner=lambda argv: 1, out=lambda s: None)
    assert told == [{"cmd": "autostart", "which": "update", "app": str(tmp_path.resolve() / "Talaria Live.app")}]


def page_backend(monkeypatch):
    """The page's backend, loaded the way Hermes loads it (by its path), with web stand-ins."""
    fastapi = types.ModuleType("fastapi")

    class Router:
        def __getattr__(self, name):
            return lambda *a, **k: (lambda f: f)
    fastapi.APIRouter, fastapi.HTTPException, fastapi.WebSocket = Router, Exception, object
    fastapi.WebSocketDisconnect = type("WebSocketDisconnect", (Exception,), {})
    pydantic = types.ModuleType("pydantic")
    pydantic.BaseModel, pydantic.Field = object, (lambda default=None, **k: default)
    monkeypatch.setitem(sys.modules, "fastapi", fastapi)
    monkeypatch.setitem(sys.modules, "pydantic", pydantic)
    spec = importlib.util.spec_from_file_location("talaria_page_test", ROOT / "dashboard" / "plugin_api.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.companion.autostart_state = lambda *a: ""   # not this computer's own setting
    module.NAME["computer"] = ""   # nor its name
    module.mac_app.APP = Path("/nowhere")   # nor the app that is published
    return module


def test_one_press_on_install_does_it_all_on_the_mac(monkeypatch):
    page = page_backend(monkeypatch)
    steps = Steps(apple=False)
    page.steps = steps
    ran = []
    monkeypatch.setattr(page.sys, "platform", "darwin")
    monkeypatch.setattr("subprocess.run", lambda argv, **k: ran.append(argv[0]) or types.SimpleNamespace(returncode=0, stderr=""))
    page._build()
    assert steps.done == ["tools", "apple"] and ran == ["/bin/bash", "/usr/bin/open"]
    assert page.INSTALL["error"] == "" and page.INSTALL["step"] == "app"


def page_install(monkeypatch, ready, *, tools):
    page = page_backend(monkeypatch)
    page.steps, ran = Steps(apple=tools), []
    monkeypatch.setattr(page.sys, "platform", "darwin")
    page.seen = []

    def install(dest, hermes, *, on_get, **k):
        on_get()
        page.seen.append(page.closed_state()["install_step"])
        return {"detail": "", **ready}
    page.mac_app.install = install

    def run(argv, **k):
        ran.append(argv[0])
        page.seen.append((page.closed_state()["install_step"], page.closed_state().get("install_why", "")))
        return types.SimpleNamespace(returncode=0, stderr="", stdout="")
    monkeypatch.setattr("subprocess.run", run)
    page._build()
    return page, ran


def test_one_press_without_apples_tools_opens_no_window_of_apple(monkeypatch):
    page, ran = page_install(monkeypatch, {"ok": True}, tools=False)
    assert page.steps.done == ["tools"] and ran == ["/usr/bin/open"] and page.INSTALL["error"] == "" and page.seen[0] == "get"


@pytest.mark.parametrize("error", WRONG)
def test_on_the_page_a_ready_app_that_does_not_come_is_built_here_or_said(monkeypatch, error):
    page, ran = page_install(monkeypatch, {"ok": False, "error": error}, tools=True)
    assert ran == ["/bin/bash", "/usr/bin/open"] and page.seen[1] == ("app", error) and page.INSTALL["error"] == ""
    page, ran = page_install(monkeypatch, {"ok": False, "error": error}, tools=False)
    assert ran == [] and page.steps.done == ["tools"] and page.closed_state()["install_error"] == error


def test_on_the_page_what_a_build_would_not_mend_stops_there(monkeypatch):
    for tools in (True, False):
        page, ran = page_install(monkeypatch, {"ok": False, "error": "old_macos"}, tools=tools)
        assert ran == [] and page.INSTALL["error"] == "old_macos"
        page, ran = page_install(monkeypatch, {"ok": False, "error": "failed", "detail": "No space left"}, tools=tools)
        assert ran == [] and page.INSTALL["error"] == "No space left"


def test_a_slow_mac_has_the_time_to_build(monkeypatch):
    """Twenty minutes on GitHub's Intel ones."""
    page, given = page_backend(monkeypatch), []
    page.steps = Steps()
    monkeypatch.setattr(page.sys, "platform", "darwin")
    monkeypatch.setattr("subprocess.run", lambda argv, **k: given.append(k.get("timeout")) or types.SimpleNamespace(returncode=0, stderr=""))
    page._build()
    assert given[0] >= 45 * 60


def test_a_build_that_fails_with_apples_tools_there_says_its_own_error(monkeypatch):
    page = page_backend(monkeypatch)
    page.steps = Steps()
    monkeypatch.setattr(page.sys, "platform", "darwin")
    monkeypatch.setattr("subprocess.run", lambda argv, **k: types.SimpleNamespace(returncode=1, stdout="", stderr="swiftc: error: No space left on device"))
    page._build()
    assert page.INSTALL["error"] == "swiftc: error: No space left on device"


def test_one_press_on_install_does_it_all_on_windows(monkeypatch):
    page = page_backend(monkeypatch)
    steps = Steps()
    page.steps = steps
    monkeypatch.setattr(page.sys, "platform", "win32")
    monkeypatch.setattr(page.companion, "install", lambda cli, **k: steps.done.append("app") or {"ok": True})
    page._build()
    assert steps.done == ["tools", "driver", "app"] and page.INSTALL["error"] == ""
    steps = Steps(driver=False)
    page.steps = steps
    page._build()
    assert steps.done == ["tools", "driver"] and page.INSTALL["error"] == "driver"


def test_the_page_is_told_the_tools_are_off_even_once_the_app_runs(monkeypatch):
    """The app opens right after the install: its own state must not hide what is left to do."""
    import asyncio
    import json
    page = page_backend(monkeypatch)
    page.steps = Steps(tools=False)
    monkeypatch.setattr(page.sys, "platform", "win32")
    monkeypatch.setattr(page.companion, "install", lambda cli, **k: {"ok": True})
    page._build()
    app = {"running": True, "mode": "idle"}

    async def ask(request, timeout=4.0):
        return {"ok": True, "state": dict(app)}
    monkeypatch.setattr(page, "ask", ask)
    assert asyncio.run(page.state()) == {**app, "install_note": "setup"}

    class Reader:
        lines = [json.dumps(app).encode() + b"\n", b""]

        async def readline(self):
            return self.lines.pop(0)

    class Writer:
        def write(self, data): pass
        async def drain(self): pass
        def close(self): pass

    class Gone(Exception):
        pass
    sent = []

    class Socket:
        async def send_text(self, text):
            sent.append(json.loads(text))
            if len(sent) == 2:
                raise Gone

    async def connect(timeout):
        return Reader(), Writer(), {}
    monkeypatch.setattr(page.link, "connect", connect)
    try:
        asyncio.run(page._feed(Socket()))
    except Gone:
        pass
    assert sent[0] == {**app, "install_note": "setup"} and sent[1]["running"] is False
    page.INSTALL["note"] = ""
    assert asyncio.run(page.state()) == app


def test_the_press_is_answered_with_what_is_being_done(monkeypatch):
    """Without a step, the page says that the Mac builds the app, several minutes of it: it is about to be downloaded."""
    import asyncio
    page = page_backend(monkeypatch)
    monkeypatch.setattr(page, "installed", lambda: None)
    monkeypatch.setattr(page, "_build", lambda: None)
    state = asyncio.run(page.install())["state"]
    assert state["install_step"] == "hermes"


def test_the_page_is_told_each_step_of_an_install_and_its_end(monkeypatch):
    """The app is closed all along: what was sent once was all the page knew for the next fifteen seconds."""
    import asyncio
    import json
    page, sent = page_backend(monkeypatch), []

    class Task:
        over = False

        def done(self):
            return self.over
    first, again = Task(), Task()
    again.over = True   # it failed between two looks: the answer to that press still said « installing »

    def ends():
        first.over = True
        page.INSTALL["error"] = "download"
    then = [lambda: page.INSTALL.update(task=first, step="hermes"), lambda: None, lambda: page.INSTALL.update(step="get"), ends, lambda: None,
            lambda: page.INSTALL.update(task=again)]

    class Socket:
        async def send_text(self, text):
            state = json.loads(text)
            sent.append((state["installing"], state["install_step"], state["install_error"]))

    class Over(Exception):
        pass

    async def closed(timeout):
        raise OSError

    async def sleep(seconds):
        if not then:
            raise Over
        then.pop(0)()
    monkeypatch.setattr(page.link, "connect", closed)
    monkeypatch.setattr(page, "asyncio", types.SimpleNamespace(sleep=sleep))
    with pytest.raises(Over):
        asyncio.run(page._feed(Socket()))
    assert sent == [(False, "", ""), (True, "hermes", ""), (True, "get", ""), (False, "get", "download"), (False, "get", "download")]


@pytest.mark.parametrize("system", ("darwin", "win32", "linux"))
def test_the_note_goes_once_the_tools_are_on(monkeypatch, system):
    """The user runs the command the page gives: a line that stays would read as « it failed again »."""
    import asyncio
    page = page_backend(monkeypatch)
    monkeypatch.setattr(page.sys, "platform", system)
    saved = {"platform_toolsets": {"cli": ["browser", "web"]}}   # Hermes's own settings, read again each time
    config = types.ModuleType("hermes_cli.config")
    config.load_config = lambda: saved
    monkeypatch.setitem(sys.modules, "hermes_cli", types.ModuleType("hermes_cli"))
    monkeypatch.setitem(sys.modules, "hermes_cli.config", config)

    async def ask(request, timeout=4.0):
        return {"ok": True, "state": {"running": True}}
    monkeypatch.setattr(page, "ask", ask)
    page.INSTALL["note"] = "setup"
    assert asyncio.run(page.state())["install_note"] == "setup"
    saved["platform_toolsets"]["cli"].append("computer_use")
    after = asyncio.run(page.state())
    hands = after.pop("hands", None)   # the lines to paste in Hermes, on Windows and Linux only
    assert after == {"running": True, "approvals": "manual"} and bool(hands) == (system != "darwin")


def test_a_git_bash_path_becomes_the_windows_one(monkeypatch):
    """Seen on 21/12: "/c/Users/khanc/AppData/Roaming" read by Windows as "C:\\c\\Users\\khanc\\…"."""
    from talaria import link
    assert link.windows_path("/c/Users/khanc/AppData/Roaming") == "C:\\Users\\khanc\\AppData\\Roaming"
    assert link.windows_path("/cygdrive/d/Data") == "D:\\Data"
    assert link.windows_path("C:\\Users\\a") == "C:\\Users\\a" and link.windows_path("") == ""
    monkeypatch.delenv("TALARIA_HOME", raising=False)
    monkeypatch.setenv("APPDATA", "/c/Users/khanc/AppData/Roaming")
    assert str(link.support_dir("win32")).startswith("C:\\Users\\khanc\\AppData\\Roaming")


def test_the_permission_card_names_apple_s_button_as_apple_does():
    # support.apple.com/149699, « If an app asks for Full Disk Access or System & App Protection Override on your Mac »
    source = Path(setup_steps.__file__).parent / "app" / "Sources" / "TalariaLive"
    french = "« Ignorer les protections du système », puis confirme."
    assert f'L("{french}")' in (source / "AccessGuide.swift").read_text(encoding="utf-8")
    english, spanish, german = (source / "Language.swift").read_text(encoding="utf-8").split(f'"{french}":\n', 1)[1].split("\n", 1)[0].split('", "')
    assert "“Bypass System Protections”" in english
    assert "«Eludir las protecciones del sistema»" in spanish and "„Systemschutz umgehen“" in german
