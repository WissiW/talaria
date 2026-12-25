"""Zero-model 4-language (FR/EN/ES/DE) scroll and browser back/forward routing for Windows and Linux.

Brings macOS FastPath.swift's scroll and browser-navigation shortcuts to Windows and Linux using a
small declarative JSON table (`fastpath_table.json`) and Python stdlib only, while letting `Driver`
(and `Policy.app_blocked` / `Policy.page_blocked`) decide alone what is allowed on the current window.

Scope (intentionally narrow):
- Only `scroll` (`up`/`down`, top/bottom, and `<= 10 s` repeat after a successful scroll on the same
  window), browser-only `back`/`forward` (`safety.on_web`), and `stop` are parsed. Clicks, app
  launches, arbitrary keys, and replies to a pending Talaria question stay with the brain.
- Accepts ONLY raw human speech/typed text (`source == "human"`, never errands, background tasks,
  or screen text).
- Allows commas around short spoken fillers (e.g. `"Bon, descends"`, `"OK, scroll down, please"`)
  and refusal/wait words for stop (`"Non, arrête !"`), while rejecting multi-clause commas.
"""

from __future__ import annotations

import functools
import json
import re
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from .driver import OURS, INPUT_ACTIONS, Ended, is_overlay
from .i18n import tr

TABLE_PATH = Path(__file__).resolve().parent / "fastpath_table.json"
MAX_UTTERANCE_CHARS = 160
REPEAT_WINDOW_SECONDS = 10.0
END_SCROLL_STEPS = 6

_CONTRACTION_RE = re.compile(r"n['’‘]t\b")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_SPACE_RE = re.compile(r"\s+")
_HARD_CLAUSE_PUNCT_RE = re.compile(r"[;&+/\\]|(?:\.\s)|(?:\.\w)")
_GREETING_BON_RETOUR_RE = re.compile(r"\bbon\s+retour\b")
# Explicit ECMAScript \s character class so trailing whitespace matches companion words.js isQuestion() 1-to-1
# (e.g. U+FEFF matches, U+0085 does not).
_QUESTION_END_RE = re.compile(
    r"[?？][ \t\n\r\f\v\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff»\"”'’)\]]*$"
)
_WINDOW_MARK_RE = re.compile(r"[\s*●•]+")

_BROWSER_EXES: frozenset[str] = frozenset({
    "arc", "brave", "brave-browser", "brave-browser-stable", "chrome", "chromium",
    "chromium-browser", "comet", "dia", "duckduckgo", "edge", "epiphany", "falkon",
    "firefox", "firefox-bin", "firefox-esr", "floorp", "google chrome", "google-chrome",
    "google-chrome-beta", "google-chrome-canary", "google-chrome-stable", "librewolf",
    "microsoft edge", "microsoft-edge", "microsoft-edge-beta", "microsoft-edge-dev",
    "microsoft-edge-stable", "midori", "mozilla firefox", "msedge", "opera", "orion",
    "safari", "thorium", "tor browser", "ungoogled-chromium", "vivaldi", "vivaldi-bin",
    "waterfox", "yandex", "zen", "zen-browser",
})


def _is_browser_app(app: str) -> bool:
    """Exact normalized browser executable/application-name match (never unanchored substrings like 'chrom')."""
    base = re.split(r"[/\\]", str(app or "").strip())[-1].lower()
    if base.endswith(".exe"):
        base = base[:-4]
    return base.strip() in _BROWSER_EXES


def _same_window(expected: Any, app: str, title: str) -> bool:
    """Matches `driver.still_in_front` app/title normalization for bubble handoff windows."""
    if not isinstance(expected, dict) or not app:
        return False
    exp_app = str(expected.get("app") or "").strip()
    exp_title = _WINDOW_MARK_RE.sub(" ", str(expected.get("title") or "")).strip()
    cur_title = _WINDOW_MARK_RE.sub(" ", str(title or "")).strip()
    return bool(exp_app) and exp_app == app and exp_title == cur_title


def _admitted_screen(app: str, title: str, cmd_kind: str) -> bool:
    if not app or title in OURS or is_overlay(app, title):
        return False
    if cmd_kind in ("back", "forward") and not _is_browser_app(app):
        return False
    return True


def is_question(text: Any, choices: Any = None) -> bool:
    """Matches companion `words.js` `isQuestion(text)` (including quotes, full-width ？, multiline, and choices)."""
    if choices:
        return True
    return bool(_QUESTION_END_RE.search(str(text or "")))


def _has_disallowed_chars(text: str) -> bool:
    """Reject control/format chars (newlines, tabs, zero-width) and non-Latin letters (homoglyphs)."""
    for ch in text:
        cat = unicodedata.category(ch)
        if cat in ("Cc", "Cf"):
            return True
        if cat.startswith("L"):
            name = unicodedata.name(ch, "")
            if "LATIN" not in name:
                return True
    return False


def normalize(utterance: str) -> str:
    """Fold German sharp-s, English n't contractions and accents into space-separated ASCII words."""
    s = str(utterance or "")
    s = s.replace("ß", "ss").replace("ẞ", "ss")
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.lower()
    s = _CONTRACTION_RE.sub("nt", s)
    s = _NON_ALNUM_RE.sub(" ", s)
    return _SPACE_RE.sub(" ", s).strip()


def _protected_message() -> str:
    return tr(
        "C'est une fenêtre protégée : je n'y touche pas.",
        "That is a protected window: I will not touch it.",
        "Es una ventana protegida: no la toco.",
        "Das ist ein geschütztes Fenster: Ich fasse es nicht an.",
    )


def _scroll_failed_message() -> str:
    return tr(
        "Je n'ai pas pu finir de défiler.",
        "I could not finish scrolling.",
        "No pude terminar de desplazar.",
        "Ich konnte nicht zu Ende scrollen.",
    )


def _window_gone_message() -> str:
    return tr(
        "Je ne retrouve plus la fenêtre dont tu parlais.",
        "I can't find the window you were talking about any more.",
        "Ya no encuentro la ventana de la que hablabas.",
        "Ich finde das Fenster nicht mehr, von dem du gesprochen hast.",
    )


@functools.lru_cache(maxsize=4)
def load_table(path: Optional[Path] = None) -> dict[str, Any]:
    target = path or TABLE_PATH
    return json.loads(target.read_text(encoding="utf-8"))


@dataclass
class _LastScroll:
    direction: str
    amount: int
    at: float
    app: str
    title: str


class FastPath:
    """Narrow 4-language parser and `Driver`-delegated runner for Windows/Linux scroll and browser back/forward."""

    def __init__(
        self,
        table: Optional[dict[str, Any]] = None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ):
        t = table if table is not None else load_table()
        self._clock = clock
        self._last_scroll: Optional[_LastScroll] = None

        self.allowed_noise = tuple(sorted(t["allowed_noise_tags"], key=len, reverse=True))
        self._noise_re = (
            re.compile("|".join(re.escape(tag) for tag in self.allowed_noise), re.IGNORECASE)
            if self.allowed_noise
            else None
        )
        self.polite_prefixes = tuple(sorted(t["polite_prefixes"], key=len, reverse=True))
        self.fillers = sorted(t["fillers"], key=len, reverse=True)
        self.comma_lead_ins = frozenset(t["comma_lead_ins"])
        self.joiners = tuple(t["compound_joiners"])
        self.negations = frozenset(t["negation_tokens"])
        self.q_starters = sorted(t["question_starters"], key=len, reverse=True)
        self.inj_markers = tuple(t["injection_markers"])
        self.stops = frozenset(t["stops"])
        self.short_stop_words = frozenset(t["short_stop_words"])
        self.short_stop_fillers = frozenset(t["short_stop_fillers"])
        self.back = frozenset(t["back"])
        self.forward = frozenset(t["forward"])
        self.scroll_down_end = frozenset(t["scroll"]["down_end"])
        self.scroll_up_top = frozenset(t["scroll"]["up_top"])
        self.scroll_down = frozenset(t["scroll"]["down"])
        self.scroll_up = frozenset(t["scroll"]["up"])
        self.repeat_scroll = frozenset(t["repeat_scroll"])

    def _strip_allowed_noise(self, raw: str) -> Optional[str]:
        s = self._noise_re.sub(" ", raw) if self._noise_re is not None else raw
        if "[" in s or "]" in s:
            return None
        return s.strip()

    def _commas_are_single_clause(self, text: str) -> bool:
        """Allow commas ONLY when every extra segment is a short filler/interjection
        (e.g. 'Non, arrête !', 'Bon, descends, s'il te plaît'), rejecting multi-clause commands."""
        if "," not in text:
            return True
        parts = [normalize(p) for p in text.split(",")]
        non_empty = [p for p in parts if p]
        if len(non_empty) <= 1:
            return True
        non_filler = 0
        for seg in non_empty:
            if seg in self.comma_lead_ins or seg in self.fillers:
                continue
            words = seg.split()
            if words and all(w in self.comma_lead_ins for w in words):
                continue
            non_filler += 1
            if non_filler > 1:
                return False
        return True

    def _is_short_stop(self, text: str) -> bool:
        words = text.split()
        if not words or len(words) > 4:
            return False
        return any(w in self.short_stop_words for w in words) and all(
            w in self.short_stop_words or w in self.short_stop_fillers for w in words
        )

    def parse(self, raw_utterance: str, *, source: str = "human") -> Optional[dict[str, Any]]:
        """Parse a raw human utterance into `scroll`, `repeat_scroll`, `back`, `forward`, or `stop`."""
        if source != "human" or not isinstance(raw_utterance, str):
            return None
        raw = raw_utterance.strip()
        if not raw or len(raw) > MAX_UTTERANCE_CHARS or _has_disallowed_chars(raw):
            return None
        cleaned = self._strip_allowed_noise(raw)
        if not cleaned:
            return None
        raw_low = cleaned.lower()
        if any(marker in raw_low for marker in self.inj_markers):
            return None
        if _HARD_CLAUSE_PUNCT_RE.search(cleaned):
            return None
        if not self._commas_are_single_clause(cleaned):
            return None

        norm_full = normalize(cleaned)
        if not norm_full:
            return None
        # Reject contiguous "bon retour" greetings (even with wake word/fillers like "Bon retour, Talaria !"),
        # while still allowing a deliberate comma-separated command like "Bon, retour".
        folded_keep_comma = unicodedata.normalize("NFD", cleaned.replace("ß", "ss").replace("ẞ", "ss"))
        folded_keep_comma = "".join(ch for ch in folded_keep_comma if unicodedata.category(ch) != "Mn").lower()
        if _GREETING_BON_RETOUR_RE.search(folded_keep_comma):
            return None

        starts_polite = any(norm_full.startswith(p + " ") for p in self.polite_prefixes)
        has_qmark = ("?" in cleaned) or ("？" in cleaned)
        if has_qmark and not starts_polite:
            return None
        if not starts_polite:
            for starter in self.q_starters:
                if norm_full == starter or norm_full.startswith(starter + " "):
                    return None

        text = f" {norm_full} "
        for filler in self.fillers:
            text = text.replace(f" {filler} ", " ")
        text = _SPACE_RE.sub(" ", text).strip()
        if not text:
            return None

        padded = f" {text} "
        if any(joiner in padded for joiner in self.joiners):
            return None

        full_tokens = norm_full.split()
        # Exact stop idioms ("never mind") before general negation check, still rejecting negated stops.
        if norm_full in self.stops or text in self.stops:
            if not any(tok in ("pas", "dont", "not", "nicht", "no") for tok in full_tokens):
                return {"kind": "stop"}

        hard_negations = self.negations - {"no", "plus"}
        if any(tok in hard_negations for tok in full_tokens):
            return None

        if self._is_short_stop(text):
            return {"kind": "stop"}

        if "no" in full_tokens:
            return None

        # Exact French "plus bas"/"plus haut"/"un peu plus" checked before rejecting bare "plus" negations.
        if text in self.scroll_down:
            return {"kind": "scroll", "direction": "down", "amount": 10}
        if text in self.scroll_up:
            return {"kind": "scroll", "direction": "up", "amount": 10}
        if text in self.repeat_scroll:
            return {"kind": "repeat_scroll"}
        if "plus" in full_tokens:
            return None

        if text in self.back:
            return {"kind": "back"}
        if text in self.forward:
            return {"kind": "forward"}
        if text in self.scroll_down_end:
            return {"kind": "scroll", "direction": "down", "amount": 100}
        if text in self.scroll_up_top:
            return {"kind": "scroll", "direction": "up", "amount": 100}

        return None

    def calls_for(self, cmd: dict[str, Any]) -> list[dict[str, Any]]:
        """Build the Windows/Linux `Driver.run()` tool-call list for scroll or browser back/forward."""
        kind = cmd.get("kind")
        if kind == "scroll":
            direction = str(cmd["direction"])
            amount = int(cmd.get("amount") or 10)
            if amount >= 100:
                return [
                    {"call_id": f"fp-{i}", "name": "scroll", "args": {"direction": direction, "amount": 30}}
                    for i in range(END_SCROLL_STEPS)
                ]
            return [{"call_id": "fp-0", "name": "scroll", "args": {"direction": direction, "amount": amount}}]
        if kind in ("back", "forward"):
            key = "alt+left" if kind == "back" else "alt+right"
            return [{"call_id": "fp-0", "name": "press_keys", "args": {"keys": key}}]
        return []

    def forget(self) -> None:
        self._last_scroll = None

    def instead(
        self,
        task: dict[str, Any],
        driver: Any,
        cancelled: Callable[[], bool],
        send: Callable[[dict[str, Any]], None],
        keep: Callable[[str, str], None],
        *,
        answering_question: bool = False,
    ) -> Optional[dict[str, Any]]:
        """Windows and Linux fast path before any screenshot or model call.

        Returns `None` when the request was handled directly through `driver` (executed, refused, or
        ended by the driver's own policy), or returns `task` unchanged to defer to the brain.
        """
        if not task or task.get("errand") or task.get("behind") or task.get("image") or answering_question:
            self.forget()
            return task
        if not callable(getattr(driver, "_look", None)) or not callable(getattr(driver, "run", None)):
            self.forget()
            return task

        # If the companion expanded a choice reply ("retour (2. Retour)"), never hijack it as navigation.
        if "said" in task and task.get("text") and str(task["text"]).strip() != str(task["said"] or "").strip():
            self.forget()
            return task

        words = str((task["said"] if "said" in task else task.get("text")) or "")
        source = str(task.get("source") or "human")
        cmd = self.parse(words, source=source)
        if cmd is None or cmd["kind"] == "stop":
            self.forget()
            return task

        # Skip accessibility capture on repeat_scroll when there is nothing unexpired to repeat.
        if cmd["kind"] == "repeat_scroll":
            last = self._last_scroll
            now = self._clock()
            if last is None or not (0.0 <= (now - last.at) <= REPEAT_WINDOW_SECONDS):
                self.forget()
                return task

        # Look at the active window (accessibility/title only, no screenshot) so Driver decides safety alone.
        driver._look(with_image=False)
        # Active window was just freshly read: clear any stale post-network-gap `waited` flag before stepping.
        if hasattr(driver, "waited"):
            driver.waited = False
        front_app = str(getattr(driver.screen, "app", "") or "").strip()
        front_title = str(getattr(driver.screen, "title", "") or "").strip()
        hidden = bool(getattr(driver.screen, "hidden", False))
        task_id = task.get("id")
        expected_window = task.get("window") if "window" in task else None

        # Bubble handoff: confirm the captured window still matches the confirmed window before acting.
        if expected_window is not None and not _same_window(expected_window, front_app, front_title):
            self.forget()
            send({"type": "done", "id": task_id, "text": _window_gone_message()})
            return None

        # Protected window already hidden by Driver.Policy: refuse directly without triggering Driver.step refresh.
        if hidden:
            self.forget()
            msg = _protected_message()
            keep(words, msg)
            send({"type": "done", "id": task_id, "text": msg})
            return None

        # Fail closed to the brain on unknown, Talaria-owned, overlay, or non-browser (for back/forward) windows.
        if not _admitted_screen(front_app, front_title, cmd["kind"]):
            self.forget()
            return task

        if cmd["kind"] == "repeat_scroll":
            last = self._last_scroll
            now = self._clock()
            if (
                last is None
                or not (0.0 <= (now - last.at) <= REPEAT_WINDOW_SECONDS)
                or last.app != front_app
                or last.title != front_title
            ):
                self.forget()
                return task
            cmd = {"kind": "scroll", "direction": last.direction, "amount": last.amount}

        calls = self.calls_for(cmd)
        if not calls:
            self.forget()
            return task

        def _told(call: dict[str, Any], out: Optional[dict[str, Any]]) -> None:
            # Emit action/result lifecycle events so companion arms Escape and closes any approval state.
            about = {"id": task_id, "call_id": call.get("call_id")}
            if out is None:
                shown = driver.for_app(call) if callable(getattr(driver, "for_app", None)) else call
                send({"type": "action", "id": task_id, "call": shown})
                return
            send({"type": "result", **about, "name": call.get("name"), "ok": bool(out.get("ok", True))})

        # Revalidate the admitted screen right before any input call so Driver refreshes
        # (_renumber / _find_again during first-session approval) can never dispatch to a drifted window.
        drift_reason: list[str] = []
        orig_raw_call = getattr(driver, "raw_call", None)
        if callable(orig_raw_call):
            def _guarded_raw_call(args: dict[str, Any]) -> Any:
                if str(args.get("action") or "") in INPUT_ACTIONS:
                    cur = driver.screen
                    cur_app = str(getattr(cur, "app", "") or "").strip()
                    cur_title = str(getattr(cur, "title", "") or "").strip()
                    if expected_window is not None and not _same_window(expected_window, cur_app, cur_title):
                        drift_reason.append("window_gone")
                        raise Ended("moved")
                    if bool(getattr(cur, "hidden", False)):
                        drift_reason.append("protected")
                        raise Ended("moved")
                    if cur_app != front_app or not _admitted_screen(cur_app, cur_title, cmd["kind"]):
                        raise Ended("moved")
                return orig_raw_call(args)

            driver.raw_call = _guarded_raw_call
        try:
            results = driver.run(calls, cancelled, _told)
        finally:
            if callable(orig_raw_call):
                driver.raw_call = orig_raw_call
        if cancelled() or not results:
            self.forget()
            return None

        outs = [r.get("result") for r in results if isinstance(r, dict) and isinstance(r.get("result"), dict)]
        if not outs:
            self.forget()
            return task

        first_fail = next((o for o in outs if not o.get("ok", True)), None)
        if first_fail is not None:
            self.forget()
            if drift_reason:
                if drift_reason[0] == "window_gone":
                    send({"type": "done", "id": task_id, "text": _window_gone_message(), "ended": True})
                    return None
                if drift_reason[0] == "protected":
                    msg = _protected_message()
                    keep(words, msg)
                    send({"type": "done", "id": task_id, "text": msg})
                    return None
            if first_fail.get("ended"):
                msg = str(first_fail["ended"])
                keep(words, msg)
                send({"type": "done", "id": task_id, "text": msg, "ended": True})
                return None
            if first_fail.get("refused"):
                msg = _protected_message()
                keep(words, msg)
                send({"type": "done", "id": task_id, "text": msg})
                return None
            # Step 1 failed cleanly without side effects -> defer to brain; partial batch failure stops cleanly.
            if first_fail is outs[0]:
                return task
            msg = _scroll_failed_message()
            keep(words, msg)
            send({"type": "done", "id": task_id, "text": msg})
            return None

        if cmd["kind"] == "scroll":
            self._last_scroll = _LastScroll(
                direction=str(cmd["direction"]),
                amount=int(cmd["amount"]),
                at=self._clock(),
                app=front_app,
                title=front_title,
            )
            label = f"scroll {cmd['direction']}"
        else:
            self.forget()
            label = str(cmd["kind"])

        keep(words, label)
        send({"type": "done", "id": task_id, "text": "", "quiet": True})
        return None
