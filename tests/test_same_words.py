"""The words that make Talaria wait are the same on the Mac as on Windows and Linux: the plugin's list replaces the Mac's as
soon as Hermes has sent it, so a word added on one side only is lost."""
import re
from pathlib import Path

import pytest

from talaria import driver, safety

MAC = Path(__file__).resolve().parents[1] / "talaria" / "app" / "Sources" / "TalariaLive"


def swift(name, start, end):
    text = (MAC / name).read_text(encoding="utf-8")
    assert start in text, start
    return [s.encode().decode("unicode_escape") if "\\" in s else s
            for s in re.findall(r'"((?:[^"\\]|\\.)*)"', re.sub(r"(?m)//.*$", "", text.split(start, 1)[1].split(end, 1)[0]))]


def test_the_words_that_wait_are_the_same_on_the_mac():
    mac = set(swift("Settings.swift", "var confirmWords: [String] = [", "\n    ]"))
    assert len(mac) > 100
    assert mac == set(safety.DEFAULT_CONFIRM_WORDS)


def test_the_banks_apps_are_the_same_on_the_mac():
    assert set(swift("Settings.swift", "var bankApps: [String] = [", "\n    ]")) == set(safety.BANK_APPS)


def test_what_tells_one_person_from_several_and_a_password_is_the_same_on_the_mac():
    words = lambda name, start: set(" ".join(swift(name, start, ".split(")).split())  # noqa: E731
    assert words("ElementMap.swift", "static let addressWords") == driver.ADDRESSED | driver.COPIED
    assert words("SafetyGuard.swift", "static let plainWords") == driver.PLAIN
    assert set(swift("SafetyGuard.swift", "return [\"objet\"", "].contains(first)")) | {"objet"} == driver.SUBJECT
    mac = (MAC / "SafetyGuard.swift").read_text(encoding="utf-8").split('static let passwords = "', 1)[1].split('"\n', 1)[0]
    assert rf"\b(?:{mac})\b" == driver._SECRET_RE.pattern


def test_what_only_looks_like_such_a_button_is_the_same_on_the_mac():
    assert "".join(swift("SafetyGuard.swift", "static let harmless =", "\n\n")) == safety.HARMLESS


@pytest.mark.parametrize("label", ["Confirm My Choices", "Confirmer mes choix", "Auswahl bestätigen", "Confirmar mis preferencias",
                                   "RDV à confirmer", "Factures à valider", "Pendiente de confirmar", "Offene Posten"])
def test_a_cookie_panel_or_something_still_to_be_done_does_not_wait(label):
    assert safety.Policy().confirm_word_in(label) is None


@pytest.mark.parametrize("label", ["Confirmer mes choix et payer", "Klicken, um zu bestätigen", "Click to confirm", "Confirmer", "Posten",
                                   "J'accepte les termes du contrat", "Finalizar pedido", "Realizar compra"])
def test_the_button_itself_still_waits(label):
    assert safety.Policy().confirm_word_in(label) is not None
