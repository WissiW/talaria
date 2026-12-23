"""Windows and Linux: nothing is sent or published, and no Hermes agent starts, without a real yes to what is shown."""
import json
import re
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from test_marks import ORDER, Room, agent, call
from test_yes import Desk

from talaria import brain, commands, live, schemas

BOX, BUTTON = (300, 400, 300, 30), (900, 450, 80, 40)
CHAT = [(1, "Edit", "Message Paul Martin", BOX), (2, "Button", "Envoyer", BUTTON), (3, "Text", "À demain ?", (300, 100, 200, 20))]
TEXT = ("type_text", {"element": 1, "label": "Message Paul Martin", "text": "ok pour demain"})
SEND = ("click", {"element": 2, "label": "Envoyer", "intent": "send", "to": "Paul Martin"})
AT_ONCE = ("type_text", {**TEXT[1], "submit": True, "intent": "send", "to": "Paul Martin"})
RETURN = ("press_keys", {"keys": "return"})
CARD = "J'envoie à Paul Martin : « ok pour demain » ?"


@pytest.fixture(autouse=True)
def french(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")


def chat(controls=CHAT, app="Slack", title="Paul Martin (DM) - Slack", **kw):
    return Desk(controls, app=app, title=title, **kw)


def left(desk):
    """What made the message leave: the click on its button, or Return."""
    return [c for c in desk.calls if c.get("element") == 2 or c.get("keys", "").endswith("return")]


def test_a_message_waits_for_a_yes_and_leaves_at_once_after_it():
    desk = chat(answer="yes")
    assert all(r["ok"] for r in desk.run(TEXT, SEND)) and len(left(desk)) == 1
    [question] = desk.questions
    assert question == {"type": "countdown", "ask": question["ask"], "seconds": 60, "kind": "send", "text": CARD, "about": "Envoyer J'envoie"}
    assert not desk.counts and desk.now - desk.asked_was < 2 + 1, "no three seconds on top of the yes"


@pytest.mark.parametrize("steps", [(TEXT, SEND), (AT_ONCE,), (TEXT, RETURN)])
def test_silence_sends_nothing_leaves_the_text_and_says_so(steps):
    desk = chat()
    out = desk.run(*steps)
    assert not left(desk) and [c["text"] for c in desk.calls if c["action"] == "type"] == ["ok pour demain"], "typed, and still there"
    assert out[-1]["ended"] == brain.SPOKEN["unsent"]["fr"] and "ton texte" in out[-1]["ended"]
    assert len(desk.questions) == 1 and not desk.counts


@pytest.mark.parametrize("steps", [(TEXT, SEND), (AT_ONCE,)])
def test_a_no_sends_nothing_and_leaves_the_text(steps):
    desk = chat(answer="stop")
    assert desk.run(*steps)[-1]["cancelled"] and not left(desk) and desk.calls[-1] == {"action": "type", "text": "ok pour demain"}


def test_a_yes_said_before_the_question_is_no_yes():
    desk = chat()
    desk.driver.yes(1)
    assert "ended" in desk.run(TEXT, SEND)[-1] and not left(desk)


@pytest.mark.parametrize("app, title, steps", [
    ("Slack", "Paul Martin (DM) - Slack", (TEXT, ("click", {"element": 2, "label": "Envoyer"}))),       # the button says it
    ("Slack", "Paul Martin (DM) - Slack", (("type_text", {**TEXT[1], "submit": True}),)),                # the place does
    ("Slack", "Paul Martin (DM) - Slack", (TEXT, ("press_keys", {"keys": "ctrl+return"}))),
    ("Thunderbird", "Rédaction : Devis - Thunderbird", (TEXT, ("press_keys", {"keys": "ctrl+return"}))),
    ("olk.exe", "Devis - Message", (TEXT, ("press_keys", {"keys": "alt+s"}))),
    ("chrome.exe", "Feed | LinkedIn - Google Chrome", (TEXT, ("press_keys", {"keys": "ctrl+return"}))),
    ("chrome.exe", "Contact - Google Chrome", (TEXT, ("press_keys", {"keys": "return", "intent": "send"}))),   # only the model says it
])
def test_every_way_to_send_waits_for_the_yes(app, title, steps):
    desk = chat(app=app, title=title)
    assert "ended" in desk.run(*steps)[-1] and len(desk.questions) == 1 and not desk.counts
    assert all(c["action"] in ("click", "type") and c.get("element") != 2 for c in desk.calls)


@pytest.mark.parametrize("label", ["Publier", "Publish", "Post", "Publicar", "Veröffentlichen", "Submit", "Soumettre", "Anyone with the link"])
@pytest.mark.parametrize("answer", ["yes", None])
def test_a_publication_or_a_form_waits_for_the_yes_too(label, answer):
    desk = chat([CHAT[0], (2, "Button", label, BUTTON)], app="chrome.exe", title="Fil - Google Chrome", answer=answer)
    desk.run(("click", {"element": 2, "label": label}))
    assert len(desk.questions) == 1 and not desk.counts and len(left(desk)) == (answer == "yes")
    assert desk.questions[0]["kind"] == "send" and label in desk.questions[0]["text"]


def test_a_publication_shows_its_text():
    desk = chat([(1, "Edit", "Quoi de neuf ?", BOX), (2, "Button", "Publier", BUTTON)], app="chrome.exe", title="Fil - Google Chrome", answer="yes")
    desk.run(("type_text", {"element": 1, "text": "Ouverture samedi"}), ("click", {"element": 2, "label": "Publier", "intent": "publish"}))
    assert [q["text"] for q in desk.questions] == ["Je publie dans « Fil » : « Ouverture samedi » ?"]
    desk = chat([(1, "Edit", "Quoi de neuf ?", BOX), (2, "Button", "OK", BUTTON)], app="chrome.exe", title="Fil - Google Chrome", answer="yes")
    desk.run(("type_text", {"element": 1, "text": "Ouverture samedi"}), ("click", {"element": 2, "label": "OK", "intent": "publish"}))
    assert [(q["text"], q["control"]) for q in desk.questions] == [("Je publie dans « Fil » : « Ouverture samedi » ?", "OK")], "the button that does it is named"


def test_one_yes_is_for_one_message():
    desk = chat(answer="yes")
    second = ("type_text", {**AT_ONCE[1], "text": "bonne soirée"})
    desk.run(AT_ONCE, second)
    assert [q["text"] for q in desk.questions] == [CARD, CARD.replace("ok pour demain", "bonne soirée")] and len(left(desk)) == 2
    asked = []
    desk = chat(answer=lambda d: asked or asked.append(1) or d.driver.yes(d.questions[-1]["ask"]))   # yes to the first only
    assert "ended" in desk.run(AT_ONCE, second)[-1] and len(left(desk)) == 1


def test_a_person_added_or_a_site_shown_does_not_cover_the_send_of_the_same_step():
    desk = chat([(1, "Edit", "À", BOX), (2, "Button", "Envoyer", BUTTON)], app="Thunderbird", title="Rédaction - Thunderbird")
    step = ("type_text", {"element": 1, "label": "À", "text": "claire@exemple.com", "submit": True, "intent": "send", "_mark": {"to": "claire@exemple.com"}})
    assert "ended" in desk.run(step)[-1] and len(desk.counts) == 1 and len(desk.questions) == 1 and not left(desk)


@pytest.mark.parametrize("change", [
    lambda d: setattr(d, "title", "Marie Durand (DM) - Slack"),
    lambda d: setattr(d, "app", "Discord"),
    lambda d: setattr(d, "controls", [(1, "Edit", "Message Marie Durand", BOX), *CHAT[1:]]),
    lambda d: setattr(d, "controls", CHAT[:1]),
    lambda d: setattr(d, "controls", [CHAT[0], (2, "Button", "Supprimer", BUTTON), CHAT[2]]),
])
def test_a_yes_is_for_that_person_in_that_conversation(change):
    desk = chat(answer="yes", change=change)
    assert desk.run(TEXT, SEND)[-1].get("ended") == brain.SPOKEN["moved"]["fr"] and not left(desk)


@pytest.mark.parametrize("change", [lambda d: setattr(d, "title", "Marie Durand (DM) - Slack"), lambda d: setattr(d, "app", "Discord")])
def test_so_is_a_yes_to_the_return_key(change):
    desk = chat(answer="yes", change=change)
    assert "ended" in desk.run(TEXT, ("press_keys", {**RETURN[1], "intent": "send", "to": "Paul Martin"}))[-1] and not left(desk)


def test_a_conversation_only_told_by_its_header_is_another_one_too():
    """WhatsApp's window is called WhatsApp, and its box Message, whoever it is."""
    def talk(who):
        return [(1, "Edit", "Message", BOX), (2, "Button", "Envoyer", BUTTON), (3, "ListItem", "Paul Martin, hier", (10, 100, 200, 40)), (4, "Text", who, (300, 10, 300, 30))]
    for person in ("Paul Martin", ""):
        desk = chat(talk("Paul Martin"), app="WhatsApp.exe", title="WhatsApp", answer="yes", change=lambda d: setattr(d, "controls", talk("Marie Durand")))
        assert "ended" in desk.run(TEXT, ("click", {**SEND[1], "to": person}))[-1] and not left(desk), person


def test_what_they_write_meanwhile_does_not_undo_the_yes():
    news = [(5, "Text", "Tu es là ?", (300, 130, 200, 20)), (6, "Text", "Paul est en train d'écrire", (300, 370, 200, 20))]
    desk = chat(answer="yes", change=lambda d: setattr(d, "controls", [*CHAT, *news]) or setattr(d, "title", "(1) " + d.title))
    assert desk.run(TEXT, SEND)[-1]["ok"] and len(left(desk)) == 1


# ── What is typed for a send, and sent later ─────────────────────────────────

FORM = [(1, "Edit", "Votre réponse", BOX), (2, "Button", "", BUTTON)]


def test_text_declared_a_send_is_typed_at_once_and_asked_when_it_leaves():
    typed = ("type_text", {"element": 1, "text": "ok pour demain", "intent": "send"})
    for go in (RETURN, ("click", {"element": 2, "label": "Flèche"}), ("click", {"label": "Flèche", "x": 940, "y": 940}), ("click", {"label": "Flèche", "x": 700, "y": 200})):
        desk = chat(FORM, app="chrome.exe", title="Discussion - Google Chrome")
        out = desk.run(typed, go)
        assert out[0]["ok"] and "ended" in out[1] and len(desk.questions) == 1 and not desk.counts, go
        assert desk.calls[-1] == {"action": "type", "text": "ok pour demain"}
        desk = chat(FORM, app="chrome.exe", title="Discussion - Google Chrome", answer="yes")
        assert all(r["ok"] for r in desk.run(typed, go, RETURN)) and len(desk.questions) == 1, "once it has left, Return is a key like another"


def test_a_button_with_no_name_in_a_chat_where_a_text_waits_is_the_one_that_sends():
    icons = [CHAT[0], (2, "Button", "", BUTTON)]
    desk = chat(icons)
    assert "ended" in desk.run(TEXT, ("click", {"element": 2, "label": "Emoji"}))[-1] and not left(desk)
    desk = chat(icons)
    assert desk.run(("click", {"element": 2, "label": "Emoji"}))[0]["ok"] and not desk.questions + desk.counts, "nothing waits to be sent"


def test_a_field_that_is_named_after_sending_is_only_a_field():
    desk = chat([(1, "Edit", "Envoyer un message", BOX), CHAT[1]])
    out = desk.run(("click", {"element": 1, "label": "Envoyer un message"}), ("type_text", {"element": 1, "label": "Envoyer un message", "text": "ok"}))
    assert all(r["ok"] for r in out) and not desk.questions + desk.counts, "nothing left"


def test_the_lines_of_a_message_are_never_typed_as_so_many_returns():
    desk = chat(FORM, app="Messagerie", title="Discussion")
    desk.driver._paste = lambda text: None   # the clipboard does not take it
    desk.run(("type_text", {"element": 1, "text": "Bonjour,\nà demain", "submit": True, "intent": "send"}))
    assert desk.calls[-1] == {"action": "type", "text": "Bonjour, à demain"} and len(desk.questions) == 1


# ── What is not sent keeps its three seconds ─────────────────────────────────

@pytest.mark.parametrize("app, title, controls, step", [
    ("Writer", "Lettre", [(1, "Button", "Ne pas enregistrer", BUTTON)], ("click", {"element": 1, "label": "Ne pas enregistrer"})),
    ("chrome.exe", "Conditions - Google Chrome", [(1, "Button", "J'accepte les termes", BUTTON)], ("click", {"element": 1, "label": "J'accepte les termes"})),
    ("chrome.exe", "Profil - Google Chrome", [(1, "Button", "Valider", BUTTON)], ("click", {"element": 1, "label": "Valider"})),
    ("WINWORD.EXE", "Rapport.docx - Word", [(1, "Edit", "Page 1", BOX)], ("press_keys", {"keys": "ctrl+return"})),
    ("Notes", "Notes", [(1, "Edit", "Page 1", BOX)], ("click", {"label": "Un point", "x": 10, "y": 10})),
])
def test_the_rest_keeps_its_three_seconds(app, title, controls, step):
    desk = chat(controls, app=app, title=title)
    assert desk.run(step)[0]["ok"] and [m["seconds"] for m in desk.counts] == [3] and not desk.questions


def test_with_the_approvals_off_nothing_is_asked():
    desk = chat(approvals="off")
    assert all(r["ok"] for r in desk.run(TEXT, SEND)) and not desk.questions + desk.counts


@pytest.mark.parametrize("lang, asked, silence", [
    ("en", "Shall I send this to Paul Martin: “ok pour demain”?", "your text is still there"),
    ("es", "¿Envío esto a Paul Martin: «ok pour demain»?", "tu texto sigue ahí"),
    ("de", "Soll ich das an Paul Martin senden: „ok pour demain“?", "dein Text ist noch da")])
def test_the_question_and_what_silence_means_in_the_other_languages(monkeypatch, lang, asked, silence):
    monkeypatch.setenv("TALARIA_LANG", lang)
    desk = chat()
    assert silence in desk.run(TEXT, SEND)[-1]["ended"] and [q["text"] for q in desk.questions] == [asked]


# ── The Hermes agent ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("said", ["Demande à mon agent de ranger mes factures", "Agent, range mes factures", "Occupe-toi de mes factures"])
def test_the_agent_never_starts_without_a_yes_even_when_they_asked_for_it(said):
    room = Room().ask((said, [agent(ORDER), "C'est parti."]))
    assert room.questions == [f"Je confie ça à ton agent ? — {ORDER}"] and not room.waits and not room.agent
    room = Room(answer="yes").ask((said, [agent(ORDER), "C'est parti."]))
    assert len(room.agent) == 1 and len(room.questions) == 1 and room.says == ["C'est parti."]


def test_an_order_typed_in_the_agent_s_own_window_waits_for_the_yes_too():
    room = Room("Hermes", "Hermes", [("Edit", "Message"), ("Button", "Envoyer")])
    room.ask(("Dis à mon agent de ranger mes factures", [call("type_text", text=ORDER, submit=True)]))
    assert room.questions == [f"Je confie ça à ton agent ? — {ORDER}"] and not room.waits and ("key", "return") not in room.done


@pytest.mark.parametrize("mode, started", [("manual", 0), ("off", 1)])
def test_an_app_too_old_to_ask_starts_no_agent(monkeypatch, mode, started):
    """One from before the marks shows no order: it is told to be updated."""
    given, told, replies = [], [], [agent(ORDER), "Voilà."]

    def complete(messages, tools, *_):
        told.append(json.dumps(messages, ensure_ascii=False))
        reply = replies.pop(0)
        return NS(content=reply, tool_calls=None) if isinstance(reply, str) else NS(content=None, tool_calls=[reply])
    monkeypatch.setattr(commands, "approvals_mode", lambda: mode)
    talks = brain.Brain(complete, hermes_tools=[brain.ASK_AGENT], run_tool=lambda name, args: given.append(args["task"]) or {"ok": True, "started": True})
    talks.run({"id": "t", "text": "Dis à mon agent de ranger mes factures"}, lambda m: None, lambda task_id: None)
    assert len(given) == started and ("update Talaria Live" in told[-1]) is not bool(started)


def test_the_driver_asks_at_once_whoever_reads_it_aloud():
    desk = chat()
    before = desk.now
    desk.run(SEND)
    assert desk.asked_first - before < 0.5


# ── What the models and the user read about it ───────────────────────────────

def test_nothing_promises_a_few_seconds_before_a_send_any_more():
    package = Path(brain.__file__).parent
    card = " ".join((package / "plugin.yaml").read_text(encoding="utf-8").split())
    for text in (live.__doc__, live.SYSTEM_INSTRUCTION, live.BRAIN_INSTRUCTION, schemas.TALARIA_DO["description"].replace("clicks and types in a few seconds", ""), card, brain.ASK_AGENT["function"]["description"]):
        assert not re.search(r"(?i)few\s+seconds|three seconds|so the user can cancel|countdown", text) and re.search(r"\byes\b", text), text[:80]
    assert "never ask for it yourself" in live.SYSTEM_INSTRUCTION and "never ask for it yourself" in live.BRAIN_INSTRUCTION, "one question, the capsule's"
    for text in (card, schemas.TALARIA_DO["description"]):   # what turns it off is said where it is promised
        assert re.search(r"(?i)approvals (are |set to )?off", text), text[:80]
