"""Windows's clipboard by its own calls. A stand-in Windows, with real memory: no test touches the clipboard of this computer."""
from __future__ import annotations

import ctypes
import json
import subprocess
import threading
import time
from types import SimpleNamespace as NS

import pytest

from talaria import driver
from talaria.driver import _windows_clipboard   # itself: conftest takes it away from the others
from talaria.safety import Policy

TEXT, BITMAP, FILES, PRIVATE = 13, 2, 15, 0xC123
THEIRS = 0x7FF6_0000_1000   # the window of the app that was copied from


class Call:
    """One of Windows's functions as ctypes gives it: what nobody declared goes through 32 bits, a handle too."""
    argtypes, restype = None, ctypes.c_int

    def __init__(self, does):
        self.does = does

    def __call__(self, *args):
        kinds = self.argtypes if self.argtypes is not None else [ctypes.c_int] * len(args)
        assert len(kinds) == len(args)
        return self.restype(self.does(*(kind(arg).value for kind, arg in zip(kinds, args)))).value


class Windows:
    """The clipboard, its owner and the memory of both sides, with the rules of the real one."""

    def __init__(self):
        self.memory, self.locked, self.given, self.windows, self.kinds = {}, [], set(), set(), {}
        self.open_by, self.owner, self.error, self.wrong = None, None, 0, ""   # `wrong`: the call that fails
        self.busy = 0                 # how many times another app has it open
        self.hangs = False            # the app that was copied from does not answer
        self.answers = threading.Event()   # and the call that waits for it: set, it answers
        self.answers.set()
        self.programs, self.last = [], 0x7FF6_1234_0000

    # user32
    def GetClipboardOwner(self):
        return self.owner

    def SendMessageTimeoutW(self, window, message, w, l, flags, wait, result):
        assert (window, message, flags) == (self.owner, 0, 2) and wait <= 500
        return 0 if self.hangs else 1

    def CreateWindowExW(self, style, kind, title, look, x, y, width, height, parent, menu, module, extra):
        assert kind == "STATIC" and not look and parent == 2 ** 64 - 3   # for messages only: never drawn, never waited for by a broadcast
        self.windows.add(self._new())
        return self.last

    def DestroyWindow(self, window):
        self.windows.remove(window)
        self.owner = None if self.owner == window else self.owner
        return 1

    def OpenClipboard(self, window):
        if self.busy or self.open_by:
            self.busy, self.error = max(0, self.busy - 1), 5
            return 0
        assert window is None or window in self.windows
        self.open_by = threading.get_ident(), window
        return 1

    def CloseClipboard(self):
        assert self.open_by and self.open_by[0] == threading.get_ident()
        self.open_by = None
        return 1

    def EmptyClipboard(self):
        assert self.open_by
        self.answers.wait(5)   # the app that owned it is told
        for handle in self.kinds.values():
            self.memory.pop(handle, None)
        self.kinds, self.owner = {}, self.open_by[1]
        return 1

    def IsClipboardFormatAvailable(self, kind):
        return int(kind in self.kinds)

    def CountClipboardFormats(self):
        return len(self.kinds)

    def GetClipboardData(self, kind):
        assert self.open_by
        self.answers.wait(5)
        return self.kinds.get(kind)

    def SetClipboardData(self, kind, handle):
        assert self.owner and self.owner == self.open_by[1] and handle not in self.locked
        self.given.add(handle)
        self.kinds[kind] = handle
        return handle

    # kernel32
    def _new(self):
        self.last += 0x1_0000_0010
        return self.last

    def GlobalAlloc(self, flags, size):
        assert flags == 2
        handle = self._new()
        self.memory[handle] = ctypes.create_string_buffer(b"\xd8Z" * (size // 2 + 4), size + 8)   # rounded up, and never clean
        return handle

    def GlobalLock(self, handle):
        self.locked.append(handle)
        return ctypes.addressof(self.memory[handle])

    def GlobalUnlock(self, handle):
        self.locked.remove(handle)
        return 0

    def GlobalSize(self, handle):
        return ctypes.sizeof(self.memory[handle])

    def GlobalFree(self, handle):
        assert handle not in self.given   # it is Windows's own
        del self.memory[handle]

    # and the tests
    def holds(self, text=None, **kinds):
        """The user copies this in their app."""
        self.kinds, self.owner, self.memory = dict.fromkeys(kinds.values(), 1), THEIRS, {}
        if text is not None:
            raw = text.encode("utf-16-le") + b"\0\0"
            handle = self.GlobalAlloc(2, len(raw))
            ctypes.memmove(ctypes.addressof(self.memory[handle]), raw, len(raw))
            self.kinds[TEXT], self.given = handle, {handle}

    @property
    def raw(self):
        return bytes(self.memory[self.kinds[TEXT]]).decode("utf-16-le", "replace").split("\0")[0] if TEXT in self.kinds else None

    def clean(self):
        """Closed, nothing locked, no window left, no memory lost."""
        return not self.open_by and not self.locked and not self.windows and set(self.memory) <= set(self.kinds.values())


@pytest.fixture
def windows(monkeypatch):
    it = Windows()

    def dll(name, **_):
        assert name in ("user32", "kernel32")
        calls = {n: Call(getattr(it, n)) for n in dir(Windows) if n[0].isupper()}
        if it.wrong in calls:
            calls[it.wrong] = Call(lambda *_: 0)
        return NS(**calls)

    def run(command, **kw):   # PowerShell, that answers as it does today
        it.programs.append(command[-1])
        return NS(returncode=0, stdout="de PowerShell €\r\nligne 2".encode())
    monkeypatch.setattr(driver.sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "WinDLL", dll, raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: it.error, raising=False)
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(driver, "_windows_clipboard", _windows_clipboard)
    yield it
    it.answers.set()


@pytest.mark.parametrize("text", ["café « Paramètres » €\nligne 2", "a\r\nb\rc\n", "👩‍🍳 🇫🇷 𝄞", "é" * 200_000, " "],
                         ids=["accents", "line ends", "emojis", "long", "a space"])
def test_a_text_goes_in_and_comes_back_with_no_program_started(windows, text):
    windows.holds("avant")
    assert driver._copy(text) is True
    assert windows.raw == text   # its line ends too, as they were given
    assert driver._clipboard() == text.replace("\r\n", "\n")
    assert windows.clean() and not windows.programs


def test_what_is_no_text_is_never_taken_for_nothing(windows):
    for kinds in ({"image": BITMAP}, {"files": FILES}, {"their_own": PRIVATE}):
        windows.holds(**kinds)
        assert driver._clipboard() is None and list(windows.kinds) == list(kinds.values())
    windows.holds("A1\tB1", image=BITMAP)   # cells: their text is what comes back, as before
    assert driver._clipboard() == "A1\tB1"
    windows.holds()
    assert driver._clipboard() == ""
    assert windows.clean() and not windows.programs


def test_nothing_copied_is_given_back_as_nothing(windows):
    windows.holds("le texte de Talaria")
    assert driver._copy("") is True and windows.kinds == {} and driver._clipboard() == ""
    assert windows.clean() and not windows.programs


def test_another_app_that_has_it_open_for_a_moment_is_waited_for(windows, monkeypatch):
    windows.holds("avant")
    windows.busy = 3
    assert driver._clipboard() == "avant"
    windows.busy = 3
    assert driver._copy("après") is True and windows.raw == "après"
    monkeypatch.setattr(driver, "CLIP_HELD", 0.05)
    windows.busy = 10 ** 6   # and one that never closes it
    assert driver._clipboard() is None and driver._copy("encore") is False
    assert windows.raw == "après" and windows.clean() and not windows.programs


def test_an_app_that_hangs_is_left_to_a_program_that_can_be_stopped(windows):
    windows.holds("avant")
    windows.hangs = True
    windows.answers.clear()
    start = time.monotonic()
    assert driver._clipboard() == "de PowerShell €\nligne 2" and driver._copy("après") is True
    assert "Get-Clipboard" in windows.programs[0] and "Set-Clipboard" in windows.programs[1]
    assert windows.open_by is None and time.monotonic() - start < 3   # never opened: everyone else still can


def test_an_app_that_stops_answering_meanwhile_never_blocks_the_gesture(windows, monkeypatch):
    monkeypatch.setattr(driver, "CLIP_WAIT", 0.3)
    windows.holds("avant")
    for ask, answer in ((driver._clipboard, None), (lambda: driver._copy("après"), False)):
        windows.answers.clear()
        assert ask() is answer and windows.open_by
        windows.answers.set()   # it answers at last
        for _ in range(200):
            if windows.clean():
                break
            time.sleep(0.01)
        assert windows.clean()
    assert windows.raw is None and not windows.programs   # the text was typed since: it is not put there behind the user's back


@pytest.mark.parametrize("call", ["GetClipboardData", "GlobalLock", "GlobalSize"])
def test_a_read_that_fails_is_powershell_s(windows, call):
    windows.holds("avant")
    windows.wrong = call
    assert driver._clipboard() == "de PowerShell €\nligne 2" and len(windows.programs) == 1 and not windows.open_by


@pytest.mark.parametrize("call", ["CreateWindowExW", "GlobalAlloc", "GlobalLock", "OpenClipboard", "EmptyClipboard", "SetClipboardData"])
def test_a_write_that_fails_is_powershell_s_and_loses_no_memory(windows, call):
    windows.holds("avant")
    windows.wrong = call
    assert driver._copy("après") is True
    assert "Set-Clipboard" in windows.programs[0] and windows.clean()


def test_without_those_calls_powershell_does_it_all(windows, monkeypatch):
    monkeypatch.delattr(ctypes, "WinDLL")
    assert driver._clipboard() == "de PowerShell €\nligne 2" and driver._copy("après") is True and len(windows.programs) == 2


def _hands(windows, monkeypatch):
    later, pasted = [], []

    class Later:
        def __init__(self, seconds, then, args=()):
            later.append((seconds, lambda: then(*args)))

        def start(self):
            pass

    def call(args):
        if args.get("keys") == "ctrl+v":
            pasted.append(windows.raw)
        return json.dumps({"ok": True})
    monkeypatch.setattr(driver.threading, "Timer", Later)
    return driver.Driver(call, Policy(), platform="win32"), pasted, later


def test_a_paste_starts_no_program_and_gives_back_what_was_copied(windows, monkeypatch):
    d, pasted, later = _hands(windows, monkeypatch)
    windows.holds("à la personne 👋")
    assert d._paste("ligne 1\nligne 2") is not None and pasted == ["ligne 1\nligne 2"] == [windows.raw]
    seconds, then = later[0]
    assert seconds >= 2   # a slow app has always had that long on Windows
    then()
    assert windows.raw == "à la personne 👋" and windows.clean() and not windows.programs


def test_a_copied_image_is_still_there_after_a_text_of_several_lines(windows, monkeypatch):
    d, pasted, later = _hands(windows, monkeypatch)
    windows.holds(image=BITMAP)
    assert d._paste("ligne 1\nligne 2") is None   # typed instead
    assert list(windows.kinds) == [BITMAP] and not pasted and not later and not windows.programs
