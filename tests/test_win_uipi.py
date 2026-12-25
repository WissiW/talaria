"""Tests for Windows elevated/administrator window (UIPI) pre-check in `talaria.driver`."""

from __future__ import annotations

import ctypes
import json
import os
from types import SimpleNamespace as NS

from talaria import driver as drv
from talaria.driver import Driver
from talaria.safety import Policy


def _make_driver(
    app: str,
    title: str,
    calls: list[dict],
    *,
    platform: str = "win32",
    elevated_fn=None,
    launch_fn=None,
    browser_fn=None,
    show_fn=None,
) -> Driver:
    capture = json.dumps({
        "app": app,
        "window_title": title,
        "width": 1000,
        "height": 1000,
        "elements": [
            {"index": 1, "role": "button", "label": "Supprimer", "bounds": [100, 100, 60, 24]},
            {"index": 2, "role": "textfield", "label": "Search", "bounds": [100, 160, 200, 24]},
        ],
    })

    def _call(args: dict):
        act = args.get("action")
        if act == "capture":
            return capture
        if act == "list_windows":
            return json.dumps([{"app": app, "title": title, "active": True}])
        calls.append(dict(args))
        return {"ok": True}

    kw = dict(platform=platform, sleep=lambda _s: None)
    if elevated_fn is not None:
        kw["elevated"] = elevated_fn
    if launch_fn is not None:
        kw["launch"] = launch_fn
    if browser_fn is not None:
        kw["browser"] = browser_fn
    if show_fn is not None:
        kw["show"] = show_fn
    d = Driver(_call, Policy(), **kw)
    d.look()
    return d


def test_elevated_window_refuses_all_five_input_actions_before_questions_and_allows_switching():
    calls: list[dict] = []
    seen_args: list[tuple[str, str]] = []
    shown: list[dict] = []

    def _elev(app: str, title: str) -> bool:
        seen_args.append((app, title))
        return True

    launched: list[str] = []
    opened_urls: list[str] = []
    d = _make_driver(
        "Taskmgr.exe", "Task Manager", calls, platform="win32", elevated_fn=_elev,
        launch_fn=lambda name, **_k: (launched.append(name), {"ok": True, "opened": name})[1],
        browser_fn=lambda url: (opened_urls.append(url), {"ok": True})[1],
        show_fn=shown.append,
    )

    for name, args in (
        ("click", {"element": 1, "label": "Supprimer", "intent": "delete"}),
        ("type_text", {"text": "hello"}),
        ("press_keys", {"keys": "ctrl+c"}),
        ("scroll", {"direction": "down", "amount": 5}),
        ("drag", {"x": 100, "y": 100, "to_x": 300, "to_y": 300}),
    ):
        res = d.step(name, args, lambda: False)
        assert res["ok"] is False and res.get("refused") is True
        assert "administrator" in res["error"].lower()

    assert calls == [], f"no input action should reach backend on elevated window: {calls}"
    # Elevated refusal happens BEFORE asking the user a yes/no countdown question on a click Windows would drop
    assert not any(m.get("type") == "countdown" for m in shown)
    assert seen_args and all(a == ("Taskmgr.exe", "Task Manager") for a in seen_args)

    # Non-input actions still work so Talaria can switch away from an admin window
    assert d.step("open_app", {"name": "Notepad"}, lambda: False)["ok"] is True
    assert d.step("open_url", {"url": "https://example.com"}, lambda: False)["ok"] is True
    assert launched == ["Notepad"] and opened_urls == ["https://example.com"]


def test_elevation_check_skipped_off_windows_and_never_masks_policy_blocklist():
    for plat in ("darwin", "linux"):
        calls: list[dict] = []
        called_elev = []
        d = _make_driver(
            "Taskmgr.exe", "Task Manager", calls, platform=plat,
            elevated_fn=lambda a, t: (called_elev.append((a, t)), True)[1],
        )
        res = d.step("scroll", {"direction": "down", "amount": 5}, lambda: False)
        assert res["ok"] is True and called_elev == [] and len(calls) == 1

    # Protected password manager still hits Policy off_limits BEFORE elevation check
    calls_sec: list[dict] = []
    elev_sec = []
    d_sec = _make_driver(
        "1Password.exe", "Vault", calls_sec, platform="win32",
        elevated_fn=lambda a, t: (elev_sec.append((a, t)), True)[1],
    )
    res_sec = d_sec.step("click", {"element": 1}, lambda: False)
    assert res_sec["ok"] is False and res_sec.get("refused") is True
    assert "administrator" not in res_sec["error"].lower()
    assert elev_sec == [] and calls_sec == []


def test_window_elevated_win32_helper_semantics_and_cleanup(monkeypatch):
    dll_loads: list[str] = []
    opened_handles: list[int] = []
    closed_handles: list[int] = []
    seen_access: list[int] = []
    seen_tok_class: list[int] = []

    state = {
        "self_elev": False,
        "fg_hwnd": 42,
        "fg_pid": 9999,
        "fg_title": "Task Manager",
        "fg_exe": r"C:\Windows\System32\Taskmgr.exe",
        "open_proc_ok": True,
        "open_proc_err": 0,
        "open_tok_ok": True,
        "open_tok_err": 0,
        "get_tok_ok": True,
        "get_tok_err": 0,
        "fg_elev": True,
        "last_err": 0,
    }

    class _Fn:
        def __init__(self, fn):
            self._fn = fn
            self.argtypes = None
            self.restype = None

        def __call__(self, *a):
            return self._fn(*a)

    def _open_proc(access, _inherit, _pid):
        seen_access.append(access)
        if state["open_proc_ok"]:
            state["last_err"] = 0
            opened_handles.append(777)
            return 777
        state["last_err"] = state["open_proc_err"]
        return 0

    def _close_handle(h):
        hv = h.value if hasattr(h, "value") else h
        closed_handles.append(hv)
        return 1

    def _query_name(_h, _flags, buf, size_ptr):
        buf.value = state["fg_exe"]
        size_ptr._obj.value = len(state["fg_exe"])
        return 1

    def _get_pid(_hwnd, pid_ptr):
        pid_ptr._obj.value = state["fg_pid"]
        return 1

    def _get_title(_hwnd, buf, _n):
        buf.value = state["fg_title"]
        return len(state["fg_title"])

    def _open_tok(proc_h, _access, tok_ptr):
        if proc_h == 111:
            tok_ptr._obj.value = 1110
            opened_handles.append(1110)
            state["last_err"] = 0
            return 1
        if state["open_tok_ok"]:
            tok_ptr._obj.value = 7770
            opened_handles.append(7770)
            state["last_err"] = 0
            return 1
        state["last_err"] = state["open_tok_err"]
        return 0

    def _get_tok_info(tok_h, cls, val_ptr, _sz, _out):
        seen_tok_class.append(cls)
        tid = tok_h.value if hasattr(tok_h, "value") else tok_h
        if tid != 1110 and not state["get_tok_ok"]:
            state["last_err"] = state["get_tok_err"]
            return 0
        v = state["self_elev"] if tid == 1110 else state["fg_elev"]
        val_ptr._obj.value = 1 if v else 0
        state["last_err"] = 0
        return 1

    dlls = {
        "kernel32": NS(
            GetCurrentProcess=_Fn(lambda: 111),
            OpenProcess=_Fn(_open_proc),
            CloseHandle=_Fn(_close_handle),
            QueryFullProcessImageNameW=_Fn(_query_name),
        ),
        "user32": NS(
            GetForegroundWindow=_Fn(lambda: state["fg_hwnd"]),
            GetWindowThreadProcessId=_Fn(_get_pid),
            GetWindowTextW=_Fn(_get_title),
        ),
        "advapi32": NS(
            OpenProcessToken=_Fn(_open_tok),
            GetTokenInformation=_Fn(_get_tok_info),
        ),
    }

    def _load_dll(name, **_kw):
        dll_loads.append(name)
        return dlls[name]

    monkeypatch.setattr(ctypes, "WinDLL", _load_dll, raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: state["last_err"], raising=False)

    # 0. Non-Windows short-circuits BEFORE loading any Win32 DLL
    monkeypatch.setattr(drv.sys, "platform", "linux")
    assert drv.window_elevated("Taskmgr.exe", "Task Manager") is False
    assert dll_loads == []

    monkeypatch.setattr(drv.sys, "platform", "win32")

    # 1. Matching Windows backslash path exe stem & elevated -> True (works on Linux CI too via PureWindowsPath!)
    assert drv.window_elevated("Taskmgr.exe", "Other") is True
    assert seen_access[-1] == 0x1000 and seen_tok_class[-1] == 20
    # 2. Friendly display app name + matching window title -> True
    assert drv.window_elevated("Task Manager", "Task Manager") is True
    # 3. Unrelated captured window (e.g. unit test "Mail" while admin terminal focused) -> False
    assert drv.window_elevated("Mail", "Inbox") is False
    # 4. Null HWND or own PID -> False
    state["fg_hwnd"] = 0
    assert drv.window_elevated("Taskmgr.exe", "Task Manager") is False
    state["fg_hwnd"] = 42
    state["fg_pid"] = os.getpid()
    assert drv.window_elevated("Taskmgr.exe", "Task Manager") is False
    state["fg_pid"] = 9999
    # 5. Non-elevated foreground -> False
    state["fg_elev"] = False
    assert drv.window_elevated("Taskmgr.exe", "Task Manager") is False
    # 6. GetTokenInformation error 5 (ACCESS_DENIED) -> True; error 87 (exited/invalid) -> False
    state["get_tok_ok"], state["get_tok_err"] = False, 5
    assert drv.window_elevated("Taskmgr.exe", "Task Manager") is True
    state["get_tok_err"] = 87
    assert drv.window_elevated("Taskmgr.exe", "Task Manager") is False
    state["get_tok_ok"] = True
    # 7. OpenProcessToken error 5 -> True; error 87 -> False
    state["open_tok_ok"], state["open_tok_err"] = False, 5
    assert drv.window_elevated("Taskmgr.exe", "Task Manager") is True
    state["open_tok_err"] = 87
    assert drv.window_elevated("Taskmgr.exe", "Task Manager") is False
    state["open_tok_ok"] = True
    # 8. OpenProcess error 5 (PPL/SYSTEM): matches exact title or app in title -> True; mismatched or err=87 -> False
    state["open_proc_ok"], state["open_proc_err"] = False, 5
    assert drv.window_elevated("Taskmgr.exe", "Task Manager") is True
    assert drv.window_elevated("Task", "Different Title") is True
    assert drv.window_elevated("Mail", "Inbox") is False
    state["open_proc_err"] = 87
    assert drv.window_elevated("Taskmgr.exe", "Task Manager") is False
    # 9. Talaria itself elevated -> UIPI does not block -> False
    state["open_proc_ok"], state["fg_elev"], state["self_elev"] = True, True, True
    assert drv.window_elevated("Taskmgr.exe", "Task Manager") is False

    # Every opened process/token handle was closed cleanly
    assert opened_handles and sorted(opened_handles) == sorted(closed_handles)
