"""Talaria opens with the computer: the state the page shows is the system's own, and what the person chose is never undone."""
import asyncio
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import types
from pathlib import Path

import pytest

from talaria import commands, companion_setup, errand
from tests.test_companion_update import electron  # noqa: F401 - a fixture
from tests.test_setup_steps import Steps, page_backend

MAC = Path(__file__).resolve().parents[1] / "talaria" / "app" / "Sources" / "TalariaLive"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


class Registry:
    """The two places where Windows keeps it: the entry, and the person's own switch in Task Manager."""

    def __init__(self, **values):
        self.values = {RUN: values.get("run"), APPROVED: values.get("approved")}

    def read(self, path):
        return self.values[path]

    def reg(self, argv, **kw):
        path = argv[2].split("\\", 1)[1]
        self.values[path] = argv[argv.index("/d") + 1] if argv[1] == "add" else None


@pytest.fixture
def registry(monkeypatch):
    found = Registry()
    monkeypatch.setattr(companion_setup, "_run_value", found.read)
    return found


# ── Windows and Linux ──────────────────────────────────────────────────────
@pytest.mark.parametrize("run, approved, state", [
    (None, None, "off"), ("x", None, "on"), ("x", bytes([2]) + bytes(11), "on"), ("x", bytes([6]) + bytes(11), "on"),
    ("x", bytes([3]) + bytes(11), "refused"), (None, bytes([3]) + bytes(11), "off")])
def test_windows_says_whether_talaria_opens_with_it(registry, run, approved, state):
    registry.values = {RUN: run, APPROVED: approved}
    assert companion_setup.autostart_state("win32") == state


def test_turned_on_by_hand_it_opens_again_even_after_a_no_in_task_manager(registry):
    registry.values = {RUN: "x", APPROVED: bytes([3]) + bytes(11)}
    companion_setup.autostart("win32", run=registry.reg)
    assert companion_setup.autostart_state("win32") == "on"
    companion_setup.autostart("win32", enable=False, run=registry.reg)
    assert companion_setup.autostart_state("win32") == "off"


def test_linux_says_whether_talaria_opens_with_it(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    entry = tmp_path / "autostart" / "talaria-live.desktop"
    assert companion_setup.autostart_state("linux") == "off"
    companion_setup.autostart("linux")
    assert companion_setup.autostart_state("linux") == "on"
    # The desktop's own settings write their no inside the file.
    entry.write_text(entry.read_text().replace("Autostart-enabled=true", "Autostart-enabled=false"))
    assert companion_setup.autostart_state("linux") == "off"
    entry.write_text("[Desktop Entry]\nHidden=true\n")
    assert companion_setup.autostart_state("linux") == "off"
    companion_setup.autostart("linux")
    assert companion_setup.autostart_state("linux") == "on"
    companion_setup.autostart("linux", enable=False)
    assert companion_setup.autostart_state("linux") == "off"


def test_the_mac_answers_for_itself():
    assert companion_setup.autostart_state("darwin") == ""


def test_an_update_never_puts_back_what_was_removed(electron, registry):
    def update():
        assert companion_setup.install("hermes", platform="win32", machine="amd64", run=registry.reg, popen=lambda *a, **k: None,
                                       ask=lambda request: None, sleep=lambda s: None, start=False)["ok"]
    update()
    assert companion_setup.autostart_state("win32") == "on"      # a first install
    update()
    assert companion_setup.autostart_state("win32") == "on"
    companion_setup.autostart("win32", enable=False, run=registry.reg)
    update()
    assert companion_setup.autostart_state("win32") == "off"
    registry.values = {RUN: "x", APPROVED: bytes([3]) + bytes(11)}
    update()
    assert companion_setup.autostart_state("win32") == "refused"


def first_and_again(run, monkeypatch, name, *, broken_at):
    """An install during which one step fails, then the same command again."""
    def install():
        return companion_setup.install("hermes", platform="win32", machine="amd64", run=run, popen=lambda *a, **k: None,
                                       ask=lambda request: None, sleep=lambda s: None, start=False)
    if broken_at == "update":
        assert install()["ok"]
        companion_setup.autostart("win32", enable=False, run=run)
    real = getattr(companion_setup.shutil, name)

    def broken(*a, **k):
        real(*a, **k) if broken_at == "first" else None
        raise OSError("disk full")
    with monkeypatch.context() as patch:
        patch.setattr(companion_setup.shutil, name, broken)
        with pytest.raises(OSError):
            install()
    assert install()["ok"]
    return companion_setup.autostart_state("win32")


def test_an_update_cut_half_way_does_not_pass_for_a_first_install(electron, registry, monkeypatch):
    assert first_and_again(registry.reg, monkeypatch, "copytree", broken_at="update") == "off"


def test_a_first_install_cut_half_way_is_still_the_first_one(electron, registry, monkeypatch):
    assert first_and_again(registry.reg, monkeypatch, "copytree", broken_at="first") == "on"


# ── The page's way ─────────────────────────────────────────────────────────
@pytest.fixture
def page(monkeypatch, tmp_path):
    """The page's backend on a Linux where the app is installed and closed."""
    page = page_backend(monkeypatch)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(page.sys, "platform", "linux")
    page.companion.autostart_state = lambda: companion_setup.autostart_state("linux")
    page.companion.autostart = lambda **k: companion_setup.autostart("linux", **k)
    page.companion.installed = lambda: True
    page.app = None

    async def ask(request, timeout=4.0):
        page.asked.append(request)
        return page.app and {"ok": True, "state": dict(page.app)}
    page.asked, page.ask = [], ask
    return page


def press(page, which):
    return asyncio.run(page.command(types.SimpleNamespace(cmd="autostart", which=which, text="")))


def test_the_page_shows_it_and_changes_it_without_waking_the_app(page):
    assert asyncio.run(page.state())["autostart"] == "off"
    answer = press(page, "on")
    assert answer["ok"] and answer["state"]["autostart"] == "on" and answer["state"]["running"] is False
    page.app = {"running": True, "mode": "idle"}
    assert asyncio.run(page.state()) == {"running": True, "mode": "idle", "autostart": "on"}
    answer = press(page, "off")
    assert answer["ok"] and answer["state"] == {"running": True, "mode": "idle", "autostart": "off"}
    assert all(request == {"cmd": "state"} for request in page.asked)


def test_an_answer_that_is_neither_on_nor_off_changes_nothing(page):
    with pytest.raises(Exception, match="on or off"):
        press(page, "")
    assert companion_setup.autostart_state("linux") == "off"


def test_nothing_is_shown_before_the_app_is_there(page):
    page.companion.installed = lambda: False
    assert "autostart" not in asyncio.run(page.state())
    assert press(page, "on")["error"] == "not_installed" and companion_setup.autostart_state("linux") == "off"


def test_on_a_mac_the_app_is_the_one_asked(page, monkeypatch):
    monkeypatch.setattr(page.sys, "platform", "darwin")
    page.app = {"running": True, "autostart": "refused"}
    assert press(page, "on") == {"ok": True, "state": page.app}
    assert page.asked == [{"cmd": "autostart", "text": "", "which": "on"}]


# ── The Mac: an install, an update ─────────────────────────────────────────
class Mac:
    """`hermes talaria app` on a Mac: what it runs, and the app that answers."""

    def __init__(self, monkeypatch, *, build=0, running=True):
        self.calls, self.running, self.build = [], running, build
        monkeypatch.setattr(commands.sys, "platform", "darwin")
        monkeypatch.setattr(commands.link, "ask", self.ask)

    def ask(self, request, **kw):
        self.calls.append(request)
        return {"ok": True, "state": {"autostart": "on"}} if self.running else None

    def run(self, argv):
        self.calls.append(argv)
        if argv[0] == "/bin/bash":
            return self.build
        if argv[0] == "/usr/bin/osascript":
            self.running = False
        return (0 if self.running else 1) if argv[0] == "/usr/bin/pgrep" else 0

    def install(self, dest):
        return commands.build_app(str(dest), open_after=True, runner=self.run, out=lambda s: None, pause=lambda s: None)

    def names(self):
        return [Path(c[0]).name if isinstance(c, list) else c["which"] for c in self.calls]


def test_a_build_that_fails_or_is_stopped_takes_nobodys_place(monkeypatch, tmp_path):
    """The build takes a minute or more: until it has a new app to put there, the one that runs is not told anything."""
    (tmp_path / "Talaria Live.app").mkdir()
    mac = Mac(monkeypatch, build=1)
    assert mac.install(tmp_path) == 1 and mac.names() == ["bash"]
    mac = Mac(monkeypatch)

    def stopped(argv):
        mac.calls.append(argv)
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        commands.build_app(str(tmp_path), open_after=True, runner=stopped, out=lambda s: None)
    assert mac.names() == ["bash"]


@pytest.fixture
def running_app(monkeypatch):
    """The link of an app that runs from a folder of ours, for the real build script: never this computer's own app."""
    if sys.platform == "win32":
        pytest.skip("the Mac's build script")
    with tempfile.TemporaryDirectory(dir="/tmp") as home:   # a socket's path has to be short
        monkeypatch.setenv("TALARIA_HOME", home)
        monkeypatch.setenv("HOME", home)
        (Path(home) / "link").mkdir()
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(str(Path(home) / "link" / "control.sock"))
        server.listen()
        yield server
        server.close()


@pytest.mark.parametrize("compiles", [True, False])
def test_the_copy_being_replaced_leaves_its_place_once_the_new_one_is_ready(running_app, monkeypatch, tmp_path, compiles):
    tools, dest, log = tmp_path / "tools", tmp_path / "my apps", tmp_path / "log"
    tools.mkdir()
    for name, does in {"xcrun": f'[ "$1" = swiftc ] || exit 0; echo compiled >>"{log}"; {"" if compiles else "exit 1; "}for out; do :; done; echo new >"$out"',
                       "security": "exit 1", "codesign": "exit 0", "sysctl": "echo 8589934592"}.items():
        (tools / name).write_text("#!/bin/sh\n" + does + "\n")
        (tools / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")
    program = dest / "Talaria Live.app" / "Contents" / "MacOS" / "TalariaLive"
    program.parent.mkdir(parents=True)
    program.write_text("old\n")

    def app():
        try:
            client = running_app.accept()[0]
        except OSError:
            return
        with client:
            request = json.loads(client.makefile().readline())
            with log.open("a") as f:
                f.write(f"asked {json.dumps(request, sort_keys=True)}, {program.read_text()}")
            client.sendall(b'{"ok": true}\n')
    threading.Thread(target=app, daemon=True).start()
    monkeypatch.setattr(commands.sys, "platform", "darwin")

    def run(argv):
        return subprocess.run(argv, check=False, capture_output=True).returncode if argv[0] == "/bin/bash" else 1
    code = commands.build_app(str(dest), open_after=False, runner=run, out=lambda s: None, pause=lambda s: None)
    asked = {"app": str((dest / "Talaria Live.app").resolve()), "cmd": "autostart", "which": "update"}
    if compiles:
        assert code == 0 and program.read_text() == "new\n"
        assert log.read_text() == f"compiled\nasked {json.dumps(asked, sort_keys=True)}, old\n"
    else:
        assert code != 0 and program.read_text() == "old\n" and log.read_text() == "compiled\n"


def test_only_an_install_opens_an_app_that_speaks_first(monkeypatch, tmp_path):
    """Opened by the Mac, a page or an errand, it stays quiet: only the person who has just installed it is there to answer."""
    mac = Mac(monkeypatch)
    mac.install(tmp_path)
    assert mac.calls[-1] == ["/usr/bin/open", str(tmp_path / "Talaria Live.app"), "--args", "--installed"]
    page, ran = page_backend(monkeypatch), []
    page.steps = Steps()
    monkeypatch.setattr("subprocess.run", lambda argv, **k: ran.append(argv) or types.SimpleNamespace(returncode=int(argv[0] == "/usr/bin/pgrep"), stderr=""))
    page._build()
    assert ran[-1][-2:] == ["--args", "--installed"]
    app = tmp_path / "Talaria Live.app"
    app.mkdir()
    monkeypatch.setattr(errand, "APPS", (app,))
    errand.wake(lambda request: {"ok": True}, lambda s: None, platform="darwin")
    assert ran[-1] == ["/usr/bin/open", "-g", str(app)]


def test_an_app_that_runs_and_does_not_answer_is_not_opened_again(monkeypatch, tmp_path):
    """To an app that runs, macOS says « opened again »: it takes it for its shortcut, and opens the microphone or ends the session."""
    app = tmp_path / "Talaria Live.app"
    app.mkdir()
    monkeypatch.setattr(errand, "APPS", (app,))
    page, ran, running = page_backend(monkeypatch), [], [True]

    def run(argv, **k):
        ran.append(argv[0])
        return types.SimpleNamespace(returncode=0 if running[0] or argv[0] != "/usr/bin/pgrep" else 1, stderr="", stdout="")

    async def process(*argv, **k):
        ran.append(argv[0])

        async def wait():
            return 0 if running[0] or argv[0] != "/usr/bin/pgrep" else 1
        return types.SimpleNamespace(wait=wait)

    async def silent(request, timeout=1.0):
        return None

    async def at_once(seconds):
        return None
    monkeypatch.setattr("subprocess.run", run)
    monkeypatch.setattr(page.asyncio, "create_subprocess_exec", process)
    monkeypatch.setattr(page.asyncio, "sleep", at_once)
    monkeypatch.setattr(sys, "platform", "darwin")
    page.installed, page.ask = lambda: app, silent
    assert not errand.wake(lambda request: None, lambda s: None, platform="darwin") and not asyncio.run(page.launch())
    assert "/usr/bin/open" not in ran
    running[0] = False
    errand.wake(lambda request: None, lambda s: None, platform="darwin")
    asyncio.run(page.launch())
    assert ran.count("/usr/bin/open") == 2


def test_no_other_program_runs_inside_the_app_macos_trusts():
    """Without the hardened runtime, DYLD_INSERT_LIBRARIES puts anybody's code in the process that has the screen and the keyboard."""
    script = (MAC.parents[1] / "build.sh").read_text(encoding="utf-8")
    signs = re.findall(r"codesign --force[^\n]*", script)
    assert len(signs) == 2 and all('--options runtime --entitlements "$RIGHTS"' in line for line in signs)
    assert set(re.findall(r"<key>(com\.apple\.security\.[\w.-]+)</key>", script)) == {
        "com.apple.security.device.audio-input", "com.apple.security.automation.apple-events", "com.apple.security.personal-information.calendars"}


def test_the_talaria_of_someone_else_on_this_mac_is_not_waited_for(monkeypatch, tmp_path):
    mac = Mac(monkeypatch)
    mac.install(tmp_path)
    looks = [c for c in mac.calls if isinstance(c, list) and c[0] == "/usr/bin/pgrep"]
    assert looks and all(c[1] == "-U" for c in looks)


def test_an_update_is_built_where_the_app_is(monkeypatch, tmp_path):
    mine, everyone = tmp_path / "home" / "Applications", tmp_path / "Applications"
    monkeypatch.setattr(commands, "APP_FOLDERS", (mine, everyone))
    assert commands.app_folder() == mine               # nowhere yet
    (everyone / "Talaria Live.app").mkdir(parents=True)
    assert commands.app_folder() == everyone           # moved there by hand
    monkeypatch.setattr(commands.os, "access", lambda path, mode: False)
    assert commands.app_folder() == mine               # someone else's: this person's own copy
    built = []
    monkeypatch.setattr(commands, "build_app", lambda dest, **k: built.append(dest) or 0)
    commands.run_cli(types.SimpleNamespace(talaria_command="app", dest="", open=False))
    assert built == [str(mine)]


# ── The Mac app's sources ──────────────────────────────────────────────────
def test_macos_is_asked_from_one_place_that_no_self_test_reaches():
    asks = [path.name for path in MAC.glob("*.swift") if "SMAppService" in path.read_text(encoding="utf-8")]
    assert asks == ["LoginItem.swift"]
    test = (MAC / "SelfTest.swift").read_text(encoding="utf-8")
    first = test.split("static func main(arguments: [String]) {", 1)[1]
    assert first.index("LoginItem.ask = ") < first.index("Settings.shared.load()"), "the stand-in comes before anything else"
    assert "LoginItem.settings = " in first.split("Settings.shared.load()", 1)[0]


def test_nothing_is_written_by_hand_among_apples_agents():
    for path in [*MAC.glob("*.swift"), MAC.parents[1] / "build.sh"]:
        text = path.read_text(encoding="utf-8").replace('("launchctl list", false),', "")   # a command line that is judged, never run
        assert not re.search(r"LaunchAgents|launchctl|osascript.*login item", text), path.name
