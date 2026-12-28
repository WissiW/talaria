"""Hermes loads every key of its profile into its own environment: none of them goes on to what Talaria starts."""
import json
import os
import sys
import time
import types
from pathlib import Path

import pytest

from talaria import commands, companion_setup, driver, errand
from talaria.brain import agent_runner
from tests.test_setup_steps import Steps, page_backend

KEYS = ("OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_TOKEN", "NOUS_API_KEY", "TELEGRAM_BOT_TOKEN", "AWS_SECRET_ACCESS_KEY", "DATABASE_URL",
        "SMTP_PASSWORD", "SUPERVISOR", "XDG_SECRET", "XDG_ACTIVATION_TOKEN", "QT_LICENSE_KEY", "TALARIA_AGENT", "HERMES_YOLO_MODE",
        "HERMES_SESSION_KEY")
NEEDED = {
    "home, path and language": ("HOME", "PATH", "USER", "SHELL", "LANG", "LC_TIME", "TZ", "TMPDIR"),
    "Linux: the display, the session bus, the sound, the keyboard's input method": (
        "DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS", "AT_SPI_BUS_ADDRESS", "XDG_RUNTIME_DIR", "XDG_SESSION_TYPE", "XDG_DATA_DIRS",
        "XDG_CURRENT_DESKTOP", "PULSE_SERVER", "GTK_IM_MODULE", "QT_IM_MODULE", "XMODIFIERS", "ELECTRON_OZONE_PLATFORM_HINT", "BROWSER"),
    "Windows: names in any case": ("SystemRoot", "windir", "SystemDrive", "ComSpec", "PATHEXT", "APPDATA", "LOCALAPPDATA", "USERPROFILE", "USERNAME",
                                   "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "PSModulePath", "TEMP", "TMP"),
    "a proxy, one's own certificates": ("HTTPS_PROXY", "https_proxy", "no_proxy", "ALL_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE",
                                        "NODE_EXTRA_CA_CERTS", "HERMES_CA_BUNDLE"),
    "the right Hermes, and Talaria's own": ("HERMES_HOME", "TALARIA_HOME", "TALARIA_LANG"),
}


@pytest.fixture
def keys(monkeypatch):
    for name in KEYS:
        monkeypatch.setenv(name, "fictitious")


def until(check, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


@pytest.mark.parametrize("names", NEEDED.values(), ids=NEEDED.keys())
def test_what_a_program_needs_goes_on_and_no_key_does(monkeypatch, keys, names):
    for name in names:
        monkeypatch.setenv(name, "there")
    given = companion_setup.own_environment()
    assert [name for name in names if given.get(name, given.get(name.upper())) != "there"] == []   # Windows holds them in capitals
    assert [name for name in KEYS if name in given] == []


SEES = f"""#!{sys.executable}
import json, os
from pathlib import Path
kept = dict(line.split("=", 1) for line in (Path(os.environ["HERMES_HOME"]) / ".env").read_text().splitlines())
print(json.dumps({{"inherited": os.environ.get("GEMINI_API_KEY"), "of the profile": kept["GEMINI_API_KEY"], "proxy": os.environ.get("HTTPS_PROXY")}}))
"""


@pytest.mark.skipif(sys.platform == "win32", reason="a script stands in for hermes")
@pytest.mark.parametrize("who", ["the agent", "the companion"])
def test_a_key_kept_only_in_the_profile_is_still_found_by_the_hermes_started_there(monkeypatch, tmp_path, keys, who):
    """The stand-in reads the profile's file as Hermes does when it starts."""
    script, said = tmp_path / "hermes", tmp_path / "said"
    script.write_text(SEES + (f"Path({str(said)!r}).write_text('done')\n" if who == "the agent" else ""))
    script.chmod(0o755)
    (tmp_path / ".env").write_text("GEMINI_API_KEY=AIza-of-the-profile\n")
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:3128")
    if who == "the agent":
        sent = []
        agent_runner(sent.append, hermes=str(script))("Range mes notes")
        assert until(lambda: sent)
        seen = sent[0]["text"]
    else:   # the companion starts it with the environment it was given
        runner = tmp_path / "companion"
        runner.write_text(f"#!/bin/sh\n'{script}' > '{said}.part' && mv '{said}.part' '{said}'\n")
        runner.chmod(0o755)
        monkeypatch.setattr(companion_setup, "installed", lambda platform: True)
        monkeypatch.setattr(companion_setup, "command", lambda platform: [str(runner)])
        assert companion_setup.launch("linux") and until(said.exists)
        seen = said.read_text()
    assert json.loads(seen) == {"inherited": None, "of the profile": "AIza-of-the-profile", "proxy": "http://proxy.example:3128"}


@pytest.mark.parametrize("platform", ["linux", "win32", "darwin"])
def test_the_user_s_own_apps_get_no_key(keys, platform):
    given = []
    assert driver.open_app("Notes", platform=platform, run=lambda argv, **how: given.append(how["env"]), sleep=lambda s: None,
                           apps=lambda: {"notes": "org.example.Notes"}, which=lambda name: name)["ok"]
    assert given and not set(KEYS) & set(given[0])


def browser(tmp_path):
    """A program that writes down the address it was given and the names of its environment; and where."""
    script, said = tmp_path / "browser", tmp_path / "said"
    script.write_text(f"#!{sys.executable}\nimport json, os, sys\nfrom pathlib import Path\n"
                      f"Path({str(said)!r} + '.part').write_text(json.dumps([sys.argv[1:], sorted(os.environ)]))\nos.rename({str(said)!r} + '.part', {str(said)!r})\n")
    script.chmod(0o755)
    return script, said


@pytest.mark.skipif(sys.platform == "win32", reason="a script stands in for the browser")
def test_the_user_s_browser_gets_no_key(monkeypatch, tmp_path, keys):
    script, said = browser(tmp_path)
    monkeypatch.setenv("BROWSER", str(script))
    driver.open_address("https://exemple.fr/a?b=1&c=2")
    assert until(said.exists)
    asked, names = json.loads(said.read_text())
    assert asked == ["https://exemple.fr/a?b=1&c=2"] and not set(KEYS) & set(names)


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows opens an address with the program its registry names")
def test_what_windows_opens_an_address_with_gets_no_key(tmp_path, keys):
    """For real: a kind of address of this test's own, and the program that Windows starts for it."""
    import winreg
    script, said = browser(tmp_path)
    kind = f"talaria-test-{os.getpid()}"
    root = "Software\\Classes\\" + kind
    folders = [root, root + "\\shell", root + "\\shell\\open", root + "\\shell\\open\\command"]
    try:
        for folder, name, value in ((folders[0], "URL Protocol", ""), (folders[-1], "", f'"{sys.executable}" "{script}" "%1"')):
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, folder) as key:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        driver.open_address(kind + ":a?b=1&c=2")
        assert until(said.exists, 60)
    finally:
        for folder in reversed(folders):
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, folder)
    asked, names = json.loads(said.read_text())
    assert asked == [kind + ":a?b=1&c=2"] and "SYSTEMROOT" in names and not set(KEYS) & set(names)


def test_nothing_is_opened_from_the_process_that_holds_the_keys():
    here = Path(driver.__file__).parent
    assert not [(path.name, way) for path in here.rglob("*.py") for way in ("startfile", "import webbrowser", "webbrowser.open") if way in path.read_text("utf-8")]


def test_what_stays_behind_a_copy_on_linux_gets_no_key(monkeypatch, keys):
    """wl-copy and xclip stay for as long as what was copied can be pasted."""
    given = []
    monkeypatch.setattr(driver.sys, "platform", "linux")
    monkeypatch.setattr(driver.shutil, "which", lambda name: name)
    monkeypatch.setattr(driver.subprocess, "run", lambda argv, **how: given.append(how["env"]) or types.SimpleNamespace(returncode=0))
    assert driver._copy("café") and not set(KEYS) & set(given[0])


def test_the_mac_app_gets_no_key_whoever_opens_it(monkeypatch, tmp_path, keys):
    """macOS gives an app the environment of the `open` that starts it."""
    import asyncio
    given = []
    app = tmp_path / "Talaria Live.app"
    app.mkdir()

    def run(argv, **how):
        if argv[0] == "/usr/bin/open":
            given.append((how.get("env") or os.environ))
        return types.SimpleNamespace(returncode=1 if argv[0] == "/usr/bin/pgrep" else 0, stderr="", stdout="")
    page = page_backend(monkeypatch)
    page.steps = Steps()
    monkeypatch.setattr("subprocess.run", run)
    monkeypatch.setattr(commands.sys, "platform", "darwin")
    monkeypatch.setattr(errand, "APPS", (app,))
    errand.wake(lambda request: {"ok": True}, lambda s: None, platform="darwin")
    assert commands.build_app(str(tmp_path), open_after=True, out=lambda s: None, pause=lambda s: None) == 0
    page._build()

    async def process(*argv, **how):
        done = run(argv, **how)

        async def wait():
            return done.returncode
        return types.SimpleNamespace(wait=wait)

    async def answers(request, timeout=1.0):
        return {"ok": True}
    monkeypatch.setattr(page.asyncio, "create_subprocess_exec", process)
    page.installed, page.ask = lambda: Path(app), answers
    assert asyncio.run(page.launch())
    assert len(given) == 4 and [sorted(set(KEYS) & set(env)) for env in given] == [[]] * 4
