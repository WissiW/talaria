"""Regression tests: warm pre-warms the computer_use daemon (and retries an empty app cache) safely."""
from __future__ import annotations

import json
import queue
import threading
import time
from types import SimpleNamespace as NS
from typing import Any

from talaria import brain, driver as driver_mod
from talaria.driver import Driver
from talaria.safety import Policy


def _ax(app: str = "Settings", title: str = "Settings") -> str:
    return (
        f"capture mode=ax 1000x500 app={app} window='{title}'\n"
        "1 interactable element(s):\n"
        "  #1 button 'OK' @ (10, 10, 80, 30)\n"
    )


def _serve_warm(monkeypatch, drv: Any, messages: list[dict[str, Any]], wait_for) -> None:
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])
    monkeypatch.setattr(brain, "profile_memory", lambda: "")
    q: queue.Queue = queue.Queue()
    for m in messages:
        q.put(json.dumps(m) + "\n")

    def _feed():
        while True:
            item = q.get()
            if item is None:
                return
            yield item

    class _Out:
        def write(self, s: str) -> int:
            return len(s)
        def flush(self) -> None:
            pass

    th = threading.Thread(
        target=brain.serve,
        args=(lambda k, d=None: d,),
        kwargs=dict(stdin=_feed(), stdout=_Out(), complete=lambda *a, **k: NS(content="", tool_calls=[]),
                    dispatch=lambda n, a: "{}", drive=drv is not None, driver=drv),
        daemon=True,
    )
    th.start()
    try:
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and not wait_for():
            time.sleep(0.02)
        q.put(json.dumps({"type": "quit"}) + "\n")
        q.put(None)
    finally:
        th.join(timeout=4)


def test_warm_message_prewarms_driver_coalesces_concurrent_calls_and_rewarms_later(monkeypatch):
    monkeypatch.setattr(driver_mod, "_APP_CACHE", {})
    monkeypatch.setattr(driver_mod, "_APPS_FAILED", {})
    in_warm = threading.Event()
    release = threading.Event()
    calls: list[dict[str, Any]] = []
    app_scans = [0]

    def fake_apps():
        app_scans[0] += 1
        return {"calculator": "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"}

    def fake_call(args: dict[str, Any]):
        calls.append(dict(args))
        if len(calls) == 1:
            in_warm.set()
            release.wait(2.0)
            return {"error": "computer_use backend unavailable"}
        return {"windows": [{"app": "Settings", "title": "Settings"}]}

    monkeypatch.setattr(driver_mod, "windows_apps", fake_apps)
    drv = Driver(fake_call, Policy(), platform="win32", sleep=lambda _: None, elevated=lambda *a: False)

    # 1. Two concurrent warm messages coalesce into a single in-flight list_windows call.
    def _done_first():
        if in_warm.is_set() and not release.is_set():
            time.sleep(0.06)  # let the second warm message arrive while first is in flight
            release.set()
        return release.is_set() and bool(driver_mod._APP_CACHE.get("win32"))

    _serve_warm(monkeypatch, drv, [{"type": "warm"}, {"type": "warm"}], _done_first)
    assert len([c for c in calls if c.get("action") == "list_windows"]) == 1
    assert app_scans[0] == 1

    # 2. A later warm (e.g. after transient JSON error or 30-min idle release) re-warms daemon without rescanning apps.
    drv.warm()
    assert len([c for c in calls if c.get("action") == "list_windows"]) == 2
    assert app_scans[0] == 1


def test_warm_skips_app_scan_on_darwin_and_handles_stub_or_missing_driver(monkeypatch):
    monkeypatch.setattr(driver_mod, "_APP_CACHE", {})
    monkeypatch.setattr(driver_mod, "_APPS_FAILED", {})
    monkeypatch.setattr(driver_mod, "linux_apps", lambda: (_ for _ in ()).throw(AssertionError("linux_apps on darwin")))
    monkeypatch.setattr(driver_mod, "windows_apps", lambda: (_ for _ in ()).throw(AssertionError("windows_apps on darwin")))
    calls: list[dict[str, Any]] = []
    drv = Driver(lambda a: (calls.append(dict(a)) or {"windows": []}), Policy(), platform="darwin",
                 sleep=lambda _: None, elevated=lambda *a: False)
    drv.warm()
    assert calls == [{"action": "list_windows"}]

    # Stub driver without .warm and driver=None (Mac mode) both handle {"type": "warm"} cleanly.
    _serve_warm(monkeypatch, NS(), [{"type": "warm"}], lambda: True)
    _serve_warm(monkeypatch, None, [{"type": "warm"}], lambda: True)


def test_warm_errors_stay_silent_without_unhandled_thread_exceptions(monkeypatch):
    monkeypatch.setattr(driver_mod, "_APP_CACHE", {})
    monkeypatch.setattr(driver_mod, "_APPS_FAILED", {})
    monkeypatch.setattr(driver_mod, "windows_apps", lambda: (_ for _ in ()).throw(OSError("ps failed")))
    unhandled: list[Any] = []
    monkeypatch.setattr(threading, "excepthook", lambda args: unhandled.append(args.exc_value))

    calls = [0]

    def flaky_call(args: dict[str, Any]):
        calls[0] += 1
        if calls[0] == 1:
            raise RuntimeError("daemon warming")
        if args.get("action") == "capture":
            return _ax()
        if args.get("action") == "list_windows":
            return {"windows": [{"app": "Settings", "title": "Settings"}]}
        return {"ok": True}

    drv = Driver(flaky_call, Policy(), platform="win32", sleep=lambda _: None, elevated=lambda *a: False)
    t = threading.Thread(target=drv.warm, daemon=True)
    t.start()
    t.join(timeout=3)
    assert unhandled == []
    seen = drv.look()
    assert "OK" in seen["elements"]
