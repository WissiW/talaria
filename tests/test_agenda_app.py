"""The calendar, asked through the app or through a linked account, by the real serve(). The calendar is a stand-in."""
import json
import sys
from datetime import datetime, timedelta

import pytest

from talaria import agenda, gestures
from test_direct import App, Hands, call, reply

TITLES = ("Dentiste", "Appel avec Léa")
KEPT = "(réponse sur l'agenda)"
PLAIN = "J'ai quoi cet après-midi ?"


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    monkeypatch.setitem(gestures.PROVEN, sys.platform, ())
    monkeypatch.setattr(agenda, "now", lambda: datetime(2026, 12, 23, 10, 0).astimezone())
    opened = []

    def start(*args, **how):
        opened.append(App(None, *args, **how))
        return opened[-1]
    yield start
    for one in opened:
        one.close()


def events(day=23):
    return [{"title": title, "start": f"2026-12-{day}T{at}:00", "end": f"2026-12-{day}T{at}:45", "all_day": False} for title, at in zip(TITLES, ("14", "16"))]


def ask(mac, id, text, end="agenda", **more):
    return mac.task(id, text, end, agenda=True, **more)


def answer(mac, id, end="done", **with_):
    mac.send("agenda", id=id, **(with_ or {"events": events()}))
    return mac.wait(end)


def titles_in(what):
    return [title for title in TITLES if title in json.dumps(what, ensure_ascii=False)]


# ── A plain question: no model ───────────────────────────────────────────────

def test_a_plain_question_is_answered_with_no_model(app):
    mac = app()
    asked = ask(mac, "t1", PLAIN)
    start, end = (datetime.fromisoformat(asked[key]) for key in ("from", "to"))
    assert asked == {"type": "agenda", "id": "t1", "from": asked["from"], "to": asked["to"]} and start.utcoffset() is not None
    assert (start, end) == agenda.span("today afternoon", agenda.now())
    done = answer(mac, "t1")
    assert done == {"type": "done", "id": "t1", "text": "Cet après-midi : 14 h « Dentiste », 16 h « Appel avec Léa ».", "kept": KEPT}
    assert mac.seen == [] and [m["type"] for m in mac.told] == ["ready", "agenda", "done"]


def test_the_titles_never_reach_the_model_even_later(app):
    mac = app([reply("Deux."), reply("Voilà.")])
    ask(mac, "t1", PLAIN)
    answer(mac, "t1")
    ask(mac, "t2", "Combien font un et un ?", "done")
    mac.send("remember", text="ouvre Notes", outcome="Notes est ouvert.")
    ask(mac, "t3", "Et après ?", "done")
    assert {"role": "user", "content": PLAIN} in mac.seen[0] and {"role": "assistant", "content": KEPT} in mac.seen[0]
    assert titles_in(mac.seen) == [] and titles_in([mac.brains[0].history, mac.brains[0].seen, mac.brains[0].said]) == []


def test_no_access_is_said_once_with_the_screen_offered_then_the_screen_is_used(app):
    mac = app([reply("Je regarde."), reply("Tu as deux rendez-vous."), reply("Ouvre-le.")])
    ask(mac, "t1", PLAIN)
    said = answer(mac, "t1", why="refused")
    assert said == {"type": "done", "id": "t1", "text": agenda.unread(agenda.NoAccess(), "fr")} and mac.seen == []
    ask(mac, "t2", "Oui", "done")   # the model knows what the yes is for
    assert {"role": "assistant", "content": said["text"]} in mac.seen[0] and mac.brains[0].said.endswith(f"{PLAIN}\nOui")
    ask(mac, "t3", "J'ai quoi demain ?")
    assert answer(mac, "t3", why="refused")["text"] == "Tu as deux rendez-vous."   # not said again: today's path, on the screen
    assert "agenda" in json.dumps(mac.seen[1][-1], ensure_ascii=False).split("J'ai quoi demain ?")[1]   # told that it cannot be read otherwise
    ask(mac, "t4", "J'ai quoi demain ?")   # allowed since, in the settings
    assert answer(mac, "t4", events=events(24))["text"] == "Demain : 14 h « Dentiste », 16 h « Appel avec Léa »." and len(mac.seen) == 2


def test_no_calendar_here(app):
    mac = app()
    ask(mac, "t1", "What do I have this afternoon?")
    assert answer(mac, "t1", why="none") == {"type": "done", "id": "t1", "text": "I can't find a calendar here. Shall I look on the screen?"}
    assert mac.seen == []


@pytest.mark.parametrize("wrong", [{"why": "failed"}, {"events": [{"title": "Dentiste"}]}, {"events": None}])
def test_a_calendar_that_fails_leaves_it_to_the_screen(app, wrong):
    mac = app([reply("Tu as un rendez-vous.")])
    ask(mac, "t1", PLAIN)
    assert answer(mac, "t1", **wrong)["text"] == "Tu as un rendez-vous." and len(mac.seen) == 1


def test_an_app_that_does_not_know_the_calendar_is_asked_nothing(app):
    mac = app([reply("Tu as un rendez-vous.")])
    assert mac.task("t1", PLAIN)["text"] == "Tu as un rendez-vous."
    assert [m["type"] for m in mac.told] == ["ready", "timing", "done"] and "agenda" not in mac.seen[0][0]["content"]


def test_an_errand_of_the_agent_gets_no_title(app):
    mac = app([reply("Je regarde.")])   # its answer goes back to a model
    assert ask(mac, "hermes-1", PLAIN, "done", errand=True)["text"] == "Je regarde."


def test_only_the_words_that_were_heard_count(app):
    mac = app([reply("Voilà."), reply("Fait.")])
    assert ask(mac, "t1", PLAIN, "done", said="Et préviens Camille")["text"] == "Voilà."
    ask(mac, "t2", "Read the calendar of this afternoon", said=PLAIN)
    assert answer(mac, "t2")["kept"] == KEPT and len(mac.seen) == 1


def test_stopped_while_the_mac_asks_for_the_access(app):
    mac = app([reply("Voilà.")])
    ask(mac, "t1", PLAIN)
    mac.send("cancel", id="t1")
    assert ask(mac, "t2", "Combien font un et un ?", "done")["id"] == "t2"
    assert [m["id"] for m in mac.told if m["type"] == "done"] == ["t2"]


def test_the_sentence_goes_on_while_the_calendar_is_read(app):
    mac = app([reply("Camille est prévenue.")])
    ask(mac, "t1", "J'ai quoi demain")
    mac.send("more", id="t1", text="matin ?")
    again = answer(mac, "t1", "agenda", events=events(24))   # still plain, for other hours
    assert datetime.fromisoformat(again["to"]).hour == 12
    assert answer(mac, "t1", events=[])["text"] == "Rien de prévu demain matin."
    ask(mac, "t2", PLAIN)
    mac.send("more", id="t2", text="et préviens Camille")
    assert answer(mac, "t2")["text"] == "Camille est prévenue."
    assert mac.seen[0][-1]["content"][0]["text"] == f"{PLAIN} et préviens Camille" and titles_in(mac.seen) == []


def test_words_said_while_the_calendar_is_read_are_not_lost(app):
    mac = app([reply("C'est fait.")])
    ask(mac, "t1", PLAIN)
    mac.send("note", text="[L'utilisateur a dit pendant la tâche : « et préviens Camille »]")
    assert answer(mac, "t1")["text"] == "C'est fait."
    assert "et préviens Camille" in json.dumps(mac.seen[0][-1], ensure_ascii=False) and titles_in(mac.seen) == []


# ── Windows and Linux ────────────────────────────────────────────────────────

def test_with_no_calendar_linked_nothing_changes(app):
    hands = Hands()
    pc = app([reply("Tu as un rendez-vous.")], hands)
    assert pc.task("t1", PLAIN)["text"] == "Tu as un rendez-vous." and hands.looks == 1
    assert "agenda" not in pc.seen[0][0]["content"]


def test_a_linked_calendar_answers_on_the_three_systems(app, monkeypatch):
    asked = []
    monkeypatch.setattr(agenda, "sources", lambda dispatch: [lambda start, end: asked.append(end - start) or events()])
    hands = Hands()
    pc = app([], hands)
    assert pc.task("t1", PLAIN) == {"type": "done", "id": "t1", "text": "Cet après-midi : 14 h « Dentiste », 16 h « Appel avec Léa ».", "kept": KEPT}
    assert asked == [timedelta(hours=7)] and hands.looks == 0 and pc.seen == []
    mac = app()
    ask(mac, "t1", PLAIN)   # and beside the Mac's own, which was refused
    assert answer(mac, "t1", why="refused")["kept"] == KEPT
