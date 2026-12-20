"""Safety policy for live control: pure functions, no Hermes imports.

Three outcomes for a proposed action:
  * ("block", message)   -> never run it
  * ("approve", message) -> run it only after the human confirms (Hermes approval gate)
  * None                 -> let Hermes's own rules decide
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

Verdict = Optional[tuple[str, str]]

# Apps the agent must never look at or drive: password stores and keychains.
DEFAULT_BLOCKED_APPS: tuple[str, ...] = (
    "Keychain Access", "Trousseaux d'accès", "Trousseau d'accès", "com.apple.keychainaccess",
    "Passwords", "Mots de passe", "com.apple.Passwords",
    "1Password", "1Password 7", "1Password 8", "com.1password.1password", "com.agilebits.onepassword7",
    "Bitwarden", "com.bitwarden.desktop",
    "Dashlane", "LastPass", "Proton Pass", "Enpass", "KeePassXC", "org.keepassxc.keepassxc",
)

# Banks, payment services and tax/social-charges portals (subdomains included).
DEFAULT_BLOCKED_DOMAINS: tuple[str, ...] = (
    "caisse-epargne.fr", "credit-agricole.fr", "bnpparibas", "bnpparibas.fr", "societegenerale.fr", "sg.fr",
    "lcl.fr", "labanquepostale.fr", "creditmutuel.fr", "cic.fr", "banquepopulaire.fr", "boursobank.com",
    "boursorama.com", "fortuneo.fr", "hellobank.fr", "monabanq.com", "qonto.com", "shine.fr",
    "paypal.com", "revolut.com", "n26.com", "wise.com",
    "impots.gouv.fr", "urssaf.fr", "net-entreprises.fr",
)

# A click on a control whose label contains one of these is confirmed by the human first.
DEFAULT_CONFIRM_WORDS: tuple[str, ...] = (
    "envoyer", "envoi", "send",
    "payer", "paiement", "pay", "payment", "régler",
    "virement", "transfer", "transférer",
    "acheter", "buy", "purchase", "commander", "passer la commande", "place order", "checkout",
    "supprimer", "delete", "effacer", "erase", "corbeille", "trash",
    "publier", "publish", "post",
)

# Key combos that send or delete in common Mac apps.
CONFIRM_KEYS: frozenset[str] = frozenset({
    "cmd+return", "cmd+enter", "cmd+shift+d", "ctrl+return", "ctrl+enter",
    "cmd+delete", "cmd+backspace", "cmd+option+delete", "cmd+alt+backspace",
})

INPUT_ACTIONS: frozenset[str] = frozenset({
    "click", "double_click", "right_click", "middle_click", "drag", "scroll", "type", "key", "set_value",
})
CLICK_ACTIONS: frozenset[str] = frozenset({"click", "double_click", "right_click", "middle_click"})

_HOST_RE = re.compile(r"(?<![A-Za-z0-9@.-])((?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63})(?![A-Za-z0-9-])")
_DIGIT_RUN_RE = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}\b")


def _fold(text: str) -> str:
    """Lowercase, strip accents, unify apostrophes: 'Trousseaux d’accès' == "trousseaux d'acces"."""
    text = unicodedata.normalize("NFKD", str(text)).replace("’", "'").replace("‘", "'")
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower().strip()


def _luhn_ok(digits: str) -> bool:
    total, double = 0, False
    for ch in reversed(digits):
        n = int(ch)
        if double:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
        double = not double
    return total % 10 == 0


def _iban_ok(candidate: str) -> bool:
    raw = candidate.replace(" ", "").upper()
    if not 15 <= len(raw) <= 34:
        return False
    rearranged = raw[4:] + raw[:4]
    try:
        number = int("".join(str(int(ch, 36)) for ch in rearranged))
    except ValueError:
        return False
    return number % 97 == 1


def contains_payment_secret(text: str) -> Optional[str]:
    """'card' or 'iban' when the text carries a valid card number or IBAN, else None."""
    if not text:
        return None
    for match in _DIGIT_RUN_RE.finditer(text):
        digits = re.sub(r"\D", "", match.group(0))
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            return "card"
    for match in _IBAN_RE.finditer(text.upper()):
        if _iban_ok(match.group(0)):
            return "iban"
    return None


def hosts_in(text: str) -> list[str]:
    """Every host-like token in free text or code (URLs, bare domains)."""
    return [m.group(1).lower().rstrip(".") for m in _HOST_RE.finditer(text or "")]


def _match_word(label: str, word: str) -> bool:
    folded_word = _fold(word)
    if not folded_word:
        return False
    return re.search(r"(?<![a-z0-9])" + re.escape(folded_word) + r"(?![a-z0-9])", label) is not None


@dataclass(frozen=True)
class Policy:
    blocked_apps: tuple[str, ...] = DEFAULT_BLOCKED_APPS
    blocked_domains: tuple[str, ...] = DEFAULT_BLOCKED_DOMAINS
    confirm_words: tuple[str, ...] = DEFAULT_CONFIRM_WORDS
    _apps_folded: frozenset[str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_apps_folded", frozenset(_fold(a) for a in self.blocked_apps if a))

    @classmethod
    def from_settings(cls, get: Any) -> "Policy":
        """Build from plugin settings; ``get(key, default)`` is ``ctx.get_config``."""
        def as_tuple(value: Any) -> tuple[str, ...]:
            if isinstance(value, str):
                value = [value]
            return tuple(str(v).strip() for v in (value or []) if str(v).strip())

        apps = as_tuple(get("blocked_apps", [])) or DEFAULT_BLOCKED_APPS
        domains = (as_tuple(get("blocked_domains", [])) or DEFAULT_BLOCKED_DOMAINS) + as_tuple(
            get("extra_blocked_domains", []))
        words = as_tuple(get("confirm_words", [])) or DEFAULT_CONFIRM_WORDS
        return cls(blocked_apps=apps, blocked_domains=tuple(d.lower().lstrip(".") for d in domains),
                   confirm_words=words)

    # ── primitives ──────────────────────────────────────────────────────────
    def app_blocked(self, app: Optional[str]) -> bool:
        if not app:
            return False
        folded = _fold(app)
        # Exact name or bundle ID, or a versioned name such as "1Password 8".
        return folded in self._apps_folded or any(folded.startswith(a + " ") for a in self._apps_folded)

    def host_blocked(self, host: str) -> Optional[str]:
        host = host.lower().rstrip(".")
        for domain in self.blocked_domains:
            if host == domain or host.endswith("." + domain):
                return domain
        return None

    def blocked_domain_in(self, text: str) -> Optional[str]:
        for host in hosts_in(text):
            if (hit := self.host_blocked(host)) is not None:
                return hit
        return None

    def confirm_word_in(self, label: Optional[str]) -> Optional[str]:
        if not label:
            return None
        folded = _fold(label)
        for word in self.confirm_words:
            if _match_word(folded, word):
                return word
        return None

    # ── decisions ───────────────────────────────────────────────────────────
    def check_computer_use(self, args: dict[str, Any], *, target_app: Optional[str] = None,
                           label_for: Any = None, labels_at: Any = None) -> Verdict:
        """Decide on one computer_use call. ``target_app`` is the app of the last capture (where input lands);
        ``label_for(index)`` returns that capture's label for an element index, or None;
        ``labels_at(point)`` the labels under a clicked point, or None when nothing known is there."""
        action = str(args.get("action") or "").strip().lower()
        named_app = args.get("app") if isinstance(args.get("app"), str) else None
        if named_app and self.app_blocked(named_app):
            return ("block", f"Talaria: {named_app} is off limits (password or banking app). "
                             "Tell the user to do this part themselves.")
        if action in INPUT_ACTIONS and target_app and self.app_blocked(target_app):
            return ("block", f"Talaria: input to {target_app} is off limits (password or banking app). "
                             "Tell the user to do this part themselves.")
        if action == "type" or action == "set_value":
            text = str(args.get("text") if action == "type" else args.get("value") or "")
            if (kind := contains_payment_secret(text)) is not None:
                what = "a card number" if kind == "card" else "an IBAN"
                return ("block", f"Talaria: typing {what} is never done by the agent. The user types it.")
            if (domain := self.blocked_domain_in(text)) is not None:
                return ("block", f"Talaria: {domain} is a blocked site (bank, payment or tax portal). "
                                 "The user handles it themselves.")
        if action in CLICK_ACTIONS and args.get("element") is not None and callable(label_for):
            try:
                label = label_for(int(args["element"]))
            except (TypeError, ValueError):
                label = None
            if (word := self.confirm_word_in(label)) is not None:
                return ("approve", f"Talaria: “{label}” looks like a send, payment or deletion "
                                   f"(matched “{word}”). Confirm before it runs.")
        if action in CLICK_ACTIONS and args.get("element") is None and args.get("coordinate") is not None:
            under = labels_at(args["coordinate"]) if callable(labels_at) else None
            if under is None:
                return ("approve", "Talaria: this click is given by position and nothing known is under it, so it "
                                   "could be a send, payment or deletion. Confirm before it runs, or click by element.")
            for label in under:
                if (word := self.confirm_word_in(label)) is not None:
                    return ("approve", f"Talaria: the click lands on “{label}”, which looks like a send, payment or "
                                       f"deletion (matched “{word}”). Confirm before it runs.")
        if action == "key":
            combo = "+".join(sorted(p.strip().lower() for p in str(args.get("keys") or "").split("+") if p.strip()))
            if combo in {"+".join(sorted(c.split("+"))) for c in CONFIRM_KEYS}:
                return ("approve", f"Talaria: the shortcut {args.get('keys')} usually sends or deletes. "
                                   "Confirm before it runs.")
        return None

    def check_browser(self, tool_name: str, args: dict[str, Any]) -> Verdict:
        """Decide on browser_exec / browser_cdp: refuse any blocked site named in the code or params."""
        blob = " ".join(str(v) for v in _walk_strings(args))
        if (domain := self.blocked_domain_in(blob)) is not None:
            return ("block", f"Talaria: {domain} is a blocked site (bank, payment or tax portal). "
                             "The user handles it themselves.")
        if tool_name == "browser_exec" and (kind := contains_payment_secret(blob)) is not None:
            what = "a card number" if kind == "card" else "an IBAN"
            return ("block", f"Talaria: the agent never enters {what}. The user types it.")
        return None


def _walk_strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _walk_strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _walk_strings(v)
