"""The computer's own volume: moved, then read again. Points out of 100, and the same rules on the three systems.

Nothing here understands words (gestures.py does) nor speaks to the app (brain.py does). One thread calls, always the same:
Windows wants to be told of each one.

`python -m talaria.sound --try` reads the volume, moves it by 5 points, reads it, puts it back, and prints the four values.
"""
from __future__ import annotations

import ctypes
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from typing import Any, Callable, NamedTuple, Optional

from .companion_setup import own_environment

RAISE = 25        # points above what is heard now: where a raise stops until the voice has handed over that very sentence
OWN = 30.0        # « remets le son » when none was ever heard here (a guess)
READ_BACK = 0.3   # seconds given to the output to show the new level
ROUNDING = 7      # points: an output rounds to its own steps


class Level(NamedTuple):
    points: Optional[float]   # None: this output has no volume (a DisplayPort screen)
    muted: Optional[bool]     # None: it has no mute
    output: Any = None        # which one it is

    @property
    def heard(self) -> float:
        return 0.0 if self.muted else self.points or 0.0


class Moved(NamedTuple):
    """How a gesture ended: "done", "same" (it was so already), "cannot" (no volume) or "failed"; the level before it, and the one read."""
    kind: str
    before: Level
    now: Level
    goal: Optional[float] = None   # where a raise was going when it was cut


class Sound:
    """The gestures of the sound (gestures.py), on one device."""

    def __init__(self, device: Any, sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic):
        self.device, self.sleep, self.clock = device, sleep, clock
        self.own: dict[Any, float] = {}   # the user's own level on each output: the last one above 0

    def look(self) -> Level:
        level = self.device.read()
        if round(level.points or 0):
            self.own[level.output] = level.points
        return level

    def do(self, gesture: dict[str, Any], free: bool = True, instead_of: Optional[Moved] = None, heard: Optional[float] = None) -> Moved:
        """`instead_of`: the gesture this one corrects (« un peu »): it counts from the level before that one. Not `free`: a raise
        stops RAISE points above `heard`, by default what is heard before it. Raises when the volume cannot be read: nothing was touched."""
        now = self.look()
        if now.points is None:
            return as_it_is(now)
        start = instead_of.before if instead_of and _same(now, instead_of.now) else now
        silent, by = not round(start.heard), gesture.get("by", 0)
        if gesture.get("act") == "mute":
            return self._go(now, start._replace(muted=True) if start.muted is not None else Level(0.0, None), start)
        if gesture.get("act") == "unmute" or silent and by > 0:   # « plus fort » in silence: the sound back, at the user's own level
            return self._go(now, _aloud(start, start.points if round(start.points) else self.own.get(now.output, OWN)), start)
        if "to" in gesture:
            to = float(gesture["to"])
            want = _aloud(start, to) if to else start._replace(points=to)
        else:
            to = start.points + by
            if by < 0 and not gesture.get("exact"):   # a step, not a number the user said: never to silence at once
                to = 0.0 if start.points <= 6 else max(to, start.points / 2)
            want = start._replace(points=max(0.0, min(to, max(100.0, start.points) if by > 0 else 100.0)))   # Linux goes above 100
        most = max(start.heard, (start.heard if heard is None else heard) + RAISE)
        if not free and want.heard > most:
            return self._go(now, want._replace(points=most), start, "to" in gesture, goal=want.points)
        return self._go(now, want, start, "to" in gesture)

    def back(self, done: Moved) -> Moved:
        """The level before it, unless the user has moved the volume since."""
        now = self.look()
        return self._go(now, done.before, now) if _same(now, done.now) else as_it_is(now)

    def finish(self, cut: Moved) -> Moved:
        """The rest of a raise that was cut, unless the user has moved the volume since."""
        now = self.look()
        if cut.goal is None or not _same(now, cut.now):
            return as_it_is(now)
        return self._go(now, now._replace(points=cut.goal), cut.before, True)

    def _go(self, now: Level, want: Level, before: Level, near: bool = False, goal: Optional[float] = None) -> Moved:
        """Writes what differs, then reads until it shows. `near`: a level was named, close to it is enough."""
        points = want.points if abs(want.points - now.points) >= 0.5 else None
        muted = want.muted if want.muted != now.muted else None
        if points is None and muted is None:
            return Moved("same", before, now, goal)   # a correction may find it there already, and « non » still goes back
        was = now
        try:
            if muted:
                self.device.mute(True)
            if points is not None:
                self.device.set(points)
            if muted is False:   # last: never a burst at the old level
                self.device.mute(False)
            end = self.clock() + READ_BACK
            while True:
                now = self.look()
                turned = muted is None or now.muted == muted
                moved = points is None or (now.points - was.points) * (points - was.points) > 0
                close = points is None or abs(now.points - points) <= ROUNDING
                if turned and moved and close or self.clock() >= end:
                    break
                self.sleep(0.02)
        except Exception:   # noqa: BLE001 - the order was refused, or the output went away
            return Moved("failed", before, now)
        return Moved("done" if turned and (moved or near and close) else "failed", before, now, goal)


def as_it_is(now: Level) -> Moved:
    """Nothing to do."""
    return Moved("cannot" if now.points is None else "same", now, now)


def _same(now: Level, then: Level) -> bool:
    """Still as that gesture left it, on the same output."""
    return None not in (now.points, then.points) and abs(now.points - then.points) < 1 and (now.muted, now.output) == (then.muted, then.output)


def _aloud(level: Level, points: float) -> Level:
    return Level(points, None if level.muted is None else False)


# ── The three systems: read(), set(points), mute(on), on the output that plays now ──

class _Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


class Mac:
    """Core Audio. 'vmvc' is the volume the keyboard's keys move, the balance kept."""

    def __init__(self, audio: Any = None) -> None:
        self.audio = audio
        if audio is not None:
            return
        self.audio = audio = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
        thing, where, size, data = ctypes.c_uint32, ctypes.POINTER(_Address), ctypes.c_uint32, ctypes.c_void_p
        audio.AudioObjectHasProperty.argtypes, audio.AudioObjectHasProperty.restype = [thing, where], ctypes.c_ubyte
        audio.AudioObjectIsPropertySettable.argtypes = [thing, where, ctypes.POINTER(ctypes.c_ubyte)]
        audio.AudioObjectGetPropertyData.argtypes = [thing, where, size, data, ctypes.POINTER(size), data]
        audio.AudioObjectSetPropertyData.argtypes = [thing, where, size, data, size, data]
        # What changes meanwhile (another output, the keyboard's keys) is told on the main run loop, and the brain has none, for hours. Without a
        # loop named here, Core Audio keeps a thread of its own for it (AudioHardwareDeprecated.h, kAudioHardwarePropertyRunLoop).
        audio.AudioObjectSetPropertyData(1, self._at("rnlp", "glob"), 0, None, ctypes.sizeof(data), ctypes.byref(data()))

    @staticmethod
    def _at(name: str, scope: str = "outp") -> _Address:
        return _Address(int.from_bytes(name.encode(), "big"), int.from_bytes(scope.encode(), "big"), 0)

    def _get(self, thing: int, address: _Address, value: Any) -> Any:
        size = ctypes.c_uint32(ctypes.sizeof(value))
        if status := self.audio.AudioObjectGetPropertyData(thing, address, 0, None, size, ctypes.byref(value)):
            raise OSError(f"Core Audio: {status}")
        return value.value

    def _output(self) -> int:
        return self._get(1, self._at("dOut", "glob"), ctypes.c_uint32())

    def _has(self, output: int, name: str) -> bool:
        settable = ctypes.c_ubyte()
        return bool(self.audio.AudioObjectHasProperty(output, self._at(name))) \
            and not self.audio.AudioObjectIsPropertySettable(output, self._at(name), settable) and bool(settable.value)

    def _put(self, name: str, value: Any) -> None:
        if status := self.audio.AudioObjectSetPropertyData(self._output(), self._at(name), 0, None, ctypes.sizeof(value), ctypes.byref(value)):
            raise OSError(f"Core Audio: {status}")

    def read(self) -> Level:
        output = self._output()
        return Level(100 * self._get(output, self._at("vmvc"), ctypes.c_float()) if self._has(output, "vmvc") else None,
                     bool(self._get(output, self._at("mute"), ctypes.c_uint32())) if self._has(output, "mute") else None, output)

    def set(self, points: float) -> None:
        self._put("vmvc", ctypes.c_float(points / 100))

    def mute(self, on: bool) -> None:
        self._put("mute", ctypes.c_uint32(on))


def _id(text: str) -> Any:
    return (ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le)


def _call(thing: ctypes.c_void_p, place: int, *args: Any) -> None:
    """A method of a Windows object, by its place in the table of functions the object begins with."""
    kinds = [type(arg) if isinstance(arg, (ctypes.c_float, ctypes.c_int32, ctypes.c_uint32)) else ctypes.c_void_p for arg in args]
    method = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(ctypes.c_int32, ctypes.c_void_p, *kinds)
    status = method(ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0][place])(thing, *args)
    if status < 0:
        raise OSError(f"Windows sound: {status & 0xFFFFFFFF:#x}")


class Windows:
    """IAudioEndpointVolume, whose levels are those of the system's own slider. Places and ids as in Microsoft's own bindings
    (github.com/microsoft/windows-rs, Win32/Media/Audio); places 0 to 2 are those of every object, 2 gives it back.
    The output's name is ours to free (learn.microsoft.com, IMMDevice::GetId)."""
    DEVICES, IID_DEVICES = _id("bcde0395-e52f-467c-8e3d-c4579291692e"), _id("a95664d2-9614-4f35-a746-de8db63617e6")
    IID_VOLUME, ANYWHERE = _id("5cdf2c82-841e-4546-9722-0cf74078229a"), 23   # CLSCTX_ALL

    def __init__(self, ole: Any = None) -> None:
        self.ole = ole or ctypes.WinDLL("ole32")  # type: ignore[attr-defined]
        self.told = threading.local()
        if ole is None:
            pointer = ctypes.c_void_p
            self.ole.CoInitializeEx.argtypes = [pointer, ctypes.c_uint32]
            self.ole.CoCreateInstance.argtypes = [pointer, pointer, ctypes.c_uint32, pointer, pointer]
            self.ole.CoTaskMemFree.argtypes, self.ole.CoTaskMemFree.restype = [pointer], None

    def _volume(self, *calls: tuple[Any, ...]) -> str:
        """Makes these calls, and says on which output."""
        if not getattr(self.told, "yes", False):   # each thread says once that it will use such objects
            self.ole.CoInitializeEx(None, 0)
            self.told.yes = True
        devices, output, volume, name = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
        try:
            if (status := self.ole.CoCreateInstance(self.DEVICES, None, self.ANYWHERE, self.IID_DEVICES, ctypes.byref(devices))) < 0:
                raise OSError(f"Windows sound: {status & 0xFFFFFFFF:#x}")
            _call(devices, 4, ctypes.c_int32(0), ctypes.c_int32(1), ctypes.byref(output))   # GetDefaultAudioEndpoint(eRender, eMultimedia)
            _call(output, 3, self.IID_VOLUME, ctypes.c_uint32(self.ANYWHERE), None, ctypes.byref(volume))   # Activate
            for call in calls:
                _call(volume, *call)
            _call(output, 5, ctypes.byref(name))   # GetId
            return ctypes.wstring_at(name.value)
        finally:
            if name:
                self.ole.CoTaskMemFree(name)
            for thing in (volume, output, devices):
                if thing:
                    _call(thing, 2)

    def read(self) -> Level:
        level, muted = ctypes.c_float(), ctypes.c_int32()
        output = self._volume((9, ctypes.byref(level)), (15, ctypes.byref(muted)))   # GetMasterVolumeLevelScalar, GetMute
        return Level(100 * level.value, bool(muted.value), output)

    def set(self, points: float) -> None:
        self._volume((7, ctypes.c_float(points / 100), None))   # SetMasterVolumeLevelScalar

    def mute(self, on: bool) -> None:
        self._volume((14, ctypes.c_int32(on), None))   # SetMute


class Linux:
    """PipeWire's own command. It can hold more than 100; nothing here ever asks for more."""

    def __init__(self, run: Callable[..., Any] = subprocess.run) -> None:
        self.run = run

    def _wpctl(self, verb: str, *value: str) -> str:
        # stdin closed: the brain's own is the app's channel.
        done = self.run(["wpctl", verb, "@DEFAULT_AUDIO_SINK@", *value], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=1,
                        env={**own_environment(), "LC_ALL": "C"})
        if done.returncode:
            raise OSError(f"wpctl: {done.stderr.strip()[:200]}")
        return done.stdout

    def read(self) -> Level:
        said = self._wpctl("get-volume")
        found = re.match(r"Volume: (\d+\.\d+)( \[MUTED\])?", said)
        if not found:
            raise OSError(f"wpctl: {said.strip()[:200]}")
        try:
            name = re.search(r'node\.name = "(.+)"', self._wpctl("inspect"))
        except OSError:
            name = None
        return Level(100 * float(found[1]), bool(found[2]), name and name[1])

    def set(self, points: float) -> None:
        self._wpctl("set-volume", f"{min(points, 100) / 100:.2f}")

    def mute(self, on: bool) -> None:
        self._wpctl("set-mute", "1" if on else "0")


def find(platform: str = sys.platform) -> Any:
    """This computer's volume; None when there is no way to it (Linux without wpctl)."""
    try:
        if platform == "darwin":
            return Mac()
        if platform == "win32":
            return Windows()
        return Linux() if shutil.which("wpctl") else None
    except (OSError, AttributeError):
        return None


def main(argv: list[str], device: Any = None) -> int:
    if argv != ["--try"]:
        print("python -m talaria.sound --try: moves the volume by 5 points and puts it back.")
        return 2
    device = device or find()
    before = device.read() if device else None
    if before is None or before.points is None:
        print("There is no way to a volume here.")
        return 1
    asked = before.points + (-5 if before.points >= 5 else 5)
    try:
        device.set(asked)
        time.sleep(READ_BACK)
        read = device.read()
    finally:
        device.set(before.points)
    time.sleep(READ_BACK)
    print(f"before {before.points:.1f}, asked {asked:.1f}, read {read.points:.1f}, put back {device.read().points:.1f}")
    return 0 if (read.points - before.points) * (asked - before.points) > 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
