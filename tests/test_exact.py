"""A yes is for the text as it is: shown whole, nothing folded, then used as it was shown."""
import pytest
from test_marks import ORDER, PASTE, RETURN, Room, act, agent, alone, line  # noqa: F401 - the fixture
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
    assert len(card["text"]) < 200 and bool(card.get("long")) == (command == LONG), "the voice reads its start and what is dangerous"


def test_what_is_pasted_is_shown_whole_and_exact(monkeypatch):
    monkeypatch.setattr(hands, "_clipboard", lambda: LONG)
    [card] = cards(Room().ask(("Télécharge la facture", [act(PASTE[0], RETURN)])))
    assert card["control"] == LONG and card["long"] is True and "echo" not in card["text"]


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
    assert card["control"] == message and card["long"] is True and card["text"].startswith("J'envoie à Paul Martin : « Bonjour Paul,") and message not in card["about"]


def test_a_message_changed_since_the_question_does_not_leave():
    """Its box is called by what it holds, as Hermes reads one with no name of its own."""
    def holds(text):
        return [CHAT[0], (2, "Button", "Envoyer", BUTTON), (4, "Edit", text, (300, 440, 300, 30))]
    for steps in ((TEXT, SEND), (AT_ONCE,)):
        desk = chat(holds("ok pour demain"), answer="yes", change=lambda d: setattr(d, "controls", holds("ok pour jeudi")))
        assert desk.run(*steps)[-1].get("ended") == brain.SPOKEN["moved"]["fr"] and not left(desk)
