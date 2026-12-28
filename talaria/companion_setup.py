"""Talaria Live on Windows and Linux: installs and starts the companion app (capsule, ⌃ Space, voice).

Standalone on purpose (no relative import): the page's routes in Hermes load this file by its path.

The companion is a small Electron app shipped as plain files in the plugin (`companion/`). Electron itself is
downloaded once from its official GitHub release, at a pinned version whose SHA-256 is written below: a file that
does not match is thrown away. Everything lands in Talaria's own folder; nothing needs administrator rights.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import platform as _platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

ELECTRON = "44.12.1"
SHA256 = {
    "darwin-arm64": "9fa0d6cb2a4472492dc754281a99ea09912c82c8461d48ec668b88d983c14c9c",
    "darwin-x64": "f8a88ca427850466c5c0cd21b11cd15b6cc200d66160cfdb1318f6ab2a315c01",
    "linux-arm64": "c24e4356fe3a64b40ded46eeb0efd43e791942e9fd0582fb830f7ca31304e8d4",
    "linux-x64": "97c7a35af97228bdfedb7ccd312b197854618e9567b14b91a12f2b2b6c0e2037",
    "win32-arm64": "0d5bad6a0ff8911b540e983a5f7089b9913e0ddff74e5f6ad408b942c51ffd0f",
    "win32-x64": "e7c7e1232325701a3f942257cb1cd8f6d7bddd79b045fd381e6f64940084a2e0",
}
URL = "https://github.com/electron/electron/releases/download/v{v}/electron-v{v}-{target}.zip"
SOURCE = Path(__file__).resolve().parent / "companion"


def _link() -> Any:
    spec = importlib.util.spec_from_file_location("talaria_link", Path(__file__).resolve().parent / "link.py")
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def target(platform: str = sys.platform, machine: str = "") -> Optional[str]:
    machine = (machine or _platform.machine()).lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "x64" if machine in ("x86_64", "amd64", "x64") else ""
    system = {"win32": "win32", "darwin": "darwin"}.get(platform, "linux" if platform.startswith("linux") else "")
    name = f"{system}-{arch}"
    return name if system and arch and name in SHA256 else None


def home(platform: str = sys.platform) -> Path:
    return _link().support_dir(platform) / "companion"


def executable(platform: str = sys.platform) -> Path:
    base = home(platform) / "electron"
    if platform == "win32":
        return base / "electron.exe"
    if platform == "darwin":
        return base / "Electron.app" / "Contents" / "MacOS" / "Electron"
    return base / "electron"


def installed(platform: str = sys.platform) -> bool:
    return executable(platform).exists() and (home(platform) / "app" / "main.js").exists()


def no_sandbox(platform: str = sys.platform, read: Callable[[str], str] = lambda p: Path(p).read_text()) -> bool:
    """Chromium's sandbox needs user namespaces when its helper is not setuid root (an install without sudo).
    Ubuntu 24.04 and some others restrict them: then the app runs without it. It only ever loads its own files."""
    if not platform.startswith("linux"):
        return False
    for path, blocked in (("/proc/sys/kernel/apparmor_restrict_unprivileged_userns", "1"),
                          ("/proc/sys/kernel/unprivileged_userns_clone", "0"),
                          ("/proc/sys/user/max_user_namespaces", "0")):
        try:
            if read(path).strip() == blocked:
                return True
        except OSError:
            continue
    return False


def command(platform: str = sys.platform) -> list[str]:
    return [str(executable(platform)), *(["--no-sandbox"] if no_sandbox(platform) else []), str(home(platform) / "app")]


# What a program needs here, and what finds this Hermes; the Windows names are compared in capitals.
_PASSED = frozenset("""
    HOME PATH USER LOGNAME SHELL LANG LANGUAGE TZ TMPDIR TEMP TMP PYTHONUTF8 PYTHONIOENCODING BROWSER DEVELOPER_DIR
    DISPLAY WAYLAND_DISPLAY XAUTHORITY XMODIFIERS DESKTOP_SESSION DBUS_SESSION_BUS_ADDRESS AT_SPI_BUS_ADDRESS SSH_AUTH_SOCK
    ELECTRON_OZONE_PLATFORM_HINT LD_LIBRARY_PATH NIX_LD NIX_LD_LIBRARY_PATH
    SYSTEMROOT WINDIR SYSTEMDRIVE COMSPEC PATHEXT PSMODULEPATH OS APPDATA LOCALAPPDATA USERPROFILE USERNAME USERDOMAIN HOMEDRIVE HOMEPATH
    COMPUTERNAME PUBLIC PROGRAMDATA ALLUSERSPROFILE PROGRAMFILES PROGRAMFILES(X86) PROGRAMW6432 COMMONPROGRAMFILES COMMONPROGRAMFILES(X86)
    COMMONPROGRAMW6432 NUMBER_OF_PROCESSORS PROCESSOR_ARCHITECTURE
    HTTP_PROXY HTTPS_PROXY ALL_PROXY NO_PROXY SSL_CERT_FILE SSL_CERT_DIR REQUESTS_CA_BUNDLE CURL_CA_BUNDLE NODE_EXTRA_CA_CERTS HERMES_CA_BUNDLE
    HERMES_HOME HERMES_DATA_DIR_SUFFIX TALARIA_HOME TALARIA_LANG TALARIA_CAPTURE_MODE TALARIA_DEBUG
""".split())
_PASSED_KINDS = ("LC_", "XDG_", "GTK_", "GDK_", "QT_", "KDE_", "PULSE_", "PIPEWIRE_")
_SECRET = re.compile("KEY|TOKEN|SECRET|PASS|CREDENTIAL")


def mac_app_runs() -> list[str]:
    """The command that succeeds while this person's app runs on the Mac: on a shared one, someone else's is open too."""
    mine = str(getattr(os, "getuid", int)())  # none on Windows, where only the tests come here
    return ["/usr/bin/pgrep", "-U", mine, "-f", "Talaria Live.app/Contents/MacOS/TalariaLive"]


def own_environment() -> dict[str, str]:
    """What the programs we start get of this environment. Hermes loads all its profile's keys into it, and notes there what it
    granted for one conversation: neither goes on. A Hermes started from there reads its profile's keys itself: those of the
    profile that is served, which may not be the one this program was started with."""
    kept = {name: value for name, value in os.environ.items()
            if (known := name.upper()) in _PASSED or known.startswith(_PASSED_KINDS) and not _SECRET.search(known)}
    return {**kept, "HERMES_HOME": mine["home"]} if (mine := _link().profile()) else kept


def hermes_command(args: Sequence[str], cli: str = "hermes") -> list[str]:
    """Every `hermes` that Talaria starts, always with own_environment(). By its name: without one, Hermes follows the profile
    last chosen with `hermes profile use`."""
    name = _link().profile().get("name", "")
    return [cli, *(["-p", name] if re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", name) else []), *args]


def launch(platform: str = sys.platform, popen: Callable[..., Any] = subprocess.Popen) -> bool:
    """Starts the companion in the background (a second start only toggles the capsule: one instance)."""
    if not installed(platform):
        return False
    flags: dict[str, Any] = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL}
    if platform == "win32":
        flags["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        flags["start_new_session"] = True
    popen([*command(platform), "--background"], env=own_environment(), **flags)
    return True


def _download(url: str, dest: Path, expected: str, opener: Callable[..., Any]) -> None:
    digest = hashlib.sha256()
    with opener(url, timeout=60) as response, dest.open("wb") as out:
        while chunk := response.read(1 << 20):
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != expected:
        dest.unlink(missing_ok=True)
        raise ValueError("bad_checksum")


_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"  # Task Manager's own switch


def _run_value(path: str) -> Any:
    """Windows: what this user's registry holds for Talaria Live there; None without it."""
    try:
        import winreg  # noqa: PLC0415 - Windows only
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:  # type: ignore[attr-defined]
            return winreg.QueryValueEx(key, "TalariaLive")[0]  # type: ignore[attr-defined]
    except (ImportError, OSError):
        return None


def _entry() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "talaria-live.desktop"


def autostart_state(platform: str = sys.platform) -> str:
    """Whether Talaria opens with the computer, as the system has it now: "on", "off", or "refused" when the person
    turned it off in Windows's own settings. Empty on a Mac, where only the app can tell."""
    if platform == "win32":
        if _run_value(_RUN) is None:
            return "off"
        kept = _run_value(_APPROVED)
        return "refused" if isinstance(kept, bytes) and kept and kept[0] & 1 else "on"
    if platform.startswith("linux"):
        try:
            entry = _entry().read_text(encoding="utf-8")
        except OSError:
            return "off"
        return "off" if "Hidden=true" in entry or "X-GNOME-Autostart-enabled=false" in entry else "on"
    return ""


def autostart(platform: str = sys.platform, *, enable: bool = True,
              run: Callable[..., Any] = subprocess.run) -> None:
    """Starts with the session, like the Mac app (Linux: XDG autostart; Windows: the user's Run key). Asked by the person,
    or by a first install: an earlier no in Windows's settings goes."""
    argv = command(platform) + ["--background"]
    if platform == "win32":
        quiet: dict[str, Any] = {"check": False, "capture_output": True, "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
        if enable:
            line = " ".join(f'"{part}"' for part in argv)
            run(["reg", "add", "HKCU\\" + _RUN, "/v", "TalariaLive", "/t", "REG_SZ", "/d", line, "/f"], **quiet)
            run(["reg", "delete", "HKCU\\" + _APPROVED, "/v", "TalariaLive", "/f"], **quiet)
        else:
            run(["reg", "delete", "HKCU\\" + _RUN, "/v", "TalariaLive", "/f"], **quiet)
        return
    if platform.startswith("linux"):
        entry = _entry()
        if not enable:
            entry.unlink(missing_ok=True)
            return
        entry.parent.mkdir(parents=True, exist_ok=True)
        quoted = " ".join('"' + part.replace('"', '\\"') + '"' for part in argv)
        entry.write_text("[Desktop Entry]\nType=Application\nName=Talaria Live\nExec=" + quoted +
                         "\nNoDisplay=true\nX-GNOME-Autostart-enabled=true\n", encoding="utf-8")


def _quit(ask: Callable[[dict[str, Any]], Any], sleep: Callable[[float], None]) -> tuple[bool, bool]:
    """(was running, is closed now). Left open, the app keeps the old version and its brain until the session ends."""
    if (now := ask({"cmd": "state"})) is None:
        return False, True
    while now and (now.get("busy") or (now.get("state") or {}).get("phase", "idle") != "idle"):   # never in the middle of a session
        sleep(1.0)
        now = ask({"cmd": "state"})
    ask({"cmd": "quit"})
    for _ in range(40):
        sleep(0.25)
        if ask({"cmd": "state"}) is None:
            sleep(1.0)  # its link closes first, the program a moment later: a new one started now would only wake it
            return True, True
    return True, False


def _set_aside(folder: Path, dest: Path, sleep: Callable[[float], None]) -> bool:
    """Moves the old program away, whole or not at all: Windows refuses while one of its files is in use."""
    for _ in range(20):
        try:
            if folder.exists():
                folder.rename(dest)
            return True
        except OSError:
            sleep(0.5)
    return False


def install(hermes: str = "", *, platform: str = sys.platform, machine: str = "",
            opener: Callable[..., Any] = urllib.request.urlopen, start: bool = True,
            run: Callable[..., Any] = subprocess.run, popen: Callable[..., Any] = subprocess.Popen,
            ask: Optional[Callable[[dict[str, Any]], Any]] = None,
            sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Downloads Electron (pinned, checked), copies the companion, remembers Hermes's path, starts it."""
    name = target(platform, machine)
    if name is None:
        return {"ok": False, "error": "unsupported"}
    if not (SOURCE / "main.js").exists():
        return {"ok": False, "error": "missing_sources"}
    base = home(platform)
    config = base / "companion.json"
    first = not config.exists()  # it comes after the app's files, and stays when an update of them is cut half way
    base.mkdir(parents=True, exist_ok=True)
    electron = base / "electron"
    stamp = electron / ".talaria-version"
    up_to_date = executable(platform).exists() and stamp.exists() and stamp.read_text().strip() == f"{ELECTRON}-{name}"
    with tempfile.TemporaryDirectory(dir=base, ignore_cleanup_errors=True) as scratch:
        fresh = Path(scratch) / "electron"
        if not up_to_date:
            archive = Path(scratch) / "electron.zip"
            try:
                _download(URL.format(v=ELECTRON, target=name), archive, SHA256[name], opener)
            except ValueError:
                return {"ok": False, "error": "bad_checksum"}
            except OSError as exc:
                return {"ok": False, "error": "download", "detail": str(exc)[:200]}
            with zipfile.ZipFile(archive) as zipped:
                zipped.extractall(fresh)
            if platform != "win32":  # zipfile drops the executable bits
                for path in fresh.rglob("*"):
                    if path.is_file() and (path.name in ("electron", "Electron", "chrome-sandbox", "chrome_crashpad_handler")
                                           or path.suffix in (".so", ".dylib") or "MacOS" in path.parts):
                        path.chmod(0o755)
        was_open, closed = _quit(ask or (lambda request: _link().ask(request, timeout=2.0, platform=platform)), sleep)
        if not closed or not up_to_date and not _set_aside(electron, Path(scratch) / "old", sleep):
            return {"ok": False, "error": "still_open"}
        if not up_to_date:
            shutil.move(str(fresh), str(electron))
            stamp.write_text(f"{ELECTRON}-{name}")
    app = base / "app"
    shutil.rmtree(app, ignore_errors=True)
    shutil.copytree(SOURCE, app, ignore=shutil.ignore_patterns("node_modules", "test", "*.test.js"))
    current: dict[str, Any] = {}
    try:
        current = json.loads(config.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    found = hermes or current.get("hermes") or shutil.which("hermes") or "hermes"
    current["hermes"] = _link().windows_path(found) if platform == "win32" else found
    config.write_text(json.dumps(current, indent=1), encoding="utf-8")
    if platform != "darwin" and (first or autostart_state(platform) == "on"):  # an update never puts back what was removed
        autostart(platform, run=run)
    _link().attach()
    if start or was_open:
        launch(platform, popen=popen)
    return {"ok": True, "electron": ELECTRON, "target": name, "home": str(base), "restarted": was_open,
            "hotkey": str(current.get("hotkey") or "")}


def remove(platform: str = sys.platform, run: Callable[..., Any] = subprocess.run) -> None:
    autostart(platform, enable=False, run=run)
    shutil.rmtree(home(platform), ignore_errors=True)
