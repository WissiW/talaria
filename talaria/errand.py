"""talaria_do: the agent of a Hermes conversation hands an on-screen errand to Talaria Live.

Talaria Live does it with its own fast hands (it reads the front window's controls, opens apps, types, clicks) and
shows it in its capsule; the answer and the steps come back here, so they stay in the conversation. Measured on one
errand (Calculator, 2026-12-20): 6 s this way, 41 s through computer_use captures and clicks.
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional

SOCKET = Path.home() / "Library" / "Application Support" / "Talaria" / "link" / "control.sock"
APPS = (Path.home() / "Applications" / "Talaria Live.app", Path("/Applications/Talaria Live.app"))
LIMIT_SECONDS = 180.0

Ask = Callable[[dict[str, Any]], Optional[dict[str, Any]]]


def ask(request: dict[str, Any], timeout: float = 5.0, path: Path = SOCKET) -> Optional[dict[str, Any]]:
    """One command to the app, one answer; None when the app is not running."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as link:
            link.settimeout(timeout)
            link.connect(str(path))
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


def wake(ask: Ask, sleep: Callable[[float], None]) -> bool:
    """Opens the app in the background if it is installed, and waits until it answers."""
    app = next((path for path in APPS if path.exists()), None)
    if app is None:
        return False
    subprocess.run(["/usr/bin/open", "-g", str(app)], check=False)
    for _ in range(40):
        if ask({"cmd": "state"}):
            return True
        sleep(0.25)
    return False


def run_errand(task: str, *, interrupted: Callable[[], bool], ask: Ask = ask,
               sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic,
               limit: float = LIMIT_SECONDS, platform: str = sys.platform,
               wake: Callable[[Ask, Callable[[float], None]], bool] = wake) -> str:
    task = (task or "").strip()
    if not task:
        return json.dumps({"ok": False, "error": "task is empty: say what to do on the screen"})
    if platform != "darwin":
        return json.dumps({"ok": False, "error": "Talaria Live runs on macOS only; use computer_use here."})
    if ask({"cmd": "state"}) is None and not wake(ask, sleep):
        return json.dumps({"ok": False, "error": "The Talaria Live app is not running and could not be opened "
                                                  "(hermes talaria app --open builds it). Use computer_use instead."})
    started = ask({"cmd": "errand", "text": task})
    if not started or not started.get("ok"):
        why = (started or {}).get("error") or "no answer"
        return json.dumps({"ok": False, "error": f"Talaria Live did not take the errand ({why}). Use computer_use instead."})
    errand = started["id"]
    begun = clock()
    while True:
        if interrupted():
            ask({"cmd": "errand_cancel", "which": errand})
            return json.dumps({"ok": False, "stopped": "stopped_by_user", "detail": "The user stopped; say where things stand."})
        if clock() - begun > limit:
            ask({"cmd": "errand_cancel", "which": errand})
            return json.dumps({"ok": False, "error": f"No answer after {int(limit)} s; the errand was cancelled."})
        answer = ask({"cmd": "errand_result", "which": errand})
        if answer is None:
            return json.dumps({"ok": False, "error": "Talaria Live stopped answering (closed or restarted)."})
        if answer.get("done"):
            return json.dumps({"ok": True, "answer": answer.get("text") or "", "steps": answer.get("steps") or [],
                               "seconds": round(clock() - begun, 1)}, ensure_ascii=False)
        sleep(0.2)
