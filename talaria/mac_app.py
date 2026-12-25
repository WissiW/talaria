"""Talaria Live on a Mac, already built: taken from this repository's release on GitHub, checked, put in place.

Standalone, with no import from the package: the page's backend loads this file by its path.

GitHub builds that app from the sources of this folder (`.github/workflows/mac-app.yml`), and `app/prebuilt.json` says which
sources gave it, its size and its SHA-256. It is taken only when the sources here are those very ones; otherwise the app is
built on this Mac by `app/build.sh`, as is one that did not come as expected. Nothing here calls a tool of Apple's developer
tools: on a Mac without them, that alone would open Apple's installer window.
"""
from __future__ import annotations

import ctypes
import hashlib
import http.client
import io
import json
import os
import platform
import re
import stat
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Optional

APP = Path(__file__).resolve().parent / "app"
RELEASES = "https://github.com/otsoa-dubief/talaria/releases/download"   # written here, never read from prebuilt.json
ARCHIVE = "Talaria-Live-mac.zip"
NAME = "Talaria Live.app"
PROGRAM = f"{NAME}/Contents/MacOS/TalariaLive"
FILES = (PROGRAM, f"{NAME}/Contents/Info.plist", f"{NAME}/Contents/Resources/Talaria.icns", f"{NAME}/Contents/_CodeSignature/CodeResources",
         *(f"{NAME}/Contents/Resources/{language}.lproj/InfoPlist.strings" for language in ("de", "es", "fr")))
LIMIT = 100 << 20   # unpacked; the app is five times smaller
PATIENCE = 10 * 60  # seconds for the whole download: 7 MB on a very slow line
MACOS_14 = 23       # its Darwin: what the app asks for (LSMinimumSystemVersion)

# What stopped it, and the exit code of `hermes talaria app` that tells the page. "" is no failure: these sources have no ready app.
STOPPED = {"download": 21, "bad_download": 22, "quarantined": 23, "old_macos": 24, "failed": 25}
FINAL = ("old_macos", "failed")   # building the app here would not help


class Refused(Exception):
    def __init__(self, error: str, detail: str = "") -> None:
        super().__init__(error)
        self.error, self.detail = error, detail


def sources(app: Path) -> str:
    """One mark for all that `build.sh` reads, names included: one line for each file, in order."""
    read = [*(app / "Sources" / "TalariaLive").glob("[!.]*.swift"), app / "build.sh", app / "Talaria.icns"]
    lines = sorted(f"{path.relative_to(app).as_posix()} {hashlib.sha256(path.read_bytes()).hexdigest()}\n" for path in read)
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def ready() -> Optional[dict[str, Any]]:
    """The app these very sources gave; None when there is none."""
    try:
        said = json.loads((APP / "prebuilt.json").read_text(encoding="utf-8"))
        whole = (said["sources"] == sources(APP) and re.fullmatch(r"[0-9a-f]{64}", said["sha256"]) and isinstance(said["size"], int)
                 and said["cdhash"] and all(re.fullmatch(r"[0-9a-f]{40}", one) for one in said["cdhash"]))
        return said if whole else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def tag(mark: str) -> str:
    return f"app-{mark[:16]}"


# ── The download ──
class _OnlyGitHub(urllib.request.HTTPRedirectHandler):
    """github.com sends each file of a release to a host of githubusercontent.com. Anywhere else is not followed."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        to = urllib.parse.urlsplit(newurl)
        host = to.hostname or ""
        if to.scheme != "https" or host != "github.com" and not host.endswith(".githubusercontent.com"):
            raise urllib.error.URLError(f"sent to {to.scheme}://{host}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def opener(*more: Any) -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(_OnlyGitHub, *more)


_open = opener().open


def fetch(said: dict[str, Any], way: Optional[Callable[..., Any]] = None) -> bytes:
    """The archive, whole and the expected one."""
    try:
        with (way or _open)(f"{RELEASES}/{tag(said['sources'])}/{ARCHIVE}", timeout=20) as answer:
            data, until = b"", time.monotonic() + PATIENCE
            while part := answer.read1(min(1 << 16, said["size"] + 1 - len(data))):
                data += part
                if time.monotonic() > until:
                    raise TimeoutError("too slow")
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise Refused("download", str(exc)[:200]) from exc
    if len(data) < said["size"]:
        raise Refused("download", f"{len(data)} / {said['size']}")
    if len(data) > said["size"] or hashlib.sha256(data).hexdigest() != said["sha256"]:
        raise Refused("bad_download")
    return data


def unpack(data: bytes, folder: Path) -> Path:
    """The app's files and no other, each written under the name known here."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            held = archive.infolist()
            if sorted(entry.filename for entry in held) != sorted(FILES) or sum(entry.file_size for entry in held) > LIMIT \
                    or any(stat.S_ISLNK(entry.external_attr >> 16) for entry in held):
                raise Refused("bad_download")
            for name in FILES:
                path = folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(archive.read(name))
    except zipfile.BadZipFile as exc:
        raise Refused("bad_download") from exc
    (folder / PROGRAM).chmod(0o755)
    return folder / NAME


def _marked(app: Path) -> bool:
    """macOS's mark of a file from the internet: a program that asks for it puts it on all it writes, and the Python it runs does
    too. An app that has it does not open; the mark is macOS's to take off, not ours."""
    read = ctypes.CDLL(None).getxattr
    read.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
    read.restype = ctypes.c_ssize_t
    return any(read(os.fsencode(path), b"com.apple.quarantine", None, 0, 0, 1) >= 0 for path in (app, *app.rglob("*")))


def genuine(app: Path, said: dict[str, Any], ran: Callable[[list[str]], bool]) -> bool:
    """Signed as the one that was published, for each processor, and unchanged since: codesign alone accepts a changed app signed again."""
    wanted = " or ".join(f'cdhash H"{one}"' for one in said["cdhash"])
    return ran(["/usr/bin/codesign", "--verify", "--deep", "--strict", f"-R={wanted}", str(app)])


# ── In place ──
def install(dest: Path, hermes: str, *, support: Path, env: dict[str, str], leave: Callable[[], Any] = lambda: None,
            on_get: Callable[[], Any] = lambda: None, run: Optional[Callable[..., Any]] = None) -> dict[str, Any]:
    """Puts the ready app in `dest`. {"ok": True}, `same` when it was there already; or the `error` that stopped it (STOPPED, or "": build it here) and its `detail`; then
    nothing was replaced. `support`: where the app keeps its settings. `leave`: tells the copy that runs it is about to be
    replaced, once everything is checked. `on_get`: the download starts."""
    def ran(argv: list[str]) -> bool:
        return (run or subprocess.run)(argv, check=False, capture_output=True, stdin=subprocess.DEVNULL, env=env).returncode == 0
    try:
        return {"ok": True, "same": not _install(dest, hermes, support, ran, leave, on_get)}
    except Refused as why:
        return {"ok": False, "error": why.error, "detail": why.detail}
    except Exception as exc:  # noqa: BLE001 - a full disk, a folder that cannot be written: said, whatever it is
        return {"ok": False, "error": "failed", "detail": str(exc)[:300] or type(exc).__name__}


def _install(dest: Path, hermes: str, support: Path, ran: Callable[[list[str]], bool], leave: Callable[[], Any], on_get: Callable[[], Any]) -> bool:
    """False when there is nothing to replace."""
    said = ready()
    # A developer's own certificate (see build.sh) keeps macOS's permissions from one build to the next: this app would lose them.
    if said is None or ran(["/usr/bin/security", "find-certificate", "-c", "Talaria Live Local Signing"]):
        raise Refused("")
    if int(platform.release().split(".")[0]) < MACOS_14:
        raise Refused("old_macos")
    app = dest / NAME

    def there() -> bool:   # this very one, that opens
        return all((dest / name).is_file() for name in FILES) and os.access(dest / PROGRAM, os.X_OK) and not _marked(app) and genuine(app, said, ran)
    if there():
        return False
    on_get()
    data = fetch(said)
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".talaria-", dir=dest, ignore_cleanup_errors=True) as scratch:
        fresh, old = unpack(data, Path(scratch)), Path(scratch) / "old"
        if _marked(fresh):
            raise Refused("quarantined")
        if not genuine(fresh, said, ran):
            raise Refused("bad_download")
        kept = support / "settings.json"
        if hermes and not kept.exists():   # where Hermes is, as build.sh writes it
            support.mkdir(parents=True, exist_ok=True)
            kept.write_text(json.dumps({"hermesPath": hermes}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        replaced = os.path.lexists(app)
        if replaced:
            leave()
        try:
            if replaced:
                app.rename(old)
            fresh.rename(app)
        except BaseException as why:   # Ctrl-C too: there is always an app
            if os.path.lexists(old) and not os.path.lexists(app):
                old.rename(app)
            if isinstance(why, OSError) and there():   # another install, at the same time, has just put it
                return False
            raise
    return True
