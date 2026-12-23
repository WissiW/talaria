"""Every way past a confirmation or a fixed refusal reported by a tester, closed."""
import pytest

from talaria.driver import Control, Driver, Ended, Screen, Stopped, open_app
from talaria.safety import Policy, canon_keys, contains_payment_secret

P = Policy()


def make(screen, cancel=lambda: False, **kw):
    calls, events, clock = [], [], {"t": 0.0}

    def sleep(s):
        clock["t"] += s
        kw.get("on_sleep", lambda: None)()

    d = Driver(lambda a: (calls.append(a), {"ok": True})[1], P, approvals="manual", platform="win32",
               sleep=sleep, clock=lambda: clock["t"], browser=lambda u: None)
    d.show = events.append
    d.screen = screen
    return d, calls, events


def test_typing_into_a_send_button_is_confirmed_first():
    d, calls, events = make(Screen(app="Mail", width=1000, height=1000,
                                   controls={3: Control(3, "button", "Envoyer", (10, 10, 50, 20))}))
    d._look = lambda *a, **k: None   # the same screen when it is looked at again for the question
    with pytest.raises(Ended):
        d.step("type_text", {"element": 3, "label": "Envoyer", "text": "test", "submit": True}, lambda: False)
    assert [e["kind"] for e in events if e.get("ask")] == ["send"] and not [c for c in calls if c["action"] in ("click", "type")]


def test_nothing_is_typed_or_sent_when_the_field_is_not_found():
    d, calls, _ = make(Screen(app="Mail", width=1000, height=1000, controls={}))
    d._look = lambda *a, **k: None   # the waits for the field read the screen again
    out = d.step("type_text", {"label": "Objet", "text": "salut", "submit": True}, lambda: False)
    assert out["ok"] is False and calls == []


def test_a_click_cancelled_while_the_cursor_glides_never_leaves():
    state = {"cancel": False}
    calls = []
    d = Driver(lambda a: (calls.append(a), {"ok": True})[1], P, approvals="manual", platform="win32",
               sleep=lambda _: state.__setitem__("cancel", True), browser=lambda u: None)
    d.screen = Screen(app="Notes", width=1000, height=1000, controls={1: Control(1, "button", "OK", (10, 10, 50, 20))})
    with pytest.raises(Stopped):
        d.step("click", {"element": 1}, lambda: state["cancel"])
    assert calls == []


@pytest.mark.parametrize("keys", ["ctrl-return", "control+enter", "Command+Return", "shift+delete", "ctrl+d", "alt+s",
                                  "return+ctrl"])
def test_every_spelling_of_a_send_or_delete_shortcut_is_confirmed(keys):
    assert P.check_computer_use({"action": "key", "keys": keys}) is not None


def test_plain_keys_stay_free():
    for keys in ("return", "ctrl+c", "cmd+s", "tab", "down"):
        assert P.check_computer_use({"action": "key", "keys": keys}) is None
    assert canon_keys("Control - Enter") == "ctrl+return"


@pytest.mark.parametrize("name", ["1Pass", "bitwarde", "1Password.exe", "Bitwarden.exe", "AgileBits.1Password",
                                  "KeePassXC.app"])
def test_a_password_app_is_refused_however_it_is_named(name):
    assert P.app_blocked(name)


def test_ordinary_apps_are_not_mistaken_for_password_apps():
    for name in ("Notes", "Calendrier", "Safari", "Mail", "Word", "Excel", "Paint", "Dashboard Pro"):
        assert not P.app_blocked(name), name


def test_a_loose_name_that_resolves_to_a_password_app_is_not_opened():
    started = []
    out = open_app("word", platform="win32", run=lambda argv, **k: started.append(argv), sleep=lambda _: None,
                   apps=lambda: {"1password": "AgileBits.1Password", "notes": "Notes"}, refuse=P.app_blocked)
    assert out.get("refused") and started == []


def test_the_windows_recycle_bin_is_a_deletion():
    assert P.confirm_word_in("Recycle Bin") is not None


def test_a_bank_behind_a_user_name_in_the_address_is_still_blocked():
    assert P.blocked_domain_in("https://user@paypal.com/") == "paypal.com"
    assert P.blocked_domain_in("écris à service@paypal.com") is None  # an e-mail address is not a visit


@pytest.mark.parametrize("text", ["FR7630006000011234567890189 merci", "FR76-3000-6000-0112-3456-7890-189",
                                  "4111.1111.1111.1111", "4111\u00a01111\u00a01111\u00a01111"])
def test_payment_secrets_are_found_with_any_separator(text):
    assert contains_payment_secret(text) is not None
