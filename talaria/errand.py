"""talaria_do: the agent of a Hermes conversation hands an on-screen errand to Talaria Live.

Talaria Live does it with its own fast hands (it reads the front window's controls, opens apps, types, clicks) and
shows it in its capsule; the answer and the steps come back here, so they stay in the conversation. Measured on one
errand (Calculator, 2026-12-20): 6 s this way, 41 s through computer_use captures and clicks.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional

from . import companion_setup, link
from .context import NO_SCREEN
from .safety import covered   # what goes back is read by the agent's model

APPS = (Path.home() / "Applications" / "Talaria Live.app", Path("/Applications/Talaria Live.app"))
LIMIT_SECONDS = 180.0

Ask = Callable[[dict[str, Any]], Optional[dict[str, Any]]]


def ask(request: dict[str, Any], timeout: float = 5.0) -> Optional[dict[str, Any]]:
    """One command to the app, one answer; None when the app is not running (macOS, Windows, Linux)."""
    return link.ask(request, timeout=timeout)


def wake(ask: Ask, sleep: Callable[[float], None], platform: str = sys.platform) -> bool:
    """Opens the app in the background if it is installed, and waits until it answers."""
    if platform == "darwin":
        app = next((path for path in APPS if path.exists()), None)
        if app is None:
            return False
        # Opened while it runs, it takes it for its shortcut: the microphone opens, or the session ends.
        if subprocess.run(companion_setup.mac_app_runs(), stdout=subprocess.DEVNULL).returncode != 0:
            subprocess.run(["/usr/bin/open", "-g", str(app)], check=False, env=companion_setup.own_environment())   # the app gets that of `open`
    elif not companion_setup.launch(platform):
        return False
    for _ in range(60):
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
    if platform != "darwin" and not platform.startswith("linux") and platform != "win32":
        return json.dumps({"ok": False, "error": "Talaria Live runs on macOS, Windows and Linux only; use computer_use here."})
    if its := link.other():
        return json.dumps({"ok": False, "error": f"Talaria Live belongs to another profile of Hermes, « {its} ». The user can attach it to this one "
                                                  "from the Talaria page in Hermes. Use computer_use instead."})
    if ask({"cmd": "state"}) is None and not wake(ask, sleep):
        return json.dumps({"ok": False, "error": "The Talaria Live app is not running and could not be opened "
                                                  "(install it from the Talaria page in Hermes, or hermes talaria app --open). Use computer_use instead."})
    started = ask({"cmd": "errand", "text": task})
    if not started or not started.get("ok"):
        why = (started or {}).get("error") or "no answer"
        if why == "behind":
            return json.dumps({"ok": False, "error": NO_SCREEN})
        return json.dumps({"ok": False, "error": f"Talaria Live did not take the errand ({why}). Use computer_use instead."})
    errand = started["id"]
    begun = seen = clock()
    asking = False
    steps: list[str] = []

    def cut_short(**out: Any) -> str:
        """Ended without its answer: what was already done on screen goes back too, else the agent would do it twice."""
        if steps:
            out.update(steps=steps, note="Already done on screen, unless marked failed or unfinished (the next one may have started): "
                                         "do not repeat them, look at the screen first.")
        return json.dumps(covered({"ok": False, **out}), ensure_ascii=False)

    while True:
        if interrupted():
            ask({"cmd": "errand_cancel", "which": errand})
            return cut_short(stopped="stopped_by_user", detail="The user stopped; say where things stand.")
        now = clock()
        if asking:   # a question waits for the user, not the errand
            begun += now - seen
        seen = now
        if now - begun > limit:
            ask({"cmd": "errand_cancel", "which": errand})
            return cut_short(error=f"No answer after {int(limit)} s; the errand was cancelled.")
        answer = ask({"cmd": "errand_result", "which": errand})
        if answer is None:
            return cut_short(error="Talaria Live stopped answering (closed or restarted).")
        steps = answer.get("steps") or steps
        asking = bool(answer.get("asking"))
        if answer.get("failed"):  # the session ended first: its reason is not an answer
            return cut_short(error=f"Talaria Live stopped before the end: {answer.get('text') or 'closed'}")
        if answer.get("done") and answer.get("ended"):
            return json.dumps({"ok": True, "done": False, "needs_yes": True, **covered({"answer": answer.get("text") or "", "steps": steps}),
                               "note": "Not done: it needed the user's yes on their screen, and they did not give it. Do not do it "
                                       "another way and do not hand it over again: tell them it waits for their yes."}, ensure_ascii=False)
        if answer.get("done"):
            return json.dumps({"ok": True, **covered({"answer": answer.get("text") or "", "steps": answer.get("steps") or []}),
                               "seconds": round(clock() - begun, 1)}, ensure_ascii=False)
        sleep(0.2)
