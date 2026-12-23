"""What Talaria did, said from what was read on the screen. Readings in, lines out: nothing is read, pressed, sent or written here.

A line says only what was seen before and after a gesture. What could not be read is said to be not checked: a missing line costs a
look, a false one costs the user's trust. No model writes, completes or sees any of it. tests/did_cases.json is the table of
these rules, in plain JSON: the Mac's own copy is to be held to it too.

A reading is a window as it was seen, whole:
  "app", "window" (its title), "controls" in the order of the list, "cut": True when some of it may be missing
  "closed": True, just after a gesture, when the window or the field it was in is no longer there
A control:
  "kind": a word of driver.kind, or "son" for the volume of the computer (app and window ""); "name"; "at": [x, y, width, height]
  "id": what stays the same for one control (on the Mac, its element); Windows and Linux have none
  "value": what it holds, "on" or "off" for a box; left out when it cannot be read (a password; Windows and Linux)
  "cut": True when its text was not read to its end
  "keyboard": for a field, whether it has the keyboard; left out when that is not known
A gesture, given once it has run or was refused (one that failed did nothing: it is not given):
  "do": the name of the tool, or "sound"; "on": the place of its control in `before`; "text" typed; "keys" pressed
  "name" of what was opened, and "seen": True once it was seen in front
  "send": {"to", "text"} when it sends, the text left out when it is not known
  "thing": what it deletes, pays or publishes, always given when it is known: it alone tells that what was refused was then accepted
  "ask", when it had to wait: "yes" after the user's yes, "count" after the seconds it was shown, "off" when approvals are off
  "not", when it was not done: "yes" (they did not say it), "stopped" or "protected"
"""
from __future__ import annotations

import re
import threading
import time
import unicodedata
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
from functools import cached_property
from typing import Any, Callable, Iterator, Optional, Sequence

from .safety import canon_keys, ends_line

KEEP = 3600.0     # seconds: older than that, it is forgotten
ROWS = 200
SHOWN = 60        # signs of a name or a value in a line
WINDOWS = 3       # read again when asked, at most
SETTLED = 1.0     # seconds an undo may take to show
CUT = 40          # signs from which a text may be another one read in part

_QUIET = {"look", "read", "wait", "scroll", "point", "draw", "show_text", "clear_drawings"}
_QUIET_KEYS = {"cmd+c", "cmd+a", "ctrl+a", "cmd+f", "ctrl+f", "home", "end", "pageup", "pagedown", "page_up", "page_down", "cmd+tab", "alt+tab"}
_UNDO_KEYS = {"cmd+z", "ctrl+z"}
_CLOSE_KEYS = {"escape", "cmd+w", "ctrl+w", "cmd+q", "ctrl+q", "alt+f4"}


def _text(raw: Any) -> str:
    """On one line, without the signs that show nothing or turn the rest around."""
    text = unicodedata.normalize("NFC", "" if raw is None else str(raw))
    if not (text.isascii() and text.isprintable()):
        kinds = {ch: unicodedata.category(ch) for ch in set(text)}
        text = "".join("" if kinds[ch] == "Cf" else " " if kinds[ch] in ("Cc", "Zl", "Zp") else ch for ch in text)
    return " ".join(text.split())


def _fold(text: str) -> str:
    text = "".join(ch for ch in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


# A button that holds one of these words, whatever is around it. The last ones throw away what was changed anywhere in the app: the
# question that asks for it has a title of its own.
_UNDO_RE = re.compile(r"\b(?:undo|unsend|cancel|annuler|deshacer|cancelar|ruckgangig|widerrufen|abbrechen)\b")
_CLOSE_RE = re.compile(r"\b(?:close|quit|fermer|quitter|cerrar|salir|schliessen|beenden)\b")
_DISCARD_RE = re.compile(r"\b(?:discard|revert|without saving|don t save|ignorer les modifications|abandonner|(?:sans|ne pas) enregistrer"
                         r"|descartar|(?:sin|no) guardar|verwerfen|(?:ohne|nicht) (?:zu )?(?:speichern|sichern))\b")
# « Not », then « sent » at most three words later; or « error » and « send » in one sentence. « Brouillons », in the plural, is a folder of the mail app.
_SENT = (r"(?:sen[dt]|sending|deliver\w*|envoi|envoy\w+|distribue\w*|distribution|remis\w*|parti|delivre\w*|transmis\w*|envio|envi(?:ar|ad[oa]s?)|entreg\w+"
         r"|(?:ge|ver)sendet|(?:ver)?senden|verschick\w+|zugestellt|zustell\w+|ubermittelt)")
_ERROR = r"(?:error|erreur|echec|echoue\w*|impossible|imposible|fail\w*|fall[oa]\w*|fallid\w+|fehler|fehlgeschlagen|unmoglich|nicht moglich|problem\w*)"
_FAILED_RE = re.compile(rf"\b(?:(?:no|not|non|pas|sin|nicht|cannot|unable|\w+n t) (?:\w+ ){{0,3}}{_SENT}|{_ERROR} (?:\w+ ){{0,6}}{_SENT}|{_SENT} (?:\w+ ){{0,6}}{_ERROR}"
                        r"|undeliver\w*|unzustellbar|failed|echec|echoue|fallo|fallido|fehlgeschlagen|brouillon|draft|borrador|entwurf)\b")
_DOTS_RE = re.compile(r"\s*[•●∙⦁*]+\s*")
_ENDING_RE = re.compile(r"\.\w{1,5}$")   # of a file
_WORD_RE = re.compile(r"\S+(?:(?:(?<=\d)|(?<=\d h)) \d\S*|(?<=\d) (?:[€$£%]|h\b)\S*)*")   # « 1 200 € » and « 14 h 30 » are one
_TO = {"a", "to", "para", "an", "destinataire", "destinataires", "recipient", "recipients", "destinatario", "destinatarios", "empfanger"}   # folded
_TYPED = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "„": '"', "–": "-", "—": "-", "…": "..."})


def _form(text: str) -> str:
    """The words of a message as they were typed: the system turns quotes, dashes and dots round, and puts capitals."""
    return re.sub("-{2,}", "-", re.sub("« ?| ?»", '"', text.translate(_TYPED))).casefold()


def _part(a: str, b: str) -> bool:
    """The same text, or one of them read in part."""
    short, long = sorted((a, b), key=len)
    return a == b or len(short) >= CUT and long.startswith(short)


def _holds(held: str, text: str) -> bool:
    """A field that holds that text, alone or with more around."""
    held, text = _form(held), _form(text)
    return text != "" and (_part(held, text) or f" {text} " in f" {held} ")


def _centre(box: tuple[float, ...]) -> tuple[float, float]:
    return box[0] + box[2] / 2, box[1] + box[3] / 2


@dataclass
class _Control:
    kind: str
    called: str                       # as the system names it; a box with no name, by the text just beside it
    name: str                         # the same, but nothing when that is only what it holds
    value: Optional[str]
    ends: bool                        # what it holds ends with a line break: no name does
    at: Optional[tuple[float, ...]]
    id: Any
    keyboard: Optional[bool]
    cut: bool


class _Seen:
    """A reading, its texts made comparable."""

    def __init__(self, raw: Optional[dict[str, Any]]):
        raw = raw or {}
        self.any, self.cut, self.closed = bool(raw), bool(raw.get("cut")), bool(raw.get("closed"))
        self.app, self.window = _text(raw.get("app")), _text(raw.get("window"))
        self.controls: list[_Control] = []
        for c in raw.get("controls") or ():
            kind, called, box = str(c.get("kind") or ""), c.get("name"), c.get("at")
            value = None if kind == "onglet" else c.get("value")   # a tab is a way to get around: it holds nothing
            called = "" if kind == "champ" and _DOTS_RE.fullmatch(str(called or "")) else _text(called)
            held = None if value is None or _DOTS_RE.fullmatch(str(value)) else _text(value)
            self.controls.append(_Control(kind, called, "" if called == held else called, held, str(value or "").endswith("\n"),
                                          tuple(float(n) for n in box) if box else None, c.get("id"), c.get("keyboard"), bool(c.get("cut"))))
        self.ids = {c.id: i for i, c in reversed(list(enumerate(self.controls))) if c.id is not None}
        self._lines: dict[int, list[str]] = {}
        self._groups: dict[tuple[str, str], tuple[int, Counter, Counter]] = {}
        self._labels = sorted(((_centre(c.at)[1], i) for i, c in enumerate(self.controls)
                               if c.at and c.name and c.kind in ("texte", "ligne", "lien", "image")))
        for c in self.controls:
            if c.kind == "case" and not c.name:   # its label is no farther than its own height
                near = [(inside, name) for inside, _, gap, name in self._around(c) if inside or gap <= c.at[3]]   # type: ignore[index]
                names = {name for inside, name in near if not inside} or {name for _, name in near}
                c.called = c.name = names.pop() if len(names) == 1 else ""

    def on(self, place: Any) -> Optional[int]:
        """The control a gesture went to: the one it says, else the one that has the keyboard."""
        if place is None:
            return next((i for i, c in enumerate(self.controls) if c.keyboard), None)
        return place if 0 <= place < len(self.controls) else None

    def texts(self) -> Iterator[str]:
        for c in self.controls:
            yield from (t for t in (c.called, c.value) if t)

    def names(self) -> set[str]:
        """What it shows, but for a field that is, or may be, still written in: that proves nothing."""
        return {t for c in self.controls if c.kind != "champ" or c.keyboard is False for t in (c.called, c.value) if t}

    @cached_property
    def failing(self) -> list[str]:
        return [t for t in self.texts() if _FAILED_RE.search(_fold(t))]

    def holds(self, name: Any, places: Optional[list[str]] = None) -> str:
        """The name when this window shows it, there or anywhere, else nothing: it may come from the model."""
        name = _text(name)
        whole = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.I)
        return name if name and any(whole.search(t) for t in (places if places is not None else (self.window, *self.texts()))) else ""

    def words(self, text: str) -> str:
        """The words of a message as this window shows them, or nothing when it does not."""
        held = [t for t in self.texts() if _holds(t, text)]
        return next((t for t in held if _form(t) == _form(text)), text if held else "")

    def unsent(self) -> str:
        """The words of a message nobody gave: those of the only field that holds some."""
        held = [c for c in self.controls if c.kind == "champ" and c.value != ""]   # one that cannot be read may hold some
        return held[0].value or "" if len(held) == 1 and held[0].keyboard is not False else ""

    def _around(self, c: _Control) -> list[tuple[bool, bool, float, str]]:
        """The texts on its line: whether it is inside, whether it is on the right, how far, and what it says."""
        found: list[tuple[bool, bool, float, str]] = []
        if not c.at:
            return found
        middle, reach = _centre(c.at), max(8.0, c.at[3] / 2)
        for y, i in self._labels[bisect_left(self._labels, (middle[1] - reach, -1)):]:
            if y > middle[1] + reach:
                break
            o = self.controls[i]
            if o is c or not o.at or o.name == c.name:
                continue
            right = _centre(o.at)[0] >= middle[0]
            gap = o.at[0] - c.at[0] - c.at[2] if right else c.at[0] - o.at[0] - o.at[2]
            found.append((o.at[0] <= c.at[0] and c.at[0] + c.at[2] <= o.at[0] + o.at[2], right, gap, o.name))
        return found

    def _line(self, i: int) -> list[str]:
        """The row it is in, then what is nearest to it: on its left first, but for a box."""
        if i not in self._lines:
            c = self.controls[i]
            self._lines[i] = [name for _, _, _, name in sorted((not inside, right and c.kind != "case", gap, name) for inside, right, gap, name in self._around(c))]
        return self._lines[i]

    def _alike(self, i: int) -> tuple[int, Counter, Counter]:
        """How many controls have its kind and its name; what stands on their lines, and what is nearest to each."""
        key = (self.controls[i].kind, self.controls[i].name)
        if key not in self._groups:
            lines = [self._line(j) for j, o in enumerate(self.controls) if (o.kind, o.name) == key]
            self._groups[key] = len(lines), Counter(name for line in lines for name in set(line)), Counter(line[0] for line in lines if line)
        return self._groups[key]

    def shared(self, i: int) -> bool:
        return not self.controls[i].name or self._alike(i)[0] > 1

    def beside(self, i: int, bare: bool = False) -> str:
        """What stands beside a control and beside none of the others of its name: its row's title, the file's name."""
        line, (_, known, nearest) = self._line(i), self._alike(i)
        if bare or not line:
            return line[0] if line else ""
        if self.controls[i].kind == "case" and not self.controls[i].name:
            return ""   # none is near enough to be its label, or two are: it would be taken for its name
        return next((name for name in line if known[name] == 1), line[0] if nearest[line[0]] == 1 else "")   # two on one line share it all

    def there(self, i: int, kind: str, box: Optional[tuple[float, ...]]) -> Optional[_Control]:
        """The control of that rank in the list, when it is of that kind and at that place."""
        c = self.controls[i] if 0 <= i < len(self.controls) else None
        if c is None or c.id is not None or c.kind != kind or not c.at or not box:
            return None
        return c if all(abs(a - b) <= max(8.0, box[3] / 2) for a, b in zip(_centre(c.at), _centre(box))) else None


@dataclass(eq=False)
class _Row:
    kind: str                         # "sent", "check", "value", "not", "press", "agent", "open"; "": nothing to say
    last: float                       # when it was done, the latest time
    app: str = ""
    window: str = ""
    # The control: how it is found again, and how it is called.
    id: Any = None
    role: str = ""
    rank: int = -1
    box: Optional[tuple[float, ...]] = None
    name: str = ""
    beside: str = ""
    shared: bool = False              # its name alone does not tell it from another
    # The gesture.
    keys: str = ""
    text: str = ""                    # typed: never shown, it may be a password. What is shown was read
    said: str = ""                    # for a send, its words once read on the screen
    sends: bool = False
    opens: bool = False
    to: str = ""
    thing: str = ""
    ask: str = ""
    why: str = ""
    # What was read.
    first: Optional[str] = None       # before the first gesture
    wrote: Optional[str] = None       # just after the last one
    now: Optional[str] = None         # the latest time; for a send, "gone" or "failed"
    read: float = 0.0                 # and when that was
    bare: bool = False                # no name of its own: the system gives its text instead
    entered: bool = False             # Return was pressed after it
    proofs: frozenset = frozenset()   # the names that prove a new name was taken, once in the list
    renamed: bool = False             # and one of them was there
    field: Optional[tuple[Any]] = None   # for a send, the id of the field its text was read in (None on Windows and Linux)
    failures: Any = None              # and the words of failure that were already there
    shaken: Optional[float] = None    # undone, cancelled or closed since, and when

    @property
    def waited(self) -> bool:
        return bool(self.ask) or self.why == "yes"


class Did:
    """What was done in the last hour. `note` each gesture; `look` at any other reading. When the question comes, `again` says what to
    read, `look` at each of these windows, then `answer`. Its "text" holds no name and no value: it alone goes to the voice."""

    def __init__(self, clock: Callable[[], float] = time.time):
        self.clock = clock
        self._lock = threading.RLock()   # asked while a request is still at work
        self.rows: list[_Row] = []
        self._typed: Optional[_Row] = None                  # the text just typed: Return would confirm it
        self._first = self._latest = self._lost = None      # when: the first gesture, the latest, the latest that left before its hour
        self._asked: Optional[float] = None

    # ── What happens ─────────────────────────────────────────────────────────

    def note(self, gesture: dict[str, Any], before: Optional[dict[str, Any]] = None, after: Optional[dict[str, Any]] = None) -> None:
        was, then = _Seen(before), _Seen(after)
        do, keys = str(gesture.get("do") or ""), canon_keys(gesture.get("keys") or "")
        with self._lock:
            now = self.clock()
            self._first, self._latest = self._first or now, now
            self._forget(now)   # what is too old is not taken up again
            row = None if do in _QUIET or keys in _QUIET_KEYS else self._add(gesture, do, keys, was, then, now)
            self._forget(now)
            self._see(then, now, row)

    def look(self, reading: dict[str, Any]) -> None:
        """A window read for any other reason."""
        seen = _Seen(reading)
        with self._lock:
            self._forget(self.clock())
            self._see(seen, self.clock())

    def again(self) -> list[tuple[str, str]]:
        """The question has come: (app, window) of what is worth reading again first, the latest before; ("", "") is the volume."""
        with self._lock:
            self._asked = self.clock()
            self._forget(self._asked)
            rows = sorted(reversed(self.rows), key=lambda r: (not r.sends or r.now is not None, -r.last))   # an unproven sending first
        places = list(dict.fromkeys((r.app, r.window) for r in rows if r.kind in ("value", "sent")))
        return [p for p in places if p[0]][:WINDOWS] + [p for p in places if not p[0]]

    # ── The rules ────────────────────────────────────────────────────────────

    def _add(self, gesture: dict[str, Any], do: str, keys: str, was: _Seen, then: _Seen, now: float) -> _Row:
        opens = do in ("open_app", "open_url")
        i = None if opens or do == "ask_agent" else was.on(gesture.get("on"))
        row, typed = self._row(gesture, keys, was, i, now), self._typed
        self._typed = typed if row.why else None
        if row.why:
            row.kind = "not"
        elif do == "ask_agent":
            row.kind = "agent"
        elif opens:
            row.kind = "open" if gesture.get("seen") else "press"
        elif row.sends:
            self._send(row, was, typed)
        elif self._shake(row, was, now) or row.ask:
            row.kind = "check" if row.ask else "press"
        elif typed is not None and keys and ends_line(keys) and self._follows(row, typed, was):
            row.kind, typed.entered, typed.now, typed.last = "", True, None, now
        else:
            self._change(row, was, then, i, do == "type_text")
        self.rows = [r for r in self.rows if not (r.kind == "not" and self._same_aim(r, row, was, i))]   # done after all, or refused again
        if row.kind and row not in self.rows:
            self.rows.append(row)
        return row

    @staticmethod
    def _follows(row: _Row, typed: _Row, was: _Seen) -> bool:
        """Return goes to the text just typed, unless another window or another field was read to have the keyboard."""
        return not was.any or (row.app, row.window) == (typed.app, typed.window) and (row.id is None or typed.id is None or row.id == typed.id)

    def _row(self, gesture: dict[str, Any], keys: str, was: _Seen, i: Optional[int], now: float) -> _Row:
        send = gesture.get("send") or {}
        row = _Row("press", now, was.app, was.window, name=_text(gesture.get("name")), keys=keys)
        row.sends, row.opens = bool(send), str(gesture.get("do")).startswith("open_")
        row.text = _text(send.get("text") if send else gesture.get("text")) or (was.unsent() if send else "")
        row.thing = was.holds(gesture.get("thing"))
        if send:   # the same name in a list beside proves nothing: it is the title, the name of the field, or an address
            fields = [c for c in was.controls if c.kind == "champ" and c.value]
            row.to = was.holds(send.get("to"), [was.window, *(c.name for c in fields if _holds(c.value, row.text)), *(c.value for c in fields if _fold(c.name) in _TO)])
            row.said = was.words(row.text)
        row.ask, row.why = str(gesture.get("ask") or ""), str(gesture.get("not") or "")
        if i is not None:
            c = was.controls[i]
            row.id, row.role, row.rank, row.box, row.name = c.id, c.kind, i, c.at, c.called
            row.beside, row.shared = was.beside(i), was.shared(i)
        return row

    def _is(self, row: _Row, seen: _Seen, i: int) -> bool:
        """Proven to be the control of that row: the same one for the system, else the same kind, rank, place and name, with the same thing
        beside it: a list that was scrolled puts another control there, and only what stands beside it tells."""
        c = seen.controls[i]
        if row.id is not None or c.id is not None:
            return (row.app, row.id) == (seen.app, c.id)
        return (row.app, row.window, row.rank) == (seen.app, seen.window, i) and seen.there(i, row.role, row.box) is not None \
            and c.called == (row.wrote if row.bare else row.name) and row.beside != "" and row.beside == seen.beside(i, row.bare)

    def _find(self, row: _Row, seen: _Seen) -> Optional[_Control]:
        i = seen.ids.get(row.id, -1) if row.id is not None else row.rank
        return seen.controls[i] if 0 <= i < len(seen.controls) and self._is(row, seen, i) else None

    def _just_after(self, was: _Seen, i: int, then: _Seen) -> Optional[_Control]:
        """The same control in the reading that follows its gesture."""
        c = was.controls[i]
        if then.app != was.app:
            return None
        if c.id is not None:
            return then.controls[then.ids[c.id]] if c.id in then.ids else None
        o = then.there(i, c.kind, c.at) if then.window == was.window else None
        return o if o and (o.name == c.name or c.kind == "champ") and then.beside(i, True) == was.beside(i, True) else None

    def _change(self, row: _Row, was: _Seen, then: _Seen, i: Optional[int], types: bool) -> None:
        c = was.controls[i] if i is not None else None
        o = self._just_after(was, i, then) if i is not None else None
        first, wrote, bare = c.value if c else None, o.value if o else None, False
        if not types:
            if first is None or wrote is None or wrote == first:
                return
        elif wrote is not None and wrote == first:
            if wrote == row.text:
                row.kind = ""   # it already held that
                return
            wrote = None
        elif c and o and c.kind == "champ" and c.id is None and first is None and wrote is None:
            # Its text is all the name it has. One that only holds what was typed may be an error: « 5 chiffres requis ».
            if o.called != c.called and row.text and o.called in (row.text, f"{c.called} {row.text}", f"{row.text} {c.called}"):
                wrote, bare = o.called, True
        if types:
            first = self._led_there(row, c, first)
        self._remember(row, was, then, i, o, first, wrote, bare)

    def _remember(self, row: _Row, was: _Seen, then: _Seen, i: Optional[int], o: Optional[_Control],
                  first: Optional[str], wrote: Optional[str], bare: bool) -> None:
        """The same control changed several times is one row, from the first value to the last."""
        c = was.controls[i] if i is not None else None
        row.kind, row.first, row.bare = "value", first, bare
        row.thing = first if first and (c is None or c.value is None) else ""   # its name in the list it was opened from
        row.name = c.name if c and not bare and (c.value is not None or c.called != first) else ""   # else that is its text
        row.shared = row.shared or not row.name
        if bare:
            row.beside, row.shared = was.beside(i, True), True   # type: ignore[arg-type]
        known = next((r for r in self.rows if r.kind == "value" and i is not None and self._is(r, was, i)), None)
        if known is not None and (known.id is not None or known.bare or known.wrote == first):
            row.first = known.first
            if not bare:
                row.name, row.beside, row.shared = known.name, known.beside, known.shared
            self.rows[self.rows.index(known)] = row
            if known.wrote == first:
                known.shaken = None
        row.wrote = row.now = wrote
        row.read = row.last
        row.window = then.window if then.app == row.app else row.window
        if first and was.any and not was.cut:
            ending = _ENDING_RE.search(first) if wrote is None else None
            row.proofs = frozenset({wrote or row.text, (wrote or row.text) + (ending[0] if ending else "")} - {""} - was.names())
        if c and c.id is not None and (c.value is None or o is not None and o.value is None):
            row.text = ""   # it cannot be read where the others can: a password, even if it is shown later
        if c is None or c.kind in ("champ", "ligne"):
            self._typed = row

    def _led_there(self, row: _Row, c: Optional[_Control], first: Optional[str]) -> Optional[str]:
        """What it held. The click on that very thing and the key that opens its name, just before, are part of its line."""
        if first is None and c is not None and c.kind == "ligne":
            first = c.called
        held = first if first is not None else c.called if c else None
        n, renames = len(self.rows), False
        while n and self.rows[n - 1].kind == "press" and self.rows[n - 1].app == row.app and (self.rows[n - 1].keys == "f2" or ends_line(self.rows[n - 1].keys)):
            n, renames = n - 1, renames or self.rows[n - 1].keys == "f2"
        led = self.rows[n - 1] if n else None
        if led is None or led.kind != "press" or led.keys or led.app != row.app or led.window != row.window:
            return first
        if renames and led.role == "ligne" and held in (None, "", led.name):
            first = led.name
        elif (row.id is None or led.id != row.id) and (held != led.name or led.role != row.role):
            return first
        del self.rows[n - 1:]
        return first

    def _send(self, row: _Row, was: _Seen, typed: Optional[_Row]) -> None:
        row.kind, row.failures = "sent", Counter(self._failures(was, row.text))
        fields = [(i, c) for i, c in enumerate(was.controls) if c.kind == "champ" and _holds(c.called if c.value is None else c.value, row.text)]
        fields = [(i, c) for i, c in fields if c.keyboard] or fields
        i, c = fields[0] if len(fields) == 1 else (-1, None)
        row.field = (c.id,) if c else None
        # What was typed there is this message: one line. Another field may hold the same words.
        for r in [r for r in self.rows if r.kind == "value" and (r.app, r.window) == (row.app, row.window)]:
            if not fields or r.rank < 0:   # where it went was not read
                own = r is typed
            else:
                own = c is not None and (r.id == c.id if c.id is not None else r.rank == i)
            if own and _holds(r.text if r.wrote is None else r.wrote, row.text):
                self.rows.remove(r)

    @staticmethod
    def _failures(seen: _Seen, text: str) -> Iterator[str]:
        """The words of failure on the screen; those of the message itself are not."""
        text = _form(text)
        for shown in map(_form, seen.failing):
            if not text or not _part(shown, text) and _FAILED_RE.search(_fold(shown.replace(text, " "))):
                yield shown

    @staticmethod
    def _under(seen: _Seen, text: str) -> bool:
        """A word of failure just after the message: the same word, higher, may have left the window meanwhile."""
        last = max((i for i, c in enumerate(seen.controls) if c.kind != "champ" and _holds(c.called, text)), default=None)
        return last is not None and any(_FAILED_RE.search(_fold(c.called)) for c in seen.controls[last + 1:last + 3])

    def _shake(self, row: _Row, was: _Seen, now: float) -> bool:
        """An undo, Escape, a Cancel, a window closed: what was read there may no longer hold. False when nothing was."""
        name = "" if row.keys or row.role in ("case", "champ", "ligne", "onglet", "texte") else _fold(row.name)
        undo, everywhere = row.keys in _UNDO_KEYS or bool(_UNDO_RE.search(name)), row.keys.endswith("+q") or bool(_DISCARD_RE.search(name))
        if not undo and not everywhere and row.keys not in _CLOSE_KEYS and not _CLOSE_RE.search(name):
            return False
        ids = {c.id for c in was.controls} - {None}
        # A title moves (« Lettre — Modifié »): one that holds the other is the same window here.
        there = [r for r in self.rows if (r.kind == "value" and r.app or undo and r.kind == "sent") and (not was.any or r.app == was.app and (
            r.id in ids or r.window in was.window or was.window in r.window or everywhere))]
        for r in there:
            r.shaken = now
        return bool(there)

    def _same_aim(self, old: _Row, new: _Row, was: _Seen, i: Optional[int]) -> bool:
        """What was refused is what is done now. A button's name is not enough: « Supprimer » for one file, then for another."""
        if old.opens or new.opens:
            return old.opens and new.opens and old.name == new.name
        if old.app != new.app or "protected" in (old.why, new.why):
            return old.app == new.app and old.why == new.why
        if old.sends or new.sends:
            return old.sends and new.sends and new.text != "" and _form(old.text) == _form(new.text) and old.to == new.to \
                and (new.to != "" or old.window == new.window)
        if old.window != new.window or old.keys != new.keys:
            return False
        if old.waited or new.waited:   # another payment has the same button and the same « Total » beside it: only its thing tells
            return old.name == new.name and old.thing == new.thing != ""
        return i is not None and self._is(old, was, i) and old.text == new.text

    def _see(self, seen: _Seen, now: float, added: Optional[_Row] = None) -> None:
        for row in self.rows if seen.any else ():
            if row.app != seen.app:
                continue
            if row.kind == "value":
                self._read_again(row, seen, now)
            # What was seen to have failed is never said to be sent.
            elif row.kind == "sent" and row.now != "failed" and (row.window == seen.window or row is added):
                self._read_sent(row, seen, row is added and seen.closed)

    def _read_sent(self, row: _Row, seen: _Seen, closed: bool) -> None:
        fields, same = [c for c in seen.controls if c.kind == "champ"], row.window == seen.window
        row.said = row.said or seen.words(row.text)
        if any(_holds(c.called if c.value is None else c.value, row.text) for c in fields) \
                or Counter(self._failures(seen, row.text)) - (row.failures if same else Counter()) or self._under(seen, row.text):
            row.now = "failed"
        # Its text left the field it was read in: that field is there without it, or closed with its window. Anything else, such as
        # « Send without a subject? », proves nothing.
        elif row.field and (closed or any((c.id,) == row.field for c in fields) and (row.field[0] is not None or same and not seen.cut)):
            row.now = "gone"

    def _read_again(self, row: _Row, seen: _Seen, now: float) -> None:
        c, held = self._find(row, seen), None
        # After Return, a field with no name that is still written in proves nothing: its text may be refused.
        if c is not None and (not row.entered or row.name or c.keyboard is False or c.ends):
            held, typed = c.called if row.bare else c.value, _form(row.text)
            if held and row.wrote is None and typed and _form(held).count(typed) > _form(row.first or "").count(typed):
                row.wrote = held   # it landed late
        elif (row.entered or row.renamed) and row.first and row.window == seen.window and not seen.cut:
            new = next(iter(row.proofs & seen.names()), None)
            old = any(_part(t, row.first) for t in seen.texts())
            if new and not old:
                row.wrote, row.name, row.beside, row.renamed, held = new, "", "", True, new
            elif old and not new:
                held = row.first
        if held is None or c is not None and c.cut and row.wrote is not None and held != row.wrote and _part(held, row.wrote):
            return
        row.now, row.read = held, now
        if row.shaken is not None and held == row.wrote and now - row.shaken >= SETTLED:
            row.shaken = None   # it was about something else

    def _forget(self, now: float) -> None:
        self.rows = [r for r in self.rows if now - r.last < KEEP]
        self._typed = self._typed if self._typed in self.rows else None
        while len(self.rows) > ROWS:
            oldest = min(self.rows, key=lambda r: r.last)
            self._lost = oldest.last
            self.rows.remove(oldest)

    # ── The answer ───────────────────────────────────────────────────────────

    def answer(self, lang: str, working: bool = False) -> dict[str, Any]:
        """{"text": the counts, for the voice, "lines": [[heading, line, …], …]}."""
        with self._lock:
            return self._answer(lang, working)

    def _answer(self, lang: str, working: bool) -> dict[str, Any]:
        now, asked, self._asked = self.clock(), self._asked, None
        self._forget(now)
        words = WORDS.get(lang, WORDS["en"])
        say = _Lines(words, asked, Counter((r.app, r.name) for r in self.rows if r.kind == "value"))
        groups: dict[str, list[str]] = {name: [] for name in ("sent", "check", "changed", "not", "doubt", "open")}
        count, pressed, backs = Counter(), Counter(), []
        for row in self.rows:
            kind = row.kind
            if kind in ("value", "sent"):
                sure = row.shaken is None and row.now is not None and row.now == ("gone" if row.sends else row.wrote)
                kind = "doubt" if not sure else "sent" if row.sends else "back" if row.first == row.wrote else "changed"
            count["doubt" if kind in ("press", "agent") else kind] += 1
            if kind == "press":
                pressed[say.label(row)] += 1
            elif kind == "back":
                backs.append(say.line(row))
            else:
                groups["doubt" if kind == "agent" else kind].append(say.line(row))
        groups["changed"] += backs
        if pressed:
            groups["doubt"].append(words["folded"].format(", ".join(name + (f" ×{n}" if n > 1 else "") for name, n in pressed.items())))
        groups["open"] = [", ".join(dict.fromkeys(groups["open"]))] if groups["open"] else []
        lines = [[words["heads"][name], *found] for name, found in groups.items() if found]
        text = [words[name][count[name] > 1].format(n=count[name]) for name in ("sent", "check", "changed", "not", "doubt") if count[name]]
        if self._latest is None or now - self._latest >= KEEP:
            text = [words["old"]]
        else:
            text.append(words["end" if text else "none"].format(t=say.hour(max(self._first, now - KEEP, self._lost or 0.0))))
        if working:
            text.append(words["working"])
            lines.append([words["working"]])
        return {"text": " ".join(text), "lines": lines}


class _Lines:
    """The lines, in one language."""

    def __init__(self, words: dict[str, Any], asked: Optional[float], named: Counter):
        self.words, self.asked, self.named, self.colon = words, asked, named, words["colon"]

    def hour(self, at: float) -> str:
        t = time.localtime(at)
        if self.words is WORDS["fr"]:
            return f"{t.tm_hour} h {t.tm_min:02d}" if t.tm_min else f"{t.tm_hour} h"
        return f"{t.tm_hour}:{t.tm_min:02d}"

    def quote(self, text: str) -> str:
        return self.words["quotes"].format(_short(text))

    def beside(self, row: _Row) -> str:
        """What tells it from another of the same name, in its window or in this list."""
        return row.beside if row.shared or self.named[row.app, row.name] > 1 else ""

    def label(self, row: _Row, held: Optional[str] = "") -> str:
        """What a gesture went to: its name and what tells it apart, else what it held if that is given."""
        if row.role == "son":
            return self.words["sound"]
        if row.keys and row.kind != "value":
            return self.quote(row.keys)
        beside = self.beside(row)
        return f"{self.quote(row.name)} ({self.quote(beside)})" if row.name and beside else self.quote(row.name or beside or row.thing or held or "?")

    def value(self, row: _Row, value: str) -> str:
        return _short(value) if row.role == "son" else self.words["box"][value] if row.role != "champ" and value in self.words["box"] else self.quote(value)

    def line(self, row: _Row) -> str:
        words = self.words
        if row.kind == "agent":
            return words["agent"]
        if row.kind == "open":
            return self.quote(row.name)
        if row.why == "protected":   # nothing of what it holds
            return self.quote(_app(row.app) or "?") + self.colon + words["protected"]
        if row.kind == "value":
            told = self.change(row)
        elif row.sends and (row.said or not row.why):
            told = self.quote(row.said or "?")
            told = words["to"].format(_short(row.to), told) if row.to else told
            told += f", {words['shaken']}" if row.shaken is not None else ""
        else:
            name, thing = row.keys or row.name, row.thing or (row.beside if row.shared else "")
            told = f"{_short(name)} {self.quote(thing)}" if name and thing and thing not in name else self.quote(name or thing or "?")
        end = words["refused"].get(row.why) if row.why else words["pressed"].get(row.ask) if row.kind == "check" else None
        told += self.colon + end if end else ""
        where = [_short(_app(row.app)), _short(row.window) if row.kind == "value" and row.window != row.app else ""]
        told += " · " + ", ".join(t for t in where if t) if any(where) else ""
        if row.kind == "value" and row.shaken is None and None not in (row.now, row.wrote) and (self.asked is None or row.read < self.asked):
            told += " " + words["read"].format(t=self.hour(row.read))
        return told

    def change(self, row: _Row) -> str:
        words, beside = self.words, self.beside(row)
        named = bool(row.name or beside)
        # After Return the field may have emptied itself: its text went somewhere, and where was not read.
        lost = row.now is None or row.wrote is None or row.entered and row.now == "" != row.wrote
        if row.wrote is None or lost and row.shaken is None and (named or not row.first):
            return self.label(row) + self.colon + words["unread"]
        old, new = _piece(row.first or "", row.wrote)
        if row.first == row.wrote:
            told = self.label(row, row.first if row.role in ("champ", "ligne", "") else "") + self.colon + words["back"]
        elif row.role == "son" or old and new:
            told = self.label(row) + self.colon if named or row.role not in ("champ", "ligne", "") else ""
            told += f"{self.value(row, old)} → {self.value(row, new)}"
        else:
            names = ", ".join(self.quote(n) for n in (row.name, beside) if n)
            told = words["wrote" if new else "cleared"].format(self.quote(new or old)) + (f" ({names})" if names else "")
        if row.shaken is not None:
            return f"{told}, {words['shaken']}"
        if lost:
            return told + self.colon + words["unread"]
        if row.now == row.wrote:
            return told
        now = row.now if row.role == "champ" else words["box"].get(row.now, row.now)
        return f"{told}, {words['now'].format(self.quote(now)) if now else words['empty']}"


def _app(name: str) -> str:
    return re.sub(r"(?i)\.exe$", "", name)


def _short(text: str) -> str:
    """What a page wrote cannot close our quotes."""
    text = re.sub("[«»“”„]", '"', text)
    return text if len(text) <= SHOWN else text[:SHOWN - 1].rstrip() + "…"


def _piece(old: str, new: str) -> tuple[str, str]:
    """What went and what came: a long text is cut to the piece that changed, at whole words and whole numbers."""
    if max(len(old), len(new)) <= SHOWN:
        return old, new
    a, b = _middle(_WORD_RE.findall(old), _WORD_RE.findall(new))
    pieces = " ".join(a), " ".join(b)
    return pieces if _short(pieces[0]) != _short(pieces[1]) else _middle(old, new)   # one word longer than a line


def _middle(old: Sequence[str], new: Sequence[str]) -> tuple[Any, Any]:
    """The two without what they start with and end with alike."""
    a, b, most = 0, 0, min(len(old), len(new))
    while a < most and old[a] == new[a]:
        a += 1
    while b < most - a and old[-1 - b] == new[-1 - b]:
        b += 1
    return old[a:len(old) - b], new[a:len(new) - b]


WORDS: dict[str, dict[str, Any]] = {
    "fr": {
        "sent": ("J'ai appuyé sur Envoyer pour un message. S'il est arrivé, je ne peux pas le voir.",
                 "J'ai appuyé sur Envoyer pour {n} messages. S'ils sont arrivés, je ne peux pas le voir."),
        "check": ("J'ai appuyé sur un bouton qui paie, publie ou supprime : vérifie-le toi-même.",
                  "J'ai appuyé sur {n} boutons qui paient, publient ou suppriment : vérifie-les toi-même."),
        "changed": ("J'ai changé une chose.", "J'ai changé {n} choses."),
        "not": ("Il y a une chose que je n'ai pas faite.", "Il y a {n} choses que je n'ai pas faites."),
        "doubt": ("Il y a un geste que je n'ai pas pu vérifier.", "Il y a {n} gestes que je n'ai pas pu vérifier."),
        "end": "Tout est écrit là, depuis {t}.", "none": "Je n'ai rien changé depuis {t}.", "working": "Je n'ai pas fini.",
        "old": "Je n'ai plus le détail. Les gestes d'avant sont dans la page de Talaria.",
        "heads": {"sent": "J'ai appuyé sur Envoyer", "check": "À vérifier toi-même", "changed": "Changé", "not": "Pas fait", "doubt": "Pas vérifié", "open": "Ouvert"},
        "quotes": "« {} »", "colon": " : ", "to": "À {} : {}", "box": {"on": "activé", "off": "désactivé"}, "sound": "Son",
        "wrote": "Écrit : {}", "cleared": "Effacé : {}", "back": "changé, puis remis comme avant",
        "now": "mais maintenant c'est {}", "empty": "mais maintenant c'est vide", "shaken": "puis annulé ou fermé",
        "unread": "écrit, mais je n'ai pas pu le relire", "read": "(lu à {t})",
        "refused": {"yes": "tu n'as pas dit oui", "stopped": "tu m'as arrêté"}, "protected": "fenêtre protégée, je n'y touche pas",
        "pressed": {"yes": "j'ai appuyé après ton oui", "off": "j'ai appuyé sans te demander, les validations sont coupées"},
        "folded": "Appuyé, sans rien pouvoir lire de plus : {}", "agent": "Confié à ton agent : ce qu'il a fait, je ne le vois pas, lis sa réponse.",
    },
    "en": {
        "sent": ("I pressed Send on one message. Whether it arrived, I can't see.", "I pressed Send on {n} messages. Whether they arrived, I can't see."),
        "check": ("I pressed a button that pays, publishes or deletes: check it yourself.", "I pressed {n} buttons that pay, publish or delete: check them yourself."),
        "changed": ("I changed one thing.", "I changed {n} things."),
        "not": ("There's one thing I didn't do.", "There are {n} things I didn't do."),
        "doubt": ("There's one step I couldn't check.", "There are {n} steps I couldn't check."),
        "end": "It's all written here, since {t}.", "none": "I haven't changed anything since {t}.", "working": "I'm not done yet.",
        "old": "I no longer have the details. The earlier steps are on Talaria's page.",
        "heads": {"sent": "I pressed Send", "check": "Check it yourself", "changed": "Changed", "not": "Not done", "doubt": "Not checked", "open": "Opened"},
        "quotes": "“{}”", "colon": ": ", "to": "To {}: {}", "box": {"on": "on", "off": "off"}, "sound": "Sound",
        "wrote": "Wrote {}", "cleared": "Cleared {}", "back": "changed, then put back as it was",
        "now": "but now it's {}", "empty": "but now it's empty", "shaken": "then undone or closed",
        "unread": "typed, but I couldn't read it back", "read": "(read at {t})",
        "refused": {"yes": "you didn't say yes", "stopped": "you stopped me"}, "protected": "protected window, I don't touch it",
        "pressed": {"yes": "I pressed it after your yes", "off": "I pressed it without asking, approvals are off"},
        "folded": "Pressed, with nothing more to read: {}", "agent": "Handed to your agent: I can't see what it did, read its answer.",
    },
    "es": {
        "sent": ("He pulsado Enviar en un mensaje. Si ha llegado, no puedo verlo.", "He pulsado Enviar en {n} mensajes. Si han llegado, no puedo verlo."),
        "check": ("He pulsado un botón que paga, publica o borra: compruébalo tú.", "He pulsado {n} botones que pagan, publican o borran: compruébalos tú."),
        "changed": ("He cambiado una cosa.", "He cambiado {n} cosas."),
        "not": ("Hay una cosa que no he hecho.", "Hay {n} cosas que no he hecho."),
        "doubt": ("Hay un paso que no he podido comprobar.", "Hay {n} pasos que no he podido comprobar."),
        "end": "Está todo escrito aquí, desde las {t}.", "none": "No he cambiado nada desde las {t}.", "working": "Todavía no he terminado.",
        "old": "Ya no tengo el detalle. Los pasos de antes están en la página de Talaria.",
        "heads": {"sent": "He pulsado Enviar", "check": "Compruébalo tú", "changed": "Cambiado", "not": "Sin hacer", "doubt": "Sin comprobar", "open": "Abierto"},
        "quotes": "«{}»", "colon": ": ", "to": "A {}: {}", "box": {"on": "activado", "off": "desactivado"}, "sound": "Sonido",
        "wrote": "Escrito: {}", "cleared": "Borrado: {}", "back": "cambiado y luego devuelto a como estaba",
        "now": "pero ahora es {}", "empty": "pero ahora está vacío", "shaken": "luego deshecho o cerrado",
        "unread": "escrito, pero no he podido releerlo", "read": "(leído a las {t})",
        "refused": {"yes": "no dijiste que sí", "stopped": "me paraste"}, "protected": "ventana protegida, no la toco",
        "pressed": {"yes": "lo pulsé después de tu sí", "off": "lo pulsé sin preguntarte, las confirmaciones están desactivadas"},
        "folded": "Pulsado, sin poder leer nada más: {}", "agent": "Se lo pasé a tu agente: no veo lo que hizo, lee su respuesta.",
    },
    "de": {
        "sent": ("Ich habe bei einer Nachricht auf Senden gedrückt. Ob sie angekommen ist, sehe ich nicht.",
                 "Ich habe bei {n} Nachrichten auf Senden gedrückt. Ob sie angekommen sind, sehe ich nicht."),
        "check": ("Ich habe einen Knopf gedrückt, der bezahlt, veröffentlicht oder löscht: Schau bitte selbst nach.",
                  "Ich habe {n} Knöpfe gedrückt, die bezahlen, veröffentlichen oder löschen: Schau bitte selbst nach."),
        "changed": ("Ich habe eine Sache geändert.", "Ich habe {n} Sachen geändert."),
        "not": ("Eine Sache habe ich nicht gemacht.", "{n} Sachen habe ich nicht gemacht."),
        "doubt": ("Einen Schritt konnte ich nicht prüfen.", "{n} Schritte konnte ich nicht prüfen."),
        "end": "Hier steht alles, seit {t}.", "none": "Ich habe seit {t} nichts geändert.", "working": "Ich bin noch nicht fertig.",
        "old": "Die Einzelheiten habe ich nicht mehr. Die früheren Schritte stehen auf der Talaria-Seite.",
        "heads": {"sent": "Auf Senden gedrückt", "check": "Schau selbst nach", "changed": "Geändert", "not": "Nicht gemacht",
                  "doubt": "Nicht geprüft", "open": "Geöffnet"},
        "quotes": "„{}“", "colon": ": ", "to": "An {}: {}", "box": {"on": "an", "off": "aus"}, "sound": "Ton",
        "wrote": "Geschrieben: {}", "cleared": "Geleert: {}", "back": "geändert, dann wieder wie vorher",
        "now": "aber jetzt steht da {}", "empty": "aber jetzt ist es leer", "shaken": "dann rückgängig gemacht oder geschlossen",
        "unread": "getippt, aber ich konnte es nicht nachlesen",
        "read": "(gelesen um {t})",
        "refused": {"yes": "du hast nicht Ja gesagt", "stopped": "du hast mich gestoppt"}, "protected": "geschütztes Fenster, da gehe ich nicht ran",
        "pressed": {"yes": "nach deinem Ja gedrückt", "off": "ohne Rückfrage gedrückt, die Bestätigungen sind aus"},
        "folded": "Gedrückt, mehr war nicht zu lesen: {}", "agent": "An deinen Agenten übergeben: Was er gemacht hat, sehe ich nicht, lies seine Antwort.",
    },
}
