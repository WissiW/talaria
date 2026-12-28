"""Per-session live state: which app the last capture targeted, its element labels, the
live-mode and guided-mode switches, and the stop flag. Thread-safe; bounded in size."""

from __future__ import annotations

import ast
import json
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from .safety import kind

_HEADER_RE = re.compile(
    r"^capture mode=\S+ \d+x\d+(?: app=(?P<app>.*?))?(?: window=(?P<win>'.*'|\".*\"))?\s*$")
_ELEMENT_RE = re.compile(r"^\s+#(?P<index>\d+) (?P<role>\S.*?) (?P<label>'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")")
_BOX_RE = re.compile(r"@ [\[(]\s*(-?[\d.]+),\s*(-?[\d.]+),\s*([\d.]+),\s*([\d.]+)\s*[\])]")
_SCALE_RE = re.compile(r"scale ~(?P<scale>[\d.]+)x")
_FILE_RE = re.compile(r"\belement tree\b.* saved to (?P<path>.*?elements_\w+\.json)\b")
_MAX_FILE = 8_000_000   # bytes
_MAX_SESSIONS = 64


@dataclass
class ScreenState:
    app: str = ""
    title: str = ""   # of its window: a browser names there the site it shows
    labels: dict[int, str] = field(default_factory=dict)   # as the window gives them: what a yes is for is exact
    device: str = ""   # computer_use `device` of the capture ("user" = the Mac the Desktop app runs on)
    boxes: dict[int, tuple[float, float, float, float]] = field(default_factory=dict)  # x, y, width, height
    scale: float = 1.0  # screenshot position x scale ≈ element coordinate (HiDPI)
    kinds: dict[int, str] = field(default_factory=dict)   # "bouton", "lien", "texte"… (safety.kind)

    def name(self, index: int) -> str:
        return " ".join(self.labels.get(index, "").split())

    def control(self, index: int) -> tuple[str, str]:
        return self.kinds.get(index, "contrôle"), self.name(index)

    def controls(self) -> list[tuple[str, str]]:
        return [self.control(index) for index in self.labels if self.name(index)]

    def labels_at(self, point: Any) -> Optional[list[str]]:
        """Labels of the elements under a clicked point, smallest first; None when nothing known is there."""
        found = self.found(point)
        return None if found is None else [self.name(index) for index in found]

    def found(self, point: Any) -> Optional[list[int]]:
        """The elements under that point. It may be in screenshot or element coordinates, so both readings are tried."""
        try:
            x, y = float(point[0]), float(point[1])
        except (TypeError, ValueError, IndexError, KeyError):
            return None
        found = []
        for factor in {1.0, self.scale}:
            px, py = x * factor, y * factor
            for index, (bx, by, bw, bh) in self.boxes.items():
                if bw > 0 and bh > 0 and bx <= px <= bx + bw and by <= py <= by + bh:
                    found.append((bw * bh, index))
        return list(dict.fromkeys(index for _, index in sorted(found))) or None


@dataclass
class SessionState:
    live: Optional[bool] = None          # None = follow the always_on setting
    guided: bool = False
    typed: str = ""                      # the calls since something was typed, up to its send: it may still be there
    pasted: bool = False                 # something copied is in it, that nobody has read
    typed_in: tuple[str, str] = ("", "")   # the window it was last typed in
    behind: bool = False                 # called with the key held down: the user has not given it their screen
    screen: ScreenState = field(default_factory=ScreenState)


def parse_capture(result: Any) -> Optional[ScreenState]:
    """Read app + element labels out of a computer_use result (multimodal envelope or JSON text).
    Returns None when the result holds no capture."""
    if isinstance(result, dict):
        text = result.get("text_summary")
        if not isinstance(text, str):
            content = result.get("content")
            text = content[0].get("text") if isinstance(content, list) and content and isinstance(content[0], dict) else ""
        return _parse_summary(text or "")
    if not isinstance(result, str):
        return None
    try:
        payload = json.loads(result)
    except (ValueError, TypeError):
        return _parse_summary(result)
    if not isinstance(payload, dict):
        return None
    if isinstance(payload.get("elements"), list):
        state = ScreenState(app=str(payload.get("app") or ""), title=str(payload.get("window_title") or ""))
        _add(state, payload["elements"])
        if isinstance(payload.get("bounds_scale"), (int, float)) and payload["bounds_scale"] > 0:
            state.scale = float(payload["bounds_scale"])
        _rest(state, str(payload.get("elements_file") or ""))
        return state
    if isinstance(payload.get("summary"), str):
        return _parse_summary(payload["summary"])
    return None


def _add(state: ScreenState, elements: Any) -> None:
    for element in elements if isinstance(elements, list) else []:
        if isinstance(element, dict) and isinstance(element.get("index"), int):
            index = element["index"]
            state.labels[index] = str(element.get("label") or "")
            state.kinds[index] = kind(str(element.get("role") or ""))
            box = element.get("bounds")
            if isinstance(box, list) and len(box) == 4:
                try:
                    state.boxes[index] = tuple(float(v) for v in box)  # type: ignore[assignment]
                except (TypeError, ValueError):
                    pass


def _rest(state: ScreenState, path: str) -> None:
    """Hermes shows the first controls, their names cut short, and keeps them all in a file: a click may be on any of them."""
    try:
        file = Path(path)
        if not re.fullmatch(r"elements_\w+\.json", file.name) or file.stat().st_size > _MAX_FILE:
            return
        whole = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return   # those it does not show are asked about
    if isinstance(whole, dict):
        _add(state, whole.get("elements"))


def _text(quoted: str) -> str:
    try:
        return str(ast.literal_eval(quoted))
    except (ValueError, SyntaxError):
        return quoted[1:-1]


def _parse_summary(text: str) -> Optional[ScreenState]:
    state: Optional[ScreenState] = None
    path = ""
    for line in text.splitlines():
        if (header := _HEADER_RE.match(line)) is not None:
            state = ScreenState(app=(header.group("app") or "").strip(), title=_text(header.group("win") or "''"))
            continue
        if state is not None and (element := _ELEMENT_RE.match(line)) is not None:
            state.labels[int(element.group("index"))] = _text(element.group("label"))
            state.kinds[int(element.group("index"))] = kind(element.group("role"))
            if (box := _BOX_RE.search(line[element.end():])) is not None:
                state.boxes[int(element.group("index"))] = tuple(float(v) for v in box.groups())  # type: ignore[assignment]
        elif state is not None and (scale := _SCALE_RE.search(line)) is not None:
            state.scale = float(scale.group("scale"))
        elif state is not None and (file := _FILE_RE.search(line)) is not None:
            path = file.group("path")
    if state is not None and path:
        _rest(state, path)
    return state


class Tracker:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: "OrderedDict[str, SessionState]" = OrderedDict()

    def get(self, key: Optional[str]) -> SessionState:
        key = key or "_default"
        with self._lock:
            state = self._sessions.get(key)
            if state is None:
                state = self._sessions[key] = SessionState()
                while len(self._sessions) > _MAX_SESSIONS:
                    self._sessions.popitem(last=False)
            else:
                self._sessions.move_to_end(key)
            return state

    def drop(self, key: Optional[str]) -> None:
        with self._lock:
            self._sessions.pop(key or "_default", None)

    def record_capture(self, key: Optional[str], result: Any, device: Optional[str] = None) -> None:
        if (screen := parse_capture(result)) is not None:
            state = self.get(key)
            screen.device = device if device is not None else state.screen.device
            state.screen = screen


def session_key(kwargs: dict[str, Any]) -> str:
    """The key every Hermes surface shares: session_id reaches tool handlers, tool hooks, pre_llm_call
    and slash commands alike (conversation_id does not reach the last two). A compression starts a new
    session_id, which resets this state; the always_on setting keeps live mode across it."""
    for name in ("session_id", "task_id"):
        value = kwargs.get(name)
        if value:
            return str(value)
    return "_default"
