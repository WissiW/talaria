"""Safety policy for live control: pure functions, no Hermes imports.

Three outcomes for a proposed action:
  * ("block", message)   -> never run it
  * ("approve", message) -> run it only after the human confirms (Hermes approval gate)
  * None                 -> let Hermes's own rules decide
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, replace
from typing import Any, Iterable, Optional
from urllib.parse import unquote

Verdict = Optional[tuple[str, str]]

# Apps the agent must never look at or drive: password stores and keychains.
DEFAULT_BLOCKED_APPS: tuple[str, ...] = (
    "Keychain Access", "Trousseaux d'accès", "Trousseau d'accès", "com.apple.keychainaccess",
    "Passwords", "Mots de passe", "com.apple.Passwords",
    "1Password", "1Password 7", "1Password 8", "com.1password.1password", "com.agilebits.onepassword7",
    "Bitwarden", "com.bitwarden.desktop",
    "Dashlane", "LastPass", "Proton Pass", "Enpass", "KeePassXC", "org.keepassxc.keepassxc",
)

# The banks' and payment services' own apps: these very names, « Cap » is not Capital One.
BANK_APPS: tuple[str, ...] = (
    "Revolut", "Revolut Business", "PayPal", "N26", "Qonto", "BoursoBank", "Lydia", "Wise", "Monzo", "Starling Bank", "Barclays", "HSBC",
    "HSBC UK", "NatWest", "Lloyds Bank", "Chase", "Chase Mobile", "Bank of America", "Wells Fargo", "Capital One", "Venmo", "Cash App", "BBVA", "CaixaBank", "CaixaBankNow",
    "Bankinter", "Sparkasse", "Commerzbank", "Deutsche Bank", "Trade Republic", "Crédit Agricole", "BNP Paribas", "Société Générale",
)

# Banks, payment services and tax/social-charges portals (subdomains included). Those of other countries are known by
# their address, and in a page's title by BANK_TITLES: many are named with a word that is also a place, or a hall.
_BANKS_BY_ADDRESS: tuple[str, ...] = (
    "bforbank.com", "bred.fr", "axabanque.fr", "ccf.fr", "credit-cooperatif.coop", "hsbc.fr", "nickel.eu", "sumeria.eu", "lydia-app.com",
    "paypal.me", "revolut.me", "dashboard.stripe.com", "venmo.com", "cash.app", "payoneer.com", "skrill.com", "pay.google.com", "wallet.google.com",
    "chase.com", "bankofamerica.com", "wellsfargo.com", "citi.com", "citibank.com", "capitalone.com", "usbank.com", "pnc.com", "truist.com",
    "td.com", "tdbank.com", "schwab.com", "fidelity.com", "americanexpress.com", "discover.com", "sofi.com", "citizensbankonline.com",
    "navyfederal.org", "usaa.com", "ally.com", "irs.gov", "eftps.gov",
    "barclays.co.uk", "hsbc.co.uk", "hsbc.com", "lloydsbank.co.uk", "lloydsbank.com", "natwest.com", "rbs.co.uk", "halifax.co.uk",
    "halifax-online.co.uk", "bankofscotland.co.uk", "nationwide.co.uk", "santander.co.uk", "tsb.co.uk", "firstdirect.com", "monzo.com", "starlingbank.com",
    "tax.service.gov.uk",
    "bbva.es", "caixabank.es", "caixabank.com", "santander.es", "bancosantander.es", "bancsabadell.com", "bankinter.com", "ing.es",
    "kutxabank.es", "unicajabanco.es", "ibercaja.es", "openbank.es", "abanca.com", "imagin.com", "agenciatributaria.gob.es", "agenciatributaria.es",
    "sparkasse.de", "commerzbank.de", "deutsche-bank.de", "postbank.de", "dkb.de", "ing.de", "ing.com", "comdirect.de", "volksbank.de", "vr.de", "norisbank.de",
    "hypovereinsbank.de", "targobank.de", "consorsbank.de", "santander.de", "traderepublic.com", "elster.de",
    "erstebank.at", "sparkasse.at", "bankaustria.at", "raiffeisen.at", "bawag.at", "easybank.at", "oberbank.at", "volksbank.at", "bank99.at", "dad.at",
    "finanzonline.bmf.gv.at",
)
DEFAULT_BLOCKED_DOMAINS: tuple[str, ...] = (
    "caisse-epargne.fr", "credit-agricole.fr", "bnpparibas", "bnpparibas.fr", "societegenerale.fr", "sg.fr",
    "lcl.fr", "labanquepostale.fr", "creditmutuel.fr", "cic.fr", "banquepopulaire.fr", "boursobank.com",
    "boursorama.com", "fortuneo.fr", "hellobank.fr", "monabanq.com", "qonto.com", "shine.fr",
    "paypal.com", "revolut.com", "n26.com", "wise.com",
    "impots.gouv.fr", "urssaf.fr", "net-entreprises.fr", *_BANKS_BY_ADDRESS,
)

# Names of these sites as their pages' titles write them, where the domain does not say it (the Mac app's list).
BLOCKED_TITLES: tuple[str, ...] = (
    "caisse d'epargne", "credit agricole", "bnp paribas", "societe generale", "banque populaire",
    "la banque postale", "credit mutuel", "boursobank", "impots.gouv", "urssaf", "tax account gov.uk",
)
# The other banks: a whole part of the title is their name, with nothing but the words of a bank around it ("Barclays
# Online Banking", never "Barclays Center").
BANK_TITLES: tuple[str, ...] = (
    "chase", "bank of america", "wells fargo", "capital one", "citi", "citibank", "u s bank", "pnc", "truist", "td", "charles schwab", "fidelity",
    "american express", "discover card", "discover bank", "sofi", "ally", "usaa", "navy federal", "barclays", "hsbc", "lloyds", "natwest", "royal bank of scotland",
    "halifax", "bank of scotland", "nationwide", "santander", "tsb", "first direct", "monzo", "starling",
    "bbva", "caixabank", "caixabanknow", "banco sabadell", "bankinter", "kutxabank", "unicaja", "ibercaja", "openbank", "abanca", "agencia tributaria",
    "commerzbank", "deutsche bank", "postbank", "dkb", "ing", "comdirect", "norisbank", "hypovereinsbank", "targobank", "consorsbank", "trade republic", "elster",
    "erste bank", "bank austria", "bawag", "easybank", "oberbank", "bank99", "finanzonline",
    "venmo", "cash app", "payoneer", "skrill", "bforbank", "credit cooperatif",
)
# Of these, words that are also something else: alone, they are the bank only when the rest of the title speaks of money.
_ORDINARY = frozenset({"chase", "citi", "td", "fidelity", "sofi", "ally", "halifax", "nationwide", "santander", "starling", "ing", "elster", "pnc", "first direct"})
_OF_A_BANK = (r"(?:online|internet|mobile|e|banking|bank|banco|login|log|in|sign|on|uk|us|usa|com|personal|business|investments?|building|society|to|go|app|my|mein|meine|konto"
              r"|the|welcome|your|accounts?|secure|privatkunden|particulares|empresas|credit|union|cards?|consumer|ag|plc|group)")
_MONEY_RE = re.compile(r"bank|banque|\bbanca\b|money|\bcards?\b|credit|comptes?\b|\baccounts?\b|konto|cuenta|log ?in\b|sign in|anmeld|acceso|\bpay|\bsede\b")
# German and Austrian banks that carry a town's name, and what else is called after them.
_WITH_A_TOWN_RE = re.compile(r"\b(?:sparkasse|(?:volks|raiffeisen(?:landes)?)bank|raiffeisen)\b(?!.*\b(?:arena|park|stadion|halle|jobs|karriere|markt|lagerhaus|cup|open)\b)")
# Sites named with an ordinary word: only a whole part of the title counts, the last one, or the first before "|" or ":"
# ("Shine • Collective Soul" is a song).
_COMMON_WORDS = frozenset({"wise", "shine", "sg"})
# A mail, a search, a document or an article about a bank is not the bank.
_ELSEWHERE_RE = re.compile(
    r"\b(?:gmail|outlook|hotmail|yahoo|proton ?mail|webmail|wikipedia|youtube|bing|duckduckgo|ecosia|qwant"
    r"|google (?:search|suche|docs|sheets|slides|drive|maps)|(?:recherche|buscar con) google)\b")
# The same, where a site signs its pages only: a bank's own page can be named "Search".
_ELSEWHERE_SITE_RE = re.compile(r"^(?:search|recherche|buscar|suche|linkedin|facebook|instagram|reddit|notion|figma|trello|slack"
                                r"|github|trustpilot|spotify|deezer|apple music)$")

# The last button of a form. In a field's name ("Confirm email") they send nothing: see Policy.for_field().
FORM_WORDS: tuple[str, ...] = (
    "confirmer", "valider", "soumettre", "confirm", "submit", "confirmar", "bestätigen", "einreichen",
)

# A click on a control whose label contains one of these is confirmed by the human first.
DEFAULT_CONFIRM_WORDS: tuple[str, ...] = (
    "envoyer", "envoi", "send",
    "payer", "paiement", "pay", "payment", "régler",
    "virement", "transfer", "transférer",
    "acheter", "buy", "purchase", "commander", "passer la commande", "place order", "checkout",
    "supprimer", "delete", "effacer", "erase", "corbeille", "poubelle", "trash", "recycle bin", "bin",
    "publier", "publish", "post",
    # The same in Spanish ("envío" is a delivery), then in German ("zahlen" alone is also "numbers").
    "enviar", "pagar", "pago", "transferir", "transferencia", "comprar", "realizar pedido", "realizar el pedido",
    "hacer pedido", "tramitar pedido", "finalizar compra", "finalizar la compra", "eliminar", "borrar", "suprimir",
    "papelera", "basura", "publicar", "postear",
    "senden", "absenden", "abschicken", "verschicken", "versenden", "bezahlen", "jetzt zahlen", "paypal zahlen",
    "zahlung", "zahlungspflichtig", "kostenpflichtig", "überweisen", "überweisung", "kaufen", "kauf abschließen", "bestellen",
    "bestellung aufgeben", "bestellung abschließen", "zur kasse", "löschen", "papierkorb", "mülleimer", "veröffentlichen", "posten",
    *FORM_WORDS,
    # Work lost for good, and a document opened to whoever has its link.
    "ne pas enregistrer", "don't save", "nicht speichern", "nicht sichern", "no guardar",
    "tous les utilisateurs disposant du lien", "toute personne disposant du lien", "anyone with the link", "cualquier persona con el enlace",
    "cualquier usuario que tenga el enlace", "jeder, der über den link verfügt", "jeder mit dem link", "alle mit dem link",
    # Accepting something that binds. "Accept" alone is every cookie banner: never here.
    "accepte les conditions", "accepter les conditions", "accepte l'offre", "accepter l'offre", "accepter cette offre",
    "accepte l'invitation", "accepter l'invitation", "accepte le contrat", "accepter le contrat",
    "accepte les cgu", "accepter les cgu", "accepte les cgv", "accepter les cgv",
    "accept terms", "accept the terms", "accept all terms", "agree to terms", "agree to the terms", "accept offer",
    "accept the offer", "accept this offer", "accept invitation", "accept the invitation", "accept this invitation",
    "accept invite", "accept contract", "accept the contract", "accept agreement", "accept the agreement",
    "accept the license agreement",
    "aceptar términos", "aceptar los términos", "acepto los términos", "aceptar condiciones", "aceptar las condiciones",
    "acepto las condiciones", "aceptar oferta", "aceptar la oferta", "acepto la oferta", "aceptar invitación",
    "aceptar la invitación", "acepto la invitación", "aceptar contrato", "aceptar el contrato", "acepto el contrato",
    "bedingungen akzeptieren", "akzeptiere die bedingungen", "nutzungsbedingungen akzeptieren",
    "akzeptiere die nutzungsbedingungen", "stimme den nutzungsbedingungen", "geschäftsbedingungen akzeptieren",
    "akzeptiere die geschäftsbedingungen", "akzeptiere die allgemeinen geschäftsbedingungen", "stimme den geschäftsbedingungen",
    "stimme den allgemeinen geschäftsbedingungen", "teilnahmebedingungen akzeptieren", "agb akzeptieren",
    "akzeptiere die agb", "stimme den agb", "agb zustimmen", "angebot annehmen", "angebot akzeptieren",
    "einladung annehmen", "einladung akzeptieren", "vertrag annehmen", "vertrag akzeptieren", "akzeptiere den vertrag",
)

# Among those words, the ones a few seconds are not enough for: the user says yes first (see yes_for). The Mac app
# holds the same lists.
PAY_WORDS: tuple[str, ...] = (
    "payer", "paiement", "pay", "payment", "virement", "acheter", "buy", "purchase", "commander", "passer la commande",
    "place order", "checkout", "pagar", "pago", "transferencia", "comprar", "realizar pedido", "realizar el pedido",
    "hacer pedido", "tramitar pedido", "finalizar compra", "finalizar la compra", "bezahlen", "jetzt zahlen", "paypal zahlen",
    "zahlung", "zahlungspflichtig", "kostenpflichtig", "überweisen", "überweisung", "kaufen", "kauf abschließen", "bestellen",
    "bestellung aufgeben", "bestellung abschließen", "zur kasse",
)
DELETE_WORDS: tuple[str, ...] = (
    "supprimer", "delete", "effacer", "erase", "corbeille", "poubelle", "trash", "recycle bin", "bin", "eliminar", "borrar",
    "suprimir", "papelera", "basura", "löschen", "papierkorb", "mülleimer",
)
# The ones that name a place or a thing: a link called so only opens it.
PLACE_WORDS: tuple[str, ...] = (
    "corbeille", "poubelle", "trash", "recycle bin", "bin", "papelera", "basura", "papierkorb", "mülleimer",
    "paiement", "payment", "virement", "pago", "transferencia", "zahlung", "überweisung",
)
# These pay only beside an amount.
AMOUNT_WORDS: tuple[str, ...] = (*FORM_WORDS, "régler", "transfer", "transférer", "transferir")
TOTAL_WORDS: tuple[str, ...] = ("total", "montant", "à payer", "amount", "due", "importe", "a pagar", "gesamt", "summe",
                                "betrag", "zu zahlen")
# The first word of a dialog's button that only agrees: the dialog's own text says to what.
ANSWER_WORDS: tuple[str, ...] = ("ok", "okay", "oui", "yes", "sí", "ja", "continuer", "continue", "continuar", "aceptar", "weiter",
                                 "fortfahren", "proceed", *FORM_WORDS)
NO_WORDS: tuple[str, ...] = ("annuler", "non", "cancel", "no", "cancelar", "abbrechen", "nein")
# With the words above, all that a button can say without naming what it is about ("Supprimer le fichier").
LITTLE_WORDS: tuple[str, ...] = (
    "le", "la", "les", "l", "un", "une", "des", "de", "du", "a", "au", "aux", "dans", "vers", "ce", "cet", "cette", "ces", "mettre",
    "déplacer", "jeter", "maintenant", "définitivement", "fichier", "fichiers", "élément", "éléments", "message", "messages", "mail",
    "mails", "conversation", "sélection", "the", "this", "these", "it", "to", "in", "into", "move", "now", "permanently", "file",
    "files", "item", "items", "email", "emails", "selected", "el", "los", "las", "al", "este", "esta", "mover", "tirar", "ahora",
    "definitivamente", "archivo", "archivos", "elemento", "elementos", "mensaje", "correo", "den", "die", "das", "der", "diese",
    "verschieben", "jetzt", "endgültig", "datei", "dateien", "element", "elemente", "nachricht",
)

# Chat apps, where Return sends. Mail apps are left out: there it only starts a new line.
CHAT_APPS: tuple[str, ...] = ("whatsapp", "slack", "teams", "discord", "telegram", "signal", "messenger")

_BROWSER_RE = re.compile(r"chrom|firefox|safari|vivaldi|librewolf|waterfox|floorp|falkon|epiphany"
                         r"|\b(?:(?:ms|microsoft)?edge|brave|opera|arc|zen|yandex|duckduckgo|tor browser)\b")

# Key combos that send or delete, on the Mac and in the Windows and Linux apps (Outlook: Alt+S sends, Ctrl+D
# deletes; Shift+Delete deletes for good). Compared after canon_keys(), so "control-enter" is "ctrl+return".
CONFIRM_KEYS: frozenset[str] = frozenset({
    "cmd+return", "cmd+shift+d", "ctrl+return", "cmd+delete", "cmd+backspace", "alt+cmd+delete", "alt+cmd+backspace",
    "ctrl+delete", "alt+ctrl+delete", "shift+delete", "ctrl+d", "alt+s", "ctrl+shift+d",
})

# Where Delete alone puts away the file, the mail or the photo selected: these apps, and these sites.
ERASES = (r"^(?:file |windows[ -])?explor|^(?:files?|fichiers|archivos|dateien)$|nautilus|gnome files|^nemo\b|^dolphin|^thunar|^pcmanfm|^caja\b|^finder|outlook|^olk\b|thunderbird"
          r"|^(?:mail|courrier|correo)\b|^evolution|^geary|^kmail|\bphotos?\b|^shotwell|^digikam|google drive|onedrive|dropbox")
_ERASES_RE = re.compile(ERASES)

DELETE_KEYS: frozenset[str] = CONFIRM_KEYS - {"cmd+return", "cmd+shift+d", "ctrl+return", "alt+s", "ctrl+shift+d"}
# In a browser these take a word out of a text, or keep a page.
TEXT_KEYS: frozenset[str] = frozenset({"cmd+delete", "cmd+backspace", "ctrl+delete", "ctrl+d"})

_KEY_ALIASES = {"control": "ctrl", "command": "cmd", "meta": "cmd", "super": "cmd", "win": "cmd", "option": "alt",
                "opt": "alt", "enter": "return", "del": "delete", "esc": "escape"}


_MODIFIERS = frozenset({"cmd", "ctrl", "alt", "shift", "fn"})


def canon_keys(keys: str) -> str:
    """One spelling for a shortcut: "Control-Enter", "ctrl+return" and "return+ctrl" are all "ctrl+return"."""
    parts = [p for p in re.split(r"\s*[+-]\s*|\s+", str(keys or "").strip().lower()) if p]
    parts = [_KEY_ALIASES.get(p, p) for p in parts]
    if not parts:
        return ""
    mods = sorted({p for p in parts if p in _MODIFIERS})
    return "+".join(mods + [p for p in parts if p not in _MODIFIERS])

def ends_line(keys: str) -> bool:
    """These keys are a Return, whatever is held with it: in a terminal, the line runs."""
    combo = canon_keys(keys)
    return combo.split("+")[-1] in ("return", "kpenter", "numpadenter") or combo in ("ctrl+j", "ctrl+m")


INPUT_ACTIONS: frozenset[str] = frozenset({
    "click", "double_click", "right_click", "middle_click", "drag", "scroll", "type", "key", "set_value",
})
CLICK_ACTIONS: frozenset[str] = frozenset({"click", "double_click", "right_click", "middle_click"})

_HOST_RE = re.compile(r"(?<![A-Za-z0-9@.-])((?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63})(?![A-Za-z0-9-])")
_SEP = "[ .\\-\u00a0\u202f]"  # space, dot, hyphen, no-break spaces
_DIGIT_RUN_RE = re.compile(rf"(?<!\d)(?:\d{_SEP}?){{12,18}}\d(?!\d)")
_IBAN_RE = re.compile(rf"\b[A-Z]{{2}}\d{{2}}(?:{_SEP}?[A-Z0-9]){{11,30}}")
_USERINFO_RE = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^/\s@]*@")


def _fold(text: str) -> str:
    """Lowercase, strip accents, unify apostrophes: 'Trousseaux d’accès' == "trousseaux d'acces"."""
    text = unicodedata.normalize("NFKD", str(text)).replace("’", "'").replace("‘", "'")
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower().strip()


def _squeeze(text: str) -> str:
    return "".join(ch for ch in _fold(text) if ch.isalnum())


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", _fold(text)).strip()


def _is_browser(name: str) -> bool:
    return _BROWSER_RE.search(_plain(name)) is not None


_CUT_RE = re.compile(r"\s+[-\u2013\u2014\u00b7\u2022]\s+|\s*\|\s*|\s*:\s+")   # between the parts of a page's title


def _page_title(app: str, title: str) -> Optional[list[str]]:
    """The parts of a web page's title ("Résumé", "PayPal"), the browser's own name left out; None when the window is
    not a browser's."""
    parts = [p for p in _CUT_RE.split(title) if p.strip()]
    own = next((i for i in range(len(parts) - 1, 0, -1) if _is_browser(parts[i])), None)
    if own is None and not _is_browser(app):
        return None
    # "(3) WhatsApp": three unread; "PayPal and 2 more pages": Edge counts the other tabs
    return [re.sub(r"^\(\d+\)\s*|\s+(?:and|et|und|y)\s+\d+\s+\w+\s+\w+$", "", p.strip()) for p in parts[:own]]


def on_web(app: str, title: str) -> bool:
    """A web page is in front."""
    return _page_title(app, title) is not None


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
    raw = re.sub(r"[^A-Za-z0-9]", "", candidate).upper()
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
        # The pattern may run on into the next word ("FR76… MERCI"): every length from the country code is tried.
        raw = re.sub(r"[^A-Z0-9]", "", match.group(0))
        if any(_iban_ok(raw[:n]) for n in range(min(len(raw), 34), 14, -1)):
            return "iban"
    return None


def hosts_in(text: str) -> list[str]:
    """Every host-like token in free text or code (URLs, bare domains)."""
    # "https://user@paypal.com/" is paypal.com: the user part of an address is dropped (an e-mail stays an e-mail).
    return [m.group(1).lower().rstrip(".") for m in _HOST_RE.finditer(_USERINFO_RE.sub(r"\1", text or ""))]


# Words that only look like a button's: still to be done, a status; "ich bin", German for "I am".
_NOT_A_BUTTON_RE = re.compile(r"(?i)\bà valider\b|\bich bin\b|\bbin ich\b")


def _match_word(label: str, word: str) -> bool:
    folded_word = _fold(word)
    if not folded_word:
        return False
    return re.search(r"(?<![a-z0-9])" + re.escape(folded_word) + r"(?![a-z0-9])", label) is not None


# ── What the user said, and what the screen or a page wrote ──────────────────
# Only the brain knows what was said and what was read; only the hands know which app is in front. mark() tells the first
# to the second, on the gesture itself. The Mac app gets the lists below with the others (commands._guard): plain regular
# expressions, read without case.

# Apps where a line that ends is a command that runs.
TERMINALS = (r"termina(?:l|tor)|konsole|xterm|rxvt|\bterm\b|iterm|\bwarp\b|kitty|alacritty|wezterm|ghostty|tilix|tilda|ptyxis|\bkgx\b"
             r"|gnome\.console|guake|yakuake|mintty|conemu|putty|powershell|pwsh|conhost|openconsole|^(?:cmd|foot|tabby|hyper|wt)(?:\.exe)?$")
# Apps where it may be one, and mostly is not: a code editor, another computer's screen, the file explorer's address bar.
# "": the app in front could not be read.
EDITORS = (r"^$|^code(?:\.exe| - insiders|-oss|-insiders)?$|visual studio|vscod|codium|\bcursor\b|windsurf|\bzed\b|sublime|jetbrains|intellij|\bidea(?:64)?\b"
           r"|pycharm|webstorm|phpstorm|rubymine|goland|clion|\brider(?:64)?\b|android studio|studio64|xcode|emacs|\bg?n?vim\b|neovide|rstudio|eclipse"
           r"|mstsc|msrdc|remote desktop|bureau à distance|escritorio remoto|remotedesktop|anydesk|teamviewer|parsec|rustdesk|remmina|\bvnc|vncviewer"
           r"|virtualbox|vmware|vmconnect|hyper-v|parallels|\butm\b|\bqemu|virt-(?:viewer|manager)|citrix|nomachine|screen sharing|partage d.écran"
           r"|^(?:file )?explorer(?:\.exe)?$")
# Where a program's name can stand: at the start of a line, after ; & | ( or sudo, find's -exec, sh -c; its folder before it.
_AT = (r"(?:^|[\n;&|(`{]|\b(?:sudo|doas|xargs|env|nohup|then|do)\s+(?:-\S+\s+(?:\w+\s+)??|\w+=\S+\s+)*|-exec(?:dir)?\s+|\s(?:-c|/c|/k|-command)\s+[\"'])"
       r"\s*\\?(?:[^\s;&|\"'`()]*[/\\])?")
_GETS = r"\b(?:curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod)\b"
# What erases or formats, sends a file out, runs what was just downloaded, or hides what it runs.
RISKY: tuple[str, ...] = (
    _AT + r"(?:(?:rm|rmdir|unlink|shred|srm|rimraf|del|erase|rd|remove-item|clear-content|mkfs\S*|wipefs|diskpart|mshta|regsvr32|rundll32|bitsadmin|scp|sftp)"
          r"(?:\.exe)?\s+\S|format(?:\.com)?\s+\w:|dd\s.*\bof=|diskutil\s+(?:erase|partition|zero|secure))",
    r"\bfind\b.*\s-delete\b|\brsync\b.*(?:--delete|\s[\w.@-]{2,}:)|\bdrop\s+(?:table|database|schema)\s|\bdelete\s+from\s+\S+\s*(?:where\b|;|$)|\btruncate\s+table\s",
    r"\bgit\b.*\b(?:push\b.*\s(?:--force\S*|-f)(?:\s|$)|reset\s+--hard|clean\s+-\w*f|stash\s+(?:drop|clear))|\b(?:kubectl\s+delete|terraform\s+destroy|gh\s+repo\s+delete)\b"
    r"|\bdocker\s+(?:system|volume)\s+(?:prune|rm)\b|\breg\s+(?:add|delete|import)\s|\b(?:npm|yarn|pnpm|cargo)\s+publish\b|\btwine\s+upload\b",
    r"\bcurl\b.*\s(?:-T|--upload-file)\s|\bcurl\b.*\s(?:-d|-F|--data\S*|--form\S*)[\s=]*[\"']?(?:[\w-]+=)?@|\|\s*nc(?:at)?\s|\bnc(?:at)?\s.*<|\bgh\s+gist\s+create|\brclone\s+(?:copy|sync|move)"
    r"|\baws\s+s3\s+(?:cp|sync|mv|rm)",
    _GETS + r".*(?:\$\(|`)|(?:\$\(|`|<\()\s*" + _GETS + r"|" + _GETS + r"[\s\S]*?(?:;|&&|\n)\s*(?:sudo\s+)?(?:chmod\s|(?:ba|z)?sh\s|python[\d.]*\s|node\s|open\s|start\s|\./|[~/]\S*/)"
    r"|\bnpx\s+(?:-y|--yes)\b|\b(?:pnpm|yarn)\s+dlx\b|\b(?:bunx|uvx)\s|\bpipx\s+run\b",
    r"\|\s*(?:sudo\s+(?:-\S+\s+)*)?(?:[^\s|]*/)?(?:(?:(?:ba|z|da|k|fi)?sh|iex|invoke-expression|osascript|powershell|pwsh|cmd)(?:\.exe)?\b|(?:python[\d.]*|perl|ruby|node|php)\s*(?:$|-(?:\s|$)|[;&|\n)]))"
    r"|\biex\s*[(\"$]|invoke-expression\s|\b(?:powershell|pwsh)(?:\.exe)?\b.*\s[-/](?:e|ec|enc\w*|w|windowstyle)\s",
    r"\b(?:python[\d.]*|perl|ruby|node|php)\b.*\s-[cer]\b.*(?:rmtree|remove|unlink|rmdir|rmSync|urlopen|urlretrieve|exec\(|system|subprocess)"
    r"|\bcertutil\b.*[-/](?:urlcache|decode|encode)|\bmsiexec\b.*https?:|\bosascript\b.*(?:delete|do shell script)",
    r"(?:>|\btee\b(?:\s+-a)?)\s*\S*(?:\.ssh/|authorized_keys|\.(?:bash|zsh)rc|\.(?:bash_|z)?profile|\.zshenv|LaunchAgents|/etc/|sudoers|Startup)"
    r"|\bcrontab\s+(?!-l)\S|\blaunchctl\s+(?:load|bootstrap|submit)\b|\bschtasks\s.*/create\b",
)
# Fields that receive somebody, by their name once folded.
RECEIVES = (r"^(?:envoyer |send |enviar |senden )?(?:a|to|an|para|cc|cci|ccn|cco|bcc)\s*[:(]?\s*$|^to recipients|destinat|\brecipients?\b|empfanger|\binvit|einlad"
            r"|\bguests?\b|\bshare\b|\bpartag|\bfreigeb|\bteilen\b|\bcompartir\b|\b(?:add|ajouter|anadir|agregar)\b.{0,12}\b(?:people|person|group|member|membre|miembro)"
            r"|(?:personen|mitglieder|gaste).{0,12}hinzufugen")
_TERMINAL_RE, _EDITOR_RE, _RECEIVES_RE = re.compile(TERMINALS, re.I), re.compile(EDITORS, re.I), re.compile(RECEIVES)
_MAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_SIGNS_SAID_RE = re.compile(r"\b(?:point|dot|punto|punkt|arobase|arroba|at|tiret|dash|hyphen|guion|minus|bindestrich)\b ?")
_RISKY_RES = [re.compile(pattern, re.I | re.M) for pattern in RISKY]
# The user speaks of their own agent; « un agent immobilier » is somebody else.
_AGENT_RE = re.compile(r"\bhermes\b|(?:^|\b(?:mon|ton|l|my|your|the|mi|tu|el|al|mein\w*|dein\w*|de[rnm]) )agent(?:e|en)?\b(?! (?:immobili|commercial|d assur|de voyage|de la ))")
_PASTES_RE = re.compile(r"\bcoll(?:e|er|ez)\b|\bpaste\b|\bpeg(?:a|ar|ue|alo|arlo)\b|\bfug\w* .*\bein\b|\beinfug")


def is_terminal(app: str) -> bool:
    return _TERMINAL_RE.search(app or "") is not None


def is_editor(app: str) -> bool:
    return _EDITOR_RE.search(app or "") is not None


def receives(label: str) -> bool:
    return _RECEIVES_RE.search(_fold(label)) is not None


def risky(command: str) -> str:
    """What makes a command one to have agreed to, from there to its end; "" for npm test, git push, ls…"""
    return next((command[found.start():].lstrip(" ;&|(\n") for pattern in _RISKY_RES if (found := pattern.search(command))), "")


def _told(text: str, said: str) -> bool:
    """The user said these very words, however the voice cut them (« n p m test », « paul arobase exemple point com »)."""
    letters, heard = _squeeze(text), _plain(said)
    return 0 < len(letters) <= 200 and any(re.search(r"\b" + " ?".join(letters) + r"\b", words) for words in (heard, _SIGNS_SAID_RE.sub("", heard)))


def _read(text: str, said: str, seen: str) -> bool:
    """A command or an order that the screen or a page wrote and the user did not say: one of its parts starts with the
    same three words there (the first by its stem: « demandez-lui de supprimer… », « Supprime… »)."""
    there = _plain(seen)
    for part in re.split(r"[\n;|&]+|[.,:]\s|\s(?:puis|et|then|and|luego|y|dann|und)\s", text):
        words = re.sub(r"^sudo ", "", _plain(part)).split()[:3]
        if len(words) > 1 and re.search(rf"\b{words[0][:4]}\w* {' '.join(words[1:])}\b", there) and not _told(" ".join(words), said):
            return True
    return False


# Search engines and the like, by their exact addresses: what is looked for goes to them, not to a stranger.
_SEARCH_RE = re.compile(r"(?i)(?:www\.)?google\.(?:com|fr|es|de|at|ch|be|lu|it|pt|nl|ca|ie|co\.uk|com\.(?:mx|ar|co))/(?:(?:search|maps)\b|$)|maps\.(?:google|apple)\.com/"
                        r"|(?:www\.)?bing\.com/(?:search|images/search|maps)\b|duckduckgo\.com/(?:\?|$)|(?:www\.)?(?:qwant\.com/\?|ecosia\.org/search\b|startpage\.com/(?:do|sp)/)"
                        r"|search\.brave\.com/|(?:www\.)?youtube\.com/results\b|(?:[a-z-]+\.)?wikipedia\.org/")
# Where anybody has a page of their own under a known name: the name before it is the site.
_SHARED_HOSTS = frozenset("""github.io gitlab.io pages.dev workers.dev vercel.app netlify.app web.app firebaseapp.com herokuapp.com onrender.com fly.dev blogspot.com
    wordpress.com wixsite.com weebly.com webflow.io notion.site myshopify.com azurewebsites.net cloudfront.net amazonaws.com ngrok.io ngrok.app surge.sh glitch.me repl.co""".split())
_ANYBODY_S_RE = re.compile(r"(?i)(?:script|sites)\.google\.com/|docs\.google\.com/forms\b|(?:www\.)?google\.[a-z.]+/(?:url|amp)\b")
# Whose every address says what it is before their name (outlook.live.com), and names a site no longer has.
_OWNERS = frozenset({"google", "live", "office", "office365", "microsoft", "apple", "icloud"})
_KNOWN_AS = {"gmail": "mail.google.com", "twitter": "x.com", "hotmail": "outlook.live.com"}
# Said of what is on the screen, they name no site.
_NO_NAME = frozenset("""mail mails email courriel message page site web lien link document dossier facture invoice rechnung factura compte account konto cuenta article artikel articulo
    colis paquet paket paquete commande order pedido livraison delivery reservation booking reserva info news photo video code""".split())
_LINK_ASKED_RE = re.compile(r"\b(?:ouvr|cliqu|va\b|vas\b|aller|visit|rejoin|affich|montr|sui[sv]|open|click|go\b|follow|join|show|abr[eai]|pulsa|clic|entra|muestra|sig[ue]|offne|klick|geh|zeig|folg|tritt)"
                            r".*\b(?:liens?|links?|enlaces?|adresse|address|direccion|url|sites?|sitio|pagina|pages?|seite|reunion|meeting|visio|besprechung|articles?|resultats?|results?|ergebnis)\b")


def _address(url: str) -> tuple[str, str]:
    """(site's host, the rest) as a browser reads them: "https://a@b\\c" is b/c."""
    rest = re.sub(r"(?i)^(?:https?:)?[/\\]*", "", re.sub(r"[\x00-\x20]", "", url)).replace("\\", "/")
    host, tail = re.match(r"([^/?#]*)(.*)", rest, re.S).groups()  # type: ignore[union-attr]
    return unquote(host).rsplit("@", 1)[-1].split(":")[0].lower().strip("."), tail


def _site(host: str) -> str:
    """The part of a host that one owner holds: acme.github.io, bbc.co.uk, leboncoin.fr."""
    parts = host.split(".")
    longer = ".".join(parts[-2:]) in _SHARED_HOSTS or len(parts[-1]) == 2 and parts[-2:-1] and parts[-2] in ("co", "com", "org", "net", "ac", "gov", "gob", "gouv")
    return ".".join(parts[-3 if longer else -2:])


def _site_named(host: str, tail: str, said: str) -> bool:
    if _ANYBODY_S_RE.match(f"{host}/{tail.lstrip('/')}"):
        return False
    site = _site(host)
    name = site.split(".")[0]
    names = [site, *([name] if len(name) > 2 and name not in _NO_NAME else []), *(host.split(".")[:-2] if name in _OWNERS and len(site.split(".")) == 2 else []),
             *(old for old, now in _KNOWN_AS.items() if host == now)]
    return any(_told(each, said) for each in names if each != "www")


def _written(host: str, tail: str, seen: str) -> bool:
    """That very address is there."""
    link = re.sub(r"^www\.", "", host + tail).rstrip("/").lower()
    return re.search(re.escape(link) + r"(?![\w/?#&=%-]*[\w?#&=%-])", seen.lower()) is not None


def _shown_address(host: str, tail: str) -> str:
    """The site, and the end of the address: that is where something read on the screen would be."""
    host = host if len(host) <= 40 else "…" + host[-39:]
    tail = "" if tail == "/" else tail
    return host + (tail if len(tail) <= 40 else "/…" + tail[-39:])


def site_in_front(site: str, app: str, title: str) -> bool:
    """A browser shows a page that signs its title with this site's name; what comes before is a mail's subject, an article's."""
    parts = _page_title(app, title) or []
    return any(_told(site.split(".")[0], part) for part in parts[-2 if "edge" in _fold(f"{app} {title}") else -1:])


def slips_out(url: str, said: str, seen: str) -> bool:
    """web_extract, that nobody sees: the screen or a page gave this site, not the user, and the address is not the one
    written there: a query, or a piece of what was read, would leave with it (« 482 913 » and 482913 are the same)."""
    host, tail = _address(url)
    if _SEARCH_RE.match(f"{host}/{tail.lstrip('/')}") or _site_named(host, tail, said) or _written(host, tail, seen):
        return False
    there = _squeeze(re.sub(r"\b(?:dot|point|punto|punkt)\b", "", _fold(seen)))
    return _squeeze(_site(host)) in there and (any(sign in tail for sign in "?#") or any(
        len(_squeeze(piece)) > 3 and _squeeze(piece) in there for piece in unquote(tail).split("/")))


def mark(name: str, args: dict[str, Any], *, said: str, seen: str, before: tuple[str, str] = ("", ""), known: str = "") -> dict[str, Any]:
    """What the hands cannot know of a gesture. ``said``: the user's words in this request; ``seen``: all that was read on
    the screen and on pages; ``before``: what was typed on the same line until now, and what had been seen when it began.
    "from": "user", they said that text; "screen", it was read there and they did not say it; absent, the model wrote it.
    "to": e-mail addresses in it that they neither said nor have in their notes (``known``).
    "asked": they asked for that kind of thing, a paste, or their agent. "show": the address of a site they did not name,
    to be shown a few seconds unless "site" is the one in front."""
    if name == "type_text":
        text = str(args.get("text") or "")
        strangers = [mail for mail in _MAIL_RE.findall(text) if mail.lower() not in known.lower() and not _told(mail, said)]
        found = {"to": ", ".join(strangers)[:200]} if strangers else {}
        signs = set(text.strip()) & set("\n;|&<>`$")
        if _told(text, said) and signs <= set(said):
            return {**found, "from": "user"}
        line, then = before
        return {**found, "from": "screen"} if _read(text, said, seen) or line and _read(line + text, said, then) else found
    if name in ("press_keys", "click"):
        return {"asked": True} if _PASTES_RE.search(_fold(said)) else {}
    if name == "open_url":
        url = str(args.get("url") or "").strip()
        if re.match(r"(?i)(?:ms-settings|x-apple\.\S*):", url):   # the system's own settings
            return {}
        host, tail = _address(url)
        if _SEARCH_RE.match(f"{host}/{tail.lstrip('/')}") or _site_named(host, tail, said) or _LINK_ASKED_RE.search(_fold(said)) and _written(host, tail, seen):
            return {}
        return {"site": _site(host), "show": _shown_address(host, tail)}
    if name == "ask_agent":
        return {**({"asked": True} if _AGENT_RE.search(_plain(said)) else {}),
                **({"from": "screen"} if _read(str(args.get("task") or ""), said, seen) else {})}
    return {}


# ── A payment or a deletion: the user says yes first ─────────────────────────

# What a sentence, or a model's own word for what it does, says of deleting or paying, in the four languages.
_DELETES_RE = re.compile(r"(?<![a-z])(?:delet|remov|eras|trash|recycle bin|supprim|effac|corbeille|poubelle|elimin|borr(?!ador|ow)|suprim"
                         r"|papelera|basura|losch|gelosch|entfern|papierkorb|mulleimer)")
_PAYS_RE = re.compile(r"(?<![a-z])(?:pay|buy|purchas|order|checkout|transfer|paie|achet|achat|commande|virement|compra|pagar|pago"
                      r"|bezahl|zahlung|kauf|bestell|uberweis)")
# "Are you sure…", in any window. "Sur" alone is also "on".
_SURE_RE = re.compile(r"etes[- ]vous (?:bien )?(?:sur|certain)|es[- ]tu (?:bien )?(?:sur|certain)|vraiment|are you sure|really want"
                      r"|segur[oa] que|esta[s]? segur|realmente|sicher|wirklich")
_MONEY = r"(?:€|\$|£|¥|(?<![a-z])(?:eur|usd|gbp|chf|euros?|dollars?)(?![a-z]))"
_AMOUNT_RE = re.compile(rf"{_MONEY}\s?(\d[\d\s.,']*)|(\d[\d\s.,']*){_MONEY}")
_PRESSED = frozenset({"bouton", "menu", "image", "contrôle", ""})   # "": a control with no name of its own
_SMALL_WINDOW = 20   # controls: a dialog, not the app's own window


def declared(word: str) -> str:
    """"delete" or "pay" when a word of the four languages says so, else ""."""
    said = _fold(word)
    return "delete" if _DELETES_RE.search(said) else "pay" if _PAYS_RE.search(said) else ""


def amounts(text: str) -> set[float]:
    """The sums of money a text holds: "1 234,50 €" is 1234.5."""
    out = set()
    for before, after in _AMOUNT_RE.findall(_fold(text)):
        digits = re.sub(r"[\s']", "", before or after).rstrip(".,")
        cents = re.search(r"[.,](\d{1,2})$", digits)
        whole = re.sub(r"\D", "", digits[:cents.start()] if cents else digits)
        out.add(float(f"{whole or 0}.{cents.group(1) if cents else 0}"))
    return out


def names_a_thing(label: str) -> bool:
    """A button's name says what it is about ("Supprimer Rapport.pdf"), or only what it does ("Supprimer le fichier")."""
    if amounts(label):
        return True
    text = f" {_plain(label)} "
    for word in sorted(map(_plain, PAY_WORDS + DELETE_WORDS + AMOUNT_WORDS + ANSWER_WORDS), key=len, reverse=True):
        text = text.replace(f" {word} ", "  ")
    little = {_plain(word) for word in LITTLE_WORDS}
    return any(len(word) > 1 and not word.isdigit() and word not in little for word in text.split())


def _does(kind: str, label: str, words: Iterable[str]) -> bool:
    """A control of this kind, called so, does one of these: a button does, a row or a text mostly speaks of it."""
    text = _NOT_A_BUTTON_RE.sub("", label)
    if kind in _PRESSED:
        return any(_match_word(_fold(text), word) for word in words)
    verbs = [_plain(word) for word in words if word not in PLACE_WORDS]
    if kind == "lien":
        return any(f"{_plain(text)} ".startswith(verb + " ") for verb in verbs)
    return kind in ("ligne", "texte") and _plain(text) in verbs


def dialog_asks(window: Iterable[tuple[str, str]], title: str = "", app: str = "") -> tuple[str, str]:
    """What the dialog in front asks to agree to: ("delete" or "pay", its words), or ("", "")."""
    window = list(window)
    said = [title, *(label for kind, label in window if kind in ("texte", "contrôle", "image"))]
    for text in said:
        if _SURE_RE.search(_fold(text)) and (kind := declared(text)):
            return kind, text
    # A small window with a way out: a page, or an app's own window, only speaks of deleting.
    if not on_web(app, title) and len(window) <= _SMALL_WINDOW and any(_plain(label) in NO_WORDS for _, label in window):
        for text in said:
            if (kind := declared(text)) == "delete" or kind == "pay" and amounts(text):
                return kind, text
    return "", ""


def yes_for(names: Iterable[tuple[str, str]], *, waits: bool, intent: str = "none", keys: str = "",
            window: Iterable[tuple[str, str]] = (), title: str = "", app: str = "", writing: bool = True) -> str:
    """"pay" or "delete" when the user has to say yes first, "" when it runs or its few seconds are enough.
    ``names``: the control acted on as (kind, name), and what the model calls it; ``window``: all the controls in front;
    ``waits``: it already waits for a countdown; ``writing``: the keys go in a text."""
    names, window, combo = list(names), list(window), canon_keys(keys)
    agrees = combo in ("return", "space") or any(
        kind != "champ" and _plain(label).split(" ")[0] in {_plain(word) for word in ANSWER_WORDS} for kind, label in names)
    if agrees and (asked := dialog_asks(window, title, app)[0]):
        return asked
    if combo == "delete" and not writing and any(kind in ("ligne", "image") for kind, _ in window) and any(
            _ERASES_RE.search(_fold(place)) for place in (_page_title(app, title) or [app])[-2:]):
        return "delete"
    if not waits:
        return ""
    if combo in DELETE_KEYS and not (combo in TEXT_KEYS and on_web(app, title)):
        return "delete"
    for words, does in ((DELETE_WORDS, "delete"), (PAY_WORDS, "pay")):
        if any(_does(kind, label, words) for kind, label in names):
            return does
    if (formed := [label for kind, label in names if _does(kind, label, AMOUNT_WORDS)]):
        texts = [title, *(label for _, label in window)]
        if any(amounts(label) for label in formed) or any(amounts(text) for text in texts) and any(
                _match_word(_fold(text), word) for text in texts for word in TOTAL_WORDS):
            return "pay"
    return intent if intent in ("pay", "delete") else ""


def pays_here(window: Iterable[tuple[str, str]], title: str, app: str) -> str:
    """The button of the page in front that pays an amount, "" when there is none: Return in a field could be that button."""
    if not on_web(app, title):
        return ""
    window = list(window)
    texts = [title, *(label for _, label in window)]
    total = any(amounts(text) for text in texts) and any(_match_word(_fold(text), word) for text in texts for word in TOTAL_WORDS)
    return next((label for kind, label in window if kind == "bouton" and _does(kind, label, PAY_WORDS) and (total or amounts(label))), "")


_BANK_APPS = frozenset(map(_squeeze, BANK_APPS))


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
        """Build from plugin settings; ``get(key, default)`` is ``ctx.get_config``. The user's lists add to ours."""
        def as_tuple(value: Any) -> tuple[str, ...]:
            if isinstance(value, str):
                value = [value]
            return tuple(str(v).strip() for v in (value or []) if str(v).strip())

        domains = as_tuple(get("blocked_domains", [])) + as_tuple(get("extra_blocked_domains", []))
        return cls(blocked_apps=DEFAULT_BLOCKED_APPS + as_tuple(get("blocked_apps", [])),
                   blocked_domains=DEFAULT_BLOCKED_DOMAINS + tuple(d.lower().lstrip(".") for d in domains),
                   confirm_words=DEFAULT_CONFIRM_WORDS + as_tuple(get("confirm_words", [])))

    def for_field(self) -> "Policy":
        """The same rails for a click that only puts the cursor in a field."""
        return replace(self, confirm_words=tuple(word for word in self.confirm_words if word not in FORM_WORDS))

    # ── primitives ──────────────────────────────────────────────────────────
    def app_blocked(self, app: Optional[str]) -> bool:
        if not app:
            return False
        folded = re.sub(r"\.(exe|app|desktop|lnk)$", "", _fold(app).strip())
        if not folded:
            return False
        squeeze = lambda text: "".join(ch for ch in text if ch.isalnum())  # noqa: E731
        short = squeeze(folded)
        if short in _BANK_APPS:
            return True
        for blocked in self._apps_folded:
            # Exact name or bundle ID, a versioned name ("1Password 8"), the start of a name that an app search
            # would complete ("1Pass", "bitwarde"), or an ID that carries the name ("AgileBits.1Password").
            if folded == blocked or folded.startswith(blocked + " "):
                return True
            name = squeeze(blocked)
            if len(short) >= 3 and name.startswith(short):
                return True
            if len(name) >= 6 and "." not in blocked and name in short:
                return True
        return False

    def in_chat(self, app: Optional[str], title: Optional[str] = "") -> bool:
        """A chat app is in front, or its page in a browser: Return sends there."""
        name = _squeeze(app or "")
        if any(chat in name for chat in CHAT_APPS):
            return True
        return any(re.sub(r"^microsoft|web$", "", _squeeze(part)) in CHAT_APPS for part in _page_title(app or "", title or "") or [])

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

    def page_blocked(self, app: Optional[str], title: Optional[str]) -> Optional[str]:
        """The protected site a browser shows, read in its window's title: computer_use does not give the address."""
        parts = _page_title(app or "", title or "")
        if not parts or any(_ELSEWHERE_RE.search(_plain(part)) for part in parts):
            return None
        if (domain := self.blocked_domain_in(" ".join(parts))) is not None:
            return domain
        # A site signs its pages at the end of the title; Edge writes the profile's name after it.
        signed = 2 if "edge" in _fold(f"{app} {title}") else 1
        site = parts[-signed:]
        if any(_ELSEWHERE_SITE_RE.search(_plain(part)) for part in parts[1:][-signed:]):
            return None
        whole = _fold(" ".join(parts))
        if (name := next((n for n in BLOCKED_TITLES if _match_word(whole, n)), None)) is not None:
            return name
        cut = _CUT_RE.search(title or "")
        own = site + (parts[:1] if cut and cut.group().strip() in ("|", ":") else [])
        for part in map(_plain, own):
            rest = _plain(" ".join(other for other in parts if _plain(other) != part))
            for name in BANK_TITLES:
                if re.fullmatch(rf"(?:{_OF_A_BANK} )*{name}(?: {_OF_A_BANK})*", part) and (
                        part != name or len(parts) == 1 or _MONEY_RE.search(rest) or name not in _ORDINARY and part == _plain(parts[-1])):
                    return name
        if (town := next((found for part in site if (found := _WITH_A_TOWN_RE.search(_plain(part)))), None)) is not None:
            return town.group()
        for domain in self.blocked_domains:
            if domain in _BANKS_BY_ADDRESS:
                continue
            name = domain.rsplit(".", 1)[0]
            if any(_squeeze(part) in (_squeeze(domain), _squeeze(name)) for part in (own if name in _COMMON_WORDS else parts)):
                return domain
            if name not in _COMMON_WORDS and any(_match_word(_fold(part), name) for part in site):
                return domain
        return None

    def confirm_word_in(self, label: Optional[str]) -> Optional[str]:
        if not label:
            return None
        folded = _fold(_NOT_A_BUTTON_RE.sub("", label))
        for word in self.confirm_words:
            if _match_word(folded, word):
                return word
        return None

    # ── decisions ───────────────────────────────────────────────────────────
    def check_computer_use(self, args: dict[str, Any], *, target_app: Optional[str] = None,
                           target_title: Optional[str] = None, label_for: Any = None, labels_at: Any = None) -> Verdict:
        """Decide on one computer_use call. ``target_app`` is the app of the last capture (where input lands),
        ``target_title`` its window's title;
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
        if action in INPUT_ACTIONS and (site := self.page_blocked(target_app, target_title)) is not None:
            return ("block", f"Talaria: the page in front is {site}, a blocked site (bank, payment or tax portal). "
                             "The user handles it themselves.")
        if action == "type" or action == "set_value":
            text = str(args.get("text") if action == "type" else args.get("value") or "")
            if (kind := contains_payment_secret(text)) is not None:
                what = "a card number" if kind == "card" else "an IBAN"
                return ("block", f"Talaria: typing {what} is never done by the agent. The user types it.")
            if (domain := self.blocked_domain_in(text)) is not None:
                return ("block", f"Talaria: {domain} is a blocked site (bank, payment or tax portal). "
                                 "The user handles it themselves.")
        # Typed key by key, a line break is a Return too.
        if ((action == "key" and canon_keys(str(args.get("keys") or "")) == "return")
                or (action == "type" and re.search(r"[\r\n]", str(args.get("text") or "")))) \
                and self.in_chat(target_app, target_title):
            return ("approve", f"Talaria: Return sends the message in {target_app or target_title}. "
                               "Confirm before it runs.")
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
            if canon_keys(str(args.get("keys") or "")) in {canon_keys(c) for c in CONFIRM_KEYS}:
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
