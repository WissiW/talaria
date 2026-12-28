"""What one call of Hermes's own `computer_use` has to ask, in a conversation: Talaria Live's rule (safety.yes_for), on the last capture."""

from __future__ import annotations

import json
import re
from typing import Any, Iterable, NamedTuple, Optional

from .driver import _PASTE_RE
from .safety import (CLICK_ACTIONS, Policy, amounts, canon_keys, cover, declared, dialog_asks, for_good, is_bin, pays_here, plain, pressed_keys, presses,
                     sends_out, small_window, way_out, yes_for)
from .tracker import ScreenState

Named = tuple[str, str]   # a control's kind, its name
_READS_ONLY = ("shot()", "refresh()")   # the two programs that only look, as Hermes tells them apart
_BUTTONS = ("bouton", "lien", "contrôle")
_PASTE_KEYS_RE = re.compile(r"\b(?:ctrl|cmd)\+(?:shift\+)?v$|\bshift\+insert$")
_REACH = 6   # controls: how far a question's buttons stand from it
# A dialog's button that lets things be, where its words speak of deleting. The others press on, whatever they are called.
_KEEPS_RE = re.compile(r"(?:keep|go back|back|save|garder|conserver|enregistrer|retour|behalten|speichern|sichern|zuruck|volver|conservar|guardar|x)\b")


class Asked(NamedTuple):
    kind: str         # "block", "approve", "unread": nothing tells what it does, or "several": more than one step asks
    message: str
    about: str = ""   # "send", "pay", "delete" or "allow"
    label: str = ""   # of the control it is about


def each(args: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """The steps of one call, each with its action as Hermes reads it."""
    action, steps = str(args.get("action") or "").strip().lower(), args.get("steps")
    if action != "run_steps":
        return [(action, args)]
    return [one for step in (steps if isinstance(steps, list) else []) if isinstance(step, dict) for one in each(step)]


def pastes(args: dict[str, Any], screen: ScreenState) -> bool:
    """It puts in what was copied, that nobody has read here: by its keys, or by a menu's « Coller »."""
    return any(action == "key" and _PASTE_KEYS_RE.search(canon_keys(str(step.get("keys") or ""))) is not None
               or action in CLICK_ACTIONS and any(_PASTE_RE.search(plain(label)) for _, label in _under(step, screen) or []) for action, step in each(args))


def writes(args: dict[str, Any], screen: ScreenState) -> bool:
    """It puts a text in, that a button may send afterwards."""
    return pastes(args, screen) or any(action in ("type", "set_value") or action == "key" and len(canon_keys(str(step.get("keys") or ""))) == 1
                                       for action, step in each(args))


def sends(args: dict[str, Any], screen: ScreenState) -> bool:
    """This click sent what was typed."""
    return args.get("action") in CLICK_ACTIONS and bool(sends_out(_under(args, screen) or [], "text"))


def done(result: Any) -> bool:
    """Hermes says that it did it: a call that was refused sent nothing."""
    if isinstance(result, dict):
        result = result.get("action_result")
    try:
        said = json.loads(result) if isinstance(result, str) else result
    except ValueError:
        return False
    return isinstance(said, dict) and said.get("ok") is True


def check(args: dict[str, Any], screen: ScreenState, policy: Policy, typed: Any = False) -> Optional[Asked]:
    """``typed``: something typed since the last send may still be there: « Répondre » then sends it."""
    action = str(args.get("action") or "").strip().lower()
    if action == "run_steps":
        return _steps(args.get("steps"), screen, policy, typed)
    if action == "program":
        return _program(str(args.get("code") or ""), screen, policy)
    rails = policy.check_computer_use(args, target_app=screen.app or None, target_title=screen.title, label_for=screen.name, labels_at=screen.labels_at)
    if rails is not None and rails[0] == "block":
        return Asked(*rails)
    asked = _clicks(args, screen, policy, typed) if action in CLICK_ACTIONS else _drops(args, screen) if action == "drag" else _presses(args, screen)
    if asked is not None or rails is None:
        return asked
    keys = canon_keys(str(args.get("keys") or ""))
    return Asked(*rails, "send" if action == "type" or action == "key" and keys.endswith("return") else "")


def _steps(steps: Any, screen: ScreenState, policy: Policy, typed: Any) -> Optional[Asked]:
    """Hermes runs them without coming back here: one that is refused refuses them all, one that asks asks for them all.
    Two that ask are refused: a yes is for one thing."""
    first = None
    for step in steps if isinstance(steps, list) else []:
        if not isinstance(step, dict):
            continue
        if (said := check(step, screen, policy, typed)) is not None:
            if said.kind != "approve":
                return said
            if first is not None:
                return Asked("several", "Talaria: more than one of these steps needs the user's yes. Nothing was done. Do them one at a time, each in its own computer_use call.")
            first = said
        typed = typed or writes(step, screen)
    return first


def _program(code: str, screen: ScreenState, policy: Policy) -> Optional[Asked]:
    refused = policy.check_browser("browser_exec", {"code": code}) or policy.check_computer_use(
        {"action": "scroll"}, target_app=screen.app or None, target_title=screen.title)
    if code.strip().rstrip(";") in _READS_ONLY:
        return None
    if refused is not None and refused[0] == "block":
        return Asked(*refused)
    return Asked("unread", "Talaria: a program is not run in this conversation, because what it does cannot be checked before it runs. "
                           "Use single computer_use actions, action='run_steps' or talaria_batch.")


def _under(args: dict[str, Any], screen: ScreenState) -> Optional[list[Named]]:
    """The control a click lands on, then the buttons that hold it; None when it is not in the capture."""
    if args.get("element") is not None:
        try:
            index = int(args["element"])
        except (TypeError, ValueError):
            return None
        return [screen.control(index)] if index in screen.labels else None
    if args.get("coordinate") is None:
        return []
    found = screen.found(args["coordinate"])
    if found is None:
        return None
    controls = [screen.control(index) for index in found]
    return controls[:1] + [(kind, label) for kind, label in controls[1:] if kind in ("bouton", "lien", "menu", "contrôle")]


def _clicks(args: dict[str, Any], screen: ScreenState, policy: Policy, typed: Any) -> Optional[Asked]:
    if args.get("action") == "right_click" or args.get("button") == "right":   # opens a menu
        return None
    under = _under(args, screen)
    if under is None:
        return Asked("approve", "Talaria: nothing known is where this click lands, so it could be a send, payment or deletion. "
                                "Confirm before it runs, or capture the window again with app= and click by element.")
    window = screen.controls()
    for kind, label in under:
        name = [(kind, label)]
        needs = yes_for(name, waits=policy.confirm_word_in(label) is not None, window=window, title=screen.title, app=screen.app)
        words = _question(window, screen, name)[1] if needs in ("pay", "delete") else ""
        if not needs:
            needs, words = _presses_on(name, window, screen) or ("", "")
        if needs:
            return _said(needs, label, words)
        if sends_out(name, "text" if typed else ""):
            return Asked("approve", f"Talaria: “{cover(label)}” sends or publishes. Confirm before it runs.", "send", label)
    return None


def _presses(args: dict[str, Any], screen: ScreenState) -> Optional[Asked]:
    """Return, a space, or either typed: the button that has the keyboard is not known, so what the window asks decides."""
    if not (keys := pressed_keys(args)):
        return None
    window = screen.controls()
    if (needs := yes_for([], waits=False, keys=keys, window=window, title=screen.title, app=screen.app)):
        return _said(needs, "", dialog_asks(window, screen.title, screen.app)[1])
    if not presses(keys):
        return None
    asked, words = _on_page(window)
    if asked:
        return _said(asked, "", words)
    if (button := pays_here(window, screen.title, screen.app, anywhere=True)):
        return Asked("approve", f"Talaria: here this key may press “{cover(button)}”, which pays. Confirm before it runs.", "pay")
    return None


def _drops(args: dict[str, Any], screen: ScreenState) -> Optional[Asked]:
    """Something let go on the bin."""
    end = _under({"element": args.get("to_element"), "coordinate": args.get("to_coordinate")}, screen) or []
    start = _under({"element": args.get("from_element"), "coordinate": args.get("from_coordinate")}, screen) or []
    if any(is_bin(label) for _, label in end) and not any(is_bin(label) for _, label in start):
        return Asked("approve", "Talaria: this drops something on the bin. Confirm before it runs.", "delete")
    return None


def _question(window: list[Named], screen: ScreenState, near: Iterable[Named]) -> tuple[str, str]:
    """What the window asks to delete or to pay, when these controls answer it: in a page, they stand beside it."""
    asked, words = dialog_asks(window, screen.title, screen.app)
    if asked not in ("delete", "pay") or not words:
        asked, words = _on_page(window)
    if asked and not small_window(window, screen.title, screen.app):
        at = next((i for i, (_, label) in enumerate(window) if label == words), None)
        if at is None or not any(control in window[max(0, at - _REACH):at + _REACH + 1] for control in near):
            return "", ""
    return asked, words


def _presses_on(name: list[Named], window: list[Named], screen: ScreenState) -> Optional[tuple[str, str]]:
    """« Vider », "Remove", "Discard": in a window that asks it, any button that is not the way out does it."""
    kind, label = name[0]
    if kind not in _BUTTONS or way_out(label) or _KEEPS_RE.match(plain(label)):
        return None
    asked, words = _question(window, screen, name)
    return (asked, words) if asked and label != words else None


def _on_page(window: list[Named]) -> tuple[str, str]:
    """A question that deletes, or that pays an amount, its « Annuler » beside it: a page asks it among the rest."""
    for i, (kind, text) in enumerate(window):
        about = declared(text) if kind in ("texte", "contrôle") else ""
        if (about == "pay" and amounts(text) or about == "delete") and (text.rstrip().endswith("?") or for_good(text)) and any(
                other in _BUTTONS and way_out(label) for other, label in window[max(0, i - _REACH):i + _REACH + 1]):
            return about, text
    return "", ""


def _said(needs: str, label: str, words: str = "") -> Asked:
    does = {"pay": "pays", "delete": "deletes", "allow": "gives an access"}[needs]
    asks = f"the window asks “{cover(words)}”" if words else ""
    if label:
        return Asked("approve", f"Talaria: “{cover(label)}” {does}" + (f": {asks}" if asks else "") + ". Confirm before it runs.", needs, label)
    return Asked("approve", f"Talaria: {asks or 'the window in front asks for something'}, and this key may answer yes: it then {does}. Confirm before it runs.", needs)
