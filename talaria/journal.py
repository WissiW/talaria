"""Each Talaria Live session, written into a conversation of this Hermes profile.

The app keeps what was said and done in a small file per session (~/Library/Application Support/Talaria/history).
After each request the brain already running (« journal »), or without one `hermes talaria journal <id>`, copies the requests
finished since the last time into the Hermes conversation of that session (one per session, created on its first request),
through Hermes's documented storage interface. Nothing runs the agent: the conversation is only written, and it is there to
read or continue. The two may be at it at once: one waits for the other, and sees what it wrote.
What Talaria typed is never in it (the app keeps its length only).
"""
from __future__ import annotations

import contextlib
import errno
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Optional

from .i18n import tr
from .link import origin, profile, support_dir
from .safety import cover   # a conversation of Hermes is read again by a model

HISTORY = support_dir() / "history"   # the app's sessions (macOS, Windows, Linux)
TITLE_WORDS = 60
PATIENCE_S = 20.0   # for another program writing: a whole session takes it a fraction of a second


def turns(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """The session's requests, in order: what the user said, what Talaria answered, the steps it took."""
    out: dict[int, dict[str, Any]] = {}
    for item in items:
        text = str(item.get("text") or "").strip()
        turn = int(item.get("turn") or 0)
        if not text or turn <= 0:
            continue
        entry = out.setdefault(turn, {"turn": turn, "you": [], "said": [], "steps": [], "at": item.get("at")})
        kind = item.get("kind")
        if kind == "you":
            entry["you"].append(text)
        elif kind == "talaria":
            entry["said"].append(text)
        elif kind == "action":
            entry["steps"].append(text if item.get("ok", True) else f"{text} ({tr('échec', 'failed', 'fallo', 'fehlgeschlagen')})")
        elif kind == "error":
            entry["said"].append(f"⚠ {text}")
    folded: list[dict[str, Any]] = []
    waiting: Optional[dict[str, Any]] = None
    for key in sorted(out):
        entry = out[key]
        if waiting is not None:
            entry["you"] = waiting["you"] + entry["you"]
            entry["at"] = waiting["at"]
            waiting = None
        if entry["you"] and not entry["said"] and not entry["steps"]:
            waiting = entry
            continue
        folded.append(entry)
    if waiting is not None:
        folded.append(waiting)
    return folded


def answer_text(turn: dict[str, Any]) -> str:
    said = "\n\n".join(turn["said"]).strip()
    if turn["steps"]:
        steps = "\n".join(f"- {step}" for step in turn["steps"])
        said = (said + "\n\n" if said else "") + tr("Gestes faits :", "Steps taken:", "Pasos hechos:", "Erledigte Schritte:") + "\n" + steps
    return said


def title(first: str) -> str:
    words = re.sub(r"\s+", " ", first).strip()
    if len(words) > TITLE_WORDS:
        words = words[:TITLE_WORDS].rsplit(" ", 1)[0] + "…"
    return tr("Talaria : ", "Talaria: ") + words


def set_unique_title(set_title: Callable[[str], Any], text: str) -> str:
    """Hermes keeps titles unique: a second session that starts with the same words gets « (2) », and so on."""
    for n in range(1, 50):
        candidate = text if n == 1 else f"{text} ({n})"
        try:
            set_title(candidate)
            return candidate
        except Exception as exc:  # Hermes's TitleConflict; anything else is a real failure
            if "TitleConflict" not in type(exc).__name__ and "already in use" not in str(exc):
                raise
    return text


class Writer:
    """What the journal needs from Hermes's storage; the real one is `HermesWriter`, tests pass a fake."""

    def create(self, session_id: str, model: str) -> None: ...
    def set_title(self, session_id: str, text: str) -> None: ...
    def append(self, session_id: str, role: str, content: str, at: Optional[float]) -> None: ...
    def last(self, session_id: str) -> list[tuple[str, Any, Optional[float]]]: ...


class HermesWriter(Writer):
    def __init__(self) -> None:
        from persistence_assembly import open_persistence, profile_scope  # noqa: PLC0415 - documented storage entry
        self._store = open_persistence(profile_scope())

    def create(self, session_id: str, model: str) -> bool:
        from persistence.conversation.sessions import NewSession  # noqa: PLC0415
        if self._store.sessions.get(session_id) is not None:
            return False
        self._store.sessions.create(NewSession(session_id=session_id, source="talaria", model=model or None))
        return True

    def set_title(self, session_id: str, text: str) -> None:
        set_unique_title(lambda t: self._store.sessions.set_title(session_id, t), text)

    def append(self, session_id: str, role: str, content: str, at: Optional[float]) -> None:
        from persistence.conversation.messages import NewMessage  # noqa: PLC0415
        self._store.messages.append(session_id, NewMessage(role=role, content=content, timestamp=at))

    def last(self, session_id: str) -> list[tuple[str, Any, Optional[float]]]:
        """Its last two messages, the most that one request makes. None when it cannot tell: writing goes first."""
        try:
            from persistence.conversation.messages import TranscriptRead  # noqa: PLC0415
            return [(r.role, r.content, r.timestamp) for r in self._store.messages.read_transcript(session_id, TranscriptRead(limit=2, latest=True))]
        except Exception:
            return []

    def close(self) -> None:
        """Hermes keeps the file open once it has read it, and repairs or tidies its storage only when no other program has it
        open: the brain, which runs for hours, lets go of it. Not while something else in it is using that storage."""
        self._store.close()
        with contextlib.suppress(Exception):   # another Hermes: written all the same
            from persistence_assembly import close_stores_under, live_stores  # noqa: PLC0415
            with live_stores() as others:
                used = bool(others)
            if not used:
                close_stores_under(self._store.scope.profile_dir)


MAIN = "talaria_main"   # "one long conversation": every session goes on in it, and the agent can be talked to there


def recent(limit: int = 8, chars: int = 4000) -> str:
    """The end of the long Talaria conversation, for the brain to pick up the thread (the agent's own replies there
    included). Empty if there is none."""
    try:
        from persistence_assembly import open_persistence, profile_scope  # noqa: PLC0415
        from persistence.conversation.messages import TranscriptRead  # noqa: PLC0415
        with open_persistence(profile_scope()) as store:
            if store.sessions.get(MAIN) is None:
                return ""
            rows = store.messages.read_transcript(MAIN, TranscriptRead(limit=limit, latest=True))
    except Exception:
        return ""
    you, sep = tr("Toi", "You", "Tú", "Du"), tr(" : ", ": ")
    lines = [f"- {you if r.role == 'user' else 'Talaria'}{sep}{r.content}" for r in rows
             if r.role in ("user", "assistant") and isinstance(r.content, str) and r.content.strip()]
    return cover("\n".join(lines))[-chars:]   # those written before the journal covered them too


def _lock(held: int, on: bool) -> None:
    """At once, or OSError. The system undoes it by itself when a program dies."""
    if os.name == "nt":
        import msvcrt  # noqa: PLC0415 - Windows only
        msvcrt.locking(held, msvcrt.LK_NBLCK if on else msvcrt.LK_UNLCK, 1)
    else:
        import fcntl  # noqa: PLC0415 - everywhere else
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB if on else fcntl.LOCK_UN)


@contextlib.contextmanager
def _alone(folder: Path) -> Iterator[bool]:
    """One writer at a time, in this program and the others. False: another one is still at it."""
    held = os.open(folder / "journal.lock", os.O_RDWR | os.O_CREAT, 0o600)
    limit, mine = time.monotonic() + PATIENCE_S, False
    try:
        while not mine:
            try:
                _lock(held, True)
                mine = True
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN):
                    mine = True   # a disk that knows no locks
                elif time.monotonic() > limit:
                    break
                else:
                    time.sleep(0.02)
        yield mine
    finally:
        if mine:
            with contextlib.suppress(OSError):
                _lock(held, False)
        os.close(held)


def keep(which: str, setting: Callable[[str, Any], Any]) -> dict[str, Any]:
    """`hermes talaria journal`, and the same asked of the brain: whether to keep anything, and where, is read each time."""
    try:
        if not setting("journal", True):
            return {"ok": True, "written": 0, "off": True}
        return sync(which, one=bool(setting("journal_one", False)))
    except Exception as exc:  # the app reads one JSON line, whatever happens
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def sync(which: str, *, one: bool = False, folder: Path = HISTORY,
         writer_factory: Callable[[], Writer] = HermesWriter) -> dict[str, Any]:
    """Copies the requests of session `which` not written yet. The app runs it when Talaria falls quiet (nothing
    being done or said), so every request in the file is finished."""
    if not re.fullmatch(r"\d{1,20}", which or ""):
        return {"ok": False, "error": "bad_id"}
    source = folder / f"{which}.json"
    try:
        session = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"ok": False, "error": "not_found"}
    mine = profile().get("key")
    if mine and (session.get("profile") or origin().get("first") or mine) != mine:   # none: from before sessions said it
        return {"ok": False, "error": "other_profile"}
    with _alone(folder) as mine:
        return _copy(session, which, one, folder / f"{which}.journal", writer_factory) if mine else {"ok": False, "error": "busy"}


def _copy(session: dict[str, Any], which: str, one: bool, mark: Path, writer_factory: Callable[[], Writer]) -> dict[str, Any]:
    try:
        done = json.loads(mark.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        done = {}
    written = int(done.get("turns") or 0)
    fresh = [t for t in turns(session.get("items") or []) if t["you"] and t["turn"] > written]
    if not fresh:
        return {"ok": True, "written": 0, "session_id": done.get("session_id")}
    session_id = done.get("session_id") or (MAIN if one else f"talaria_{which}")
    writer = writer_factory()
    try:
        created = writer.create(session_id, str(session.get("brain") or ""))
        if session_id == MAIN:
            if created:
                writer.set_title(session_id, "Talaria")
        elif not written:
            writer.set_title(session_id, title(cover(" ".join(fresh[0]["you"]))))
        # A program that died as it wrote may have left a request without its mark, or without its answer.
        there = [] if created else writer.last(session_id)
        for turn in fresh:
            at = (turn["at"] or 0) / 1000 or None
            for role, text in (("user", cover(" ".join(turn["you"]))), ("assistant", cover(answer_text(turn)))):
                if text and (at is None or (role, text, at) not in there):
                    writer.append(session_id, role, text, at)
            written = turn["turn"]
            tmp = mark.with_suffix(".tmp")
            tmp.write_text(json.dumps({"session_id": session_id, "turns": written}), encoding="utf-8")
            os.chmod(tmp, 0o600)
            tmp.replace(mark)
    finally:
        close = getattr(writer, "close", None)
        if close:
            close()
    return {"ok": True, "written": len(fresh), "session_id": session_id}
