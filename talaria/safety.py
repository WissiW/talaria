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
from functools import lru_cache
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
    "KeePass", "NordPass", "Keeper Password Manager", "RoboForm", "Strongbox",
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
# The password managers, open in a browser.
VAULT_SITES: tuple[str, ...] = (
    "1password.com", "1password.eu", "1password.ca", "bitwarden.com", "bitwarden.eu", "dashlane.com", "lastpass.com", "lastpass.eu", "enpass.io",
    "pass.proton.me", "passwords.google.com", "keepersecurity.com", "keepersecurity.eu", "nordpass.com", "roboform.com",
)
DEFAULT_BLOCKED_DOMAINS: tuple[str, ...] = (
    "caisse-epargne.fr", "credit-agricole.fr", "bnpparibas", "bnpparibas.fr", "societegenerale.fr", "sg.fr",
    "lcl.fr", "labanquepostale.fr", "creditmutuel.fr", "cic.fr", "banquepopulaire.fr", "boursobank.com",
    "boursorama.com", "fortuneo.fr", "hellobank.fr", "monabanq.com", "qonto.com", "shine.fr",
    "paypal.com", "revolut.com", "n26.com", "wise.com",
    "impots.gouv.fr", "urssaf.fr", "net-entreprises.fr", *_BANKS_BY_ADDRESS, *VAULT_SITES,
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
# The password managers whose address does not say their name: the part of the title that signs the page is this, whole.
_VAULT_TITLES = frozenset({"protonpass", "passwordmanager", "googlepasswordmanager", "gestionnairedemotsdepasse", "gestionnairedemotsdepassegoogle",
                           "gestionnairedemotsdepassedegoogle", "gestordecontrasenas", "gestordecontrasenasdegoogle", "administradordecontrasenas",
                           "administradordecontrasenasdegoogle", "passwortmanager", "googlepasswortmanager"})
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
# The ones that send or publish: a yes too (see sends_out). A form is sent; a link opened to everyone is published. « Post », « envoi » and
# "Posten" are things as well: see POSTS.
SEND_WORDS: tuple[str, ...] = (
    "envoyer", "send", "enviar", "senden", "absenden", "abschicken", "verschicken", "versenden", "soumettre", "submit", "einreichen",
)
PUBLISH_WORDS: tuple[str, ...] = (
    "publier", "publish", "publicar", "postear", "veröffentlichen",
    "tous les utilisateurs disposant du lien", "toute personne disposant du lien", "anyone with the link", "cualquier persona con el enlace",
    "cualquier usuario que tenga el enlace", "jeder, der über den link verfügt", "jeder mit dem link", "alle mit dem link",
)
_TO_ALL = tuple(words for words in PUBLISH_WORDS if " " in words)   # a link opened to everyone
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
    "terminer la commande", "terminer ma commande", "je commande", "je valide ma commande", "je valide la commande", "je confirme ma commande",
    "realizar mi pedido", "realizar tu pedido", "realizar su pedido", "hacer el pedido", "hacer mi pedido", "tramitar el pedido",
    "tramitar mi pedido", "finalizar mi pedido", "finalizar tu pedido", "finalizar su pedido", "finalizar mi compra", "finalizar tu compra",
    "finalizar su compra", "confirmar pedido", "confirmar el pedido", "confirmar mi pedido", "confirmar compra", "confirmar la compra",
    "confirmar mi compra", "completar pedido", "completar el pedido", "completar mi pedido", "completar compra", "completar la compra",
    "pedir ahora", "pide ahora", "compra ahora",
    "bestellung abschicken", "bestellung absenden", "bestellung senden", "bestellung bestätigen", "kauf bestätigen",
    "einkauf abschließen", "bestellvorgang abschließen", "bestellung abschliessen", "kauf abschliessen", "einkauf abschliessen",
)
# These too, when the button itself says how much: « 45 € zahlen », "Order $45.00", « S'abonner 9,99 € ».
PRICED_WORDS: tuple[str, ...] = (
    "order", "subscribe", "donate", "s'abonner", "je m'abonne", "faire un don", "je donne", "suscribirse", "suscribirme", "donar", "zahlen",
    "abonnieren", "spenden",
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

# Giving an access, and sending money. Read on plain words (no accent, no sign), the money on folded ones; the Mac app gets
# these with the others (commands._guard) and holds no copy. A name first: « Autoriser », « Toujours autoriser », "Allow Once",
# « Zugriff erlauben »; in German the verb comes last, and « nicht » before it says no.
_NO_DE = r"(?!nicht |nie |niemals |kein)"
_OR = r"(?! (?:ou|or|o|oder)\b)"   # « Autoriser ou bloquer les notifications » is the title of a help page
ALLOWS = (r"^(?:(?:oui|yes|si|ja|ok|okay|toujours|always|siempre|immer|tout|i|je|j|l|\w+ (?:\w+ )?(?:et|and|y|und)) ){0,3}"
          r"(?:(?:autoriser|autorisez|(?<=j )autorise|(?:accorder|donner|activer) (?:\w+ ){0,3}?acces|(?:accorder|donner) (?:\w+ ){0,3}?(?:autorisations?|permissions?|controle)|accorder$"
          r"|laisser (?:\w+ ){1,8}?(?:acceder|controler)|allow|authori[sz]e|(?:grant|give|enable) (?:\w+ ){0,4}?access|(?:grant|give) (?:\w+ ){0,4}?(?:permissions?|consent|control)|grant$"
          r"|let (?!us |me |s )(?:\w+ ){1,8}?(?:access|control)|permitir(?:l[eo]s?|las?)?|permito|autorizar(?:l[eo]s?|las?)?|autorizo"
          rf"|(?:conceder|dar|otorgar|habilitar) (?:\w+ ){{0,3}}?(?:acceso|permisos?|autorizacion|control)|(?:conceder|otorgar)$)\b{_OR}|(?:se fier|faire confiance|fais confiance|confiar|confio)\b)"
          r"|^(?:(?:oui|yes|ok|okay|always|i|\w+ and (?=trust (?:this|the|all))) ){0,3}trust\b"
          r"(?! (?:us|me|and|or|in|wallet|safety|cent(?:er|re)|score|bank|funds?|portal|report|hub|index|issues)\b)"
          rf"|^(?:{_NO_DE}\w+ ){{0,9}}(?:(?:erlauben|zulassen|gestatten|autorisieren)\b{_OR}|(?:zugriff|zugang|berechtigung(?:en)?|erlaubnis) (?:gewahren|erteilen|geben|genehmigen)\b|zugriff aktivieren\b)"
          r"|^gewahren$|^steuerung (?:\w+ ){0,3}?ubergeben$|^(?:ja )?ich vertraue\b(?!.* nicht\b)|^(?:(?:immer|ja|diesem|dem|der|den|dieser|allen|autoren|ordner|arbeitsbereich) (?:\w+ ){0,3})?vertrauen$")
# What lets nobody in: a sound, the comments, a word cut at the end of a line. Never with « et le micro » behind.
ORDINARY = (r"^(?:(?:toujours|always|siempre) )?(?:autoriser|allow|permitir) (?:notifications to|les notifications a|que las notificaciones"
            r"|(?:le |les |la |l |el |los |las )?(?:son|sons|sounds?|sonidos?|commentaires|comments?|comentarios|reponses|replies|respuestas|cesure|hyphenation|division de palabras|lecture automatique|autoplay|reproduccion automatica"
            r"|(?:fenetres |ventanas )?(?:pop ?ups?|contextuelles|surgissantes|emergentes))(?:$| (?:on|in|for|sur|dans|en|de|des|du|pour|para)\b(?!.* (?:et|and|y)\b)))"
            r"|^(?:ton|tone|sounds?|kommentare|antworten|silbentrennung|pop ?ups?|automatische wiedergabe)(?: (?:im|in|auf|bei|fur|von)(?: \w+){1,4})? (?:zulassen|erlauben)$")
# A link, a row or a text only when it is that and nothing more: the rest speaks of it (« Autoriser les fenêtres pop-up »).
ALLOWS_ALONE = (r"^(?:(?:toujours|always|siempre|immer) )?(?:autoriser|allow|authori[sz]e|permitir|autorizar|erlauben|zulassen|autorisieren)"
                r"(?: (?:l |the |el )?(?:acces|access|acceso)| siempre| once| une fois| una vez)?$"
                r"|^(?:accorder l |grant |conceder (?:el )?)(?:acces|access|acceso)$|^(?:den )?zugriff (?:erlauben|zulassen|gewahren|gestatten)$")
# A switch has to say what it opens: « Autoriser la mise en veille » is not one of these.
OPENS = (r"\b(?:acced\w+|acces|access|acceso|controle|control|controlar|remote|a distance|remoto|zugriff|zugreifen|fern(?:zugriff|steuer)\w*|micro|microphone|microfono|mikrofon|camera|camara|kamera"
         r"|position|localisation|location|ubicacion|standort)\b")
# Then the words of a dialog: « « Studio » souhaite accéder au micro », "Allow “Studio” to use Bluetooth?". What is done says it is an
# access; or what is seen, changed or shared is the user's own (« lire vos messages », never « voir ton devis »).
_DO_FR = (r"acced(?:er|e|ent)|acces|utiliser|controler|administrer|surveiller|capturer|filmer|enregistrer (?:le contenu|l|le son|du son|votre|vos|ton|ta|tes)|notifications?"
          r"|des (?:modifications|changements)|installer|s associer|autorisation|permission")
_SEE_FR = r"modifier|gerer|lire|voir|consulter|connaitre|ajouter|partager|determiner|suivre|rechercher|detecter|trouver|connecter|communiquer|enregistrer|obtenir"
_DO_EN = r"access|use|control|record|administer|monitor|capture|install|pair|notifications?|make changes|authorization|permission"
_SEE_EN = r"modify|change|edit|manage|read|see|view|know|add|share|determine|track|find|connect|communicate|save|get"
_DO_ES = (r"acced\w+|acceso|us(?:ar|e|en)|utili(?:zar|ce|cen)|controlar|controle|gra(?:bar|be)|administrar|administre|supervisar|capturar?|instalar|instale|emparejar\w*|notificaciones|cambios"
          r"|permiso|autorizacion")
_SEE_ES = (r"modifi(?:car|que)|cambi(?:ar|e)|gestionar|gestione|leer|lea|ver|vea|conocer|conozca|saber|anad(?:ir|a)|compartir|comparta|determinar|encontrar|encuentre|buscar|busque|conectar\w*|conecte"
           r"|comunicarse|guardar|guarde|obtener")
_DO_DE = (r"zugriff\w*|zugreifen|verwenden|benutzen|nutzen|steuern|aufnehmen|aufzeichnen|uberwachen|installieren|kopplung|anderungen|mitteilungen|benachrichtigungen|erlaubnis|berechtigung")
_SEE_DE = r"verwalten|andern|bearbeiten|lesen|sehen|kennen|wissen|hinzufugen|teilen|bestimmen|finden|suchen|verbinden|verbindung|kommunizieren|speichern|abrufen"
_OWN = (r"positions?|localisation|ecran|fichiers|dossiers|contacts|comptes?(?! rendu)|ordinateur|mac|pc|appareils?|peripheriques?|apps?|applications?|micro|microphone|camera|webcam|photos?|phototheque|messages"
        r"|e mails|emails|mails|(?:adresse|address) (?:e mail|email)|email address|courriels|calendriers?|agenda|rappels|donnees|profil|presse papiers?|reseau|mots? de passe|historique|favoris|onglets?|reglages"
        r"|parametres|audio|port (?:de )?serie|location|screen|files|folders|accounts?|computer|devices?|library|calendars?|reminders|data|profile|clipboard|network|passwords?|history|bookmarks|tabs?|settings"
        r"|serial port|ubicacion|pantalla|archivos|carpetas|contactos|cuentas?|ordenador|dispositivos?|aplicacion(?:es)?|microfono|camara|fotos?|fototeca|mensajes|correos|calendarios?|recordatorios|datos|perfil"
        r"|portapapeles|red|contrasenas?|historial|marcadores|pestanas?|ajustes|configuracion|puerto serie|standort|ort|bildschirm\w*|dateien|ordner|kontakte|konto|konten|gerate?n?|anwendung(?:en)?"
        r"|mikrofon|kamera|mediathek|fotomediathek|nachrichten|kalendern?|erinnerungen|daten|zwischenablage|netzwerk\w*|passworter|verlauf|lesezeichen|einstellungen|seriellen port")
_ANY = rf"(?:{_DO_FR}|{_DO_EN}|{_DO_ES}|{_DO_DE})"
_TO_FR, _TO_EN, _TO_ES, _TO_DE = (rf"(?:{do}|{see})" for do, see in ((_DO_FR, _SEE_FR), (_DO_EN, _SEE_EN), (_DO_ES, _SEE_ES), (_DO_DE, _SEE_DE)))
WANTS = (r"(?:(?<!\bje )(?<!\bon )(?:souhaite(?:nt)?|veut|veulent|voudrai(?:t|ent)|aimerai(?:t|ent)|tente(?:nt)? de)"
         r"|(?<!\bvotre )(?<!\bta )(?<!\bla )(?<!\bune )(?<!\bcette )demande(?:nt)? (?:a|l acces|l autorisation|la permission)"
         r"|(?:wants|(?<!\byou )(?<!\bwe )(?<!\bi )would like)(?: access| permission)?(?: to)?|(?:is|are) (?:requesting|asking for)(?: \w+)?(?: to)?|requests (?:access|permission) to|needs (?:access|permission) to"
         r"|(?<=\w )(?<!\bque )(?<!\bsi )(?<!\busted )(?<!\brealmente )(?:quieren?|desean?|solicitan?|necesitan? (?:permiso|acceso))|mochten?(?! sie\b))")
_WISH = r"(?:voulez vous|souhaitez vous|veux tu|souhaites tu|acceptez vous)"
GRANTS = "|".join((
    rf"\b{WANTS} (?:\w+ ){{0,14}}?{_ANY}\b",
    rf"\b{WANTS} (?=(?:\w+ ){{0,18}}?(?:{_OWN})\b)(?:\w+ ){{0,18}}?(?:{_SEE_FR}|{_SEE_EN}|{_SEE_ES}|{_SEE_DE})\b",
    r"\b(?:wants|requests|requesting) (?:access|permission)\b|\bwill (?:\w+ ){1,8}zugreifen\b|\b(?:demande|has requested|ha solicitado|hat) (?:\w+ ){0,3}?(?:autorisations|permissions|permisos|berechtigungen)\b",
    rf"^(?:{_WISH} )?(?:autoriser|accorder a|permettre a) (?:\w+ ){{0,14}}?(?:{_TO_FR}|mettre en contact|enregistrement|capture|diffusion)\b",
    rf"^{_WISH} (?:vraiment )?(?:autoriser|faire confiance|vous fier|te fier)\b|^{_WISH} que (?:\w+ ){{1,10}}?(?:acced(?:e|ent)|sache|puisse {_TO_FR})\b|^(?:faire confiance|se fier) a\b|^(?:faites vous|fais tu) confiance\b",
    rf"^(?:(?:do|would) you (?:want|like) to )?(?:(?:allow|authori[sz]e) (?:\w+ ){{0,14}}?(?:{_TO_EN}|recording|broadcast)|let (?!us |me |s )(?:\w+ ){{1,8}}?(?:access|control|record|use)|(?:give|grant) (?:\w+ ){{0,14}}?(?:access|permission))\b",
    r"^(?:do|would) you (?:really )?(?:want|like|wish) to (?:allow|trust|authori[sz]e|grant)\b|^(?:do you )?trust (?:this|the)\b",
    rf"^(?:(?:quieres|quiere|deseas?) )?(?:(?:permitir|autorizar) (?:\w+ ){{0,14}}?(?:{_TO_ES}|captura|grabacion|retransmision)|dar (?:\w+ ){{0,3}}?(?:acceso|permiso))\b",
    r"^(?:quieres|quiere|deseas?) (?:permitir|autorizar|confiar)\b|^confi(?:ar|as?) en\b",
    rf"^(?:darf|durfen) (?:\w+ ){{0,24}}?{_TO_DE}\b|^(?:vertrauen sie|vertraust du)\b|^bildschirm\w* (?:\w+ ){{0,14}}?(?:erlauben|zulassen)$",
    r"^(?:mochten sie|mochtest du|wollen sie|willst du) (?:\w+ ){0,24}?(?:zulassen|erlauben|gestatten|vertrauen|zugriff (?:\w+ ){0,8}(?:geben|gewahren|erteilen))\b",
    r"^(?:mochten sie|mochtest du) dass (?:\w+ ){1,10}?(?:sehen|lesen|wissen|zugreifen|steuern) kann\b|\b(?:avec|with|con|mit) siri(?: benutzen)?$",
    r"^(?:activer l extension|turn on (?:\w+ ){1,8}?extension|activar la extension)\b|^erweiterung (?:\w+ ){1,14}?aktivieren$"))
# Chrome writes who asks in one text, and for what in the next; for an extension, only what it can do.
WANTS_WHAT = rf"\b{WANTS}$|^(?:(?:elle|cette extension(?: chrome)?) peut(?: desormais)?|it can(?: now)?|(?:ahora )?puede|(?:aktualisierte )?berechtigungen)$"
# On a page, or in an app's own window, only what is the user's own: an article tells of a government that wants to read messages.
YOURS = (r"\b(?:votre|vos|vous|ton|ta|tes|te|t|your|you|tu|tus|su|sus|dein\w*|dich|dir|ihr\w*"
         r"|s associer|to pair|emparejarse|kopplung|port de serie|serial port|puerto serie|seriellen port|hid|autorisations supplementaires|additional permissions|permisos adicionales|zusatzliche berechtigungen)\b")
# The way out beside it; what only closes or explains; and what else says yes there (the words of a cookie banner, which has its own rule).
REFUSES = (r"^(?:(?:je )?ne|n autoris\w+ pas|non|no|nein|not|(?:i )?don t|do not|never|nunca|nicht|nie|niemals|kein\w*|jamais) .*|^(?:non|no|nein|jamais|never|nunca|pas maintenant|plus tard|(?:maybe )?later|ahora no|mas tarde|spater|jetzt nicht)$"
           r"|^(?:annuler|cancel|cancelar|abbrechen|quitter|quit|salir|beenden|ignorer|ignore|ignorar|ignorieren|skip|omitir)$"
           r"|^(?:(?:je|i|toujours|always|siempre|immer) )?(?:refuser?|bloquer|interdire|deny|decline|reject|block|denegar|rechazar|bloquear|ablehnen|verweigern|blockieren)\b.*|^(?:\w+ ){1,4}(?:verweigern|ablehnen|blockieren|nicht \w+|nicht)$")
CLOSES = r"^(?:fermer|close|cerrar|schliessen)$"
ASIDE = (r"^(?:en savoir plus|learn more|more info(?:rmation)?|mas informacion|(?:mehr|weitere) (?:erfahren|infos?|informationen)|aide|help|ayuda|hilfe|(?:afficher |show |mostrar )?(?:les )?(?:details|detalles)|details anzeigen"
         r"|ouvrir (?:les )?(?:reglages|preferences) systeme|open system (?:settings|preferences)|abrir (?:ajustes|preferencias) del sistema|systemeinstellungen offnen"
         r"|retour|back|atras|zuruck|reduire|agrandir|minimi[sz]e|maximi[sz]e|restore|minimizar|maximizar|minimieren|maximieren)$")
ACCEPTS = (r"^(?:(?:j |i |ich )?(?:accepter?|accept|agree|akzeptieren?|acepto|approuver|approve|aprobar|genehmigen|stimme zu|zustimmen)|only|seulement|uniquement|solo|nur|al usar(?:se)?|while using|pendant l utilisation"
           r"|partager|share|compartir|teilen|associer|pair|emparejar|koppeln|connecter|connexion|connect|conectar|verbinden|activer|turn on|enable|activar|aktivieren|installer|install|instalar|installieren"
           r"|deverrouiller|unlock|desbloquear|entsperren|suivant|next|siguiente)\b"
           r"|\b(?:add only|ajout uniquement|solo anadir|nur hinzufugen)$")
# A page's banner: its words; its buttons, that name nothing else (« Authorize Cookie Jar » names an app); and a request that is only for them.
_THEM = r"(?:cookies|traceurs|trackers)"
COOKIES = (rf"\b{_THEM}\b|\bcookie (?:policy|settings|preferences|notice|consent|banner|richtlinien?|einstellungen|hinweise?)\b"
           r"|\binform\w+ (?:\w+ ){0,5}?(?:sur un appareil|on a device|en un dispositivo|auf einem (?:end)?gerat)\b")
BANNER = (r"^(?:(?:oui|yes|si|ja|ok|i|j|tout|tous|toutes|all|alle|alles|todo|todos|todas|les|the|las|los|la|l|die|autoriser|autorise|allow|permitir|permito|zulassen|erlauben|accepter|accept|et|and|y|und"
          r"|fermer|close|cerrar|schliessen|continuer|continue|continuar|weiter|selection|seleccion|auswahl|selected|choix|choices|uniquement|only|solo|nur|cookies?|traceurs|trackers|tiers|third|party|de|terceros|drittanbieter"
          r"|essentiels|necessaires|essential|necessary|necesarias|notwendige|optional|optionnels|facultatifs|opcionales|optionale)(?: |$))+$")
ASKS_COOKIES = (rf"\b{WANTS} (?:\w+ ){{0,2}}?(?:(?:utiliser|deposer|placer|stocker|enregistrer|use|set|store|place|save|usar|utilizar|guardar) (?:\w+ ){{0,3}}?{_THEM}\b|{_THEM} (?:\w+ ){{0,3}}?(?:verwenden|setzen|speichern|nutzen)\b)"
                rf"|^(?:nos|our|nuestros|unsere) (?:\d+ )?(?:partenaires|partners|socios|partner) {WANTS} .*\b(?:{_THEM}|sur un appareil|on a device|en un dispositivo|auf einem gerat)\b")
# What a page holds back until it is allowed: « YouTube est désactivé ».
HELD = r"\b(?:est|sont|is|are|esta|estan|ist|sind) (?:desactivee?s?|bloquee?s?|disabled|blocked|desactivad[oa]s?|bloquead[oa]s?|deaktiviert|blockiert)$"
# Its switches give an access to one app each, in a privacy page of the Mac's settings.
PANES = (r"^(?:autorise[rz] les (?:applications|apps) (?:ci dessous|suivantes|et services suivants)|allow the (?:applications|apps) (?:and services )?below"
         r"|permite (?:a|que) las (?:aplicaciones|apps) (?:siguientes|y los servicios siguientes)|erlaube (?:den )?(?:apps unten|unten stehenden apps)"
         r"|les apps disposant de ce type d acces|apps with this access can|las apps con este acceso pueden|apps mit diesem zugriff konnen"
         r"|les apps affichees ici ont demande l acces|apps that appear here have requested access|las apps que aparecen aqui han solicitado acceso|apps die hier angezeigt werden haben zugriff)\b")
_MONEY = r"(?:€|(?:(?<![a-z])(?:us|ca|au|nz|hk|mx|a|c|r|s))?\$|£|¥|₹|(?<![a-z])(?:eur|usd|gbp|chf|cad|aud|mxn|brl|inr|sek|nok|dkk|pln|kr|zł|euros?|dollars?)(?![a-z]))"
_SUM = rf"(?:{_MONEY}\s?\d[\d\s.,']*|\d[\d\s.,']*{_MONEY})"
# « Envoyer 50 € », "50 € an Paul senden", « Vous allez envoyer 50 € à Paul »; never « Envoyer « je te dois 50 € » ».
SENDS_MONEY = (r"^\W*(?:(?!how )\w+ (?:et|and|y|to) |\w+: )?(?:(?:voulez|souhaitez)[- ]vous (?:vraiment )?|vous allez |veux[- ]tu (?:vraiment )?|tu vas |(?:do|are) you (?:really |sure you )?want to |you(?:'re| are) (?:about to )?"
               r"|quieres |quiere |vas a |va a |estas |oui, ?|yes, ?|si, ?)?(?:envoye[rz]|envoies|virer|send|sending|enviar|enviando|envias?|senden|sendest|sende|schicken?)"
               rf" (?:(?:maintenant|now|ahora|jetzt|les|la somme de|un montant de|the|the amount of|los|la cantidad de) )*(?:(?:a|to) \w+ (?:\w+ )?)?{_SUM}"
               rf"|^\W*(?:(?:mochten sie|mochtest du|wollen sie|ja,?|jetzt|sie|du|die) )*{_SUM}\s?(?:jetzt )?(?:an .{{1,60}}? )?(?:jetzt )?(?:senden|absenden|abschicken|schicken|verschicken|versenden)\b")
SENDS_ONLY_MONEY = rf"^(?:envoyer|send|enviar) (?:(?:maintenant|now|ahora) )?{_SUM}$|^(?:jetzt )?{_SUM}\s?(?:jetzt )?senden$"   # and nothing more: a row, a text
SENDS = (r"^(?:envoyer|send|enviar|(?:jetzt |das geld |geld )?(?:senden|absenden|abschicken|schicken|verschicken|versenden))"
         r"(?: (?:maintenant|now|ahora|de l argent|l argent|(?:the )?money|(?:el )?dinero))?$"
         r"|^(?:envoyer|send|enviar) (?:a|to) \w+(?: \w+){0,3}$|^an \w+(?: \w+){0,3} senden$")
# A send or a publication (sends_out), on plain words too. What says no to it, takes it back or only looks; and what opens the place to write it.
SENDS_NOT = (r"\b(?:ne (?:pas |plus |jamais )?|sans |sin |ohne |without |don t |do not |not |never |nicht |nie |no )(?:l |le |la |les |lo |it |this )?"
             r"(?:envoyer|send|enviar|senden|absenden|abschicken|verschicken|versenden|soumettre|submit|einreichen|publier|publish|post|publicar|postear|veroffentlichen|posten)\b"
             r"|^(?:annule[rz]?|cancel|undo|stop|arreter|anular|cancelar|deshacer)\b(?!.*\b(?:et|and|y|und)\b)|\b(?:abbrechen|ruckgangig(?: machen)?|zuruckziehen)$"
             r"|^(?:envoyer|send|enviar|senden) (?:et |and |y |und )?(?:recevoir|receive|recibir|empfangen)\b"
             r"|^(?:submit|send|envoyer|soumettre|lancer|enviar)(?: \w+)? (?:search|recherche|busqueda)$|^suche (?:absenden|senden|abschicken)$")
SENDS_LATER = (r"^(?:(?:envoyer|soumettre|publier) (?:un|une|des)|(?:send|submit|publish|post) (?:a|an|another)|(?:enviar|publicar|postear) (?:un|una|unos|unas)) \w"
               r"|^eine?n? (?:\w+ ){1,2}(?:senden|verschicken|versenden|posten)$|^(?:envoyer vers|send to|enviar a|senden an)$|^send feedback$|^enviar comentarios$|^feedback senden$")
# "Post" where it is what the button does, not « Enregistrer le post » nor "Post options".
POSTS = (r"^post\b(?! (?:options?|settings|details|menu|analytics|insights|activity|history|\d))|\b(?:and|et|y|und|yes|ok|okay|now|oui|si|ja) post\b|(?<!offene )(?<!offener )(?<!offenen )(?<!neuer )(?<!alle )\bposten$"
         r"|^envoi$|\b(?:valider|confirmer|lancer|programmer|planifier|finaliser) (?:l |cet |mon |votre |ton )envoi\b")
# These send the text that waits, and with none only open the place to write it.
ANSWERS = (r"^(?:repondre|repondez|poster|postez|tweete[rz]|tweet|twittern|tweeten|tuitear|twittear|commente[rz]|comment(?! (?:ca|faire|on|utiliser|trouver|fonctionne)\b)|comentar|kommentieren|partage[rz]|share|compartir|teilen|repost|reposter|reposten|repostear"
           r"|republier|retweet|retuitear|transfere[rz]|faire suivre|forward|reenviar|weiterleiten|mettre en ligne|diffuser|programme[rz]|planifie[rz]|schedule|programar|planen|reply|responder|(?:allen )?antworten)\b"
           r"|^(?:update|add|save|leave|create|submit|close with|ajouter|enregistrer|laisser|creer|modifier|mettre a jour|anadir|agregar|guardar|crear|actualizar) (?:\w+ )?"
           r"(?:comment|commentaire|reply|reponse|comentario|respuesta|issue|tweet|publication|publicacion)$|^(?:kommentar|antwort|beitrag) (?:hinzufugen|speichern|erstellen|aktualisieren|abgeben)$")
# And these, where that text is a message or a comment on a page: beside « Nom », they save a form.
DONE = (r"^(?:ok|okay|valider|confirmer|enregistrer|sauvegarder|terminer|termine|creer|mettre a jour|save|update|create|done|confirm|go|guardar|aceptar|confirmar|crear|actualizar|listo|speichern|fertig|erstellen"
        r"|aktualisieren|bestatigen)$")
# A button whose name says nothing: its kind, or the drawing on it.
NAMELESS = r"^(?:button|bouton|boton|schaltflache|image|icone?|icono|symbol|bild|img|svg)$|^(?:fleche|arrow|flecha|pfeil)\b|^(?:avion en papier|paper plane|avion de papel|papierflieger)$"
# What the model calls such a button when it is not the one that sends.
OTHER_ICON = (r"\b(?:emojis?|emoticones?|stickers?|gifs?|joindre|jointe|attach\w*|adjuntar|anhang|anhangen|fichiers?|files?|archivos?|dateien?|photos?|images?|fotos?|imagen|bild(?:er)?|camera|camara|kamera|micro\w*|mikrofon"
              r"|voix|vocal|voice|audio|appel\w*|call|llamada|anruf\w*|video\w*|menu|options?|plus|more|mas|mehr|recherche\w*|search|buscar|suche\w*|profil\w*|perfil|retour|back|atras|zuruck|fermer|close|cerrar|schliessen"
              r"|parametres|reglages|settings|ajustes|einstellungen|infos?|details?|notifications?|nouvelle?|new|nuevo|neue?|filtr\w*|gras|bold|italique|italic|format\w*|mentions?|fil|thread)\b")
# The box of a message or a comment, by its name; and the fields of a chat app that are none.
WRITES_TO = (r"^(?:message|messagerie|nachricht|mensaje)\b|\b(?:un|a|your|votre|ton|einen?|una?|le|du) (?:message|nachricht|mensaje|comment|commentaire|comentario|kommentar|reply|reponse|respuesta|antwort|post|tweet)\b"
             r"|^(?:repond\w*|reply|reponse|antwort\w*|respond\w*|respuesta|comment\w*|coment\w*|kommentar\w*)\b|\b(?:votre|ta|your|deine|ihre|tu|su) (?:reponse|reply|antwort|respuesta)\b"
             r"|quoi de neuf|what s (?:happening|on your mind|new)|que (?:esta pasando|estas pensando)|was (?:gibt s neues|machst du gerade)|souhaitez vous discuter|want to talk about|join the conversation|\bkommentar\b"
             r"|\bnachricht (?:an|schreiben|eingeben)\b")
NO_MESSAGE = (r"^(?:ajouter un |add a |add |anadir un |titel |einen )?(?:titre|title|titulo|titel)\b|^query$|\bou (?:\w+ ){1,3}aller$|\bwhere (?:\w+ ){1,5}go$|\b(?:a donde|adonde) (?:\w+ ){1,3}ir$|\bwohin\b")
# Beside an order, in the Hermes window: what does not hand it over.
AGENT_ASIDE = (r"\b(?:stop\w*|arret\w*|interrompre|cancel\w*|annul\w*|detener|abbrechen|joindre|attach\w*|adjuntar|anhang\w*|fichiers?|files?(?! d attente)|images?|photos?|model\w*|provider|fournisseur|session\w*|sesion\w*|sitzung\w*"
               r"|nouve(?:au|lle)|new|nuev[oa]|neue?s?|conversations?|chats?|copi\w*|copy|kopier\w*|parametres|reglages|settings|ajustes|einstellungen|fermer|close|cerrar|schliessen|reduire|agrandir|minimi\w*|maximi\w*"
               r"|voice|voix|voz|stimme|micro\w*|mikrofon|dict\w*|dikt\w*|menu|sidebar|barre|recherche\w*|search|buscar|suche\w*|supprimer|delete|eliminar|loschen|effacer|clear|expand|collapse|profil\w*|skills?|effort"
               r"|plein ecran|full ?screen|aide|help|ayuda|hilfe|retour|back|atras|zuruck|outils|tools|plus|more|mas|mehr)\b")
# In a document these keys make a page, run a cell or a query, or tick a line.
DOCUMENTS = (r"\bgoogle (?:docs|sheets|slides|keep)\b|\bmicrosoft (?:word|excel|powerpoint|onenote)\b|\b(?:docx?|xlsx?|pptx?|ods|odt|ipynb)\b|\bnotion\b|\bcolab\b|\bjupyter\w*|\boverleaf\b|\bairtable\b|\bonenote\b"
             r"|^(?:(?:microsoft )?(?:word|excel|powerpoint|onenote)|winword|powerpnt|pages|numbers|keynote|libreoffice\b.*|soffice|(?:writer|calc|impress)|textedit|notepad|bloc notes|editor|notes|onenote|finder|preview|obsidian|tableplus|dbeaver|datagrip|reminders|rappels|recordatorios|erinnerungen)$")
# Another computer's screen: nothing tells what is in front there.
SCREENS = (r"mstsc|msrdc|remote ?desktop|bureau a distance|escritorio remoto|anydesk|teamviewer|parsec|rustdesk|remmina|\bvnc|vncviewer|citrix|nomachine|screen sharing|partage d ecran|virtualbox|vmware|vmconnect|hyper v|parallels|\butm\b"
           r"|\bqemu|virt (?:viewer|manager)")
# The labels of a transfer's form. A mail about one has a subject, or a place for its message, and « À » is its own field too.
HOW_MUCH = r"^(?:montant|amount|importe|cantidad|betrag|you send|vous envoyez|envias|sie senden)\b"
TO_WHOM = r"^(?:destinataire|beneficiaire|recipient|payee|beneficiary|destinatario|beneficiario|empfanger(?:in)?)\b"
TO = r"^(?:to|pour|a|an|para)$"
SUBJECT = r"^(?:objet|subject|asunto|betreff)$"
WRITES = r"\b(?:message|mensaje|nachricht\w*)\b"
CONSENT = {"allows": ALLOWS, "ordinary": ORDINARY, "allows_alone": ALLOWS_ALONE, "opens": OPENS, "grants": GRANTS, "wants_what": WANTS_WHAT, "yours": YOURS, "own": rf"\b(?:{_OWN})\b",
           "refuses": REFUSES, "closes": CLOSES, "aside": ASIDE, "accepts": ACCEPTS, "cookies": COOKIES, "banner": BANNER, "asks_cookies": ASKS_COOKIES, "held": HELD, "panes": PANES,
           "sends_money": SENDS_MONEY, "sends_only_money": SENDS_ONLY_MONEY, "sends": SENDS, "how_much": HOW_MUCH, "to_whom": TO_WHOM, "to": TO, "subject": SUBJECT, "writes": WRITES,
           "sends_not": SENDS_NOT, "sends_later": SENDS_LATER, "posts": POSTS, "answers": ANSWERS, "done": DONE, "nameless": NAMELESS, "other_icon": OTHER_ICON, "writes_to": WRITES_TO, "no_message": NO_MESSAGE,
           "agent_aside": AGENT_ASIDE, "documents": DOCUMENTS, "screens": SCREENS}

# Chat apps, where Return sends. Mail apps are left out: there it only starts a new line.
CHAT_APPS: tuple[str, ...] = ("whatsapp", "slack", "teams", "discord", "telegram", "signal", "messenger", "skype", "viber", "mattermost", "beeper", "wechat", "weixin", "zulip", "rocketchat", "webex",
                             "kakaotalk", "threema", "ferdium", "rambox", "googlechat", "phoneexperiencehost", "phonelink", "lienavecletelephone", "smartphonelink", "enlacemovil")
# These only by their whole name: a pipeline is no LINE.
CHAT_NAMES: tuple[str, ...] = ("element", "zoom", "zoomworkplace", "line", "wire", "texts", "franz")
# A page of messages, in a site that has others, by the parts of its title.
CHAT_PAGE = (r"^(?:messages|mensajes|nachrichten|chat|chats) x$|^element(?: \d+)?(?: ;|$)|(?:^|; )chat$|\b(?:messagerie|messaging|mensajes|nachrichten)\b.*; linkedin\b"
                           r"|^(?=.*\binstagram\b).*\b(?:messages|direct|chats|mensajes|nachrichten)\b")
CONSENT.update(chats="|".join(CHAT_APPS), chat_names=rf"^(?:{'|'.join(CHAT_NAMES)})$", chat_sites=rf"^(?:{'|'.join(CHAT_APPS)})$", chat_page=CHAT_PAGE)
_CONSENT = {name: re.compile(pattern) for name, pattern in CONSENT.items()}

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
                "opt": "alt", "enter": "return", "del": "delete", "forwarddelete": "delete", "esc": "escape"}


_MODIFIERS = frozenset({"cmd", "ctrl", "alt", "shift", "fn"})


def canon_keys(keys: str) -> str:
    """One spelling for a shortcut: "Control-Enter", "ctrl+return" and "return+ctrl" are all "ctrl+return"."""
    parts = [p for p in re.split(r"\s*[+-]\s*|\s+", str(keys or "").strip().lower()) if p]
    parts = [_KEY_ALIASES.get(p, p) for p in parts]
    if not parts:
        return ""
    mods = sorted({p for p in parts if p in _MODIFIERS} - {"fn"})   # it changes nothing of what a key sent does
    return "+".join(mods + [p for p in parts if p not in _MODIFIERS])

def ends_line(keys: str) -> bool:
    """These keys are a Return, whatever is held with it: in a terminal, the line runs."""
    *held, key = canon_keys(keys).split("+")
    return key.replace("_", "") in ("return", "kpenter", "numenter", "numpadenter") or "ctrl" in held and key in ("j", "m")


def presses(keys: str, dialog: bool = False) -> bool:
    """These keys press the button that has the keyboard; in a ``dialog``, a letter presses the one that has it underlined."""
    combo = canon_keys(keys)
    return ends_line(keys) or combo in ("space", "shift+space") or dialog and re.fullmatch(r"(?:alt\+)?[a-z]", combo) is not None


def typed_keys(text: str) -> str:
    """What typing ``text`` presses when no field takes it: a line break is a Return, blanks alone a space."""
    return "return" if re.search(r"[\r\n]", text) else "space" if text and not text.strip() else ""


def pressed_keys(args: dict[str, Any]) -> str:
    """The keys of one call of computer_use; "" for the mouse."""
    return {"key": str(args.get("keys") or ""), "type": typed_keys(str(args.get("text") or ""))}.get(str(args.get("action")), "")


def may_run(keys: str) -> bool:
    """In a terminal these keys may run the line as Return does (Ctrl+O, Alt+A), or hand it to another program (Ctrl+X)."""
    *held, key = canon_keys(keys).split("+")
    return "cmd" not in held and len(key) == 1 and ("ctrl" in held and key in "jmox" or "alt" in held and key.isalpha() and key not in "bdf")


INPUT_ACTIONS: frozenset[str] = frozenset({
    "click", "double_click", "right_click", "middle_click", "drag", "scroll", "type", "key", "set_value",
})
CLICK_ACTIONS: frozenset[str] = frozenset({"click", "double_click", "right_click", "middle_click"})

_HOST_RE = re.compile(r"(?<![A-Za-z0-9@.-])((?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63})(?![A-Za-z0-9-])")
_SEP = "[ .\\-\u00a0\u202f\u2010-\u2015\u2212]"  # space, dot, hyphen, no-break spaces, dashes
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


def plain(text: str) -> str:
    return _plain(text)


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


# How a card's number begins, and how long it is then: other figures typed one after the other seldom look like one.
_CARD_RE = re.compile(r"4\d{15}(?:\d{3})?|5\d{15}|2[2-7]\d{14}|6\d{15}(?:\d{3})?|35\d{14}|3[47]\d{13}|3[0689]\d{12}")
_PIECE_RE = re.compile(r"(?=.*\d|.{1,4}$)[A-Z0-9]{1,34}")
PIECES = 34   # an IBAN given sign by sign


def never_typed(kind: str) -> str:
    return f"Talaria: typing {'a card number' if kind == 'card' else 'an IBAN'} is never done by the agent. The user types it."


def pieces_of(text: str) -> list[str]:
    """What a typed text puts in each box, when it may be a part of a number; "" for anything else, which ends the number."""
    boxes = [re.sub(r"[\s.\-/]", "", box).upper() for box in re.split(r"[\t\r\n]+", text)]
    return [box if _PIECE_RE.fullmatch(box) else "" for box in boxes]


def payment_in_pieces(pieces: list[str]) -> Optional[str]:
    """'card' or 'iban' when the last of these pieces completes one, typed box after box."""
    for start in range(len(pieces)):
        whole = "".join(pieces[start:]) if all(pieces[start:]) else ""
        if _CARD_RE.fullmatch(whole) and _luhn_ok(whole):
            return "card"
        if whole and _IBAN_SIZE.get(whole[:2]) == len(whole) and _iban_ok(whole):
            return "iban"
    return None


# ── What never leaves this computer: cards, IBANs, keys, passwords ───────────
# Covered at the exits only (a model, a voice, a journal, a trace); inside, a name stays whole. The same rules as Mask.swift,
# held together by tests/secrets.json. Nothing to do with contains_payment_secret, which stops what is typed.
MARK = "[masqué]"
_GAP = "[ \\t\\r\\n.\\-_\u00a0\u00b7\u2000-\u200b\u200e\u202f\u2060\u2010-\u2015\u2212]"   # up to three of them between two groups
_NEXT_RE, _FIGURES_RE = re.compile(_GAP + "{1,3}"), re.compile(r"\d+")
_COUNTRY_RE = re.compile(rf"(?:(?<![A-Za-z0-9])|(?<=(?i:iban)))(?=([A-Za-z]{{2}}{_GAP}?\d{{2}}(?:{_GAP}{{0,3}}[A-Za-z0-9]){{11,30}}))")
_IBAN_SIZES = "AD24AE23AL28AT20AZ28BA20BE16BG22BH22BR29BY28CH21CR22CY28CZ24DE22DK18DO28EE20EG29ES24FI18FO18FR27GB22GE22GI23GL18GR27GT28HR21HU28IE22IL23IQ23" \
              "IS26IT27JO30KW30KZ20LB28LC32LI21LT20LU20LV21MC27MD24ME22MK19MR27MT31MU30NL18NO15PK24PL28PS29PT25QA29RO24RS22SA24SE24SI19SK24SM27ST25SV28TL23TN24TR26UA29VA22VG24XK20"
_IBAN_SIZE = {_IBAN_SIZES[i:i + 2]: int(_IBAN_SIZES[i + 2:i + 4]) for i in range(0, len(_IBAN_SIZES), 4)}
_CARD_GROUPS = {(4, 4, 4, 4), (4, 6, 5), (4, 6, 4), (4, 4, 4, 3), (4, 4, 4, 4, 3)}
_CARD_WORD_RE = re.compile(r"(?i)cart[ea]|card|karte|tarjeta|diners|visa|cb\b")
_W = r"[A-Za-z0-9_\-]"
_WORDS = r"(?:[A-Z]?[a-z]+(?:[A-Z][a-z]{2,})*|[A-Z]{2,5})"   # « TypeScript », « HTML »
_KEYS_RE = re.compile("(?<![A-Za-z0-9])(?:" + "|".join((
    rf"sk-(?={_W}*\d){_W}{{16,}}", r"(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}", r"gh[pousr]_[A-Za-z0-9]{30,}", r"github_pat_\w{30,}", rf"glpat-{_W}{{20,}}",
    r"xox[abeprs]-[A-Za-z0-9\-]{10,}", r"(?:AKIA|ASIA)[A-Z0-9]{16}", rf"AIza{_W}{{30,}}", r"AQ\.[\w\-.]{16,}", rf"ya29\.{_W}{{20,}}", r"eyJ[\w\-]{10,}\.[\w\-.]{10,}",
    rf"SG\.{_W}{{16,}}\.{_W}{{16,}}", r"hf_[A-Za-z0-9]{30,}", r"npm_[A-Za-z0-9]{30,}", rf"pypi-{_W}{{40,}}", r"xkeysib-[A-Za-z0-9\-]{40,}", r"whsec_[A-Za-z0-9+/=]{20,}",
    r"gsk_[A-Za-z0-9]{20,}", rf"GOCSPX-{_W}{{16,}}", r"shp(?:at|ca|ss|pa)_[a-fA-F0-9]{24,}", rf"\d{{8,10}}:AA{_W}{{30,}}")) + ")"
    r"|(?<=[Bb]earer )[\w\-.=+/]{16,}|(?<=[Bb]asic )(?!" + _WORDS + r"(?:/" + _WORDS + r")*(?![A-Za-z0-9+/=]))[A-Za-z0-9+/]{12,}={0,2}|(?<=://)[^/\s:@]+:[^/\s@]+(?=@)|(?<=hooks\.slack\.com/services/)[^\s\"'«»]{20,}")
# What is written after a name that says key or password, in a text or in a line of the list (« champ «Mot de passe» = «…» »).
_NAMED_RE = re.compile(r"(?i)(?:secret|token|api[ _\-]?key|cl[ée] api|clave api|api-schl[üu]ssel|(?:secret|private|encryption|signing|account|access|master)[ _\-]?key(?:_id|_base)?)[\"'»]?\s*[:=]\s*[\"'«]?([^\s\"'«»]{16,})")
_PASSWORD_RE = re.compile(r"(?i)(?:mot de passe|\bmdp|pass(?:word|wd|phrase|wort)|(?:\b|_)pass(?=\s*=)|\bpwd|contrase[ñn]a|kennwort)[^:=\n]{0,20}[:=]\s*[\"'«]?([^\s\"'«»]{4,})")
# The title of a field where one is typed, not what is said about it.
_ASKING_RE = re.compile(r"(?i)(?:mot de passe|\bmdp|pass(?:word|wd|phrase|wort)|(?:\b|_)pass(?=\s*=)|\bpwd|contrase[ñn]a|kennwort)(?!s\b)|(?:cl[ée] (?:wi-?fi|de s[ée]curit[ée])|(?:wi-?fi|network security) key"
                        r"|(?:wlan|wi-?fi|netzwerksicherheits)-?schl[üu]ssel|clave (?:wi-?fi|de red|de seguridad))\b")
_ABOUT_RE = re.compile(r"(?i)oubli|forgot|olvid|vergess|expir|caduc|l[äa]uft ab|longueur|length|l[äa]nge\b|longitud|manager|gestor")
# « Votre mot de passe expire le : 15/01/2027 ». With no such word, a date may be the password.
_DATE_RE = re.compile(r"\d{1,4}([-/.])\d{1,2}\1\d{1,4}[.,;)]*")
_DATED_RE = re.compile(r"(?i)expir|chang(?:ed\b|é)|modifi(?:ed\b|é|cation)|updated\b|\blast\b|derni[èe]re|jusqu|\buntil\b|\bvalid|caduc|\bvence|cambiad|[úu]ltim|abl[äa]uf|l[äa]uft|ge[äa]ndert|g[üu]ltig|zuletzt")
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
    found += [m.span(1) for m in _PASSWORD_RE.finditer(text) if _ODD_RE.search(m.group(1))
              and not (_DATE_RE.fullmatch(m.group(1)) and _DATED_RE.search(text, max(0, m.start() - 40), m.start(1)))]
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
    if signs[:2].isalpha() and signs[2:4].isdigit() and run[:3] != "sk_" and "-" not in run[:3]:   # a country, or a few words and an amount
        return [m.span()] if signs[:2].upper() in _IBAN_SIZE and sum(ch.isdigit() for ch in signs) * 2 >= len(signs) else []
    return [m.span()]


def _joined(places: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    joined: list[tuple[int, int]] = []
    for a, b in sorted(places):
        if joined and a <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(b, joined[-1][1]))
        else:
            joined.append((a, b))
    return joined


def _marked(text: str, places: Iterable[tuple[int, int]]) -> str:
    for a, b in reversed(_joined(places)):
        text = text[:a] + MARK + text[b:]
    return text


def cover(text: str, limit: int = 0) -> str:
    """The text with « [masqué] » in place of each card, IBAN, key and password. ``limit``: the length at which it may have
    been cut (0: it is whole)."""
    return _marked(text, _hidden(text) + (_cut_open(text, 0, len(text)) if limit and len(text) >= limit else []))


STANDS_FOR = f"Talaria: “{MARK}” stands for a number, a key or a password that is hidden from you. It is never typed: the user types the real one."


def marked(text: str) -> bool:
    """MARK is in it, as a model writes it back, or as an address does. « (masqué) » is an ordinary word."""
    return re.search(r"(?i)\[\s*masqu[ée]\s*\]", unquote(text)) is not None


def hidden_in(text: str) -> list[str]:
    """What `cover` takes out of it: for the person's own eyes."""
    return [text[a:b] for a, b in _joined(_hidden(text))]


def covered(value: Any) -> Any:
    """An answer with each of its texts covered."""
    if isinstance(value, str):
        return cover(value)
    if isinstance(value, (list, tuple)):
        return [covered(item) for item in value]
    return {key: covered(item) for key, item in value.items()} if isinstance(value, dict) else value


def password_title(text: str) -> bool:
    """« Mot de passe : », « Confirm password »: the title of a field, not a sentence."""
    return len(text.split()) <= 7 and _ASKING_RE.search(text) is not None and not _ABOUT_RE.search(text) and not re.search(r"[:=]\s*\S", text)


def titled(box: Any, title: Any) -> bool:
    """Whether what is in this frame stands just under that title, or on its right."""
    below = title[1] + title[3] - 2 <= box[1] < title[1] + 3 * title[3] and abs(box[0] - title[0]) < max(40, 2 * title[3])
    beside = abs(title[1] + title[3] / 2 - box[1] - box[3] / 2) < title[3] * .6 and 0 <= box[0] - title[0] - title[2] < title[3] * 15
    return below or beside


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


def _pasted(text: str) -> str:
    """The host of the address someone pastes or types; "" when it is not one, whole."""
    text = text.strip().lower()
    if "@" in text and "://" not in text:
        return ""   # an e-mail address
    host = re.sub(r"^.*@|:\d+$", "", re.split(r"[/?#]", re.sub(r"^https?://", "", text))[0]).strip(".")
    try:
        host = host.encode("idna").decode()   # as a browser gives it
    except UnicodeError:
        return ""
    return host if hosts_in(host) == [host] else ""


def bare_domain(kept: str) -> str:
    """A site of the user's list: « https://www.mabanque.fr/login », pasted in Hermes's settings, used to protect nothing."""
    return re.sub(r"^www\.(?=[^.]+\.)", "", _pasted(kept) or kept.strip().lower().lstrip("."))


def site_of(text: str) -> str:
    """The whole site of a pasted address (espace-client.mabanque.fr/login: mabanque.fr); "" when it is none, or nobody's:
    with « co.uk » or « github.io », every site that ends so would be closed."""
    host = _pasted(text)
    return _site(host) if host and _site("x." + host) == _site(host) else ""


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
_DRAWN = "\u00a9\u00ae\u203c\u2049\u2100-\u2bff\u3030\u303d\u3297\u3299\U0001f000-\U0001faff"
# Those, and what moves the cursor. Not the two that are part of the emoji they are in: without them, that is another drawing.
_CODED_RE = re.compile(rf"(?<=[{_DRAWN}])\ufe0f|(?<=[0-9#*])\ufe0f(?=\u20e3)|(?<=[{_DRAWN}\ufe0f])\u200d(?=[{_DRAWN}])"
                       rf"|([\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029]|{UNSEEN.pattern})")


def exact(text: str) -> str:
    """A text as a yes is asked for it: nothing folded nor cut, a sign that nobody sees told by its code."""
    return _CODED_RE.sub(lambda sign: f"⟨U+{ord(sign[1]):04X}⟩" if sign[1] else sign[0], text.replace("\r\n", "\n"))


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
# Files read each time a session starts, or that say who may come in: who writes there stays.
_KEPT = r"(?:\.ssh/|\w+_keys\b|\.(?:bash|zsh)rc|\.(?:bash_|z)?profile|\.zshenv|LaunchAgents|/etc/|sudoers|Startup)"
_GETS = r"\b(?:curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod)\b"
# What erases or formats, sends a file out, runs what was just downloaded, or hides what it runs.
RISKY: tuple[str, ...] = (
    _AT + r"(?:(?:rm|rmdir|unlink|shred|srm|rimraf|remove-item|ri|clear-content|clear-recyclebin|format-volume|wipefs|diskpart|mshta|regsvr32|rundll32|bitsadmin|scp|sftp)"
          r"(?:\.exe)?[\"']?\s+\S|format(?:\.com)?\s+\w:|dd\s.*\bof=|diskutil\s+(?:(?:apfs|cs)\s+)?(?:erase|partition|zero|secure|reformat|delete)|tmutil\s+delete|trash-(?:put|empty)\b|gio\s+trash\s"
          # "Del 3 al 5" and "del users[name]" are no files.
          r"|(?:del|erase|rd|trash)\s+(?:(?:/\w+\s+)+\S|[\"']?[^\s\[\]()]*(?:[\\/*:~]|\.\w)[^\s\[\]()]*(?=[\"'\s;&|)]|$)))",
    r"^[ \t]*(?::[ \t]*)?>[ \t]*[^\s>&]+\.\w+[ \t]*$",
    # Anything that is given a whole disk, whatever its name, but what only looks at it or mounts it.
    r"^(?![ \t]*(?:sudo\s+)?(?:ls|lsblk|blkid|df|stat|file|smartctl|mount|umount|diskutil\s+(?:info|list))\b).*[\s=]/dev/(?:r?disk\d|[shv]d[a-z]|xvd[a-z]|nvme\d|mmcblk\d|mapper/|md\d|dm-\d|disk/)",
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
    r"(?:>|\btee\b(?:\s+-a)?)\s*\S*" + _KEPT +
    # Copied, moved or linked onto one: the last name is where it goes. Downloaded or edited in place.
    r"|" + _AT + r"(?:cp|mv|install|ln|rsync|ditto|copy|move|copy-item|move-item)(?:\.exe)?\s[^\n;|&]*\s[\"']?[^\s;|&]*" + _KEPT + r"[^\s;|&]*[ \t]*(?:$|[;|&])"
    r"|" + _GETS + r"[^\n;|&]*\s(?:-o|--output(?:-document)?|-outfile)[\s=]*\S*" + _KEPT +
    r"|" + _AT + r"sed\b(?=[^\n;|&]*\s(?:-i|--in-place))[^\n;|&]*" + _KEPT +
    r"|\bcrontab\s+(?!-l)\S|\blaunchctl\s+(?:load|bootstrap|submit)\b|\bschtasks\s.*/create\b",
    # Downloaded, then run, however far behind.
    _GETS + r"[\s\S]*?(?:;|&&|\n)\s*(?:sudo\s+)?(?:chmod\s|(?:ba|z)?sh\s|python[\d.]*\s|node\s|open\s|start(?:-process)?\s|source\s|&\s|\.?[\\/]|\.\s|~|\S*/|[\w-]+\.(?:exe|bat|cmd|msi|ps1)\b)",
)
LONG_COMMAND = 20_000   # characters: more is not looked through, and no question can show it whole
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
        words = _plain(part).split()
        words = words[words[:1] in (["sudo"], ["doas"]):][:3]
        if len(words) > 1 and re.search(rf"\b{words[0][:4]}\w* {' '.join(words[1:])}\b", there) and not _told(" ".join(words), said):
            return True
    return False


# Search engines and the like, by their exact addresses: what is looked for goes to them, not to a stranger.
_SEARCH_RE = re.compile(r"(?i)(?:www\.)?google\.(?:com|fr|es|de|at|ch|be|lu|it|pt|nl|ca|ie|co\.uk|com\.(?:mx|ar|co))/(?:(?:search|maps)\b|$)|maps\.(?:google|apple)\.com/"
                        r"|(?:www\.)?bing\.com/(?:search|images/search|maps)\b|duckduckgo\.com/(?:\?|$)|(?:www\.)?(?:qwant\.com/\?|ecosia\.org/search\b|startpage\.com/(?:do|sp)/)"
                        r"|search\.brave\.com/|(?:www\.)?youtube\.com/results\b|(?:[a-z-]+\.)?wikipedia\.org/")
# Where anybody has a page of their own under a known name: the name before it is the site.
_SHARED_HOSTS = frozenset("""github.io gitlab.io pages.dev workers.dev vercel.app netlify.app web.app firebaseapp.com herokuapp.com onrender.com fly.dev blogspot.com
    wordpress.com wixsite.com weebly.com webflow.io notion.site myshopify.com azurewebsites.net cloudfront.net amazonaws.com surge.sh glitch.me repl.co""".split())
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


def slips_out(url: str, said: str, seen: str, front: tuple[str, str] = ("", ""), blind: bool = False) -> bool:
    """An address that would carry to a site what was read, web_extract's above all, that nobody sees. The screen or a page
    gave this site, and neither the user nor that page wrote this address. On the site they have in front, only a number or
    an e-mail address read on the screen counts. ``blind``: a picture was read too, and it may have given any site."""
    host, tail = _address(url)
    address = f"{host}/{tail.lstrip('/')}"
    if _SEARCH_RE.match(address) or not _ANYBODY_S_RE.match(address) and _told(_site(host), said) or _written(host, tail, seen) or not blind and not _there(host, seen):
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
            **({"carries": True, "address": url} if slips_out(url, said, seen, front) else {})}


def mark(name: str, args: dict[str, Any], *, said: str, seen: str, asks: Optional[str] = None, line: Iterable[str] = (), field: str = "", known: str = "",
         front: tuple[str, str] = ("", ""), offered: bool = False) -> dict[str, Any]:
    """What the hands cannot know of a gesture. ``said``: the user's words in this request; ``seen``: all that was read on
    the screen and on pages; ``asks``: the same without the user's own terminal and code editor, where a command is their
    work; ``line``: the pieces typed since the last Return; ``field``: what was typed before it in the same field; ``front``: the window in front when they asked;
    ``offered``: Talaria offered to hand it to their agent, and they said yes.
    "from": "user", that text stands as it is in what they said; "screen", it was read there and they did not say it; absent, the model wrote it.
    "to": e-mail addresses in it that they neither said nor have in their notes (``known``); "agent": they spoke of theirs.
    "asked": they asked for that very thing: a paste, Return, or their agent. "show": the address of a site they did not
    name, to be shown a few seconds unless "site" is the one in front; "carries": something read would leave with it, whose whole "address" a yes is asked for."""
    agent: dict[str, Any] = {"agent": True} if offered or _AGENT_RE.search(_plain(said)) else {}
    if name == "type_text":
        text = str(args.get("text") or "")
        strangers = _strangers(text if _MAIL_RE.search(text) else field + text, said, known)
        found: dict[str, Any] = {**agent, **({"to": ", ".join(strangers)[:200]} if strangers else {})}
        if args.get("submit") and _ENTER_RE.search(_fold(said)):
            found["asked"] = True
        if _ADDRESS_RE.fullmatch(whole := (field + text).strip()):
            found.update(_shows(whole, False, said, seen, front, known))
        if text.strip() and re.search(rf"(?<!\w){re.escape(text.strip())}(?!\w)", said):   # to the letter: what the voice made of it is Talaria's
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
        return _shows(plain_address(url), bool(_LINK_ASKED_RE.search(_plain(said))) and _written(*_address(url), seen), said, seen, front, known)
    if name == "ask_agent":
        return {**({"asked": True} if agent else {}),
                **({"from": "screen"} if _read(str(args.get("task") or ""), said, seen) else {})}
    return {}


# ── A payment, a deletion or an access: the user says yes first ─────────────────────────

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
_AMOUNT_RE = re.compile(rf"{_MONEY}\s?(\d[\d\s.,']*)|(\d[\d\s.,']*){_MONEY}")
_NUMBER_RE = re.compile(r"\d[\d\s.,']*")
# What tells one thing from the next in a button's name: a file with its extension, a name in quotes.
_ONE_THING_RE = re.compile(r"\w\.(?=[a-z0-9]*[a-z])[a-z0-9]{2,5}(?![a-z0-9])|[\"“„«][^\"“”„«»]{2,}[\"“”»]", re.I)
_ALL_RE = re.compile(r"\b(?:tout|tous|toutes|all|everything|todos?|todas|alles?)\b")
_PRESSED = frozenset({"bouton", "menu", "image", "contrôle", ""})   # "": a control with no name of its own
_SMALL_WINDOW = 20   # controls: a dialog, not the app's own window
_DIALOG_REACH = 6    # controls: how far a dialog's buttons stand from its words
_ACCESS_REACH = 20   # the same, for a page that first lists all that the access is for
_TEXTS = ("texte", "contrôle", "image")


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


def sends_out(names: Iterable[tuple[str, str]], waits: str = "") -> str:
    """"send" or "publish" when one of these controls (kind, name) does it, else "": a field named after it, or a row that speaks of it, does not.
    ``waits``: a "text" typed here has not left, or a "message", in its own box on a page: « Répondre » sends it then, and « OK »."""
    does = [_sends_out(kind, label, waits) for kind, label in names]
    return "send" if "send" in does else "publish" if "publish" in does else ""


def _sends_out(kind: str, label: str, waits: str) -> str:
    if _says("sends_not", label) or not waits and _says("sends_later", label):
        return ""
    if _does(kind, label, SEND_WORDS):
        return "send"
    button = kind in _PRESSED or bool(waits) and kind == "lien"   # a link called "Post" opens the place to write one
    if _does(kind, label, PUBLISH_WORDS) or _opens_to_all(kind, label) or button and _says("posts", label) or kind in ("ligne", "texte") and _plain(label) in ("post", "posten"):
        return "send" if "envoi" in _plain(label) else "publish"
    return "send" if waits and button and (_says("answers", label) or waits == "message" and _says("done", label)) else ""


def _opens_to_all(kind: str, label: str) -> bool:
    """This opens a link to everyone: a radio or a box does it as a button does."""
    return _does("bouton" if kind in ("onglet", "case") else kind, label, _TO_ALL)


def opens_to_all(window: Iterable[tuple[str, str]]) -> str:
    """The choice in this window that opens a link to everyone: Return, or a space, may take it."""
    return next((label for kind, label in window if kind != "texte" and _opens_to_all(kind, label)), "")


def nameless(label: str) -> bool:
    """The name of a button that tells nothing of it: none, its kind, an arrow. Not the cross that closes, nor the « + » that adds."""
    return label.strip() not in _SIGNS and (not _plain(label) or _says("nameless", label))


def other_icon(called: str) -> bool:
    """The model takes this button for one that sends nothing."""
    return _says("other_icon", called)


def writes_to(field_name: str) -> bool:
    """The box of a message, a comment or a post, by its name."""
    return _says("writes_to", field_name)


def no_message(field_name: str) -> bool:
    """A field that Return sends nothing from, even in a chat: who gets it, a search, a title, where to go."""
    return not writes_to(field_name) and (receives(field_name) or _says("no_message", field_name))


def hands_over(label: str) -> bool:
    """In the Hermes window, a button that may hand over the order beside it: any that is not known to do something else."""
    return not _says("agent_aside", label)


def is_document(app: str, title: str) -> bool:
    """A document is in front, in its app or on its page."""
    return _says("documents", _PROGRAM_RE.sub("", app or "")) or any(_says("documents", part) for part in _page_title(app or "", title or "") or [])


def is_screen(app: str) -> bool:
    """Another computer's screen."""
    return _says("screens", app or "")


def _orders(kind: str, label: str) -> bool:
    return kind in ("bouton", "contrôle", "") and (_does(kind, label, ORDER_WORDS) or bool(amounts(label)) and _does(kind, label, PRICED_WORDS))


def is_bin(name: str) -> bool:
    """« Corbeille », « Corbeille, 12 messages », "Trash (3)"; not « Corbeille.txt »."""
    return re.split(r"\s*[,(\[–—]|\s+-\s|\s+\d", _fold(name))[0] in _BINS


@lru_cache(maxsize=4096)
def _says(rule: str, label: str) -> bool:
    return _CONSENT[rule].search(_plain(label)) is not None


def _allows(kind: str, label: str) -> bool:
    """A control of this kind, called so, gives an access. A question in a text only asks for it."""
    if kind in _PRESSED or kind == "case":
        return not label.rstrip().endswith("?") and (kind in ("bouton", "menu", "case") or label.count(" ") < 8) and _says("allows", label) \
            and not _says("ordinary", label) and (kind != "case" or _says("opens", label))
    return kind in ("lien", "ligne", "texte") and _says("allows_alone", label)


def _about_cookies(name: tuple[str, str], window: list[tuple[str, str]], title: str, app: str) -> bool:
    """« Tout autoriser », in the banner of a page: its name says nothing else, and the last words before it are about cookies. Or « Autoriser » under a video held back."""
    if not _says("banner", name[1]):
        return False
    if _says("cookies", name[1]):
        return True
    asked = dict(_accesses(window, title, app)) if on_web(app, title) else {-1: ""}
    if name not in window or -1 in asked or _named_so(window, asked):
        return False
    speaks = lambda i: window[i][0] in _TEXTS and _says("cookies", window[i][1])  # noqa: E731

    def in_banner(at: int) -> bool:
        before = range(at - 1, max(-1, at - 1 - _ACCESS_REACH), -1)
        if (said := next((i for i in before if i in asked or speaks(i)), None)) is not None:
            return said not in asked
        beside = window[max(0, at - 2):at]
        return any(_says("held", text) for _, text in beside) and not any(_says("own", text) or _says("yours", text) for _, text in beside) \
            or not asked and any(map(speaks, range(at + 1, min(len(window), at + 1 + _DIALOG_REACH))))
    return all(in_banner(at) for at, control in enumerate(window) if control == name)


def _named_so(window: list[tuple[str, str]], asked: dict[int, str]) -> bool:
    """Who asks has a name that speaks of cookies: no word on them can be trusted then."""
    return any(re.search(r"\b(?:cookie|traceur|tracker)", _plain(f"{window[i - 1][1] if i > 0 else ''} {said}")) for i, said in asked.items())


def _accesses(window: list[tuple[str, str]], title: str, app: str) -> list[tuple[int, str]]:
    """The sentences in front that say who asks for an access, and for what, each with its place."""
    web, found = on_web(app, title), []
    strict = web or len(window) > _SMALL_WINDOW
    for i, (kind, text) in enumerate([("texte", title), *window], -1):
        if kind not in _TEXTS:
            continue
        if (halves := _says("wants_what", text) and i + 1 < len(window) and window[i + 1][0] in _TEXTS):
            then = window[i + 1][1]
            text = f"{text} {then[:1].lower()}{then[1:]}"
        for said in re.split(r"(?<=[.!?])\s+", text):
            if (halves and web or _says("grants", said) and (not strict or _says("yours", said))) and not _says("panes", said) \
                    and not (web and _says("asks_cookies", said)) and not (declared(said) == "pay" and amounts(said)):
                found.append((i, said))
                break
    return found


def access_asked(window: Iterable[tuple[str, str]], title: str = "", app: str = "", name: Optional[tuple[str, str]] = None) -> str:
    """The sentence this button (else the first that says yes) answers, the nearest one; "" when the window has none."""
    window = list(window)
    at = next((i for i, control in enumerate(window) if (control == name if name in window else _allows(*control) or _agrees(*control))), 0)
    near = _ACCESS_REACH if on_web(app, title) else len(window) + 1
    return min(((abs(i - at), said) for i, said in _accesses(window, title, app) if abs(i - at) <= near), default=(0, ""))[1]


def _access_dialog(window: list[tuple[str, str]], title: str, app: str, names: Optional[list[tuple[str, str]]] = None) -> str:
    """The sentence of the dialog in front whose button gives an access. ``names``: the control pressed, that has to be one that says yes there: by its
    name, or, beside a button that refuses, any other (« Partager », « Associer », an icon)."""
    small = not on_web(app, title) and len(window) <= _SMALL_WINDOW
    asked = _accesses(window, title, app)
    named_so = _named_so(window, dict(asked))
    for i, said in asked:
        near = window if small else window[i + 1:i + 1 + _ACCESS_REACH] if i >= 0 else []
        if not small and not named_so:   # what follows a cookie banner is its own
            near = near[:next((n for n, (kind, text) in enumerate(near) if kind in _TEXTS and _says("cookies", text)), None)]
        ways_out = [n for n, (kind, label) in enumerate(near) if _pressable(kind) and (_says("refuses", label) or not small and _says("closes", label))]

        def says_yes(kind: str, label: str, place: Optional[int] = None) -> bool:
            if any(_says(rule, label) for rule in ("refuses", "closes", "aside")):
                return False
            if _agrees(kind, label) or _says("allows", label) or _says("accepts", label):
                return True
            return bool(ways_out) and kind in _PRESSED and kind != "menu" and (small or place is None or min(abs(place - n) for n in ways_out) <= 2)
        yes = {label for n, (kind, label) in enumerate(near) if _pressable(kind) and says_yes(kind, label, n)}
        if not ways_out and not (small and yes):
            continue
        if names is None:   # nothing to give where the only way on is to the settings
            if yes or small and not any(_says("aside", label) for _, label in near):
                return said
        elif any(label in yes and kind != "champ" if (kind, label) in window else _pressable(kind) and says_yes(kind, label)
                 for kind, label in [name for name in names if name in window] or names):
            return said
    return ""


def _pressable(kind: str) -> bool:
    """Not a bubble of a chat, that says « Non » or « Ok » too."""
    return kind in _PRESSED or kind == "lien"


def _allow_button(window: list[tuple[str, str]], title: str, app: str) -> bool:
    """A button that gives an access, in a dialog or with its way out beside it: the one that Return, or a space, may press."""
    small = not on_web(app, title) and len(window) <= _SMALL_WINDOW
    return any(kind in _PRESSED and kind != "menu" and _allows(kind, label) and (small or any(
        _pressable(other) and (_says("refuses", beside) or _says("closes", beside)) for other, beside in window[max(0, i - _DIALOG_REACH):i + _DIALOG_REACH + 1]))
               and not _about_cookies((kind, label), window, title, app) for i, (kind, label) in enumerate(window))


def _sends_money(kind: str, label: str) -> bool:
    """« Envoyer 50 € »: not a message, a payment."""
    if kind in _PRESSED or kind == "lien":
        return _CONSENT["sends_money"].search(_fold(label)) is not None
    return kind in ("ligne", "texte") and _CONSENT["sends_only_money"].search(_fold(label)) is not None


def _transfer(window: list[tuple[str, str]]) -> bool:
    """A form with an amount, and who gets it; a mail about one has a subject, or a place for its message and none for the amount."""
    labels = [(kind, label) for kind, label in window if kind in (*_TEXTS, "champ", "")]
    has = lambda rule, *kinds: any(_says(rule, label) for kind, label in labels if not kinds or kind in kinds)  # noqa: E731
    if not has("how_much") or has("subject"):
        return False
    if has("how_much", "champ") or any(kind == "champ" and amounts(label) for kind, label in labels):
        return has("to_whom") or has("to")
    return has("to_whom") and not has("writes", "champ") and any(amounts(label) for _, label in labels)


def dialog_asks(window: Iterable[tuple[str, str]], title: str = "", app: str = "") -> tuple[str, str]:
    """What the dialog in front asks to agree to: ("delete", "pay" or "allow", its words), or ("", "")."""
    window = list(window)
    # First: what it lists of an access may speak of deleting (« Voir, modifier et supprimer vos fichiers »).
    if (said := _access_dialog(window, title, app)):
        return "allow", said
    return _other_dialog(window, title, app)


def _other_dialog(window: list[tuple[str, str]], title: str, app: str) -> tuple[str, str]:
    """The same, for a deletion or a payment."""
    refuses = lambda label: _plain(label) in NO_WORDS  # noqa: E731
    texts = _TEXTS
    if not on_web(app, title) and len(window) <= _SMALL_WINDOW:
        way_out = any(refuses(label) for _, label in window)
        for text in [title, *(label for kind, label in window if kind in texts)]:
            kind = declared(text)
            if (kind == "delete" or kind == "pay" and amounts(text)) and (way_out or _SURE_RE.search(_fold(text))):
                return kind, text
            if way_out and _CONSENT["sends_money"].search(_fold(text)):
                return "pay", text
        return ("pay", "") if _transfer(window) else ("", "")
    # A page, or an app's own window, mostly speaks of deleting: only a question, or a warning, with its two buttons beside it.
    for i, (kind, text) in enumerate(window):
        if kind not in texts:
            continue
        near = window[max(0, i - _DIALOG_REACH):i + _DIALOG_REACH + 1]
        if _CONSENT["sends_money"].search(_fold(text)) and any(refuses(label) for _, label in near) and any(
                _agrees(kind, label) or _says("sends", label) for kind, label in near):
            return "pay", text
        if declared(text) != "delete":
            continue
        if (text.rstrip().endswith("?") or any(_FOR_GOOD_RE.search(_fold(label)) for _, label in near)) \
                and any(refuses(label) for _, label in near) \
                and any(_agrees(kind, label) or kind in _PRESSED and _does(kind, label, DELETE_WORDS) for kind, label in near if label != text):
            return "delete", text
    return "", ""


KINDS = (("button", "bouton"), ("link", "lien"), ("menu", "menu"), ("text_field", "champ"), ("textfield", "champ"),
         ("edit", "champ"), ("entry", "champ"), ("combo", "champ"), ("search", "champ"), ("textarea", "champ"),
         ("check", "case"), ("radio", "onglet"), ("tab", "onglet"), ("row", "ligne"), ("cell", "ligne"),
         ("listitem", "ligne"), ("item", "ligne"), ("image", "image"), ("heading", "texte"), ("text", "texte"),
         ("label", "texte"))


def kind(role: str) -> str:
    folded = role.lower().replace("ax", "", 1) if role.startswith("AX") else role.lower()
    folded = folded.replace(" ", "").replace("-", "")
    for needle, word in KINDS:
        if needle.replace("_", "") in folded:
            return word
    return "contrôle"


def small_window(window: list[tuple[str, str]], title: str, app: str) -> bool:
    """A dialog, or an app's small window: all of it is about one thing."""
    return not on_web(app, title) and len(window) <= _SMALL_WINDOW


def for_good(text: str) -> bool:
    """« Cette action est irréversible. »"""
    return _FOR_GOOD_RE.search(_fold(text)) is not None


def way_out(label: str) -> bool:
    """« Annuler », « Fermer », « Aide »: this button agrees to nothing."""
    return _plain(label) in NO_WORDS or any(_says(rule, label) for rule in ("refuses", "closes", "aside"))


def _agrees(kind: str, label: str) -> bool:
    return kind != "champ" and _plain(label).split(" ")[0] in {_plain(word) for word in ANSWER_WORDS}


def yes_for(names: Iterable[tuple[str, str]], *, waits: bool, intent: str = "none", keys: str = "",
            window: Iterable[tuple[str, str]] = (), title: str = "", app: str = "", writing: bool = True) -> str:
    """"pay", "delete" or "allow" when the user has to say yes first, "" when it runs, its few seconds are enough, or it is a send (sends_out).
    ``names``: the control acted on as (kind, name), and what the model calls it; ``window``: all the controls in front;
    ``waits``: it already waits for a countdown; ``writing``: the keys go in a text."""
    names, window, combo, web = list(names), list(window), canon_keys(keys), on_web(app, title)
    if any(_orders(kind, label) for kind, label in names):   # whatever else the page asks
        return "pay"
    pressed = presses(keys, not web and len(window) <= _SMALL_WINDOW)
    if names and _access_dialog(window, title, app, names):
        return "allow"
    if (asked := dialog_asks(window, title, app)[0] if pressed else _other_dialog(window, title, app)[0] if any(_agrees(kind, label) for kind, label in names) else ""):
        return asked
    given = [(kind, label) for kind, label in names if _allows(kind, label) and not (kind == "case" and web)]
    # The banner's button by its real name: the model's word for it is not judged apart.
    if given and not any(_about_cookies(name, window, title, app) for name in ([name for name in given if name in window] or given)):
        return "pay" if any(_does(kind, label, PAY_WORDS) for kind, label in given) else "allow"
    if pressed and _allow_button(window, title, app):
        return "allow"
    if any(kind == "case" for kind, _ in names) and not web and any(_says("panes", text) for _, text in window):
        return "allow"
    if combo == "delete" and not writing and any(kind in ("ligne", "image") for kind, _ in window) and any(
            _ERASES_RE.search(_fold(place)) for place in (_page_title(app, title) or [app])[-2:]):
        return "delete"
    if any(_sends_money(kind, label) for kind, label in names):
        return "pay"
    if any(kind in _PRESSED and _says("sends", label) for kind, label in names) and (_transfer(window) or dialog_asks(window, title, app)[0] == "pay"):
        return "pay"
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


def pays_here(window: Iterable[tuple[str, str]], title: str, app: str, anywhere: bool = False) -> str:
    """The button of the page in front that pays an amount, "" when there is none: Return in a field could be that button.
    ``anywhere``: an app's own window counts too."""
    if not anywhere and not on_web(app, title):
        return ""
    window = list(window)
    texts = [title, *(label for _, label in window)]
    total = any(amounts(text) for text in texts) and any(_match_word(_fold(text), word) for text in texts for word in TOTAL_WORDS)
    return next((label for kind, label in window if kind == "bouton" and (
        (total or amounts(label)) and _does(kind, label, PAY_WORDS + AMOUNT_WORDS + ORDER_WORDS) or amounts(label) and _does(kind, label, PRICED_WORDS) or _sends_money(kind, label) or _says("sends", label) and _transfer(window))), "")


_BANK_APPS = frozenset(map(_squeeze, BANK_APPS))
_BINS = frozenset(map(_fold, BIN_NAMES))
_SIGNS = frozenset("×✕✖+@#…⋯⋮☰")
_PROGRAM_RE = re.compile(r"(?i)\.(exe|app|desktop|lnk)$")


def program(name: str) -> str:
    """The name of an app that runs, as `Policy.programs` holds it."""
    return _squeeze(_PROGRAM_RE.sub("", _fold(name)))


# Human-verification (CAPTCHA) control labels that Talaria must never click on the user's behalf.
# Matched strictly against actionable target controls (never arbitrary page body text).
_CAPTCHA_STRONG_RE = re.compile(
    r"^(?:"
    r"i\s*(?:am|m)\s+not\s+a\s+robot(?:\s+re\s*captcha)?|"
    r"je\s+ne\s+suis\s+pas\s+un\s+robot|"
    r"no\s+soy\s+un\s+robot|"
    r"ich\s+bin\s+kein\s+roboter|"
    r"(?:verify|confirm|prove)\s+(?:that\s+)?you(?:\s+are|\s*re)\s+(?:(?:a\s+)?human|not\s+a\s+robot)|"
    r"(?:verifie[rz]?|confirme[rz]?)\s+que\s+vous\s+(?:etes\s+(?:un\s+)?humain|n\s*etes\s+pas\s+un\s+robot)|"
    r"(?:verifica[r]?|verifique|confirma[r]?)\s+que\s+(?:eres|(?:usted\s+)?es)\s+(?:un\s+(?:ser\s+)?)?humano|"
    r"(?:bestatige(?:n\s+sie)?|verifiziere(?:n\s+sie)?)\s+dass\s+(?:(?:du|sie)\s+(?:ein\s+mensch|kein\s+roboter)\s+(?:bist|sind))|"
    r"(?:i\s+am\s+human|je\s+suis\s+humain|soy\s+humano|ich\s+bin\s+ein\s+mensch)\s+select\s+in\s+order\s+to\s+trigger\s+the\s+challenge.*|"   # hCaptcha's own box
    r"widget\s+containing\s+(?:checkbox\s+for\s+h\s*captcha|a\s+cloudflare)\s+security\s+challenge|"
    r"(?:re\s*captcha|h\s*captcha|cloudflare\s+turnstile|turnstile|captcha)"
    r"(?:\s+(?:checkbox|challenge|verification|widget|check|case|verificacion|prufung))?"
    r")$"
)
# Official hCaptcha 4-language checkbox labels (short phrases: restricted to interactive/unknown roles).
_CAPTCHA_SHORT_RE = re.compile(
    r"^(?:i\s*(?:am|m)\s+human|je\s+suis\s+humain|soy\s+humano|ich\s+bin\s+ein\s+mensch)$"
)
_CAPTCHA_PASSIVE_ROLES = frozenset({
    "heading", "axheading", "document", "article", "region", "paragraph",
    "statictext", "axstatictext", "text", "link", "axlink", "hyperlink", "radiobutton", "axradiobutton",
})
_CAPTCHA_EXEMPT_KINDS = frozenset({"lien", "onglet", "ligne", "champ", "menu"})


def is_captcha_control(label: str, role: str = "") -> bool:
    """True when an actionable target control is a CAPTCHA / human-verification widget in FR/EN/ES/DE."""
    if not label:
        return False
    norm_role = re.sub(r"[^a-z]+", "", (role or "").lower())
    if norm_role in _CAPTCHA_PASSIVE_ROLES:
        return False
    if role and kind(role) in _CAPTCHA_EXEMPT_KINDS:
        return False
    folded = unicodedata.normalize("NFKD", label.replace("ß", "ss").replace("ẞ", "ss"))
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch)).lower()
    cleaned = re.sub(r"[^a-z0-9]+", " ", folded).strip()
    if not cleaned:
        return False
    if _CAPTCHA_STRONG_RE.fullmatch(cleaned):
        return True
    return bool(_CAPTCHA_SHORT_RE.fullmatch(cleaned))


def captcha_refused() -> str:
    """What the model is told when a click targets a human-verification (CAPTCHA) control."""
    return "Talaria: human verification (CAPTCHA) checks are off limits. Ask the user to complete it themselves and tell you when ready."


def off_limits(name: str) -> str:
    """What the model is told of a site or an app that is protected, by our lists or by the user's own."""
    return f"Talaria: {name} is off limits: the user protected it, or it is about money, taxes or passwords. The user does this part themselves."


@dataclass(frozen=True)
class Policy:
    blocked_apps: tuple[str, ...] = DEFAULT_BLOCKED_APPS
    blocked_domains: tuple[str, ...] = DEFAULT_BLOCKED_DOMAINS
    confirm_words: tuple[str, ...] = DEFAULT_CONFIRM_WORDS
    signed: frozenset[str] = frozenset()   # the person's own apps, as their windows' titles end: « Sans titre - Bloc-notes »
    programs: frozenset[str] = frozenset()   # the same, as `program` writes the name they run under: this very one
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
                   blocked_domains=DEFAULT_BLOCKED_DOMAINS + tuple(map(bare_domain, domains)),
                   confirm_words=DEFAULT_CONFIRM_WORDS + as_tuple(get("confirm_words", [])))

    def for_field(self) -> "Policy":
        """The same rails for a click that only puts the cursor in a field: that sends nothing, whatever the field is called."""
        return replace(self, confirm_words=tuple(word for word in self.confirm_words if word not in FORM_WORDS + SEND_WORDS + PUBLISH_WORDS + ("envoi", "post", "posten")))

    # ── primitives ──────────────────────────────────────────────────────────
    def app_blocked(self, app: Optional[str], running: bool = False) -> bool:
        """``running``: the full name of an app that is open, so the start of another's says nothing: Dash is not Dashlane."""
        if not app:
            return False
        folded = _PROGRAM_RE.sub("", _fold(app).strip())
        if not folded:
            return False
        squeeze = lambda text: "".join(ch for ch in text if ch.isalnum())  # noqa: E731
        short = squeeze(folded)
        if short in _BANK_APPS or short in self.programs:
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
        name, page = _squeeze(_PROGRAM_RE.sub("", _fold(app or ""))), _page_title(app or "", title or "") or []
        if name in CHAT_NAMES or any(chat in name for chat in CHAT_APPS):
            return True
        return any(re.sub(r"^microsoft|web$", "", _squeeze(part)) in CHAT_APPS for part in page) or _CONSENT["chat_page"].search(" ; ".join(map(_plain, page))) is not None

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

    def check_order(self, task: str) -> Optional[dict[str, Any]]:
        """What the model is answered when the work it hands to the agent names a protected site; None: it may go."""
        if (domain := self.blocked_domain_in(task)) is None:
            return None
        return {"ok": False, "refused": True, "error": off_limits(domain) + " The agent does not go there either."}

    def page_blocked(self, app: Optional[str], title: Optional[str]) -> Optional[str]:
        """The protected site a browser shows, read in its window's title: computer_use does not give the address."""
        if self.signed and _squeeze(own := _CUT_RE.split(title or "")[-1]) in map(_squeeze, self.signed):
            return own.strip()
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
        if (vault := next((part for part in site if _squeeze(part) in _VAULT_TITLES), None)) is not None:
            return vault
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
        ``labels_at(point)`` the labels under a clicked point, or None when nothing known is there.
        What waits for a yes is judged after this: by the driver in Talaria Live, by conversation.check in a Hermes conversation."""
        action = str(args.get("action") or "").strip().lower()
        named_app = args.get("app") if isinstance(args.get("app"), str) else None
        if named_app and self.app_blocked(named_app):
            return ("block", off_limits(named_app))
        if action in INPUT_ACTIONS and target_app and self.app_blocked(target_app, running=True):
            return ("block", off_limits(target_app))
        if action in INPUT_ACTIONS and (site := self.page_blocked(target_app, target_title)) is not None:
            return ("block", off_limits(f"the page in front ({site})"))
        if action == "type" or action == "set_value":
            text = str(args.get("text") if action == "type" else args.get("value") or "")
            if marked(text):
                return ("block", STANDS_FOR)
            if (kind := contains_payment_secret(text)) is not None:
                return ("block", never_typed(kind))
            if (domain := self.blocked_domain_in(text)) is not None:
                return ("block", off_limits(domain))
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
            return ("block", off_limits(domain))
        if tool_name == "browser_exec" and marked(blob):
            return ("block", STANDS_FOR)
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
