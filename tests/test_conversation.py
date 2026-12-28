"""In a Hermes conversation, what waits for a yes: the same steps as in Talaria Live, whatever the shape of the call."""
import json

import pytest
from test_plugin import Ctx

from talaria import Talaria
from talaria.conversation import check
from talaria.safety import Policy
from talaria.tracker import ScreenState, parse_capture

POLICY = Policy()
CLICK = {"action": "click", "element": 1}
KEYS = [{"action": "key", "keys": "return"}, {"action": "key", "keys": "space"}, {"action": "type", "text": "\n"}]


def seen(*controls, app="Firefox", title=""):
    """The first control is the one that is clicked."""
    pairs = [c if isinstance(c, tuple) else ("bouton", c) for c in controls]
    return ScreenState(app=app, title=title, labels={i: label for i, (_, label) in enumerate(pairs, 1)}, kinds={i: kind for i, (kind, _) in enumerate(pairs, 1)},
                       boxes={i: (0, 100 * i, 50, 20) for i in range(1, len(pairs) + 1)})


def text(words):
    return ("texte", words)


def asks(screen, args=CLICK, typed=False):
    said = check(args, screen, POLICY, typed)
    return None if said is None else said.about if said.kind == "approve" else said.kind


# ── Orders ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("label", ["Place your order", "Order now", "Complete order", "Passer commande", "Finaliser la commande", "Tramitar mi pedido",
                                   "Bestellung abschicken", "Place  your\norder"])
def test_a_button_that_orders_asks(label):
    screen = parse_capture(json.dumps({"app": "Firefox", "elements": [{"index": 1, "role": "AXButton", "label": label, "bounds": [0, 0, 50, 20]}]}))
    assert asks(screen) == "pay" and asks(screen, {"action": "click", "coordinate": [10, 10]}) == "pay"


@pytest.mark.parametrize("control", [("lien", "How to place your order"), ("lien", "Comment passer commande"), ("lien", "Place your order online | Shop"),
                                     "My orders", "Mes commandes passées", "Track your order", "Search", "Suivant", "Home"])
def test_what_only_speaks_of_an_order_asks_nothing(control):
    assert asks(seen(control, text("Total 45 €"))) is None


@pytest.mark.parametrize("step", KEYS)
def test_return_on_a_page_that_pays_asks(step):
    for screen in (seen("Place your order", text("Checkout"), text("Order total: $45.00"), app="Google Chrome"), seen("Payer 45 €", text("Total 45 €"), app="Safari"),
                   seen("Passer commande", text("Total 45 €"), app="Boutique")):
        assert asks(screen, step) == "pay"
    assert asks(seen("Envoyer", text("Aucun total ici"), app="Notes"), step) is None


# ── A window that asks ──────────────────────────────────────────────────────

@pytest.mark.parametrize("question,button", [('Remove "Laptop" from your account? This cannot be undone.', "Remove"), ("Discard draft? It will be permanently deleted.", "Discard"),
                                             ("Vider la corbeille ?", "Vider"), ("Gerät entfernen?", "Entfernen"), ("Voulez-vous supprimer ces 3 fichiers ?", "Poursuivre"),
                                             ("Supprimer 3 fichiers ? Cette action est irréversible.", "OK")])
@pytest.mark.parametrize("app", ["Réglages", "Firefox"])
def test_the_button_that_agrees_to_a_deletion_asks_whatever_its_name(question, button, app):
    screen = seen(button, text(question), "Annuler", app=app)
    said = check(CLICK, screen, POLICY)
    assert said.kind == "approve" and said.about == "delete" and question in said.message
    assert asks(seen("Annuler", text(question), button, app=app)) is None


@pytest.mark.parametrize("keeps", ["Not now", "Go back", "Keep files", "Retour", "Enregistrer", "Fermer", "Aide"])
def test_the_button_that_lets_things_be_asks_nothing(keeps):
    assert asks(seen(keeps, text("Supprimer ces 3 fichiers ?"), "Annuler", "Supprimer", app="Réglages")) is None


@pytest.mark.parametrize("question,yes,no", [("Pay $45.00 to Shop?", "OK", "Cancel"), ("Vous allez payer 45 €. Continuer ?", "OK", "Annuler"),
                                             ("¿Pagar 45 €?", "Aceptar", "Cancelar"), ("45 € bezahlen?", "OK", "Abbrechen")])
def test_the_ok_of_a_payment_asks_on_a_page_too(question, yes, no):
    for screen in (seen(yes, text(question), no), seen(yes, text(question), no, app="Boutique"), seen(yes, text(question), no, *map(text, map(str, range(20))), app="Boutique")):
        assert asks(screen) == "pay" and all(asks(screen, step) == "pay" for step in KEYS)
    assert asks(seen(no, text(question), yes)) is None


def test_the_question_may_be_in_the_title():
    screen = seen("OK", "Annuler", app="Explorateur", title="Supprimer 3 fichiers ?")
    assert asks(screen) == "delete" and all(asks(screen, step) == "delete" for step in KEYS)


def test_a_form_with_a_delete_button_is_no_question():
    form = seen("OK", ("champ", "Titre"), ("champ", "Début"), "Supprimer", "Annuler", app="Agenda")
    assert asks(form) is None and all(asks(form, step) is None for step in KEYS) and asks(form, {"action": "key", "keys": "a"}) is None


def test_a_page_far_from_its_question_asks_nothing():
    page = seen("Mon compte", *map(text, map(str, range(12))), text("Supprimer ces 3 fichiers ?"), "Annuler", "OK")
    assert asks(page) is None


# ── Sends ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("label", ["Reply", "Répondre", "Antworten", "Tweet", "Poster", "Comment", "Commenter", "Share", "Partager", "Teilen"])
def test_what_sends_the_text_just_typed_asks(label):
    assert asks(seen(label), typed=True) in ("send", "publish")
    assert asks(seen(label), {"action": "run_steps", "steps": [{"action": "type", "text": "Bonjour"}, CLICK]}) in ("send", "publish")


def test_opening_a_reply_asks_nothing():
    assert asks(seen("Reply")) is None and asks(seen("Répondre")) is None


# ── The shape of the call ───────────────────────────────────────────────────

def test_grouped_steps_are_judged_one_by_one():
    def steps(*done):
        return {"action": "run_steps", "steps": list(done)}
    screen = seen("Place your order", "Suivant")
    assert check(steps(CLICK), screen, POLICY).kind == "approve"
    assert check(steps({"action": "click", "element": 2}), screen, POLICY) is None
    assert check(steps({"action": "scroll"}, {"action": "type", "text": "4242 4242 4242 4242"}, CLICK), screen, POLICY).kind == "block"
    assert check(steps(CLICK, {"action": "type", "text": "4242 4242 4242 4242"}), screen, POLICY).kind == "block", "a refusal is stronger than a question"
    assert check(steps({"action": "scroll"}), seen("Payer", app="Google Chrome", title="PayPal"), POLICY).kind == "block"
    for odd in (None, "click", [None, "x"], [{}]):
        assert check({"action": "run_steps", "steps": odd}, screen, POLICY) is None


def test_two_steps_that_ask_are_refused_and_done_one_at_a_time():
    """One yes would be for both, and the second is not the one that was read."""
    plugin, group = plugin_seeing(), {"action": "run_steps", "steps": [CLICK, {"action": "scroll"}, {"action": "click", "element": 2}]}
    plugin.tracker.get("a").screen = seen("Payer 45 €", "Supprimer le compte")
    said = plugin.pre_tool_call("computer_use", group, session_id="a")
    assert said["action"] == "block" and "one at a time" in said["message"]
    assert plugin.pre_tool_call("computer_use", {**group, "steps": group["steps"][:2]}, session_id="a")["action"] == "approve"


def test_a_program_cannot_be_read_so_it_is_not_run_in_a_live_conversation():
    screen = seen("Suivant")
    assert check({"action": "program", "code": "shot();"}, screen, POLICY) is None
    assert check({"action": "program", "code": "click(1)"}, screen, POLICY).kind == "unread"
    assert check({"action": "program", "code": "type('4242 4242 4242 4242')"}, screen, POLICY).kind == "block"
    assert check({"action": "program", "code": "click(1)"}, seen("Payer", app="Google Chrome", title="PayPal"), POLICY).kind == "block"


def test_a_control_that_was_not_shown_asks():
    assert check({"action": "click", "element": 72}, seen("Suivant"), POLICY).kind == "approve"
    assert check({"action": "right_click", "element": 72}, seen("Suivant"), POLICY) is None


def test_the_controls_past_the_first_forty_are_read_in_the_file_hermes_keeps(tmp_path):
    controls = [{"index": i, "role": "AXButton", "label": "Place your order" if i == 72 else f"Bouton {i}", "bounds": [0, 30 * i, 80, 20]} for i in range(1, 86)]
    file = tmp_path / "elements_0a1b2c.json"
    file.write_text(json.dumps({"app": "Firefox", "elements": controls}), encoding="utf-8")
    listed = "\n".join(f"  #{c['index']} AXButton {c['label']!r} @ (0, {30 * c['index']}, 80, 20)" for c in controls[:40])
    for where, wanted in ((file, "pay"), (tmp_path / "elements_gone.json", ""), (tmp_path / "secret.json", "")):
        screen = parse_capture(f"capture mode=som 500x900 app=Firefox\n85 interactable element(s):\n{listed}\n  ... +45 more (call capture with app= to narrow)\n"
                               f"  (full element tree with untruncated labels saved to {where} — read_file/search_files it if you need dropped label text)")
        assert asks(screen, {"action": "click", "element": 72}) == wanted and asks(screen, {"action": "click", "element": 3}) is None
    assert len(parse_capture(json.dumps({"app": "Firefox", "elements": controls[:3], "elements_file": str(file)})).labels) == 85


def test_a_kind_in_two_words_is_read():
    """As Linux writes it. Hermes shows no position when it has none."""
    screen = parse_capture("capture mode=som 500x900 app=Firefox\n2 interactable element(s):\n  #1 push button 'Buy now' @ bounds-unknown (click by element index)\n"
                           "  #2 push button \"Not now, it's late\" @ (0, 40, 80, 20)")
    assert screen.kinds == {1: "bouton", 2: "bouton"} and asks(screen) == "pay" and asks(screen, {"action": "click", "element": 2}) is None


def test_something_dropped_on_the_bin_asks():
    screen = seen("Corbeille", "Rapport.pdf", app="Finder")
    assert asks(screen, {"action": "drag", "from_element": 2, "to_element": 1}) == "delete"
    assert asks(screen, {"action": "drag", "from_coordinate": [10, 210], "to_coordinate": [10, 110]}) == "delete"
    assert asks(screen, {"action": "drag", "from_element": 1, "to_element": 2}) is None


# ── What a yes is for ───────────────────────────────────────────────────────

def plugin_seeing(**settings):
    return Talaria(Ctx(**settings or {"guard_scope": "everywhere"}))


def key(plugin, screen, args=CLICK):
    state = plugin.tracker.get("a")
    state.screen, state.typed, state.typed_in = screen, "Bonjour", (screen.app, screen.title)
    return plugin.pre_tool_call("computer_use", dict(args), session_id="a")["rule_key"]


def test_an_always_never_covers_another_window():
    plugin = plugin_seeing()
    pairs = [(seen("Valider", text("Adresse de livraison")), seen("Valider", text("Total 1 900 €"))), (seen("Payer", text("2 €")), seen("Payer", text("1 900 €"))),
             (seen("Delete", text("Delete draft?")), seen("Delete", text("Delete your account?")))]
    for one, other in pairs:
        assert key(plugin, one) == key(plugin, one) != key(plugin, other)


def test_an_always_on_an_icon_covers_neither_a_payment_nor_a_deletion():
    plugin, at = plugin_seeing(), {"action": "click", "coordinate": [10, 10]}

    def under(icon, name):
        return ScreenState(app="Google Chrome", labels={1: icon, 2: name}, kinds={1: "image", 2: "bouton"}, boxes={1: (0, 0, 20, 20), 2: (0, 0, 80, 40)})
    for icon in ("", "Icône"):
        assert len({key(plugin, under(icon, name), at) for name in ("Envoyer", "Payer 1 900 €", "Supprimer le compte")}) == 3


def test_an_always_on_a_send_is_for_that_text_only():
    plugin, state = plugin_seeing(), None

    def send(text, screen=None, **more):
        nonlocal state
        state = plugin.tracker.get("a")
        state.typed, state.screen = "", screen or seen("Envoyer", app="Mail", title="Paul")
        if text:
            plugin.post_tool_call("computer_use", {"action": "type", "text": text}, json.dumps({"ok": True}), session_id="a")
        return plugin.pre_tool_call("computer_use", {**CLICK, **more}, session_id="a")
    known = send("Bonjour")
    assert known["rule_key"] == send("Bonjour")["rule_key"] and "only for this once" not in known["message"]
    others = [send("bonjour"), send("Bonjour "), send("Bonjour", button="left"), send("Bonjour", seen("Envoyer", app="Mail", title="Marie")),
              send("Bonjour", parse_capture(json.dumps({"app": "Mail", "window_title": "Paul", "elements": [{"index": 1, "role": "AXButton", "label": "Envoyer ", "bounds": [0, 100, 50, 20]}]})))]
    assert len({known["rule_key"], *(other["rule_key"] for other in others)}) == 6


PASTES = [{"action": "key", "keys": keys} for keys in ("ctrl+v", "cmd+v", "Cmd+Shift+V", "shift+insert")] + [{"action": "click", "element": 2}]


def after(*steps, at_once=False):
    """What clicking « Envoyer » asks once these steps are done, each by itself or all in one call."""
    plugin = plugin_seeing()
    plugin.tracker.get("a").screen = seen("Envoyer", ("menu", "Coller"), app="Mail", title="Paul")
    if at_once:
        return plugin.pre_tool_call("computer_use", {"action": "run_steps", "steps": [*steps, CLICK]}, session_id="a")
    for step in steps:
        plugin.post_tool_call("computer_use", step, json.dumps({"ok": True}), session_id="a")
    return plugin.pre_tool_call("computer_use", CLICK, session_id="a")


@pytest.mark.parametrize("at_once", [False, True])
@pytest.mark.parametrize("paste", PASTES)
def test_a_yes_to_a_text_with_something_pasted_in_it_is_for_this_once(paste, at_once):
    hello = {"action": "type", "text": "Bonjour, voici le code : "}
    one, two = (after(hello, paste, at_once=at_once) for _ in range(2))
    assert one["rule_key"] != two["rule_key"] and "only for this once" in one["message"]


def test_a_yes_is_for_the_text_as_the_keys_left_it():
    hello = {"action": "type", "text": "Bonjour"}
    left = [after(hello), after(hello, {"action": "key", "keys": "backspace"}), after(hello, {"action": "key", "keys": "ctrl+z"}), after(hello, {"action": "key", "keys": "s"}),
            after(hello, {"action": "run_steps", "steps": [{"action": "key", "keys": "backspace"}]})]
    assert len({asked["rule_key"] for asked in left}) == 5 and all("only for this once" not in asked["message"] for asked in left)
    assert after(hello, {"action": "key", "keys": "s"})["rule_key"] == left[3]["rule_key"]


@pytest.mark.parametrize("step", [*PASTES, {"action": "key", "keys": "o"}])
def test_what_a_key_or_a_paste_wrote_waits_to_be_sent_too(step):
    plugin = plugin_seeing()
    plugin.tracker.get("a").screen = seen("Répondre", ("menu", "Coller"))
    assert plugin.pre_tool_call("computer_use", CLICK, session_id="a") is None
    plugin.post_tool_call("computer_use", step, json.dumps({"ok": True}), session_id="a")
    assert plugin.pre_tool_call("computer_use", CLICK, session_id="a")["action"] == "approve"


def test_a_yes_to_a_text_nobody_knows_is_for_this_once():
    """Written by the user, or typed in another window: nothing tells what leaves."""
    plugin = plugin_seeing()
    state = plugin.tracker.get("a")
    for typed_in in (None, seen("Rechercher", app="Firefox")):
        state.typed = ""
        if typed_in:
            state.screen = typed_in
            plugin.post_tool_call("computer_use", {"action": "type", "text": "devis"}, json.dumps({"ok": True}), session_id="a")
        state.screen = seen("Envoyer", app="Mail", title="Paul")
        one, two = (plugin.pre_tool_call("computer_use", CLICK, session_id="a") for _ in range(2))
        assert one["rule_key"] != two["rule_key"] and "only for this once" in one["message"]


def test_what_was_typed_waits_until_a_click_has_sent_it():
    plugin = plugin_seeing()
    state = plugin.tracker.get("a")
    state.screen = seen("Reply")
    assert plugin.pre_tool_call("computer_use", CLICK, session_id="a") is None
    plugin.post_tool_call("computer_use", {"action": "type", "text": "Bonjour"}, json.dumps({"ok": True}), session_id="a")
    assert plugin.pre_tool_call("computer_use", CLICK, session_id="a")["action"] == "approve"
    plugin.post_tool_call("computer_use", CLICK, json.dumps({"error": "denied"}), session_id="a")
    assert plugin.pre_tool_call("computer_use", CLICK, session_id="a")["action"] == "approve"
    plugin.post_tool_call("computer_use", CLICK, json.dumps({"ok": True}), session_id="a")
    assert plugin.pre_tool_call("computer_use", CLICK, session_id="a") is None


def test_a_program_is_refused_live_and_left_to_hermes_elsewhere():
    plugin = Talaria(Ctx())
    plugin.slash("on", session_id="a")
    program = {"action": "program", "code": "click(1)"}
    assert plugin.pre_tool_call("computer_use", program, session_id="a")["action"] == "block"
    assert plugin.pre_tool_call("computer_use", program, session_id="b") is None
