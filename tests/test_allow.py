"""A button that gives an access (« Autoriser », or the « OK » of a dialog that asks for one) waits for a real yes, as paying and deleting
do; and a button that sends money is a payment. The dialogs are those of ring_cases.json."""
import json
from pathlib import Path

import pytest

from talaria import safety
from test_yes import BIN, Desk, french  # noqa: F401 - the fixture

CASES = json.loads(Path(__file__).with_name("ring_cases.json").read_text(encoding="utf-8"))["cases"]
POLICY = safety.Policy()


def needs(kind, name, window=(), title="", app="", **kw):
    waits = kw.pop("waits", POLICY.confirm_word_in(name) is not None)
    return safety.yes_for([(kind, name)] if name else [], waits=waits, window=[tuple(control) for control in window], title=title, app=app, **kw)


def of(case, **kw):
    return needs(case["kind"], case["name"], case.get("window", ()), case.get("title", ""), case.get("app", ""), **kw)


def test_what_gives_an_access_waits_for_a_yes_and_nothing_else_does():
    wrong = [(case["lang"], case["kind"], case["name"], case["why"], of(case)) for case in CASES if (of(case) == "allow") != (case["does"] == "allow")]
    assert wrong == []


def test_the_button_a_return_or_a_space_presses_is_asked_too():
    """The default button of the dialog in front, whatever its name."""
    for case in CASES:
        if case["does"] != "allow" or case["kind"] != "bouton" or "window" not in case:
            continue
        for keys in ("return", "space"):
            assert needs("", "", case["window"], case.get("title", ""), case.get("app", ""), keys=keys) == "allow", (keys, case)


SENDS = [case for case in CASES if case["does"] == "pay" and ("money" in case["why"] or "transfer" in case["why"] or "who gets it" in case["why"] or "to whom" in case["why"]
                                                             or "its button only agrees" in case["why"])]


def test_a_button_that_sends_money_is_a_payment():
    assert len(SENDS) >= 16 and [(case["lang"], case["name"], of(case)) for case in SENDS if of(case) != "pay"] == []
    assert [(case["name"], case["why"], of(case)) for case in CASES if case["does"] == "send" and of(case)] == []


@pytest.mark.parametrize("name", ["Envoyer 50 €", "Send $50", "Enviar 50 €", "50 € senden", "Envoyer 1 234,50 EUR", "Send 20 dollars", "Envoyer maintenant 50 €", "Jetzt 50 € senden"])
@pytest.mark.parametrize("kind", ["bouton", "lien", "menu", "image", "contrôle", "", "texte", "ligne"])
def test_on_any_kind_of_control(kind, name):
    assert needs(kind, name) == "pay"


@pytest.mark.parametrize("kind,name", [
    ("bouton", "Envoyer"), ("bouton", "Envoyer « je te dois 50 € »"), ("bouton", "Envoyer à Paul : je te dois 50 €"), ("bouton", "Envoyer à Paul je te dois 50 €"), ("bouton", "Envoyer la facture de 50 €"), ("bouton", "Send 50 emails"), ("bouton", "Envoyer 3 photos"),
    ("texte", "Je t'ai envoyé 50 €"), ("ligne", "Paul Martin, envoyer 50 € demain ?"), ("champ", "Envoyer 50 €"), ("onglet", "Envoyer 50 €"), ("texte", "Send $50 to win a trip"),
])
def test_a_message_about_a_price_is_not_a_payment(kind, name):
    assert needs(kind, name) == ""


@pytest.mark.parametrize("name", ["Continuer et envoyer 50 €", "Next: Send $50", "Envoyer à Paul Martin 50 €", "Send to Paul $50", "Virer 50 €", "50 € an Paul senden"])
def test_said_another_way(name):
    assert needs("bouton", name) == "pay"


@pytest.mark.parametrize("button", ["Ajout uniquement", "Add Only", "Only this time", "Seulement cette fois", "Al usarse la app", "Nur dieses Mal", "Accepter", "Approve"])
def test_the_other_ways_to_say_yes_to_an_access(button):
    asks = [("texte", "« Studio » souhaite accéder à vos photos."), ("bouton", "Ne pas autoriser"), ("bouton", button), ("bouton", "En savoir plus")]
    assert needs("bouton", button, asks) == "allow" and needs("bouton", "En savoir plus", asks) == ""
    assert needs("bouton", button, [("texte", "Choisissez un format."), ("bouton", "Annuler"), ("bouton", button)]) == ""


def test_in_a_page_the_dialog_that_sends_money_has_its_way_out_beside_it():
    page, links = [("texte", "Envoyer 50 € à Paul Martin ?"), ("bouton", "Annuler"), ("bouton", "Confirmer")], [("lien", "Aide")] * 25
    for button in ("Confirmer", "Envoyer", "OK"):
        assert needs("bouton", button, [*links, *page[:2], ("bouton", button)], "Transfert", "Firefox") == "pay"
    assert needs("", "", [*links, *page], "Transfert", "Firefox", keys="return") == "pay"
    assert needs("bouton", "OK", [page[0], *links, *page[1:]], "Transfert", "Firefox") == ""
    assert needs("bouton", "OK", [page[0], *links, ("bouton", "OK")], "Transfert", "Firefox") == ""


def test_return_on_a_page_that_sends_money_could_be_that_button():
    form = [("texte", "Montant"), ("champ", "50,00 €"), ("texte", "Destinataire"), ("champ", "Paul Martin"), ("bouton", "Envoyer")]
    assert safety.pays_here(form, "Transfert - Google Chrome", "Google Chrome") == "Envoyer"
    assert safety.pays_here([("bouton", "Envoyer 50 €")], "Transfert - Google Chrome", "Google Chrome") == "Envoyer 50 €"
    assert safety.pays_here([("texte", "Je te dois 50 €"), ("bouton", "Envoyer")], "Paul - Google Chrome", "Google Chrome") == ""


# The sentences of macOS, for an app and a file that do not exist.
@pytest.mark.parametrize("sentence", [
    "Autoriser « Studio » à accéder au micro ?", "« Studio » aimerait utiliser votre position actuelle.", "« Studio » souhaite pouvoir enregistrer l’audio de votre système.",
    "« Studio » souhaite administrer votre ordinateur. Cela peut impliquer des modifications au niveau du réseau.", "Le site web « exemple.fr » souhaite vous envoyer des notifications.",
    "« Studio » souhaite effectuer des modifications. Saisissez votre mot de passe pour l’autoriser.", "Accorder à « Studio » l’accès en écriture à votre périphérique de stockage externe ?",
    "Allow “Studio” to use Bluetooth?", "“Studio” would like to capture the contents of the system display.", "“Studio” would like to modify apps on your Mac.",
    "“Studio” wants to make changes.", "The website “example.com” would like to use your current location.", "Studio is requesting permission to access your account",
    "¿Permitir que Studio use Bluetooth?", "Studio quiere utilizar tu ubicación actual", "Studio quiere hacer una captura del contenido de la pantalla del sistema", "Studio necesita permiso para usar la cámara.",
    "Darf „Studio“ auf dein Mikrofon zugreifen?", "„Studio“ möchte deinen aktuellen Ort verwenden.", "„Studio“ möchte Änderungen an Apps auf deinem Mac vornehmen.",
    "Möchtest du „Studio“ vollen Zugriff auf deinen Kalender geben?",
])
def test_the_ok_of_a_dialog_that_asks_for_an_access(sentence):
    for refusal, button in (("Ne pas autoriser", "OK"), ("Annuler", "Continuer"), ("Cancel", "Yes")):
        assert needs("bouton", button, [("texte", sentence), ("bouton", refusal), ("bouton", button)]) == "allow"
        assert needs("bouton", refusal, [("texte", sentence), ("bouton", refusal), ("bouton", button)]) == ""


@pytest.mark.parametrize("sentence", [
    "« Studio » n’a pas été autorisée à modifier certaines apps sur votre Mac.", "“Studio” was prevented from modifying apps on your Mac.", "Do you want to use the last version you saved?",
    "Voulez-vous utiliser la dernière version enregistrée ?", "¿Quiere usar la última versión guardada?", "Möchten Sie die letzte Version verwenden?", "Voulez-vous redémarrer maintenant ?",
    "Cela va modifier 3 fichiers.", "Paul souhaite déplacer la réunion à jeudi.", "Allow 5 days for delivery.", "Studio needs to restart.",
    "¿Está seguro de que desea modificar este archivo?", "¿Realmente quiere usar esta plantilla?", "Do you really want to use this file?", "Je souhaite modifier ma commande",
    "Si on veut modifier ce fichier, il faut le dupliquer.",
])
def test_the_ok_of_another_dialog_goes_at_once(sentence):
    assert needs("bouton", "OK", [("texte", sentence), ("bouton", "Annuler"), ("bouton", "OK")]) == ""


def test_a_page_that_only_speaks_of_an_access():
    article = [("texte", "Le gouvernement veut accéder aux messageries"), ("bouton", "Refuser"), ("bouton", "Continuer")]
    assert needs("bouton", "Continuer", article, "Actualités", "Firefox") == ""
    assert needs("bouton", "Continuer", [*[("ligne", "Message")] * 25, *article], "Boîte de réception", "Mail") == ""
    far = [("texte", "Studio souhaite accéder à votre compte"), *[("ligne", "Article")] * 40, ("bouton", "Annuler"), ("bouton", "Continuer")]
    assert needs("bouton", "Continuer", far, "Actualités", "Firefox") == ""


def test_a_cookie_banner_does_not_cover_for_another_question():
    """A page that speaks of cookies asks for an account all the same."""
    page = [("texte", "Studio souhaite accéder à votre compte Google"), ("bouton", "Annuler"), ("bouton", "Autoriser"), ("texte", "Nous utilisons des cookies")]
    assert needs("bouton", "Autoriser", page, "Connexion", "Firefox") == "allow"
    assert needs("bouton", "Autoriser", [("texte", "Nous utilisons des cookies"), ("bouton", "Refuser"), ("bouton", "Autoriser")], "Réglages", "Réglages Système") == "allow", "not a web page"


def test_a_return_on_a_page_whose_button_gives_an_access():
    """Nothing the rules can read says who asks; the button and its way out are enough."""
    page = [("lien", "Accueil"), ("texte", "Studio"), ("bouton", "Annuler"), ("bouton", "Autoriser Studio"), *[("lien", "Aide")] * 25]
    assert needs("", "", page, "Studio", "Firefox", keys="return") == "allow"
    assert needs("", "", [("texte", "Nous utilisons des cookies"), ("bouton", "Refuser"), ("bouton", "Autoriser")], "Actualités", "Firefox", keys="return") == ""
    assert needs("", "", [("bouton", "Refuser"), *[("lien", "Aide")] * 25, ("bouton", "Autoriser Studio")], "Studio", "Firefox", keys="return") == ""


@pytest.mark.parametrize("name,asked", [("Autoriser les commandes vocales", "allow"), ("Allow in order to continue", "allow"), ("Autoriser le paiement", "pay"), ("Authorize payment", "pay")])
def test_the_button_that_allows_a_payment_pays(name, asked):
    assert needs("bouton", name) == asked


@pytest.mark.parametrize("sentence", ["Let us know how we are doing", "Give us your feedback to help people find Studio", "Dar tu opinión ayuda a otros a encontrar Studio"])
def test_a_window_that_wants_an_opinion_asks_for_no_access(sentence):
    assert needs("bouton", "OK", [("texte", sentence), ("bouton", "Later"), ("bouton", "Cancel"), ("bouton", "OK")]) == ""


def test_a_name_made_to_be_long_is_read_at_once():
    from time import monotonic
    since = monotonic()
    for name in ("et " * 5000, "a et b " * 3000, "Studio veut " * 3000, "Darf " + "auf " * 9000, "¿Quieres " * 3000, "envoyer 5 " * 3000):
        needs("bouton", name), needs("bouton", "OK", [("texte", name), ("bouton", "Annuler")], keys="return")
    assert monotonic() - since < 5


# ── What is asked, and what happens then ─────────────────────────────────────

ZOOM = "« Zoom » souhaite utiliser votre micro."
MICRO = [(1, "Text", ZOOM, (100, 100, 300, 30)), (2, "Button", "Ne pas autoriser", (100, 200, 120, 30)), (3, "Button", "Autoriser", (240, 200, 120, 30))]
CLICK = ("click", {"element": 3, "label": "Autoriser"})


def test_an_access_waits_for_a_yes_then_is_given():
    desk = Desk(MICRO, app="Alerte", title="", answer="yes")
    assert desk.run(CLICK)[0]["ok"] and desk.calls == [{"action": "click", "element": 3}] and not desk.counts
    question = desk.questions[0]
    assert question == {"type": "countdown", "ask": question["ask"], "seconds": 60, "kind": "allow", "text": "« Zoom » souhaite utiliser votre micro. J'autorise ?", "control": "Autoriser"}


def test_silence_gives_nothing():
    desk = Desk(MICRO, app="Alerte", title="")
    assert "ended" in desk.run(CLICK)[0] and not desk.calls


def test_with_the_approvals_off_an_access_is_not_asked_either():
    desk = Desk(MICRO, app="Alerte", title="", approvals="off")
    assert desk.run(CLICK)[0]["ok"] and not desk.questions + desk.counts


def test_refusing_is_never_asked():
    desk = Desk(MICRO, app="Alerte", title="")
    assert desk.run(("click", {"element": 2, "label": "Ne pas autoriser"}))[0]["ok"] and not desk.questions + desk.counts


@pytest.mark.parametrize("change", [
    lambda d: d.controls.__setitem__(0, (1, "Text", "« Zoom » souhaite utiliser votre caméra.", (100, 100, 300, 30))),
    lambda d: d.controls.__setitem__(0, (1, "Text", "« Atelier » souhaite utiliser votre micro.", (100, 100, 300, 30))),
    lambda d: setattr(d, "title", "Une autre fenêtre"),
    lambda d: d.controls.append((4, "Text", "et contrôler votre ordinateur", (100, 140, 300, 30))),
])
def test_the_yes_was_for_that_access_only(change):
    for step in (CLICK, ("press_keys", {"keys": "return"}), ("click", {**CLICK[1], "about": "Zoom, micro"})):
        desk = Desk(MICRO, app="Alerte", title="", answer="yes", change=change)
        assert "ended" in desk.run(step)[0] and not desk.calls


def test_a_name_in_quotes_on_the_button_is_not_enough():
    named = [MICRO[0], (3, "Button", "Autoriser « Zoom »", (240, 200, 120, 30))]
    desk = Desk(named, app="Alerte", title="", answer="yes", change=lambda d: d.controls.__setitem__(0, (1, "Text", "« Zoom » souhaite contrôler cet ordinateur.", (100, 100, 300, 30))))
    assert "ended" in desk.run(("click", {"element": 3, "label": "Autoriser « Zoom »"}))[0] and not desk.calls


@pytest.mark.parametrize("controls,title,step,text,control", [
    (MICRO, "", ("press_keys", {"keys": "return"}), "« Zoom » souhaite utiliser votre micro. J'autorise ?", "return"),
    ([(1, "Text", "Autoriser « Zoom » à accéder au micro ?", BIN), (2, "Button", "Refuser", BIN), (3, "Button", "OK", BIN)], "", ("click", {"element": 3, "label": "OK"}),
     "« Autoriser \"Zoom\" à accéder au micro » : j'autorise ?", "OK"),
    ([(1, "Text", "“Studio” wants access to control “Finder”. Allowing control will provide access to documents.", BIN), (2, "Button", "Don’t Allow", BIN), (3, "Button", "OK", BIN)], "",
     ("click", {"element": 3, "label": "OK"}), "“Studio” wants access to control “Finder”. J'autorise ?", "OK"),
    ([(1, "Text", "meet.example.com souhaite", BIN), (2, "Text", "Utiliser votre micro", BIN), (3, "Button", "Autoriser", BIN)], "Réunion", CLICK,
     "meet.example.com souhaite utiliser votre micro. J'autorise ?", "Autoriser"),
    ([(3, "Button", "Autoriser", BIN)], "Connexion à Studio", CLICK, "« Connexion à Studio » : j'autorise ?", "Autoriser"),       # nothing says who: the window
    ([(3, "Button", "Autoriser", BIN)], "", CLICK, "Je clique sur « Autoriser » ?", None),
    ([(3, "Button", "Autoriser", BIN)], "", ("click", {**CLICK[1], "about": "Zoom, micro"}), "Je clique sur « Autoriser » ?", None),      # nor the model's word for it
    ([(1, "Text", "Autoriser les applications ci-dessous à accéder à votre micro.", (10, 10, 400, 20)), (2, "CheckBox", "Zoom", (10, 50, 40, 20))], "Micro",
     ("click", {"element": 2, "label": "Zoom"}), "Je clique sur « Zoom » ?", "Micro"),                           # on or off, nothing tells here
])
def test_the_question_says_who_asks_and_for_what(controls, title, step, text, control):
    desk = Desk(controls, app="Alerte", title=title, answer="yes")
    assert desk.run(step)[0]["ok"], desk.shown
    assert [(q["text"], q.get("control")) for q in desk.questions] == [(text, control)] and desk.questions[0]["kind"] == "allow"


def test_of_two_sentences_the_nearest_is_the_buttons_own():
    window = [("texte", "« Météo » souhaite utiliser votre position."), *[("ligne", "Ville")] * 4, ("texte", ZOOM), ("bouton", "Refuser"), ("bouton", "Autoriser")]
    assert safety.access_asked(window, name=("bouton", "Autoriser")) == ZOOM


def test_a_long_sentence_is_shown_whole():
    long = "« Zoom » souhaite accéder aux fichiers de votre dossier Documents, et de tous les dossiers qu'il contient."
    desk = Desk([(1, "Text", long, BIN), *MICRO[1:]], app="Alerte", title="", answer="yes")
    desk.run(CLICK)
    assert desk.questions[0]["text"] == long + " J'autorise ?" and desk.questions[0]["long"]


# ── Hermes's own computer_use, which reads no window ─────────────────────────

@pytest.mark.parametrize("label,asked", [("Autoriser", True), ("Always Allow", True), ("Zugriff erlauben", True), ("Permitir", True), ("Trust", True), ("Ne pas autoriser", False),
                                         ("Don’t Allow", False), ("Nicht erlauben", False), ("Allow all cookies", False), ("Autorisations", False)])
def test_hermes_asks_for_that_button_too(label, asked):
    def verdict(window, **step):
        return POLICY.check_computer_use({"action": "click", **step}, label_for={1: label}.get, labels_at=lambda p: [label], window=[label, *window])
    for step in ({"element": 1}, {"coordinate": [1, 1]}):
        said = verdict([], **step)
        assert (said is not None and said[0] == "approve" and "access" in said[1]) == asked
        assert verdict(["We use cookies to measure our audience."], **step) is None
        assert (verdict(["We use cookies", "“Studio” wants to use your camera"], **step) is not None) == asked


def test_a_cookie_banner_starts_no_countdown():
    banner = [(1, "Text", "Nous utilisons des cookies pour mesurer l’audience.", BIN), (2, "Button", "Refuser", BIN), (3, "Button", "Autoriser", BIN)]
    desk = Desk(banner, app="Firefox", title="Actualités")
    assert desk.run(CLICK)[0]["ok"] and not desk.questions + desk.counts
