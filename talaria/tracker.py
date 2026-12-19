"""Per-session live state: which app the last capture targeted, its element labels, the
live-mode and guided-mode switches, and the stop flag. Thread-safe; bounded in size."""

from __future__ import annotations

import ast
import json
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Optional

_HEADER_RE = re.compile(
    r"^capture mode=\S+ \d+x\d+(?: app=(?P<app>.*?))?(?: window=(?P<win>'.*'|\".*\"))?\s*$")
_ELEMENT_RE = re.compile(r"^\s+#(?P<index>\d+) \S+ (?P<label>'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")")
_MAX_SESSIONS = 64


@dataclass
class ScreenState:
    app: str = ""
    labels: dict[int, str] = field(default_factory=dict)
    device: str = ""   # computer_use `device` of the capture ("user" = the Mac the Desktop app runs on)


@dataclass
class SessionState:
    live: Optional[bool] = None          # None = follow the always_on setting
    guided: bool = False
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
        labels: dict[int, str] = {}
        for element in payload["elements"]:
            if isinstance(element, dict) and isinstance(element.get("index"), int):
                labels[element["index"]] = str(element.get("label") or "")
        return ScreenState(app=str(payload.get("app") or ""), labels=labels)
    if isinstance(payload.get("summary"), str):
        return _parse_summary(payload["summary"])
    return None


def _parse_summary(text: str) -> Optional[ScreenState]:
    state: Optional[ScreenState] = None
    for line in text.splitlines():
        if (header := _HEADER_RE.match(line)) is not None:
            state = ScreenState(app=(header.group("app") or "").strip())
            continue
        if state is not None and (element := _ELEMENT_RE.match(line)) is not None:
            try:
                label = ast.literal_eval(element.group("label"))
            except (ValueError, SyntaxError):
                label = element.group("label")[1:-1]
            state.labels[int(element.group("index"))] = str(label)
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
