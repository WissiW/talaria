"""Windows and Linux: a payment or a deletion is done after a real yes, for that one step, on that same control."""
import json
import re
from pathlib import Path

import pytest

from talaria import brain
from talaria.driver import Driver
from talaria.safety import Policy

BIN = (900, 10, 30, 30)
ROWS = [(1, "Button", "Supprimer", BIN), (2, "ListItem", "Rapport.pdf", (10, 60, 400, 30)), (3, "ListItem", "Devis.pdf", (10, 100, 400, 30))]


@pytest.fixture(autouse=True)
def french(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")


class Desk:
    """A window that can change while a question is up, and someone who answers it `after` some seconds."""

    def __init__(self, controls=(), app="Files", title="Documents", answer=None, after=2.0, change=None, **kw):
        self.app, self.title, self.controls = app, title, list(controls)
        self.more = kw.pop("more", 0)   # controls that Hermes leaves out of its answer
        self.answer, self.after, self.change = answer, after, change
        self.calls, self.shown, self.now, self.asked_at = [], [], 0.0, None
        self.gone, self.asked_first, self.asked_was = False, None, None
        kw.setdefault("platform", "linux")
        self.driver = Driver(self.hands, Policy(), show=self.show, browser=lambda url: None, sleep=self.sleep, clock=lambda: self.now,
                             snap=lambda: {"image": "AAAA", "width": 1000, "height": 500, "scale": 1}, **kw)
        self.driver.look()

    def hands(self, args):
        if args["action"] == "list_windows":
            return json.dumps({"windows": [{"app_name": self.app, "title": self.title}]})
        if args["action"] != "capture":
            self.calls.append(args)
            return json.dumps({"ok": True})
        return json.dumps({"width": 1000, "height": 500, "app": self.app, "window_title": self.title, "total_elements": len(self.controls) + self.more, "elements": [
            {"index": i, "role": role, "label": label, "bounds": box and list(box)} for i, role, label, box in self.controls]})

    def show(self, message):
        self.shown.append(message)
        if message.get("ask"):
            self.asked_at = self.asked_was = self.now
            self.asked_first = self.now if self.asked_first is None else self.asked_first

    def sleep(self, seconds):
        self.now += seconds
        if self.asked_at is None or self.now - self.asked_at < self.after:
            return
        self.asked_at = None
        if self.change:
            self.change(self)
        if self.answer == "yes":
            self.driver.yes(self.questions[-1]["ask"])
        elif self.answer == "stop":
            self.gone = True
        elif callable(self.answer):
            self.answer(self)

    def run(self, *steps):
        out = self.driver.run([{"call_id": str(i), "name": name, "args": args} for i, (name, args) in enumerate(steps)], lambda: self.gone)
        return [r["result"] for r in out]

    @property
    def questions(self):
        return [m for m in self.shown if m["type"] == "countdown" and m.get("ask")]

    @property
    def counts(self):
        return [m for m in self.shown if m["type"] == "countdown" and not m.get("ask")]


DELETE = ("click", {"element": 1, "label": "Supprimer", "intent": "delete", "about": "Rapport.pdf"})


def test_a_deletion_waits_for_a_yes_then_is_done():
    desk = Desk(ROWS, answer="yes")
    assert desk.run(DELETE)[0]["ok"] and desk.calls == [{"action": "click", "element": 1}]
    question = desk.questions[0]
    assert question == {"type": "countdown", "ask": question["ask"], "seconds": 60, "kind": "delete", "text": "Je supprime « Rapport.pdf » ?",
                        "control": "Supprimer"}
    assert not desk.counts, "one question, no countdown on top"


def test_silence_is_never_a_yes():
    desk = Desk(ROWS)
    out = desk.run(DELETE, ("press_keys", {"keys": "tab"}))
    assert not desk.calls and 60 <= desk.now < 62
    assert out[0]["ok"] is False and out[0]["ended"].startswith("Je n'ai pas eu ton accord") and "Do not retry" in out[0]["error"]
    assert out[1]["skipped"]


def test_a_yes_to_another_question_is_not_this_one():
    desk = Desk(ROWS, answer=lambda d: d.driver.yes(d.questions[-1]["ask"] - 1) or d.driver.yes(d.questions[-1]["ask"] + 1))
    desk.driver.yes(1)   # before anything was asked
    assert "ended" in desk.run(DELETE)[0] and not desk.calls


def test_two_deletions_are_two_questions():
    desk = Desk(ROWS, answer="yes")
    desk.run(DELETE, DELETE)
    first, second = (q["ask"] for q in desk.questions)
    assert second > first and len(desk.calls) == 2


def test_with_the_approvals_off_a_deletion_or_a_payment_still_waits_for_the_yes():
    desk = Desk(ROWS, approvals="off")
    assert "ended" in desk.run(DELETE)[0] and len(desk.questions) == 1 and not desk.calls
    pay = [(1, "Button", "Payer 20 €", BIN), (2, "Text", "Total : 20 €", (10, 60, 400, 30)), (3, "Edit", "Code promo", (10, 100, 400, 30))]
    for step in (("click", {"element": 1, "label": "Payer 20 €"}), ("press_keys", {"keys": "return", "_mark": {"asked": True}})):
        desk = Desk(pay, app="chrome.exe", title="Panier - Google Chrome", approvals="off")
        assert "ended" in desk.run(step)[0] and len(desk.questions) == 1 and not desk.calls, step
    alert = [(1, "Text", "Supprimer « Rapport.pdf » ?", (10, 10, 300, 20)), (2, "Button", "Supprimer", BIN), (3, "Button", "Annuler", (800, 10, 30, 30))]
    for step in (("press_keys", {"keys": "return"}), ("type_text", {"text": " "})):   # a key presses the dialog's button
        desk = Desk(alert, title="", approvals="off")
        assert "ended" in desk.run(step)[0] and not desk.calls, step


def test_a_stop_or_a_refusal_ends_the_question_as_it_ends_a_countdown():
    desk = Desk(ROWS, answer="stop")
    out = desk.run(DELETE)[0]
    assert out["cancelled"] and "ended" not in out and not desk.calls


def test_a_refusal_after_the_yes_still_stops_it():
    desk = Desk(ROWS, answer=lambda d: (d.driver.yes(d.questions[-1]["ask"]), setattr(d, "gone", True)))
    assert desk.run(DELETE)[0]["cancelled"] and not desk.calls


def test_the_question_waits_while_the_user_speaks():
    desk = Desk(ROWS)
    sleep, desk.driver.sleep = desk.sleep, lambda s: (sleep(s), desk.now < 100 and desk.driver.hold())
    assert "ended" in desk.run(DELETE)[0] and desk.now > 150


# ── The same control, or nothing ─────────────────────────────────────────────

def test_after_the_yes_the_control_is_found_again_under_its_new_number():
    def renumbered(desk):
        desk.controls = [(i + 4, role, label, box) for i, role, label, box in ROWS]
    desk = Desk(ROWS, answer="yes", change=renumbered)
    assert desk.run(DELETE)[0]["ok"] and desk.calls == [{"action": "click", "element": 5}]


LINES = [(1, "Text", "Rapport.pdf", (10, 60, 400, 30)), (2, "Button", "Supprimer", (900, 60, 30, 30)),
         (3, "Text", "Devis.pdf", (10, 100, 400, 30)), (4, "Button", "Supprimer", (900, 100, 30, 30))]


def swapped(desk):
    desk.controls = [(1, "Text", "Devis.pdf", (10, 60, 400, 30)), LINES[1], (3, "Text", "Rapport.pdf", (10, 100, 400, 30)), LINES[3]]


@pytest.mark.parametrize("controls,step,change", [
    (LINES, ("click", {"element": 2, "label": "Supprimer"}), swapped),                                          # another row under it
    (LINES, ("click", {"x": 915, "y": 150, "label": "Supprimer"}), swapped),
    (ROWS, DELETE, lambda d: d.controls.pop(0)),                                                                # gone
    (ROWS, DELETE, lambda d: d.controls.__setitem__(0, (1, "Button", "Supprimer", (500, 10, 30, 30)))),         # elsewhere
    (ROWS, DELETE, lambda d: d.controls.append((9, "Button", "Supprimer", (950, 10, 30, 30)))),                 # one more
    (ROWS, DELETE, lambda d: setattr(d, "title", "Photos")),                                                    # another folder
    (ROWS, DELETE, lambda d: setattr(d, "app", "Mail")),
    (ROWS, DELETE, lambda d: d.controls.pop()),                                                                 # it names no thing: the window has to be the same
    (ROWS, ("press_keys", {"keys": "shift+delete"}), lambda d: setattr(d, "title", "Photos")),
    ([(1, "Button", "", BIN), (2, "Text", "Rapport.pdf", (10, 60, 400, 30))], ("click", {"element": 1, "label": "Corbeille"}),
     lambda d: d.controls.pop()),
])
def test_after_the_yes_nothing_is_done_when_the_screen_changed(controls, step, change):
    desk = Desk(controls, answer="yes", change=change)
    out = desk.run(step)[0]
    assert not desk.calls and out["ok"] is False and out["ended"].startswith("Quelque chose a changé")


def test_a_clock_or_a_counter_that_moves_is_not_another_screen():
    def ticking(desk):
        desk.title = "(4) Documents"
        desk.controls = [*ROWS, (4, "Text", "14:06", (0, 480, 50, 20)), (5, "Text", "46 %", (60, 480, 50, 20))]
    desk = Desk([*ROWS, (4, "Text", "14:05", (0, 480, 50, 20)), (5, "Text", "45 %", (60, 480, 50, 20))], title="(3) Documents",
                answer="yes", change=ticking)
    assert desk.run(DELETE)[0]["ok"] and len(desk.calls) == 1


def test_a_button_that_names_the_thing_does_not_mind_the_rest_of_the_window():
    named = [(1, "Button", "Supprimer Rapport.pdf", BIN), *ROWS[1:]]
    desk = Desk(named, answer="yes", change=lambda d: d.controls.pop())
    assert desk.run(("click", {"element": 1, "label": "Supprimer Rapport.pdf"}))[0]["ok"] and len(desk.calls) == 1


VIEWER = [(1, "Button", "Supprimer la photo", BIN), (2, "Text", "Mariage.jpg", (10, 300, 200, 30))]


@pytest.mark.parametrize("label", ["Supprimer la photo", "Delete photo", "Delete event", "Supprimer la ligne", "Supprimer le contact", "Supprimer tout",
                                   "Supprimer cette facture", "Supprimer 3 éléments"])
@pytest.mark.parametrize("about", ["Mariage.jpg", "la photo du mariage", ""])
def test_a_button_that_says_only_what_kind_of_thing_it_deletes_is_not_enough(label, about):
    """The viewer went on to the next one while the question was up."""
    def next_one(desk):
        desk.title = "Contrat.jpg"
        desk.controls = [desk.controls[0], (2, "Text", "Contrat.jpg", (10, 300, 200, 30))]
    step = ("click", {"element": 1, "label": label, "intent": "delete", "about": about})
    desk = Desk([(1, "Button", label, BIN), VIEWER[1]], title="Mariage.jpg", answer="yes", change=next_one)
    assert "ended" in desk.run(step)[0] and not desk.calls
    desk = Desk([(1, "Button", label, BIN), VIEWER[1]], title="Photos", answer="yes",      # only a loose text tells
                change=lambda d: (next_one(d), setattr(d, "title", "Photos")))
    assert "ended" in desk.run(step)[0] and not desk.calls


MAIL = [(1, "Button", "Supprimer", BIN), (2, "Text", "Réunion de jeudi", (10, 60, 400, 30)), (3, "Text", "en ligne", (10, 100, 90, 20))]


@pytest.mark.parametrize("change", [
    lambda d: d.controls.pop(),                                                                     # a notice goes
    lambda d: d.controls.append((9, "Text", "Conversation placée dans la corbeille", (300, 400, 300, 30))),
    lambda d: d.controls.extend([(9, "Text", "Conversation archivée", (300, 400, 200, 30)), (10, "Button", "Annuler", (520, 400, 60, 30))]),
    lambda d: d.controls.__setitem__(2, (3, "Text", "écrit…", (10, 100, 90, 20))),
])
def test_a_notice_that_comes_or_goes_does_not_undo_the_yes(change):
    desk = Desk(MAIL, app="Mail", title="Boîte de réception", answer="yes", after=8, change=change)
    assert desk.run(("click", {"element": 1, "label": "Supprimer", "intent": "delete", "about": "Réunion de jeudi"}))[0]["ok"] and len(desk.calls) == 1


@pytest.mark.parametrize("change", [
    lambda d: d.controls.__setitem__(1, (2, "Text", "Dentiste", (10, 60, 400, 30))),                # another mail
    lambda d: d.controls.append((9, "ListItem", "Dentiste", (10, 200, 400, 30))),                   # another row
    lambda d: d.controls.append((9, "CheckBox", "Tout sélectionner", (10, 200, 30, 30))),
    lambda d: setattr(d, "title", "Envoyés"),
])
def test_what_says_which_one_it_is_must_not_have_moved(change):
    desk = Desk(MAIL, app="Mail", title="Boîte de réception", answer="yes", change=change)
    assert "ended" in desk.run(("click", {"element": 1, "label": "Supprimer", "intent": "delete", "about": "Réunion de jeudi"}))[0] and not desk.calls


def test_a_total_that_changed_is_another_payment():
    desk = Desk([(1, "Button", "Payer", BIN), (2, "Text", "Billet de train", (10, 60, 400, 30)), (3, "Text", "Total : 45 €", (10, 100, 400, 30))],
                answer="yes", change=lambda d: d.controls.__setitem__(2, (3, "Text", "Total : 450 €", (10, 100, 400, 30))))
    assert "ended" in desk.run(("click", {"element": 1, "label": "Payer", "about": "Billet de train"}))[0] and not desk.calls


def test_two_buttons_of_one_name_and_no_known_place_cannot_be_told_apart():
    twice = [(1, "Button", "Supprimer", None), (2, "Button", "Supprimer", None)]
    desk = Desk(twice, answer="yes")
    assert "ended" in desk.run(("click", {"element": 2, "label": "Supprimer"}))[0] and not desk.calls


def test_a_stop_while_the_window_is_read_again_after_the_yes_still_counts():
    desk = Desk(ROWS, answer="yes")
    hands = desk.driver.raw_call

    def read(args):
        if args["action"] == "capture" and desk.questions and desk.asked_at is None:   # answered: the look that finds it again
            desk.gone = True
        return hands(args)
    desk.driver.raw_call = read
    assert desk.run(("press_keys", {"keys": "shift+delete"}))[0]["cancelled"] and not desk.calls


def test_a_protected_page_that_came_in_front_meanwhile_gets_nothing():
    desk = Desk(ROWS, answer="yes", change=lambda d: (setattr(d, "app", "chrome"), setattr(d, "title", "PayPal - Google Chrome")))
    assert "ended" in desk.run(DELETE)[0] and not desk.calls


def test_the_control_clicked_is_the_one_on_the_screen_when_it_is_asked():
    """The plan's own steps moved things since the brain looked: the number it gave is an old one."""
    desk = Desk(ROWS, answer="yes")
    desk.controls = [(i + 1, role, label, box) for i, role, label, box in ROWS]
    assert desk.run(DELETE)[0]["ok"] and desk.calls == [{"action": "click", "element": 2}]
    desk = Desk(ROWS, answer="yes")
    desk.controls = ROWS[1:]
    assert "not on the screen" in desk.run(DELETE)[0]["error"] and not desk.questions


# ── What is asked ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("controls,step,text,control", [
    (ROWS, DELETE, "Je supprime « Rapport.pdf » ?", "Supprimer"),
    (ROWS, ("click", {"element": 1, "label": "Supprimer"}), "Je clique sur « Supprimer » ?", None),
    ([(1, "Button", "Supprimer Devis.pdf", BIN)], ("click", {"element": 1, "label": "Supprimer", "intent": "delete", "about": "Rapport.pdf"}),
     "Je clique sur « Supprimer Devis.pdf » ?", None),                          # what the button says, not what the model says
    (ROWS, ("click", {"element": 2, "label": "Rapport.pdf", "intent": "delete"}), "Je supprime « Rapport.pdf » ?", None),
    ([(1, "Button", "", BIN)], ("click", {"element": 1, "label": "Corbeille"}), "Je clique sur « Corbeille » ?", None),
    ([(1, "Button", "Payer 45 €", BIN)], ("click", {"element": 1, "label": "Payer 45 €"}), "Je clique sur « Payer 45 € » ?", None),
    ([(1, "Button", "Payer", BIN), (2, "Text", "Total : 45,00 €", BIN)], ("click", {"element": 1, "label": "Payer", "about": "billet, 45 €"}),
     "Je paie « billet, 45 € » ?", "Payer"),
    ([(1, "Button", "Payer", BIN), (2, "Text", "Total : 450 €", BIN)], ("click", {"element": 1, "label": "Payer", "about": "billet, 45 €"}),
     "Je lance le paiement ?", "Payer"),                                        # an amount that is not on the screen
    ([(1, "Button", "Payer", BIN), (2, "Text", "Total : 450 €", BIN)], ("click", {"element": 1, "label": "Payer", "about": "billet de train, 45"}),
     "Je lance le paiement ?", "Payer"),                                        # nor one without its currency
    ([(1, "Button", "Payer", BIN), (2, "Text", "Total : 450 €", BIN)], ("click", {"element": 1, "label": "Payer", "about": "billet, 45,00"}),
     "Je lance le paiement ?", "Payer"),
    ([(1, "Button", "Payer", BIN), (2, "Text", "Total : 450 €", BIN), (3, "Text", "Livraison 45 €", BIN)],
     ("click", {"element": 1, "label": "Payer", "about": "billet, 45 €"}), "Je lance le paiement ?", "Payer"),      # on the screen, and not the total
    ([(1, "Button", "Payer", BIN), (2, "Text", "Total : 450 €", BIN), (3, "Text", "Livraison 45 €", BIN)],
     ("click", {"element": 1, "label": "Payer", "about": "billet, 450"}), "Je paie « billet, 450 » ?", "Payer"),
    (VIEWER, ("click", {"element": 1, "label": "Supprimer la photo", "about": "Mariage.jpg"}), "Je supprime « Mariage.jpg » ?", "Supprimer la photo"),
    (VIEWER, ("click", {"element": 1, "label": "Supprimer la photo"}), "Je clique sur « Supprimer la photo » ?", None),
    ([(1, "Button", "Supprimer tout", BIN)], ("click", {"element": 1, "label": "Supprimer tout", "about": "Rapport.pdf"}),
     "Je clique sur « Supprimer tout » ?", None),                               # it does more than the model says
    ([(1, "Button", "Supprimer Projet Alpha", BIN)], ("click", {"element": 1, "label": "Supprimer", "about": "Projet Alpha"}),
     "Je clique sur « Supprimer Projet Alpha » ?", None),
    ([(1, "Button", "Payer", BIN)], ("click", {"element": 1, "label": "Payer"}), "Je lance le paiement ?", "Payer"),
    (ROWS, ("press_keys", {"keys": "cmd+delete", "about": "Rapport.pdf"}), "Je supprime « Rapport.pdf » ?", "ctrl+delete"),
    (ROWS, ("press_keys", {"keys": "cmd+delete"}), "Je supprime ce qui est sélectionné ?", "ctrl+delete"),
    ([(1, "Text", "Voulez-vous vraiment supprimer ces 3 éléments ?", BIN), (2, "Button", "OK", BIN)], ("click", {"element": 2, "label": "OK"}),
     "Je clique sur « OK » ?", "Voulez-vous vraiment supprimer ces 3 él…"),
    (ROWS, ("click", {"element": 1, "label": "Supprimer", "about": "un nom de fichier vraiment beaucoup trop long.pdf"}),
     "Je supprime « un nom de fichier vraiment beaucoup tro… » ?", "Supprimer"),
])
def test_the_question_names_the_thing(controls, step, text, control):
    desk = Desk(controls, answer="yes")
    assert desk.run(step)[0]["ok"], desk.shown
    assert [q["text"] for q in desk.questions] == [text] and desk.questions[0].get("control") == control


def test_text_typed_then_sent_with_a_payment_is_asked_once():
    desk = Desk([(1, "Edit", "Montant", BIN)], answer="yes")
    assert desk.run(("type_text", {"element": 1, "label": "Montant", "text": "45", "submit": True, "intent": "pay"}))[0]["ok"]
    assert [(q["text"], q["control"]) for q in desk.questions] == [("Je lance le paiement ?", "45")] and not desk.counts
    assert desk.calls[-1] == {"action": "key", "keys": "return"}


def test_a_deletion_is_asked_as_one_even_when_the_model_says_it_sends():
    # In a window whose text asks before deleting, Return deletes.
    desk = Desk([(1, "Edit", "Nom", BIN), (2, "Text", "Voulez-vous vraiment supprimer ce dépôt ?", (10, 200, 300, 30))], answer="yes")
    desk.run(("type_text", {"element": 1, "label": "Nom", "text": "atelier", "submit": True, "intent": "send"}))
    assert not desk.counts and [q["text"] for q in desk.questions] == ["Je supprime ce qui est sélectionné ?"] \
        and desk.questions[0]["control"].startswith("Voulez-vous vraiment supprimer")


@pytest.mark.parametrize("intent,counts", [("none", 0), ("delete", 1)])
def test_a_right_click_on_a_deletion_only_opens_its_menu(intent, counts):
    desk = Desk(ROWS)
    step = ("click", {"element": 2, "label": "Rapport.pdf", "button": "right", "intent": intent, "about": "Rapport.pdf"})
    assert desk.run(step)[0]["ok"] and not desk.questions and len(desk.counts) == counts
    assert desk.run(("click", {"element": 1, "label": "Supprimer", "button": "right"}))[0]["ok"] and not desk.questions


def test_the_question_says_whether_it_is_a_payment_or_a_deletion():
    desk = Desk([(1, "Button", "Payer 45 €", BIN)], answer="yes")
    desk.run(("click", {"element": 1, "label": "Payer 45 €"}))
    assert desk.questions[0]["kind"] == "pay"


def test_a_click_inside_a_pane_named_after_the_bin_is_not_a_deletion():
    desk = Desk([(1, "Pane", "Corbeille", (0, 0, 1000, 500)), (2, "ListItem", "Rapport.pdf", (10, 60, 400, 30))])
    assert desk.run(("click", {"x": 100, "y": 150, "label": "Rapport.pdf"}))[0]["ok"] and not desk.questions


# ── Hermes's own question ────────────────────────────────────────────────────

class Asking(Desk):
    """Hermes in front of the hands: it asks once for each kind of action, and keeps what is granted for the session."""

    def __init__(self, *args, allow_session=True, **kw):
        super().__init__(*args, **kw)
        self.granted, self.answers, self.allow_session = set(), [], allow_session
        self.driver.new_session()

    def hands(self, args):
        kind = args["action"]
        if kind not in ("capture", "list_windows") and kind not in getattr(self, "granted", {kind}):
            looks = len(self.calls)
            answer = self.driver.hermes_asks(f"computer_use: {kind}", "Allow?", allow_session=self.allow_session)
            assert len(self.calls) == looks, "nothing goes to computer_use while it waits for its answer"
            self.answers.append(answer)
            if answer == "session":
                self.granted.add(kind)
            if answer not in ("session", "once"):
                return json.dumps({"error": "BLOCKED: denied by user"})
        return super().hands(args)


CLICK = ("click", {"element": 1, "label": "Exporter"})
EXPORT = [(1, "Button", "Exporter", BIN), *ROWS[1:]]
ASK_HERMES = "Hermes demande : Talaria peut utiliser la souris et le clavier pour cette séance ?"


def test_hermes_s_question_is_asked_for_real_and_never_answered_for_the_user():
    desk = Asking(EXPORT)
    out = desk.run(CLICK)[0]
    assert [q["text"] for q in desk.questions] == [ASK_HERMES] and not desk.calls and "kind" not in desk.questions[0]
    assert desk.answers == ["timeout"] and out["ended"].startswith("Je n'ai pas eu ton accord")
    desk = Asking(EXPORT, answer="stop")
    assert desk.run(CLICK)[0]["cancelled"] and desk.answers == ["deny"] and not desk.calls


def test_one_yes_is_for_the_whole_session_and_every_kind_of_action():
    desk = Asking(EXPORT, answer="yes")
    out = desk.run(CLICK, CLICK, ("press_keys", {"keys": "tab"}), ("type_text", {"text": "bonjour"}))
    assert all(r["ok"] for r in out) and len(desk.questions) == 1 and len(desk.calls) == 4
    assert desk.answers[1:] == ["session"] * 3 and desk.granted == {"click", "key", "type"}


def test_a_yes_that_hermes_takes_for_once_is_given_once():
    desk = Asking(EXPORT, answer="yes", allow_session=False)
    assert all(r["ok"] for r in desk.run(CLICK, CLICK)) and desk.answers[1:] == ["once", "once"] and len(desk.questions) == 1


def test_a_new_session_asks_again_and_takes_back_what_hermes_had_kept(monkeypatch):
    import sys
    import types
    cleared = []
    gate = types.ModuleType("tools.approval")
    gate.get_current_session_key, gate.clear_session = lambda: "talaria", cleared.append
    monkeypatch.setitem(sys.modules, "tools", types.ModuleType("tools"))
    monkeypatch.setitem(sys.modules, "tools.approval", gate)
    desk = Asking(EXPORT, answer="yes")
    desk.run(CLICK)
    assert not cleared
    desk.driver.new_session()
    desk.granted.clear()
    desk.run(CLICK)
    assert cleared == ["talaria"] and len(desk.questions) == 2


def test_after_hermes_s_yes_the_click_goes_to_the_same_control():
    """The capture that finds it again gives new numbers, and a button came above while the question was up."""
    def above(desk):
        desk.controls = [(1, "Button", "Filtrer", (500, 200, 30, 30)), *((i + 1, *rest) for i, *rest in EXPORT)]
    desk = Asking(EXPORT, answer="yes", change=above)
    assert desk.run(CLICK)[0]["ok"] and desk.calls == [{"action": "click", "element": 2}]
    desk = Asking(EXPORT, answer="yes", change=lambda d: d.controls.pop(0))
    assert "ended" in desk.run(CLICK)[0] and not desk.calls


def test_after_hermes_s_yes_nothing_is_typed_in_another_app():
    desk = Asking([(1, "Edit", "Note", BIN)], app="Notes", answer="yes", change=lambda d: setattr(d, "app", "Mail"))
    assert "ended" in desk.run(("type_text", {"text": "bonjour"}))[0] and not desk.calls
    # A page that goes on loading is the same window.
    desk = Asking([(1, "Edit", "Recherche", BIN)], app="chrome", title="YouTube", answer="yes", change=lambda d: setattr(d, "title", "Accueil - YouTube"))
    assert desk.run(("type_text", {"text": "bonjour"}))[0]["ok"] and desk.calls


def test_what_the_user_copies_during_the_question_is_not_pasted_and_comes_back(monkeypatch):
    import talaria.driver as module
    held, later = {"text": "avant"}, []
    monkeypatch.setattr(module, "_copy", lambda text: held.__setitem__("text", text) or True)
    monkeypatch.setattr(module, "_clipboard", lambda: held["text"])
    monkeypatch.setattr(module.threading, "Timer", lambda seconds, then, args=(): type("T", (), {"start": lambda self: later.append(lambda: then(*args))})())
    desk = Asking([(1, "Edit", "Note", BIN)], answer="yes", change=lambda d: held.__setitem__("text", "copié pendant la question"))
    pasted, hands = [], desk.driver.raw_call
    desk.driver.raw_call = lambda args: (pasted.append(held["text"]) if args["action"] == "key" else None, hands(args))[1]
    assert desk.run(("type_text", {"text": "a\nb"}))[0]["ok"] and pasted[-1] == "a\nb"
    later[0]()
    assert held["text"] == "copié pendant la question"


def test_a_payment_is_asked_even_when_hermes_has_just_been_answered():
    desk = Asking(ROWS, answer="yes")
    assert desk.run(DELETE)[0]["ok"] and [q["text"] for q in desk.questions] == ["Je supprime « Rapport.pdf » ?", ASK_HERMES]


def test_hermes_that_does_not_ask_costs_no_extra_look():
    looks = []
    desk = Desk(EXPORT)
    desk.driver.new_session()
    hands = desk.driver.raw_call
    desk.driver.raw_call = lambda args: (looks.append(1) if args["action"] == "capture" else None, hands(args))[1]
    desk.run(CLICK, CLICK, CLICK)
    assert len(looks) <= 1 and not desk.questions


def desktop_tool(monkeypatch):
    import sys
    import types
    seen = {}
    tool = types.ModuleType("tools.computer_use.tool")
    tool.set_approval_callback = lambda cb: seen.setdefault("cb", cb)
    for name, mod in {"tools": types.ModuleType("tools"), "tools.computer_use": types.ModuleType("tools.computer_use"),
                      "tools.computer_use.tool": tool}.items():
        monkeypatch.setitem(sys.modules, name, mod)
    return seen


def test_the_brain_gives_hermes_s_questions_to_the_driver_and_the_check_command_to_hermes(monkeypatch):
    import io
    from types import SimpleNamespace as NS

    from talaria import commands, driver
    seen = desktop_tool(monkeypatch)
    monkeypatch.setattr(driver, "load_computer_use", lambda: True)
    made = []
    monkeypatch.setattr(driver.Driver, "new_session", lambda self: made.append(self))
    lines = [{"type": "task", "id": str(i), "text": "x", "image": "AAAA", "session": session} for i, session in enumerate(["a", "a", "b", None])]
    brain.serve(lambda key, default: default, stdin=io.StringIO("".join(json.dumps(m) + "\n" for m in lines)), stdout=io.StringIO(),
                complete=lambda *a: NS(content="Fait.", tool_calls=[]), drive=True, dispatch=lambda name, args: json.dumps({"elements": []}))
    assert seen["cb"] == made[0].hermes_asks and len(made) == 2, "at the start, then when another session begins"
    seen.clear()
    commands.screen_cli(NS(do=""), setting=lambda key, default: default, dispatch=lambda name, args: json.dumps({"elements": []}), out=lambda text: None)
    assert "cb" not in seen, "there the terminal is the user's: Hermes asks in it"


# ── What the brain does of it ────────────────────────────────────────────────

def test_a_step_that_ended_on_its_yes_is_said_once_and_the_model_is_not_asked_again():
    from types import SimpleNamespace as NS
    asked, sent = [], []

    def complete(messages, tools):
        asked.append(1)
        return NS(content="", tool_calls=[NS(id="c", function=NS(name="click", arguments=json.dumps({"label": "Supprimer", "intent": "delete"})))])
    answer = {"results": [{"call_id": "c", "result": {"ok": False, "ended": "Je n'ai rien fait.", "error": "Not done"}}]}
    mind = brain.Brain(complete)
    mind.run({"id": "1", "text": "supprime"}, sent.append, lambda _: answer)
    assert len(asked) == 1 and [(m["text"], m["ended"]) for m in sent if m["type"] == "done"] == [("Je n'ai rien fait.", True)]
    assert any("Je n'ai rien fait." in str(entry) for entry in mind.history), "« oui » comes next: it must know to what"


def test_the_app_s_yes_reaches_the_driver_while_a_step_waits():
    import io
    from types import SimpleNamespace as NS
    desk = Desk(ROWS)
    heard = []
    desk.driver.yes = heard.append
    lines = [{"type": "yes", "ask": 7}, {"type": "yes"}, {"type": "yes", "ask": "x"}, {"type": "quit"}]
    brain.serve(lambda key, default: default, stdin=io.StringIO("".join(json.dumps(m) + "\n" for m in lines)), stdout=io.StringIO(),
                complete=lambda *a: NS(content="", tool_calls=[]), drive=True, driver=desk.driver)
    assert heard == [7]


LANGS = ("fr", "en", "es", "de")
TEXTS = ("ask_hermes", "ask_delete", "ask_pay", "ask_pay_any", "ask_allow", "ask_allow_in", "ask_click", "ask_keys", "no_yes", "moved", "ask_run", "ask_type", "ask_paste", "ask_agent", "ask_send_keys", "ask_site", "ask_return")


@pytest.mark.parametrize("key", TEXTS)
def test_the_questions_exist_in_the_four_languages(key):
    row = brain.SPOKEN[key]
    assert set(row) == set(LANGS) and len({tuple(sorted(re.findall(r"\{\w+\}", text))) for text in row.values()}) == 1
    assert len(set(row.values())) == 4 and all(text.rstrip().endswith("?") for text in row.values())


def test_the_model_can_name_what_it_deletes_or_pays():
    from talaria import live
    tools = {d["name"]: d["parameters"] for d in live.function_declarations() if "parameters" in d}
    for name in ("click", "type_text", "press_keys"):
        assert "about" in tools[name]["properties"] and "about" not in tools[name]["required"]
    assert "`about`" in live.SYSTEM_INSTRUCTION
    step = {"tool": "press_keys", "intent": "delete", "about": "Rapport.pdf", "args": {"keys": "cmd+delete"}}
    assert brain._step(step, {"press_keys"})[1] == {"keys": "cmd+delete", "intent": "delete", "about": "Rapport.pdf"}


# ── Losses that wait for nothing ─────────────────────────────────────────────

BUTTON = (10, 60, 200, 30)


@pytest.mark.parametrize("label", ["Ne pas enregistrer", "Don’t Save", "Nicht speichern", "Nicht sichern", "No guardar"])
def test_work_lost_waits_three_seconds(label):
    desk = Desk([(1, "Button", label, BUTTON)], app="Writer", title="Lettre")
    assert desk.run(("click", {"element": 1, "label": label}))[0]["ok"] and len(desk.counts) == 1 and not desk.questions


@pytest.mark.parametrize("label", ["Tous les utilisateurs disposant du lien", "Anyone with the link", "Cualquier persona con el enlace",
                                   "Cualquier usuario que tenga el enlace", "Jeder, der über den Link verfügt", "Alle mit dem Link"])
def test_what_is_opened_to_whoever_has_the_link_is_published(label):
    desk = Desk([(1, "Button", label, BUTTON)], app="Writer", title="Lettre")
    assert "ended" in desk.run(("click", {"element": 1, "label": label}))[0] and len(desk.questions) == 1 and not desk.counts + desk.calls


@pytest.mark.parametrize("label", ["Enregistrer", "Partager", "Copier le lien", "Save", "Restreint", "Fermer"])
def test_the_buttons_beside_them_wait_for_nothing(label):
    desk = Desk([(1, "Button", label, BUTTON)], app="Writer", title="Lettre")
    assert desk.run(("click", {"element": 1, "label": label}))[0]["ok"] and not desk.counts + desk.questions


LINE = (1, "ListItem", "Rapport.pdf", BUTTON)


@pytest.mark.parametrize("app, title", [("explorer.exe", "Documents"), ("Explorateur de fichiers", "Documents"), ("org.gnome.Nautilus", "Documents"), ("Files", "Documents"),
                                        ("Outlook", "Boîte de réception - Outlook"), ("thunderbird.exe", "Courrier entrant"), ("Photos", "Photos"),
                                        ("chrome", "Mon Drive - Google Drive - Google Chrome"), ("msedge", "Courrier - Marie - Outlook - Personnel - Microsoft\u200b Edge")])
def test_the_delete_key_on_a_file_a_mail_or_a_photo_waits_for_a_yes(app, title):
    for before in ([], [("click", {"element": 1, "label": "Rapport.pdf"})]):
        desk = Desk([LINE], app=app, title=title)
        for keys in ("delete", "forwarddelete", "fn+delete"):   # what a Mac calls it
            desk.shown.clear()
            desk.run(*before, ("press_keys", {"keys": keys, "about": "Rapport.pdf"}))
            assert [q["text"] for q in desk.questions] == ["Je supprime « Rapport.pdf » ?"] and not [c for c in desk.calls if c["action"] == "key"], keys


@pytest.mark.parametrize("app, title, controls, steps", [
    ("olk.exe", "Nouveau message - Outlook", [(1, "Edit", "Corps du message", BUTTON)], []),
    ("thunderbird.exe", "Rédaction : (sans objet)", [(1, "Edit", "Corps", BUTTON)], []),
    ("explorer.exe", "Documents", [LINE], [("press_keys", {"keys": "f2"}), ("press_keys", {"keys": "ctrl+a"})]),
    ("Outlook", "Boîte de réception - Outlook", [LINE, (2, "Edit", "Rechercher", BUTTON)], [("click", {"element": 2, "label": "Rechercher"})]),
    ("Outlook", "Boîte de réception - Outlook", [LINE, (2, "Edit", "Réponse", BUTTON)], [("type_text", {"element": 2, "label": "Réponse", "text": "Bonjour"})]),
    ("Excel", "Budget.xlsx - Excel", [LINE], []), ("Writer", "Lettre", [LINE], []), ("chrome", "Agenda - Google Chrome", [LINE], []),
])
def test_the_delete_key_in_a_text_or_a_cell_waits_for_nothing(app, title, controls, steps):
    desk = Desk(controls, app=app, title=title)
    assert desk.run(*steps, ("press_keys", {"keys": "delete"}))[-1]["ok"] and not desk.questions + desk.counts


SHOP = [(1, "Edit", "Votre message au vendeur", BUTTON), (2, "Button", "Acheter 120,00 €", (10, 140, 200, 30)), (3, "Edit", "Quantité", (10, 200, 200, 30)),
        (4, "Edit", "Rechercher un article", (10, 240, 200, 30))]


@pytest.mark.parametrize("controls", [SHOP, [*SHOP[:1], (2, "Button", "Payer", BUTTON), *SHOP[2:], (5, "Text", "Total : 45,00 €", BUTTON)]])
def test_on_a_page_that_pays_return_is_not_pressed_and_the_model_is_told_to_click(controls):
    for steps in ([("type_text", {"element": 1, "label": "Votre message au vendeur", "text": "Bonjour", "submit": True})],
                  [("type_text", {"element": 3, "label": "Quantité", "text": "2"}), ("press_keys", {"keys": "return"})]):
        desk = Desk(controls, app="chrome", title="Vélo - Petites annonces - Google Chrome")
        out = desk.run(*steps)[-1]
        assert out["ok"] is False and "click the button" in out["error"] and not desk.questions + desk.counts
        assert [c["action"] for c in desk.calls if c["action"] in ("type", "key")] == ["type"]
    assert not Desk(controls, app="chrome", title="Vélo - Google Chrome").run(("press_keys", {"keys": "shift+return"}))[0]["ok"]   # it presses a button all the same
    desk = Desk(controls, app="chrome", title="Vélo - Petites annonces - Google Chrome")
    assert desk.run(("type_text", {"element": 4, "label": "Rechercher un article", "text": "vélo", "submit": True}))[0]["ok"]


def test_a_page_that_only_shows_a_price_or_an_app_takes_its_return():
    for app, title, button in (("chrome", "Vélo - Google Chrome", "Voir l'offre à 120 €"), ("chrome", "Vélo - Google Chrome", "Acheter"), ("Caisse", "Caisse", "Payer 45 €")):
        desk = Desk([(1, "Edit", "Ville", BUTTON), (2, "Button", button, BUTTON)], app=app, title=title)
        assert desk.run(("type_text", {"element": 1, "label": "Ville", "text": "Lyon", "submit": True}))[0]["ok"], button


def test_a_question_shows_the_number_and_says_it_covered():
    iban = "FR76 3000 6000 0112 3456 7890 189"
    desk = Desk([(1, "Button", f"Supprimer {iban}", BIN), *ROWS[1:]], answer="yes")
    out = desk.run(("click", {"element": 1, "label": "Supprimer [masqué]", "intent": "delete", "about": iban}))[0]
    question = desk.questions[0]
    assert iban[:25] in question["text"] and question["reads"] == "Je clique sur « Supprimer [masqué]… » ?"
    assert out == {"ok": True, "clicked": "Supprimer [masqué]"} and desk.calls == [{"action": "click", "element": 1}], "the check after the yes knows the real name"
    plain = Desk(ROWS, answer="yes")
    plain.run(DELETE)
    assert "reads" not in plain.questions[0]


def test_a_covered_number_in_the_models_words_is_shown_when_only_one_can_be_meant():
    """It never saw the number. The person is asked about the one that goes; when that is not sure, the words stay and say it is hidden."""
    first, second = "FR76 3000 6000 0112 3456 7890 189", "DE89 3704 0044 0532 0130 00"
    rows = [(1, "Button", "Supprimer", (900, 60, 30, 30)), (2, "Text", f"Pro {first}", (10, 60, 400, 30)),
            (3, "Button", "Supprimer", (900, 100, 30, 30)), (4, "Text", f"Perso {second}", (10, 100, 400, 30))]

    def asked(controls, about, element=1, intent="delete", label="Supprimer"):
        desk = Desk(controls, answer="yes")
        assert desk.run(("click", {"element": element, "label": label, "intent": intent, "about": about}))[0]["ok"]
        return desk.questions[0]
    for element, number, other in ((1, first, second), (3, second, first)):
        question = asked(rows, "Compte [masqué]", element)
        text, reads = question["text"], question["reads"]
        assert number[:16] in text and "masqu" not in text and other[:9] not in text and "[masqué]" in reads and number[:9] not in reads
    away = [(1, "Button", "Supprimer", BIN), *rows[1::2]]   # on neither line: which one is not known
    assert asked(away, "Compte Perso de Paul, [masqué]")["text"] == "Je supprime « Compte Perso de Paul, (numéro masqué) » ?"
    assert asked(away, "[masqué]")["text"] == "Je clique sur « Supprimer » ?", "nothing but the mark: the button says more"
    # The holder's own account is in the sidebar, at the button's height; the one to delete is in the dialog, above.
    beside = [(1, "Button", "Supprimer", (800, 300, 90, 30)), (2, "ListItem", f"Compte courant {first}", (0, 300, 220, 30)),
              (3, "Text", "Paul Exemple", (500, 200, 200, 24)), (4, "Text", second, (500, 230, 250, 24))]
    text = asked(beside, "le bénéficiaire Paul Exemple [masqué]")["text"]
    assert "FR76" not in text and "Paul Exemple" in text
    named = [(1, "Button", f"Supprimer {first}", BIN), (2, "Button", f"Supprimer {second}", (900, 200, 30, 30))]
    assert first[:16] in asked(named, "le compte [masqué]", label="Supprimer [masqué]")["text"], "its own name holds it"
    # Hermes left controls out of its answer: another number may be among them.
    desk = Desk(rows, answer="yes", more=3)
    assert desk.run(("click", {"element": 1, "label": "Supprimer", "intent": "delete", "about": "Compte [masqué]"}))[0]["ok"]
    assert desk.questions[0]["text"] == "Je supprime « Compte (numéro masqué) » ?"
    # An amount and a name stay in a payment's question, whether the number is known or not.
    pays = [(1, "Button", "Payer", BIN), (2, "Text", "Total 250,00 €", (10, 60, 200, 30)), (3, "Text", f"Vers {first}", (10, 200, 400, 30))]
    for place in ((10, 200, 400, 30), (10, 10, 400, 30)):
        text = asked([*pays[:2], (3, "Text", f"Vers {first}", place)], "le virement de 250 € à Paul [masqué]", intent="pay", label="Payer")["text"]
        assert text.startswith("Je paie « le virement de 250 € à Paul (numéro mas"), text


def test_the_mark_is_never_typed():
    """It stands for a number the model was not given: put in a form and validated, it would be somebody's mistake."""
    form = [(1, "Edit", "IBAN du bénéficiaire", (10, 60, 400, 30)), (2, "Text", "Mon IBAN DE89 3704 0044 0532 0130 00", (10, 100, 400, 30))]
    for text in ("[masqué]", "Mon IBAN est [masqué], merci", "[ Masque ]"):
        desk = Desk(form, answer="yes")
        out = desk.run(("type_text", {"element": 1, "label": "IBAN du bénéficiaire", "text": text, "submit": True}))[0]
        assert out.get("refused") and "[masqué]" in out["error"] and not desk.calls and not desk.questions, text
    opened = []
    desk = Desk(form)
    desk.driver.browser = opened.append
    for address in ("https://exemple.fr/payer?iban=[masqué]", "https://exemple.fr/payer?iban=%5Bmasqu%C3%A9%5D"):
        assert desk.run(("open_url", {"url": address}))[0].get("refused") and not opened
    desk = Desk(form)
    assert desk.run(("type_text", {"element": 1, "label": "IBAN du bénéficiaire", "text": "Le prix (masqué) et les éléments masqués"}))[0]["ok"]
    # The same for Hermes's own tools, whose agent reads the mark in what Talaria gives back.
    assert Policy().check_computer_use({"action": "type", "text": "[masqué]"})[0] == "block" and Policy().check_browser("browser_exec", {"code": "fill('[masqué]')"})[0] == "block"


def test_what_is_said_of_a_step_that_failed_covers_a_number_cut_short_or_in_pieces():
    """The list covers it with the whole screen in sight; so does an answer that names one control."""
    boxes = [(n, "Edit", four, (60 + n * 80, 100, 60, 30)) for n, four in enumerate(("4242", "4242", "4242", "4242"), 1)]
    desk = Desk([*boxes, (9, "Button", "Valider", BIN)])
    assert desk.driver.look() and desk.driver._told("4242") == "[masqué]" and desk.driver._told("Valider") == "Valider"
