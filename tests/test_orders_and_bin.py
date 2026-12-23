"""Two ways to pay or to delete that no word of the first lists named: a shop's last button, and something let go on the bin."""
import pytest
from test_driver import table
from test_yes import Desk

from talaria import safety


@pytest.fixture(autouse=True)
def french(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")


def test_a_shop_s_last_button_waits_for_a_yes_and_a_link_of_that_name_does_not():
    def needs(kind, label):
        return safety.yes_for([(kind, label)], waits=safety.Policy().confirm_word_in(label) is not None)
    assert [(kind, label, needs(kind, label)) for kind, label, yes in table("orders") if needs(kind, label) != yes] == []


def test_the_question_names_the_button_and_the_yes_presses_it():
    desk = Desk([(1, "Button", "Passer commande", (10, 10, 90, 30))], app="Chrome", title="Panier - Boutique - Google Chrome", answer="yes")
    assert desk.run(("click", {"element": 1, "label": "Passer commande"}))[0]["ok"]
    assert [q["text"] for q in desk.questions] == ["Je clique sur « Passer commande » ?"] and desk.calls and not desk.counts


@pytest.mark.parametrize("button", ["Confirmer la commande", "Valider ma commande", "Passer commande"])
def test_that_button_pays_even_where_the_page_also_asks_about_a_deletion(button):
    desk = Desk([(1, "Text", "Supprimer cet article ?", (10, 10, 300, 30)), (2, "Button", "Annuler", (10, 50, 90, 30)), (3, "Button", button, (10, 90, 200, 30)),
                 (4, "Text", "Total : 249,00 €", (10, 130, 300, 30))], app="Chrome", title="Panier - Boutique - Google Chrome")
    desk.run(("click", {"element": 3, "label": button, "intent": "pay", "about": "Commande Vega 249,00 €"}))
    assert [(q["text"], q["control"], q["kind"]) for q in desk.questions] == [("Je paie « Commande Vega 249,00 € » ?", button, "pay")]


@pytest.mark.parametrize("button", ["Place your order", "Finaliser la commande", "Bestellung abschicken"])
def test_return_is_not_that_button_either(button):
    window = [("texte", "Total : 45,00 €"), ("bouton", button)]
    assert safety.pays_here(window, "Panier - Boutique - Google Chrome", "Chrome") == button
    assert not safety.pays_here(window[1:], "Panier - Boutique - Google Chrome", "Chrome")


def test_the_bin_is_known_by_its_name():
    assert [name for name, bin in table("bins") if safety.is_bin(name) is not bin] == []


BIN, FILE = (900, 400, 60, 60), (100, 50, 60, 60)
DRAG = ("drag", {"x": 130, "y": 160, "to_x": 930, "to_y": 860})
DESKTOP = [(1, "ListItem", "Rapport.pdf", FILE), (2, "ListItem", "Corbeille", BIN), (3, "ListItem", "Photos", (500, 400, 60, 60))]


def test_something_dropped_on_the_bin_waits_for_a_yes():
    desk = Desk(DESKTOP, title="Bureau")
    assert "ended" in desk.run(DRAG)[0] and not desk.calls
    assert [(q["text"], q["control"], q["kind"]) for q in desk.questions] == [("Je supprime « Rapport.pdf » ?", "Corbeille", "delete")] and not desk.counts
    desk = Desk(DESKTOP, title="Bureau", answer="yes")
    assert desk.run(DRAG)[0]["ok"] and [c["action"] for c in desk.calls] == ["drag"] and len(desk.questions) == 1


def test_a_mail_dropped_on_that_folder_too():
    desk = Desk([(1, "ListItem", "Devis de Paul", FILE), (2, "TreeItem", "Corbeille, 12 messages", BIN)], app="Outlook", title="Courrier - Outlook")
    desk.run(DRAG)
    assert [q["text"] for q in desk.questions] == ["Je supprime « Devis de Paul » ?"] and not desk.calls


def test_nothing_known_under_the_hand_is_said_so():
    desk = Desk(DESKTOP[1:], title="Bureau")
    desk.run(DRAG)
    assert [(q["text"], q["control"]) for q in desk.questions] == [("Je supprime ce qui est sélectionné ?", "Corbeille")]


def test_a_drag_anywhere_else_waits_for_nothing():
    for end in ({"to_x": 530, "to_y": 860}, {"to_x": 300, "to_y": 300}):
        desk = Desk(DESKTOP, title="Bureau")
        assert desk.run(("drag", {**DRAG[1], **end}))[0]["ok"] and not desk.questions + desk.counts
    # Out of the bin, or inside its own window: nothing is thrown away.
    window = [(1, "ListItem", "Rapport.pdf", FILE), (2, "Pane", "Corbeille", (0, 0, 1000, 500))]
    desk = Desk(window, title="Corbeille")
    assert desk.run(DRAG)[0]["ok"] and not desk.questions
    desk = Desk(DESKTOP, title="Bureau")
    assert desk.run(("drag", {"x": 930, "y": 860, "to_x": 130, "to_y": 160}))[0]["ok"] and not desk.questions


def test_after_the_yes_it_is_the_same_thing_and_the_same_bin():
    for at, name in ((0, "Devis.pdf"), (1, "Photos")):
        def moved(desk):
            index, role, _, box = desk.controls[at]
            desk.controls[at] = (index, role, name, box)
        desk = Desk(DESKTOP, title="Bureau", answer="yes", change=moved)
        assert "ended" in desk.run(DRAG)[0] and not desk.calls, name


MAILS = [(1, "ListItem", "Devis de Paul", FILE), (2, "ListItem", "Menu du midi", (100, 110, 60, 60)), (3, "TreeItem", "Corbeille", BIN)]


def test_a_notification_does_not_undo_the_yes():
    def notified(desk):
        desk.controls.append((9, "Text", "3 nouveaux messages", (400, 10, 200, 30)))
    desk = Desk(MAILS, title="Courrier", answer="yes", change=notified)
    assert desk.run(DRAG)[0]["ok"] and [c["action"] for c in desk.calls] == ["drag"]


ICON = (1, "Image", "", FILE)   # one on each row, with no name


@pytest.mark.parametrize("rows, still", [
    (MAILS[:2], 0),
    ([(1, "ListItem", "Rapport.pdf", FILE), (2, "ListItem", "Rapport.pdf", (100, 110, 60, 60))], 0),
    ([ICON, (2, "ListItem", "Devis de Paul", (200, 50, 400, 60)), (4, "ListItem", "Menu du midi", (200, 110, 400, 60))], 1),
    ([(1, "ListItem", "Devis de Paul", (100, 110, 60, 60)), (2, "ListItem", "Menu du midi", (100, 170, 60, 60))], 0)], ids=["a name", "the same name", "no name", "nothing"])
def test_a_list_that_scrolled_puts_something_else_under_the_hand(rows, still):
    def scrolled(desk):
        desk.controls = [*rows[:still], *((i, role, label, (box[0], box[1] - 60, *box[2:])) for i, role, label, box in rows[still:]), MAILS[2]]
    desk = Desk([*rows, MAILS[2]], title="Courrier", answer="yes", change=scrolled)
    assert "ended" in desk.run(DRAG)[0] and not desk.calls and len(desk.questions) == 1


def on_each_row(kind, name=""):
    """The two mails, one above the other, and what deletes each at the end of its line."""
    return [(1, kind, name, (900, 60, 40, 40)), (2, "ListItem", "Devis de Paul", (10, 50, 800, 60)),
            (3, kind, name, (900, 120, 40, 40)), (4, "ListItem", "Menu du midi", (10, 110, 800, 60))]


POINT = ("click", {"x": 920, "y": 160, "intent": "delete", "about": "Devis de Paul"})


@pytest.mark.parametrize("rows, title, about", [
    (on_each_row("Image"), "Courrier", "Devis de Paul"), (on_each_row("Button", "Supprimer"), "Courrier", "Devis de Paul"), (on_each_row("Image")[1::2], "Courrier", "Devis de Paul"),
    (on_each_row("Image"), "Courrier", ""), (on_each_row("Image"), "Factures de Vega", "factures de Vega")], ids=["no name", "the same name", "nothing", "not said", "the title only"])
def test_a_click_at_a_point_is_not_made_on_the_row_that_came_there(rows, title, about):
    def scrolled(desk):
        desk.controls = [(i, role, label, (box[0], box[1] - 60, *box[2:])) for i, role, label, box in rows]
    step = ("click", {**POINT[1], "about": about})
    desk = Desk(rows, title=title, answer="yes", change=scrolled)
    out = desk.run(step)[0]
    assert len(desk.questions) == 1 and not desk.calls and out["ended"].startswith("Quelque chose a changé")
    desk = Desk(rows, title=title, answer="yes")
    assert desk.run(step)[0]["ok"] and [c["coordinate"] for c in desk.calls] == [[920, 80]]


@pytest.mark.parametrize("title, about", [("Courrier", "Devis de Paul"), ("Factures de Vega", "factures de Vega")])
def test_a_notification_does_not_undo_that_yes_either(title, about):
    desk = Desk(on_each_row("Image"), title=title, answer="yes", change=lambda d: d.controls.extend([(8, "Text", "3 nouveaux messages", (400, 10, 200, 30)), (9, "Button", "", (610, 10, 30, 30))]))
    assert desk.run(("click", {**POINT[1], "about": about}))[0]["ok"] and len(desk.calls) == 1


def test_with_the_approvals_off_the_drag_goes():
    desk = Desk(DESKTOP, title="Bureau", approvals="off")
    assert desk.run(DRAG)[0]["ok"] and not desk.questions
