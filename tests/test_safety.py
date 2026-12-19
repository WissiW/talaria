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


@pytest.mark.xfail(strict=True, reason="known gap: a click by coordinates carries no label, so it is not asked")
def test_click_by_coordinates_on_a_send_button():
    verdict = POLICY.check_computer_use({"action": "click", "coordinate": [10, 10]}, label_for={1: "Envoyer"}.get)
    assert verdict is not None
