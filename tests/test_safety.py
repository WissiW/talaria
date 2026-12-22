"""The rails: what Talaria refuses, what it asks about, and what it must leave alone."""
import pytest

from talaria.safety import DEFAULT_BLOCKED_DOMAINS, Policy, contains_payment_secret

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


@pytest.mark.parametrize("text", ["", "06 12 34 56 78", "4111 1111 1111 1112", "commande 2026-12-19", "12 × 8 = 96"])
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
