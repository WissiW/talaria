"""Talaria opens with the computer: the state the page shows is the system's own, and what the person chose is never undone."""
import asyncio
import re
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

    def __init__(self, monkeypatch, *, build=0, running=True, autostart="on"):
        self.calls, self.running, self.build, self.autostart = [], running, build, autostart
        monkeypatch.setattr(commands.sys, "platform", "darwin")
        monkeypatch.setattr(commands.link, "ask", self.ask)

    def ask(self, request, **kw):
        self.calls.append(request)
        return {"ok": True, "state": {"autostart": self.autostart}} if self.running else None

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


def test_the_copy_being_replaced_leaves_its_place_first(monkeypatch, tmp_path):
    (tmp_path / "Talaria Live.app").mkdir()
    mac = Mac(monkeypatch)
    assert mac.install(tmp_path) == 0
    assert mac.names()[:2] == ["update", "bash"] and mac.calls[0] == {"cmd": "autostart", "which": "update"}


def test_a_failed_build_gives_the_place_back(monkeypatch, tmp_path):
    (tmp_path / "Talaria Live.app").mkdir()
    mac = Mac(monkeypatch, build=1)
    assert mac.install(tmp_path) == 1 and mac.names() == ["update", "bash", "on"]
    mac = Mac(monkeypatch, build=1, autostart="off")   # the person had said no
    assert mac.install(tmp_path) == 1 and mac.names() == ["update", "bash"]


def test_a_copy_built_elsewhere_takes_nobodys_place(monkeypatch, tmp_path):
    mac = Mac(monkeypatch)
    mac.install(tmp_path)
    assert mac.names()[0] == "bash"


def test_only_an_install_opens_an_app_that_speaks_first(monkeypatch, tmp_path):
    """Opened by the Mac, a page or an errand, it stays quiet: only the person who has just installed it is there to answer."""
    mac = Mac(monkeypatch)
    mac.install(tmp_path)
    assert mac.calls[-1] == ["/usr/bin/open", str(tmp_path / "Talaria Live.app"), "--args", "--installed"]
    page, ran = page_backend(monkeypatch), []
    page.steps = Steps()
    monkeypatch.setattr("subprocess.run", lambda argv, **k: ran.append(argv) or types.SimpleNamespace(returncode=0, stderr=""))
    page._build()
    assert ran[-1][-2:] == ["--args", "--installed"]
    app = tmp_path / "Talaria Live.app"
    app.mkdir()
    monkeypatch.setattr(errand, "APPS", (app,))
    errand.wake(lambda request: {"ok": True}, lambda s: None, platform="darwin")
    assert ran[-1] == ["/usr/bin/open", "-g", str(app)]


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
        assert not re.search(r"LaunchAgents|launchctl|osascript.*login item", path.read_text(encoding="utf-8")), path.name
