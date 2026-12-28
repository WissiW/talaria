"""The link between the Talaria page in Hermes Desktop and the Talaria Live app on this computer.

The app listens on a local socket that only this Mac user can open. These routes (behind Hermes's own sign-in)
pass it the page's buttons, and pass its state back. Nothing is stored and nothing leaves the Mac.
"""
from __future__ import annotations

import asyncio
import contextvars
import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

router = APIRouter()

HERE = Path(__file__).resolve().parent.parent


def _load(name: str) -> Any:
    """A module of the plugin, by its path: Hermes loads this file on its own, without its package."""
    import importlib.util  # noqa: PLC0415

    spec = importlib.util.spec_from_file_location(f"talaria_{name}", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


link = _load("link")
companion = _load("companion_setup")
steps = _load("setup_steps")
mac_app = _load("mac_app")
APPS = (Path.home() / "Applications" / "Talaria Live.app", Path("/Applications/Talaria Live.app"))
COMMANDS = frozenset({"start", "stop", "mic", "cancel", "guided", "place", "permissions", "say", "choose",
                      "history", "conversation", "forget", "install", "autostart", "update", "quit", "hello", "shortcut", "behind_shortcut"})
# They answer « not running » when the app is closed: pressing one is not a wish to open it.
QUIET = frozenset({"stop", "cancel", "mic", "say", "autostart", "quit", "hello", "shortcut", "behind_shortcut", "forget"})
LIMIT = 1 << 20  # one state line, with its recent items, stays far below


def installed() -> Optional[Path]:
    if sys.platform != "darwin":
        return companion.executable() if companion.installed() else None
    return next((path for path in APPS if path.exists()), None)


# The page's Install, one at a time: its step (hermes: Hermes's tools; driver: computer_use's driver; get: the Mac app, already
# built; tools: Apple's command line tools; app: the app itself, built here on a Mac), why it is built here although a ready one
# exists, what stopped it, and what is left to do by hand.
INSTALL: dict[str, Any] = {"task": None, "error": "", "step": "", "why": "", "note": ""}
UPDATE: dict[str, Any] = {"task": None, "error": ""}   # the page's Update, one at a time


def closed_state() -> dict[str, Any]:
    """What the page shows while the app is not running."""
    task = INSTALL["task"]
    supported = sys.platform == "darwin" or companion.target() is not None
    return {"running": False, "supported": supported, "platform": sys.platform, "installed": installed() is not None,
            "installing": bool(task and not task.done()), "install_error": INSTALL["error"],
            "install_step": INSTALL["step"], "install_note": INSTALL["note"], **({"install_why": INSTALL["why"]} if INSTALL["why"] else {}),
            **({"other_profile": its} if installed() and (its := link.other()) else {}),
            "mode": "idle", "phase": "idle", "items": [], **named_computer(), **opens_with(), **keys(), **updates(), **approvals(), **hands()}


NAME: dict[str, str] = {}


def named_computer() -> dict[str, str]:
    """`computer`: the name its owner gave it. Hermes may be linked to another computer: the page says whose Talaria it shows.
    Asked of the system once. No key: it has none."""
    if "computer" not in NAME:
        found = ""
        if sys.platform == "darwin":
            try:
                found = subprocess.run(["/usr/sbin/scutil", "--get", "ComputerName"], capture_output=True, text=True, timeout=2, check=False).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                pass
        NAME["computer"] = found or platform.node()
    return {"computer": NAME["computer"]} if NAME["computer"] else {}


def opens_with() -> dict[str, str]:
    """Whether Talaria opens with the computer: "on", "off", or "refused" in the system's settings. On Windows and Linux
    the system knows, app open or not; a Mac tells it to the app alone, whose state has it. No key: nothing to show."""
    now = companion.autostart_state() if sys.platform != "darwin" and installed() else ""
    return {"autostart": now} if now else {}


# The keys that call it, by the name each app keeps them under in its own settings.
KEYS = {(49, 4096): "ctrl+space", (49, 2048): "option+space", (49, 4608): "ctrl+shift+space",
        "Control+Space": "ctrl+space", "Control+Alt+Space": "ctrl+alt+space", "Control+Shift+Space": "ctrl+shift+space"}


def keys() -> dict[str, Any]:
    """The keys that call it: closed, the app cannot say them. "" for others, written by hand in its settings. `shortcuts`, empty:
    the desktop gives the keys itself (Wayland, as companion/main.js reads it), and none is sure to work."""
    if installed() is None:
        return {}
    mac = sys.platform == "darwin"
    if sys.platform == "linux" and (os.environ.get("XDG_SESSION_TYPE") == "wayland" or os.environ.get("WAYLAND_DISPLAY")):
        return {**named(mac), "shortcuts": []}
    return named(mac)


def named(mac: bool) -> dict[str, str]:
    try:
        kept = json.loads((link.support_dir(sys.platform) / ("settings.json" if mac else "companion/companion.json")).read_text(encoding="utf-8"))
        chosen = (kept.get("hotKeyCode", 49), kept.get("hotKeyModifiers", 4096)) if mac else kept.get("hotkey") or "Control+Space"
    except (OSError, ValueError, AttributeError):
        return {"keys": "ctrl+space"}
    return {"keys": KEYS.get(chosen, "")}


def plugin_version() -> str:
    """The version the app has to be, as brain.plugin_version. Read each time: an update of the plugin changes these files while Hermes runs."""
    import re  # noqa: PLC0415
    name, says = ("app/build.sh", r"CFBundleShortVersionString</key><string>([\d.]+)") if sys.platform == "darwin" else ("plugin.yaml", r"^version:\s*([\d.]+)")
    try:
        found = re.search(says, (HERE / name).read_text(encoding="utf-8"), re.M)
    except OSError:
        return ""
    return found.group(1) if found else ""


def updates(state: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """`update`: the version that waits, when the running app is older than the plugin; `updating`; `update_error`. No key: nothing
    to show."""
    def number(version: str) -> list[int]:
        return [int(part) for part in version.split(".") if part.isdigit()]
    task, mine, its = UPDATE["task"], plugin_version(), str((state or {}).get("version") or "")
    waiting = mine if its and number(mine) > number(its) else ""
    if its and not waiting:
        UPDATE["error"] = ""   # done since, from a terminal for example
    shown = {"update": waiting, "updating": bool(task and not task.done()), "update_error": UPDATE["error"]}
    return {key: value for key, value in shown.items() if value}


def tools_on() -> bool:
    """Hermes's computer_use and browser tools, as its settings list them now (turned on from a terminal, say)."""
    try:
        from hermes_cli.config import load_config  # noqa: PLC0415
        return {"computer_use", "browser"} <= set(load_config()["platform_toolsets"]["cli"])
    except Exception:  # nothing listed yet
        return False


def approvals() -> dict[str, str]:
    """Hermes's approval mode as it is now, read as commands.approvals_mode does: the app closed does not say it, and open, only
    when a request comes. No key: not known, and the page promises nothing."""
    try:
        from hermes_cli.config import load_config  # noqa: PLC0415
        mode = ((load_config() or {}).get("approvals") or {}).get("mode") or "manual"
    except Exception:
        return {}
    return {"approvals": mode if mode in ("manual", "smart", "off") else "manual"}


def hands() -> dict[str, Any]:
    """Windows and Linux: the lines Hermes's settings still lack to let Talaria use the mouse and the keyboard, `of` how many. Only read.
    No key: Hermes asks nothing, or nobody knows."""
    missing = steps.hands_missing() if sys.platform != "darwin" else None
    return {} if missing is None else {"hands": {"missing": missing, "of": len(steps.HANDS)}}


def with_note(state: dict[str, Any]) -> dict[str, Any]:
    """The running app knows nothing of its install: what is left to do by hand goes with its state."""
    return {**state, **named_computer(), **opens_with(), **updates(state), **approvals(), **hands(), **({"install_note": INSTALL["note"]} if INSTALL["note"] else {})}


async def install() -> dict[str, Any]:
    """The page's "Install" button, everything in one press (as `hermes talaria app --open` on a first install):
    Hermes's tools, the driver the system needs, then the app, opened. In the background; the page follows it through its
    state."""
    if installed() is not None:
        return {"ok": True, "state": closed_state()}
    task = INSTALL["task"]
    if task is None or task.done():
        INSTALL.update(error="", step="hermes", why="", note="")
        INSTALL["task"] = asyncio.get_running_loop().run_in_executor(None, contextvars.copy_context().run, _build)   # the profile that asks, there too
    return {"ok": True, "state": closed_state()}


def _build() -> None:
    """This file is loaded on its own by Hermes: it runs the steps and the build script itself rather than
    importing the plugin's commands."""
    cli = steps.hermes()
    if not steps.enable_tools(cli):  # the app works without them; Hermes conversations need them
        INSTALL["note"] = "setup"
    if sys.platform != "darwin":
        INSTALL["step"] = "driver"
        if not steps.install_driver(cli):
            INSTALL["error"] = "driver"
            return
        INSTALL["step"] = "app"
        done = companion.install(cli)
        if not done.get("ok"):
            INSTALL["error"] = str(done.get("error") or "install failed")
        return
    done = mac_app.install(APPS[0].parent, cli, support=link.support_dir("darwin"), env=companion.own_environment(),
                           on_get=lambda: INSTALL.update(step="get"))
    if done["ok"] or _built_here(cli, done):
        link.attach()
        subprocess.run(["/usr/bin/open", "-g", str(APPS[0]), "--args", "--installed"], check=False, env=companion.own_environment())


def _built_here(cli: str, ready: dict[str, Any]) -> bool:
    """The Mac app built from its sources, when none is ready for them or it did not come. Without Apple's tools, a ready one that
    did not come is tried again: their window would only add a longer download to the one that failed."""
    why = ready["error"]
    if why in mac_app.FINAL or why and not steps.apple_tools_ready():
        INSTALL["error"] = ready["detail"] if why == "failed" else why
        return False
    INSTALL["why"] = why
    if not steps.apple_tools_ready():
        INSTALL["step"] = "tools"   # Apple's window is open: the user confirms it there, the rest follows by itself
        if not steps.get_apple_tools():
            INSTALL["error"] = "no_tools"
            return False
    INSTALL["step"] = "app"
    script = HERE / "app" / "build.sh"
    if not script.exists():
        INSTALL["error"] = "unsupported"
        return False
    try:
        done = subprocess.run(["/bin/bash", str(script), str(APPS[0].parent), cli],
                              check=False, capture_output=True, text=True, timeout=45 * 60, env=companion.own_environment())   # twenty on a slow Intel
    except (OSError, subprocess.TimeoutExpired) as exc:
        INSTALL["error"] = str(exc)[:300]
        return False
    if done.returncode != 0:
        INSTALL["error"] = failure(done.stderr) or "build failed"
    return done.returncode == 0


def failure(*said: str) -> str:
    """Why a build failed: Apple's tools when they are missing, else its own words, the line that names the error first."""
    if sys.platform == "darwin" and not steps.apple_tools_ready():
        return "no_tools"
    return _words(*said)


def _words(*said: str) -> str:
    lines = next(([line.strip() for line in text.splitlines() if line.strip()] for text in said if text.strip()), [""])
    return next((line for line in reversed(lines) if "error:" in line), lines[-1])[-300:]


async def update() -> dict[str, Any]:
    """The page's "Update" button: `hermes talaria app`, in the background. Not the steps of an install, which turn Hermes's
    tools on: an update leaves Hermes's settings alone. It waits by itself for the end of a session."""
    if installed() is None:
        return {"ok": False, "error": "not_installed", "state": closed_state()}
    if UPDATE["task"] is None or UPDATE["task"].done():
        UPDATE["error"] = ""
        UPDATE["task"] = asyncio.get_running_loop().run_in_executor(None, contextvars.copy_context().run, _update)
    return {"ok": True, "state": await state()}


def _update() -> None:
    try:
        # --open: the page says it opens again, and it may have been closed when the button was pressed.
        done = subprocess.run(companion.hermes_command(["talaria", "app", "--open"], steps.hermes()), check=False, capture_output=True,
                              stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", env=companion.own_environment(),
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as exc:
        UPDATE["error"] = str(exc)[:300]
        return
    if why := {code: error for error, code in mac_app.STOPPED.items()}.get(done.returncode):   # the Mac app, already built
        UPDATE["error"] = _words(done.stderr) or why if why == "failed" else why
    elif done.returncode != 0:
        # The Mac's compiler speaks on stderr, and what the command says after it is no reason; elsewhere the reason is that command's.
        UPDATE["error"] = failure(*([done.stderr] if sys.platform == "darwin" else [done.stdout, done.stderr])) or "failed"


async def ask(request: dict[str, Any], timeout: float = 4.0) -> Optional[dict[str, Any]]:
    """One command, one answer; None when the app is not running. Told, it may answer too late: « no_answer », and what it was
    told is never told again."""
    writer = None
    try:
        reader, writer, extra = await link.connect(timeout)
        writer.write(json.dumps({**request, **extra}).encode() + b"\n")
        await writer.drain()
        try:
            line = await asyncio.wait_for(reader.readline(), timeout)
        except asyncio.TimeoutError:
            return {"ok": False, "error": "no_answer"}
        return json.loads(line) if line else None
    except (OSError, asyncio.TimeoutError, ValueError):
        return None
    finally:
        if writer is not None:
            writer.close()


async def launch() -> bool:
    """Opens the app in the background and waits until it answers."""
    app = installed()
    if app is None:
        return False
    if sys.platform == "darwin":
        # Opened while it runs, it takes it for its shortcut: the microphone opens, or the session ends.
        looks = await asyncio.create_subprocess_exec(*companion.mac_app_runs(), stdout=asyncio.subprocess.DEVNULL)
        if await looks.wait() != 0:
            process = await asyncio.create_subprocess_exec("/usr/bin/open", "-g", str(app), env=companion.own_environment())   # the app gets that of `open`
            await process.wait()
    else:
        companion.launch()
    for _ in range(60):
        if (answer := await ask({"cmd": "state"}, timeout=1.0)) and answer.get("ok"):
            return True
        await asyncio.sleep(0.25)
    return False


class Command(BaseModel):
    cmd: str
    text: str = Field(default="", max_length=4000)
    which: str = Field(default="", max_length=40)


@router.get("/state")
async def state() -> dict[str, Any]:
    if INSTALL["note"] and tools_on():
        INSTALL["note"] = ""
    answer = await ask({"cmd": "state"})
    return with_note(answer["state"]) if answer and answer.get("ok") else closed_state()


@router.post("/command")
async def command(body: Command) -> dict[str, Any]:
    if body.cmd not in COMMANDS:
        raise HTTPException(400, "unknown command")
    if body.cmd == "install":
        return await install()
    if body.cmd == "update":
        return await update()   # which also attaches the app to this profile
    if link.other():
        return {"ok": False, "error": "other_profile", "state": closed_state()}
    if body.cmd == "autostart":
        if body.which not in ("on", "off"):
            raise HTTPException(400, "on or off")
        if sys.platform != "darwin" and installed():  # the system's to keep: the app need not run
            companion.autostart(enable=body.which == "on")
            return {"ok": True, "state": await state()}
    request = {"cmd": body.cmd, "text": body.text, "which": body.which}
    answer = await ask(request)
    if answer is None:
        if installed() is None and body.cmd not in {"stop", "cancel", "mic", "say"}:
            return {"ok": False, "error": "not_installed", "state": closed_state()}
        if body.cmd in QUIET:
            return {"ok": False, "error": "not_running", "state": closed_state()}
        answer = await ask(request) if await launch() else None
    if body.cmd == "quit" and answer and answer.get("ok"):
        return {"ok": True, "state": closed_state()}
    if answer and answer.get("state"):
        answer["state"] = with_note(answer["state"])
    return answer or {"ok": False, "error": "not_running", "state": closed_state()}


@router.websocket("/events")
async def events(socket: WebSocket) -> None:
    """The app's state at each change, for as long as a page listens."""
    await socket.accept()
    gone = asyncio.create_task(_until_gone(socket))
    feed = asyncio.create_task(_feed(socket))
    try:
        await asyncio.wait({gone, feed}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in (gone, feed):
            task.cancel()
        await asyncio.gather(gone, feed, return_exceptions=True)


async def _until_gone(socket: WebSocket) -> None:
    try:
        while True:
            await socket.receive()
    except (WebSocketDisconnect, RuntimeError):
        return


async def _feed(socket: WebSocket) -> None:
    told: Any = None   # where an install was when the page was last sent the closed app's state
    while True:
        writer = None
        try:
            reader, writer, extra = await link.connect(4.0)
            writer.write(json.dumps({"cmd": "watch", **extra}).encode() + b"\n")
            await writer.drain()
            while line := await reader.readline():
                told = None
                await socket.send_text(json.dumps(with_note(json.loads(line))))
        except (OSError, ValueError):
            pass  # the app is closed, or just quit
        finally:
            if writer is not None:
                writer.close()
        now = [*INSTALL.values(), INSTALL["task"] is not None and INSTALL["task"].done()]
        if now != told:
            await socket.send_text(json.dumps(closed_state()))
            told = now
        await asyncio.sleep(1.5)
