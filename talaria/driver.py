"""Talaria's hands on Windows and Linux (and on a Mac without the Swift app): Hermes's own `computer_use`.

On the Mac, the Swift app reads the screen through Accessibility and runs the brain's actions itself. Elsewhere
the companion app only shows the capsule and carries the voice; the brain runs the actions here, through the
`computer_use` tool Hermes already ships for macOS, Windows and Linux (cua-driver). Same words for the brain:
the same controls list (number, kind, name, position 0-1000), the same tools (click, type_text, press_keys…).

The rails stay the same as on the Mac: blocked apps and sites, card numbers and IBANs are refused; a send, a
publication, a payment, a deletion, an access and an order to the Hermes agent wait for the user's yes, whatever Hermes's
approvals are set to.
"""

from __future__ import annotations

import ast
import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import webbrowser
from collections import Counter
from dataclasses import dataclass, field, replace
from itertools import dropwhile
from pathlib import Path, PureWindowsPath
from typing import Any, Callable, Optional

from .companion_setup import own_environment
from .gestures import SETTINGS
from .i18n import short, tr
from .safety import (DEFAULT_BLOCKED_APPS, DELETE_WORDS, INPUT_ACTIONS, MARK, PAY_WORDS, PIECES, STANDS_FOR, UNSEEN, Policy, access_asked, amounts, canon_keys, cover, cover_all, dialog_asks, kind,
                     ends_line, hands_over, hidden_in, identifies, is_bin, is_code_editor, is_document, is_editor, is_screen, is_terminal, mails_in, marked, may_run, may_say, nameless,
                     names_a_thing, never_typed, no_message, off_limits, on_web, only_addresses, opens_to_all, other_icon, password_title, payment_in_pieces, pays_here, pieces_of, plain_address, presses, program, receives, risky,
                     says_enough, sends_out, site_in_front, things, titled, typed_keys, writes_to, yes_for)

CONTROLS_HEADER = "[Contrôles de la fenêtre au premier plan : numéro, type, nom, position 0-1000]"
HIDDEN = "Une app ou un site protégé est au premier plan (écran masqué)."   # the Mac app's words, for the brain
BESIDE = ("Une fenêtre protégée est visible sur l'écran, à côté : aucune image ne t'est envoyée. Travaille avec la liste des "
          "contrôles de la fenêtre au premier plan.")
UNLISTED = "Les fenêtres ouvertes n'ont pas pu être vérifiées : aucune image de l'écran ne t'est envoyée."
TITLED = ("Le titre d'une fenêtre ouverte montre un numéro ou un mot de passe : l'écran n'est donc pas joint. Sers-toi de la liste et "
          "n'invente rien.")
UNCHECKED = "L'écran n'a pas pu être vérifié, il n'est donc pas joint. Sers-toi de la liste et n'invente rien."
MAX_CONTROLS = 120
LABEL_WAIT = 3.0          # seconds a control named by label is waited for
HOLD = 1.5                # seconds a countdown waits after the user's last words, for them to be understood
COUNTDOWN = 3.0           # seconds a command, a site or a person is shown before it goes (approvals on)
ASK = 60.0                # seconds a question waits for its yes; none said, it is not done
ABSENT = 120.0            # seconds without a touch of the user's: during an errand, nobody is there to stop a countdown
SAME_WAIT = 1.5           # seconds the screen is given to come back as it was, after a yes typed in the capsule
SHOWN_NAME = 40           # characters of a name in a question
SHOWN_COMMAND = 80        # characters of a command
SHOWN_SENTENCE = 160      # characters of the sentence that asks for an access
APP_WAIT = 3.3            # seconds an app just opened is watched for its window (Windows, Linux)
APP_BEHIND = 1.0          # of them, for a window that shows but stays behind another
APP_THERE = 0.3           # and for a second window, when the first was in front already
PAGE_WAIT = 1.0           # seconds an address is given to show in a window, and its page to come before anything is done there
GLIDE = 0.35              # seconds the drawn cursor takes to reach where Talaria acts (Windows, Linux)
GLIDE_SLICES = 7          # splits GLIDE into equal slices so cancellation is noticed within GLIDE / GLIDE_SLICES
CLIP_HOLD = 1.5           # seconds a slow app is given to read the clipboard before the user's own copy comes back
CLIP_HOLD_WINDOWS = 2.0   # the same on Windows: what slow apps have always had there
CLIP_HELD = 1.0           # seconds another app may hold Windows's clipboard before it is left alone
CLIP_WAIT = 5.0           # seconds a clipboard is given to answer
APPS_AGAIN = 10.0         # seconds before Windows is asked again for the list of apps it did not give
_WEB_SHEET_RE = re.compile(r"(?i)google sheets|microsoft excel|\.xlsx\b")   # there shift+return goes up a cell
_CLIP_KEYS_RE = re.compile(r"\+(?:v|c|x|insert)$")   # paste, copy, cut
_PASTE_KEYS = frozenset({"ctrl+v", "ctrl+shift+v", "shift+insert", "cmd+v"})
_PASTE_RE = re.compile(r"^(?:coller|paste|pegar|einfugen|einsetzen)\b|\beinsetzen$")   # a menu's item, once folded
_SELECTION_RE = re.compile(r"\b(?:selection|seleccion|auswahl)\b")   # it pastes what is selected, not what was copied
# On a terminal's line: what leaves it alone, what recalls a command that is then shown as the key, what opens or changes its tab.
_STILL_RE = re.compile(r"^(?:(?:ctrl|alt)\+)?(?:left|right|home|end|delete|backspace|forwarddelete)$|^ctrl\+[abdefhkw]$|^alt\+[bdf]$")
_NEW_TAB = frozenset({"cmd+t", "cmd+n", "ctrl+shift+t", "ctrl+shift+n"})
_CLOSES_TAB = frozenset({"cmd+w", "ctrl+shift+w"})
_TAB_RE = re.compile(r"^(?:alt|cmd|alt\+ctrl)\+\d$|^ctrl\+(?:shift\+)?(?:tab|page_?up|page_?down)$|^cmd\+(?:shift\+)?[][`{}d]$|^(?:(?:alt\+)?cmd|cmd\+shift)\+(?:left|right)$|^alt\+cmd\+(?:up|down)$")
_TABS_RE = re.compile(r"\b(?:onglets?|tabs?|fenetres?|windows?|pestanas?|ventanas?|fenster)\b")   # a menu's item, once folded
_SHOWN_KEYS = {"alt": "⌥", "cmd": "⌘", "ctrl": "⌃", "shift": "⇧", "tab": "⇥", "escape": "⎋", "delete": "⌫", "backspace": "⌫", "up": "↑", "down": "↓", "left": "←", "right": "→"}
# What answers a program that asks: « y », « oui », « 2 ». Anything longer is a command.
_ANSWER_RE = re.compile(r"(?:y|n|o|j|s|yes|no|oui|non|si|ja|nein|\d{1,3})")
# The user's own agent has a window of its own: a line sent there is an order. And the boxes that open whatever is typed.
_AGENT_APP_RE = re.compile(r"(?i)^hermes(?:[ -]agent)?(?:\.exe)?$")
_LAUNCHER_RE = re.compile(r"(?i)^(?:search(?:host|app|ui)|startmenu\w*|krunner|ulauncher|albert|rofi|wofi)(?:\.exe)?$")
# The box that runs any command, however its keys are written: Win+R, Alt+F2. Not cmd+r, which is ctrl+r here.
_RUN_BOX = "Talaria never opens the box that runs commands: use open_app to open an application."
_RUN_BOX_RE = re.compile(r"(?i)^\W*(?:(?:[lr]?win(?:dows)?(?:\W?key)?|super|⊞)\W+r|(?:alt|option|opt)\W+f2)\W*$")
_ADMIN_WINDOW = ("The window in front runs as administrator, so Windows ignores Talaria's clicks and keys there. "
                 "Do not retry: tell the user to handle this window themselves or switch to another window.")
# A search field's name, once folded: its first word, a channel can be called « recherche », and somebody Suchitra or Buscaglia.
_SEARCH_FIELD_RE = re.compile(r"^(?:(?:champ|zone|barre|campo|barra|cuadro) de )?(?:recherche[rz]?|search(?:es|ing|(?: ?(?:box|bar|field|input|term)))?|busca(?:r|dor)?|busqueda"
                              r"|such(?:en?|feld|leiste|box|begriffe?|eingabe|text|wort|maschine|anfrage))(?![a-z])")
# Where Return looks for something and buys nothing, once folded: « Que recherchez-vous ? », the browser's address bar.
_LOOKS_FOR_RE = re.compile(r"cherch|\btrouve[rz]\b|\bfind\b(?! us\b)|\bfinden\b|\bencontrar\b|\bsearch|\blooking for\b|\bbusc|\bbusqueda|\bsuch|\bbarre d adresse|\baddress bar\b|\bbarra de direcc|\badressleiste")
_ADDRESS_BAR_RE = re.compile(r"^(?=.*(?:\badress|\baddress\b|\bdirecc))(?=.*(?:recherch|search|\bbusc|\bbusqueda|\bsuch|\bbar(?:re|ra)?\b|leiste))")
# The keys that put the cursor there, as sent. In a code editor ctrl+p looks for a file.
_TO_ADDRESS_BAR = frozenset({"ctrl+l", "alt+d", "f6", "ctrl+t", "cmd+l", "cmd+t"})
_TO_SEARCH = frozenset({"ctrl+f", "ctrl+k", "cmd+f", "cmd+k"})
_TO_FILES = frozenset({"ctrl+p", "cmd+p", "ctrl+f", "cmd+f", "ctrl+h", "ctrl+shift+f", "cmd+shift+f"})
# A message's own box, whoever or whatever the conversation is called.
_MESSAGE_BOX_RE = re.compile(r"^message\b|\b(?:un|a|your|votre|ton|einen?|una?) (?:message|nachricht|mensaje)\b")
_NATIVE_SHELL_RE = re.compile(r"(?i)powershell|pwsh|\bcmd\b|command prompt|invite de commandes|s[ií]mbolo del sistema|eingabeaufforderung")
# How long what a gesture opens may take to show and hold still, and after how long with nothing moved nothing will: a
# browser that starts shows nothing at first.
QUIET = 0.6
SETTLE = {**dict.fromkeys(("click", "type_text", "press_keys", "scroll", "drag"), (1.5, QUIET)), "open_url": (3.0, 2.0)}
# Shortcuts expected to change the window or its controls; silent keys (copy, save, space) stay on the fast path.
_QUICK_KEYS = frozenset({
    "return", "escape", "alt+f4",
    "cmd+w", "ctrl+w", "cmd+shift+w", "ctrl+shift+w",
    "cmd+t", "ctrl+t", "cmd+shift+t", "ctrl+shift+t",
    "cmd+n", "ctrl+n", "cmd+shift+n", "ctrl+shift+n",
    "kp_enter", "num_enter", "numpad_enter",
})
_QUICK_POLLS = (0.15, 0.45)
_WAIT_POLL = 0.25   # interval between AX reads for semantic wait (avoids pegging Electron/UIA threads)
_WAIT_MAX_COND = 10.0   # cap when wait has an explicit until / until_gone condition (plain wait stays 5.0 s)
_QUICK_NOTE = ("Could not confirm a change after this action (normal for a checkbox, toggle or multi-step batch): "
               "check the screen before repeating it or saying it is done.")


def _is_quick_key(asked: str) -> bool:
    return canon_keys(asked) in _QUICK_KEYS
SEND_KEYS = {"cmd+return", "ctrl+return", "cmd+shift+d", "alt+s"}   # a send in a chat, a mail and beside a message; elsewhere a page break, a new line
MAIL = {"outlook", "olk", "thunderbird", "mail", "geary", "evolution"}
WEBMAIL = {"gmail", "outlook"}   # in the title of a browser's window
ADDRESSED = {"a", "to", "para", "an", "destinataire", "destinataires", "recipient", "recipients", "destinatario", "destinatarios",
             "empfanger"}   # the first word of a mail's field for who gets it, folded
COPIED = {"cc", "cci", "bcc", "cco", "copie", "copy", "copia", "kopie", "blindkopie"}   # and of those for who gets a copy
SUBJECT = {"objet", "subject", "asunto", "betreff"}
# What a field or a title says beside the name of the one person it is for, folded. Any other word may be somebody else.
PLAIN = set("envoyer envoie ecrire ecris send write enviar escribir escribe senden schreiben schreibe un une new nouveau message messages "
            "mensaje nachricht eine dm direct prive private privado chat conversation conversacion avec with con mit web microsoft "
            "whatsapp slack teams discord telegram signal messenger".split())
# And what a message's own box says beside them, that names no conversation. A reply's box names who is answered, not who gets it.
BOX = PLAIN | set("entrez entrer saisissez saisir redigez rediger composez composer tapez taper compose type your votre ton texte text sms imessage "
                  "ecrivez envoyez ici here start aqui tu su eingeben verfassen deine ihre hier dans in en im".split())
REPLIES = {"repondre", "repondez", "reply", "responder", "antworten"}
_SECRET_RE = re.compile(r"\b(?:mots? de passe|mdp|password|passwort|kennwort|contrasena|passphrase|passcode|code secret|(?:code )?pin)\b")
MASK = "••••"   # a password, as its own field shows it
UNSURE = "\0"    # after a draft of the request before: the model knows of it
_MARKED_RE = re.compile(r"(?i)[\[(]\s*masqu[ée]\s*[\])]")   # MARK, as a model writes it back

_HEADER_RE = re.compile(r"^capture mode=\S+ (?P<w>\d+)x(?P<h>\d+)(?: app=(?P<app>.*?))?(?: window=(?P<win>'.*'|\".*\"))?\s*$")
_ELEMENT_RE = re.compile(r"^\s+#(?P<index>\d+) (?P<role>.+?) (?P<label>'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")"
                         r"(?: @ [\[(]\s*(?P<x>-?[\d.]+),\s*(?P<y>-?[\d.]+),\s*(?P<bw>[\d.]+),\s*(?P<bh>[\d.]+)\s*[\])])?")
_TOTAL_RE = re.compile(r"^(\d+) interactable element")   # all of them: the lines below it stop at a limit
_SCALE_RE = re.compile(r"scale ~(?P<scale>[\d.]+)x")

def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "").replace("’", "'")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


# The words that say no, once folded. These three are the same on the Mac (Snapper.swift). « sin » alone is the calculator's sine.
_NOT_RE = re.compile(r"\b(?:ne|pas|jamais|sans|non|aucune?|not|never|no|without|cannot|(?:do|does|ca|wo)n ?t"
                     r"|nicht|nie|niemals|nein|ohne|kein(?:e[mnrs]?)?|nunca|jamas|ningun[ao]?|sin(?= ))\b")
# What undoes an action: said before it, or after it in German.
_UNDO_RE = re.compile(r"^(?:arrete|annule|stop|cancel|undo|remove|dejar(?= de ))|\b(?:beenden|aufheben|abbrechen|entfernen)$")
# After the whole name, how the thing is: « Boîte de réception 12 non lus », « Bluetooth, non connecté ».
_STATE_RE = re.compile(r"^(?: \d+(?: \w+)?)? (?:non|not|no|pas|aucune?|nicht|kein(?:e[mnrs]?)?)\b")
# Between the « no » and what it says no to: « No volver a mostrar », « Ne pas l'enregistrer ».
_SMALL = {"plus", "mehr", "mas", "erneut", "volver", "a", "de", "d", "l", "le", "la", "les", "m", "me", "s", "se", "the"}


def _plain(name: str) -> str:
    """A name folded, without the « no » that answers a question: « Non, annuler » does cancel."""
    return fold(re.sub(r"(?i)^\W*(?:non?|nein)\s*[,!](?=\s*\w)", "", str(name or "")))


def _sense(name: str) -> tuple[set[str], set[str]]:
    """The words a name does, and the one it says no to: « Quitter sans enregistrer » does « quitter »."""
    no = _NOT_RE.search(name)
    words = set(name.split())
    after = [w for w in name[no.end():].split() if w not in _SMALL and not _NOT_RE.search(w)] if no else []
    denied = set(after[:1])
    denied |= {w[len(p):] for w in words for p in ("un", "dis", "des", "de", "in", "ent") if w.startswith(p) and len(w) >= len(p) + 3}
    denied -= set(name[:no.start()].split()) if no else words   # « Activer ou désactiver »
    return words - denied, denied


def _undoes(a: str, b: str) -> bool:
    """« Arrêter de partager » undoes « Partager »; « Annuler l'envoi » is only the longer name of « Annuler »."""
    word = _UNDO_RE.search(a)
    return word is not None and not _holds(b, word[0])


def opposed(a: str, b: str) -> bool:
    """One says no to what the other does: « Ne pas enregistrer » and « Enregistrer », « Désactiver » and « Activer »."""
    a, b = _plain(a), _plain(b)
    (a_done, a_denied), (b_done, b_denied) = _sense(a), _sense(b)
    return bool(a_denied & b_done or b_denied & a_done or _undoes(a, b) and _holds(a, b) or _undoes(b, a) and _holds(b, a))


def _agree(name: str, asked: str) -> bool:
    """Both say no, or neither does: a name that says no is never the one that does not."""
    asked = fold(asked)
    for said in (fold(name), _plain(name)):
        if not _undoes(said, asked) and not _undoes(asked, said) and (
                bool(_NOT_RE.search(said)) == bool(_NOT_RE.search(asked))
                or said.startswith(asked) and _STATE_RE.search(said[len(asked):])):
            return True
    return False


def _holds(name: str, part: str) -> bool:
    """From the start of a word: « activer » is not in « désactiver »."""
    return f" {fold(part)}" in f" {fold(name)}"


def _ask_windows(text: Optional[str], late: threading.Event) -> Any:
    """The calls of _windows_clipboard(). Raises when one of them fails."""
    import ctypes  # noqa: PLC0415

    user, kernel = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    handle, size, number, yes = ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int
    for call, gives, *takes in (   # undeclared, a 64-bit handle would be cut in half
            (user.GetClipboardOwner, handle), (user.CountClipboardFormats, yes), (user.IsClipboardFormatAvailable, yes, number),
            (user.SendMessageTimeoutW, ctypes.c_ssize_t, handle, number, size, ctypes.c_ssize_t, number, number, handle),
            (user.CreateWindowExW, handle, number, ctypes.c_wchar_p, ctypes.c_wchar_p, number, yes, yes, yes, yes, handle, handle, handle, handle),
            (user.DestroyWindow, yes, handle), (user.OpenClipboard, yes, handle), (user.CloseClipboard, yes), (user.EmptyClipboard, yes),
            (user.GetClipboardData, handle, number), (user.SetClipboardData, handle, number, handle),
            (kernel.GlobalAlloc, handle, number, size), (kernel.GlobalFree, handle, handle), (kernel.GlobalSize, size, handle),
            (kernel.GlobalLock, handle, handle), (kernel.GlobalUnlock, yes, handle)):
        call.restype, call.argtypes = gives, takes

    def must(result: Any) -> Any:
        if not result:
            raise OSError("Windows clipboard")
        return result
    # The app that was copied from may have to answer: one that hangs would keep the clipboard shut for everyone. WM_NULL asks nothing.
    if owner := user.GetClipboardOwner():
        must(user.SendMessageTimeoutW(owner, 0, 0, 0, 2, 300, None))   # SMTO_ABORTIFHUNG, milliseconds
    window = data = None
    try:
        if text is not None:   # what is put there needs an owner: a window for messages only, that nobody sees
            window = must(user.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, -3, None, None, None))
        if text:
            raw = text.encode("utf-16-le") + b"\0\0"
            data = must(kernel.GlobalAlloc(2, len(raw)))   # GMEM_MOVEABLE
            ctypes.memmove(must(kernel.GlobalLock(data)), raw, len(raw))
            kernel.GlobalUnlock(data)
        end = time.monotonic() + CLIP_HELD
        while not user.OpenClipboard(window):
            must(ctypes.get_last_error() == 5)   # another app has it open
            if time.monotonic() > end:
                return None if text is None else False
            time.sleep(0.01)
        try:
            if text is not None:
                must(user.EmptyClipboard())
                if late.is_set():   # it was typed meanwhile
                    return False
                if data:
                    must(user.SetClipboardData(13, data))   # CF_UNICODETEXT
                    data = None   # Windows's own from now on
                return True
            if not user.IsClipboardFormatAvailable(13):   # nor any other text: Windows turns them into this one
                return None if user.CountClipboardFormats() else ""
            held = must(user.GetClipboardData(13))   # Windows's own: never freed here
            place = must(kernel.GlobalLock(held))
            try:
                raw = ctypes.string_at(place, must(kernel.GlobalSize(held)))
            finally:
                kernel.GlobalUnlock(held)
            return raw.decode("utf-16-le", "replace").split("\0", 1)[0].replace("\r\n", "\n")
        finally:
            user.CloseClipboard()
    finally:
        if data:
            kernel.GlobalFree(data)
        if window:
            user.DestroyWindow(window)


def _windows_clipboard(text: Optional[str] = None) -> Any:
    """Windows's clipboard by its own calls: a PowerShell takes seconds to start on a slow computer. With no text, what _clipboard()
    says; with one, whether it was put there ("" empties it). Raises when it cannot be done this way."""
    answer: list[Any] = []
    late = threading.Event()

    def ask() -> None:
        try:
            answer.append(_ask_windows(text, late))
        except Exception:  # noqa: BLE001 - no answer
            pass
    asked = threading.Thread(target=ask, daemon=True)   # the app that was copied from may stop answering at that very moment
    asked.start()
    asked.join(CLIP_WAIT)
    if asked.is_alive():
        late.set()
        return None if text is None else False
    if not answer:
        raise OSError("Windows clipboard")
    return answer[0]


def _copy(text: str) -> bool:
    """Put text on the clipboard (Windows: its own calls, else PowerShell; Linux: wl-copy or xclip). False when none works."""
    if sys.platform == "win32":
        try:
            return _windows_clipboard(text)
        except OSError:
            pass
        commands = [["powershell", "-NoProfile", "-NonInteractive", "-Command",
                     "$ErrorActionPreference = 'Stop'; "
                     "[Console]::InputEncoding = [Text.UTF8Encoding]::new($false); "
                     "Set-Clipboard -Value ([Console]::In.ReadToEnd())"]]
        extra: dict[str, Any] = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0), "env": own_environment()}
    else:
        commands = [c for c in (["wl-copy"], ["xclip", "-selection", "clipboard"]) if shutil.which(c[0])]
        extra = {"env": own_environment()}   # they stay, for as long as the text can be pasted
    for command in commands:
        try:
            done = subprocess.run(command, input=text.encode("utf-8"), timeout=CLIP_WAIT,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **extra)
            if done.returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            continue
    return False


def _clipboard() -> Optional[str]:
    """The text the user has copied ("" when nothing is), to give it back after a paste. None for an image or files, or
    when it cannot be read: a paste would lose it."""
    def ask(*command: str, **extra: Any) -> Optional[str]:
        done = subprocess.run(command, timeout=CLIP_WAIT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, **extra)
        return done.stdout.decode("utf-8").replace("\r\n", "\n") if done.returncode == 0 else None
    try:
        if sys.platform == "win32":
            try:
                return _windows_clipboard()
            except OSError:
                pass
            return ask("powershell", "-NoProfile", "-NonInteractive", "-Command",
                       "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); $t = Get-Clipboard -Raw; "
                       "if ($null -ne $t) { [Console]::Out.Write($t) } "
                       "elseif ((Get-Clipboard -Format Image) -or (Get-Clipboard -Format FileDropList)) { exit 3 }",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env=own_environment())
        for kinds, text in ((["wl-paste", "--list-types"], ["wl-paste", "--no-newline", "--type", "text"]),
                            (["xclip", "-selection", "clipboard", "-o", "-t", "TARGETS"], ["xclip", "-selection", "clipboard", "-o"])):
            held = ask(*kinds) if shutil.which(kinds[0]) else None
            if held and held.strip():   # else nothing is copied, or this is not the session's tool
                is_text = re.search(r"text/plain|STRING", held) and not re.search(r"uri-list|copied-files", held)
                return ask(*text) if is_text else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return ""


def _shown(text: str) -> str:
    """A text of the screen as the brain reads it: on one line, without the marks that frame a name or the user's words.
    What stands for a number keeps its own."""
    parts = UNSEEN.sub("", str(text)).split(MARK)
    return " ".join(MARK.join(part.translate(str.maketrans("[]«»", "()\"\"")) for part in parts).split())


@dataclass
class Control:
    index: int
    role: str
    label: str
    box: Optional[tuple[float, float, float, float]] = None   # x, y, width, height in element coordinates


@dataclass
class Screen:
    app: str = ""
    title: str = ""         # the window's title
    width: int = 0          # screenshot size
    height: int = 0
    scale: float = 1.0      # screenshot position x scale = element coordinate
    image: str = ""         # base64 data URL body (no prefix) or "" when the capture carried none
    mime: str = "image/png"
    controls: dict[int, Control] = field(default_factory=dict)
    extent: Optional[tuple[float, float]] = None   # what 0-1000 spans, in element coordinates (the whole screen)
    hidden: bool = False    # a protected app or page is in front: neither its controls nor its picture are kept
    missing: int = 0        # controls of the window that computer_use left out of its answer
    cut: int = 0            # the length at which computer_use cuts a name
    whole: dict[int, tuple[str, Any, str]] = field(default_factory=dict)   # from Hermes's own file: every control, its name whole, its frame and role
    _sent: Optional[tuple[dict[int, str], list[Any]]] = field(default=None, repr=False)

    def _cover(self) -> tuple[dict[int, str], list[Any]]:
        """Each control's name as it leaves this computer (safety.cover_all), and the frames of those that hold a number."""
        if self._sent is None:
            known = self.whole or {i: (c.label, c.box, c.role) for i, c in self.controls.items()}
            names = dict(zip(known, cover_all([(label, box) for label, box, _ in known.values()], 0 if self.whole else self.cut)))
            # A password that is shown is given as its field's name, under a title of its own.
            titles = [box for label, box, role in known.values() if box and kind(role) == "texte" and password_title(label)]
            for i, (label, box, role) in known.items():
                if box and kind(role) == "champ" and label.strip("•●*.… ") and not password_title(label) and not _looks_for(label) and any(titled(box, title) for title in titles):
                    names[i] = MARK
            told = {}
            for i, control in self.controls.items():
                name, whole = names.get(i, ""), known.get(i, ("",))[0]
                if not whole.startswith(control.label):   # the file is of another moment
                    name, whole = cover(control.label, self.cut), control.label
                if name != whole and len(name) > self.cut > 0:
                    at = name.find(MARK, self.cut - len(MARK))
                    name = name[:at + len(MARK) if 0 <= at < self.cut else self.cut]
                told[i] = control.label if name == whole else name
            told.update({i: name for i, name in names.items() if i not in told})
            self._sent = told, [box for i, (label, box, _) in known.items() if names[i] != label]
        return self._sent

    def sent(self, control: Control) -> str:
        """A control's name as it leaves this computer: cards, IBANs, keys and passwords covered."""
        return self._cover()[0].get(control.index, "") if self.controls.get(control.index) is control else cover(control.label, self.cut)

    def covered(self) -> list[Any]:
        """The frames to cover in the picture; None for one whose place is not known."""
        return self._cover()[1]

    def area(self) -> Optional[tuple[float, float]]:
        if self.extent:
            return self.extent
        if self.width and self.height:
            return (self.width * self.scale, self.height * self.scale)
        return None

    def labels(self) -> dict[int, str]:
        return {i: c.label for i, c in self.controls.items()}

    def labels_at(self, point: Any) -> Optional[list[str]]:
        try:
            x, y = float(point[0]), float(point[1])
        except (TypeError, ValueError, IndexError, KeyError):
            return None
        found = self.controls_at((x, y))
        return [c.label for c in found] if found else None

    def controls_at(self, point: Any) -> list[Control]:
        """The controls under a point, the smallest first."""
        x, y = float(point[0]), float(point[1])
        return sorted((c for c in self.controls.values() if c.box and c.box[2] > 0 and c.box[3] > 0
                       and c.box[0] <= x <= c.box[0] + c.box[2] and c.box[1] <= y <= c.box[1] + c.box[3]),
                      key=lambda c: (c.box[2] * c.box[3], c.label))  # type: ignore[index]

    def to_native(self, x: Any, y: Any) -> Optional[list[int]]:
        """0-1000 of the screenshot to the element coordinates `computer_use` clicks in."""
        try:
            fx, fy = float(x), float(y)
        except (TypeError, ValueError):
            return None
        area = self.area()
        if area is None:
            return None
        return [round(fx / 1000 * area[0]), round(fy / 1000 * area[1])]

    def position(self, control: Control) -> Optional[tuple[float, float]]:
        """A control's centre in 0-1000 of the screenshot."""
        area = self.area()
        if not control.box or area is None or not area[0] or not area[1]:
            return None
        return ((control.box[0] + control.box[2] / 2) / area[0] * 1000, (control.box[1] + control.box[3] / 2) / area[1] * 1000)

    def listing(self) -> str:
        if not self.controls:
            return ""
        lines = [CONTROLS_HEADER]
        for control in list(self.controls.values())[:MAX_CONTROLS]:
            centre = self.position(control)
            where = f" {round(centre[0])},{round(centre[1])}" if centre else ""
            lines.append(f"{control.index} {kind(control.role)} «{_shown(self.sent(control))}»{where}")
        if (missing := self.missing + max(0, len(self.controls) - MAX_CONTROLS)):
            lines.append(f"({missing} autres contrôles ne sont pas dans cette liste : pour l'un d'eux, donne son label et sa place x, y)")
        return "\n".join(lines)

    def places(self) -> dict[int, dict[str, Any]]:
        """What a frame can be drawn around, those computer_use left out of its answer too: its kind, its name as it leaves this computer, and
        its own frame. "holds": a field with no name but what is written in it, for all that can be told."""
        found = {}
        for i, (box, role) in self.boxes().items():
            name = _shown(self._cover()[0].get(i, ""))
            if name and box and box[2] > 0 and box[3] > 0:
                own = kind(role) != "champ" or _looks_for(name) or set(fold(name).split()) <= BOX | REPLIES | ADDRESSED | COPIED | SUBJECT
                found[i] = {"kind": kind(role), "name": name, "box": box, **({} if own else {"holds": True})}
        return found

    def boxes(self) -> dict[int, tuple[Any, str]]:
        """The frame and the role of every control that was read."""
        return {**{i: (box, role) for i, (_, box, role) in self.whole.items()}, **{i: (c.box, c.role) for i, c in self.controls.items()}}

    def find(self, label: str) -> Optional[Control]:
        """The control whose name is closest to `label`: same name, then a name that holds it, then the reverse. Never one
        that says the opposite: the brain then gets the list again."""
        want = fold(label)
        if not want:
            return None
        named = [c for c in self.controls.values() if fold(c.label) and _agree(c.label, label)]
        for test in (lambda f: f == want, lambda f: f.startswith(want), lambda f: _holds(f, want),
                     lambda f: _holds(want, f) and len(f) >= 3):
            hits = [c for c in named if test(fold(c.label))]
            if hits:
                return min(hits, key=lambda c: (c.box[2] * c.box[3]) if c.box else 0)
        return None


def _unquoted(text: Optional[str]) -> str:
    """A name as computer_use's summary writes it, between quotes."""
    try:
        return str(ast.literal_eval(text or "''"))
    except (ValueError, SyntaxError):
        return (text or "")[1:-1]


def parse_capture(result: Any) -> Screen:
    """A `computer_use` capture (multimodal envelope or JSON text) as a Screen."""
    screen = Screen()
    text = ""
    if isinstance(result, dict):
        text = str(result.get("text_summary") or "")
        for part in result.get("content") or []:
            if isinstance(part, dict) and part.get("type") == "image_url":
                url = str((part.get("image_url") or {}).get("url") or "")
                if url.startswith("data:") and ";base64," in url:
                    screen.mime, screen.image = url[5:].split(";base64,", 1)
            elif isinstance(part, dict) and part.get("type") == "text" and not text:
                text = str(part.get("text") or "")
        meta = result.get("meta") or {}
        screen.whole = _whole_names(meta.get("elements_file"))
        if isinstance(meta.get("bounds_scale"), (int, float)) and meta["bounds_scale"] > 0:
            screen.scale = float(meta["bounds_scale"])
    elif isinstance(result, str):
        import json  # noqa: PLC0415

        try:
            payload = json.loads(result)
        except ValueError:
            payload = None
        if isinstance(payload, dict) and isinstance(payload.get("elements"), list):
            screen.app, screen.title = str(payload.get("app") or ""), str(payload.get("window_title") or "")
            screen.width, screen.height = int(payload.get("width") or 0), int(payload.get("height") or 0)
            if isinstance(payload.get("bounds_scale"), (int, float)) and payload["bounds_scale"] > 0:
                screen.scale = float(payload["bounds_scale"])
            for element in payload["elements"]:
                if isinstance(element, dict) and isinstance(element.get("index"), int):
                    box = element.get("bounds")
                    screen.controls[element["index"]] = Control(
                        element["index"], str(element.get("role") or ""), str(element.get("label") or ""),
                        tuple(float(v) for v in box) if isinstance(box, list) and len(box) == 4 else None)  # type: ignore[arg-type]
            if isinstance(payload.get("total_elements"), int):
                screen.missing = max(0, payload["total_elements"] - len(payload["elements"]))
            screen.cut, screen.whole = 120, _whole_names(payload.get("elements_file"))
            return screen
        text = str((payload or {}).get("summary") or result) if isinstance(payload, dict) else result
    total = 0
    for line in text.splitlines():
        if (header := _HEADER_RE.match(line)) is not None:
            screen.width, screen.height = int(header.group("w")), int(header.group("h"))
            screen.app = (header.group("app") or "").strip()
            screen.title = _unquoted(header.group("win"))
            continue
        if (element := _ELEMENT_RE.match(line)) is not None:
            label = _unquoted(element.group("label"))
            box = None
            if element.group("x") is not None:
                box = tuple(float(element.group(k)) for k in ("x", "y", "bw", "bh"))
            index = int(element.group("index"))
            screen.controls[index] = Control(index, element.group("role"), label, box)  # type: ignore[arg-type]
        elif (count := _TOTAL_RE.match(line)) is not None:
            total = int(count.group(1))
        elif (scale := _SCALE_RE.search(line)) is not None:
            screen.scale = float(scale.group("scale"))
    screen.missing, screen.cut = max(0, total - len(screen.controls)), 60
    return screen


def _whole_names(path: Any) -> dict[int, tuple[str, Any, str]]:
    """Every control of a capture, as Hermes keeps them in a file when its answer cuts them; none when it cannot be read."""
    try:
        rows = json.loads(Path(str(path)).read_text(encoding="utf-8"))["elements"] if path else []
        return {int(e["index"]): (str(e.get("label") or ""), tuple(float(v) for v in e["bounds"]) if e.get("bounds") else None, str(e.get("role") or "")) for e in rows}
    except (OSError, ValueError, TypeError, KeyError):
        return {}


def painted(screen: Screen, image: str, corner: Optional[tuple[float, float]] = None) -> Optional[str]:
    """The picture (base64) with a grey box over each control that holds a number. ``corner``: where its top left is, in element
    coordinates; not known for Hermes's own, which shows one window. None when one of them has no known place in it, or the picture
    cannot be painted: it then stays here."""
    boxes, area = screen.covered(), screen.area()
    if cover(screen.title) != screen.title:   # drawn at the top of its window, with no frame of its own
        return None
    if not boxes:
        return image
    if corner is None or area is None or not area[0] or not area[1] or any(not box or box[2] <= 0 or box[3] <= 0 for box in boxes):
        return None
    try:
        from PIL import Image, ImageDraw  # noqa: PLC0415 - comes with Hermes
        with Image.open(io.BytesIO(base64.b64decode(image))) as shot:
            picture, written = shot.convert("RGB"), shot.format
        wide, high, draw = picture.width / area[0], picture.height / area[1], ImageDraw.Draw(picture)
        left, top = corner
        for x, y, width, height in boxes:
            draw.rectangle(((x - left) * wide - 2, (y - top) * high - 2, (x - left + width) * wide + 2, (y - top + height) * high + 2), fill=(128, 128, 128))
        out = io.BytesIO()
        picture.save(out, written, **({"quality": 80} if written == "JPEG" else {}))
        return base64.b64encode(out.getvalue()).decode()
    except Exception:  # noqa: BLE001 - no Pillow, or not a picture it knows
        return None


def extent_for(screen: Screen, shot: dict[str, Any], *, platform: Optional[str] = None) -> Optional[tuple[float, float]]:
    """The screen in element coordinates. The companion gives its logical size and scale factor; Windows UIA and
    mouse coordinates use physical pixels regardless of front-window width, macOS AX uses logical points, and Linux
    uses element reach to distinguish scaled X11 from logical Wayland."""
    try:
        width, height, factor = float(shot.get("width") or 0), float(shot.get("height") or 0), float(shot.get("scale") or 1)
    except (TypeError, ValueError):
        return None
    if not (width and height):
        return None
    os_name = sys.platform if platform is None else platform
    if os_name == "win32":
        return (width * factor, height * factor) if factor > 1 else (width, height)
    if os_name == "darwin":
        return (width, height)
    reach = max((c.box[0] + c.box[2] for c in screen.controls.values() if c.box), default=0.0)
    if factor > 1 and reach > width * 1.05:
        return (width * factor, height * factor)
    return (width, height)


def keys_for(keys: str, platform: str = sys.platform) -> str:
    """The brain speaks Mac shortcuts (cmd+s); elsewhere Ctrl does that job."""
    parts = [p.strip().lower() for p in str(keys or "").split("+") if p.strip()]
    if platform != "darwin":
        parts = ["ctrl" if p in ("cmd", "command", "meta") else "alt" if p in ("option", "opt") else p for p in parts]
    names = {"enter": "return", "esc": "escape", "arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right"}
    return "+".join(names.get(p, p) for p in parts)


# ── Opening an app by its spoken name ────────────────────────────────────────

def linux_apps(folders: Optional[list[Path]] = None, language: str = "") -> dict[str, str]:
    """Names (in every language the .desktop file gives, or only in this one and in none) → desktop file id, for gtk-launch."""
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    dirs = folders or [home / "applications", *(Path(d) / "applications" for d in
                                                (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":"))]
    out: dict[str, str] = {}
    for folder in dirs:
        if not folder.is_dir():
            continue
        for file in sorted(folder.glob("*.desktop")):
            try:
                text = file.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            entry = text.split("[Desktop Entry]", 1)[-1].split("\n[", 1)[0]
            if re.search(r"^NoDisplay\s*=\s*true", entry, re.M | re.I):
                continue
            for name in re.findall(rf"^(?:Name|GenericName|X-GNOME-FullName)(?:\[{language}[^\]]*\])?\s*=\s*(.+)$", entry, re.M):
                if known := fold(name):   # none for a name with no Latin letter: any other such name would be taken for it
                    out.setdefault(known, file.stem)
    return out


def best_name(names: dict[str, str], wanted: str) -> Optional[str]:
    want = fold(wanted)
    if not want:
        return None
    if want in names:
        return names[want]
    squeeze = lambda text: "".join(ch for ch in text if ch.isalnum())  # noqa: E731
    same = [k for k in names if squeeze(k) and squeeze(k) == squeeze(want)]  # "A-Side" is Aside
    if same:
        return names[same[0]]
    names = {k: v for k, v in names.items() if _agree(k, want) and not opposed(k, want)}
    starts = [k for k in names if k.startswith(want) or want.startswith(k) and len(k) >= 3]
    if starts:
        return names[min(starts, key=len)]
    inside = [k for k in names if want in k]
    return names[min(inside, key=len)] if inside else None


def windows_apps(run: Callable[..., Any] = subprocess.run) -> dict[str, str]:
    """Start menu names (in the user's language) → AppUserModelID, from PowerShell's Get-StartApps."""
    import json  # noqa: PLC0415

    try:
        done = run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                    "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env=own_environment())
        items = json.loads(done.stdout or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    items = [items] if isinstance(items, dict) else items
    return {known: str(i["AppID"]) for i in items if isinstance(i, dict) and i.get("AppID") and (known := fold(i.get("Name") or ""))}


_APP_CACHE: dict[str, dict[str, str]] = {}
_APPS_FAILED: dict[str, float] = {}   # when Windows last gave no list
_APPS_ONCE = threading.Lock()         # one listing at a time: whoever asks meanwhile waits for the same answer


def _cached_apps(platform: str) -> dict[str, str]:
    return _APP_CACHE.get(platform) or _read_apps(platform)


def _read_apps(platform: str, known: Optional[dict[str, str]] = None) -> dict[str, str]:
    """`known`: the list a name is not in, read again. {} when Windows gives none: the one there is stays."""
    with _APPS_ONCE:
        cached = _APP_CACHE.get(platform)
        if cached and cached is not known:   # read while this one waited
            return cached
        if time.monotonic() - _APPS_FAILED.get(platform, float("-inf")) < APPS_AGAIN:
            return {}
        fresh = linux_apps() if platform != "win32" else windows_apps()
        if fresh:
            _APP_CACHE[platform] = fresh
        elif platform == "win32":
            _APPS_FAILED[platform] = time.monotonic()
        return fresh


def app_called(name: str, platform: str) -> str:
    """What the person wrote, when it is the exact name of an installed app: « Fichiers », never what merely looks like one."""
    name = re.sub(r"\.(exe|lnk|desktop)$", "", name.strip(), flags=re.I)
    return name if platform != "darwin" and name and fold(name) in _cached_apps(platform) else ""


_ANY_APP = frozenset({"app", "application", "browser", "client", "desktop", "exe", "gui", "launcher", "main", "ui"})   # says nothing of which one


def _programs(app_id: str) -> set[str]:
    """The names an app may run under, read in its id: C:\\…\\Foo.exe, Microsoft.Office.OUTLOOK.EXE.15, Vendor.FooDesktop_hash!App,
    org.gnome.Nautilus, org.telegram.desktop."""
    found = {app_id}
    for name in re.split(r"[\\/]", app_id)[-1].split("!"):
        parts = re.sub(r"(?i)\.exe(?:\.\d+)?$|_[a-z0-9]{13}$", "", name).split(".")
        while len(parts) > 1 and parts[-1].lower() in _ANY_APP:
            parts.pop()
        found |= {parts[-1], _of_an_app(parts[-1])}
    return {name for name in map(program, found) if len(name) > 2 and name not in _ANY_APP}


def _of_an_app(name: str) -> str:
    """« Outlook (classic) » and « Telegram Desktop » run, and sign their windows, as Outlook and Telegram."""
    return re.sub(r"(?i)\s*\([^)]*\)$|(?<=\w)[\s-]*desktop$", "", name).strip() or name


def their_policy(setting: Callable[[str, Any], Any], platform: str = sys.platform) -> Policy:
    """The rails, with the person's lists as they are now. An app is in front under its own name (nautilus), not always the menu's
    (« Fichiers ») they gave: its id says it, or the end of its windows' titles."""
    policy = Policy.from_settings(setting)
    own = policy.blocked_apps[len(DEFAULT_BLOCKED_APPS):]
    if platform == "darwin" or not own:
        return policy
    signed = {*own, *map(_of_an_app, own)}
    if not _APP_CACHE.get(platform):   # a protection is worth asking again at once, once the listing under way has ended
        with _APPS_ONCE:
            _APPS_FAILED.pop(platform, None)
    programs = {*map(program, signed)}.union(*(_programs(_cached_apps(platform).get(fold(name), "")) for name in own))
    return replace(policy, programs=frozenset(programs), signed=frozenset(signed))


def open_address(url: str, *, platform: str = sys.platform) -> None:
    """In the user's browser. Python starts it with this whole environment: elsewhere than on Windows, where the system does,
    from a process of its own."""
    if platform == "win32":
        webbrowser.open(url)
        return
    subprocess.Popen([sys.executable, "-I", "-m", "webbrowser", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, env=own_environment())


def open_app(name: str, *, platform: str = sys.platform, run: Callable[..., Any] = subprocess.Popen,
             call: Optional[Callable[[dict[str, Any]], Any]] = None, sleep: Callable[[float], None] = time.sleep,
             apps: Optional[Callable[[], dict[str, str]]] = None,
             which: Callable[[str], Optional[str]] = shutil.which,
             refuse: Optional[Callable[[str], bool]] = None) -> dict[str, Any]:
    """Start the app, or bring it to the front when it runs, the way the system's own launcher does."""
    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "env": own_environment()}
    if platform == "darwin":
        run(["open", "-a", name], **quiet)
        sleep(1.0)
        return {"ok": True, "opened": name}
    if platform.startswith("linux") or platform == "win32":
        listing = apps or (lambda: _cached_apps(platform))
        names = listing()
        found = best_name(names, name)
        if found is None and apps is None:  # installed since the list was read
            names = _read_apps(platform, names)
            found = best_name(names, name)
        if found is None:
            return {"ok": False, "error": f"No application named “{name}” was found. If it is plainly a site or a folder, open that. Else it was misheard: "
                                          "never open an app they did not name, say the name you heard and ask which one they mean."}
        # The app a loose name resolves to is checked again: "1Pass" must not open 1Password.
        shown = next((k for k, v in names.items() if v == found), "")
        if refuse is not None and (refuse(found) or refuse(shown)):
            return {"ok": False, "refused": True, "error": off_limits(shown or found)}
        if re.search(r"(?i)rundialog|krunner|gmrun", found):   # by its own name: Windows says it in the computer's language
            return {"ok": False, "refused": True, "error": _RUN_BOX}
        if platform == "win32":
            argv = ["explorer.exe", "shell:AppsFolder\\" + found]
            run(argv, **quiet)
        else:
            launcher = which("gtk-launch") or which("dex")
            if launcher is None:
                return {"ok": False, "error": "gtk-launch is missing (package libgtk-3-bin): it opens applications."}
            run([launcher, found], start_new_session=True, **quiet)
        return {"ok": True, "opened": found, "name": name}   # the driver watches for the window (Driver._app_in_front)
    return {"ok": False, "error": "Opening applications is not supported here."}


# Windows and Linux shell layers that can sit in front without being what the user looks at (Click to Do, the start
# menu, search, the touch keyboard): never "the window in front".
SHELL_OVERLAYS = frozenset({"clicktodo", "shellexperiencehost", "startmenuexperiencehost", "searchhost", "searchapp",
                            "textinputhost", "lockapp", "widgets", "shellhost", "windowsinternal.composableshell"})


def is_overlay(app: str, title: str = "") -> bool:
    name = re.sub(r"\.exe$", "", (app or "").strip().lower())
    if name in SHELL_OVERLAYS:
        return True
    return name == "explorer" and (title or "").strip().lower() in ("", "program manager")  # the desktop itself


def visible_windows(call: Callable[[dict[str, Any]], Any]) -> list[tuple[str, str]]:
    """App and title of each window on the screen, frontmost first, as computer_use lists them; empty when it cannot."""
    try:
        raw = call({"action": "list_windows"})
        data = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, TypeError):
        return []
    windows = data.get("windows") if isinstance(data, dict) else data
    return [(str(w.get("app_name") or w.get("app") or ""), str(w.get("title") or ""))
            for w in (windows if isinstance(windows, list) else []) if isinstance(w, dict) and not w.get("off_screen")]


def front_window_app(call: Callable[[dict[str, Any]], Any]) -> str:
    """The app of the frontmost real window, shell layers skipped."""
    return next((app for app, title in visible_windows(call) if app and not is_overlay(app, title)), "")


def answer_desktop_approvals(answer: Optional[Callable[..., str]] = None) -> bool:
    """Hermes's desktop prompts go to `answer` (Driver.hermes_asks: the capsule), or, without it, to the terminal.

    Started from Hermes, this process inherits its interactive mode, so Hermes asks for each click or keystroke on
    stdin, which is Talaria's own channel to the app: nobody would see the question and the action would wait forever.
    Hermes's hard blocks and deny rules still apply before any prompt."""
    os.environ["HERMES_INTERACTIVE"] = "1"
    for name in ("HERMES_EXEC_ASK", "HERMES_GATEWAY_SESSION"):
        os.environ.pop(name, None)
    try:
        from tools.computer_use.tool import set_approval_callback  # noqa: PLC0415 - Hermes core, present at run time
    except ImportError:
        return False
    if answer is not None:
        set_approval_callback(answer)
    return True


def load_computer_use() -> bool:
    """Outside a conversation Hermes has not loaded its tools: asking for the definition loads computer_use."""
    try:
        from model_tools import get_tool_definitions  # noqa: PLC0415 - same seam as the brain's tools (#3)
        found = get_tool_definitions(enabled_toolsets=["computer_use"], quiet_mode=True, skip_tool_search_assembly=True)
    except Exception:
        return False
    return any(t.get("function", {}).get("name") == "computer_use" for t in found)


def open_names(windows: list[tuple[str, str]], menu: dict[str, str], refuse: Callable[..., bool]) -> list[str]:
    """What open_app calls the apps that have a window, the front one first. A window gives the program's name (msedge, WINWORD), that the menu
    may write otherwise; one that no app of the menu, or several, could be is left out. Nothing of the titles."""
    found: list[str] = []
    for app, title in windows:
        if not app or title in OURS or is_overlay(app, title):
            continue
        ran = program(app)
        named = [name for name, app_id in menu.items() if ran == name or ran in _programs(app_id)]
        if len(named) == 1 and named[0] not in found and not refuse(app, running=True) and not refuse(named[0]):
            found.append(named[0])
    return found


OURS = ("Talaria", "Talaria overlay")   # the companion's own windows (main.js): always on top


def front_windows(call: Callable[[dict[str, Any]], Any]) -> Optional[list[tuple[Any, str, str]]]:
    """The window in front, shell layers and ours skipped: its number, app and title. All of them where the system gives no
    order (X11). None when they cannot be listed, or do not say whose they are (some X11 desktops)."""
    try:
        raw = call({"action": "list_windows"})
        rows = [w for w in (json.loads(raw) if isinstance(raw, str) else raw)["windows"] if not w.get("off_screen")]
        rows = [w for w in rows if w.get("title") not in OURS and not is_overlay(str(w.get("app_name") or ""), str(w.get("title") or ""))]
    except Exception:  # noqa: BLE001 - told as unknown
        return None
    tied = len(rows) > 1 and rows[0].get("z_index") is not None and len({w.get("z_index") for w in rows}) == 1
    rows = rows if tied else rows[:1]
    return [(w.get("window_id"), str(w["app_name"]), str(w.get("title") or "")) for w in rows] if all(w.get("app_name") for w in rows) else None


def window_in_front(call: Callable[[dict[str, Any]], Any]) -> dict[str, str]:
    """The app and the title of the window in front; {} when nobody knows which one it is."""
    front = front_windows(call) or []
    if len(front) > 1:   # no order (X11): the one with the keyboard, that Hermes's own picture would be of
        try:
            from tools.computer_use.cua_backend_capture import _linux_x11_active_window_id  # noqa: PLC0415 - Hermes core, present at run time
            active = _linux_x11_active_window_id()
        except Exception:  # noqa: BLE001 - told as unknown
            active = None
        front = [w for w in front if w[0] == active]
    return {"app": front[0][1], "title": front[0][2]} if len(front) == 1 else {}


def still_in_front(window: Any, call: Callable[[dict[str, Any]], Any], *, counts: bool = False) -> bool:
    """`window`, as it was told: its title may have gained or lost the mark of a document that was changed. `counts`: or another number of
    messages, another time; enough to look at it, not to act there."""
    def bare(w: dict[str, str]) -> tuple[Any, str]:
        title = str(w.get("title") or "")
        return w.get("app"), re.sub(r"[\s*●•]+", " ", _still(title) if counts else title).strip()
    now = window_in_front(call)
    return bool(now) and isinstance(window, dict) and bare(window) == bare(now)


# ── The driver ───────────────────────────────────────────────────────────────

class Stopped(Exception):
    """The user cancelled (Esc, « stop », a countdown cancelled)."""


class Ended(Exception):
    """A step that waited for a yes ends without it: the sentence of brain.SPOKEN that tells the user why."""


def _cut(text: str, most: int) -> str:
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def _short(text: str, most: int = SHOWN_NAME) -> str:
    return _cut(_shown(text), most)


def _named(place: str, person: str, known: Any = frozenset()) -> tuple[bool, bool]:
    """Whether a field or a title names that person, and whether it says anything that may be somebody else, `known` words aside."""
    text = fold(re.sub(r"[<(][^<>()\s]+@[^<>()\s]+[>)]", "", place))   # their address after their name is them
    rest, found = re.subn(rf"(?<![a-z0-9]){re.escape(fold(person))}(?![a-z0-9])", " ", text) if fold(person) else (text, 0)
    return found > 0, "#" in place or not set(rest.split()) <= PLAIN | ADDRESSED | COPIED | known


def _somebody_else(field: str, person: str, title: str) -> bool:
    """The box of a message names somebody that neither the person nor the window's title is: the box is right."""
    first = (fold(field).split() or [""])[0]
    return (first in BOX or bool(fold(person)) and first in REPLIES) and _named(field, person, BOX | REPLIES | set(re.findall(r"\w+", fold(title))))[1]


def _hides(control: Optional[Control], label: str = "") -> bool:
    """A field for a password."""
    if control is not None and re.search(r"(?i)secure|password", control.role):
        return True
    return _SECRET_RE.search(fold(f"{label} {control.label if control is not None and kind(control.role) == 'champ' else ''}")) is not None


def _start(command: str, dangers: list[str]) -> str:
    """The start of a command; when it is cut, all that makes it dangerous and does not show: it hides behind a long one."""
    shown = _shown(command)
    if len(shown) <= SHOWN_COMMAND:
        return shown
    pieces = [_shown(danger)[:SHOWN_NAME].rstrip() for danger in dangers]
    head = shown[:SHOWN_COMMAND].rstrip()
    if any(piece not in head for piece in pieces):
        head = shown[:SHOWN_NAME].rstrip()
    for piece in pieces:
        if piece not in head:
            head += f"… {piece}"
    return f"{head}…"


def _looks_for(field: str) -> bool:
    return len(field) <= 60 and _LOOKS_FOR_RE.search(fold(field)) is not None


def _mark(args: dict[str, Any]) -> dict[str, Any]:
    """What the brain alone knows of this gesture (safety.mark)."""
    return args.get("_mark") or {}


# A clock, a percentage, a duration or a counter in brackets moves by itself.
_MOVES_RE = re.compile(r"(?i)\(\d+\)|\d+\s?%|\b\d{1,2}\s?[:h]\s?\d{2}(?::\d{2})?\b|\b\d+\s?(?:s|sec|min|mn|h|hours?|heures?|horas?|std)\b")


def _still(text: str) -> str:
    return _MOVES_RE.sub("", text).strip()


# In a conversation, more comes and goes by itself: a mark or « 1 nouvel élément » in the title, how long ago, who is typing.
_NEWS_RE = re.compile(r"(?i)^[!*•●]\s*|\s+[-–—|]\s+\d+\s+(?:nouve\w+|new|nuev\w+|neue?\w*|unread|non lus?)\b[^-–—|]*(?=\s[-–—|]|$)")
_AGO_RE = re.compile(r"(?i)\bà l['’]instant\b|\bil y a (?:\d+|une?|quelques) \w+|\b(?:just|right) now\b|\b(?:\d+|an?|a few) \w+ ago\b|\bahora mismo\b|\bhace (?:\d+|una?|unos) \w+"
                     r"|\bgerade eben\b|\bvor (?:\d+|einer|einem|wenigen) \w+")
_TYPING_RE = re.compile(r"(?i)\btrain d['’]écrire\b|\bécri(?:t|vent)\s?(?:…|\.\.\.)|\b(?:is|are) typing\b|\btyping\s?(?:…|\.\.\.)|\bescribiendo\b|\b(?:schreib(?:t|en)|tipp(?:t|en))\b.*(?:…|\.\.\.)|^(?:en ligne|online|en línea)$")
_ALSO_RE = re.compile(r"(?:,|&|\+|\b(?:et|and|y|und)\b)\s*[A-ZÀ-Þ]")   # one more person


def _talk(text: str) -> str:
    return "" if _TYPING_RE.search(text) else _still(_AGO_RE.sub("", _NEWS_RE.sub("", text)))


def _centre(control: Control) -> tuple[float, float]:
    x, y, width, height = control.box or (0.0, 0.0, 0.0, 0.0)
    return x + width / 2, y + height / 2


def _in_line(screen: Screen, control: Control) -> list[Control]:
    """The controls with a name on a control's line, itself too."""
    reach = max(8.0, control.box[3] / 2 if control.box else 0.0)
    return [c for c in screen.controls.values() if c.label and c.box and abs(_centre(c)[1] - _centre(control)[1]) <= reach]


def _beside(screen: Screen, control: Control) -> Counter:
    """The names on a control's line: what tells one « Supprimer » of a list from the next."""
    return Counter(c.label for c in _in_line(screen, control))


def _same_window(before: Screen, now: Screen, about: str) -> bool:
    """The title, the rows, the fields, the boxes, the amounts and what names the thing: the rest comes and goes (a notice,
    « is typing »). With nothing on the screen to tell the thing by, all of it has to be the same."""
    wanted = things(about)
    loose = lambda screen: [c for c in screen.controls.values() if c.label and _role(c) not in ("bouton", "lien", "menu")]  # noqa: E731
    known = bool(wanted) and wanted <= things(" ".join([before.title, *(c.label for c in loose(before))]))

    def told(screen: Screen) -> Counter:
        return Counter(_still(c.label) for c in (loose(screen) if known else screen.controls.values()) if c.label and (
            not known or _role(c) in ("ligne", "champ", "case", "onglet") or amounts(c.label) or wanted & things(c.label)))
    return _still(before.title) == _still(now.title) and told(before) == told(now)


def _shifted(before: Screen, now: Screen, y: float) -> bool:
    """Something with a name is elsewhere by now, or the line at this height no longer holds what it did: what was aimed at by its
    place may be another row. What comes, goes or counts beside it is no move."""
    was, there = {}, {}
    for places, screen in ((was, before), (there, now)):
        for c in screen.controls.values():
            if c.box:
                places.setdefault(_still(c.label), []).append(c.box)

    def gone(box: Any, places: list) -> bool:   # a counter that gets wider takes a few points
        return not any(abs(box[0] - b[0]) <= 8 and abs(box[1] - b[1]) <= 8 for b in places)
    return any(gone(box, there.get(name, [])) and (box[1] <= y <= box[1] + box[3] or name and any(gone(b, was[name]) for b in there.get(name, [])))
               for name in was for box in was[name])


def _nearest(controls: list[Control], point: Any) -> Optional[Control]:
    return min(controls, key=lambda c: sum(abs(a - b) for a, b in zip(_centre(c), point)), default=None)


def _namesakes(screen: Screen, control: Control) -> list[Control]:
    """All the controls of that kind and name: a list has one « Supprimer » on each row."""
    return [c for c in screen.controls.values() if (c.role, c.label) == (control.role, control.label)]


def _win_token_elevated(advapi32: Any, kernel32: Any, proc_handle: Any) -> Optional[bool]:
    """Return True/False for a Win32 process handle's TokenElevation, True on ACCESS_DENIED, else None."""
    import ctypes  # noqa: PLC0415

    tok = ctypes.c_void_p()
    if not advapi32.OpenProcessToken(proc_handle, 0x0008, ctypes.byref(tok)):
        return True if ctypes.get_last_error() == 5 else None
    try:
        val, size = ctypes.c_uint32(), ctypes.c_uint32()
        if not advapi32.GetTokenInformation(tok, 20, ctypes.byref(val), 4, ctypes.byref(size)):
            return True if ctypes.get_last_error() == 5 else None
        return bool(val.value)
    finally:
        kernel32.CloseHandle(tok)


def window_elevated(app: str = "", title: str = "") -> bool:
    """True on Windows when the active window runs as administrator while Talaria does not (UIPI drops input).

    Uses TokenElevation (covers standard 'Run as administrator' apps; UIAccess high-IL tools are still checked
    downstream by cua-driver). When `app` or `title` is supplied from the captured screen, requires the foreground
    HWND to match either the process image stem or the window title to avoid unrelated-window refusals.
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes  # noqa: PLC0415

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        adv = ctypes.WinDLL("advapi32", use_last_error=True)

        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle.restype = ctypes.c_int
        k32.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint32)]
        k32.QueryFullProcessImageNameW.restype = ctypes.c_int
        u32.GetForegroundWindow.restype = ctypes.c_void_p
        u32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        u32.GetWindowThreadProcessId.restype = ctypes.c_uint32
        u32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        u32.GetWindowTextW.restype = ctypes.c_int
        adv.OpenProcessToken.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
        adv.OpenProcessToken.restype = ctypes.c_int
        adv.GetTokenInformation.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
        adv.GetTokenInformation.restype = ctypes.c_int

        if _win_token_elevated(adv, k32, k32.GetCurrentProcess()) is True:
            return False
        hwnd = u32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = ctypes.c_uint32()
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value <= 0 or pid.value == os.getpid():
            return False

        tbuf = ctypes.create_unicode_buffer(512)
        tlen = u32.GetWindowTextW(hwnd, tbuf, len(tbuf))
        fg_title = tbuf.value[:tlen].strip().casefold() if tlen > 0 else ""
        want_app = PureWindowsPath(app).stem.casefold() if app.strip() else ""
        want_title = title.strip().casefold()

        handle = k32.OpenProcess(0x1000, False, pid.value)
        if not handle:
            if ctypes.get_last_error() != 5:
                return False
            if want_app or want_title:
                return bool(fg_title and ((want_title and want_title == fg_title) or (want_app and want_app in fg_title)))
            return True
        try:
            if want_app or want_title:
                ebuf = ctypes.create_unicode_buffer(520)
                elen = ctypes.c_uint32(len(ebuf))
                fg_stem = PureWindowsPath(ebuf.value).stem.casefold() if k32.QueryFullProcessImageNameW(handle, 0, ebuf, ctypes.byref(elen)) and ebuf.value else ""
                if not ((want_app and fg_stem == want_app) or (want_title and fg_title and want_title == fg_title)):
                    return False
            return _win_token_elevated(adv, k32, handle) is True
        finally:
            k32.CloseHandle(handle)
    except Exception:
        return False


class Driver:
    """Runs the brain's calls on this computer through `computer_use`, with Talaria's rails."""

    def __init__(self, call: Callable[[dict[str, Any]], Any], policy: Policy, *, approvals: str = "manual",
                 show: Optional[Callable[[dict[str, Any]], None]] = None, platform: str = sys.platform,
                 sleep: Callable[[float], None] = time.sleep, browser: Callable[[str], Any] = open_address,
                 launch: Optional[Callable[..., dict[str, Any]]] = None, clock: Callable[[], float] = time.monotonic,
                 snap: Optional[Callable[[], Optional[dict[str, Any]]]] = None,
                 elevated: Optional[Callable[[str, str], bool]] = None):
        self.raw_call = call
        self.policy = policy
        self.approvals = approvals
        self.show = show or (lambda message: None)
        self.platform = platform
        self.sleep = sleep
        self.browser = browser
        self.launch = launch or open_app
        self.clock = clock
        self.snap = snap
        self.elevated = elevated if elevated is not None else window_elevated
        self.screen = Screen()
        self.target = ""   # the app Talaria opened in this request; "" = the window in front
        self.seen: list[str] = []    # the names on screen at the last look: what a `read` step compares with
        self.shown = Screen()        # the list the brain last saw: what its numbers and its places mean
        self._meant: Optional[Control] = None   # the control of that list this step gives by its number, or by its name and place
        self.typed: list[str] = []   # what was typed since: its echo is never the value read
        self._held: Optional[float] = None   # when the user last spoke during a countdown
        self._asked = ""             # this step has had its countdown ("count") or its "yes": its second half does not wait again
        self.quotes = True           # this app knows which words of a send's question a yes may repeat; an older one takes any
        self._questions = 0          # a yes answers the question of that number only
        self._yes = 0
        self._about = ""             # what this step deletes or pays, in the model's words
        self._access = False         # what this step was asked about gives an access
        self._to = ""                # who gets what this step sends, in the model's words
        self._going = False          # what this step was asked about is sent or published
        self._cancelled: Callable[[], bool] = lambda: False
        self._allowed: Optional[bool] = None   # the user's yes to Hermes's question for this session; None: Hermes asks elsewhere
        self._unasked: set[str] = set()   # kinds of action Hermes lets go without a question
        self._answer = ""            # how the question asked inside a call ended
        self._grants = ""            # the session under which Hermes keeps what it was granted
        self._clip = threading.Lock()
        self._clip_hold = CLIP_HOLD_WINDOWS if platform == "win32" else CLIP_HOLD
        self._copied: Optional[str] = None   # what the user had copied, until it is given back
        self._pastes = 0
        self._pasted = ("", 0.0)     # the text of the last paste, and when
        self.wrote = ("", "", "", "")   # the app, window, words and field of what was typed and not sent yet: what a send sends
        self._before = self.wrote    # the same, at the end of the request before: it may still be in its box
        self._box: Optional[Control] = None      # the field the keyboard is in, when it is one of the screen
        self._wrote_in: Optional[Control] = None   # and the one those words went in
        self._all = False            # everything there is selected: what is typed takes its place
        self.sending = False         # the step under way sends them
        self._to_send = ("", "")     # the app and window where they were said to be a send, or their field was: Return sends there too
        self._tabbed = False         # Tab was pressed since: Return or a space may press the button that sends
        self._pieces: list[str] = []   # the last short figures typed, one box after the other (safety.pieces_of)
        self._last_shot: Optional[dict[str, Any]] = None
        self._told_unseen = ""       # why no picture is taken for now, as the user was told
        self._ax_fresh_target: Optional[str] = None
        self._ax_fresh_at = 0.0
        self.errand = False          # the request comes from the Hermes agent, not from the user
        self._touched = 0.0          # when the user last touched the computer
        self._acted: list[float] = []   # when Talaria did, in this request: the system may count it as a touch
        self._field = ""             # the last thing clicked: where the next text goes
        self._writing = False        # the keys go in a text
        # Per app that runs what is typed: the line under way, and whose words; or, with no text, what the model says it does.
        self._lines: dict[str, list[tuple[str, str]]] = {}
        self._agreed: Optional[str] = None   # that line, once shown or agreed to: its Return is not asked again
        self._ran: set[str] = set()  # the lines that went through: a terminal still shows them
        self._page_at = 0.0   # when a page just opened has had its time to come
        self._away: dict[str, list[tuple[str, str]]] = {}   # what waits in the other tabs of a terminal
        self._cut: dict[str, list[tuple[str, str]]] = {}    # the line Ctrl+U took out: Ctrl+Y puts it back
        self._windows: list[tuple[str, str]] = []   # those on the screen, as last listed
        self._moved: Optional[tuple[float, str, str]] = None  # the last gesture not looked at yet: when, its name, the list before it
        self._quick_before: Optional[tuple[Optional[tuple[str, str, tuple[tuple[tuple[str, str], int], ...]]], float]] = None
        self._looked_at, self._stale = 0.0, False   # when the controls were last read, and whether a gesture went through since
        self._warm_lock = threading.Lock()
        self._warming = False
        self.waited = False   # the brain waited for the network since it was shown the screen: up to a minute and a half

    def call(self, args: dict[str, Any], again: Optional[Callable[[], None]] = None) -> Any:
        """One call of computer_use. The first time in a session, Hermes asks the user in the middle of it: after their
        yes the call leaves a second time, for the same control (`again` runs just before)."""
        action = str(args.get("action") or "")
        asks = self._allowed is False and action in INPUT_ACTIONS and action not in self._unasked
        if asks and not self._renumber(args):
            return {"ok": False, "error": "This control is not on the screen any more."}
        before, under = self.screen, self._under(args)
        self._answer = ""
        out = self.raw_call(args)
        if action in INPUT_ACTIONS:
            self._acted.append(self.clock())
        if not self._answer:
            if asks:
                self._unasked.add(action)
            return out
        if self._answer != "yes":
            raise Stopped() if self._answer == "stop" else Ended(self._answer)
        if action in INPUT_ACTIONS:
            self._find_again(before, under, args, self._cancelled)
        if again is not None:
            again()
        out = self.raw_call(args)
        if action in INPUT_ACTIONS:
            self._acted.append(self.clock())
        return out

    def hermes_asks(self, command: str, description: str, **kw: Any) -> str:
        """Hermes's own question, inside a call of computer_use: may Talaria drive this computer? Asked once a session,
        in the capsule. A new capture would renumber the controls under this very call, so a yes only answers « deny »
        here: the call leaves again (see `call`), and is then granted."""
        if self._allowed:
            return "session" if kw.get("allow_session", True) else "once"
        try:
            self._ask(_say("ask_hermes"), "", self._cancelled)
        except Stopped:
            self._answer = "stop"
            return "deny"
        except Ended as end:
            self._answer = str(end)
            return "timeout"
        self._allowed, self._answer = True, "yes"
        try:
            from tools.approval import get_current_session_key  # noqa: PLC0415 - Hermes core, present at run time
            self._grants = get_current_session_key()
        except ImportError:
            pass
        return "deny"

    def new_session(self) -> None:
        """A new voice session: Hermes's question is asked again, and what it had been granted is taken back."""
        self._allowed, self._unasked, self._told_unseen, self._pieces = False, set(), "", []
        if self._grants:
            from tools.approval import clear_session  # noqa: PLC0415

            clear_session(self._grants)
            self._grants = ""

    # What the brain sees
    def _seen(self, raw: Any) -> Screen:
        """A capture, emptied when a password app or a bank's page is in front: what is on it never leaves here."""
        screen = parse_capture(raw)
        if self.policy.app_blocked(screen.app, running=True) or self.policy.page_blocked(screen.app, screen.title):
            screen.hidden, screen.controls, screen.whole, screen.image = True, {}, {}, ""
        return screen

    def _unseen(self) -> str:
        """Why the picture stays on this computer: it holds the whole screen, and computer_use does not say where the
        windows are, so a protected one beside cannot be taken out of it. "" when it may leave."""
        try:
            windows = visible_windows(self.call)
        except Exception:  # noqa: BLE001 - not known is not the same as none
            windows = []
        self._windows = windows
        if any(self.policy.app_blocked(app or title, running=True) or self.policy.page_blocked(app, title) for app, title in windows):
            return BESIDE
        if any(cover(title) != title for _, title in windows):   # drawn on the screen, with no frame to cover
            return TITLED
        return "" if windows else UNLISTED

    def _capture(self, mode: str) -> tuple[Screen, Any]:
        """The window the user sees, read now; and the raw answer."""
        raw = self.call({"action": "capture", "mode": mode, **({"app": self.target} if self.target else {})})
        screen = self._seen(raw)
        if not self.target and not screen.hidden and (is_overlay(screen.app) or not screen.controls):
            # An invisible shell layer in front (Windows' Click to Do): the window the user sees is behind it.
            if (behind := front_window_app(self.call)) and behind != screen.app:
                raw = self.call({"action": "capture", "mode": mode, "app": behind})
                screen = self._seen(raw)
        return screen, raw

    def there(self) -> Screen:
        """The window in front, only read, and never another one: an empty Screen when it cannot be. What the hands were at, and what the brain
        was shown, stay as they are."""
        self._ax_fresh_target = None   # computer_use numbers its controls again
        front = window_in_front(self.call).get("app")
        if not front and len(front_windows(self.call) or []) > 1:   # any of them
            return Screen()
        for aim in ({}, {"app": front}):   # by itself, computer_use takes the one with the keyboard, or one of ours that is over it
            screen = self._seen(self.call({"action": "capture", "mode": "ax", **aim}))
            if not front or screen.app == front:
                return screen
        return screen if screen.hidden else Screen()

    def _controls_now(self) -> Optional[str]:
        self._ax_fresh_target = None
        try:
            fresh, _ = self._capture("ax")
            # computer_use numbers the controls of its latest capture: an element number sent from an older one
            # would hit another control. The labels are kept in step, and a number is checked against its label.
            if fresh.controls:
                fresh.image, fresh.mime, fresh.extent = self.screen.image, self.screen.mime, self.screen.extent
            if fresh.controls or fresh.hidden:
                self.screen, self._looked_at, self._stale = fresh, self.clock(), False
                self._ax_fresh_target, self._ax_fresh_at = self.target, self.clock()
            return fresh.listing()
        except Exception:
            return None

    def _read(self) -> dict[str, Any]:
        """What the plan made appear since the last look (a result, a total): its value, when there is one clear
        one, so the brain says it with no new look. Never the echo of what was typed."""
        self._controls_now()
        def squeeze(text: str) -> str:
            return "".join(ch for ch in fold(text) if ch.isalnum())
        echoes = [e for e in (squeeze(t) for t in self.typed) if e]
        left: dict[str, int] = {}
        for label in self.seen:
            left[label] = left.get(label, 0) + 1
        changed: list[str] = []
        for control in self.screen.controls.values():
            label = control.label
            if not label:
                continue
            if left.get(label, 0) > 0:
                left[label] -= 1
                continue
            flat = squeeze(label)
            if flat and any(e == flat or (len(e) >= 4 and e in flat) for e in echoes):
                continue
            if label not in changed:
                changed.append(label)
        numeric = [t for t in changed if any(ch.isdigit() for ch in t)
                   and all(ch.isdigit() or ch in " \u00a0\u202f,.-−%€$£" for ch in t)]
        value = changed[0] if len(changed) == 1 else numeric[0] if len(numeric) == 1 else None
        self.seen = [c.label for c in self.screen.controls.values() if c.label]   # a second read: what is new since
        return {"ok": True, "changed": [self._told(label) for label in changed[:8]], **({"value": self._told(value)} if value else {"found": False})}

    def _app_in_front(self, name: str, before: Optional[list[tuple[Any, str, str]]]) -> Optional[bool]:
        """Waits for the app just opened, ready once a window of its own is in front with its controls. Whether it was seen there;
        None when that cannot be known."""
        start, known = self.clock(), {number for number, _, _ in before or []}
        while True:
            front = front_windows(self.call)
            self._look(with_image=False)
            ready, waited = bool(self.screen.controls or self.screen.hidden), self.clock() - start
            if front is None or before is None:   # its controls are all there is to go by
                if ready or waited >= APP_WAIT:
                    return None
            else:
                own = [w for w in front if w[1] == self.screen.app]
                new = any(number not in known for number, _, _ in own)
                # Windows can give it another name than the user's: its title has theirs, and its controls cannot be read by it.
                if new and ready or not self.screen.app and any(number not in known and fold(name) in fold(title) for number, _, title in front):
                    return True
                if waited >= (APP_WAIT if not ready else APP_THERE if own else APP_BEHIND):
                    return True if new or own and len(front) == 1 else None if own else False   # among several with no order: nobody knows
            self.sleep(0.15)

    def _address_in_front(self, before: Optional[list[tuple[Any, str, str]]], web: bool, wait: float) -> Optional[bool]:
        """Waits for the window an address opens in: another one in front, or the same with another title. Whether it was seen;
        None when that cannot be known."""
        self._page_at, until = self.clock() + PAGE_WAIT, self.clock() + wait
        while True:
            front = front_windows(self.call)
            if before is not None and any(w not in before and (not web or on_web(w[1], w[2])) for w in front or []):
                return True
            if (left := until - self.clock()) <= 0:
                return None if before is None or front is None else False
            self.sleep(min(0.1, left))

    def _until_settled(self, seconds: float, cancelled: Callable[[], bool], *, since: Optional[float] = None,
                       before: str = "", quiet: float = 0.0) -> float:
        """The model's `wait`, over as soon as the window's controls have changed and then held (the page loaded,
        the panel opened); controls that never change wait the whole time: what is awaited has not come yet.
        After a gesture: from `since`, against the list `before` it; `quiet` seconds without a change are enough, and a
        change before QUIET may be the window's own (it moved while the model was thinking): the effect may still come."""
        start = self.clock() if since is None else since
        previous = self._controls_now()
        first = before or previous
        changed = bool(previous) and previous != first
        while self.clock() - start < seconds and not cancelled():
            if quiet and not changed and self.clock() - start >= quiet:
                break
            self.sleep(0.25)
            now = self._controls_now()
            if now is None:
                continue
            changed = changed or now != first
            if changed and now and now == previous and self.clock() - start >= min(quiet, QUIET):
                break   # an empty window is still being drawn
            previous = now
        return self.clock() - start

    def warm(self) -> None:
        """Warms the computer_use daemon (and retries an empty app list) on session open so the first look
        does not pay cold startup or wait after Hermes releases an idle driver. Single-flight; silent on error."""
        with self._warm_lock:
            if self._warming:
                return
            self._warming = True
        try:
            try:
                self.raw_call({"action": "list_windows"})
            except Exception:  # noqa: BLE001 - best-effort warm-up
                pass
            if self.platform != "darwin" and not _APP_CACHE.get(self.platform):
                try:
                    _cached_apps(self.platform)
                except Exception:  # noqa: BLE001 - best-effort warm-up
                    pass
        finally:
            with self._warm_lock:
                self._warming = False

    def _screen_has(self, needle: str, *, for_gone: bool = False, start_app: str = "") -> Optional[bool]:
        """Checks a fresh filtered accessibility read for `needle` (accent-folded, after safety.cover masking).
        Returns None on any capture error, empty/protected screen, or (for until_gone) incomplete/switched screen."""
        raw = self._controls_now()
        if not raw or self.screen.hidden or not self.screen.controls:
            return None
        if for_gone and start_app and self.screen.app and self.screen.app != start_app:
            return None
        want = fold(needle)
        if not want:
            return None
        if want in fold(cover(self.screen.title or "")):
            return True
        covered, _ = self.screen._cover()
        if any(want in fold(label) for label in covered.values()):
            return True
        if for_gone and not self.screen.whole:
            if self.screen.missing or (self.screen.cut and len(needle) > self.screen.cut):
                return None
        return False

    def _wait_for(self, seconds: float, cancelled: Callable[[], bool], *,
                  until: str = "", until_gone: str = "") -> dict[str, Any]:
        """Polls the filtered accessibility tree until `until` appears or `until_gone` is absent on two
        consecutive valid reads (or `seconds` elapses / request is cancelled)."""
        start = self.clock()
        deadline = start + seconds
        start_app = "" if self.screen.hidden else (self.screen.app or "")
        absent_streak = 0
        matched = False
        while not cancelled():
            present = self._screen_has(until or until_gone, for_gone=bool(until_gone), start_app=start_app)
            if not start_app and not self.screen.hidden and self.screen.app:
                start_app = self.screen.app
            if until:
                if present is True:
                    matched = True
                    break
            elif present is False:
                absent_streak += 1
                if absent_streak >= 2:
                    matched = True
                    break
            else:
                absent_streak = 0
            if cancelled():
                break
            left = deadline - self.clock()
            if left <= 0:
                break
            self.sleep(min(_WAIT_POLL, left))
        self._moved = None
        waited = round(self.clock() - start, 1)
        if matched:
            return {"ok": True, "waited": waited, "matched": True}
        return {"ok": False, "waited": waited, "matched": False, "error": "Condition not met in time: look at the screen."}

    def look(self) -> dict[str, Any]:
        """What the brain is shown: the controls of the window in front (computer_use, accessibility only: fast, no
        vision model) and a screenshot of the whole screen from the companion app. Its numbers are what the brain's
        `element` means until the next one."""
        self._moved, self._quick_before, self._windows = None, None, []
        seen = self._look()
        self.shown, self.waited = self.screen, False
        return {**seen, "apps": open_names(self._windows, _APP_CACHE.get(self.platform) or {}, self.policy.app_blocked)}

    def look_after(self, cancelled: Callable[[], bool] = lambda: False) -> dict[str, Any]:
        """What the brain is shown after its actions, once what the last gesture opened is there. Controls read a moment
        ago (that wait, an app that opened) are not read again: only the picture is taken."""
        self._quick_before = None
        if self._moved is not None:
            at, name, before = self._moved
            seconds, quiet = SETTLE[name]
            self._until_settled(seconds, cancelled, since=at, before=before, quiet=quiet)
            self._moved = None
        seen = self._look(reuse_ax=True)
        self.shown, self.waited = self.screen, False
        return seen

    @staticmethod
    def _ax_signature(screen: Screen) -> Optional[tuple[str, str, tuple[tuple[tuple[str, str], int], ...]]]:
        if screen.hidden or not screen.controls:
            return None
        counts = Counter((c.role, _still(c.label)) for c in screen.controls.values())
        return (screen.app, _still(screen.title), tuple(sorted(counts.items())))

    def quick_confirmed(self, calls: list[dict[str, Any]], results: list[dict[str, Any]],
                        cancelled: Callable[[], bool]) -> bool:
        """Checks via AX only (no screenshot, no model call) that a quick turn ending on a click or allowlisted key
        changed the window or its controls. Returns False and marks the last result unconfirmed when no change could
        be confirmed or the baseline is unknown, so the caller falls back to look_after()."""
        if not calls or not results:
            return True
        last_call = calls[-1]
        name = str(last_call.get("name") or "")
        if name == "press_keys":
            if not _is_quick_key(str((last_call.get("args") or {}).get("keys") or "")):
                return True
        elif name != "click":
            return True
        snap = self._quick_before
        self._quick_before = None
        before_sig, acted_at = snap if snap is not None else (None, self.clock())
        if before_sig is not None:
            got_read = False
            for delay in _QUICK_POLLS:
                if cancelled():
                    return False
                if (wait := acted_at + delay - self.clock()) > 0:
                    self.sleep(wait)
                if cancelled():
                    return False
                if self._controls_now() is None:
                    if cancelled():
                        return False
                    continue
                if cancelled():
                    return False
                fresh_sig = self._ax_signature(self.screen)
                if fresh_sig is not None:
                    got_read = True
                    if fresh_sig != before_sig:
                        self._moved = None
                        return True
            if got_read:
                self._moved = None   # already polled a readable AX tree; let look_after() reuse it
        last_out = results[-1].get("result")
        if isinstance(last_out, dict):
            last_out["confirmed"] = False
            last_out.setdefault("note", _QUICK_NOTE)
        return False

    def _look(self, *, with_image: bool = True, reuse_ax: bool = False) -> dict[str, Any]:
        mode = "ax" if self.snap is not None else os.environ.get("TALARIA_CAPTURE_MODE", "ax")
        note = ""
        can_reuse = (reuse_ax and self.snap is not None and self._ax_fresh_target is not None
                     and self._ax_fresh_target == self.target and bool(self.screen.controls)
                     and self.clock() - self._ax_fresh_at < 0.5)
        self._ax_fresh_target = None
        shot: dict[str, Any] = {}

        def picture() -> None:
            try:
                shot.update(self.snap() or {})  # type: ignore[misc]
            except Exception:  # noqa: BLE001 - the controls are enough to go on
                pass
        taking = threading.Thread(target=picture, daemon=True) if with_image and self.snap is not None else None
        unseen = self._unseen() if taking is not None else ""
        if taking is not None:  # while the controls are read: neither waits for the other
            taking.start()
        if not can_reuse:
            try:
                self.screen, raw = self._capture(mode)
                self.typed, self._looked_at, self._stale = [], self.clock(), False
                if self.screen.hidden:
                    note = HIDDEN
                elif not self.screen.controls and not self.screen.image:
                    text = raw if isinstance(raw, str) else str(raw.get("text_summary") or raw.get("error") or raw)
                    note = f"Aucun contrôle lisible dans la fenêtre au premier plan ({_shown(cover(text))[:300]})."
            except Exception as exc:  # a capture that fails leaves the brain with the picture only, not dead
                self.screen = Screen()
                note = f"Contrôles illisibles : {type(exc).__name__}: {exc}"
        else:
            self.typed = []
            self.screen.image = ""   # the picture from before the actions never stands in for a new one
        if taking is not None:
            taking.join()
            if shot.get("image") and not self.screen.hidden:   # taken before it was known what is in front: dropped here
                self._last_shot = {"width": shot.get("width"), "height": shot.get("height"), "scale": shot.get("scale")}
                self.screen.extent = extent_for(self.screen, self._last_shot, platform=self.platform)
                points = self.screen.extent[0] / float(shot["width"]) if self.screen.extent else 1.0
                unseen = unseen or self._unseen()   # one may have come up while it was taken
                image = None if unseen else painted(self.screen, str(shot["image"]), (float(shot.get("x") or 0) * points, float(shot.get("y") or 0) * points))
                if image is None:
                    note = f"{note} {unseen or UNCHECKED}".strip()
                else:
                    self.screen.image, self.screen.mime = image, str(shot.get("mime") or "image/jpeg")
                if (why := {BESIDE: "unseen", TITLED: "titled"}.get(unseen, "")) and why != self._told_unseen:
                    self.show({"type": "notice", "what": why})
                self._told_unseen = why
        elif not with_image and self._last_shot is not None:
            # Keep display extent across control-only polls so coordinate clicks and cursor glides stay scaled.
            self.screen.extent = extent_for(self.screen, self._last_shot, platform=self.platform)
        elif self.screen.image and (image := painted(self.screen, self.screen.image)) != self.screen.image:   # Hermes's own picture
            self.screen.image, note = image or "", note if image else f"{note} {UNCHECKED}".strip()
        self.seen = [c.label for c in self.screen.controls.values() if c.label]
        return {"image": self.screen.image, "mime": self.screen.mime, "elements": self.screen.listing(),
                **({"note": note} if note else {})}

    # What the brain does
    def run(self, calls: list[dict[str, Any]], cancelled: Callable[[], bool],
            told: Callable[[dict[str, Any], Optional[dict[str, Any]]], None] = lambda call, out: None) -> list[dict[str, Any]]:
        """The plan, in order, until a step fails. `told(call, None)` as each step starts, `told(call, result)` as it
        ends; never for one that did not run."""
        results = []
        stop = False
        self._cancelled = cancelled
        for c in calls:
            if stop or cancelled():
                results.append({"call_id": c.get("call_id"), "result": {"ok": False, "skipped": True,
                                                                         "error": "Not run: the rest of the plan was stopped."}})
                continue
            told(c, None)
            try:
                out = self.step(str(c.get("name") or ""), dict(c.get("args") or {}), cancelled)
            except Stopped:
                out = {"ok": False, "cancelled": True, "error": "The user cancelled this action. Do not retry it unless they ask."}
            except Ended as end:
                out = {"ok": False, "ended": _say(str(end)), "error": "Not done: it needed the user's yes. Do not retry it."}
            except Exception as exc:
                out = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            self._note_move(str(c.get("name") or ""), out)
            if not out.get("ok", True):
                stop, self._agreed = True, None   # a yes that was not followed is not kept
            elif self.sending:   # gone: the next send is not of these words
                self._forget()
            told(c, out)
            results.append({"call_id": c.get("call_id"), "result": out})
        return results

    def _note_move(self, name: str, out: dict[str, Any]) -> None:
        """A gesture that went through is waited for at the next look; an app opened or a `wait` was already."""
        if not out.get("ok", True):
            return
        self._stale = self._stale or name in SETTLE
        if name in SETTLE:
            # After several gestures, the list may differ by what the first ones did: the last is judged on its own.
            self._moved = (max(self.clock(), self._page_at), name, self.screen.listing() if self._moved is None else "")
        elif name in ("open_app", "wait"):
            self._moved = None

    def _target(self, args: dict[str, Any], *, wait: bool = True) -> tuple[Optional[Control], Optional[list[int]]]:
        """The control the call names (element checked against label), or its point."""
        self._meant, control = None, None
        if (known := self._uncovered(args)) is None:
            return None, None
        element, label = known.get("element"), str(known.get("label") or "")
        if element is not None:
            control = self.screen.controls.get(_number(element))
            # The number is from the list the brain saw; the window may have been read again since (a wait, a read,
            # an app that opened) and numbered anew: the name it had there says which control is meant.
            given = bool(label)
            self._meant = self.shown.controls.get(_number(args.get("element")))   # its own number: a covered name was given that of now
            label = label or (self._meant.label if self._meant is not None else "")
            if control is not None and fold(label):
                named, opposite = self.screen.find(label), opposed(label, control.label)
                # A longer name that holds it (a message, cut short) keeps its number, unless another control has exactly
                # that name: « Quitter » beside « Quitter sans enregistrer ».
                exact = named is not None and fold(named.label) == fold(label) and not _agree(control.label, label)
                if opposite or exact or not (_holds(control.label, label) or _holds(label, control.label)):
                    control = named or (control if given and not opposite else None)
                    wait = wait and not opposite   # its place is taken: nothing will appear
        if control is None and label:
            control = self.screen.find(label)
            deadline = self.clock() + (LABEL_WAIT if wait else 0)
            while control is None and self.clock() < deadline:
                self.sleep(0.4)
                self._look(with_image=False)
                control = self.screen.find(label)
        if control is not None:
            if element is None and (point := self.screen.to_native(args.get("x"), args.get("y"))):   # of several, the one that is there
                self._meant = _nearest(_namesakes(self.shown, control), point)
                control = _nearest(_namesakes(self.screen, control), point)
            return control, None
        if args.get("x") is not None and args.get("y") is not None:
            point = self.screen.to_native(args.get("x"), args.get("y"))
            if not opposed(label, next(filter(None, self.screen.labels_at(point) or []), "")):
                return None, point
        return None, None

    def _told(self, name: str) -> str:
        """A name read on the screen, as it leaves this computer: of two alike, the one that is a piece of a number."""
        sent = [screen.sent(c) for screen in (self.screen, self.shown) for c in screen.controls.values() if c.label == name]
        return next((covered for covered in sent if covered != name), cover(name))

    def _in_full(self, said: str, cu: dict[str, Any], needs: str) -> str:
        """The model's words, for the person's eyes: « [masqué] » is the number in the name of what it aims at; or the one on its line, when each
        of the window's others is on the line of another button of that name. Else the words stay and say that it is hidden: the wrong account is
        never named. So do a payment's, whose question holds no number but its amount (may_say). Nothing but the mark: the control's name says more."""
        if not (marks := _MARKED_RE.findall(said)):
            return said
        screen, found = self.screen, set()
        for aimed in self._under(cu)[:1]:
            rows = {c.index: {o.index for o in _in_line(screen, c) if screen.sent(o) != o.label} for c in (aimed, *_namesakes(screen, aimed))}
            told = [set(hidden_in(screen.controls[i].label)) for i in rows[aimed.index]]
            alone = len(set().union(*rows.values())) == len(screen.covered()) and all(told) and bool(screen.whole or not screen.missing)
            found = set(hidden_in(aimed.label)) or (set().union(*told) if alone else set())
        if needs != "pay" and len(marks) == len(found) == 1:
            return _MARKED_RE.sub(lambda _: found.pop(), said)
        return _MARKED_RE.sub(_say("hidden_number"), said) if re.search(r"\w", _MARKED_RE.sub("", said)) else ""

    def _uncovered(self, args: dict[str, Any]) -> Optional[dict[str, Any]]:
        """The call with the real name of a control that the brain knows covered (« Compte [masqué] »): the one its number was
        given to, else the only one of that name. None when nothing says which."""
        label = str(args.get("label") or "")
        if "masqu" not in fold(label):
            return args
        named = [c for c in self.screen.controls.values() if fold(self.screen.sent(c)) == fold(label)]
        hidden = [c for c in named if self.screen.sent(c) != c.label]
        if not hidden:
            return None if _MARKED_RE.search(label) and not named else args
        was = self.shown.controls.get(_number(args.get("element")))
        if was is not None and fold(self.shown.sent(was)) == fold(label):   # that very one, or nothing
            hidden = [c for c in hidden if c.label == was.label]
            hidden = [c for c in hidden if c.index == was.index] or hidden[:1]
        return {**args, "element": hidden[0].index, "label": hidden[0].label} if len(hidden) == 1 else None

    def _glide(self, control: Optional[Control], args: dict[str, Any], to: Optional[tuple[Any, Any]] = None,
               cancelled: Optional[Callable[[], bool]] = None) -> None:
        """The companion draws Talaria's cursor gliding to where it acts: computer_use acts in the background and
        the real mouse does not move on Windows and Linux. Sleeps in slices so cancellation is checked at every
        slice without shortening the visual warning."""
        where = to or (self.screen.position(control) if control is not None else (args.get("x"), args.get("y")))
        if not where or where[0] is None or where[1] is None:
            return
        try:
            x, y = float(where[0]), float(where[1])
        except (TypeError, ValueError):
            return
        if cancelled and cancelled():
            raise Stopped()
        self.show({"type": "overlay", "name": "cursor", "args": {"x": round(x), "y": round(y), "ms": int(GLIDE * 1000)}})
        step = GLIDE / GLIDE_SLICES
        for _ in range(GLIDE_SLICES):
            self.sleep(step)
            if cancelled and cancelled():
                raise Stopped()

    def _paste(self, text: str) -> Any:
        """Put the text in at once through the clipboard, then give the user back what they had copied. None when the
        clipboard cannot be set, or holds something that could not be given back."""
        with self._clip:
            copied = self._copied if self._copied is not None else _clipboard()   # two in a row: theirs, not ours
            if copied is None or not _copy(text):
                return None

            def again() -> None:   # after a question: what the user copied meanwhile is theirs, and is given back
                held = _clipboard()
                if held is None:
                    raise Ended("moved")
                if held != text.replace("\r\n", "\n"):
                    self._copied = held
                _copy(text)
            self._copied, self._pastes = copied, self._pastes + 1
            later = threading.Timer(self._clip_hold, self._give_back, args=(self._pastes,))
            later.daemon = True
            try:
                return self.call({"action": "key", "keys": "ctrl+v"}, again)
            finally:
                self._pasted = (text.replace("\r\n", "\n"), self.clock())   # as _clipboard() reads it
                later.start()

    def _give_back(self, paste: int) -> None:
        with self._clip:
            if paste != self._pastes or self._copied is None:
                return   # pasted again since: the last one gives it back; or already done
            copied, self._copied = self._copied, None
            if _clipboard() == self._pasted[0]:   # else the user has copied something meanwhile
                _copy(copied)

    def _own_clipboard(self, cancelled: Callable[[], bool]) -> None:
        """Talaria's own paste has just gone: a copy or a paste asked now is about what the user had copied."""
        if self._copied is None:
            return
        self.sleep(max(0.0, self._pasted[1] + self._clip_hold - self.clock()))
        self._give_back(self._pastes)
        if cancelled():
            raise Stopped()

    def _type_lines(self, text: str) -> Any:
        """Typed line by line with shift+return in between: a new line in a mail and in a web chat alike."""
        out: Any = {"ok": True}
        for n, line in enumerate(re.split(r"\r\n|\r|\n", text)):
            if n and not _ok(out := self.call({"action": "key", "keys": "shift+return"})):
                break
            if line and not _ok(out := self.call({"action": "type", "text": line})):
                break
        return out

    def hold(self) -> None:
        """The user is speaking: a countdown that runs waits for their words, which may correct what leaves."""
        self._held = self.clock()

    def yes(self, question: int) -> None:
        """The user said yes to that question, in the capsule: the only way what it asks about runs."""
        self._yes = question

    def _count(self, what: str, seconds: float, cancelled: Callable[[], bool], ask: int = 0, control: str = "",
               kind: str = "", long: bool = False, about: str = "", to: str = "") -> bool:
        """Shown to the user for that long. Without `ask`, silence lets it go; with it, only a yes to that question does.
        `long`: the capsule grows, to show it whole. `about`: the words of it that a yes may repeat, when not all of them; `to`: who gets it, whom « envoie-le à » may name.
        The voice is given `reads` when a number in it is covered: the person sees the whole of it."""
        self.show({"type": "countdown", **({"ask": ask} if ask else {}), "seconds": seconds, "text": what, **({"reads": reads} if (reads := cover(what)) != what else {}),
                   **({"control": control} if control else {}), **({"kind": kind} if kind else {}), **({"long": True} if long else {}),
                   **({"about": about} if about else {}), **({"to": to} if to else {})})
        left, before = seconds, self.clock()
        while left > 0:
            if cancelled():
                raise Stopped()
            if ask and self._yes == ask:
                return True
            self.sleep(0.1)
            now = self.clock()
            if self._held is None or now - self._held >= HOLD:
                left -= now - before
            before = now
        return not ask

    def _ask(self, text: str, control: str, cancelled: Callable[[], bool], kind: str = "", long: bool = False, about: str = "", to: str = "") -> None:
        """Comes back once the user has said yes. `kind`: a payment, a deletion, a send: « Supprime-le » is a yes to one only."""
        self._questions, self._yes = self._questions + 1, 0
        if not self._count(text, ASK, cancelled, self._questions, control, kind, long, about, to):
            raise Ended("unsent" if kind == "send" and self.wrote[2] else "no_yes")

    def _refused(self, cu: dict[str, Any], policy: Optional[Policy] = None) -> Optional[dict[str, Any]]:
        verdict = self._verdict(cu, policy or self.policy)
        return {"ok": False, "refused": True, "error": verdict[1]} if verdict is not None and verdict[0] == "block" else None

    def _in_pieces(self, text: str) -> Optional[dict[str, Any]]:
        """A card number or an IBAN given box after box: the piece that completes it is not typed. The cells of a sheet are other figures."""
        if is_document(self.screen.app, self.screen.title):
            return None
        typed = list(self._pieces)
        for piece in pieces_of(text):
            typed.append(piece)
            if (number := payment_in_pieces(typed[-PIECES:])) is not None:
                return {"ok": False, "refused": True, "error": never_typed(number)}
        return None

    def _guard(self, cu: dict[str, Any], intent: str, what: str, cancelled: Callable[[], bool],
               called: str = "", policy: Optional[Policy] = None, goes: str = "", said: tuple[str, str, str] = ("", "", "")) -> Optional[dict[str, Any]]:
        """Refuses, waits for the countdown, or for a yes: `cu` then holds the control's number of now. `called`: the
        control's name in the model's words, for one with no name of its own (a send button drawn as an icon).
        Hermes's approvals set to off take the countdown away, never the yes.
        `goes`: this sends or publishes (_goes, _sends); `said`: the question's words then (_leaving)."""
        policy = policy or self.policy
        if (refused := self._refused(cu, policy)):
            return refused
        verdict = self._verdict(cu, policy)
        waits = verdict is not None or intent != "none" or bool(goes) or policy.confirm_word_in(called) is not None
        keys = str(cu.get("keys") or "")
        # A right click only opens a menu, whatever is under it and whatever comes next.
        needs = "" if cu.get("action") == "right_click" else yes_for(
            self._names(cu, called), waits=waits, intent=intent, keys=keys, window=self._window(), title=self.screen.title, app=self.screen.app,
            writing=self._writing) or ("send" if goes else "")
        # A yes covers the whole step, but the access that a dialog come since asks for: that was not in the question.
        if self._asked == "yes" and (needs != "allow" or self._access) or not needs and (self.approvals == "off" or not waits or self._asked):
            return None
        if cancelled():  # stopped just before: nothing to announce
            raise Stopped()
        if needs:
            self._asked = "yes"
            return self._agree(cu, needs, what, called, cancelled, said)
        self._asked = "count"
        if self._alone():
            before, under, deletes = self.screen, self._under(cu), canon_keys(keys).endswith(("delete", "backspace"))
            self._ask(_say("ask_delete_keys" if deletes else "ask_send_keys" if keys else "ask_click", name=_short(what)), "", cancelled,
                      "delete" if deletes else "")
            self._find_again(before, under, cu, cancelled)
        else:
            self._count(what, COUNTDOWN, cancelled)
        return self._refused(cu)   # protected during those seconds, on the page

    def person(self, idle: Any, errand: Optional[bool] = None) -> None:
        """`idle`: seconds since the computer was last touched, as the companion reads it. `errand`: a request begins."""
        now = self.clock()
        if errand is not None:
            before = self.wrote if self.wrote[2] else self._before
            if not (isinstance(idle, (int, float)) and self._acted and now - idle <= self._acted[-1] + 1):
                self._forget()   # sent, changed or dropped by the user since
            self.errand, self._acted, self._field, self._box, self._writing, self._before = errand, [], "", None, False, before
            self._lines = {app: parts for app, parts in self._lines.items() if is_terminal(app) or _AGENT_APP_RE.search(app)}   # an editor's cursor is anywhere by now
            self._touched = now if not isinstance(idle, (int, float)) else now - idle
        elif isinstance(idle, (int, float)) and all(abs(now - idle - at) > 1 for at in self._acted):
            self._touched = max(self._touched, now - idle)

    def for_app(self, call: dict[str, Any]) -> dict[str, Any]:
        """This call as the app is told of it: a field with no name is called by what it holds, and the app's trace writes only the length of such a name."""
        args = call.get("args") or {}
        said = fold(str(args.get("label") or ""))
        if not said or any(fold(c.label) == said and kind(c.role) in ("bouton", "lien", "menu", "onglet", "case") for c in self.shown.controls.values()):
            return call
        return {**call, "args": {**args, "_text": True}}

    def _alone(self) -> bool:
        """An errand, and nobody at the computer for a while: silence is not an agreement."""
        if self.errand and self.snap is not None:
            self.person((self.snap() or {}).get("idle"))
        return self.errand and self.clock() - self._touched >= ABSENT

    def _verdict(self, cu: dict[str, Any], policy: Policy) -> Any:
        return policy.check_computer_use(cu, target_app=self.screen.app or None, target_title=self.screen.title,
                                         label_for=self.screen.labels().get, labels_at=self.screen.labels_at)

    def _under(self, cu: dict[str, Any]) -> list[Control]:
        """The control the action lands on, or those under its point: the smallest, then the buttons that hold it."""
        if cu.get("element") is not None:
            return [c for c in [self.screen.controls.get(cu["element"])] if c is not None]
        if cu.get("coordinate") is None:
            return []
        found = self.screen.controls_at(cu["coordinate"])
        return found[:1] + [c for c in found[1:] if kind(c.role) in ("bouton", "lien", "menu")]

    def _names(self, cu: dict[str, Any], called: str) -> list[tuple[str, str]]:
        under = self._under(cu)
        names = [(_role(c), c.label) for c in under if c.label]
        # The model's own word for it. A control with no name is the icon it says it is.
        where = _role(under[0]) if under and (under[0].label or _role(under[0]) == "champ") else ""
        return names + ([(where, called)] if called else [] if names or not str(cu.get("action")).endswith("click") else [(_role(under[0]) if under else "", "")])

    def _window(self) -> list[tuple[str, str]]:
        return [(_role(c), c.label) for c in self.screen.controls.values() if c.label]

    def _agree(self, cu: dict[str, Any], needs: str, what: str, called: str, cancelled: Callable[[], bool],
               said: tuple[str, str, str] = ("", "", "")) -> Optional[dict[str, Any]]:
        """A payment, a deletion, a send: asked, then done on that same control only."""
        if not self._renumber(cu):   # the plan's own steps may have moved things since the brain looked
            return {"ok": False, "error": f"“{self._told(what) or called}” is not on the screen any more."}
        if self._astray(cu):
            return {"ok": False, "error": f"Not done: things have moved since you looked, or several are called “{self._told(what) or called}”. "
                                          "Give its number, or its place, from the new list."}
        self._about = self._in_full(self._about, cu, needs)
        if (refused := self._refused(cu)):
            return refused
        before, under = self.screen, self._under(cu)
        self._access, self._going = needs == "allow", needs == "send"
        text, control = self._question_of_send(said[0], cu, under, what, called) if self._going else self._question(needs, cu, under, what, called)
        self._ask(text, control, cancelled, needs, len(text) > 2 * SHOWN_NAME, *(said[1:] if self._going else ()))
        self._find_again(before, under, cu, cancelled)
        return None

    def _renumber(self, cu: dict[str, Any]) -> bool:
        """Looks again before a question: `cu` gets its control's number of now. False when it has gone."""
        old = self._under(cu)[:1] if cu.get("element") is not None else []
        self._look_again()
        if not old:
            return True
        there = [c for c in self.screen.controls.values() if (c.role, c.label) == (old[0].role, old[0].label)]
        if there:
            cu["element"] = _nearest(there, _centre(old[0])).index  # type: ignore[union-attr]
        return bool(there)

    def _astray(self, cu: dict[str, Any]) -> bool:
        """The question would name one row and the yes take another: things moved since the brain aimed at this place, or at this one of
        several « Supprimer »; or it only gave their name. Then the one whose line holds what the question names is meant."""
        here, meant = self.screen.controls.get(cu.get("element")), self._meant  # type: ignore[arg-type]
        if here is None:
            return cu.get("coordinate") is not None and _shifted(self.shown, self.screen, cu["coordinate"][1])
        several, given = _namesakes(self.screen, here), meant is not None and (meant.role, meant.label) == (here.role, here.label)
        if max(len(several), len(_namesakes(self.shown, here))) < 2 or given and not _shifted(self.shown, self.screen, _centre(meant)[1]):
            return False
        wanted = things(self._about)
        told = [c.index for c in several if wanted and wanted <= things(" ".join(_beside(self.screen, c)))]
        cu["element"] = told[0] if told else here.index
        return len(told) != 1

    def _find_again(self, before: Screen, under: list[Control], cu: dict[str, Any], cancelled: Callable[[], bool]) -> None:
        """After a yes: goes on only when what it was said to is still there."""
        since = self.clock()
        while True:
            if cancelled():
                raise Stopped()
            self._look_again()
            if self._same(before, under, cu):
                break
            if self.clock() - since >= SAME_WAIT:
                raise Ended("moved")
            self.sleep(0.3)
        if cancelled():
            raise Stopped()

    def _look_again(self) -> None:
        """The controls of now; what was typed and seen stays what a `read` compares with."""
        typed, seen = self.typed, self.seen
        self._look(with_image=False)
        self.typed, self.seen = typed, seen

    def _look_before(self, keys: str) -> None:
        """A key that presses a button acts on the window of now: a dialog may have come since the last look, by the gesture before it or by itself."""
        if (self._stale or self.clock() - self._looked_at > 1) and presses(keys, dialog=True):
            self._look_again()

    def _pressed_by(self, text: str, cancelled: Callable[[], bool]) -> Optional[dict[str, Any]]:
        """A space or a line break typed with no field known presses the button of the dialog in front."""
        if not (keys := typed_keys(text)) or self._field:
            return None
        self._look_before(keys)
        said = self._opens_link(keys, "")
        if not (needs := yes_for([], waits=False, keys=keys, window=self._window(), title=self.screen.title, app=self.screen.app) or ("send" if said[0] else "")):
            return None
        self._asked = "yes"
        return self._agree({"action": "key", "keys": keys}, needs, keys, "", cancelled, said)

    def _opens_link(self, keys: str, field: str) -> tuple[str, str, str]:
        """These keys may take the choice of this window that opens a link to everyone: the words of the question then (_leaving)."""
        link = "" if self._aside(field) or writes_to(field) or not presses(keys) else opens_to_all(self._window())
        return (_say("ask_return" if ends_line(keys) else "ask_click", name=_short(link)), link, "") if link else ("", "", "")

    def _tabbed_away(self, text: str, tabbed: bool, where: str) -> bool:
        """Tab may have gone to a button, that a blank or a line break presses: right after it, or anywhere once a message waits."""
        if where in ("terminal", "editor") or is_document(*self._front()):
            return False
        waits = self._line().strip() if where == "agent" else self._waits() and (self._chat() or writes_to(self.wrote[3]))
        return re.search(r"\t[ \r\n]", "\t" * tabbed + text) is not None or bool(tabbed and waits and re.search(r"\s", text))

    def _same(self, before: Screen, under: list[Control], cu: dict[str, Any]) -> bool:
        """What the user said yes to is still there: `cu` gets its number of now."""
        now = self.screen
        if now.hidden or now.app != before.app:
            return False
        if self._going:
            return self._same_talk(before, under, cu)
        if cu.get("element") is not None:
            control = under[0]
            named = [_namesakes(before, control), _namesakes(now, control)]
            if control.label and len(named[0]) != len(named[1]):   # a notice has buttons with no name
                return False
            if control.box:
                reach = max(8.0, control.box[3] / 2)
                here = [c for c in named[1] if c.box and all(abs(a - b) <= reach for a, b in zip(_centre(c), _centre(control)))]
                if len(here) != 1 or _beside(before, control) != _beside(now, here[0]):
                    return False
            elif len(here := named[1]) != 1:   # no place known: only one of that name can be told
                return False
            cu["element"] = here[0].index
        elif (under or self._asked == "yes") and [c.label for c in self._under(cu)] != [c.label for c in under]:
            return False
        if self._asked != "yes":   # Hermes's own question, on an ordinary step: the same app is enough, or the same window after a countdown
            return not self._asked or cu.get("element") is not None or _still(before.title) == _still(now.title)
        alone = [c for c in under if max(len(_namesakes(before, c)), len(_namesakes(now, c))) < 2]
        if (at := cu.get("coordinate") or next((_centre(c) for c in under if c not in alone), None)) and _shifted(before, now, at[1]):
            return False
        # Keys, a click on nothing known, « Supprimer la photo »: they act on what the window shows. An access too, whatever its button says.
        return not self._access and any(identifies(c.label) for c in alone) or _same_window(before, now, "" if self._access else self._about)

    def _same_talk(self, before: Screen, under: list[Control], cu: dict[str, Any]) -> bool:
        """A message goes to that person, in that conversation: the same title, the same boxes, the same button, and their name still where it
        was, at the top. What is written there meanwhile changes nothing. With no name to go by, nothing that was there has gone."""
        now, person = self.screen, self._to
        boxes = lambda screen: Counter(c.label for c in screen.controls.values() if kind(c.role) == "champ")  # noqa: E731
        if _talk(before.title) != _talk(now.title) or boxes(before) != boxes(now):
            return False
        near = lambda a, b: a.box is None or b.box is None or all(abs(p - q) <= max(8.0, a.box[3] / 2) for p, q in zip(_centre(a), _centre(b)))  # noqa: E731
        if cu.get("element") is not None:
            here = [c for c in _namesakes(now, under[0]) if near(under[0], c)]
            if len(here) != 1:
                return False
            cu["element"] = here[0].index
        elif [c.label for c in self._under(cu)] != [c.label for c in under]:
            return False
        named = lambda screen: [c for c in screen.controls.values() if c.label and _role(c) != "ligne" and _named(c.label, person)[0]]  # noqa: E731
        if (heads := named(before)):
            # Above the box, not in the list of conversations beside it.
            box = next((c.box for c in before.controls.values() if c.box and kind(c.role) == "champ" and c.label == self.wrote[3]), None)
            over = [c for c in heads if box and c.box and c.box[0] < box[0] + box[2] and box[0] < c.box[0] + c.box[2]]
            head = min(over or heads, key=lambda c: _centre(c)[1])
            return any(near(head, c) and (_ALSO_RE.search(head.label) or not _ALSO_RE.search(c.label)) for c in named(now))
        there = lambda screen: Counter(_talk(c.label) for c in screen.controls.values() if _talk(c.label) and _role(c) != "ligne")  # noqa: E731
        return not there(before) - there(now)

    def _question_of_send(self, said: str, cu: dict[str, Any], under: list[Control], what: str, called: str) -> tuple[str, str]:
        """What leaves and to whom, and the name of the button that does it when it does not say that it sends; or only the button, or the key."""
        real = under[0].label if under else ""
        if said and self.quotes:
            return said, "" if sends_out([("bouton", real)]) else _short(real)
        return _say("ask_send_keys", name=str(cu["keys"])) if cu.get("keys") else _say("ask_click", name=_short(real or called) or "?"), ""

    def _question(self, needs: str, cu: dict[str, Any], under: list[Control], what: str, called: str) -> tuple[str, str]:
        """The question, short and naming the thing, and the control's own name when the question does not hold it."""
        keys = str(cu.get("keys") or "")
        if needs == "allow":
            return self._question_of_access(keys, under, called)
        words = DELETE_WORDS if needs == "delete" else PAY_WORDS
        target = next((c for c in under if yes_for([(_role(c), c.label)], waits=True) == needs), under[0] if under else None)
        real = target.label if target is not None else ""
        name = _short("return" if keys == "return" else what if keys else real or called)
        texts = [self.screen.title, *self.screen.labels().values()]
        about = _short(self._about) if may_say(self._about, needs, texts) else ""
        if not keys and name and names_a_thing(name) and says_enough(name, about):   # the control's own words before the model's
            row = needs == "delete" and target is not None and _role(target) not in ("bouton", "lien", "menu")
            return _say("ask_delete" if row and not any(fold(w) in fold(name).split() for w in words) else "ask_click", name=name), ""
        if cu.get("action") == "set_value":   # a text typed as part of it
            return (_say("ask_delete", name=about or _short(what)), "") if needs == "delete" else \
                (_say("ask_pay", name=about) if about else _say("ask_pay_any"), _short(what))
        asked, words = dialog_asks(self._window(), self.screen.title, self.screen.app)
        dialog = _short(words) if asked == needs else ""
        if about:
            return _say(f"ask_{needs}", name=about), dialog or name
        if needs == "pay":
            return _say("ask_pay_any"), dialog or name
        return (_say("ask_keys"), dialog or name) if keys else (_say("ask_click", name=name or "?"), dialog)

    def _question_of_access(self, keys: str, under: list[Control], called: str) -> tuple[str, str]:
        """Who asks, and for what: in the window's own words, never the model's; its title when it has none."""
        title, real = _short(self.screen.title), under[0].label if under else ""
        name = _short("return" if keys == "return" else keys or real or called)
        if any(_role(c) == "case" for c in under):   # nothing tells here whether it is on: turned off, it gives nothing
            return _say("ask_click", name=name or "?"), title
        said = " ".join(UNSEEN.sub("", access_asked(self._window(), self.screen.title, self.screen.app, (_role(under[0]), real) if under else None)).split())
        if said.endswith("?"):
            return _say("ask_allow_in", name=_short(re.sub(r"«\s*|\s*»", '"', said.strip("¿? ")), SHOWN_SENTENCE)), name
        if said:
            return _say("ask_allow", name=_cut(said if said[-1] in ".!…" else said + ".", SHOWN_SENTENCE)), name
        return (_say("ask_allow_in", name=title), name) if title else (_say("ask_click", name=name or "?"), "")

    def _not_there(self, cancelled: Callable[[], bool], asked: bool = False, key: str = "Return") -> Optional[dict[str, Any]]:
        """On a page with a button that pays an amount, Return could be that button: only when they ask for it, and say yes."""
        if self._asked == "yes" or not (button := pays_here(self._window(), self.screen.title, self.screen.app)):
            return None
        if asked:
            self._agree_here(_say("ask_return", name=_short(button)), cancelled, "pay")
            return None
        return {"ok": False, "error": f"{key} was not pressed: on this page it could be “{_short(button)}”, which pays. Nothing was sent; what was typed is there. "
                                      "Look at the page and click the button you mean."}

    def _bin_at(self, start: list[int], end: list[int]) -> str:
        """The name of the bin that something dragged from `start` is let go on, "" for anywhere else and inside the bin's own window."""
        there = [c for c in self.screen.controls_at(end) if is_bin(c.label)]
        return there[0].label if there and not any(is_bin(c.label) for c in self.screen.controls_at(start)) else ""

    def _throw_away(self, start: list[int], end: list[int], cancelled: Callable[[], bool]) -> None:
        """Something dropped on the bin is deleted: asked first, then the same thing on the same bin."""
        self._look_again()   # the plan's own steps may have moved things since the brain looked
        if not (into := self._bin_at(start, end)):
            raise Ended("moved")
        cu = {"coordinate": start}
        before, under, self._asked = self.screen, self._under(cu), "yes"
        self._about = what = next((c.label for c in under if c.label), "")   # what they say yes to, whatever the model calls it
        self._ask(_say("ask_delete", name=_short(what)) if what else _say("ask_keys"), _short(into), cancelled, "delete")
        self._find_again(before, under, cu, cancelled)
        # It is taken from a bare point: nothing of that name has moved, and nothing at all when it has none.
        was, now = ([c.box for c in screen.controls.values() if c.label == what or not what] for screen in (before, self.screen))
        if self._bin_at(start, end) != into or now != was:
            raise Ended("moved")

    def _agree_here(self, question: str, cancelled: Callable[[], bool], kind: str = "", long: bool = False, control: str = "") -> None:
        """A yes to what goes into the window in front."""
        self._ask(question, control, cancelled, kind, long)
        self._find_again(self.screen, [], {}, cancelled)
        self._asked = "yes"

    def _secret(self, args: dict[str, Any], aimed: bool) -> bool:
        """What is typed now goes in a password's field; or it may, the keyboard being nobody knows where on a page that has one."""
        if aimed:
            return _hides(self._target(args, wait=False)[0], str(args.get("label") or ""))
        return _hides(None, self._field) if self._field else any(_hides(c) for c in self.screen.controls.values())

    def _runs(self, control: Optional[Control] = None) -> str:
        """What a line that ends does in the app that has the keyboard: "terminal", it runs; "editor", it may; "agent", it is an order; else ""."""
        app, title = self.screen.app, self.screen.title
        if control is not None and kind(control.role) == "champ" and len(control.label) <= SHOWN_NAME and _SEARCH_FIELD_RE.search(fold(control.label)):
            return ""
        if is_terminal(app):   # whatever its title says: a program writes it
            return "terminal"
        if _AGENT_APP_RE.search(app):
            return "agent"
        return "editor" if is_editor(app) and not on_web(app, title) and not self.policy.in_chat(app, title) else ""

    def _line(self) -> str:
        return "".join(text for text, _ in self._lines.get(self.screen.app, []))

    def _order(self, order: str, cancelled: Callable[[], bool]) -> None:
        """What is handed to the user's agent, whole: it never starts without a yes, whoever thought of it."""
        self._ask(_say("ask_agent"), " ".join(UNSEEN.sub("", order).split()), cancelled, long=True)
        self._asked = "yes"

    def _hand_over(self, cancelled: Callable[[], bool]) -> None:
        """What is in the box of the agent's own window, whoever typed it."""
        line = self._line()
        if not line.strip() or line != self._agreed:
            self._order(line, cancelled)
            self._agreed = line
            self._find_again(self.screen, [], {}, cancelled)

    def _command(self, where: str, cancelled: Callable[[], bool], *, pasted: Optional[str] = None, goes: str = "") -> None:
        """Before the line under way runs, or something is pasted on it: nothing when the user said it; a few seconds when
        the model wrote it; their yes when it is dangerous, was read on the screen, or is a paste they did not ask for.
        `goes`: it is said to send or publish, and waits for that yes."""
        line, whose = self._line(), {who for text, who in self._lines.get(self.screen.app, []) if text or who}
        if line == self._agreed or not line.strip() and pasted is None:
            return
        if where == "agent":
            if pasted is None:
                self._hand_over(cancelled)
            return
        read, dangers = "screen" in whose and line.strip() not in self._ran, risky(line)
        runs = pasted is None or re.search(r"[\r\n]", pasted) is not None
        lost = "unread" in whose and runs   # the line is not known any more
        if self.approvals == "off":
            if read or "paste" in whose:
                raise Ended("unsaid_command" if read else "unsaid_paste")
            return
        if lost and pasted is None:
            self._agree_here(_say("ask_run_any"), cancelled, control=_start(line, dangers))
        elif dangers or read or lost or where == "terminal" and (goes or "goes" in whose) or whose & {"paste", "danger"} or ("shown" in whose or where == "terminal" and runs and whose != {"user"}) and self._alone():
            if pasted is None and "paste" in whose:
                self._agree_here(_say("ask_run_any"), cancelled, control=_start(line, dangers))   # it holds what was copied, that the voice does not read
            elif pasted is None:
                name = _start(line, dangers)
                self._agree_here(_say("ask_run" if where == "terminal" else "ask_type", name=name), cancelled, long=len(name) > 2 * SHOWN_COMMAND)
            else:
                count = len(pasted.strip().splitlines())
                self._agree_here(_say("ask_paste", place=_say("in_terminal") if where == "terminal" else ""), cancelled,
                                 control=_start(pasted, risky(pasted)) + (_say("lines", n=str(count)) if count > 1 else ""))
        elif pasted is not None and (where != "terminal" or whose == {"user"} or not runs):
            return   # judged with the rest of the line, when it runs
        elif goes:
            return
        elif where == "terminal" and whose != {"user"}:
            if _ANSWER_RE.fullmatch(fold(line)) and dialog_asks(self._window(), self.screen.title, self.screen.app)[0]:
                return   # the program asks its own question: the user answers that one
            self._count(_say("run", name=_start(line, [])), COUNTDOWN, cancelled)
            self._asked = "count"
        elif "shown" in whose:
            self._count(_short(line), COUNTDOWN, cancelled)
            self._asked = "count"
        if pasted is not None and self._asked and (_clipboard() or "") != pasted:   # copied since
            raise Ended("moved")
        self._agreed = line

    def _write(self, text: str, whose: str, where: str, cancelled: Callable[[], bool], *, ends: bool = False, paste: bool = False,
               intent: str = "none", goes: str = "") -> None:
        """What is about to be put on the line; judged first when that runs it, and taken back when it is not agreed to."""
        parts = self._lines.setdefault(self.screen.app, [])
        kept = list(parts)
        parts.append((text, whose))
        if intent != "none":
            parts.append(("", "danger" if intent in ("pay", "delete") else "goes" if goes else "shown"))
        try:
            if ends or paste:
                self._command(where, cancelled, pasted=text if paste else None, goes=goes)
        except BaseException:
            parts[:] = kept
            raise

    def _ended(self, text: str = "", ran: bool = True) -> None:
        """The line ran, or was dropped; what was typed after its end begins the next one."""
        parts = self._lines.pop(self.screen.app, [])
        self._agreed = None
        if ran:
            self._ran.add("".join(part for part, _ in parts).strip())
        if text:
            self._lines[self.screen.app] = [(text, next((who for part, who in reversed(parts) if part), ""))]

    def _unknown(self, sign: str = "") -> None:
        """The line is not what is shown of it any more: a yes is needed to run it."""
        self._lines.setdefault(self.screen.app, []).extend([(f"\n({sign})\n" if sign else "", ""), ("", "unread")])   # on a line of its own: what follows may be a command

    def _elsewhere(self, *, new: bool = False, closed: bool = False) -> None:
        """Another tab or window of the terminal has the keyboard: what waits in this one waits still, and may be what is in front next."""
        app = self.screen.app
        away, parts, self._agreed = self._away.setdefault(app, []), self._lines.pop(app, []), None
        parts = parts[len(away):] if parts[:len(away)] == away else parts
        if not closed and "".join(text for text, _ in parts).strip():
            away.extend(part for part in parts if part[1] != "unread")
        if away and not new:
            self._lines[app] = [*away, ("", "unread")]

    def _after_escape(self) -> bool:
        """In a terminal, a letter typed after Escape is that letter with Alt."""
        return next((text for text, _ in reversed(self._lines.get(self.screen.app, [])) if text), "").endswith("(⎋)\n")

    def _runs_line(self, key: str) -> bool:
        """This key may run the line of a terminal, though it is no Return."""
        return may_run(key) or len(key) == 1 and self._after_escape() and may_run(f"alt+{key}")

    def _pressed(self, keys: str, where: str, cancelled: Callable[[], bool]) -> None:
        """A key on the line under way that is neither a Return nor a paste: what is shown of it stays what was pressed."""
        combo, app = canon_keys(keys), self.screen.app
        parts = self._lines.get(app, [])
        if len(keys) == 1 or combo == "space":
            if where == "terminal" and self._after_escape() and combo not in (":", "/", "space"):
                self._unknown()
            self._write(" " if combo == "space" else keys, "", where, cancelled)
            return
        if re.fullmatch(r"ctrl\+shift\+[abefhkr]", combo):   # the same as without Shift
            combo = combo.replace("shift+", "")
        unread = ("", "unread") in parts
        if combo == "backspace" and parts and not unread and not parts[-1][0].endswith(")\n"):
            while parts and not parts[-1][0]:
                parts.pop()
            if parts:
                parts[-1] = (parts[-1][0][:-1], parts[-1][1])
            return
        if where == "agent":   # a text like another
            if combo == "shift+return":
                self._write("\n", "", where, cancelled)
            return
        if where == "editor":
            if re.search(r"\b(?:ctrl|alt|cmd|win)\b|^(?:escape|up|down|page\w*|f\d+)$", combo):   # the cursor, or what is in front, is elsewhere
                self._ended(ran=False)
            return
        if combo in _NEW_TAB or combo in _CLOSES_TAB or _TAB_RE.search(combo):
            self._elsewhere(new=combo in _NEW_TAB, closed=combo in _CLOSES_TAB)
            return
        if "shift" in combo and not re.fullmatch(r"shift\+.", combo) or re.fullmatch(r"cmd\+.", combo) or combo == "ctrl+l":   # ⌘C is for the terminal itself
            return
        text, sign = "".join(part for part, _ in parts), "".join(_SHOWN_KEYS.get(key, key.upper() if len(key) == 1 else key) for key in combo.split("+"))
        if combo == "ctrl+c" or combo == "escape" and self.platform == "win32" and _NATIVE_SHELL_RE.search(f"{app} {self.screen.title}"):
            self._ended(ran=False)
        elif combo == "ctrl+u" and self.platform != "win32" and not unread and "\n(" not in text:
            if text.strip():
                self._cut[app] = parts
            self._ended(ran=False)
        elif combo == "ctrl+y" and not unread and self._cut.get(app):
            self._lines[app] = [*parts, *self._cut[app]]
        elif unread:
            return
        elif re.sub(r"\n\([↑↓⌃PN]+\)\n", "", text).strip():   # the cursor may be anywhere on it now, or another command in its place
            self._cut.pop(app, None)
            if combo in ("tab", "escape") or re.fullmatch(r"shift\+.|f\d+", combo):
                self._write(f"\n({sign})\n", "", where, cancelled)
            else:
                self._unknown(sign)
        elif combo in ("ctrl+r", "ctrl+s", "ctrl+y", "alt+.", "alt+_") or text.strip() and _STILL_RE.search(combo):
            self._unknown(sign)
        elif not _STILL_RE.search(combo):
            self._write(f"\n({sign})\n", "", where, cancelled)

    def _paste_there(self, args: dict[str, Any], cancelled: Callable[[], bool], field: str = "", selection: bool = False) -> None:
        """A paste, by its keys, its menu, or a right click."""
        self._own_clipboard(cancelled)
        where, asked = self._runs(), _mark(args).get("asked")
        if where == "terminal" and selection:   # nobody can read it from here
            if self.approvals != "off":
                self._agree_here(_say("ask_paste_selected"), cancelled)
            elif not asked:
                raise Ended("unsaid_paste")
            self._unknown("…")
            return
        text = _clipboard() or ""
        if not where:
            if not asked and (mails := mails_in(text)):
                self._add_person(text, ", ".join(mails)[:200], cancelled, field)
            if text:
                self._note(MASK if _hides(None, field) else text, self._box, field)
            return
        if where == "terminal":   # in one that Talaria opened itself, the paste they spoke of may have been for elsewhere
            self._write(text, "paste" if not asked else "" if self.target else "user", where, cancelled, paste=True)
            return
        # Elsewhere a line break may run it: one line, or any number where nothing says it is a file that is written.
        broken = re.split(r"[\r\n]", text)
        self._write(text, "", where, cancelled, paste=len(broken) > 1 and (not is_code_editor(self.screen.app) or not "".join(broken[1:]).strip()))
        if len(broken) > 1 and where == "editor":
            self._ended(broken[-1], ran=False)   # what follows is another line

    def _add_person(self, text: str, stranger: str, cancelled: Callable[[], bool], field: str) -> None:
        """A stranger's address, before it goes in the field of those who receive; or in one nobody can tell from it."""
        if self.approvals == "off" or self._asked or _MESSAGE_BOX_RE.search(fold(field)):
            return
        if receives(field) or not field and only_addresses(text) and any(role == "champ" and receives(label) for role, label in self._window()):
            self._count(_say("add_person", name=stranger), COUNTDOWN, cancelled)
            self._asked = "count"

    def _open_site(self, mark: dict[str, Any], cancelled: Callable[[], bool]) -> None:
        """The address of a site they did not name, unless it is the one in front."""
        show, site = mark.get("show"), str(mark.get("site") or "")
        if not show or self.approvals == "off" or self._asked or site and site_in_front(site, str(show).split("/")[0], self.screen.app, self.screen.title):
            return
        if mark.get("carries") and self._alone():   # it leaves with something that was read, and nobody is there to see it
            self._agree_here(_say("ask_site", name=str(show)), cancelled)
        else:
            self._count(_say("open_site", name=str(show)), COUNTDOWN, cancelled)
            self._asked = "count"

    def _forget(self) -> None:
        """Nothing that Talaria typed waits to be sent any more."""
        self.wrote, self._before, self._wrote_in = ("", "", "", ""), ("", "", "", ""), None
        self._to_send, self._tabbed = ("", ""), False

    def _whole(self, words: str, box: Optional[Control], field: str, replaces: bool = False) -> str:
        """What a box holds once these words are typed in it: they come after those that wait there."""
        was, old = self._wrote_in, self.wrote if self._waits() else self._before
        same = old[:2] == self._window_now() and (field == old[3] or not field) and (
            box is None or was is None or box.box is None or was.box is None or abs(box.box[0] - was.box[0]) <= 8 and abs(box.box[1] - was.box[1]) <= max(8.0, was.box[3]))
        return old[2] + words if same and not replaces else words

    def _note(self, words: str, box: Optional[Control], field: str, replaces: bool = False) -> None:
        """Words put in a field: what a send sends, but not who gets it, a subject or a search. A message is not forgotten for the name typed after it."""
        if self._aside(field) or SUBJECT & set(fold(field).split()[:3]) or \
                self._unsent() and writes_to(self.wrote[3]) and field != self.wrote[3] and not writes_to(field) and (box is not None or self._tabbed):
            return
        self.wrote, self._wrote_in = (*self._window_now(), self._whole(words, box, field, replaces), field), box
        self._before = ("", "", "", "")

    def _gives_order(self, control: Optional[Control], called: str) -> bool:
        """In the agent's own window, this button hands over what is in its box: any may, beside an order that Talaria typed; beside theirs, the one
        that says it, or says nothing."""
        name = control.label if control is not None and control.label else called
        if control is not None and kind(control.role) not in ("bouton", "image", "contrôle") or not hands_over(name):
            return False
        return bool(self._line().strip() or sends_out([("bouton", name)]) or control is not None and nameless(control.label))

    def _mail(self) -> bool:
        return bool(MAIL & set(fold(self.screen.app).split()) or WEBMAIL & set(fold(self.screen.title).split()))

    def _chat(self) -> bool:
        return self.policy.in_chat(*self._front())

    def _waits(self) -> bool:
        """What Talaria typed is in this window, and has not left."""
        return bool(self.wrote[2]) and self.wrote[:2] == self._window_now()

    def _unsent(self) -> bool:
        """And it is a message: they said so, or its place does."""
        field = self.wrote[3]
        return self._waits() and (self._to_send == self._window_now() or self._mail() or self._chat() or writes_to(field) or is_screen(self.screen.app)
                                  or not field and on_web(*self._front()) and not is_document(*self._front()))

    def _waiting(self) -> str:
        """What a button beside it may send (sends_out)."""
        message = self._waits() and writes_to(self.wrote[3])
        return "message" if message and not self._mail() and not self._chat() else "text" if self._waits() and (message or not is_document(*self._front())) else ""

    def _box_there(self) -> bool:
        """A message can be written here: theirs may be."""
        fields = [c.label for c in self.screen.controls.values() if kind(c.role) == "champ"]
        return self._chat() and any(not self._aside(field) for field in fields) or self._mail() and any(receives(field) for field in fields)

    @staticmethod
    def _aside(field: str) -> bool:
        """A field that Return sends nothing from: a search, an address, a title, who gets it."""
        said = fold(field)
        looks = _SEARCH_FIELD_RE.search(said) or _ADDRESS_BAR_RE.search(said) or _looks_for(field) and "#" not in field and said.split()[0] not in BOX
        return bool(said) and not writes_to(field) and (bool(looks) or no_message(field))

    def _front(self) -> tuple[str, str]:
        return self.screen.app, self.screen.title

    def _sends(self, keys: str) -> bool:
        """These keys send what was typed, in the app in front."""
        combo, chat, mail = canon_keys(keys), self._chat(), self._mail()
        ends = ends_line(keys) and combo != "shift+return"
        if self._tabbed and (ends or combo == "space") and (self._unsent() or on_web(*self._front()) and self._waits() and not is_document(*self._front())):
            return True
        if ends and (chat or mail and re.search(r"\b(?:ctrl|cmd)\+", combo)):
            return True
        if ends and "ctrl+" not in combo and "cmd+" not in combo:
            return not mail and (self._to_send == self._window_now() or self._waits() and (
                is_screen(self.screen.app) or writes_to(self.wrote[3]) and not is_document(*self._front())))
        return combo in SEND_KEYS and (chat or mail or self._unsent() or self._waits() and not (is_document(*self._front()) or is_terminal(self.screen.app) or is_code_editor(self.screen.app)))

    def _goes(self, cu: dict[str, Any], intent: str, called: str, blind: bool = False) -> str:
        """"send" or "publish" when this click does it: the model says so, or its name does. `blind`: or a text waits to be sent, and the
        button answers with it, or has no name on the screen, whatever the model calls it."""
        if intent != "none" or cu.get("action") == "right_click":
            return "" if intent in ("none", "pay", "delete") else "publish" if intent == "publish" else "send"
        under = self._under(cu)
        unnamed = not under or _role(under[0]) in ("bouton", "lien", "menu", "image", "contrôle") and not any(
            not nameless(c.label) and (cu.get("element") is not None or _role(c) != "contrôle") for c in under)
        theirs = bool(under) and _role(under[0]) == "bouton" and not other_icon(called) and self._box_there()   # a message they wrote themselves
        return sends_out(self._names(cu, called), self._waiting() if blind else "") or ("send" if blind and unnamed and (self._unsent() or theirs) else "")

    def _window_now(self) -> tuple[str, str]:
        """The app and the window in front, told apart from the other conversations of the same app. A mail's title follows its subject."""
        return self.screen.app, "mail" if self._mail() else _talk(self.screen.title)

    def _leaving(self, args: dict[str, Any], goes: str, what: str, text: Optional[str] = None) -> tuple[str, str, str]:
        """The question before a send or a publication: what leaves and to whom. The words that wait here (`text`: or these, once typed); the
        person the model names, only when the place they go to says so, and nobody else: the same name in a list beside it proves
        nothing, and a box that names somebody else is right. Then what a yes may repeat: not those words, « Oui, mardi » corrects them. Then that person."""
        if not goes or amounts(what):   # a sum stays in sight
            return "", "", ""
        self.sending = text is None or bool(args.get("submit"))
        app, title = re.sub(r"(?i)\.exe$", "", self.screen.app), self.screen.title
        title = "" if fold(title) == fold(app) else re.sub(rf"(?i)\s*[-–—|]\s*[\w ]*{re.escape(app)}$", "", title) if app else title
        aimed = self._target(args, wait=False)[0] if text else None
        text, field = (text, aimed.label if aimed else "") if text else self.wrote[2:] if self._unsent() or self._waiting() and sends_out([("bouton", what)]) else ("", "")
        person, heads = _shown(args.get("to") or ""), [c.label for c in self.screen.controls.values()
                                                       if kind(c.role) == "champ" and fold(c.label).split(" ")[0] in ADDRESSED | COPIED]
        if not heads and _somebody_else(field, person, title):
            if fold(field).split()[0] in BOX:   # not cut before the name
                title = field if len(field) <= 24 else " ".join(dropwhile(lambda word: fold(word) in BOX | ADDRESSED, field.split()))
            person = ""
        # Which box has the keyboard is not known unless it was typed in: it may be this one. A mail's title is its subject.
        elif not heads and not field and not self._mail() and any(kind(c.role) == "champ" and _somebody_else(c.label, person, title) for c in self.screen.controls.values()):
            title = person = ""
        # A mail: its fields say who gets it, all of them; its title is its subject.
        sure = [] if not fold(person) or any(_named(head, person)[1] for head in heads) else \
            [place for place in heads or [title, field] if _named(place, person) == (True, False)]
        to = short(person, SHOWN_NAME) if sure else ""
        text = text or (title if self._mail() else "")
        where = "" if text == title else short(_shown(title or field), 24 if text else SHOWN_NAME)   # short: the message must fit after it
        said = tr("« {} »", "“{}”", "«{}»", "„{}“")
        verb = tr("Je publie", "publish this", "Publico esto", "das veröffentlichen") if goes == "publish" else tr("J'envoie", "send this", "Envío esto", "das senden")
        who = tr(" à ", " to ", " a ", " an ") + to if to else tr(" dans ", " in ", " en ", " in ") + said.format(where) if where else ""
        if not text and not to and not self._mail() and not self._chat() or not text and not who:   # the button says more than the page's title
            return "", "", ""
        words = tr("{0}{1}", "Shall I {0}{1}", "¿{0}{1}", "Soll ich {2}{1} {3}").format(verb, who, *verb.split(" ", 1))
        return words + (tr(" : ", ": ", ": ", ": ") + said.format(short(_shown(text), 60)) if text else "") + tr(" ?", "?", "?", "?"), f"{what} {verb}".strip(), to

    def step(self, name: str, args: dict[str, Any], cancelled: Callable[[], bool]) -> dict[str, Any]:
        self._ax_fresh_target, self._quick_before = None, None
        self._asked, self._access, self._about, self.sending = "", False, str(args.get("about") or ""), False
        self._to, self._going = _shown(args.get("to") or ""), False
        selected, self._all = self._all, False
        if name not in ("open_app", "open_url") and (left := self._page_at - self.clock()) > 0:
            self.sleep(left)   # the window of a page is there before the page, with buttons of the browser's own
            if cancelled():
                raise Stopped()
        waited, self.waited = self.waited, False
        if waited and name not in ("open_app", "open_url"):   # those bring their own window
            self._look(with_image=False)
            if not self.screen.app or self._front() != (self.shown.app, self.shown.title):
                return {"ok": False, "cancelled": True, "error": "Not run: another window took over the front while the network was gone. Go on from the new screen."}
        if name in ("click", "type_text", "press_keys", "scroll", "drag"):
            if self.screen.hidden:  # it may have gone since: an address opened, another app in front
                self._look(with_image=False)
            if (refused := self._guard({"action": "scroll"}, "none", "", cancelled)):
                return refused
            if self.platform == "win32" and self.elevated(self.screen.app, self.screen.title):
                return {"ok": False, "refused": True, "error": _ADMIN_WINDOW}
        intent = str(args.get("intent") or "").strip().lower() or "none"   # any word but "none" is a reason to wait
        if name == "click":
            control, point = self._target(args)
            if control is None and point is None:
                return {"ok": False, "error": f"“{args.get('label') or args.get('element')}” is not on the screen."}
            button, where, sends = str(args.get("button") or "left"), self._runs(), False
            if where == "agent" and button == "left" and self._gives_order(control, str(args.get("label") or "")):
                self._hand_over(cancelled)
                (control, point), sends = self._target(args), True
            action = "double_click" if int(args.get("clicks") or 1) == 2 else "right_click" if button == "right" else "click"
            cu = {"action": action, **({"element": control.index} if control else {"coordinate": point})}
            if (held := _held(args.get("modifiers"))):
                cu["modifiers"] = held
            called = str(args.get("label") or "")
            what = (control.label if control else "") or called
            goes, rails = self._goes(cu, intent, called, blind=where != "agent"), self.policy.for_field() if control is not None and kind(control.role) == "champ" else None
            if (refused := self._guard(cu, intent, what, cancelled, called, rails, goes, self._leaving(args, goes, what))):
                return refused
            control = self.screen.controls.get(cu["element"]) if control else None   # looked at again after a yes
            on, role = fold(control.label if control else called), kind(control.role) if control else ""
            if _PASTE_RE.search(on) or action == "right_click" and where == "terminal" and self.platform == "win32":
                self._paste_there(args, cancelled, self._field, _SELECTION_RE.search(on) is not None)
            elif where == "editor" or sends:
                self._ended(ran=False)
            elif where == "terminal" and (role == "onglet" or role in ("", "menu", "bouton") and _TABS_RE.search(on)):
                self._elsewhere()
            self._glide(control, args, cancelled=cancelled)
            if cancelled():  # stopped while the cursor was on its way: the click does not leave
                raise Stopped()
            quick_sig = None if self._stale else self._ax_signature(self.screen)
            out = self.call(cu)
            self._quick_before = (quick_sig, self.clock())
            self._writing = control is not None and kind(control.role) == "champ"
            self._field = control.label if self._writing else called if control is None else ""   # after a button, the cursor may be anywhere
            self._box, self._tabbed = control if self._writing else None, False
            self.show({"type": "overlay", "name": "cursor_click", "args": {}})
            return {"ok": _ok(out), "clicked": self.screen.sent(control) if control else args.get("label") or point, **_err(out)}
        if name == "type_text":
            text = str(args.get("text") or "")
            cu = {"action": "type", "text": text}
            submit, control, mark, where = bool(args.get("submit")), None, _mark(args), self._runs()
            aimed = args.get("element") is not None or args.get("label") or args.get("x") is not None
            shown = MASK if text and self._secret(args, bool(aimed)) else text
            # Judged as text put in at once: its line breaks are never typed as Returns in a chat (below).
            value = {"action": "set_value", "value": text}
            if (refused := self._refused(value) or self._in_pieces(text)):
                return refused
            told = None
            if not aimed and not where and (refused := self._pressed_by(text, cancelled)):
                return refused
            if text and not text.strip() and not aimed and not self._field and (told := self._not_there(cancelled, key="Space")):
                return told   # typed on a button, it presses it
            if self._asked != "yes" and self._tabbed_away(text + "\n" * submit, self._tabbed and not aimed, where):
                return {"ok": False, "error": "Nothing was typed: after Tab the keyboard may be on a button, that a blank or a line break presses. "
                                              "Give the field by its number, or press that button by itself."}
            called, tabbed, self._tabbed = str(args.get("label") or ""), self._tabbed, False
            aims, point = self._target(args) if aimed else (self._box, None)
            if aimed and aims is None and point is None:   # never typed (nor sent) into whatever has the keyboard
                return {"ok": False, "error": f"“{called or args.get('element')}” is not on the screen: nothing was typed."}
            if aimed and aims is not None and kind(aims.role) in ("bouton", "lien", "menu") and self._goes({"action": "click", "element": aims.index}, "none", called):
                return {"ok": False, "error": f"“{self._told(aims.label) or called}” is a button that sends, not a field: nothing was typed."}   # what waits there would leave
            into = aims.label if aims is not None else called or self._field
            aside = self._aside(into)
            if submit:   # a Return that will not be pressed is neither shown nor asked
                if not _looks_for(into):
                    told = self._not_there(cancelled, bool(mark.get("asked")))
                if told:
                    submit, intent = False, "none"
            # Sent, declared or not. It is typed first: the question comes at the Return that sends it, and a no leaves it there.
            goes = "" if where == "agent" or intent in ("pay", "delete") else intent if intent != "none" else \
                "send" if submit and text and is_screen(self.screen.app) else "" if where or not submit or aside else \
                "send" if self._sends("return") or writes_to(into) and not self._mail() and not is_document(*self._front()) else ""
            # Their last words are still in that box, unsent: the new ones would go behind them.
            replaces = selected and not aimed
            if text and not aside and not where and self._before[2] and not self._mail() and (goes or self._chat() or writes_to(into)) and \
                    self._whole("", aims, into).strip():
                if not self._before[2].endswith(UNSURE):
                    before, self._before = self._before[2], (*self._before[:2], self._before[2] + UNSURE, self._before[3])
                    return {"ok": False, "error": f"Nothing was typed: “{_short(before, SHOWN_COMMAND)}”, typed there before and not sent, may still be in that box. "
                                                  "Call again with the whole text: it will take the place of everything there."}
                replaces = True
            field = aims.label if aims is not None else ""
            tabbed = tabbed and not aimed   # in another field, nobody knows which
            whole = self._whole(shown, aims, field, replaces or tabbed) if text else ""
            said = self._leaving(args, goes, "", "" if aside else whole)
            if not where and not goes and (refused := self._guard(value, intent, shown[:40], cancelled)):   # what may run is judged below, once
                return refused
            if aimed:
                control, point = self._target(args)
                if control is None and point is None:
                    return {"ok": False, "error": f"“{called or args.get('element')}” is not on the screen: nothing was typed."}
                click = {"action": "click", **({"element": control.index} if control else {"coordinate": point})}
                # The click into the field is a click like any other.
                what = (submit and shown[:40]) or (control.label if control else "") or called
                rails = self.policy.for_field() if control is not None and kind(control.role) == "champ" else None
                sends = self._goes(click, "none", called)
                if (refused := self._guard(click, "none", what, cancelled, called, rails, sends, said if submit else self._leaving(args, sends, what))):
                    return refused
                control = self.screen.controls.get(click["element"]) if control else None
                self._glide(control, args, cancelled=cancelled)
                if cancelled():
                    raise Stopped()
                if not _ok(out := self.call(click)):
                    return {"ok": False, "error": "The click in the field failed: nothing was typed.", **_err(out)}
                self._field, self._box, self._writing = control.label if control else called, control, True
            if replaces and not selected and not _ok(out := self.call({"action": "key", "keys": keys_for("cmd+a", self.platform)})):
                return {"ok": False, "error": "What is in that box could not be selected: nothing was typed.", **_err(out)}
            if mark.get("to"):
                self._add_person(text, str(mark["to"]), cancelled, self._field)
            app, title = self.screen.app, self.screen.title
            if on_web(app, title) and (_ADDRESS_BAR_RE.search(fold(self._field)) or not self._field and not self._writing) or _LAUNCHER_RE.search(app):
                self._open_site(mark, cancelled)
            lines, where = "\n" in text or "\r" in text, self._runs(control)
            ran = submit or lines and where != "agent"   # there they are lines of one order
            if where == "terminal" and self._after_escape() and text:
                if self._runs_line(text[0]):
                    self._command(where, cancelled)
                    self._ended()
                elif text[0] not in ":/ ":
                    self._unknown()
            if where and (text or submit):
                whose = str(mark.get("from") or "") if text else ""
                if where == "editor" and _looks_for(self._field):   # looking for a file, whoever named it
                    whose = ""
                code = is_code_editor(app) and re.search(r"[\r\n]\s*\S", text) is not None   # several lines there: a file that is written
                if code:
                    self._ended(ran=False)
                self._write(re.split(r"[\r\n]", text)[-1] if code else text, whose, where, cancelled, ends=ran and (submit or not code), intent=intent, goes=goes)
            self._writing = True
            if text:
                self._tabbed = tabbed
                self._note(shown, self._box, field if not aimed or control is None else control.label, replaces or tabbed)
                self._tabbed = "\t" in text   # typed, it goes to the next control
            if goes or sends_out([("bouton", self._field)], "text"):   # for its Return, or the button beside it
                self._to_send = self._window_now()
            if (refused := self._refused(value)):   # protected while one of these was shown
                return refused
            self.typed.append(text)   # after any look the target needed: a look forgets what was typed before it
            # A line break typed is a Return, which sends in a chat: several lines go through the clipboard too.
            out = self._paste(text) if (args.get("paste") or lines) and not is_terminal(app) else None
            if out is None and lines and (goes or self.policy.in_chat(app, title)):   # typed, on one line, that nothing sends
                out = self.call({**cu, "text": re.sub(r"\s*[\r\n]\s*", " ", text).strip()})
            elif out is None and lines and pays_here(self._window(), title, app):   # shift+return presses a button there
                out = self.call({**cu, "text": re.sub(r"\s*[\r\n]\s*", " ", text).strip()})
            elif out is None and lines and (where == "agent" or on_web(app, title) and not _WEB_SHEET_RE.search(title) or not where and not self._mail() and not is_document(app, title)):
                out = self._type_lines(text)   # any site, any app may be a chat
            elif out is None:
                out = self.call(cu)
            if _ok(out):
                self._pieces = [*self._pieces, *pieces_of(text)][-PIECES:]
            if submit and _ok(out):
                if cancelled():  # stopped while it was typed: nothing is sent, nor asked
                    raise Stopped()
                enter = {"action": "key", "keys": "return"}
                self._stale = True   # by the click and the typing
                self._look_before("return")
                if not _looks_for(self._field) and (told := self._not_there(cancelled, bool(mark.get("asked")))):
                    return {**told, "typed": len(text)}
                runs = where and self._line().strip()
                if not where and not said[0] and (link := self._opens_link("return", self._field))[0]:
                    goes, said = goes or "publish", link
                if not (aside and intent == "none") and (refused := self._guard(
                        enter, "none" if runs else intent, shown[:40] or "return", cancelled, goes=goes, said=said)):
                    return refused
                out = self.call(enter)
                self._writing, self.sending = False, not aside
                if aside:   # looked for, or added: the next words go elsewhere
                    self._field, self._box = "", None
            if where and ran:
                self._ended("" if submit else re.split(r"[\r\n]", text)[-1])
            if told and _ok(out):
                return {**told, "typed": len(text)}
            return {"ok": _ok(out), "typed": len(text), **_err(out)}
        if name == "ask_agent":   # shown here, started by the brain
            order = str(args.get("task") or "")
            if (refused := self.policy.check_order(UNSEEN.sub("", order))):
                return refused
            self._order(order, cancelled)
            return {"ok": True}
        if name in ("press_keys", "open_app", "open_url"):
            field, self._field, box, self._box = self._field, "", self._box, None
            self._writing = self._writing and name == "press_keys"
        if name == "press_keys":
            asked = str(args.get("keys") or "")
            self._look_before(asked)
            if self.platform != "darwin" and _RUN_BOX_RE.search(asked):
                return {"ok": False, "refused": True, "error": _RUN_BOX}
            cu = {"action": "key", "keys": keys_for(asked, self.platform)}
            # Judged as asked (the brain speaks Mac shortcuts) and as sent (Ctrl on Windows and Linux).
            if (refused := self._refused({"action": "key", "keys": asked}) or self._refused(cu)):
                return refused
            where, ends, combo = self._runs(), ends_line(cu["keys"]), canon_keys(cu["keys"])
            pays = ends and not _looks_for(field) or combo in ("space", "shift+space") and not field   # on a button, a space presses it too
            if pays and (told := self._not_there(cancelled, ends and bool(_mark(args).get("asked")), "Return" if ends else "Space")):
                return told
            ran = ends and (where != "agent" or "shift" not in combo) or where == "terminal" and self._runs_line(combo)
            declared = intent if intent not in ("none", "pay", "delete") and where != "agent" else ""
            if where == "agent" and not self._aside(field) and (ran or self._tabbed and combo == "space"):
                self._hand_over(cancelled)
                intent = "none"
            elif where and ran and self._line().strip():   # a line that Talaria typed: judged on what it does, once
                if intent != "none" and not declared:
                    self._write("", "danger" if intent in ("pay", "delete") else "shown", where, cancelled)
                self._command(where, cancelled, goes=declared)
                intent = "none"
            self.sending = ends and combo != "shift+return" and not self._aside(field)
            goes = "" if where == "agent" or intent in ("pay", "delete") else declared or (
                "send" if self._sends(asked) and not (ends and self._aside(field)) and (not where or is_screen(self.screen.app) or self._to_send == self._window_now()) else "")
            said = self._leaving(args, goes, cu["keys"])
            if not where and not said[0] and (link := self._opens_link(asked, field))[0]:
                goes, said = goes or "publish", link
            if (refused := self._guard({"action": "key", "keys": asked}, intent, cu["keys"], cancelled, goes=goes, said=said)
                    or self._guard(cu, "none", cu["keys"], cancelled)):
                return refused
            self._tabbed = self._tabbed or combo in ("tab", "shift+tab")
            self._all = combo in ("ctrl+a", "cmd+a")
            if self._waits() and combo in ("backspace", "delete", "shift+return"):   # what waits there, as it is now
                words = "" if selected else self.wrote[2] + " " if combo == "shift+return" else self.wrote[2][:-1] if combo == "backspace" else self.wrote[2]
                self.wrote = (*self.wrote[:2], words, self.wrote[3])
            if ends or combo in ("f2", "escape"):
                self._writing = combo == "f2"   # renames a file
            if combo in _PASTE_KEYS:
                self._box = box
                self._paste_there(args, cancelled, field)
            elif _CLIP_KEYS_RE.search(cu["keys"]):
                self._own_clipboard(cancelled)
            if where and not ends and combo not in _PASTE_KEYS and not ran:
                self._pressed(cu["keys"], where, cancelled)
            verify_key = _is_quick_key(asked)
            quick_sig = None if (not verify_key or self._stale) else self._ax_signature(self.screen)
            out = self.call(cu)
            if verify_key:
                self._quick_before = (quick_sig, self.clock())
            if where and ran:
                self._ended()
                if not ends:   # Ctrl+O brings the next command, Alt+A keeps this one
                    self._pressed(cu["keys"], where, cancelled)
            if (on_web(self.screen.app, self.screen.title) or combo in _TO_SEARCH and self._chat()) and combo in _TO_ADDRESS_BAR | _TO_SEARCH:
                self._field = "search" if combo in _TO_SEARCH else "address bar"
            elif where == "editor" and is_code_editor(self.screen.app) and combo in _TO_FILES:
                self._field = "search"
            elif len(combo) == 1 or combo in _PASTE_KEYS or combo in ("space", "backspace", "ctrl+a", "cmd+a", "shift+return"):   # still in the same field
                self._field, self._box = field, box
            return {"ok": _ok(out), "pressed": cu["keys"], **_err(out)}
        if name == "scroll":
            control, point = self._target(args, wait=False)
            cu = {"action": "scroll", "direction": str(args.get("direction") or "down"),
                  "amount": max(1, min(int(args.get("amount") or 5), 30)),
                  **({"element": control.index} if control else {"coordinate": point} if point else {})}
            out = self.call(cu)
            return {"ok": _ok(out), **_err(out)}
        if name == "drag":
            start = self.screen.to_native(args.get("x"), args.get("y"))
            end = self.screen.to_native(args.get("to_x"), args.get("to_y"))
            if start is None or end is None:
                return {"ok": False, "error": "Positions missing."}
            if self._bin_at(start, end):
                self._throw_away(start, end, cancelled)
            self._glide(None, args, cancelled=cancelled)
            if cancelled():
                raise Stopped()
            self.show({"type": "overlay", "name": "cursor", "args": {"x": args.get("to_x"), "y": args.get("to_y"), "ms": int(GLIDE * 2000)}})
            if self._runs() == "terminal":   # a text let go there is typed on the line
                self._unknown("drag")
            out = self.call({"action": "drag", "from_coordinate": start, "to_coordinate": end})
            return {"ok": _ok(out), **_err(out)}
        if name == "open_app":
            app = str(args.get("name") or "")
            if self.policy.app_blocked(app):
                return {"ok": False, "refused": True, "error": off_limits(app)}
            before = front_windows(self.call)
            opened = self.launch(app, platform=self.platform, call=self.call, sleep=self.sleep,
                                 refuse=self.policy.app_blocked)
            if opened.get("ok"):
                self.target = str(opened.get("name") or app)
                opened = {**opened, **_seen_there(self._app_in_front(app, before))}
                if self.snap is not None and self.screen.controls:
                    self._ax_fresh_target, self._ax_fresh_at = self.target, self.clock()
            return opened
        if name == "open_url":
            url = str(args.get("url") or "")
            if not re.match(r"(?i)^ms-settings:", url):
                url = plain_address(url)   # what is judged is what opens
            if marked(str(args.get("url") or "")):
                return {"ok": False, "refused": True, "error": STANDS_FOR}
            for shows in (True, False):   # again after those seconds: it may have been protected meanwhile
                if (domain := self.policy.blocked_domain_in(url)) is not None:
                    return {"ok": False, "refused": True, "error": off_limits(domain)}
                if shows:
                    self._open_site(_mark(args), cancelled)
            before, wait = front_windows(self.call), _mark(args).get("wait", PAGE_WAIT)
            if re.match(r"(?i)^ms-settings:", url):  # a Windows settings pane, opened by the system itself
                if self.platform != "win32" or not hasattr(os, "startfile"):
                    return {"ok": False, "error": "ms-settings: links open on Windows only."}
                if (app := next((name for name in SETTINGS if self.policy.app_blocked(name, running=True)), "")):
                    return {"ok": False, "refused": True, "error": off_limits(app), "app": app}
                os.startfile(url)  # noqa: S606 - a fixed scheme, checked above
                return {"ok": True, "opened": url, **_seen_there(self._address_in_front(before, False, wait))}
            self.browser(url)
            return {"ok": True, "opened": url, **_seen_there(self._address_in_front(before, True, wait))}
        if name == "wait":
            raw_until, raw_gone = args.get("until"), args.get("until_gone")
            if (raw_until is not None and not isinstance(raw_until, str)) or \
                    (raw_gone is not None and not isinstance(raw_gone, str)):
                return {"ok": False, "error": "until and until_gone must be text."}
            until = (raw_until or "").strip()
            until_gone = (raw_gone or "").strip()
            if until and until_gone:
                return {"ok": False, "error": "Give either until or until_gone, not both."}
            if until or until_gone:
                seconds = max(0.2, min(float(args.get("seconds") or 5), _WAIT_MAX_COND))
                return self._wait_for(seconds, cancelled, until=until, until_gone=until_gone)
            seconds = max(0.2, min(float(args.get("seconds") or 1), 5.0))
            return {"ok": True, "waited": round(self._until_settled(seconds, cancelled), 1)}
        if name == "read":
            return self._read()
        if name in ("point", "draw", "show_text", "clear_drawings"):
            shown = dict(args)
            if name in ("point",) and args.get("element") is not None:
                meant = self.shown.controls.get(_number(args["element"]))   # its number is of that list: the window may have been read again since
                control = _nearest(_namesakes(self.screen, meant), _centre(meant)) if meant is not None else None
                if control is None and (meant is not None or args.get("x") is None):
                    return {"ok": False, "error": "This control is not on the screen any more."}
                centre = self.screen.position(control) if control is not None else None
                if centre is not None:   # a frame around the whole control: x and y are its centre
                    wide, high = self.screen.area()   # type: ignore[misc]
                    shown.update(x=centre[0], y=centre[1], w=control.box[2] / wide * 1000, h=control.box[3] / high * 1000)
            self.show({"type": "overlay", "name": name, "args": shown})
            return {"ok": True}
        return {"ok": False, "error": f"Unknown tool: {name}"}


def _role(control: Control) -> str:
    """Its kind; choosing in a list of radio buttons is not pressing one."""
    return "onglet" if "radio" in control.role.lower() else kind(control.role)


def _say(key: str, **values: str) -> str:
    from .brain import spoken  # noqa: PLC0415 - the brain runs the driver, not the reverse

    return spoken(key, **values)


def _ok(out: Any) -> bool:
    if isinstance(out, dict):
        return out.get("ok", not out.get("error"))
    text = str(out or "")
    try:
        import json  # noqa: PLC0415

        payload = json.loads(text)
        if isinstance(payload, dict):
            return bool(payload.get("ok", not payload.get("error")))
    except ValueError:
        pass
    return '"error"' not in text


def _err(out: Any) -> dict[str, Any]:
    if _ok(out):
        return {}
    text = out.get("error") if isinstance(out, dict) else str(out)
    return {"error": cover(str(text))[:400]}


def _number(raw: Any) -> Any:
    """A control's number, as the model gives it; None for anything else."""
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _seen_there(seen: Optional[bool]) -> dict[str, bool]:
    """For the brain, which looks again when it was not seen: what cannot be known is not sent."""
    return {} if seen is None else {"seen": seen}


def _held(raw: Any) -> list[str]:
    """Keys held during a click, as computer_use names them; cmd is ctrl on Windows and Linux."""
    names = {"cmd": "ctrl", "command": "ctrl", "⌘": "ctrl", "meta": "ctrl", "ctrl": "ctrl", "control": "ctrl",
             "shift": "shift", "⇧": "shift", "alt": "alt", "option": "alt", "opt": "alt", "⌥": "alt"}
    parts = str(raw or "").replace(",", "+").replace(" ", "+").lower().split("+")
    return list(dict.fromkeys(names[p] for p in parts if p in names))
