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
              r"|welcome|your|accounts?|secure|privatkunden|particulares|empresas|credit|union|cards?|consumer|ag|plc|group)")
_MONEY_RE = re.compile(r"\bbank(?:s|ing)?\b|\bbanques?\b|\bbanca\b|money|\bcards?\b|\bcredit\b|\bcomptes?\b(?! rendu)|\baccounts?\b|konto|cuenta|log ?in\b|sign in|anmeld|acceso|\bpay|\bsede\b")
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
    "hacer pedido", "tramitar pedido", "finalizar compra", "finalizar la compra",
    "finalizar pedido", "finalizar el pedido", "realizar compra", "realizar la compra", "eliminar", "borrar", "suprimir",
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
    "accepte les termes", "accepter les termes",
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
    "hacer pedido", "tramitar pedido", "finalizar compra", "finalizar la compra", "finalizar pedido", "finalizar el pedido",
    "realizar compra", "realizar la compra", "bezahlen", "jetzt zahlen", "paypal zahlen",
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
# A shop's last button, that no word above names. Only a button's: a link or a menu called so opens the shop's page.
ORDER_WORDS: tuple[str, ...] = (
    "place your order", "place my order", "place the order", "order now", "submit order", "submit your order", "submit my order",
    "complete order", "complete your order", "complete my order", "confirm order", "confirm your order", "confirm my order",
    "passer commande", "passer ma commande", "passer votre commande", "finaliser la commande", "finaliser ma commande",
    "finaliser votre commande", "finaliser l'achat", "finaliser mon achat", "finaliser votre achat", "valider la commande",
    "valider ma commande", "valider votre commande", "confirmer la commande", "confirmer ma commande", "confirmer votre commande",
    "terminer la commande", "terminer ma commande",
    "realizar mi pedido", "realizar tu pedido", "realizar su pedido", "hacer el pedido", "hacer mi pedido", "tramitar el pedido",
    "tramitar mi pedido", "finalizar mi pedido", "finalizar tu pedido", "finalizar su pedido", "finalizar mi compra", "finalizar tu compra",
    "finalizar su compra", "confirmar pedido", "confirmar el pedido", "confirmar mi pedido", "confirmar compra", "confirmar la compra",
    "confirmar mi compra", "completar pedido", "completar el pedido", "completar mi pedido", "completar compra", "completar la compra",
    "pedir ahora", "pide ahora", "compra ahora",
    "bestellung abschicken", "bestellung absenden", "bestellung senden", "bestellung bestätigen", "kauf bestätigen",
    "einkauf abschließen", "bestellvorgang abschließen",
)
# The bin, by its whole name: where something let go on it is deleted.
BIN_NAMES: tuple[str, ...] = (
    "corbeille", "poubelle", "éléments supprimés", "messages supprimés", "suppressions récentes",
    "trash", "bin", "recycle bin", "deleted items", "deleted messages", "recently deleted",
    "papelera", "papelera de reciclaje", "basura", "elementos eliminados", "mensajes eliminados", "eliminado",
    "papierkorb", "mülleimer", "gelöschte elemente", "gelöschte objekte", "zuletzt gelöscht",
)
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
    "avec", "pour", "sur", "with", "from", "for", "of", "on", "con", "para", "por", "mit", "von", "für",
)
# What only looks like one of these buttons: something still to be done ("Factures à valider"), a cookie panel's
# "Confirm my choices", an accounting entry ("Offene Posten"), the German "bin", "am": the English one is
# the whole name, or follows an English word. Taken out of the folded label first; the same on the Mac.
HARMLESS = (
    r"\ba (valider|confirmer|soumettre)\b|\b(por|pendientes? de) confirmar\b|(?<!\bum )\bzu bestatigen\b|\boffene[nr]? posten\b"
    r"|\b(confirm|confirmer|valider|confirmar)( (my|your|mes|ma|vos|les|la|mis|mi|tus|las))?( cookie)? (choices|choix|selection|seleccion|preferences|preferencias|cookies)\b"
    r"|\b(auswahl|praferenzen|einstellungen|cookies) bestatigen\b"
    r"|(?<!\bthe )(?<!\bto )(?<!\bempty )(?<!\brecycle )(?<!\bin )(?<!\byour )\bbin\b(?:(?=.*[^\W\d])|(?<=\w bin))"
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
          r"|^(?:mail|courrier|correo)\b|^evolution|^geary|^kmail|^(?:(?:org\.)?(?:google|microsoft|gnome)[ .-])?(?:ph|f)otos?(?:\.exe)?$|^shotwell|^digikam|google drive|onedrive|dropbox")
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
    *held, key = canon_keys(keys).split("+")
    return key.replace("_", "") in ("return", "kpenter", "numenter", "numpadenter") or "ctrl" in held and key in ("j", "m")


def may_run(keys: str) -> bool:
    """In a terminal these keys may run the line as Return does (Ctrl+O, Alt+A), or hand it to another program (Ctrl+X)."""
    *held, key = canon_keys(keys).split("+")
    return "cmd" not in held and len(key) == 1 and ("ctrl" in held and key in "jmox" or "alt" in held and key.isalpha() and key not in "bdf")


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


# ── What never leaves this computer: cards, IBANs, keys, passwords ───────────
# Covered at the exits only (a model, a voice, a journal, a trace); inside, a name stays whole. The same rules as Mask.swift,
# held together by tests/secrets.json. Nothing to do with contains_payment_secret, which stops what is typed.
MARK = "[masqué]"
_GAP = "[ \\t\\r\\n.\\-\u00a0\u2000-\u200b\u200e\u202f\u2060\u2010-\u2013]"   # up to three of them between two groups
_NEXT_RE, _FIGURES_RE = re.compile(_GAP + "{1,3}"), re.compile(r"\d+")
_COUNTRY_RE = re.compile(rf"(?:(?<![A-Za-z0-9])|(?<=(?i:iban)))(?=([A-Za-z]{{2}}{_GAP}?\d{{2}}(?:{_GAP}{{0,3}}[A-Za-z0-9]){{11,30}}))")
_IBAN_SIZES = "AD24AE23AL28AT20AZ28BA20BE16BG22BH22BR29BY28CH21CR22CY28CZ24DE22DK18DO28EE20EG29ES24FI18FO18FR27GB22GE22GI23GL18GR27GT28HR21HU28IE22IL23IQ23" \
              "IS26IT27JO30KW30KZ20LB28LC32LI21LT20LU20LV21MC27MD24ME22MK19MR27MT31MU30NL18NO15PK24PL28PS29PT25QA29RO24RS22SA24SE24SI19SK24SM27ST25SV28TL23TN24TR26UA29VA22VG24XK20"
_IBAN_SIZE = {_IBAN_SIZES[i:i + 2]: int(_IBAN_SIZES[i + 2:i + 4]) for i in range(0, len(_IBAN_SIZES), 4)}
_CARD_GROUPS = {(4, 4, 4, 4), (4, 6, 5), (4, 6, 4), (4, 4, 4, 3), (4, 4, 4, 4, 3)}
_CARD_WORD_RE = re.compile(r"(?i)cart[ea]|card|karte|tarjeta|diners|visa|cb\b")
_W = r"[A-Za-z0-9_\-]"
_KEYS_RE = re.compile("(?<![A-Za-z0-9])(?:" + "|".join((
    rf"sk-(?={_W}*\d){_W}{{16,}}", r"(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}", r"gh[pousr]_[A-Za-z0-9]{30,}", r"github_pat_\w{30,}", rf"glpat-{_W}{{20,}}",
    r"xox[abeprs]-[A-Za-z0-9\-]{10,}", r"(?:AKIA|ASIA)[A-Z0-9]{16}", rf"AIza{_W}{{30,}}", r"AQ\.[\w\-.]{16,}", rf"ya29\.{_W}{{20,}}", r"eyJ[\w\-]{10,}\.[\w\-.]{10,}",
    rf"SG\.{_W}{{16,}}\.{_W}{{16,}}", r"hf_[A-Za-z0-9]{30,}", r"npm_[A-Za-z0-9]{30,}", rf"pypi-{_W}{{40,}}", r"xkeysib-[A-Za-z0-9\-]{40,}", r"whsec_[A-Za-z0-9+/=]{20,}",
    r"gsk_[A-Za-z0-9]{20,}", rf"GOCSPX-{_W}{{16,}}", r"shp(?:at|ca|ss|pa)_[a-fA-F0-9]{24,}", rf"\d{{8,10}}:AA{_W}{{30,}}")) + ")"
    r"|(?<=[Bb]earer )[\w\-.=+/]{16,}|(?<=[Bb]asic )(?![A-Z]?[a-z]+(?:/[A-Z]?[a-z]+)*(?![A-Za-z0-9+/=]))[A-Za-z0-9+/]{12,}={0,2}|(?<=://)[^/\s:@]+:[^/\s@]+(?=@)|(?<=hooks\.slack\.com/services/)[^\s\"'«»]{20,}")
# What is written after a name that says key or password, in a text or in a line of the list (« champ «Mot de passe» = «…» »).
_NAMED_RE = re.compile(r"(?i)(?:secret|token|api[ _\-]?key|cl[ée] api|clave api|api-schl[üu]ssel|(?:secret|private|encryption|signing|account|access|master)[ _\-]?key(?:_id|_base)?)[\"'»]?\s*[:=]\s*[\"'«]?([^\s\"'«»]{16,})")
_PASSWORD_RE = re.compile(r"(?i)(?:mot de passe|\bmdp|pass(?:word|wd|phrase|wort)|(?:\b|_)pass(?=\s*=)|\bpwd|contrase[ñn]a|kennwort)[^:=\n]{0,20}[:=]\s*[\"'«]?([^\s\"'«»]{4,})")
_ODD_RE = re.compile(r"\d|[^\w\-'’.,…•●*]")   # else a word: « obligatoire », « contactez-nous », or the dots of a password's field
_TANGLE_RE = re.compile(r"(?<![A-Za-z0-9+/=_\-])[A-Za-z0-9+/=_\-]{40,}")
_PEM_RE = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)")
_EDGE_RE = re.compile(rf"(?:(?<![A-Za-z0-9])[A-Za-z]{{2}}{_GAP}?\d{{2}}(?:{_GAP}{{0,3}}[A-Za-z0-9]){{4,}}|(?<!\d)\d(?:{_GAP}{{0,3}}\d){{5,18}}"
                      r"|(?<![A-Za-z0-9])(?:sk[-_]|gh[pousr]_|github_pat_|glpat-|xox|AKIA|ASIA|AIza|ya29|eyJ|SG\.|hf_|npm_|pypi-|gsk_|GOCSPX-|shp)[\w\-.]*)(?=\W{0,3}$)")
_FOUR_RE = re.compile(r"\s*\d{4}\s*")


def _issuer(digits: str) -> bool:
    """The first figures of a card, for its length."""
    n, two, three, four = len(digits), int(digits[:2]), int(digits[:3]), int(digits[:4])
    if n in (13, 19):
        return digits[0] == "4" or n == 19 and two in (62, 65)
    if n == 14:
        return two in (36, 38) or 300 <= three <= 305
    if n == 15:
        return two in (34, 37)
    return n == 16 and (digits[0] == "4" or 51 <= two <= 55 or 2221 <= four <= 2720 or four in (6011, 6304) or two in (62, 65, 67)
                        or 644 <= three <= 649 or 3528 <= four <= 3589 or 2200 <= four <= 2204)


def _tangled(word: str) -> bool:
    """Letters and figures that change places many times: a key, not a path nor a name."""
    kinds = [ch.isdigit() for ch in word if ch.isalnum()]
    return any(ch.islower() for ch in word) and any(ch.isupper() for ch in word) and sum(a != b for a, b in zip(kinds, kinds[1:])) >= 6 \
        and max(map(len, word.split("/"))) >= 20


def _cards(text: str) -> list[tuple[int, int]]:
    """Whole groups of figures only: « 2 4242… » is an amount and something else."""
    groups = [m.span() for m in _FIGURES_RE.finditer(text)]
    linked = [i > 0 and _NEXT_RE.fullmatch(text, groups[i - 1][1], groups[i][0]) is not None for i in range(len(groups))]
    four = [b - a == 4 for a, b in groups]

    def broken(a: int, b: int) -> bool:   # these two are not on the same line
        return re.search(r"[\r\n]", text[groups[a][0]:groups[b][1]]) is not None

    def row(a: int, b: int) -> tuple[int, int]:   # the groups of four that stand together around these, on their line if they have one
        low, high, over = a, b, broken(a, b)
        while low > 0 and linked[low] and four[low - 1] and (over or not broken(low - 1, low)):
            low -= 1
        while high + 1 < len(groups) and linked[high + 1] and four[high + 1] and (over or not broken(high, high + 1)):
            high += 1
        return low, high
    found, table, a = [], [], 0
    while a < len(groups):
        digits, sizes, end = "", [], None
        for b in range(a, len(groups)):
            if b > a and not linked[b]:
                break
            digits, sizes = digits + text[groups[b][0]:groups[b][1]], [*sizes, groups[b][1] - groups[b][0]]
            if len(digits) > 19:
                break
            alone = len(sizes) == 1
            shaped = alone or tuple(sizes) in _CARD_GROUPS or sizes == [8, 8] and not broken(a, b) or len(sizes) > 3 and set(sizes) == {1}
            if len(digits) < 13 or not shaped or not _issuer(digits) or not _luhn_ok(digits):
                continue
            if len(digits) == 14 and alone and not _CARD_WORD_RE.search(text[max(0, groups[a][0] - 30):groups[a][0]]):
                continue   # a SIRET is made the same way
            end = b
            break
        if end is None:
            a += 1
            continue
        low, high = row(a, end)
        if set(sizes) == {4} and high - low > 4:
            table.append((a, end, low, high))
        else:
            found.append((groups[a][0], groups[end][1]))
        a = end + 1
    # More than five groups of four together: a table's row, where one in ten looks like a card, unless cards make half of it.
    return found + [(groups[a][0], groups[b][1]) for a, b, low, high in table if 8 * sum(low <= c and d <= high for c, d, *_ in table) > high - low]


def _hidden(text: str) -> list[tuple[int, int]]:
    """Where a card, an IBAN, a key or a password is written in this text."""
    found = _cards(text)
    for m in _COUNTRY_RE.finditer(text):
        run = m.group(1)
        signs, size = [i for i, ch in enumerate(run) if ch.isalnum()], _IBAN_SIZE.get(run[:2].upper(), 99)
        if len(signs) >= size and _iban_ok(run[:signs[size - 1] + 1]):
            found.append((m.start(1), m.start(1) + signs[size - 1] + 1))
    found += [m.span() for rule in (_KEYS_RE, _PEM_RE) for m in rule.finditer(text)]
    found += [m.span(1) for m in _NAMED_RE.finditer(text) if any(ch.isdigit() for ch in m.group(1))]
    found += [m.span(1) for m in _PASSWORD_RE.finditer(text) if _ODD_RE.search(m.group(1))]
    for m in _TANGLE_RE.finditer(text):
        word = text[text.rfind(" ", 0, m.start()) + 1:m.end()]
        if _tangled(m.group()) and not re.search(r"://|www\.|\.[a-z]{2,6}/", word):
            found.append(m.span())
    for m in re.finditer("…", text):   # a name shortened in a question, or by its own app
        found += _cut_open(text, max(0, m.start() - 130), m.start())
    return found


def _cut_open(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """A text cut short may end inside a number: what could be the beginning of one goes too."""
    if (m := _EDGE_RE.search(text, start, end)) is None:
        return []
    run = m.group()
    signs = "".join(ch for ch in run if ch.isalnum())
    if signs[0].isdigit():   # from one of its groups on, as a card begins: by fours, or eight figures and more in one block
        groups = [g.span() for g in _FIGURES_RE.finditer(text, m.start(), m.end())]
        for i, (a, b) in enumerate(groups):
            sizes, digits = [d - c for c, d in groups[i:]], re.sub(r"\D", "", text[a:m.end()])
            shaped = sizes[0] == 4 and len(digits) > 5 and (set(sizes[1:-1]) <= {4} or sizes[1] == 6) or len(sizes) == 1 and len(digits) > 7
            if shaped and text[a - 1:a] != "+" and any(_issuer(digits[:4].ljust(n, "0")) for n in (14, 15, 16)):
                return [(a, m.end())]
        return []
    if signs[:2].isalpha() and signs[2:4].isdigit() and "_" not in run[:5] and "-" not in run[:3]:   # a country, or a few words and an amount
        return [m.span()] if signs[:2].upper() in _IBAN_SIZE and sum(ch.isdigit() for ch in signs) * 2 >= len(signs) else []
    return [m.span()]


def _marked(text: str, places: Iterable[tuple[int, int]]) -> str:
    joined: list[tuple[int, int]] = []
    for a, b in sorted(places):
        if joined and a <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(b, joined[-1][1]))
        else:
            joined.append((a, b))
    for a, b in reversed(joined):
        text = text[:a] + MARK + text[b:]
    return text


def cover(text: str, limit: int = 0) -> str:
    """The text with « [masqué] » in place of each card, IBAN, key and password. ``limit``: the length at which it may have
    been cut (0: it is whole)."""
    return _marked(text, _hidden(text) + (_cut_open(text, 0, len(text)) if limit and len(text) >= limit else []))


def covered(value: Any) -> Any:
    """An answer with each of its texts covered."""
    if isinstance(value, str):
        return cover(value)
    if isinstance(value, (list, tuple)):
        return [covered(item) for item in value]
    return {key: covered(item) for key, item in value.items()} if isinstance(value, dict) else value


def cover_all(names: list[tuple[str, Any]], limit: int = 0) -> list[str]:
    """The names of a window's controls, covered together: a card can be written in four boxes, an IBAN over two lines.
    ``names``: each with its frame (x, y, width, height), or None."""
    hits: dict[int, list[tuple[int, int]]] = {}
    seen = []   # those that can hold a piece of a number
    for i, (text, box) in enumerate(names):
        if (found := _hidden(text) + (_cut_open(text, 0, len(text)) if limit and len(text) >= limit else [])):
            hits[i] = found
        if box and box[2] > 0 and any(ch.isdigit() for ch in text):
            seen.append((i, text, box))

    def together(chain: list[Any]) -> None:
        text, starts = "", []
        for _, label, _ in chain:
            text += " " if text else ""
            starts.append(len(text))
            text += label
        for a, b in _hidden(text):
            if re.fullmatch(r"\d{8}\D+\d{8}", text[a:b]):   # two numbers of eight, each in its control
                continue
            for (i, label, _), start in zip(chain, starts):
                first, last = max(a, start) - start, min(b, start + len(label)) - start
                if last > first:
                    hits.setdefault(i, []).append((first, last))

    def follows(a: Any, b: Any) -> bool:   # on the same row, near enough to go on
        return abs(a[1] + a[3] / 2 - b[1] - b[3] / 2) < min(a[3], b[3]) * .5 and -a[3] <= b[0] - a[0] - a[2] < 7 * a[3]

    def under(a: Any) -> Any:
        x, y, _, high = a[2]
        return next((b for b in seen if 0 <= b[2][1] - y - high + 2 < high * 1.2 and abs(b[2][0] - x) < high * 1.5), None)
    seen.sort(key=lambda one: one[2][0])
    led: set[int] = set()
    for k in range(len(seen)):
        if k in led:
            continue
        chain, at = [seen[k]], k
        while (after := next((j for j in range(at + 1, len(seen)) if follows(seen[at][2], seen[j][2])), None)) is not None:
            chain.append(seen[after])
            led.add(after)
            at = after
        if len(chain) == 4 or len(chain) > 1 and not all(_FOUR_RE.fullmatch(text) for _, text, _ in chain):   # else a sheet's row
            together(chain)
    goes_on = {below[0] for one in seen if _FOUR_RE.fullmatch(one[1]) and (below := under(one))}   # four figures just above it: a column
    for one in seen:
        chain = [one]
        while len(chain) < 5 and (below := under(chain[-1])):
            chain.append(below)
        for n in range(2, min(len(chain), 4) + 1):
            column = all(_FOUR_RE.fullmatch(text) for _, text, _ in chain[:n])
            if not column or n == 4 and one[0] not in goes_on and not (len(chain) > 4 and _FOUR_RE.fullmatch(chain[4][1])):
                together(chain[:n])
    return [_marked(text, hits.get(i, ())) for i, (text, _) in enumerate(names)]


def hosts_in(text: str) -> list[str]:
    """Every host-like token in free text or code (URLs, bare domains)."""
    # "https://user@paypal.com/" is paypal.com: the user part of an address is dropped (an e-mail stays an e-mail).
    return [m.group(1).lower().rstrip(".") for m in _HOST_RE.finditer(_USERINFO_RE.sub(r"\1", text or ""))]


def _match_word(label: str, word: str) -> bool:
    folded_word = _fold(word)
    if not folded_word:
        return False
    return re.search(r"(?<![a-z0-9])" + re.escape(folded_word) + r"(?![a-z0-9])", label) is not None


# ── What the user said, and what the screen or a page wrote ──────────────────
# Only the brain knows what was said and what was read; only the hands know which app is in front. mark() tells the first
# to the second, on the gesture itself. The Mac app gets the lists below with the others (commands._guard): plain regular
# expressions, read without case.

# Signs that show nothing, or show what follows the other way round.
UNSEEN = re.compile("[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ue000-\uf8ff\ufe00-\ufe0f\ufeff\uffa0"
                    "\ufff0-\ufffb\U0001d173-\U0001d17a\U000e0000-\U000e0fff\U000f0000-\U0010ffff]")
# Apps where a line that ends is a command that runs.
TERMINALS = (r"termina(?:l|tor)|konsole|xterm|rxvt|\bterm\b|iterm|\bwarp\b|kitty|alacritty|wezterm|ghostty|tilix|tilda|ptyxis|\bkgx\b"
             r"|gnome\.console|^console$|\bblack ?box\b|\bsakura\b|\bterminology\b|guake|yakuake|mintty|conemu|cmder|mobaxterm|termius|securecrt|putty|powershell|pwsh|conhost|openconsole|^git bash$|^command prompt$|^invite de commandes$|^eingabeaufforderung$|^s[ií]mbolo del sistema$"
             r"|^(?:cmd|foot|tabby|hyper|wt|st|rio|contour|bash|zsh|fish|nu|ssh|wsl|debian|ubuntu[\d. ]*(?:lts)?)(?:\.exe)?$")   # an old Windows console has the shell's name
# Code editors: a line that ends may be a command there too, and mostly is not.
_CODE = (r"^code(?:\.exe| - insiders|-oss|-insiders)?$|visual studio|vscod|codium|\bcursor\b|windsurf|\bzed\b|sublime|jetbrains|intellij|\bidea(?:64)?\b"
         r"|pycharm|webstorm|phpstorm|rubymine|goland|clion|\brider(?:64)?\b|android studio|studio64|xcode|emacs|\bg?n?vim\b|neovide|rstudio|eclipse")
# The same for another computer's screen, the file explorer's address bar, what starts any program. "": the app in front
# could not be read.
EDITORS = (_CODE + r"|^$|mstsc|msrdc|remote desktop|bureau à distance|escritorio remoto|remotedesktop|anydesk|teamviewer|parsec|rustdesk|remmina|\bvnc|vncviewer"
           r"|virtualbox|vmware|vmconnect|hyper-v|parallels|\butm\b|\bqemu|virt-(?:viewer|manager)|citrix|nomachine|screen sharing|partage d.écran"
           r"|^(?:file )?explorer(?:\.exe)?$|krunner|^(?:python[\d.]*|node)(?:\.exe)?$")
# Where a program's name can stand: at the start of a line, after ; & | ( or sudo, find's -exec, sh -c; its folder before it.
_AT = (r"(?:^|[\n;&|(`{]|\b(?:sudo|doas|xargs|env|nohup|then|do|command|exec|time|busybox|wsl|powershell|pwsh)(?:\.exe)?\s+(?:-\S+\s+(?:\w+\s+)??|\w+=\S+\s+)*|-exec(?:dir)?\s+"
       r"|\s(?:-c|/c|/k|-command)\s+[\"']?)"
       r"[ \t]*[\\\"']?(?:[^\s;&|\"'`()]*[/\\])?")
_GETS = r"\b(?:curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod)\b"
# What erases or formats, sends a file out, runs what was just downloaded, or hides what it runs.
RISKY: tuple[str, ...] = (
    _AT + r"(?:(?:rm|rmdir|unlink|shred|srm|rimraf|remove-item|ri|clear-content|clear-recyclebin|format-volume|mkfs\S*|wipefs|diskpart|mshta|regsvr32|rundll32|bitsadmin|scp|sftp)"
          r"(?:\.exe)?[\"']?\s+\S|format(?:\.com)?\s+\w:|dd\s.*\bof=|diskutil\s+(?:(?:apfs|cs)\s+)?(?:erase|partition|zero|secure|reformat|delete)|tmutil\s+delete|trash-(?:put|empty)\b|gio\s+trash\s"
          # "Del 3 al 5" and "del users[name]" are no files.
          r"|(?:del|erase|rd|trash)\s+(?:(?:/\w+\s+)+\S|[\"']?[^\s\[\]()]*(?:[\\/*:~]|\.\w)[^\s\[\]()]*(?=[\"'\s;&|)]|$)))",
    r"^[ \t]*(?::[ \t]*)?>[ \t]*[^\s>&]+\.\w+[ \t]*$",
    r"\bfind\b.*\s-delete\b|\brsync\b.*(?:--delete|\s[\w.@-]{2,}:)|\bdrop\s+(?:table|database|schema)\s|\bdelete\s+from\s+\S+\s*(?:where\b|;|$)|\btruncate\s+(?:table\s|-s)|\brobocopy\b.*\s/mir\b",
    r"\bgit\b.*\b(?:push\b.*\s(?:--force\S*|-f)(?:\s|$)|reset\s+--hard|clean\s+-\w*f|stash\s+(?:drop|clear)|checkout\s+--\s|restore\s+(?!--staged)\S)|\b(?:kubectl\s+delete|terraform\s+destroy|gh\s+repo\s+delete)\b"
    r"|\bdocker\s+(?:system|volume)\s+(?:prune|rm)\b|\breg\s+(?:add|delete|import)\s|\b(?:npm|yarn|pnpm|cargo)\s+publish\b|\btwine\s+upload\b",
    r"\bcurl\b.*\s(?:-T|--upload-file)\s|\bcurl\b.*\s(?:-d|-F|--data\S*|--form\S*|--json)[\s=]*[\"']?(?:[\w-]+=)?@|\s--data-urlencode\s+[\"\']?[\w-]+@|\s-infile\s|\s--(?:post|body)-file\b|\|\s*ssh\s|\b(?:ssh|mail|mailx|mutt|sendmail)\b.*<\s*\S|\|\s*nc(?:at)?\s|\bnc(?:at)?\s.*<|\bgh\s+gist\s+create|\brclone\s+(?:copy|sync|move)"
    r"|\baws\s+s3\s+(?:cp|sync|mv|rm)",
    _GETS + r".*(?:\$\(|`)|(?:\$\(|`|<\()\s*" + _GETS + r""
    r"|\bstart(?:-process)?\s+[\"\']?https?:\S+\.(?:exe|msi|bat|cmd|ps1|hta|vbs)\b|\bnpx\s+(?:-y|--yes)\b|\b(?:pnpm|yarn)\s+dlx\b|\b(?:bunx|uvx)\s|\bpipx\s+run\b"
    r"|\bhermes\b[^\n;|&]*\s(?:-q|--query|-z|--oneshot)\b|\bmv\b.*\.Trash\b",
    r"\|\s*(?:sudo\s+(?:-\S+\s+)*)?(?:[^\s|]*/)?(?:(?:(?:ba|z|da|k|fi)?sh|iex|invoke-expression|osascript|powershell|pwsh|cmd)(?:\.exe)?\b|(?:python[\d.]*|perl|ruby|node|php)\s*(?:$|-(?:\s|$)|[;&|\n)]))"
    r"|\biex\s*[(\"$]|invoke-expression\s|\b(?:powershell|pwsh)(?:\.exe)?\b.*\s[-/](?:e|ec|enc\w*|w|windowstyle)\s",
    r"\b(?:python[\d.]*|perl|ruby|node|php)\b.{0,60}?\s-[cer]\b.*(?:rmtree|remove|unlink|rmdir|rmSync|urlopen|urlretrieve|exec\(|system|subprocess)"
    r"|\bcertutil\b.*[-/](?:urlcache|decode|encode)|\bmsiexec\b.*https?:|\bosascript\b.*delete|\bdo\s?shell\s?script\b|\btell\s+app(?:lication)?\b[\s\S]{0,300}?\b(?:delete|empty(?:\s+the)?\s+trash)\b",
    r"(?:>|\btee\b(?:\s+-a)?)\s*\S*(?:\.ssh/|authorized_keys|\.(?:bash|zsh)rc|\.(?:bash_|z)?profile|\.zshenv|LaunchAgents|/etc/|sudoers|Startup)"
    r"|\bcrontab\s+(?!-l)\S|\blaunchctl\s+(?:load|bootstrap|submit)\b|\bschtasks\s.*/create\b",
    # Downloaded, then run, however far behind.
    _GETS + r"[\s\S]*?(?:;|&&|\n)\s*(?:sudo\s+)?(?:chmod\s|(?:ba|z)?sh\s|python[\d.]*\s|node\s|open\s|start(?:-process)?\s|source\s|&\s|\.?[\\/]|\.\s|~|\S*/|[\w-]+\.(?:exe|bat|cmd|msi|ps1)\b)",
)
LONG_COMMAND = 20_000   # characters: more is not looked through, it is asked about
# Fields that receive somebody, by their name once folded.
RECEIVES = (r"^(?:envoyer |send |enviar |senden )?(?:a|to|an|para|cc|cci|ccn|cco|bcc|kopie|blindkopie)\s*[:(]?\s*$|^to recipients|destinat|\brecipients?\b|empfanger|\binvit|einlad"
            r"|\bguests?\b|\bshare\b|\bpartag|\bfreigeb|\bteilen\b|\bcompartir\b|\b(?:add|ajouter|anadir|agregar)\b.{0,12}\b(?:people|person|group|member|membre|miembro)"
            r"|(?:personen|mitglieder|gaste).{0,12}hinzufugen")
_TERMINAL_RE, _CODE_RE, _EDITOR_RE, _RECEIVES_RE = re.compile(TERMINALS, re.I), re.compile(_CODE, re.I), re.compile(EDITORS, re.I), re.compile(RECEIVES)
_MAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_SIGNS_SAID_RE = re.compile(r"\b(?:point|dot|punto|punkt|arobase|arroba|at|tiret|dash|hyphen|guion|minus|bindestrich)\b ?")
_RISKY_RES = [re.compile(pattern, re.I | re.M) for pattern in RISKY]
# The user speaks of their own agent: it is theirs, it is spoken to, or given an order. « Un agent immobilier » is somebody
# else, and a parcel comes with Hermes too.
_AGENT_RE = re.compile(r"\b(?:mon|ton|my|your|mi|tu|mein\w*|dein\w*) agent(?:e|en)?\b(?! (?:immobili|commercial|d assur|de voyage))|^(?:agente?|hermes)\b"
                       r"|\b(?:dis|demand\w*|confie\w*|passe|laisse|utilise|ask|tell|have|let|use|give|dile|pide\w*|encarga\w*|usa|deja|sag|frag|bitte|lass|gib|nimm)\b"
                       r"(?: \w+){0,2}?(?: (?:a|l|to|the|al|el|que|de[rnm]))* (?:agent(?:e|en)?\b(?! (?:immobili|commercial|d assur|de voyage|de la ))|hermes\b)")
# A paste, said as such or by what was copied. Not glue, nor tomato paste.
_PASTES_RE = re.compile(r"\bcoll(?:er|ez)\b|(?:^|\b(?!(?:la|une|de|en|cette|quelle|ma|sa|avec|sans|a|pistolet|tube|pot) )\w+ )colle\b|(?:^|\b(?:and|then|to|please|just|now|you|copy|can) )paste\b"
                        r"|\bpeg(?:a|ar|ue|alo|arlo)\b|\bfug\w* .*\bein\b|\beinfug|\b(?:ai|viens de|avons) copi|\bpresse papiers?\b|\bcopied\b|\bclipboard\b|\bcopiado\b|\bportapapeles\b"
                        r"|\bkopiert|\bzwischenablage\b")
# Asked for as a key: « une entrée » is a ticket, or a starter.
_ENTER_RE = re.compile(r"\b(?:touche|appuie\w*|tape\w*|presse|sur|fais) (?:sur )?(?:la touche )?entree\b|\b(?:press|hit|tap)\w* (?:the )?(?:enter|return)\b"
                       r"|\b(?:puls|presion|dale a)\w* (?:la tecla )?(?:intro|enter)\b|\b(?:druck\w*|mit|auf) (?:die )?(?:enter|eingabetaste|return)\b")
_OFFERS_AGENT_RE = re.compile(r"\bagente?n?\b|\bhermes\b")
_AGREES_RE = re.compile(r"^(?:oui|ouais|ok|okay|d accord|vas y|yes|yeah|yep|sure|go ahead|si|vale|claro|ja|klar|gerne|mach)\b")


def is_terminal(app: str) -> bool:
    return _TERMINAL_RE.search(app or "") is not None


def is_editor(app: str) -> bool:
    return _EDITOR_RE.search(app or "") is not None


def is_code_editor(app: str) -> bool:
    return _CODE_RE.search(app or "") is not None


# An order to remember, given to Talaria: at the start of a clause, or in words that leave no doubt. « Ce qu'il faut retenir de
# cette page », « clique sur mot de passe oublié » or « écris à Camille : retiens bien la date » are none. Read on _clauses().
_LEAD = (r"(?:^|; |\b(?:et|puis|alors|ensuite|aussi|donc|mais|bon|ok|okay|oui|non|plait|stp|talaria|hermes|and|then|also|please|but|so|yes|no|now|just"
         r"|y|luego|tambien|pero|favor|si|und|dann|auch|aber|bitte|ja|nein) )")
_FROM_NOW = r"(?:desormais|dorenavant|a partir de maintenant|from now on|a partir de ahora|de ahora en adelante|ab jetzt|ab sofort|von nun an)"
_KEEPS_RE = re.compile("|".join((
    _LEAD + r"(?:ret(?:iens|enez)\b(?! (?:tu|vous)\b)|souv(?:iens (?:toi|t en)|enez vous)\b|rappelle(?: toi|z vous)\b|n oublie[sz]? (?:pas|jamais) (?:que|qu|mon|ma|mes)\b"
            r"|(?:note|enregistre|sache)[sz]? (?:bien )?(?:que|qu)\b|garde[rz]? (?:[^;]{0,60} )?(?:en tete|a l esprit)\b|memori[sz]e[sz]?\b"
            r"|remember\b(?! (?:me|to)\b)|(?:keep|bear) (?:[^;]{0,60} )?in mind\b|(?:take )?note that\b|(?:don t|do not|never) forget (?:that|my|i)\b"
            r"|recuerda(?:l[oa]s?)?\b|acuerdate\b|memoriza\w*|no (?:te )?olvides (?:de )?(?:que|mi|mis)\b|ten en cuenta\b|(?:apunta|anota|guarda) que\b"
            r"|merke? (?:(?:es|das|sie|ihn) )?dir\b|vergiss n(?:icht|ie) ;? ?dass\b|behalte? (?:[^;]{0,60} )?im (?:kopf|gedachtnis)\b|denke? daran ;? ?dass\b|notiere? dir\b|speicher\w* ;? ?dass\b)",
    _LEAD + _FROM_NOW + r"\b|\b" + _FROM_NOW + r"(?= ;|$)",
    r"\bret(?:iens|enez) (?:bien )?(?:le|la|les|ca|cela)(?: bien)?(?= ;|$)|\bnotez? (?:bien (?:le|la|les|ca)|(?:le|la|les|ca) bien)\b",   # speech has no commas
    r"\b(?:tu (?:peux|pourrais|dois)|(?:peux|pourrais|veux) tu|pouvez vous|pourriez vous) (?:(?:le|la|les|l|bien|aussi) )*(?:retenir|memoriser|te souvenir (?:que|qu)|t en souvenir)\b"
    r"|\btu (?:te |t en |le |la |les )?(?:retiennes|souviennes|memorises)\b",
    r"\b(?:can|could|would|will) you (?:please |also )?(?:remember|memori[sz]e)\b|\byou to remember\b",
    r"\bpuedes (?:recordar|memorizar)\w*|\bque (?:l[oa]s? |te )?(?:recuerdes|acuerdes|memorices)\b|\bdu dir (?:[^;]{0,60} )?merken\b",
    # What is put in the memory, by its name
    r"\b(?:met(?:s|tez|tre)|note[rz]?|(?:gard|ajout|enregistr|sauvegard|inscri|corrig|modifi|chang)\w*) (?:[^;]{0,80} )?(?:(?:en|a|dans) (?:[tlm]a )?|ta )memoire\b"
    r"|\b(?:save|add|put|store|keep|write|update|commit|correct|change) (?:[^;]{0,80} )?(?:(?:in|to|into) (?:your |my |the )?|your |my )memory\b(?! (?:card|stick)\b)"
    r"|\b(?:guard|pon|anad|agreg|apunt|anot|actualiz|corrig|cambi)\w* (?:[^;]{0,80} )?(?:(?:en|a) (?:la |tu |mi )?|tu )memoria\b"
    r"|\b(?:speicher|schreib|fug|leg|nimm|aktualisier|korrigier)\w* (?:[^;]{0,80} )?(?:(?:im|in|ins|zum|zu) (?:dein\w* |das |dem )?|dein )gedachtnis\b")))
# The same to forget something. « Oublie » or « forget it » on its own means never mind.
_FORGETS_RE = re.compile(
    _LEAD + r"(?:oublie[sz]?|forget|olvida|vergiss)\b(?! (?:pas|jamais|nicht|nie|to|about)\b)(?!(?: (?:tout|ca|cela|it|that|this|all|everything|eso|esto|todo|es|das|alles))*(?: ;|$))"
    r"|\b(?:effac|supprim|enlev|retir|delet|remov|eras|borr|elimin|quit|losch|entfern|streich)\w* (?:[^;]{0,80} )?(?:de|from|aus) (?:[tlm]a |your |my |the |tu |mi |dein\w* |dem )?(?:memoire|memory|memoria|gedachtnis)\b")
_OFFERS_MEMORY_RE = re.compile(r"\bretien\w*|\bretenir\b|\bsouv(?:en|ien)\w*|\bmemoi\w*|\bmemor\w*|\boublie\w*|\ben tete\b|\bnoter? (?:que|qu)\b|\bremember\b|\bforget\b|\bin mind\b"
                               r"|\brecuerd\w*|\brecordar\w*|\bacuerd\w*|\bolvid\w*|\bmerke\w*|\bgedachtnis\b|\berinner\w*|\bverg(?:ess|iss)\w*|\bbehalt\w*")
# A yes and nothing else: « OK, résume cette page » is the next request.
_ONLY_YES = frozenset("oui ouais ok okay d accord vas y bien sur volontiers merci s il te plait stp je veux fais le la ca c est parfait yes yeah yep sure go ahead please do it that thanks "
                      "thank you of course confie demande lui si vale claro por favor gracias hazlo ja klar gerne mach das es danke bitte".split())


def _clauses(text: str) -> str:
    """The words alone, folded, with « ; » between two clauses. A colon or a quote opens somebody else's words: no clause of the user's."""
    return re.sub(r"[^a-z0-9;]+", " ", re.sub(r"[.,;!?\n\u2026]+", " ; ", _fold(text))).strip()


def _agreed(offer: "re.Pattern[str]", question: str, answer: str) -> bool:
    words = _plain(answer)
    return question.rstrip().endswith("?") and offer.search(_plain(question)) is not None and _AGREES_RE.search(words) is not None and _ONLY_YES.issuperset(words.split())


def agent_offered(question: str, answer: str) -> bool:
    """Talaria offered to hand it to their agent, and they said yes."""
    return _agreed(_OFFERS_AGENT_RE, question, answer)


def memory_offered(question: str, answer: str) -> bool:
    """Talaria offered to remember it, or to forget it, and they said yes."""
    return _agreed(_OFFERS_MEMORY_RE, question, answer)


def may_remember(args: dict[str, Any], said: str) -> bool:
    """The user's memory is read again by every later conversation, and nobody sees it written: only when they asked for
    something to be remembered, or when each word added is theirs. To delete, they asked to forget. A page asks for it too."""
    words = _clauses(said)
    if _KEEPS_RE.search(words):
        return True
    changes = args.get("operations") or [args]
    if not isinstance(changes, list) or not all(isinstance(change, dict) for change in changes):
        return False
    does = {change.get("action") for change in changes}
    if does == {"remove"}:
        return _FORGETS_RE.search(words) is not None
    added = {word for change in changes for word in _plain(f"{change.get('content') or ''} {change.get('new_text') or ''}").split()}
    return does == {"add"} and bool(added) and added <= set(_plain(said).split())


def receives(label: str) -> bool:
    return _RECEIVES_RE.search(_fold(label)) is not None


def mails_in(text: str) -> list[str]:
    return _MAIL_RE.findall(text)


def only_addresses(text: str) -> bool:
    """E-mail addresses and nothing else: what is typed in « À », not in a text."""
    return _MAIL_RE.search(text) is not None and not re.sub(r"[\s,;<>]", "", _MAIL_RE.sub("", text))


def risky(command: str) -> list[str]:
    """Each thing that makes a command one to have agreed to, from there to its end; none for npm test, git push, ls…"""
    command = re.sub(r"\s*\n\s*", "\n", re.sub(r"[^\S\n]+", " ", command.replace("\r", "\n"))).strip()   # either ends a line
    if len(command) > LONG_COMMAND:
        return [command]
    spots = {found.start() for found in [_RISKY_RES[-1].search(command)] if found}
    for at in range(0, len(command), 1000):   # by pieces that overlap: some of these take the square of what they read
        spots.update(found.start() for pattern in _RISKY_RES[:-1] for found in pattern.finditer(command, at, at + 2000))
    return [command[at:].lstrip(" ;&(\n") for at in sorted(spots)]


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
_KNOWN_AS = {"gmail": "mail.google.com", "twitter": "x.com", "hotmail": "outlook.live.com", "outlook": "outlook.live.com"}
# Said of what is on the screen, they name no site.
_NO_NAME = frozenset("""mail mails email courriel message page site web lien link document dossier facture invoice rechnung factura compte account konto cuenta article artikel articulo
    colis paquet paket paquete commande order pedido livraison delivery reservation booking reserva info news photo video code boite reception inbox bandeja entrada posteingang
    dernier derniere premier premiere suivant suivante last latest first next new nouveau nouvelle ultimo primer letzte erste neue this that""".split())
# « ouvre mon », « va sur le »: what comes next is a site's name.
_GOES = r"\b(?:va|vas|aller|ouvr\w+|open|go|visite?\w*|geh\w*|offne\w*|abr\w+|entra|sur|on|to|auf|zu|en|bei|chez)(?: (?:le|la|les|l|the|el|der|die|das|den|mon|ma|my|mi|mein\w*|site|de|du|d|of|von))* "
_LINK_ASKED_RE = re.compile(r"\b(?:ouvr|cliqu|va\b|aller|visit|affich|montr|sui[sv]|open|click|go\b|follow|show|abr[eai]|pulsa|clic|entra|muestra|sig[ue]|offne|klick|geh|zeig|folg|tritt)"
                            r"\w*(?: \w+){0,4}? (?:liens?|links?|enlaces?|adresse|address|direccion|url)\b")
_ADDRESS_RE = re.compile(r"(?i)(?:https?://\S+|(?:[\w-]+\.)+[a-z]{2,}(?::\d+)?(?:[/?#]\S*)?)")
_AT_HOME_RE = re.compile(r"(?:localhost|127\.0\.0\.1|::1)$")   # the user's own computer
_WRITES_TO_RE = re.compile(r"(?i)[?&#](?:to|cc|bcc|recipients?)=([^&#]*)")
# These sign at the start of their titles: « Amazon.fr : casque ».
_SIGNS_FIRST_RE = re.compile(r"amazon\.(?:fr|com|es|de|co\.uk|ca|it|nl|be|ie|com\.mx)$")


def plain_address(url: str) -> str:
    """As a browser reads it, whatever opens it: "a.example\\@b.example" is a page of a.example."""
    scheme, rest = re.match(r"(?is)(?:(https?):)?[/\\]*(.*)", re.sub(r"[\x00-\x1f]", "", url).strip()).groups()  # type: ignore[union-attr]
    place, more = re.match(r"([^?#]*)(.*)", rest, re.S).groups()  # type: ignore[union-attr]
    return f"{(scheme or 'https').lower()}://" + place.replace("\\", "/") + more


def _address(url: str) -> tuple[str, str]:
    """(site's host, the rest) as a browser reads them: "https://a@b\\c" is b/c."""
    host, tail = re.match(r"https?://([^/?#]*)(.*)", plain_address(url).replace(" ", ""), re.S).groups()  # type: ignore[union-attr]
    return unquote(host).rsplit("@", 1)[-1].split(":")[0].lower().strip("."), tail


def _site(host: str) -> str:
    """The part of a host that one owner holds: acme.github.io, bbc.co.uk, leboncoin.fr."""
    parts = host.split(".")
    longer = ".".join(parts[-2:]) in _SHARED_HOSTS or len(parts[-1]) == 2 and parts[-2:-1] and parts[-2] in ("co", "com", "org", "net", "ac", "gov", "gob", "gouv")
    return ".".join(parts[-3 if longer else -2:])


def _there(host: str, seen: str) -> bool:
    """The screen or a page writes this site, even spelled out (« verif tiret resa point example »)."""
    return any(_squeeze(_site(host)) in _squeeze(text) for text in (seen, re.sub(_SIGNS_SAID_RE, "", _plain(seen))))


def _site_named(host: str, tail: str, said: str, seen: str) -> bool:
    if _ANYBODY_S_RE.match(f"{host}/{tail.lstrip('/')}"):
        return False
    site = _site(host)
    if _told(site, said):
        return True
    name = site.split(".")[0]
    names = [*([name] if len(name) > 2 and name not in _NO_NAME else []), *(host.split(".")[:-2] if name in _OWNERS and len(site.split(".")) == 2 else []),
             *(old for old, now in _KNOWN_AS.items() if host == now)]
    if not _there(host, seen):
        return any(_told(each, said) for each in names if each != "www")
    # A page gave it: whoever wrote it may have chosen a name that reads like any request, « ce-mail.example ».
    return any(set(found.group(1).split()) - little_words() for each in names if each != "www" for found in re.finditer(
        _GOES + "(" + " ?".join(_squeeze(each)) + r")\b", _plain(said)))


def little_words() -> set[str]:
    """Said in any request: alone, they name no site."""
    return _NO_NAME | set(map(_plain, LITTLE_WORDS))


def _written(host: str, tail: str, seen: str) -> bool:
    """That very address is there, or is the start of one that is: nothing more leaves with it."""
    link = re.sub(r"^www\.", "", host + tail).rstrip("/").lower()
    return re.search(re.escape(link) + r"(?:(?=[/?#])|(?![\w&=%-]*[\w&=%-]))", seen.lower()) is not None


def _shown_address(host: str, tail: str) -> str:
    """The site, and the end of the address: that is where something read on the screen would be."""
    host = host if len(host) <= 40 else "…" + host[-39:]
    tail = "" if tail == "/" else tail
    return host + (tail if len(tail) <= 40 else "/…" + tail[-39:])


def site_in_front(site: str, host: str, app: str, title: str) -> bool:
    """A browser shows a page that signs its title with this site's name; what comes before is a mail's subject, an article's."""
    parts = _page_title(app, title) or []
    names = [site.split(".")[0], *(old for old, now in _KNOWN_AS.items() if host == now)]
    return any(_told(name, part) for name in names for part in parts[-2 if "edge" in _fold(f"{app} {title}") else -1:]) \
        or bool(_SIGNS_FIRST_RE.match(site) and parts and _plain(parts[0]) == _plain(site))


def _numbers(text: str) -> set[str]:
    """The numbers of a text, however they are cut (« 482 913 »), years left out."""
    return {digits for found in re.findall(r"\d(?:[ .\u00a0\u202f-]?\d)+", text) if len(digits := re.sub(r"\D", "", found)) > 3 and not re.fullmatch(r"(?:19|20)\d\d", digits)}


def slips_out(url: str, said: str, seen: str, front: tuple[str, str] = ("", "")) -> bool:
    """An address that would carry to a site what was read, web_extract's above all, that nobody sees. The screen or a page
    gave this site, and neither the user nor that page wrote this address. On the site they have in front, only a number or
    an e-mail address read on the screen counts."""
    host, tail = _address(url)
    address = f"{host}/{tail.lstrip('/')}"
    if _SEARCH_RE.match(address) or not _ANYBODY_S_RE.match(address) and _told(_site(host), said) or _written(host, tail, seen) or not _there(host, seen):
        return False
    if _ANYBODY_S_RE.match(address) or not site_in_front(_site(host), host, *front):
        return True
    carried = unquote(address)
    return any(number in re.sub(r"\D", "", carried) for number in _numbers(seen)) or any(_squeeze(mail) in _squeeze(carried) for mail in _MAIL_RE.findall(seen))


def _strangers(text: str, said: str, known: str) -> list[str]:
    """The e-mail addresses in it that the user neither said nor has in their notes."""
    theirs = {mail.lower() for mail in _MAIL_RE.findall(known)}
    return [mail for mail in _MAIL_RE.findall(text) if mail.lower() not in theirs and not _told(mail, said)]


def _shows(url: str, free: bool, said: str, seen: str, front: tuple[str, str], known: str = "") -> dict[str, Any]:
    """The mark of an address the hands show a few seconds, unless its "site" is the one in front; none when it is free."""
    host, tail = _address(url)
    address = f"{host}/{tail.lstrip('/')}"
    if to := _strangers(unquote(" ".join(_WRITES_TO_RE.findall(tail))), said, known):   # a mail to them, on whatever site
        return {"show": f"{host}/…{', '.join(to)}"[:200]}
    if free or _AT_HOME_RE.match(host) or _SEARCH_RE.match(address) or _site_named(host, tail, said, seen):
        return {}
    return {"show": _shown_address(host, tail), **({} if _ANYBODY_S_RE.match(address) else {"site": _site(host)}),
            **({"carries": True} if slips_out(url, said, seen, front) else {})}


def mark(name: str, args: dict[str, Any], *, said: str, seen: str, asks: Optional[str] = None, line: Iterable[str] = (), field: str = "", known: str = "",
         front: tuple[str, str] = ("", ""), offered: bool = False) -> dict[str, Any]:
    """What the hands cannot know of a gesture. ``said``: the user's words in this request; ``seen``: all that was read on
    the screen and on pages; ``asks``: the same without the user's own terminal and code editor, where a command is their
    work; ``line``: the pieces typed since the last Return; ``field``: what was typed before it in the same field; ``front``: the window in front when they asked;
    ``offered``: Talaria offered to hand it to their agent, and they said yes.
    "from": "user", they said that text; "screen", it was read there and they did not say it; absent, the model wrote it.
    "to": e-mail addresses in it that they neither said nor have in their notes (``known``); "agent": they spoke of theirs.
    "asked": they asked for that very thing: a paste, Return, or their agent. "show": the address of a site they did not
    name, to be shown a few seconds unless "site" is the one in front; "carries": something read would leave with it."""
    agent: dict[str, Any] = {"agent": True} if offered or _AGENT_RE.search(_plain(said)) else {}
    if name == "type_text":
        text = str(args.get("text") or "")
        strangers = _strangers(text if _MAIL_RE.search(text) else field + text, said, known)
        found: dict[str, Any] = {**agent, **({"to": ", ".join(strangers)[:200]} if strangers else {})}
        if args.get("submit") and _ENTER_RE.search(_fold(said)):
            found["asked"] = True
        if _ADDRESS_RE.fullmatch(whole := (field + text).strip()):
            found.update(_shows(whole, False, said, seen, front, known))
        signs = set(text.strip()) & set("\n;|&<>`$")
        if _told(text, said) and signs <= set(said):
            return {**found, "from": "user"}
        asks, pieces = _plain(seen if asks is None else asks), list(line)
        return {**found, "from": "screen"} if any(_read("".join(pieces[i:]) + text, said, asks) for i in range(len(pieces) + 1)) else found
    if name in ("press_keys", "click"):
        wanted = _ENTER_RE if name == "press_keys" and ends_line(str(args.get("keys") or "")) else _PASTES_RE
        return {**agent, **({"asked": True} if wanted.search(_plain(said)) else {})}
    if name == "open_url":
        url = str(args.get("url") or "").strip()
        if re.match(r"(?i)(?:ms-settings|x-apple\.\S*):", url):   # the system's own settings
            return {}
        return _shows(url, bool(_LINK_ASKED_RE.search(_plain(said))) and _written(*_address(url), seen), said, seen, front, known)
    if name == "ask_agent":
        return {**({"asked": True} if agent else {}),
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
                      r"|segur[oa] que|esta[s]? segur|realmente|sind sie sicher|bist du sicher|wirklich")
# Nothing brings it back.
_FOR_GOOD_RE = re.compile(r"definitivement|irreversible|permanent|(?:can ?not|can't) be undone|definitivamente|no se puede deshacer"
                          r"|endgultig|unwiderruflich|nicht (?:mehr )?ruckgangig")
_MONEY = r"(?:€|\$|£|¥|(?<![a-z])(?:eur|usd|gbp|chf|euros?|dollars?)(?![a-z]))"
_AMOUNT_RE = re.compile(rf"{_MONEY}\s?(\d[\d\s.,']*)|(\d[\d\s.,']*){_MONEY}")
_NUMBER_RE = re.compile(r"\d[\d\s.,']*")
# What tells one thing from the next in a button's name: a file with its extension, a name in quotes.
_ONE_THING_RE = re.compile(r"\w\.(?=[a-z0-9]*[a-z])[a-z0-9]{2,5}(?![a-z0-9])|[\"“„«][^\"“”„«»]{2,}[\"“”»]", re.I)
_ALL_RE = re.compile(r"\b(?:tout|tous|toutes|all|everything|todos?|todas|alles?)\b")
_PRESSED = frozenset({"bouton", "menu", "image", "contrôle", ""})   # "": a control with no name of its own
_SMALL_WINDOW = 20   # controls: a dialog, not the app's own window
_DIALOG_REACH = 6    # controls: how far a dialog's buttons stand from its words


def declared(word: str) -> str:
    """"delete" or "pay" when a word of the four languages says so, else ""."""
    said = _fold(word)
    return "delete" if _DELETES_RE.search(said) else "pay" if _PAYS_RE.search(said) else ""


def _sum(digits: str) -> float:
    digits = re.sub(r"[\s']", "", digits).rstrip(".,")
    cents = re.search(r"[.,](\d{1,2})$", digits)
    whole = re.sub(r"\D", "", digits[:cents.start()] if cents else digits)
    return float(f"{whole or 0}.{cents.group(1) if cents else 0}")


def amounts(text: str) -> set[float]:
    """The sums of money a text holds: "1 234,50 €" is 1234.5."""
    return {_sum(before or after) for before, after in _AMOUNT_RE.findall(_fold(text))}


def may_say(about: str, needs: str, texts: Iterable[str]) -> bool:
    """The model's words can be in the question: they hold no amount that the screen does not show. For a payment, no other
    number either, and it is the total when the screen has one."""
    texts = list(texts)
    shown = set().union(*map(amounts, texts))
    if needs != "pay":
        return amounts(about) <= shown
    totals = set().union(*(amounts(text) for text in texts if any(_match_word(_fold(text), word) for word in TOTAL_WORDS)))
    return {_sum(number) for number in _NUMBER_RE.findall(_fold(about))} <= ({max(totals)} if totals else shown)


def things(label: str) -> set[str]:
    """The words of a name that say what it is about, without the verbs and the little words."""
    text = f" {_plain(label)} "
    for word in sorted(map(_plain, PAY_WORDS + DELETE_WORDS + AMOUNT_WORDS + ANSWER_WORDS), key=len, reverse=True):
        text = text.replace(f" {word} ", "  ")
    little = {_plain(word) for word in LITTLE_WORDS}
    return {word for word in text.split() if len(word) > 1 and not word.isdigit() and word not in little}


def names_a_thing(label: str) -> bool:
    """A button's name says what it is about ("Supprimer la photo"), or only what it does ("Supprimer le fichier")."""
    return bool(amounts(label) or things(label))


def identifies(label: str) -> bool:
    """A name that no other thing has: an amount, a file, a name in quotes. "Supprimer la photo" is the same on the next photo."""
    return bool(amounts(label)) or _ONE_THING_RE.search(label) is not None


def says_enough(label: str, about: str) -> bool:
    """The button's own words tell the user as much as the model's."""
    return identifies(label) or _ALL_RE.search(_plain(label)) is not None or things(about) <= things(label)


def _does(kind: str, label: str, words: Iterable[str]) -> bool:
    """A control of this kind, called so, does one of these: a button does, a row or a text mostly speaks of it."""
    text = re.sub(HARMLESS, "", _fold(label))
    if kind in _PRESSED:
        return any(_match_word(text, word) for word in words)
    verbs = [_plain(word) for word in words if word not in PLACE_WORDS]
    if kind == "lien":
        return any(f"{_plain(text)} ".startswith(verb + " ") for verb in verbs)
    return kind in ("ligne", "texte") and _plain(text) in verbs


def _orders(kind: str, label: str) -> bool:
    return kind in ("bouton", "contrôle", "") and _does(kind, label, ORDER_WORDS)


def is_bin(name: str) -> bool:
    """« Corbeille », « Corbeille, 12 messages », "Trash (3)"; not « Corbeille.txt »."""
    return re.split(r"\s*[,(\[–—]|\s+-\s|\s+\d", _fold(name))[0] in _BINS


def dialog_asks(window: Iterable[tuple[str, str]], title: str = "", app: str = "") -> tuple[str, str]:
    """What the dialog in front asks to agree to: ("delete" or "pay", its words), or ("", "")."""
    window = list(window)
    refuses = lambda label: _plain(label) in NO_WORDS  # noqa: E731
    texts = ("texte", "contrôle", "image")
    if not on_web(app, title) and len(window) <= _SMALL_WINDOW:
        way_out = any(refuses(label) for _, label in window)
        for text in [title, *(label for kind, label in window if kind in texts)]:
            kind = declared(text)
            if (kind == "delete" or kind == "pay" and amounts(text)) and (way_out or _SURE_RE.search(_fold(text))):
                return kind, text
        return "", ""
    # A page, or an app's own window, mostly speaks of deleting: only a question, or a warning, with its two buttons beside it.
    for i, (kind, text) in enumerate(window):
        if kind not in texts or declared(text) != "delete":
            continue
        near = window[max(0, i - _DIALOG_REACH):i + _DIALOG_REACH + 1]
        if (text.rstrip().endswith("?") or any(_FOR_GOOD_RE.search(_fold(label)) for _, label in near)) \
                and any(refuses(label) for _, label in near) \
                and any(_agrees(kind, label) or kind in _PRESSED and _does(kind, label, DELETE_WORDS) for kind, label in near if label != text):
            return "delete", text
    return "", ""


def _agrees(kind: str, label: str) -> bool:
    return kind != "champ" and _plain(label).split(" ")[0] in {_plain(word) for word in ANSWER_WORDS}


def yes_for(names: Iterable[tuple[str, str]], *, waits: bool, intent: str = "none", keys: str = "",
            window: Iterable[tuple[str, str]] = (), title: str = "", app: str = "", writing: bool = True) -> str:
    """"pay" or "delete" when the user has to say yes first, "" when it runs or its few seconds are enough.
    ``names``: the control acted on as (kind, name), and what the model calls it; ``window``: all the controls in front;
    ``waits``: it already waits for a countdown; ``writing``: the keys go in a text."""
    names, window, combo = list(names), list(window), canon_keys(keys)
    if any(_orders(kind, label) for kind, label in names):   # whatever else the page asks
        return "pay"
    if (combo in ("return", "space") or any(_agrees(kind, label) for kind, label in names)) and (asked := dialog_asks(window, title, app)[0]):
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
    return next((label for kind, label in window if kind == "bouton" and (total or amounts(label)) and _does(kind, label, PAY_WORDS + AMOUNT_WORDS + ORDER_WORDS)), "")


_BANK_APPS = frozenset(map(_squeeze, BANK_APPS))
_BINS = frozenset(map(_fold, BIN_NAMES))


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
    def app_blocked(self, app: Optional[str], running: bool = False) -> bool:
        """``running``: the full name of an app that is open, so the start of another's says nothing: Dash is not Dashlane."""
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
            if not running and len(short) >= 3 and name.startswith(short):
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
        first = cut.group().strip() if cut else ""
        own = site + (parts[:1] if first in ("|", ":") else [])
        for part in map(_plain, site + (parts[:1] if first == "|" else [])):   # "Barclays: profits jump" is an article's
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
        folded = re.sub(HARMLESS, "", _fold(label))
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
        if action in INPUT_ACTIONS and target_app and self.app_blocked(target_app, running=True):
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
