"""What a first install needs besides the app, done by one button (Install, on the Talaria page in Hermes) or one
command (`hermes talaria app`): Hermes's computer_use and browser tools turned on; on Windows and Linux the driver
computer_use acts through (Hermes installs its own pinned one); on a Mac that has to build the app, because none is ready
for its sources (mac_app.py), Apple's command line tools (Apple's own installer window, no password).

Standalone, with no import from the package: the page's backend loads this file by its path.
"""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

TOOLSETS = ["tools", "enable", "computer_use", "browser"]
# Windows and Linux: what Hermes's `command_allowlist` holds when it lets Talaria make each of its gestures (tools/computer_use/tool.py).
HANDS = tuple(f"cua:{action}:background" for action in ("click", "double_click", "right_click", "type", "key", "scroll", "drag"))
APPLE_TOOLS_WAIT = 45 * 60   # Apple's installer downloads its tools: several minutes on a slow line

Runner = Callable[[Sequence[str], float], int]


def _companion() -> Any:
    spec = importlib.util.spec_from_file_location("talaria_companion_setup", Path(__file__).resolve().parent / "companion_setup.py")
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def run(argv: Sequence[str], timeout: float) -> int:
    """Its exit code; 1 when it cannot run or takes too long. Its output is not needed."""
    try:
        return subprocess.run(list(argv), check=False, capture_output=True, text=True, timeout=timeout, env=_companion().own_environment()).returncode
    except (OSError, subprocess.TimeoutExpired):
        return 1


def hermes() -> str:
    """The `hermes` command, also when the page's server was started without it on its PATH."""
    found = shutil.which("hermes")
    if found:
        return found
    for candidate in (Path.home() / ".local" / "bin" / "hermes", Path.home() / ".hermes" / "hermes-agent" / ".hermes" / "bin" / "hermes"):
        if candidate.exists():
            return str(candidate)
    return ""


def enable_tools(cli: str, runner: Runner = run) -> bool:
    """`hermes talaria setup --apply`: Hermes's computer_use and browser tools on, nothing else."""
    return bool(cli) and runner(_companion().hermes_command(TOOLSETS, cli), 120) == 0


def driver_ready(cli: str, runner: Runner = run) -> bool:
    return bool(cli) and runner(_companion().hermes_command(["computer-use", "status"], cli), 60) == 0


def install_driver(cli: str, runner: Runner = run) -> bool:
    """Windows and Linux: Talaria acts through Hermes's computer_use, whose driver Hermes installs and pins."""
    if driver_ready(cli, runner):
        return True
    if not cli:
        return False
    runner(_companion().hermes_command(["computer-use", "install"], cli), 900)
    return driver_ready(cli, runner)


def hands_missing() -> Optional[list[str]]:
    """Those of HANDS that Hermes does not have yet, as its settings are now. Only read: the person alone adds them. None when it needs none
    (its approvals are off), or when nobody knows: it then says so itself, at the first gesture."""
    try:
        from hermes_cli.config import load_config  # noqa: PLC0415 - no public reader for core settings yet (#3)
        config = load_config() or {}
        if (config.get("approvals") or {}).get("mode") in ("off", False):   # YAML reads a bare « off » as a no
            return None
        return [line for line in HANDS if line not in (config.get("command_allowlist") or [])]
    except Exception:  # noqa: BLE001 - another Hermes
        return None


def apple_tools_ready(runner: Runner = run, developer: Optional[Callable[[], str]] = None) -> bool:
    """Apple's compiler is there. Read from the folder xcode-select names: running xcrun without the tools would
    open Apple's installer window by itself."""
    if developer is None:
        def developer() -> str:
            try:
                done = subprocess.run(["/usr/bin/xcode-select", "-p"], check=False, capture_output=True, text=True, timeout=20)
            except (OSError, subprocess.TimeoutExpired):
                return ""
            return done.stdout.strip() if done.returncode == 0 else ""
    folder = developer()
    if not folder:
        return False
    root = Path(folder)
    return (root / "usr" / "bin" / "swiftc").exists() \
        or (root / "Toolchains" / "XcodeDefault.xctoolchain" / "usr" / "bin" / "swiftc").exists()


def get_apple_tools(*, ready: Callable[[], bool] = apple_tools_ready, runner: Runner = run,
                    sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic,
                    wait: float = APPLE_TOOLS_WAIT, on_wait: Callable[[], None] = lambda: None) -> bool:
    """Opens Apple's installer window for its command line tools, then waits until they are there."""
    if ready():
        return True
    runner(["/usr/bin/xcode-select", "--install"], 30)
    on_wait()
    end = clock() + wait
    while clock() < end:
        sleep(5)
        if ready():
            return True
    return False
