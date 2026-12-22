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
        self.answer, self.after, self.change = answer, after, change
        self.calls, self.shown, self.now, self.asked_at = [], [], 0.0, None
        self.gone = False
        kw.setdefault("platform", "linux")
        self.driver = Driver(self.hands, Policy(), show=self.show, browser=lambda url: None, sleep=self.sleep, clock=lambda: self.now,
                             snap=lambda: {"image": "AAAA", "width": 1000, "height": 500, "scale": 1}, **kw)
        self.driver.look()

    def hands(self, args):
        if args["action"] != "capture":
            self.calls.append(args)
            return json.dumps({"ok": True})
        return json.dumps({"width": 1000, "height": 500, "app": self.app, "window_title": self.title, "elements": [
            {"index": i, "role": role, "label": label, "bounds": box and list(box)} for i, role, label, box in self.controls]})

    def show(self, message):
        self.shown.append(message)
        if message.get("ask"):
            self.asked_at = self.now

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
    assert question == {"type": "countdown", "ask": question["ask"], "seconds": 60, "text": "Je supprime « Rapport.pdf » ?", "control": "Supprimer"}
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


def test_with_the_approvals_off_nothing_is_asked():
    desk = Desk(ROWS, approvals="off")
    assert desk.run(DELETE)[0]["ok"] and not desk.questions + desk.counts


def test_a_send_keeps_its_three_seconds():
    desk = Desk([(1, "Button", "Envoyer", BIN)], app="Mail")
    assert desk.run(("click", {"element": 1, "label": "Envoyer", "intent": "send"}))[0]["ok"]
    assert [m["seconds"] for m in desk.counts] == [3] and not desk.questions and "ask" not in desk.counts[0]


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
    assert not desk.calls and out["ok"] is False and out["ended"].startswith("L'écran a changé")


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
    ([(1, "Button", "Payer", BIN)], ("click", {"element": 1, "label": "Payer"}), "Je lance le paiement ?", "Payer"),
    (ROWS, ("press_keys", {"keys": "cmd+delete", "about": "Rapport.pdf"}), "Je supprime « Rapport.pdf » ?", "ctrl+delete"),
    (ROWS, ("press_keys", {"keys": "cmd+delete"}), "J'appuie sur ctrl+delete pour supprimer ?", None),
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


def test_a_yes_is_asked_even_after_the_three_seconds_of_the_same_step():
    # Declared a send, in a window whose text asks before deleting: Return there deletes.
    desk = Desk([(1, "Edit", "Nom", BIN), (2, "Text", "Voulez-vous vraiment supprimer ce dépôt ?", (10, 200, 300, 30))], answer="yes")
    desk.run(("type_text", {"element": 1, "label": "Nom", "text": "atelier", "submit": True, "intent": "send"}))
    assert len(desk.counts) == 1 and [q["text"] for q in desk.questions] == ["J'appuie sur return pour supprimer ?"]


def test_a_right_click_on_a_deletion_only_opens_its_menu():
    desk = Desk(ROWS)
    assert desk.run(("click", {"element": 1, "label": "Supprimer", "button": "right"}))[0]["ok"] and not desk.questions


def test_a_click_inside_a_pane_named_after_the_bin_is_not_a_deletion():
    desk = Desk([(1, "Pane", "Corbeille", (0, 0, 1000, 500)), (2, "ListItem", "Rapport.pdf", (10, 60, 400, 30))])
    assert desk.run(("click", {"x": 100, "y": 150, "label": "Rapport.pdf"}))[0]["ok"] and not desk.questions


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
    assert len(asked) == 1 and [m["text"] for m in sent if m["type"] == "done"] == ["Je n'ai rien fait."]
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
TEXTS = ("ask_delete", "ask_pay", "ask_pay_any", "ask_click", "ask_keys", "no_yes", "moved")


@pytest.mark.parametrize("key", TEXTS)
def test_the_questions_exist_in_the_four_languages(key):
    row = brain.SPOKEN[key]
    assert set(row) == set(LANGS) and len({tuple(re.findall(r"\{\w+\}", text)) for text in row.values()}) == 1
    assert len(set(row.values())) == 4 and all(text.rstrip().endswith("?") for text in row.values())


def test_the_model_can_name_what_it_deletes_or_pays():
    from talaria import live
    tools = {d["name"]: d["parameters"] for d in live.function_declarations() if "parameters" in d}
    for name in ("click", "type_text", "press_keys"):
        assert "about" in tools[name]["properties"] and "about" not in tools[name]["required"]
    assert "`about`" in live.SYSTEM_INSTRUCTION
    step = {"tool": "press_keys", "intent": "delete", "about": "Rapport.pdf", "args": {"keys": "cmd+delete"}}
    assert brain._step(step, {"press_keys"})[1] == {"keys": "cmd+delete", "intent": "delete", "about": "Rapport.pdf"}
