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


def on_each_row(kind, name="", row="ListItem", names=("Devis de Paul", "Menu du midi")):
    """The mails, one above the other, and what deletes each at the end of its line."""
    return [c for at, mail in enumerate(names) for c in ((2 * at + 1, kind, name, (900, 60 + 60 * at, 40, 40)), (2 * at + 2, row, mail, (10, 50 + 60 * at, 800, 60)))]


def scrolled(desk):
    desk.controls = [(i, role, label, (box[0], box[1] - 60, *box[2:])) for i, role, label, box in desk.controls]


POINT = ("click", {"x": 920, "y": 160, "intent": "delete", "about": "Devis de Paul"})
CARDS = [(1, "Text", "Devis", (10, 60, 400, 20)), (2, "Image", "", (900, 80, 40, 10)), (3, "Text", "Menu", (10, 120, 400, 20)), (4, "Image", "", (900, 140, 40, 10))]
PAGE = (9, "Document", "Relevé.pdf - Drive", (0, 0, 1000, 500))


@pytest.mark.parametrize("rows, title, about", [
    (on_each_row("Image"), "Courrier", "Devis de Paul"), (on_each_row("Button", "Supprimer"), "Courrier", "Devis de Paul"), (on_each_row("Image")[1::2], "Courrier", "Devis de Paul"),
    (on_each_row("Image"), "Courrier", ""), (on_each_row("Image"), "Factures de Vega", "factures de Vega"), (on_each_row("Image", row="Text"), "Boîte de Paul", "le mail de Paul"),
    (on_each_row("Image", row="Hyperlink"), "Boîte de Paul", "le mail de Paul"), (CARDS, "Boîte de Paul", "le mail de Paul")],
    ids=["no name", "the same name", "nothing", "not said", "the title only", "texts", "links", "cards"])
def test_a_click_at_a_point_is_not_made_on_the_row_that_came_there(rows, title, about):
    step = ("click", {**POINT[1], "about": about})
    desk = Desk(rows, title=title, answer="yes", change=scrolled)
    out = desk.run(step)[0]
    assert len(desk.questions) == 1 and not desk.calls and out["ended"].startswith("Quelque chose a changé")
    desk = Desk(rows, title=title, answer="yes")
    assert desk.run(step)[0]["ok"] and [c["coordinate"] for c in desk.calls] == [[920, 80]]
    desk = Desk(rows, title=title, answer="yes")   # it scrolled while the model was thinking: the brain looks again
    scrolled(desk)
    assert "since you looked" in desk.run(step)[0]["error"] and not desk.questions + desk.calls


@pytest.mark.parametrize("rows, change", [
    ([PAGE, *on_each_row("Image", row="Text")[1::2]], lambda d: d.controls.__setitem__(slice(1, 3), [(2, "Text", "Menu du midi", (10, 50, 800, 60))])),
    (on_each_row("Image")[1::2], lambda d: d.controls.extend([(8, "Text", "Tout effacer ?", (850, 20, 140, 30)), (9, "Button", "Tout supprimer", (860, 60, 120, 40))]))],
    ids=["a page called like a file", "a window opened there"])
def test_nor_on_anything_else_that_came_there(rows, change):
    desk = Desk(rows, title="Courrier", answer="yes", change=change)
    assert "ended" in desk.run(POINT)[0] and len(desk.questions) == 1 and not desk.calls


@pytest.mark.parametrize("title, about", [("Courrier", "Devis de Paul"), ("Factures de Vega", "factures de Vega")])
def test_a_notification_does_not_undo_that_yes_either(title, about):
    toast, inbox = [(98, "Text", "3 nouveaux messages", (400, 10, 200, 30)), (99, "Button", "", (610, 10, 30, 30))], lambda n, wide: (97, "TreeItem", f"Réception ({n})", (89 - wide // 2, 300, wide, 20))
    comes, goes = lambda d: d.controls.__setitem__(slice(0, 1), [inbox(10, 158), *toast]), lambda d: d.controls.__setitem__(slice(0, 3), [inbox(9, 150)])
    by_number = ("click", {"element": 1, "label": "Corbeille", "intent": "delete", "about": about})
    for step, kind in ((("click", {**POINT[1], "about": about}), "Image"), (by_number, "Button")):
        for before, change in (([inbox(9, 150)], comes), ([inbox(10, 158), *toast], goes)):
            desk = Desk([*before, *on_each_row(kind)], title=title, answer="yes", change=change)
            assert desk.run(step)[0]["ok"] and len(desk.calls) == 1, (step, change)


FILES = [c for at, (name, folder) in enumerate([("Budget.xlsx", "Clients"), ("Rapport.pdf", "Clients"), ("Rapport.pdf", "Archives")]) for c in (
    (3 * at + 1, "ListItem", name, (10, 50 + 60 * at, 400, 60)), (3 * at + 2, "Text", folder, (500, 65 + 60 * at, 200, 30)), (3 * at + 3, "Button", f"Supprimer {name}", (900, 60 + 60 * at, 40, 40)))]
FOUND = "click", {"element": 6, "label": "Supprimer Rapport.pdf", "intent": "delete", "about": "Rapport.pdf"}


@pytest.mark.parametrize("step", [FOUND, ("click", {"x": 920, "y": 280, "label": "la poubelle", "intent": "delete", "about": "Rapport.pdf"}),
                                  ("drag", {"x": 100, "y": 280, "to_x": 930, "to_y": 860})], ids=["by number", "at a point", "dragged"])
@pytest.mark.parametrize("folders", [True, False])
def test_two_files_of_one_name_are_not_taken_for_each_other(step, folders):
    rows = [*(c for c in FILES if folders or c[1] != "Text"), (99, "ListItem", "Corbeille", BIN)]

    def changed(desk):   # sorted again, the two change places; or the list goes up by one
        if folders:
            desk.controls = [(i, role, {"Clients": "Archives", "Archives": "Clients"}.get(label, label), box) for i, role, label, box in rows]
        else:
            scrolled(desk)
            desk.controls[-1:] = [(98, "ListItem", "Photo.png", (10, 170, 400, 60)), rows[-1]]
    desk = Desk(rows, title="Recherche", answer="yes", change=changed)
    assert "ended" in desk.run(step)[0] and len(desk.questions) == 1 and not desk.calls
    desk = Desk(rows, title="Recherche", answer="yes")
    assert desk.run(step)[0]["ok"] and len(desk.calls) == 1


class Mailbox(Desk):
    """What is pressed takes its mail away, and the next ones move up."""

    def __init__(self, names, **kw):
        self.names, self.kw, self.thrown = list(names), kw, []
        super().__init__(on_each_row(names=names, **kw), title="Courrier", answer="yes")

    def hands(self, args):
        if args["action"] == "click":
            y = args["coordinate"][1] if args.get("coordinate") else next(box[1] for i, _, _, box in self.controls if i == args["element"])
            self.thrown.append(self.names.pop((y - 50) // 60))
            self.controls = on_each_row(names=self.names, **self.kw)
        return super().hands(args)


MAILBOX = ["Devis de Paul", "Menu du midi", "Relance", "Agenda"]


@pytest.mark.parametrize("name", ["Supprimer", ""])
@pytest.mark.parametrize("between", [[], [("wait", {"seconds": 0.5})]])
def test_a_second_mail_in_the_same_plan_is_the_one_the_question_names(name, between):
    by_number = lambda at: ("click", {"element": 2 * at + 1, "label": name, "intent": "delete", "about": MAILBOX[at]})  # noqa: E731
    desk = Mailbox(MAILBOX, kind="Button", name=name)
    assert desk.run(by_number(0), *between, by_number(1))[-1]["ok"]
    assert [q["text"] for q in desk.questions] == ["Je supprime « Devis de Paul » ?", "Je supprime « Menu du midi » ?"] and desk.thrown == MAILBOX[:2]
    desk = Mailbox(MAILBOX, kind="Button", name=name)   # a bare point: the brain looks again
    out = desk.run(POINT, *between, ("click", {**POINT[1], "y": 280, "about": "Menu du midi"}))[-1]
    assert "since you looked" in out["error"] and desk.thrown == MAILBOX[:1] and len(desk.questions) == 1


def test_one_of_several_buttons_of_that_name_is_the_one_on_the_line_of_the_thing():
    for how in ({"about": "Relance"}, {"about": "le troisième", "x": 915, "y": 400}):   # by its line, or by its place
        desk = Mailbox(MAILBOX, kind="Button", name="Supprimer")
        assert desk.run(("click", {"label": "Supprimer", "intent": "delete", **how}))[0]["ok"] and desk.thrown == ["Relance"]
    desk = Mailbox(MAILBOX, kind="Button", name="Supprimer")   # nothing tells which
    assert "number" in desk.run(("click", {"label": "Supprimer", "intent": "delete", "about": "la facture"}))[0]["error"] and not desk.questions and not desk.thrown


def test_with_the_approvals_off_the_drag_waits_for_the_yes_too():
    desk = Desk(DESKTOP, title="Bureau", approvals="off")
    assert "ended" in desk.run(DRAG)[0] and len(desk.questions) == 1 and not desk.calls
