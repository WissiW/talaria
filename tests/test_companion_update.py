"""Windows, Linux: an update quits the running app before it touches its files, then opens the new one."""
import io
import shutil
import zipfile
from pathlib import Path

import pytest

from talaria import commands, companion_setup


class App:
    """The running companion behind its link."""

    def __init__(self, running=True, quits=True):
        self.running, self.quits, self.asked, self.opened, self.slept = running, quits, [], [], 0.0

    def ask(self, request):
        self.asked.append(request)
        if not self.running:
            return None
        if request["cmd"] == "quit" and self.quits:
            self.running = False
        return {"ok": True}

    def popen(self, argv, **kw):
        assert not self.running, "the new app only toggles the old one while it runs"
        self.opened.append(argv)

    def sleep(self, seconds):
        self.slept += seconds


@pytest.fixture
def electron(monkeypatch, tmp_path):
    """A download of Electron whose program says NEW."""
    monkeypatch.setenv("TALARIA_HOME", str(tmp_path))
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("electron.exe", "NEW")
    monkeypatch.setattr(companion_setup, "_download", lambda url, dest, sha, opener: dest.write_bytes(archive.getvalue()))


def install(app, **kw):
    return companion_setup.install("hermes", platform="win32", machine="amd64", run=lambda *a, **k: None, popen=app.popen,
                                   ask=app.ask, sleep=app.sleep, **kw)


def program():
    return companion_setup.executable("win32")


def test_an_update_quits_the_running_app_and_opens_the_new_one(electron):
    assert install(App(running=False))["ok"]
    app = App()
    done = install(app, start=False)
    assert {"cmd": "quit"} in app.asked and app.opened   # reopened even without --open: it was running
    assert done["ok"] and done["restarted"] and app.slept < 10


def test_an_install_leaves_a_closed_app_closed(electron):
    app = App(running=False)
    done = install(app, start=False)
    assert done["ok"] and not done["restarted"] and not app.opened and {"cmd": "quit"} not in app.asked


def test_an_app_that_does_not_quit_is_said_and_nothing_is_touched(electron):
    install(App(running=False))
    (companion_setup.home("win32") / "app" / "main.js").write_text("OLD")
    app = App(quits=False)
    assert install(app) == {"ok": False, "error": "still_open"} and not app.opened
    assert (companion_setup.home("win32") / "app" / "main.js").read_text() == "OLD" and app.slept >= 10


def test_files_windows_still_holds_never_pass_for_the_new_version(electron, monkeypatch):
    install(App(running=False))
    folder = program().parent
    program().write_text("OLD")
    (folder / ".talaria-version").write_text("an older Electron")
    rmtree, rename = shutil.rmtree, Path.rename

    def held(path, target):
        if path == folder:
            raise PermissionError(13, "in use")
        return rename(path, target)
    monkeypatch.setattr(companion_setup.shutil, "rmtree", lambda path, **k: None if path == folder else rmtree(path, **k))
    monkeypatch.setattr(Path, "rename", held)
    done = install(App(running=False))   # its link is silent, the program not gone yet
    assert program().read_text() == "OLD"
    assert (folder / ".talaria-version").read_text() == "an older Electron", "the old program marked as the new one"
    assert done == {"ok": False, "error": "still_open"}


def test_the_terminal_says_what_happened(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "en")
    lines = []
    assert commands.install_companion(out=lines.append, install=lambda *a, **k: {"ok": False, "error": "still_open"}) == 1
    assert "restart your computer" in lines[-1] and "still_open" not in lines[-1]
    commands.install_companion(out=lines.append, install=lambda *a, **k: {"ok": True, "home": "x", "restarted": True})
    assert lines[-1] == "Talaria Live restarted on the new version."
