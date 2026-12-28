"""Windows and Linux: nothing is sent or published, and no Hermes agent starts, without a real yes to what is shown."""
import json
import re
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from test_marks import ORDER, Room, act, agent, call, handed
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
    assert question == {"type": "countdown", "ask": question["ask"], "seconds": 60, "kind": "send", "text": CARD, "about": "Envoyer J'envoie", "to": "Paul Martin"}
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
    assert desk.calls[-3:] == [{"action": "type", "text": "Bonjour,"}, {"action": "key", "keys": "shift+return"}, {"action": "type", "text": "à demain"}] and len(desk.questions) == 1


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


def test_with_the_approvals_off_a_send_and_a_publication_still_wait_for_the_yes():
    """Hermes's setting takes the three seconds away, never the yes."""
    for steps in ((TEXT, SEND), (AT_ONCE,), (TEXT, RETURN), (TEXT, ("click", {"element": 2, "label": "Envoyer"}))):
        desk = chat(approvals="off")
        assert "ended" in desk.run(*steps)[-1] and [q["text"] for q in desk.questions][0].endswith("« ok pour demain » ?") and not left(desk), steps
    desk = chat([(1, "Edit", "Quoi de neuf ?", BOX), (2, "Button", "Publier", BUTTON)], app="chrome.exe", title="Fil - Google Chrome", approvals="off")
    assert "ended" in desk.run(("click", {"element": 2, "label": "Publier"}))[-1] and not left(desk)
    desk = chat([(1, "Button", "Valider", BUTTON)], app="chrome.exe", title="Profil - Google Chrome", approvals="off")
    assert desk.run(("click", {"element": 1, "label": "Valider"}))[0]["ok"] and not desk.questions + desk.counts, "the three seconds are gone"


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
    assert room.questions == [handed(said, ORDER)] and not room.waits and not room.agent
    room = Room(answer="yes").ask((said, [agent(ORDER), "C'est parti."]))
    assert len(room.agent) == 1 and len(room.questions) == 1 and room.says == ["C'est parti."]


def test_an_order_typed_in_the_agent_s_own_window_waits_for_the_yes_too():
    room = Room("Hermes", "Hermes", [("Edit", "Message"), ("Button", "Envoyer")])
    room.ask(("Dis à mon agent de ranger mes factures", [call("type_text", text=ORDER, submit=True)]))
    assert room.questions == [f"Je confie ça à ton agent ? — {ORDER}"] and not room.waits and ("key", "return") not in room.done


@pytest.mark.parametrize("mode, started", [("manual", 0), ("off", 0)])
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


def test_an_app_that_would_take_oui_mardi_for_a_yes_is_shown_no_message():
    """One from before 0.17.1 lets a yes repeat any word of the question."""
    for sends, last, asked in ((True, 0, CARD), (False, 0, "Je clique sur « Envoyer » ?"), (False, 1, "J'appuie sur return pour envoyer ?")):
        room = Room("Slack", "Paul Martin (DM) - Slack", [("Edit", "Message Paul Martin"), ("Button", "Envoyer")])
        go = call("type_text", element=1, text="mardi", submit=True) if last else call("click", element=2, label="Envoyer", intent="send", to="Paul Martin")
        room.ask(("Écris à Paul Martin que c'est ok pour demain", [call("type_text", element=1, text="ok pour demain"), go]), task={"sends": sends})
        assert room.questions == [asked]


def test_the_app_is_told_which_name_may_be_a_text():
    """A field with no name is called by what it holds: the companion's trace keeps the length of it."""
    room = Room("Notes", "Notes", [("Edit", "Je suis malade demain"), ("Button", "Nouvelle note"), ("Text", "Rendez-vous chez le médecin")])
    room.ask(("Note", [act(("click", {"element": 1, "label": "Je suis malade demain"}), ("click", {"element": 3, "label": "Rendez-vous chez le médecin"}), ("click", {"element": 2, "label": "Nouvelle note"}))]))
    calls = [m["call"]["args"] for m in room.sent if m["type"] == "action"]
    assert [(args["label"], args.get("_text")) for args in calls] == [("Je suis malade demain", True), ("Rendez-vous chez le médecin", True), ("Nouvelle note", None)]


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
    page = (package / "desktop/plugin.js").read_text(encoding="utf-8")
    for text in (card, schemas.TALARIA_DO["description"], *re.findall(r'offText: "(.*)"', page)):
        assert not re.search(r"(?i)none of this is asked|nothing is asked|ne te demande (?:plus )?rien|asks? (?:you )?(?:for )?nothing|no (?:te )?pide nada|fragt (?:dich )?(?:nach )?nichts", text), text[:200]


def test_the_agent_starts_no_more_with_the_approvals_off(monkeypatch):
    room = Room()
    monkeypatch.setattr(commands, "approvals_mode", lambda: "off")
    room.ask(("Demande à mon agent de ranger mes factures", [agent(ORDER), "C'est parti."]))
    assert room.questions == [handed("Demande à mon agent de ranger mes factures", ORDER)] and not room.agent


def test_their_agent_is_not_told_to_ask_before_talaria_does():
    """The hands ask by themselves: one question, not two."""
    package = Path(brain.__file__).parent
    from talaria import context
    for text in (Path(context.__file__).read_text(encoding="utf-8"), (package / "skills/live-control/SKILL.md").read_text(encoding="utf-8")):
        for line in re.split(r"(?<=[.:])\s+", text):
            assert not re.search(r"(?i)\b(?:say|ask|confirm)\b.*(?:before|first).*\b(?:send|publish)", line) or "browser" in line, line


def test_an_ordinary_form_is_not_to_be_declared_a_send():
    for text in (live.SYSTEM_INSTRUCTION, live.BRAIN_INSTRUCTION, json.dumps(live.__dict__.get("_INTENT", ""))):
        assert not re.search(r"(?i)submits? a form|\ba form\b(?! that reaches)", text), text[:80]


# ── Whole, and nothing else ──────────────────────────────────────────────────

def page(*buttons, field="Quoi de neuf ?", title="Fil - Google Chrome", **kw):
    return chat([(1, "Edit", field, BOX), *((2 + i, role, label, (900, 450 - 60 * i, 80, 40)) for i, (role, label) in enumerate(buttons))],
                app="chrome.exe", title=title, **kw)


def typed(text, **args):
    return ("type_text", {"element": 1, "text": text, **args})


def click(element, label="", **args):
    return ("click", {"element": element, "label": label, **args})


def test_a_message_typed_in_two_times_is_shown_whole():
    desk = chat()
    desk.run(typed("Je ne viens plus demain."), typed(" Merci !"), SEND)
    assert [q["text"] for q in desk.questions] == ["J'envoie à Paul Martin : « Je ne viens plus demain. Merci ! » ?"]
    desk = chat(answer="yes")
    desk.run(typed("un"), SEND, typed("deux"), SEND)
    assert [q["text"] for q in desk.questions][1] == "J'envoie à Paul Martin : « deux » ?", "the first one has left"


def test_after_a_no_the_new_text_does_not_go_behind_the_old_one():
    """« Non, mardi »: the box still holds the first text. The model is told; then what it types takes its place, whole."""
    desk = chat(answer="stop")
    desk.run(AT_ONCE)
    desk.gone, desk.answer = False, "yes"
    desk.driver.person(0, errand=False)
    again = ("type_text", {**AT_ONCE[1], "text": "ok pour mardi"})
    before = len(desk.calls)
    out = desk.run(again)[0]
    assert not out["ok"] and "ok pour demain" in out["error"] and len(desk.calls) == before, "nothing typed yet"
    assert desk.run(again)[0]["ok"]
    assert [q["text"] for q in desk.questions][1:] == [CARD.replace("demain", "mardi")]
    since = desk.calls[before:]
    assert [c.get("keys") for c in since if c["action"] == "key"] == ["ctrl+a", "return"] and [c["text"] for c in since if c["action"] == "type"] == ["ok pour mardi"]


def test_what_was_typed_is_still_known_at_the_next_request_when_nobody_touched_the_computer():
    desk = chat()
    desk.run(TEXT)
    desk.now += 30
    desk.driver.person(30, errand=False)
    desk.run(SEND)
    assert [q["text"] for q in desk.questions] == [CARD]
    desk = chat()
    desk.run(TEXT)
    desk.now += 30
    desk.driver.person(2, errand=False)   # they may have changed it
    desk.run(SEND)
    assert [q["text"] for q in desk.questions] == ["J'envoie à Paul Martin ?"]


MAIL = [(1, "Edit", "À", BOX), (2, "Button", "Envoyer", BUTTON), (3, "Edit", "Corps du message", (300, 300, 300, 80)), (4, "Edit", "Cc", (300, 430, 300, 30))]


@pytest.mark.parametrize("last", [("type_text", {"element": 1, "text": "paul@exemple.com"}), ("type_text", {"element": 4, "text": "claire@exemple.com"})])
def test_who_gets_it_is_never_shown_as_the_message(last):
    desk = chat(MAIL, app="Thunderbird", title="Rédaction : Devis - Thunderbird")
    desk.run(("type_text", {"element": 3, "text": "Voici le devis."}), last, ("click", {"element": 2, "label": "Envoyer"}))
    assert "« Voici le devis. »" in desk.questions[-1]["text"] and "@" not in desk.questions[-1]["text"]


def test_typing_into_a_button_that_sends_is_refused():
    """The click would send the old draft, on the question for the new text."""
    desk = chat(answer="yes")
    out = desk.run(TEXT, ("type_text", {"element": 2, "label": "Envoyer", "text": "nouveau", "submit": True}))
    assert not out[1]["ok"] and "button" in out[1]["error"] and not left(desk) and not desk.questions


# ── The buttons that send without saying « Envoyer » ─────────────────────────

ANSWERS = ["Répondre", "Répondre à tous", "Reply", "Reply all", "Responder", "Antworten", "Poster", "Tweeter", "Tweet", "Commenter", "Comment", "Comentar", "Kommentieren", "Partager",
           "Share now", "Compartir", "Teilen", "Repost", "Republier", "Forward", "Transférer", "Mettre en ligne", "Update comment", "Close with comment", "Create issue",
           "Ajouter un commentaire", "Kommentar hinzufügen", "Programmer", "Schedule", "OK", "→", "Bouton", "Flèche vers le haut"]


@pytest.mark.parametrize("label", ANSWERS)
def test_a_button_that_answers_sends_the_text_that_waits_and_opens_when_there_is_none(label):
    desk = page(("Button", label), field="Ajouter un commentaire")
    assert "ended" in desk.run(typed("Bravo"), click(2, label))[-1] and not left(desk)
    assert desk.questions[0]["kind"] == "send" and "« Bravo »" in desk.questions[0]["text"] and desk.questions[0]["control"] == label
    desk = page(("Button", label), field="Ajouter un commentaire")
    assert desk.run(click(2, label))[0]["ok"] and not desk.questions, "nothing waits: it opens"


@pytest.mark.parametrize("label", ["Répondre", "Reply", "Antworten", "Responder"])
def test_so_does_the_answer_button_of_a_mail_or_a_chat(label):
    desk = chat([CHAT[0], (2, "Button", label, BUTTON)])
    assert "ended" in desk.run(TEXT, click(2, label))[-1] and not left(desk)


@pytest.mark.parametrize("label", ["Annuler", "Gras", "Ajouter une photo", "Fermer", "Emoji", "Joindre un fichier", "Voir plus"])
def test_what_stands_beside_a_text_and_sends_nothing_is_not_asked(label):
    desk = page(("Button", label))
    assert desk.run(typed("Bravo"), click(2, label))[-1]["ok"] and not desk.questions


@pytest.mark.parametrize("field, label", [("Nom", "Enregistrer"), ("Nom", "OK"), ("Adresse e-mail", "Se connecter"), ("Rechercher", "OK")])
def test_a_form_that_is_no_message_asks_nothing(field, label):
    desk = page(("Button", label), field=field, title="Profil - Google Chrome")
    assert desk.run(typed("Dupont"), click(2, label))[-1]["ok"] and not desk.questions


@pytest.mark.parametrize("label", ["Ne pas envoyer", "Don't send", "Nicht senden", "No enviar", "Quitter sans envoyer", "Annuler l'envoi", "Senden abbrechen", "Undo send"])
def test_a_button_that_says_no_to_a_send_sends_nothing(label):
    desk = page(("Button", "Envoyer"), ("Button", label), field="Ajouter un titre", title="Google Agenda - Google Chrome")
    assert desk.run(click(3, label))[0]["ok"] and not desk.questions and [m["text"] for m in desk.counts] in ([label], [])


@pytest.mark.parametrize("label", ["Commencer un post", "Start a post", "New Post", "Réagir J'aime au post de Paul Martin", "Enregistrer le post", "Copier le lien vers le post", "Suivre mon envoi",
                                   "Mode d'envoi", "Autres options d'envoi", "Envoyer/Recevoir tous les dossiers", "Send/Receive All Folders", "Envoyer vers", "Envoyer un message",
                                   "Envoyer un fichier", "Send feedback", "Submit search", "Posten hinzufügen"])
def test_what_only_speaks_of_a_send_or_opens_it_asks_nothing(label):
    desk = page(("Button", label), field="Rechercher")
    assert desk.run(click(2, label))[0]["ok"] and not desk.questions


@pytest.mark.parametrize("label", ["Post", "Post now", "Post reply", "Publish post", "Publier le post", "Jetzt posten", "Kommentar posten", "Valider l'envoi", "Envoi", "Envoyer le message", "Send message",
                                   "Oui, envoyer", "Ne plus demander et envoyer", "Save and post"])
def test_and_what_does_send_still_asks(label):
    desk = page(("Button", label), field="Rechercher")
    assert "ended" in desk.run(click(2, label))[-1] and not left(desk)


@pytest.mark.parametrize("label", ["Anyone with the link", "Tous les utilisateurs disposant du lien"])
def test_a_link_opened_to_everyone_is_asked_by_its_own_name(label):
    desk = chat([(2, "MenuItem", label, BUTTON)], app="chrome.exe", title="Budget 2026 - Google Sheets - Google Chrome")
    desk.run(click(2, label))
    assert [label[:20] in q["text"] for q in desk.questions] == [True]


def test_a_form_said_to_be_a_send_does_not_show_a_phone_number_as_a_message():
    desk = chat([(1, "Edit", "Nom", BOX), (2, "Button", "Enregistrer", BUTTON), (3, "Edit", "Téléphone", (300, 440, 300, 30))], app="chrome.exe", title="Profil - Google Chrome")
    desk.run(typed("Dupont"), ("type_text", {"element": 3, "text": "0199000405"}), click(2, "Enregistrer", intent="send"))
    assert [q["text"] for q in desk.questions] == ["Je clique sur « Enregistrer » ?"]


# ── Where nobody can read what a line does ───────────────────────────────────

@pytest.mark.parametrize("app, title", [("mstsc.exe", "PC-bureau - Connexion Bureau à distance"), ("AnyDesk", "AnyDesk"), ("Code.exe", "main.py - Visual Studio Code"), ("Cursor", "Cursor"), ("", "")])
def test_a_declared_send_waits_for_the_yes_there_too(app, title):
    for steps in ((AT_ONCE,), (typed("ok pour demain"), ("press_keys", {"keys": "return", "intent": "send"}))):
        desk = chat([(1, "Edit", "", BOX)], app=app, title=title)
        assert "ended" in desk.run(*steps)[-1] and len(desk.questions) == 1 and desk.questions[0]["kind"] == "send" and not left(desk), (app, steps)


def test_on_another_computer_s_screen_return_after_a_text_may_send_it():
    for steps in ((typed("ok pour demain", submit=True),), (typed("ok pour demain"), RETURN)):
        desk = chat([(1, "Edit", "", BOX)], app="mstsc.exe", title="PC-bureau")
        assert "ended" in desk.run(*steps)[-1] and not left(desk)


@pytest.mark.parametrize("app, title, field", [
    ("chrome.exe", "Messages / X - Google Chrome", "Démarrer un nouveau message"), ("chrome.exe", "Element | Paul Martin - Google Chrome", ""), ("Element", "Element", ""),
    ("Skype", "Skype", ""), ("Viber", "Viber", ""), ("Mattermost", "Mattermost", ""), ("Beeper", "Beeper", ""), ("Zoom", "Zoom", ""), ("WeChat", "WeChat", ""), ("LINE", "LINE", ""),
    ("Zulip", "Zulip", ""), ("Rocket.Chat", "Rocket.Chat", ""), ("Webex", "Webex", ""), ("Texts", "Texts", ""), ("KakaoTalk", "KakaoTalk", ""), ("Threema", "Threema", ""), ("Wire", "Wire", ""),
    ("Ferdium", "Ferdium", ""), ("Franz", "Franz", ""), ("Rambox", "Rambox", ""), ("PhoneExperienceHost.exe", "Lien avec le téléphone", ""),
    ("chrome.exe", "Chat - Google Chat - Google Chrome", ""), ("chrome.exe", "Messagerie | LinkedIn - Google Chrome", ""), ("chrome.exe", "Instagram • Messages - Google Chrome", ""),
    ("Inconnue", "Inconnue", "Écrire un message"), ("Inconnue", "Inconnue", "Message"), ("chrome.exe", "Vidéo - Google Chrome", "Reply")])
def test_return_sends_in_every_chat_and_in_every_message_box(app, title, field):
    desk = chat([(1, "Edit", field, BOX)], app=app, title=title)
    assert "ended" in desk.run(typed("ok pour demain", submit=True))[-1] and len(desk.questions) == 1 and not left(desk)


@pytest.mark.parametrize("app, title, field", [("Pipeline", "Pipeline", ""), ("Hardwire", "Hardwire", ""), ("WINWORD.EXE", "Message.docx - Word", "Message"), ("Thunderbird", "Rédaction - Thunderbird", "Corps du message")])
def test_and_nowhere_else(app, title, field):
    desk = chat([(1, "Edit", field, BOX)], app=app, title=title)
    assert desk.run(typed("ok pour demain", submit=True))[-1]["ok"] and not desk.questions


@pytest.mark.parametrize("field", ["Message #recherche", "Message Marc Cherchari", "Message #search-ads", "Message #busqueda", "Rechercher ou écrire un message"])
def test_a_channel_called_after_a_search_is_still_a_conversation(field):
    for steps in ((typed("ok"), RETURN), (typed("ok", submit=True),)):
        desk = chat([(1, "Edit", field, BOX)], title="Atelier - Slack")
        assert "ended" in desk.run(*steps)[-1] and not left(desk), steps


@pytest.mark.parametrize("app, title, field", [("Slack", "général - Slack", "À :"), ("Discord", "général - Discord", "Où souhaites-tu aller ?"), ("Discord", "général - Discord", "Query"),
                                               ("ms-teams.exe", "Calendrier | Microsoft Teams", "Ajouter un titre"), ("Slack", "général - Slack", "Rechercher")])
def test_return_in_a_chat_app_sends_nothing_from_a_field_that_is_no_message(app, title, field):
    for steps in ((typed("Paul", submit=True),), (typed("Paul"), RETURN)):
        desk = chat([(1, "Edit", field, BOX)], app=app, title=title)
        assert desk.run(*steps)[-1]["ok"] and not desk.questions, steps


def test_nor_from_the_switcher_opened_by_its_keys():
    desk = chat([(1, "Edit", "Message #général", BOX)], title="général - Slack")
    assert desk.run(("press_keys", {"keys": "cmd+k"}), ("type_text", {"text": "Paul", "submit": True}))[-1]["ok"] and not desk.questions


@pytest.mark.parametrize("keys", ["kp_enter", "numpad_enter", "ctrl+m", "alt+return", "ctrl+shift+return"])
def test_every_return_is_a_return(keys):
    desk = chat()
    assert "ended" in desk.run(TEXT, ("press_keys", {"keys": keys}))[-1] and len(desk.questions) == 1
    desk = chat()
    assert desk.run(TEXT, ("press_keys", {"keys": "shift+return"}))[-1]["ok"] and not desk.questions


@pytest.mark.parametrize("app, title", [("chrome.exe", "Rapport - Google Docs - Google Chrome"), ("chrome.exe", "analyse.ipynb - Colab - Google Chrome"), ("chrome.exe", "Tâches | Notion - Google Chrome"), ("TablePlus", "TablePlus")])
def test_the_keys_that_send_elsewhere_keep_their_three_seconds_in_a_document(app, title):
    desk = chat([(1, "Edit", "", BOX)], app=app, title=title)
    assert desk.run(typed("texte"), ("press_keys", {"keys": "ctrl+return"}))[-1]["ok"] and not desk.questions and len(desk.counts) == 1


@pytest.mark.parametrize("steps", [(typed("Bravo"), ("press_keys", {"keys": "tab"}), RETURN), (typed("Bravo"), ("press_keys", {"keys": "tab"}), ("press_keys", {"keys": "space"})), (typed("Bravo\t"), RETURN)])
@pytest.mark.parametrize("field", ["Ajouter un commentaire", "Nom"])
def test_the_key_after_tab_may_press_the_button_that_publishes(steps, field):
    desk = page(("Button", "Publier"), field=field)
    assert "ended" in desk.run(*steps)[-1] and not left(desk) and not [c for c in desk.calls if c.get("keys") in ("return", "space")]


# ── A button with no name, whoever typed ─────────────────────────────────────

@pytest.mark.parametrize("label, called", [("", ""), ("", "Flèche"), ("➤", "Flèche"), ("Button", "Flèche")])
def test_a_button_with_no_name_in_a_chat_may_send_their_own_draft(label, called):
    desk = chat([CHAT[0], (2, "Button", label, BUTTON)])
    assert "ended" in desk.run(("click", {"element": 2, "label": called}))[-1] and not left(desk)


def test_a_search_in_between_does_not_make_the_text_forgotten():
    desk = chat([CHAT[0], (2, "Button", "", BUTTON), (3, "Edit", "Rechercher", (300, 10, 300, 30))])
    desk.run(TEXT, ("type_text", {"element": 3, "text": "facture", "submit": True}), ("click", {"element": 2, "label": "Joindre"}))
    assert [q["text"] for q in desk.questions] == ["J'envoie dans « Paul Martin (DM) » : « ok pour demain » ?"]


def test_lines_are_never_typed_as_returns_in_an_app_nobody_knows():
    desk = chat([(1, "Edit", "", BOX)], app="Messagerie", title="Discussion")
    desk.driver._paste = lambda text: None
    desk.run(typed("Bonjour,\nà demain"))
    assert [c for c in desk.calls if c["action"] in ("type", "key")] == [{"action": "type", "text": "Bonjour,"}, {"action": "key", "keys": "shift+return"}, {"action": "type", "text": "à demain"}]


# ── The Hermes window ────────────────────────────────────────────────────────

@pytest.mark.parametrize("label", ["Queue message", "Mettre le message en file d'attente", "Steer the current run", "Diriger l'exécution en cours", "Lancer", "Exécuter", "Nachricht einreihen",
                                   "Poner mensaje en cola", "Flèche vers le haut", "↑", ""])
def test_any_button_beside_an_order_may_hand_it_over(label):
    desk = chat([(1, "Edit", "Message", BOX), (2, "Button", label, BUTTON)], app="Hermes", title="Hermes")
    assert "ended" in desk.run(typed("range mes factures"), click(2, label))[-1] and not left(desk)
    assert [(q["text"], q["control"]) for q in desk.questions] == [("Je confie ça à ton agent ?", "range mes factures")]


@pytest.mark.parametrize("label", ["Stop", "Joindre un fichier", "Changer de modèle", "Nouvelle session", "Copier"])
def test_but_not_those_that_do_something_else(label):
    desk = chat([(1, "Edit", "Message", BOX), (2, "Button", label, BUTTON)], app="Hermes", title="Hermes")
    assert desk.run(typed("range mes factures"), click(2, label))[-1]["ok"] and not desk.questions


def test_return_on_an_order_they_typed_themselves_waits_for_the_yes():
    desk = chat([(1, "Edit", "Message", BOX), (2, "Button", "Envoyer", BUTTON)], app="Hermes", title="Hermes")
    assert "ended" in desk.run(RETURN)[-1] and not left(desk) and desk.questions[0]["text"] == "Je confie ça à ton agent ?"


def test_tab_then_space_in_the_hermes_window_too():
    desk = chat([(1, "Edit", "Message", BOX), (2, "Button", "Envoyer", BUTTON)], app="Hermes", title="Hermes")
    assert "ended" in desk.run(typed("range mes factures"), ("press_keys", {"keys": "tab"}), ("press_keys", {"keys": "space"}))[-1] and len(desk.questions) == 1


def test_a_yes_that_was_not_followed_is_not_kept_for_the_next_order():
    """The window changed under the yes, or they stopped just after it: the same order asks again."""
    hermes = [(1, "Edit", "Message", BOX), (2, "Button", "Envoyer", BUTTON)]
    desk = chat(hermes, app="Hermes", title="Hermes", answer="yes", change=lambda d: setattr(d, "title", "Une autre session"))
    assert "ended" in desk.run(typed("range mes factures"), RETURN)[-1] and not left(desk)
    desk.answer = desk.change = None
    desk.driver.person(300, errand=True)
    assert "ended" in desk.run(RETURN)[-1] and len(desk.questions) == 2 and not left(desk)

    def stopped(d):
        d.driver.yes(d.questions[-1]["ask"])
        d.gone = True
    desk = chat(hermes, app="Hermes", title="Hermes", answer=stopped)
    assert desk.run(typed("range mes factures"), click(2, "Envoyer"))[-1]["cancelled"] and not left(desk)
    desk.answer, desk.gone = None, False
    desk.driver.person(300, errand=True)
    assert "ended" in desk.run(click(2, "Envoyer"))[-1] and len(desk.questions) == 2 and not left(desk)


@pytest.mark.parametrize("steps", [(typed("Résume ce texte"), click(2, "Envoyer")), (typed("Résume ce texte"), RETURN), (typed("Résume ce texte", submit=True, intent="send"),)])
def test_a_question_to_an_assistant_waits_for_the_yes_too(steps):
    desk = chat([(1, "Edit", "Message ChatGPT", BOX), (2, "Button", "Envoyer", BUTTON)], app="ChatGPT.exe", title="ChatGPT")
    assert "ended" in desk.run(*steps)[-1] and len(desk.questions) == 1 and not desk.counts and not left(desk)


# ── A link opened to everyone, a button reached with Tab ─────────────────────

EVERYONE = "Tous les utilisateurs disposant du lien"


@pytest.mark.parametrize("approvals", ["manual", "smart", "off"])
@pytest.mark.parametrize("role, link", [("RadioButton", EVERYONE), ("MenuItem", "Anyone with the link"), ("ListItem", "Jeder mit dem Link"), ("CheckBox", "Cualquier persona con el enlace")])
@pytest.mark.parametrize("steps", [
    (click(1, "Limité"), ("press_keys", {"keys": "down"}), RETURN), (("press_keys", {"keys": "down"}), ("press_keys", {"keys": "space"})),
    (("type_text", {"text": "tous", "submit": True}),), (("press_keys", {"keys": "down"}), ("type_text", {"text": " "}))])
def test_a_link_opened_to_everyone_from_the_keyboard_waits_for_the_yes(steps, role, link, approvals):
    menu = [(1, "Button", "Limité", BOX), (2, role, link, BUTTON)]
    pressed = lambda d: [c for c in d.calls if c.get("keys") in ("return", "space") or c.get("text") == " "]  # noqa: E731
    desk = chat(menu, app="chrome.exe", title="Devis - Google Drive - Google Chrome", approvals=approvals)
    assert "ended" in desk.run(*steps)[-1] and len(desk.questions) == 1 and link in desk.questions[0]["text"] and not pressed(desk)
    desk = chat(menu, app="chrome.exe", title="Devis - Google Drive - Google Chrome", approvals=approvals, answer="yes")
    assert desk.run(*steps)[-1]["ok"] and len(desk.questions) == 1 and len(pressed(desk)) == 1


@pytest.mark.parametrize("role", ["RadioButton", "CheckBox"])
def test_so_does_a_click_on_that_choice(role):
    desk = chat([(2, role, EVERYONE, BUTTON)], app="chrome.exe", title="Partager - Google Chrome")
    assert "ended" in desk.run(click(2, EVERYONE))[-1] and len(desk.questions) == 1 and not left(desk)


@pytest.mark.parametrize("field", ["Rechercher", "Ajouter un commentaire"])
def test_but_not_return_in_a_field_that_opens_nothing(field):
    desk = chat([(1, "Edit", field, BOX), (2, "RadioButton", EVERYONE, BUTTON)], app="chrome.exe", title="Partager - Google Chrome")
    desk.run(typed("Paul"), ("press_keys", {"keys": "shift+return"} if "comm" in field else RETURN[1]))
    assert not [q for q in desk.questions if EVERYONE in q["text"]]


@pytest.mark.parametrize("steps", [(typed("ok pour demain"), RETURN), (typed("ok pour demain", submit=True),)])
def test_a_message_that_leaves_beside_such_a_link_is_still_the_one_shown(steps):
    desk = chat([(1, "Edit", "", BOX), (2, "Button", "Anyone with the link", BUTTON)], title="Paul Martin (DM) - Slack")
    desk.run(*steps)
    assert [q["text"] for q in desk.questions] == ["J'envoie dans « Paul Martin (DM) » : « ok pour demain » ?"]


TAB = ("press_keys", {"keys": "tab"})


@pytest.mark.parametrize("app, title", [("Slack", "Paul Martin (DM) - Slack"), ("chrome.exe", "Messagerie | LinkedIn - Google Chrome"), ("thunderbird.exe", "Rédaction : Devis - Thunderbird"),
                                        ("Hermes", "Hermes")])
@pytest.mark.parametrize("steps", [(typed("ok pour demain"), TAB, ("type_text", {"text": " "})), (typed("ok pour demain"), TAB, ("type_text", {"text": "\n"})),
                                   (typed("ok pour demain\t "),), (typed("ok pour demain\t\n"),), (typed("ok pour demain\t", submit=True),),
                                   (typed("ok pour demain\t"), ("type_text", {"text": " merci"}))])
def test_a_blank_typed_after_tab_presses_no_button(steps, app, title):
    desk = chat([(1, "Edit", "Message", BOX), (2, "Button", "Envoyer", BUTTON)], app=app, title=title)
    out = desk.run(*steps)
    assert not out[-1]["ok"] and "Tab" in out[-1]["error"] and not left(desk)
    assert not [c for c in desk.calls if c["action"] == "type" and re.search(r"\t[ \n]|^\s", c["text"])]


@pytest.mark.parametrize("app, title", [("Slack", "Paul Martin (DM) - Slack"), ("chrome.exe", "Messagerie | LinkedIn - Google Chrome"), ("Hermes", "Hermes")])
def test_nor_do_words_typed_after_a_message_and_tab(app, title):
    desk = chat([(1, "Edit", "Message", BOX), (2, "Button", "Envoyer", BUTTON)], app=app, title=title)
    assert "Tab" in desk.run(typed("ok pour demain"), TAB, ("type_text", {"text": "et merci"}))[-1]["error"]


@pytest.mark.parametrize("app, title, steps", [
    ("chrome.exe", "Inscription - Google Chrome", (typed("Jean Dupont"), TAB, ("type_text", {"text": "12 rue des Lilas"}))),
    ("chrome.exe", "Budget - Google Sheets - Google Chrome", (("type_text", {"text": "Lundi\t \nMardi\t"}),)),
    ("EXCEL.EXE", "Budget - Excel", (("type_text", {"text": "a\t b"}),)), ("Code.exe", "essai.py - Visual Studio Code", (("type_text", {"text": "x\t y"}),)),
    ("thunderbird.exe", "Rédaction - Thunderbird", (("type_text", {"element": 1, "text": "Objet du jour"}), TAB, ("type_text", {"text": "Bonjour Paul"})))])
def test_a_form_a_sheet_or_a_file_is_still_filled_with_tab(app, title, steps):
    desk = chat([(1, "Edit", "Nom", BOX)], app=app, title=title)
    assert all(r["ok"] for r in desk.run(*steps)) and not desk.questions


# ── The yes holds while the screen lives ─────────────────────────────────────

@pytest.mark.parametrize("app, before, after", [
    ("Slack", "Paul Martin (DM) - Atelier - Slack", "! Paul Martin (DM) - Atelier - Slack"), ("Slack", "Paul Martin (DM) - Atelier - Slack", "* Paul Martin (DM) - Atelier - Slack"),
    ("Slack", "Paul Martin (DM) - Atelier - Slack", "Paul Martin (DM) - Atelier - 1 nouvel élément - Slack"), ("Slack", "Paul Martin (DM) - Atelier - Slack", "Paul Martin (DM) - Atelier - 2 new items - Slack"),
    ("Discord", "Paul Martin - Discord", "• Paul Martin - Discord")])
def test_a_news_in_the_title_does_not_undo_the_yes(app, before, after):
    desk = chat(app=app, title=before, answer="yes", change=lambda d: setattr(d, "title", after))
    assert desk.run(TEXT, SEND)[-1]["ok"] and len(left(desk)) == 1


@pytest.mark.parametrize("was, now", [([(6, "Text", "Marie est en train d'écrire…", (300, 370, 200, 20))], []),
                                      ([(6, "Text", "À l'instant", (300, 370, 200, 20))], [(6, "Text", "il y a 1 minute", (300, 370, 200, 20))])])
def test_nor_a_line_that_comes_and_goes_when_no_name_is_known(was, now):
    group = [(1, "Edit", "Écrire un message", BOX), (2, "Button", "Envoyer", BUTTON), (5, "Text", "Équipe chantier", (300, 10, 300, 30))]
    desk = chat([*group, *was], app="WhatsApp.exe", title="WhatsApp", answer="yes", change=lambda d: setattr(d, "controls", [*group, *now]))
    assert desk.run(typed("ok pour demain"), click(2, "Envoyer", intent="send"))[-1]["ok"] and len(left(desk)) == 1


@pytest.mark.parametrize("after", ["Paul Martin, Marie Durand", "Paul Martin et Marie Durand"])
def test_a_conversation_that_became_a_group_is_another_one(after):
    def talk(who):
        return [(1, "Edit", "Message", BOX), (2, "Button", "Envoyer", BUTTON), (3, "Text", "Paul Martin", (10, 5, 200, 20)), (4, "Text", who, (300, 10, 300, 30))]
    desk = chat(talk("Paul Martin"), app="WhatsApp.exe", title="WhatsApp", answer="yes", change=lambda d: setattr(d, "controls", talk(after)))
    assert "ended" in desk.run(TEXT, SEND)[-1] and not left(desk)


def test_the_question_says_who_gets_it_for_the_yes_that_repeats_it():
    desk = chat()
    desk.run(TEXT, SEND)
    assert desk.questions[0]["to"] == "Paul Martin" and "Paul" not in desk.questions[0]["about"]
    desk = chat()
    desk.run(TEXT, ("click", {"element": 2, "label": "Envoyer"}))
    assert "to" not in desk.questions[0]


@pytest.mark.parametrize("field", ["Post a comment", "Posten", "Objet de l'envoi", "Envoyer un message"])
def test_a_click_into_a_field_named_after_a_button_shows_nothing(field):
    desk = chat([(1, "Edit", field, BOX)], app="Google Chrome", title="Fuite du bac 4 - Google Chrome")
    assert desk.run(click(1, field))[-1]["ok"] and not desk.questions and not desk.counts


@pytest.mark.parametrize("app, title, field", [("Suivi.exe", "Fuite du bac 4 - Suivi", "Description"), ("Suivi.exe", "Suivi", "")])
def test_a_shortcut_after_a_text_typed_in_an_unknown_app_asks(app, title, field):
    desk = chat([(1, "Edit", field, BOX)], app=app, title=title)
    assert "ended" in desk.run(typed("ok pour demain"), ("press_keys", {"keys": "ctrl+return"}))[-1] and len(desk.questions) == 1 and not left(desk)


@pytest.mark.parametrize("app", ["dbeaver.exe", "TablePlus.exe", "Code.exe"])
def test_where_it_runs_a_query_or_a_cell_it_does_not(app):
    desk = chat([(1, "Edit", "Requête", BOX)], app=app, title=app)
    desk.run(typed("select 1"), ("press_keys", {"keys": "ctrl+return"}))
    assert not desk.questions
