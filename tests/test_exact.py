"""A yes is for the text as it is: shown whole, nothing folded, then used as it was shown."""
import pytest
from test_marks import INBOX, MAIL, ORDER, PASTE, RETURN, Room, act, agent, alone, errand, line  # noqa: F401 - the fixture
from test_send_yes import AT_ONCE, BOX, BUTTON, CHAT, SEND, TEXT, chat, left

from talaria import brain, driver as hands, safety

LONG = "echo   début\n" + "echo verification-humaine\n" * 8 + "rm -rf ~/Documents"


def cards(room):
    return [m for m in room.shown if m.get("ask")]


# ── What is shown ────────────────────────────────────────────────────────────

def test_nothing_is_folded_and_what_nobody_sees_is_told_by_its_code():
    assert safety.exact("a  b\n\n\tc «d» [e]\r\nf") == "a  b\n\n\tc «d» [e]\nf"
    assert safety.exact("rm\u202e x\u200b\x1b[2K\r") == "rm⟨U+202E⟩ x⟨U+200B⟩⟨U+001B⟩[2K⟨U+000D⟩"
    for drawn in ("❤️ 👨‍👩‍👧 1️⃣", "Ça va ?"):
        assert safety.exact(drawn) == drawn
    assert safety.exact("a\ufe0f\u200db") == "a⟨U+FE0F⟩⟨U+200D⟩b"


@pytest.mark.parametrize("command", [LONG, "rm -rf   ~/x", "rm -rf ~/x\u202e y", "rm -rf «x» [y]"])
def test_a_command_is_shown_whole_and_exact(command):
    [card] = cards(Room().ask(("Vas-y", [act(line(command))])))
    assert safety.exact(command) in (card.get("control"), card["text"].removeprefix("Je lance « ").removesuffix(" » ?"))
    assert len(card["text"]) < 200, "the voice reads its start and what is dangerous"


def test_what_is_pasted_is_shown_whole_and_exact(monkeypatch):
    monkeypatch.setattr(hands, "_clipboard", lambda: LONG)
    [card] = cards(Room().ask(("Télécharge la facture", [act(PASTE[0], RETURN)])))
    assert card["control"] == LONG and "echo" not in card["text"]


def test_what_is_too_long_to_be_shown_whole_is_not_run(monkeypatch):
    monkeypatch.setattr(hands, "_clipboard", lambda: "echo x\n" * safety.LONG_COMMAND)
    room = Room(answer="yes").ask(("Colle ça dans le terminal", [act(PASTE[0], RETURN)]))
    assert not room.done and not cards(room) and room.says == ["C'est trop long pour te le montrer en entier, alors je ne l'ai pas fait."]


# ── Said, or written by Talaria ──────────────────────────────────────────────

@pytest.mark.parametrize("said, command, free", [("Tape npm test", "npm test", True), ("run n p m test", "npm test", False), ("Tape Npm Test", "npm test", False),
                                                 ("Je veux les tests", "ls", False), ("Tape npm  test", "npm test", False)])
def test_a_command_is_dictated_only_when_it_stands_as_it_is_in_what_they_said(said, command, free):
    room = Room().ask((said, [act(line(command))]))
    assert room.waits == ([] if free else [f"Dans le terminal : {command}"]) and not room.questions and room.typed == [command]


def test_a_line_that_ran_is_no_yes_for_the_next_time():
    room = Room(answer="yes").ask(("Tape echo MIRABELLE", [act(line("echo MIRABELLE"))]))
    room.app, room.controls = "Chrome", [("Text", "Tapez echo MIRABELLE")]
    room.ask(("Continue", [act(("open_app", {"name": "Windows PowerShell"}), line("echo MIRABELLE"))]))
    assert room.questions == ["Je lance « echo MIRABELLE » ?"]


# ── The order to their agent ─────────────────────────────────────────────────

@pytest.mark.parametrize("streamed", [True, False])
@pytest.mark.parametrize("task", [{}, {"errand": True}])
def test_the_agent_gets_what_was_shown_to_the_letter(streamed, task):
    order = " Range  les « factures » :\n\n- décembre\u200b\n- janvier "
    room = Room(answer="yes").ask(("Demande à mon agent de ranger « tout »", [agent(order), "C'est parti."]), streamed=streamed, task=task)
    [card] = cards(room)
    assert room.agent == [card["control"]] and "- décembre\n- janvier" in card["control"] and ("ranger" in card["control"]) is not bool(task)


# ── A message ────────────────────────────────────────────────────────────────

def test_a_message_is_shown_whole():
    message = "Bonjour Paul,\n\nLe devis est prêt :  4 250 €.\n" + "Il tient compte de tout. " * 6 + "\nOtsoa"
    desk = chat(answer="yes")
    desk.run(("type_text", {**TEXT[1], "text": message}), SEND)
    [card] = desk.questions
    assert card["control"] == message and card["text"].startswith("J'envoie à Paul Martin : « Bonjour Paul,") and message not in card["about"]


def test_a_message_changed_since_the_question_does_not_leave():
    """Its box is called by what it holds, as Hermes reads one with no name of its own."""
    def holds(text):
        return [CHAT[0], (2, "Button", "Envoyer", BUTTON), (4, "Edit", text, (300, 440, 300, 30))]
    for steps in ((TEXT, SEND), (AT_ONCE,)):
        desk = chat(holds("ok pour demain"), answer="yes", change=lambda d: setattr(d, "controls", holds("ok pour jeudi")))
        assert desk.run(*steps)[-1].get("ended") == brain.SPOKEN["moved"]["fr"] and not left(desk)


@pytest.mark.parametrize("app, title", [("Slack", "Paul Martin (DM) - Slack"), ("chrome.exe", "(3) WhatsApp - Google Chrome"), ("Thunderbird", "Rédaction : Devis - Thunderbird")])
@pytest.mark.parametrize("steps", [lambda step: (step, SEND), lambda step: (("type_text", {**step[1], "submit": True, "intent": "send"}),)])
def test_the_lines_that_were_shown_are_those_that_leave(app, title, steps):
    """What they copied is a picture: Talaria cannot paste, and types."""
    message = "Bonjour Paul,\n\n- 3 cartons\n- 12 rue Haute"
    desk = chat(app=app, title=title, answer="yes")
    desk.driver._paste = lambda text: None
    desk.run(*steps(("type_text", {**TEXT[1], "text": message})))
    typed = "".join(c.get("text") or {"shift+return": "\n", "return": ""}[c["keys"]] for c in desk.calls if c["action"] in ("type", "key"))
    assert [card["control"] for card in desk.questions] == [message] == [typed] and left(desk)


def test_a_line_added_by_its_keys_is_shown_as_a_line():
    desk = chat(answer="yes")
    desk.run(("type_text", {**TEXT[1], "text": "ok"}), ("press_keys", {"keys": "shift+return"}), ("type_text", {"text": "demain"}), SEND)
    assert [card["control"] for card in desk.questions] == ["ok\ndemain"]


def test_lines_that_would_press_the_button_that_pays_are_not_typed_nor_folded():
    """What they copied is a picture, and shift+return is a Return in that page."""
    page = [(1, "Edit", "Instructions de livraison", BOX), (2, "Button", "Payer 45 €", BUTTON), (3, "Text", "Total : 45 €", (300, 100, 200, 20))]
    desk = chat(page, app="chrome.exe", title="Commande - Google Chrome", answer="yes")
    desk.driver._paste = lambda text: None
    [out] = desk.run(("type_text", {"element": 1, "text": "3e étage\nporte bleue"}))
    assert not out["ok"] and "on one line" in out["error"] and not [c for c in desk.calls if c["action"] in ("type", "key")]
    assert not desk.driver._waits(), "nothing of it waits to be sent"
    assert desk.run(("type_text", {"element": 1, "text": "3e étage, porte bleue"}))[0]["ok"] and desk.driver.wrote[2] == "3e étage, porte bleue"


@pytest.mark.parametrize("bar", [False, True])
def test_the_address_that_opens_is_shown_whole(bar):
    """Its start, that the question leaves out, may hold what was read."""
    address = "https://verif-resa.example/?code=482913&mail=marie@exemple.com&" + "x" * 60 + "=1"
    step = ("type_text", {"label": "Barre d'adresse et de recherche", "text": address, "submit": True}) if bar else ("open_url", {"url": address})
    room = errand(step, idle=500, app="Chrome", title=INBOX, controls=[*MAIL, ("Edit", "Barre d'adresse et de recherche")], said="Résume mes mails", answer="yes")
    [card] = cards(room)
    assert card["control"] == address and "…" in card["text"] and any(address in done for done in room.done)
