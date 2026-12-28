"""Where Talaria Live keeps its files on each system, and how the plugin talks to it.

Standalone on purpose (no relative import): the page's routes in Hermes load this file by its path.

- macOS: the Swift app, `~/Library/Application Support/Talaria`, a Unix socket only this user can open.
- Linux: the companion app, `$XDG_DATA_HOME/Talaria` (`~/.local/share/Talaria`), a Unix socket too.
- Windows: the companion app, `%APPDATA%\\Talaria`. Python has no Unix sockets there: the app listens on
  127.0.0.1 and writes the port and a random token in `link\\control.json`, a file only this user can read.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import socket
import sys
from pathlib import Path
from typing import Any, Optional

LIMIT = 1 << 20


def windows_path(value: str) -> str:
    """Git Bash's "/c/Users/a" is "C:\\Users\\a" for a Windows program, which reads it as is as "C:\\c\\Users\\a"
    (seen on 21/12: the app looked for itself there). Any other value is left alone."""
    match = re.match(r"^/(?:cygdrive/)?([a-zA-Z])(?:/(.*))?$", value or "")
    if not match:
        return value
    return match.group(1).upper() + ":\\" + (match.group(2) or "").replace("/", "\\")


def support_dir(platform: str = sys.platform) -> Path:
    if os.environ.get("TALARIA_HOME"):  # tests: never the folder of the app in use
        return Path(os.environ["TALARIA_HOME"])
    if platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Talaria"
    if platform == "win32":
        return Path(windows_path(os.environ.get("APPDATA", "")) or Path.home() / "AppData" / "Roaming") / "Talaria"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "Talaria"


def profile() -> dict[str, str]:
    """The profile of Hermes that is served now: its folder, the key Hermes gives it, its name. Empty outside Hermes."""
    try:
        from hermes_constants import get_hermes_home, hermes_home_key, profile_name_for_home  # noqa: PLC0415
    except ImportError:
        return {}
    home = get_hermes_home()
    return {"home": str(home), "key": hermes_home_key(home), "name": profile_name_for_home(home) or ""}


def origin() -> dict[str, str]:
    """The profile the app belongs to, as the last install noted it (`first`: the first one ever). Empty before that."""
    try:
        return json.loads((support_dir() / "origin.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def attach() -> None:
    """The app is this profile's from its next start on."""
    if mine := profile():
        support_dir().mkdir(parents=True, exist_ok=True)
        (support_dir() / "origin.json").write_text(json.dumps({**mine, "first": origin().get("first") or mine["key"]}), encoding="utf-8")


def other() -> str:
    """The profile the app belongs to, when it is not the one that is served; empty otherwise."""
    mine = profile()
    its = origin() if mine else {}
    return (its.get("name") or its["home"]) if its and its["key"] != mine["key"] else ""


def endpoint(platform: str = sys.platform) -> dict[str, Any]:
    """The app's control link: a Unix socket, or (Windows) a local port with its token. Empty when unknown."""
    folder = support_dir(platform) / "link"
    if platform == "win32":
        try:
            found = json.loads((folder / "control.json").read_text(encoding="utf-8"))
            return {"kind": "tcp", "port": int(found["port"]), "token": str(found["token"])}
        except (OSError, ValueError, KeyError, TypeError):
            return {}
    return {"kind": "unix", "path": str(folder / "control.sock")}


def named() -> dict[str, str]:
    """What tells the app which profile asks."""
    return {"profile": mine["key"]} if (mine := profile()) else {}


def ask(request: dict[str, Any], timeout: float = 5.0, platform: str = sys.platform) -> Optional[dict[str, Any]]:
    """One command to the app, one answer; None when the app is not running. To another profile than the app's, it only says
    whether it is in use, and quits: what an install needs to attach it."""
    if request["cmd"] not in ("state", "quit") and other():
        return {"ok": False, "error": "other_profile"}
    where = endpoint(platform)
    if not where:
        return None
    request = {**named(), **request}
    try:
        if where["kind"] == "tcp":
            link = socket.create_connection(("127.0.0.1", where["port"]), timeout=timeout)
            request = {**request, "token": where["token"]}
        else:
            link = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)  # type: ignore[attr-defined]
            link.settimeout(timeout)
            link.connect(where["path"])
        with link:
            link.settimeout(timeout)
            link.sendall(json.dumps(request).encode() + b"\n")
            data = b""
            while not data.endswith(b"\n"):
                chunk = link.recv(65536)
                if not chunk:
                    break
                data += chunk
        return json.loads(data) if data else None
    except (OSError, ValueError):
        return None


async def connect(timeout: float = 4.0, platform: str = sys.platform) -> tuple[Any, Any, dict[str, Any]]:
    """(reader, writer, fields every request carries). Raises OSError when the app is not there, or is another profile's."""
    if other():
        raise OSError("other_profile")
    where = endpoint(platform)
    if not where:
        raise OSError("no link")
    if where["kind"] == "tcp":
        reader, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", where["port"], limit=LIMIT), timeout)
        return reader, writer, {**named(), "token": where["token"]}
    reader, writer = await asyncio.wait_for(asyncio.open_unix_connection(where["path"], limit=LIMIT), timeout)
    return reader, writer, named()


if __name__ == "__main__":  # one request, from the Mac app's build script
    ask(json.loads(sys.argv[1]))
