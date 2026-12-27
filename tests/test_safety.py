"""The rails: what Talaria refuses, what it asks about, and what it must leave alone."""
import json
from pathlib import Path

import pytest

from talaria import safety
from talaria.safety import DEFAULT_BLOCKED_DOMAINS, Policy, contains_payment_secret, payment_in_pieces, pieces_of

POLICY = Policy()


def click(label, **kw):
    return POLICY.check_computer_use({"action": "click", "element": 1}, label_for={1: label}.get, **kw)


@pytest.mark.parametrize("app", ["1Password", "1Password 8", "Trousseaux d’accès", "PASSWORDS", "com.bitwarden.desktop"])
def test_password_apps_are_off_limits(app):
    assert POLICY.check_computer_use({"action": "capture", "app": app})[0] == "block"
    assert POLICY.check_computer_use({"action": "click", "element": 1}, target_app=app)[0] == "block"


@pytest.mark.parametrize("app", ["Calculator", "Mail", "Notes", None, ""])
def test_other_apps_are_left_alone(app):
    assert POLICY.check_computer_use({"action": "click", "element": 1}, target_app=app) is None


@pytest.mark.parametrize("text", ["4111 1111 1111 1111", "carte 4111-1111-1111-1111 merci"])
def test_card_numbers(text):
    assert contains_payment_secret(text) == "card"
    assert POLICY.check_computer_use({"action": "type", "text": text})[0] == "block"
    assert POLICY.check_computer_use({"action": "set_value", "value": text})[0] == "block"


def test_iban():
    assert contains_payment_secret("GB82 WEST 1234 5698 7654 32") == "iban"


@pytest.mark.parametrize("name", ["NordPass", "Keeper Password Manager", "Keeper Password Manager.exe", "RoboForm", "Strongbox", "Strongbox Pro", "KeePass", "KeePass.exe"])
def test_other_password_managers(name):
    assert POLICY.app_blocked(name) and POLICY.app_blocked(name, running=True)


@pytest.mark.parametrize("name", ["Bookkeeper", "Goalkeeper Pro", "Roboflow", "Strong"])
def test_names_that_look_like_one(name):
    assert not POLICY.app_blocked(name, running=True)
    assert POLICY.app_blocked("Keeper")   # opened by the start of its name


@pytest.mark.parametrize("boxes, kind", [(["4242"] * 4, "card"), (["4242 4242", "4242-4242"], "card"), (["3782", "822463", "10005"], "card"), (list("4242424242424242"), "card"),
                                         (["12", "28", "4242", "4242", "4242", "4242"], "card"), (["FR76", "3000", "6000", "0112", "3456", "7890", "189"], "iban")])
def test_a_number_given_box_after_box(boxes, kind):
    boxes = [pieces_of(box)[0] for box in boxes]
    assert payment_in_pieces(boxes) == kind
    assert all(payment_in_pieces(boxes[:n]) is None for n in range(len(boxes)))   # only the piece that completes it


@pytest.mark.parametrize("boxes", [["4242"] * 3, ["4242", "4242", "4242", "4243"], ["06", "39", "98", "56", "78"], ["2024", "2025", "2026", "2027"], ["1111"] * 4, []])
def test_other_figures_box_after_box(boxes):
    assert payment_in_pieces(boxes) is None


def test_words_are_no_pieces():
    assert pieces_of("4242\t4242\n4242") == ["4242", "4242", "4242"] and pieces_of("fr76 3000") == ["FR763000"]
    assert pieces_of("Bonjour Sarah") == [""] and pieces_of("4242\tBonjour Sarah\t4242") == ["4242", "", "4242"]


@pytest.mark.parametrize("text", ["", "06 39 98 56 78", "4111 1111 1111 1112", "commande 2026-12-19", "12 × 8 = 96"])
def test_ordinary_numbers_can_be_typed(text):
    assert contains_payment_secret(text) is None


@pytest.mark.parametrize("url", ["https://www.paypal.com/fr", "particulier.impots.gouv.fr", "mabanque.bnpparibas"])
def test_bank_and_tax_sites(url):
    assert POLICY.check_computer_use({"action": "type", "text": url})[0] == "block"
    assert POLICY.check_browser("browser_exec", {"code": f"goto('{url}')"})[0] == "block"
    assert POLICY.check_browser("browser_cdp", {"params": {"deep": [{"url": url}]}})[0] == "block"


@pytest.mark.parametrize("url", ["https://likewise.com", "paypal.com.example.org", "https://example.com"])
def test_lookalike_hosts_are_not_the_bank(url):
    assert POLICY.check_browser("browser_exec", {"code": url}) is None


@pytest.mark.parametrize("label", ["Envoyer", "SUPPRIMER", "Régler la facture", "Place order", "Send now"])
def test_sends_payments_and_deletions_are_asked(label):
    assert click(label)[0] == "approve"


@pytest.mark.parametrize("label", ["Filtrer", "Sender name", "Poster design", "", None])
def test_other_buttons_are_not_asked(label):
    assert click(label) is None


@pytest.mark.parametrize("keys", ["cmd+return", "Return+CMD", "cmd + shift + d"])
def test_sending_shortcuts_in_any_order(keys):
    assert POLICY.check_computer_use({"action": "key", "keys": keys})[0] == "approve"


def test_plain_return_is_not_asked():
    assert POLICY.check_computer_use({"action": "key", "keys": "return"}) is None


def test_extra_domains_add_to_the_list_and_an_empty_setting_keeps_it():
    settings = {"extra_blocked_domains": [".Example.com"], "blocked_domains": []}
    policy = Policy.from_settings(lambda key, default: settings.get(key, default))
    assert policy.host_blocked("shop.example.com") == "example.com"
    assert set(DEFAULT_BLOCKED_DOMAINS) < set(policy.blocked_domains)


def test_a_list_of_the_user_s_adds_to_ours_never_replaces_it():
    settings = {"blocked_apps": ["Signal"], "blocked_domains": ["example.com"], "confirm_words": ["lancer la fusée"]}
    policy = Policy.from_settings(lambda key, default: settings.get(key, default))
    assert policy.app_blocked("Signal") and policy.app_blocked("Bitwarden")
    assert policy.host_blocked("example.com") and policy.host_blocked("www.paypal.com")
    assert policy.confirm_word_in("Lancer la fusée") and policy.confirm_word_in("Supprimer")
    labels = (Path(__file__).resolve().parent.parent / "talaria/plugin.yaml").read_text(encoding="utf-8")
    assert "Empty = built-in list" not in labels and labels.count("dded to the built-in list") == 3


@pytest.mark.parametrize("host", ["secure.chase.com", "www.bankofamerica.com", "online.citi.com", "bank.barclays.co.uk", "firstdirect.com", "www.discover.com", "sofi.com",
                                  "www.bbva.es", "ibercaja.es", "sede.agenciatributaria.gob.es", "www.sparkasse.de", "norisbank.de", "www.elster.de",
                                  "erstebank.at", "george.sparkasse.at", "www.bankaustria.at", "mein.elba.raiffeisen.at", "www.bawag.at", "easybank.at", "oberbank.at",
                                  "finanzonline.bmf.gv.at", "www.tax.service.gov.uk", "bforbank.com"])
def test_the_banks_of_the_four_languages_are_off_limits(host):
    assert POLICY.host_blocked(host)


def test_click_by_coordinates_on_a_send_button():
    from talaria.tracker import ScreenState
    screen = ScreenState(labels={1: "Envoyer", 2: "Fenêtre"}, boxes={1: (0, 0, 20, 20), 2: (0, 0, 500, 500)})
    verdict = POLICY.check_computer_use({"action": "click", "coordinate": [10, 10]},
                                        label_for=screen.labels.get, labels_at=screen.labels_at)
    assert verdict is not None and verdict[0] == "approve" and "Envoyer" in verdict[1]


def test_click_by_coordinates_elsewhere_runs():
    from talaria.tracker import ScreenState
    screen = ScreenState(labels={1: "Envoyer", 2: "Fenêtre"}, boxes={1: (0, 0, 20, 20), 2: (0, 0, 500, 500)})
    assert POLICY.check_computer_use({"action": "click", "coordinate": [300, 300]}, labels_at=screen.labels_at) is None


def test_click_by_coordinates_on_nothing_known_is_asked():
    verdict = POLICY.check_computer_use({"action": "click", "coordinate": [10, 10]}, labels_at=lambda p: None)
    assert verdict is not None and verdict[0] == "approve"


def test_capture_keeps_where_each_element_is():
    from talaria.tracker import parse_capture
    text = ("capture mode=som 1440x900 app=Mail\n"
            "  #1 AXButton 'Envoyer' @ (100, 50, 40, 20)\n"
            "  #2 AXButton 'Annuler' @ bounds-unknown (click by element index)\n")
    screen = parse_capture(text)
    assert screen.boxes == {1: (100.0, 50.0, 40.0, 20.0)} and screen.labels_at([110, 60]) == ["Envoyer"]


def test_a_line_break_typed_into_a_chat_is_asked_like_a_return():
    for args in ({"action": "type", "text": "Bonjour,\nd'accord"}, {"action": "key", "keys": "Enter"}):
        assert POLICY.check_computer_use(args, target_app="WhatsApp")[0] == "approve"
        assert POLICY.check_computer_use(args, target_app="Notes") is None
    assert POLICY.check_computer_use({"action": "type", "text": "Bonjour"}, target_app="WhatsApp") is None


@pytest.mark.parametrize("label", [
    # German and Spanish, for the groups French and English already had
    "Senden", "Nachricht absenden", "Abschicken", "Löschen", "In den Papierkorb", "Bezahlen", "Jetzt zahlen",
    "Zahlungspflichtig bestellen", "Kaufen", "Zur Kasse gehen", "Überweisen", "Veröffentlichen",
    "Enviar", "Eliminar", "Borrar todo", "Mover a la papelera", "Pagar ahora", "Transferir", "Comprar", "Realizar pedido",
    "Finalizar compra", "Publicar",
    # confirm and submit, in the four languages
    "Confirmer", "Confirmer la réservation", "Valider", "Soumettre", "Confirm", "Submit form", "Confirmar", "Bestätigen",
    "Antrag einreichen",
    # accepting terms, an offer, an invitation or a contract
    "J’accepte les conditions générales", "Accepter l’offre", "Accepter l'invitation", "Accepter le contrat",
    "J'accepte les CGU", "I agree to the Terms", "I accept the terms and conditions", "Accept offer", "Accept invitation", "Accept the contract",
    "Acepto los términos y condiciones", "Aceptar la oferta", "Aceptar invitación", "Aceptar el contrato",
    "AGB akzeptieren", "Ich akzeptiere die Nutzungsbedingungen", "Angebot annehmen", "Einladung annehmen", "Vertrag annehmen",
    "Geschäftsbedingungen akzeptieren", "Allgemeine Geschäftsbedingungen akzeptieren",
    "Ich akzeptiere die Allgemeinen Geschäftsbedingungen", "Ich stimme den Nutzungsbedingungen zu", "Ich stimme den AGB zu",
    "Ich stimme den Allgemeinen Geschäftsbedingungen zu", "AGB zustimmen", "Teilnahmebedingungen akzeptieren",
    "Ich akzeptiere den Vertrag", "Einladung akzeptieren", "Angebot akzeptieren",
    "Acepto la oferta", "Acepto la invitación", "Acepto el contrato",
    "Accept all terms", "Agree to terms", "Accept this invitation", "I accept the license agreement",
    # paying and publishing, as shops and networks write it
    "Kauf abschließen", "Bestellung aufgeben", "Bestellung abschließen", "Kostenpflichtig bestellen", "Mit PayPal zahlen",
    "Realizar el pedido", "Posten", "Postear",
])
def test_the_same_buttons_are_asked_in_the_four_languages(label):
    assert click(label) is not None and click(label)[0] == "approve"


@pytest.mark.parametrize("label", [
    "Tout accepter", "Accepter", "Accepter les cookies", "J'accepte", "Accept all", "Accept", "Accept cookies", "Allow",
    "Aceptar", "Aceptar todo", "Alle akzeptieren", "Akzeptieren", "Zustimmen", "OK",
    "Gesendet", "Enviados", "Zahlen", "Mis pedidos", "Posteingang", "Confirmation", "Bestätigungen", "Validation", "Termine",
    "Envío gratis", "Gastos de envío", "À valider", "Devis à valider", "Allgemeine Geschäftsbedingungen", "Vertrag", "Bestellungen",
])
def test_cookie_banners_and_ordinary_names_never_wait(label):
    assert click(label) is None


# ── Sends wait three seconds, payments and deletions wait for a yes ──────────

def needs(label, role="bouton", window=(), app="", title="", **kw):
    from talaria.safety import yes_for
    names = [(role, label)] if label is not None else []
    waits = kw.pop("waits", POLICY.confirm_word_in(label) is not None)
    return yes_for(names, waits=waits, window=window, app=app, title=title, **kw)


@pytest.mark.parametrize("label,kind", [
    ("Supprimer", "delete"), ("Supprimer…", "delete"), ("Delete", "delete"), ("Effacer tout", "delete"), ("Mettre à la corbeille", "delete"),
    ("Move to Trash", "delete"), ("Eliminar", "delete"), ("Mover a la papelera", "delete"), ("Löschen", "delete"),
    ("In den Papierkorb", "delete"), ("Mettre à la poubelle", "delete"), ("Move to Bin", "delete"), ("In den Mülleimer", "delete"),
    ("Tirar a la basura", "delete"), ("Supprimer le moyen de paiement", "delete"),
    ("Payer", "pay"), ("Pay now", "pay"), ("Acheter", "pay"), ("Place order", "pay"), ("Pagar ahora", "pay"), ("Realizar pedido", "pay"),
    ("Jetzt zahlen", "pay"), ("Zahlungspflichtig bestellen", "pay"), ("Zur Kasse gehen", "pay"), ("Virement", "pay"),
])
def test_a_payment_or_a_deletion_needs_a_yes(label, kind):
    assert click(label)[0] == "approve" and needs(label) == kind


@pytest.mark.parametrize("label", ["Envoyer", "Send", "Senden", "Publier", "Post", "Veröffentlichen", "Confirmer", "Valider", "Submit",
                                   "Transférer", "Régler la facture", "Accepter les conditions", "Accept the contract"])
def test_a_send_or_a_form_keeps_its_three_seconds(label):
    assert click(label)[0] == "approve" and needs(label) == ""


def test_what_the_model_declares_needs_a_yes_whatever_the_control_is_called():
    assert needs("OK", waits=True, intent="delete") == "delete" and needs(None, waits=True, intent="pay") == "pay"
    assert needs("OK", waits=True, intent="send") == needs("OK", waits=True, intent="publish") == ""
    assert needs("Supprimer", intent="pay") == "delete", "the control says it better than the model"


@pytest.mark.parametrize("label,window,kind", [
    ("Valider 45,00 €", [], "pay"), ("Confirm $12.50", [], "pay"), ("Transferir 30 EUR", [], "pay"), ("Régler", [("texte", "Total : 45 €")], "pay"),
    ("Confirmer", [("texte", "Montant"), ("texte", "1 234,56 €")], "pay"), ("Bestätigen", [("texte", "Gesamt"), ("texte", "9,90 €")], "pay"),
    ("Valider", [("texte", "45 €")], ""), ("Valider", [("texte", "Total : 45")], ""), ("Envoyer", [("texte", "Total : 45 €")], ""),
])
def test_a_form_s_last_button_beside_an_amount_to_pay_needs_a_yes(label, window, kind):
    assert needs(label, window=[*window, ("bouton", label)]) == kind


@pytest.mark.parametrize("role,label,kind", [
    ("menu", "Supprimer", "delete"), ("image", "Corbeille", "delete"), ("", "Corbeille", "delete"),
    ("lien", "Supprimer le fichier", "delete"), ("lien", "Pay now", "pay"), ("ligne", "Supprimer", "delete"),
    ("lien", "Corbeille", ""), ("lien", "Comment supprimer un compte", ""), ("lien", "Payment methods", ""),
    ("ligne", "Paiement reçu de Paul", ""), ("ligne", "Corbeille", ""), ("texte", "Supprimer un compte, mode d'emploi", ""),
    ("champ", "Supprimer", ""), ("case", "Supprimer", ""), ("onglet", "Paiement", ""),
])
def test_a_name_that_only_speaks_of_it_keeps_the_three_seconds(role, label, kind):
    assert needs(label, role) == kind
    assert needs(label, role, waits=True, intent="delete") == (kind or "delete"), "declared, it is asked all the same"


PAGE = "Projets - Google Chrome"


@pytest.mark.parametrize("title,window,label,kind", [
    ("Supprimer le fichier", [("bouton", "Annuler")], "OK", "delete"),
    ("Supprimer le fichier", [("bouton", "Non")], "Oui", "delete"),
    ("", [("texte", "Voulez-vous vraiment supprimer ces 3 éléments ?")], "Continuer", "delete"),
    ("", [("texte", "Are you sure you want to delete this?")], "Continue", "delete"),
    ("", [("texte", "¿Seguro que quieres eliminar este archivo?")], "Aceptar", "delete"),
    ("", [("texte", "Möchten Sie die Datei wirklich löschen?")], "Weiter", "delete"),
    ("", [("texte", "Move this file to the Recycle Bin?"), ("bouton", "No")], "Yes", "delete"),
    ("", [("texte", "Vous allez payer 45 €"), ("bouton", "Annuler")], "Continuer", "pay"),
    ("Mise en page", [("bouton", "Annuler"), ("bouton", "Supprimer les espaces")], "OK", ""),
    ("", [("texte", "Le fichier a été supprimé.")], "OK", ""),                      # nothing to refuse: it only tells
    ("Aide - Google Chrome", [("texte", "Supprimer un compte"), ("bouton", "Annuler")], "OK", ""),
    ("", [("texte", "Voulez-vous vraiment quitter ?"), ("bouton", "Annuler")], "OK", ""),
    ("Supprimer le fichier", [("bouton", "Annuler")], "Annuler", ""),
    # A web page: only its own dialog, the way out beside the words.
    (PAGE, [("texte", "Supprimer définitivement ce projet ?"), ("bouton", "Annuler")], "Continuer", "delete"),
    (PAGE, [("texte", "Supprimer définitivement ce projet ?"), ("bouton", "Annuler")], "OK", "delete"),
    (PAGE, [("texte", "Supprimer définitivement ce projet ?"), ("bouton", "Annuler")], "Confirmer", "delete"),
    (PAGE, [("texte", "Delete this project? This cannot be undone."), ("bouton", "Cancel")], "Continue", "delete"),
    (PAGE, [("texte", "Delete project"), ("texte", "This action cannot be undone."), ("bouton", "Cancel")], "Continue", "delete"),
    (PAGE, [("texte", "¿Eliminar este proyecto?"), ("bouton", "Cancelar")], "Aceptar", "delete"),
    (PAGE, [("texte", "Dieses Projekt wird endgültig gelöscht."), ("bouton", "Abbrechen")], "Weiter", "delete"),
    (PAGE, [("texte", "Voulez-vous vraiment supprimer ce projet ?"), ("bouton", "Annuler")], "Oui", "delete"),
    (PAGE, [("texte", "Comment supprimer mon compte ?"), ("texte", "Réponse")], "OK", ""),                  # it only speaks of it
    (PAGE, [("texte", "Comment supprimer mon compte ?"), *[("lien", "Article")] * 8, ("bouton", "Annuler")], "OK", ""),
    # A sheet over the app's own, large window.
    ("Documents", [*[("ligne", "Fichier")] * 30, ("texte", "Voulez-vous vraiment supprimer « Projet » ?"), ("bouton", "Annuler")], "OK", "delete"),
    # What went at once before still does.
    ("Schuhe - Google Chrome", [("texte", "Sicher bezahlen mit PayPal"), ("texte", "Wir verwenden Cookies")], "OK", ""),
    ("Schuhe - Google Chrome", [("texte", "Sicher bezahlen mit PayPal"), ("texte", "Warenkorb")], "Weiter einkaufen", ""),
    ("Schuhe", [("texte", "Sicher bezahlen mit PayPal"), ("champ", "Postleitzahl")], "Weiter", ""),
    ("", [("texte", "Are you sure you want to sign out? You will need your password in order to come back."), ("bouton", "No")], "Yes", ""),
    ("", [("texte", "Êtes-vous sûr de vouloir quitter ? Un transfert est en cours"), ("bouton", "Non")], "Oui", ""),
    ("", [("texte", "Are you sure you want to pay $45?"), ("bouton", "No")], "Yes", "pay"),
])
def test_a_dialog_s_own_words_say_what_its_ok_does(title, window, label, kind):
    window = [*window, ("bouton", label)]
    assert needs(label, window=window, title=title) == kind
    if label != "Annuler":
        assert needs(None, waits=False, window=window, title=title, keys="Enter") == kind, "Return presses that button"
        assert needs(None, waits=False, window=window, title=title, keys="space") == kind


def test_the_shortcuts_that_delete_need_a_yes_but_not_the_ones_that_send():
    for keys in ("cmd+delete", "cmd+backspace", "Shift + Del", "ctrl+d", "alt+ctrl+delete"):
        assert needs(None, waits=True, keys=keys, app="Files") == "delete", keys
    for keys in ("cmd+return", "ctrl+return", "alt+s", "cmd+shift+d", "ctrl+shift+d"):
        assert needs(None, waits=True, keys=keys, app="Mail") == "", keys
    # In a browser they take a word out of a text, or keep a page.
    assert needs(None, waits=True, keys="ctrl+d", app="chrome", title="Agenda - Google Chrome") == ""


def test_the_two_lists_hold_every_word_that_pays_or_deletes_and_only_words_that_wait():
    from talaria.safety import AMOUNT_WORDS, DEFAULT_CONFIRM_WORDS, DELETE_WORDS, PAY_WORDS, PLACE_WORDS
    assert set(PAY_WORDS) | set(DELETE_WORDS) | set(AMOUNT_WORDS) <= set(DEFAULT_CONFIRM_WORDS)
    assert set(PLACE_WORDS) <= set(PAY_WORDS) | set(DELETE_WORDS) and not set(PAY_WORDS) & set(DELETE_WORDS)
    for word in PAY_WORDS + DELETE_WORDS:
        assert needs(word)


@pytest.mark.parametrize("label", ["Ich bin kein Roboter", "Ich bin einverstanden", "Binaire", "Robin", "Combine", "Bin gleich da", "Bin dabei!",
                                   "Tom – Bin gleich da", "bin zu Hause", "Wo bin ich?", "Ja, bin da"])
def test_the_everyday_word_for_a_bin_is_a_whole_word(label):
    assert click(label) is None and needs(label) == ""


@pytest.mark.parametrize("label", ["Bin", "Bin…", "Bin (3)", "Move to Bin", "Empty Bin", "Move to the bin", "Recycle Bin", "Put in the Bin"])
def test_an_english_bin_is_still_one(label):
    assert click(label)[0] == "approve" and needs(label) == "delete"


def test_the_amounts_a_text_holds():
    from talaria.safety import amounts
    assert amounts("Payer 1 234,50 €") == {1234.5} and amounts("$1,234.50 or £9") == {1234.5, 9} and amounts("45 EUR") == amounts("45,00 €")
    assert amounts("Facture 2026") == amounts("3 éléments") == set()


@pytest.mark.parametrize("label,thing", [
    ("Supprimer", False), ("Supprimer…", False), ("OK", False), ("Mettre à la corbeille", False), ("Move to Trash", False), ("Oui", False),
    ("Pay now", False), ("Zahlungspflichtig bestellen", False), ("Supprimer le fichier", False), ("", False), ("×", False),
    ("Supprimer Rapport.pdf", True), ("Payer 45 €", True), ("Supprimer tout", True), ("Rapport.pdf", True),
])
def test_a_button_that_names_no_thing_is_told_from_one_that_does(label, thing):
    from talaria.safety import names_a_thing
    assert names_a_thing(label) is thing


@pytest.mark.parametrize("app", ["bash.exe", "wsl.exe", "ubuntu.exe", "ubuntu2204.exe", "Ubuntu 22.04.3 LTS", "debian.exe", "ssh.exe", "nu.exe", "zsh", "Console", "Black Box", "terminology", "sakura",
                                 "Termius", "SecureCRT", "MobaXterm", "Cmder", "Command Prompt", "Invite de commandes", "Eingabeaufforderung", "Símbolo del sistema", "Git Bash", "st", "cmd.exe", "WindowsTerminal.exe", "org.gnome.Console", "kgx"])
def test_a_terminal_is_known_by_its_name_or_by_the_shell_s(app):
    from talaria.safety import is_editor, is_terminal
    assert is_terminal(app) and not is_editor(app)


@pytest.mark.parametrize("app", ["Bashar", "Ubuntu Software", "Fishing Planet", "Consoles", "Notes", "Chrome", "Slack", "Excel"])
def test_an_ordinary_app_is_no_terminal(app):
    from talaria.safety import is_editor, is_terminal
    assert not is_terminal(app) and not is_editor(app)


def test_what_starts_any_command_may_be_a_terminal():
    from talaria.safety import is_editor
    assert all(is_editor(app) for app in ("krunner", "python.exe", "node.exe", "mstsc.exe", "", "explorer.exe", "Code.exe"))


@pytest.mark.parametrize("label,which", [
    ("Supprimer Rapport.pdf", True), ("Payer 45 €", True), ("Supprimer « Projet Alpha »", True), ("Delete “Alpha”", True), ("Supprimer clip.mp4", True),
    ("Supprimer", False), ("Supprimer la photo", False), ("Delete event", False), ("Supprimer tout", False), ("Supprimer 3 éléments", False),
    ("Supprimer l'événement", False), ("Supprimer Projet Alpha", False), ("OK", False), ("", False),
])
def test_only_what_no_other_thing_is_called_tells_which_one_it_is(label, which):
    from talaria.safety import identifies
    assert identifies(label) is which


# ── What never leaves: cards, IBANs, keys, passwords ─────────────────────────
SECRETS = json.loads((Path(__file__).parent / "secrets.json").read_text(encoding="utf-8"))   # the Mac's self-test reads it too


def whole(text):
    """Some are written in pieces: their shape is one that our own search for secrets refuses in a file."""
    return "".join(text)


@pytest.mark.parametrize("name, text, expected", SECRETS["cover"], ids=[row[0] for row in SECRETS["cover"]])
def test_a_number_or_a_password_is_covered(name, text, expected):
    assert safety.cover(whole(text)) == expected
    assert safety.cover(expected) == expected, "covered twice, it stays the same"


@pytest.mark.parametrize("name, text", SECRETS["leave"], ids=[row[0] for row in SECRETS["leave"]])
def test_an_ordinary_text_is_left_alone(name, text):
    assert safety.cover(whole(text)) == whole(text)


@pytest.mark.parametrize("name, text, limit, expected", SECRETS["cut"], ids=[row[0] for row in SECRETS["cut"]])
def test_a_text_cut_inside_a_number(name, text, limit, expected):
    assert safety.cover(whole(text), limit) == expected


@pytest.mark.parametrize("name, limit, controls, expected", SECRETS["lists"], ids=[row[0] for row in SECRETS["lists"]])
def test_a_number_written_over_several_controls(name, limit, controls, expected):
    assert safety.cover_all(controls, limit) == expected


def test_an_answer_is_covered_through_and_through():
    answer = {"ok": False, "error": "« Carte 4242 4242 4242 4242 » is gone", "changed": ["12", {"name": "4242 4242 4242 4242"}], "typed": 3}
    assert safety.covered(answer) == {"ok": False, "error": "« Carte [masqué] » is gone", "changed": ["12", {"name": "[masqué]"}], "typed": 3}


def test_a_number_can_still_be_refused_when_typed():
    assert contains_payment_secret("4242 4242 4242 4242") == "card" and contains_payment_secret("FR76 3000 6000 0112 3456 7890 189") == "iban"
    assert contains_payment_secret("4242\u20144242\u20144242\u20144242") == "card" and contains_payment_secret("DE89\u22123704\u22120044\u22120532\u22120130\u221200") == "iban"
