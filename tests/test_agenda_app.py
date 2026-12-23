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


def test_an_app_that_quits_while_the_mac_asks_for_the_access_sends_nothing_to_the_model(app):
    mac = app([reply("Voilà.")])
    ask(mac, "t1", PLAIN)
    mac.send("quit")
    mac.thread.join(5)
    assert not mac.thread.is_alive() and mac.seen == [] and mac.out.empty()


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


# ── Anything less plain: one request to the model, which never sees the titles ──

FRIDAY = {"agenda": {"from": "2026-12-25T00:00", "to": "2026-12-26T00:00"}}
ASKED = "Je suis libre vendredi ou pas ?"
FRIDAY_TOLD = {"type": "done", "id": "t1", "text": "Vendredi : 14 h « Dentiste », 16 h « Appel avec Léa ».", "kept": f"Vendredi : {KEPT}."}


def act(*steps, say="Vendredi : {read}.", i=1, **more):
    return call("act", i, plan=[], steps=[{"tool": tool, "args": args} for tool, args in steps], say=say, **more)


def friday():
    return {"events": events(25)}


def calls_answered(messages):
    """Every call of the model has its answer, once: a provider refuses the request otherwise."""
    made = [c["id"] for m in messages for c in m.get("tool_calls") or []]
    return made == [m["tool_call_id"] for m in messages if m["role"] == "tool"]


def test_the_model_asks_and_its_sentence_is_filled_in(app):
    mac = app([reply("", act(("read", FRIDAY))), reply("Voilà.")])
    asked = ask(mac, "t1", ASKED)
    assert (asked["from"][:16], asked["to"][:16]) == ("2026-12-25T00:00", "2026-12-26T00:00")
    assert answer(mac, "t1", **friday()) == FRIDAY_TOLD
    assert len(mac.seen) == 1 and [m["type"] for m in mac.told] == ["ready", "timing", "agenda", "done"]   # nothing for the hands
    ask(mac, "t2", "Combien font un et un ?", "done")
    assert {"role": "assistant", "content": f"Vendredi : {KEPT}."} in mac.seen[1] and titles_in([mac.seen, mac.brains[0].history, mac.brains[0].seen]) == []


def test_only_an_app_that_reads_the_calendar_offers_it_to_the_model(app):
    def read_of(mac):
        tool = next(t for t in mac.brains[0].tools if t["function"]["name"] == "read")
        return tool["function"]["parameters"]["properties"]
    mac = app([reply("Oui."), reply("Oui.")])
    ask(mac, "t1", ASKED, "done")
    tools = mac.brains[0].tools
    ask(mac, "t2", ASKED, "done", errand=True)   # the same tools from one request to the next: the provider keeps them ready
    assert set(read_of(mac)) == {"label", "agenda"} and mac.brains[0].tools == tools and "one `read` step with `agenda`" in mac.seen[0][0]["content"]
    assert mac.seen[0][0] == mac.seen[1][0]
    old = app([reply("Oui.")])
    old.task("t1", ASKED)
    assert set(read_of(old)) == {"label"} and "`agenda`" not in old.seen[0][0]["content"]


def test_written_piece_by_piece_nothing_goes_to_the_hands(app):
    from talaria import brain as b
    from test_plan_streaming import chunks
    mac = app()
    raw = json.dumps({"plan": [], "steps": [{"tool": "read", "args": FRIDAY}, {"tool": "read", "args": {"agenda": json.dumps(FRIDAY["agenda"])}}], "say": "Vendredi : {read}."})
    mac.brains[0].stream = lambda messages, tools: iter(list(b._stream_calls(chunks(raw))))
    ask(mac, "t1", ASKED)
    answer(mac, "t1", "agenda", **friday())
    assert answer(mac, "t1", **friday())["text"].startswith("Vendredi : 14 h « Dentiste », 16 h")
    assert not {"action", "actions", "actions_end"} & {m["type"] for m in mac.told}


def test_a_sentence_that_forgets_where_they_go(app):
    mac = app([reply("", act(("read", FRIDAY), say="Voici ton vendredi."))])
    ask(mac, "t1", ASKED)
    assert answer(mac, "t1", **friday())["text"] == "Voici ton vendredi. 14 h « Dentiste », 16 h « Appel avec Léa »."


@pytest.mark.parametrize("first, last", [(call("read", **FRIDAY), reply("Vendredi : {read}.")),
                                         (call("read", **FRIDAY), reply("", call("finish", 2, text="Vendredi : {read}."))),
                                         (act(("read", FRIDAY), look=True), reply("Vendredi : {read}."))])
def test_called_alone_the_model_is_not_shown_the_events_and_closes(app, first, last):
    mac = app([reply("", first), last])
    ask(mac, "t1", ASKED)
    assert answer(mac, "t1", **friday()) == FRIDAY_TOLD
    assert titles_in(mac.seen) == [] and calls_answered(mac.seen[1]) and "{read}" in mac.seen[1][-1]["content"]


def test_read_first_and_told_at_the_end_of_the_next_steps(app):
    mac = app([reply("", call("read", **FRIDAY)), reply("", act(("open_app", {"name": "Notes"}), say="Notes est ouvert. Vendredi : {read}.", i=2))])
    ask(mac, "t1", "Dis-moi si je suis libre vendredi et ouvre Notes")
    answer(mac, "t1", "actions", **friday())
    mac.send("results", id="t1", results=[{"call_id": "c2.0", "result": {"ok": True}}])
    assert mac.wait("done")["text"] == "Notes est ouvert. Vendredi : 14 h « Dentiste », 16 h « Appel avec Léa »."


@pytest.mark.parametrize("platform", ["darwin", "win32", "linux"])
def test_the_rule_can_be_taken_out_on_the_three_systems(platform):
    from talaria import brain as b
    assert b.AGENDA_RULE in b.instructions(platform=platform)


def test_a_plan_whose_only_stage_is_the_calendar_is_over(app):
    mac = app([reply("", call("act", plan=["Regarder ton vendredi"], part=1, steps=[{"tool": "read", "args": FRIDAY}], say="Vendredi : {read}."))])
    ask(mac, "t1", ASKED)
    assert answer(mac, "t1", **friday()) == FRIDAY_TOLD


def test_what_a_tool_found_beside_it_is_read_before_the_end(app):
    mac = app([reply("", call("web_search", query="météo de vendredi"), act(("read", FRIDAY), i=2)), reply("Il pleut vendredi : {read}.")])
    brain = mac.brains[0]
    brain.local, brain.run_tool = {"web_search"}, lambda name, args: "Pluie vendredi."
    ask(mac, "t1", "Quel temps vendredi, et je suis libre ?")
    assert answer(mac, "t1", **friday())["text"] == "Il pleut vendredi : 14 h « Dentiste », 16 h « Appel avec Léa »."
    assert calls_answered(mac.seen[1])


def test_a_value_of_the_screen_and_the_calendar_are_never_mixed_up(app):
    both = act(("read", {"label": "Total"}), ("read", FRIDAY), say="Total : {read}. Vendredi : {read}.")
    mac = app([reply("", both), reply("Total : 42. Vendredi : {read}.")])
    ask(mac, "t1", "C'est quoi le total, et je suis libre vendredi ?", "actions")
    mac.send("results", id="t1", results=[{"call_id": "c1.0", "result": {"ok": True, "value": "42"}}])
    mac.wait("agenda")
    assert answer(mac, "t1", **friday())["text"] == "Total : 42. Vendredi : 14 h « Dentiste », 16 h « Appel avec Léa »."
    assert "42" in json.dumps(mac.seen[1][-2:]) and titles_in(mac.seen) == []


def test_events_that_were_read_are_told_even_when_the_last_sentence_forgets_them(app):
    mac = app([reply("", call("read", **FRIDAY)), reply("Voilà."), reply("", call("read", **FRIDAY)), reply("", call("finish", 2, text="Tu parles de ce vendredi ?"))])
    ask(mac, "t1", ASKED)
    assert answer(mac, "t1", **friday())["text"] == "Voilà. 14 h « Dentiste », 16 h « Appel avec Léa »."
    ask(mac, "t2", ASKED)   # but a question stays a question
    assert answer(mac, "t2", **friday())["text"] == "Tu parles de ce vendredi ?" == mac.brains[0].last[1]


def test_beside_other_steps_it_waits_for_the_hands(app):
    plan = act(("open_app", {"name": "Notes"}), ("read", FRIDAY), say="Notes est ouvert. Vendredi : {read}.")
    mac = app([reply("", plan), reply("", plan), reply("Notes ne s'ouvre pas.")])
    sent = ask(mac, "t1", "Ouvre Notes et dis-moi si je suis libre vendredi", "actions")
    assert [c["name"] for c in sent["calls"]] == ["open_app"] and "quick" not in sent
    mac.send("results", id="t1", results=[{"call_id": "c1.0", "result": {"ok": True}}])
    mac.wait("agenda")
    assert answer(mac, "t1", **friday())["text"] == "Notes est ouvert. Vendredi : 14 h « Dentiste », 16 h « Appel avec Léa »."
    ask(mac, "t2", "Ouvre Notes et dis-moi si je suis libre vendredi", "actions")
    mac.send("results", id="t2", results=[{"call_id": "c1.0", "result": {"ok": False, "error": "introuvable"}}])
    assert mac.wait("done")["text"] == "Notes ne s'ouvre pas." and calls_answered(mac.seen[2]) and titles_in(mac.seen) == []
    assert [m["type"] for m in mac.told].count("agenda") == 1


def test_no_access_ends_the_request_once_then_the_screen_is_used(app):
    mac = app([reply("", act(("read", FRIDAY))), reply("", act(("read", FRIDAY))), reply("Tu es libre.")])
    ask(mac, "t1", ASKED)
    assert answer(mac, "t1", why="refused") == {"type": "done", "id": "t1", "text": agenda.unread(agenda.NoAccess(), "fr")}
    ask(mac, "t2", "Oui")
    assert answer(mac, "t2", why="refused")["text"] == "Tu es libre."
    assert "on the screen" in mac.seen[2][-1]["content"] and calls_answered(mac.seen[2])


def test_times_that_make_no_sense_are_told_to_the_model(app):
    wrong = {"agenda": {"from": "vendredi", "to": "samedi"}}
    mac = app([reply("", act(("read", wrong))), reply("Je regarde.")])
    assert ask(mac, "t1", ASKED, "done")["text"] == "Je regarde."
    assert "YYYY-MM-DDTHH:MM" in mac.seen[1][-1]["content"]


def test_an_errand_that_asks_for_the_calendar_is_sent_to_the_screen(app):
    mac = app([reply("Oui."), reply("", act(("read", FRIDAY))), reply("Je regarde.")])
    ask(mac, "t1", ASKED, "done")
    assert ask(mac, "hermes-1", ASKED, "done", errand=True)["text"] == "Je regarde." and "agenda" not in [m["type"] for m in mac.told]


def test_stopped_or_corrected_while_the_model_s_read_is_on_its_way(app):
    mac = app([reply("", act(("read", FRIDAY))), reply("", act(("read", FRIDAY))), reply("Camille est prévenue."), reply("", act(("read", FRIDAY))), reply("Entendu.")])
    ask(mac, "t1", ASKED)
    mac.send("cancel", id="t1")
    ask(mac, "t2", ASKED)
    mac.send("more", id="t2", text="et préviens Camille")
    assert answer(mac, "t2", **friday())["text"] == "Camille est prévenue. 14 h « Dentiste », 16 h « Appel avec Léa »." and "et préviens Camille" in json.dumps(mac.seen[2], ensure_ascii=False)
    ask(mac, "t3", ASKED)
    mac.send("note", text="[L'utilisateur a dit pendant la tâche : « surtout l'après-midi »]")
    assert answer(mac, "t3", **friday())["text"].startswith("Entendu. 14 h") and "surtout l'après-midi" in json.dumps(mac.seen[4], ensure_ascii=False)
    assert titles_in(mac.seen) == [] and [m["id"] for m in mac.told if m["type"] == "done"] == ["t2", "t3"]


def test_there_too_the_model_s_read_never_reaches_the_hands(app, monkeypatch):
    monkeypatch.setattr(agenda, "sources", lambda dispatch: [lambda start, end: events(25)])
    pc = app([reply("", act(("read", FRIDAY)))], Hands())   # these hands can do nothing: a step sent to them would fail
    assert pc.task("t1", ASKED) == FRIDAY_TOLD
    assert titles_in(pc.seen) == []


# ── Several reads, and what stays of the sentence ────────────────────────────

def day(n, to=""):
    return {"agenda": {"from": f"2026-12-{n}T00:00", "to": to or f"2026-12-{n}T24:00"}}


def one(n, title, at):
    return {"events": [{"title": title, "start": f"2026-12-{n}T{at}:00", "end": f"2026-12-{n}T{at}:45", "all_day": False}]}


MONDAY, TUESDAY, BOTH = one(28, "Dentiste", "14"), one(29, "Banque", "09"), "Lundi : {read}. Mardi : {read}."
SURE = "Lundi : 14 h « Dentiste ». Mardi : 9 h « Banque »."
NAMED = "lundi 14 h « Dentiste » ; mardi 9 h « Banque »."


@pytest.mark.parametrize("replies, given, said", [
    # One day in each reply.
    ([call("read", 1, **day(28)), call("read", 2, **day(29)), BOTH], [MONDAY, TUESDAY], SURE),
    ([call("read", 1, **day(28)), call("read", 2, **day(29)), "Voilà : {read}."], [MONDAY, TUESDAY], f"Voilà : {NAMED}"),
    ([call("read", 1, **day(28)), act(("read", day(29)), say="Mardi : {read}.", i=2)], [MONDAY, TUESDAY], f"Mardi : {NAMED}"),
    # One of the two had a wrong time, and it alone is read again: which is which is no longer sure.
    ([act(("read", day(28)), ("read", day(29, "mardi")), say=BOTH), act(("read", day(29)), say=BOTH, i=2)], [MONDAY, TUESDAY], f"Lundi : {NAMED}"),
    ([act(("read", day(28, "lundi")), ("read", day(29)), say=BOTH), act(("read", day(28)), say=BOTH, i=2)], [TUESDAY, MONDAY], f"Lundi : {NAMED}"),
    # Both are, or the only one.
    ([act(("read", day(28)), ("read", day(29, "mardi")), say=BOTH), act(("read", day(28)), ("read", day(29)), say=BOTH, i=2)], [MONDAY, MONDAY, TUESDAY], SURE),
    ([act(("read", day(28, "lundi")), say="Lundi : {read}."), act(("read", day(28)), say="Lundi : {read}.", i=2)], [MONDAY], "Lundi : 14 h « Dentiste »."),
])
def test_what_was_read_in_several_replies_is_all_told_under_its_own_day(app, replies, given, said):
    mac = app([reply(one) if isinstance(one, str) else reply("", one) for one in replies])
    mac.send("task", id="t1", text="J'ai quoi lundi, et mardi ?", agenda=True)
    for events_of in given:
        mac.wait("agenda")
        mac.send("agenda", id="t1", **events_of)
    assert mac.wait("done")["text"] == said and "Banque" not in json.dumps(mac.seen, ensure_ascii=False) and titles_in(mac.seen) == []


def test_the_reads_of_a_request_are_not_those_of_the_next(app):
    mac = app([reply("", act(("read", day(28)), say="Lundi : {read}.")), reply("", act(("read", day(29)), say="Mardi : {read}."))])
    ask(mac, "t1", "Je suis libre lundi ?")
    answer(mac, "t1", **MONDAY)
    ask(mac, "t2", "Je suis libre mardi ?")
    assert answer(mac, "t2", **TUESDAY)["text"] == "Mardi : 9 h « Banque »."


def test_a_question_asked_with_the_events_is_known_when_the_yes_comes(app):
    lunch, question = "Je suis libre vendredi pour déjeuner avec Camille ?", "Je mets le déjeuner avec Camille à midi ?"
    mac = app([reply("", act(("read", FRIDAY), say=f"Vendredi : {{read}}. {question}")), reply("C'est noté.")])
    ask(mac, "t1", lunch)
    done = answer(mac, "t1", **friday())
    assert done["text"] == f"Vendredi : 14 h « Dentiste », 16 h « Appel avec Léa ». {question}" and done["kept"] == f"Vendredi : {KEPT}. {question}"
    ask(mac, "t2", "Oui", "done")
    assert {"role": "assistant", "content": done["kept"]} in mac.seen[1] and mac.brains[0].said == f"{lunch}\nOui"
    assert titles_in([mac.seen, mac.brains[0].history, mac.brains[0].last]) == []


@pytest.mark.parametrize("nothing", [{"from": "", "to": ""}, {"from": None, "to": None}, "{}", {}, None, ""])
def test_a_model_that_fills_in_every_field_still_reads_the_screen(app, nothing):
    mac = app([reply("", act(("read", {"label": "Total", "agenda": nothing}), say="Le total est {read}."))])
    sent = ask(mac, "t1", "C'est quoi le total ?", "actions")
    assert [(c["name"], c["args"]) for c in sent["calls"]] == [("read", {"label": "Total"})]
    mac.send("results", id="t1", results=[{"call_id": "c1.0", "result": {"ok": True, "value": "42"}}])
    assert mac.wait("done")["text"] == "Le total est 42."


def test_an_agenda_with_other_names_for_its_times_is_told_to_the_model(app):
    mac = app([reply("", act(("read", {"agenda": {"start": "2026-12-25", "end": "2026-12-25"}}))), reply("Je regarde.")])
    assert ask(mac, "t1", ASKED, "done")["text"] == "Je regarde." and "`from` and `to`" in mac.seen[1][-1]["content"]
