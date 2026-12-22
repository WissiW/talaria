"""« Qu'est-ce que tu as fait ? »: the rules of the list. A false line is worse than a missing one, and a missing one is said to be
not checked. The cases are in did_cases.json, which the Mac reads too."""
import datetime
import json
import random
import time
from pathlib import Path

import pytest

from talaria.did import KEEP, ROWS, Did

TABLE = json.loads((Path(__file__).parent / "did_cases.json").read_text(encoding="utf-8"))["cases"]
CASES = [*TABLE, *(json.loads(json.dumps(case, ensure_ascii=False).replace(old, new))
                   for case in TABLE for old, others in case.get("also", {}).items() for new in others)]
LANGS = ("fr", "en", "es", "de")


def hour(at):
    """An hour of the table, on this computer's own clock."""
    parts = [int(n) for n in at.split(":")]
    return datetime.datetime(2026, 12, 20, *parts).timestamp()


class Clock:
    def __init__(self, now=0.0):
        self.now = now

    def __call__(self):
        return self.now


def played(case):
    clock, screens = Clock(), case["screens"]
    did = Did(clock)
    for step in case["steps"]:
        clock.now = hour(step["at"])
        if "seen" in step:
            did.look(screens[step["seen"]])
        else:
            did.note(step["gesture"], screens.get(step.get("before")), screens.get(step.get("after")))
    clock.now = hour(case["asked"]["at"])
    did.again()
    for name in case["asked"]["seen"]:
        did.look(screens[name])
    return did


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_the_table(case, lang):
    assert played(case).answer(lang, case["asked"].get("working", False)) == case["says"][lang]


def test_the_voice_never_says_a_name_or_a_value():
    for case in CASES:
        held = {str(c.get(k)) for s in case["screens"].values() for c in s["controls"] if c["kind"] != "bouton" for k in ("name", "value")}
        held |= {s[k] for s in case["screens"].values() for k in ("app", "window")}
        for lang in LANGS:
            said = case["says"][lang]["text"]
            assert not [h for h in held if len(h) > 3 and h in said], case["name"]


# ── One, and several ─────────────────────────────────────────────────────────

SAID = {
    "send": {"fr": ("J'ai appuyé sur Envoyer pour un message. S'il est arrivé, je ne peux pas le voir.",
                    "J'ai appuyé sur Envoyer pour 12 messages. S'ils sont arrivés, je ne peux pas le voir."),
             "en": ("I pressed Send on one message. Whether it arrived, I can't see.", "I pressed Send on 12 messages. Whether they arrived, I can't see."),
             "es": ("He pulsado Enviar en un mensaje. Si ha llegado, no puedo verlo.", "He pulsado Enviar en 12 mensajes. Si han llegado, no puedo verlo."),
             "de": ("Ich habe bei einer Nachricht auf Senden gedrückt. Ob sie angekommen ist, sehe ich nicht.",
                    "Ich habe bei 12 Nachrichten auf Senden gedrückt. Ob sie angekommen sind, sehe ich nicht.")},
    "ask": {"fr": ("J'ai appuyé sur un bouton qui paie, publie ou supprime : vérifie-le toi-même.",
                   "J'ai appuyé sur 12 boutons qui paient, publient ou suppriment : vérifie-les toi-même."),
            "en": ("I pressed a button that pays, publishes or deletes: check it yourself.", "I pressed 12 buttons that pay, publish or delete: check them yourself."),
            "es": ("He pulsado un botón que paga, publica o borra: compruébalo tú.", "He pulsado 12 botones que pagan, publican o borran: compruébalos tú."),
            "de": ("Ich habe einen Knopf gedrückt, der bezahlt, veröffentlicht oder löscht: Schau bitte selbst nach.",
                   "Ich habe 12 Knöpfe gedrückt, die bezahlen, veröffentlichen oder löschen: Schau bitte selbst nach.")},
    "box": {"fr": ("J'ai changé une chose.", "J'ai changé 12 choses."), "en": ("I changed one thing.", "I changed 12 things."),
            "es": ("He cambiado una cosa.", "He cambiado 12 cosas."), "de": ("Ich habe eine Sache geändert.", "Ich habe 12 Sachen geändert.")},
    "not": {"fr": ("Il y a une chose que je n'ai pas faite.", "Il y a 12 choses que je n'ai pas faites."),
            "en": ("There's one thing I didn't do.", "There are 12 things I didn't do."),
            "es": ("Hay una cosa que no he hecho.", "Hay 12 cosas que no he hecho."), "de": ("Eine Sache habe ich nicht gemacht.", "12 Sachen habe ich nicht gemacht.")},
    "press": {"fr": ("Il y a un geste que je n'ai pas pu vérifier.", "Il y a 12 gestes que je n'ai pas pu vérifier."),
              "en": ("There's one step I couldn't check.", "There are 12 steps I couldn't check."),
              "es": ("Hay un paso que no he podido comprobar.", "Hay 12 pasos que no he podido comprobar."),
              "de": ("Einen Schritt konnte ich nicht prüfen.", "12 Schritte konnte ich nicht prüfen.")},
}
END = {"fr": "Tout est écrit là, depuis 10 h 42.", "en": "It's all written here, since 10:42.", "es": "Está todo escrito aquí, desde las 10:42.",
       "de": "Hier steht alles, seit 10:42."}


def one(did, what, n):
    """One gesture of that kind, on a thing of its own."""
    window = lambda value, held="": {"app": "Notes", "window": "W", "controls": [{"kind": "case", "id": n, "name": f"n{n}", "value": value},  # noqa: E731
                                                                               {"kind": "champ", "id": "field", "name": "Message", "value": held}]}
    gesture = {"send": {"do": "click", "on": 0, "send": {"to": "", "text": f"m{n}"}}, "ask": {"do": "click", "on": 0, "ask": "yes"},
               "box": {"do": "click", "on": 0}, "not": {"do": "click", "on": 0, "not": "stopped"}, "press": {"do": "click", "on": 0}}[what]
    did.note(gesture, window("off", f"m{n}"), window("on" if what == "box" else "off"))


@pytest.mark.parametrize("lang", LANGS)
def test_one_and_several_and_all_of_them_in_their_order(lang):
    for what, said in SAID.items():
        for n, sentence in zip((1, 12), said[lang]):
            did = Did(Clock(hour("10:42")))
            for k in range(n):
                one(did, what, k)
            assert did.answer(lang)["text"] == f"{sentence} {END[lang]}"
    did = Did(Clock(hour("10:42")))
    for k, what in enumerate(reversed(SAID)):
        one(did, what, k)
    assert did.answer(lang, working=True)["text"].startswith(" ".join([*(said[lang][0] for said in SAID.values()), END[lang]]))


# ── What was sent ────────────────────────────────────────────────────────────

def chat(field="", *shown, window="Léa"):
    return {"app": "Messages", "window": window, "controls": [{"kind": "champ", "id": "m", "name": "Message", "value": field},
                                                            {"kind": "bouton", "id": "s", "name": "Envoyer"},
                                                            *({"kind": "texte", "id": f"t{i}", "name": t} for i, t in enumerate(shown))]}


def sent(before, after, text="J'arrive", then=()):
    did = Did(Clock(hour("10:42")))
    did.note({"do": "click", "on": 1, "send": {"to": "Léa", "text": text}}, before, after)
    did.again()
    for reading in then:
        did.look(reading)
    heads = [group[0] for group in did.answer("fr")["lines"]]
    assert heads in (["J'ai appuyé sur Envoyer"], ["Pas vérifié"])
    return heads == ["J'ai appuyé sur Envoyer"]


@pytest.mark.parametrize("words", [
    "Non distribué", "Échec de l'envoi", "Brouillon", "Le message n'a pas pu être envoyé", "Non envoyée", "Not Delivered", "Message not sent", "Failed to send",
    "Couldn’t send", "Draft", "No enviado", "No se ha podido enviar", "Borrador", "Nicht gesendet", "Nicht zugestellt", "Senden fehlgeschlagen", "Entwurf",
    "J'arrive, non distribué"])
def test_a_word_of_failure_that_comes_with_the_message(words):
    assert not sent(chat("J'arrive"), chat("", "J'arrive", words))
    assert not sent(chat("J'arrive"), chat("", "J'arrive"), then=[chat("", "J'arrive", words)])
    assert not sent(chat("J'arrive", words), chat("", words, "J'arrive", words)), "one more than before"
    assert sent(chat("J'arrive", words), chat("", words, "J'arrive")), "it was there before"


@pytest.mark.parametrize("words", ["Brouillons", "Drafts (3)", "Entwürfe", "Distribué", "Envoyé à 10:42", "Delivered", "Zugestellt", "Enviado"])
def test_words_that_say_nothing_of_a_failure(words):
    assert sent(chat("J'arrive"), chat("", "J'arrive", words))


def test_a_message_is_in_its_field_even_read_in_part_or_with_more_around():
    long = "Je serai là vers dix heures, avec les photos du marché et de quoi goûter ensemble."
    assert not sent(chat(long), chat(long[:48]), long)
    assert not sent(chat("ok Paul"), chat("ok Paul"), "ok")
    assert sent(chat("ok"), chat("look"), "ok"), "another word"


def test_a_send_is_not_checked_until_something_was_read():
    assert not sent(chat("J'arrive"), None)
    assert not sent(chat("J'arrive"), {"app": "Finder", "window": "Photos", "controls": []})
    assert sent(chat("J'arrive"), None, then=[chat("", "J'arrive")])
    assert sent(chat("J'arrive"), chat("", window="Nouveau titre")), "its very field, empty"
    inbox = {"app": "Messages", "window": "Reçus", "controls": [{"kind": "champ", "id": "r", "name": "Rechercher", "value": ""}]}
    assert not sent(chat("J'arrive"), inbox), "nobody read that the window of the message is no longer there"
    assert sent(chat("J'arrive"), {**inbox, "closed": True})
    assert not sent(chat("J'arrive"), None, then=[{**inbox, "closed": True}]), "another window was closed since"
    assert not sent(chat("J'arrive"), None, then=[{**inbox, "window": "Léa", "closed": True}]), "and this one says nothing of the sending"
    assert not sent(chat("J'arrive"), None, then=[chat("", window="Reçus")]), "that window may have been there all along"
    assert sent(chat("J'arrive"), chat("", "J'arrive"), then=[chat("", "Non distribué", window="Paul")]), "another conversation"


def test_the_person_a_message_goes_to_was_read_on_the_screen():
    did = Did(Clock(hour("10:42")))
    did.note({"do": "click", "on": 1, "send": {"to": "Madame Durand", "text": "J'arrive"}}, chat("J'arrive"), chat("", "J'arrive"))
    assert did.answer("fr")["lines"] == [["J'ai appuyé sur Envoyer", "« J'arrive » · Messages"]]


# ── How long it is kept, and what is read again ──────────────────────────────

def test_the_hour_said_is_one_since_which_everything_is_listed():
    clock = Clock(hour("10:00"))
    did = Did(clock)
    one(did, "box", 1)
    clock.now = hour("10:30")
    one(did, "press", 2)
    clock.now = hour("10:50")
    one(did, "box", 3)
    clock.now = hour("11:10")   # the first is gone
    assert did.answer("fr") == {"text": "J'ai changé une chose. Il y a un geste que je n'ai pas pu vérifier. Tout est écrit là, depuis 10 h 10.",
                                "lines": [["Changé", "« n3 » : désactivé → activé · Notes, W (lu à 10 h 50)"],
                                          ["Pas vérifié", "Appuyé, sans rien pouvoir lire de plus : « n2 »"]]}
    clock.now += KEEP
    assert did.answer("fr")["lines"] == [] and not did.rows


def test_a_change_begun_more_than_an_hour_ago_does_not_stand_for_what_is_forgotten():
    clock = Clock(hour("10:00"))
    did = Did(clock)
    field = lambda value: {"app": "Notes", "window": "W", "controls": [{"kind": "champ", "id": 1, "name": "Titre", "value": value}]}  # noqa: E731
    did.note({"do": "type_text", "on": 0, "text": "b"}, field("a"), field("b"))
    clock.now = hour("10:05")
    one(did, "box", 2)
    clock.now = hour("10:50")
    did.note({"do": "type_text", "on": 0, "text": "c"}, field("b"), field("c"))
    clock.now = hour("11:20")
    assert did.answer("fr") == {"text": "J'ai changé une chose. Tout est écrit là, depuis 10 h 20.",
                                "lines": [["Changé", "« Titre » : « a » → « c » · Notes, W (lu à 10 h 50)"]]}


def test_an_undo_outlives_the_change_it_may_have_undone():
    clock = Clock(hour("10:00"))
    did = Did(clock)
    on = {"app": "Notes", "window": "W", "controls": [{"kind": "case", "id": 1, "name": "n1", "value": "on"}]}
    one(did, "box", 1)
    clock.now = hour("10:50")
    did.note({"do": "press_keys", "keys": "cmd+z"}, on, on)
    assert did.answer("en")["lines"] == [["Not checked", "“n1”: off → on, then undone or closed · Notes, W", "Pressed, with nothing more to read: “cmd+z”"]]
    clock.now = hour("11:05")   # the change is more than an hour old
    assert did.answer("en")["lines"] == [["Not checked", "Pressed, with nothing more to read: “cmd+z”"]]


def test_no_more_than_two_hundred_rows_and_the_hour_follows():
    clock = Clock(hour("10:00"))
    did = Did(clock)
    for n in range(ROWS + 30):
        clock.now += 10
        one(did, "box", n)
    assert len(did.rows) == ROWS
    assert did.answer("en")["text"] == "I changed 200 things. It's all written here, since 10:05."   # the last one dropped was at 10:05


def test_what_is_read_again_three_windows_and_the_sound():
    did = Did(Clock(hour("10:42")))
    box = lambda window, value: {"app": "Notes", "window": window, "controls": [{"kind": "case", "id": window, "name": "n", "value": value}]}  # noqa: E731
    sound = lambda value: {"app": "", "window": "", "controls": [{"kind": "son", "id": "son", "value": value}]}  # noqa: E731
    did.note({"do": "sound", "on": 0}, sound("40"), sound("30"))
    for window in "abcd":
        did.note({"do": "click", "on": 0}, box(window, "off"), box(window, "on"))
    did.note({"do": "click", "on": 0, "not": "protected"}, box("coffre", "off"))
    did.note({"do": "click", "on": 0}, box("rien", "off"), box("rien", "off"))
    assert did.again() == [("Notes", "d"), ("Notes", "c"), ("Notes", "b"), ("", "")]
    did = Did(Clock(hour("10:42")))
    did.note({"do": "click", "on": 1, "send": {"to": "", "text": "J'arrive"}}, chat("J'arrive"), None)
    for window in "abcd":
        did.note({"do": "click", "on": 0}, box(window, "off"), box(window, "on"))
    assert did.again() == [("Messages", "Léa"), ("Notes", "d"), ("Notes", "c")], "a sending nothing proves yet comes before what was read"
    assert Did(Clock()).again() == []


def test_a_line_is_only_free_of_its_hour_when_it_was_read_for_this_very_question():
    did = Did(Clock(hour("10:42")))
    one(did, "box", 1)
    seen = {"app": "Notes", "window": "W", "controls": [{"kind": "case", "id": 1, "name": "n1", "value": "on"}]}
    did.again()
    did.look(seen)
    assert "lu à" not in did.answer("fr")["lines"][0][1]
    assert "(lu à 10 h 42)" in did.answer("fr")["lines"][0][1]


def test_a_long_table_without_ids_does_not_slow_the_gestures():
    def stock(written):
        rows = [({"kind": "texte", "name": f"Article {n}", "at": [20, 100 + 26 * n, 200, 20]},
                 {"kind": "champ", "name": "Quantité", "at": [300, 100 + 26 * n, 60, 20], "value": written.get(n, "1")}) for n in range(100)]
        return {"app": "stock", "window": "Inventaire", "controls": [c for row in rows for c in row]}
    did, readings = Did(Clock(hour("10:42"))), [stock({k: str(k + 2) for k in range(n)}) for n in range(101)]
    start = time.perf_counter()
    for n in range(100):
        did.note({"do": "type_text", "on": 2 * n + 1, "text": str(n + 2)}, readings[n], readings[n + 1])
    did.again()
    did.look(readings[100])
    lines = did.answer("fr")["lines"]
    assert time.perf_counter() - start < 5   # half a minute when the whole window was gone through for each row; well under a second now
    assert lines[0][1] == "« Quantité » (« Article 0 ») : « 1 » → « 2 » · stock, Inventaire" and len(lines[0]) == 101


# ── Five thousand invented sessions ──────────────────────────────────────────

class World:
    """Two windows whose truth is known, with names that are shared or missing. "mac": every control is known for itself. "bare": its
    values are read, but nothing says which control it is. "pc": what Windows and Linux give."""

    def __init__(self, rng, how):
        self.rng, self.how, self.windows, self.late, self.typing = rng, how, {}, [], None
        self.echoes = rng.random() < .5
        for app, title in (("Préau", "Élèves"), ("Atelier", "Stock")):
            rows = []
            for n in range(5):
                beside, label = rng.choice(["", "", f"L{n}", f"L{n}", f"L{n}"]), rng.choice(["", "", f"R{n}"])   # far on the left; just on the right of the box
                for kind, names in (("case", ["Actif", "Actif", ""]), ("champ", ["Quantité", "Quantité", ""])):
                    value = rng.choice(["on", "off"]) if kind == "case" else rng.choice(["", f"{app[0]}{n}"])
                    rows.append({"key": (app, n, kind), "row": n, "beside": beside, "label": label, "kind": kind, "name": rng.choice(names), "value": value})
            files = [{"key": (app, n, "file"), "row": n, "beside": "", "label": "", "kind": "file", "name": "", "value": f"{app[0]}_{n}.jpg"} for n in range(3)]
            self.windows[app] = {"title": title, "rows": rows + files, "top": 0, "open": True, "field": "", "name": rng.choice(["Message", ""]), "thread": [], "undo": [], "secret": rng.choice(["Mot de passe", ""])}
        self.first = {c["key"]: c["value"] for w in self.windows.values() for c in w["rows"]}
        self.had = {key: {value} for key, value in self.first.items()}
        self.wrote = {key: set() for key in self.first}   # what a field showed, taken or not

    def set(self, control, value):
        control["value"] = value
        self.had[control["key"]].add(value)

    def shown(self, app):
        return [c for c in self.windows[app]["rows"] if c["kind"] == "file" or 0 <= c["row"] - self.windows[app]["top"] < 3]

    def read(self, app):
        """The window as the hands would read it, and where each control is in that list."""
        window = self.windows[app]
        if not window["open"]:
            return None, {}
        controls, place, told = [], {}, set()

        def add(key, kind, name, box, value=None, **more):
            control = {"kind": kind, "name": name, "at": box, **more}
            if self.how == "mac":
                control["id"] = f"{app} {key}"
            if value is not None and self.how != "pc":
                control["value"] = value
            if value and kind == "champ" and not name and (self.how == "pc" or self.echoes):   # its text is all the name it has
                control["name"] = value
            place[key] = len(controls)
            controls.append(control)
        for c in self.shown(app):
            y = 100 + 40 * (c["row"] - window["top"])
            if c["kind"] == "file":
                writing = self.typing and self.typing[0] == c["key"]
                text = self.typing[1] if writing else c["value"]
                if self.how == "mac" or writing:
                    add(c["key"], "champ", "", [20, 400 + 30 * c["row"], 200, 20], text, **({} if self.how == "pc" else {"keyboard": bool(writing)}))
                else:
                    add(c["key"], "ligne", text, [20, 400 + 30 * c["row"], 200, 20])
                continue
            for key, x in (("beside", 20), ("label", 266)):
                if c[key] and c[key] not in told:
                    told.add(c[key])
                    add((key, c["row"]), "texte", c[key], [x, y, 60, 20])
            add(c["key"], c["kind"], c["name"], [200 if c["kind"] == "case" else 400, y, 60, 20], c["value"])
        add("field", "champ", window["name"], [20, 600, 300, 20], window["field"])
        add("secret", "champ", window["secret"], [20, 640, 300, 20])
        for n, name in enumerate(("Envoyer", "Suivant")):
            add(name, "bouton", name, [400, 600 + 40 * n, 60, 20])
        for n, text in enumerate(window["thread"][-4:]):
            add(("fil", n), "texte", text, [20, 700 + 40 * n, 200, 20])
        return {"app": app, "window": window["title"], "controls": controls}, place


def session(rng, how, gestures=20):
    clock, world = Clock(hour("9:00")), World(rng, how)
    did, sends, refused = Did(clock), {}, []
    for i in range(gestures):
        clock.now += rng.uniform(2, 60)
        for do in world.late:
            do()
        world.late = []
        app = rng.choice(list(world.windows))
        window = world.windows[app]
        if not window["open"]:
            continue
        before, place = world.read(app)
        note = lambda gesture: did.note(gesture, before, world.read(app)[0])  # noqa: E731
        what, luck = rng.random(), rng.random()
        if what < .5:   # a box or a field
            control = rng.choice([c for c in world.shown(app) if c["kind"] != "file"])
            old, on = control["value"], place[control["key"]]
            new = {"on": "off", "off": "on"}[old] if control["kind"] == "case" else f"v{i}"
            gesture = {"do": "click", "on": on} if control["kind"] == "case" else {"do": "type_text", "on": on, "text": new}
            if luck < .12:
                did.note({**gesture, "not": "stopped"}, before)
                refused = [r for r in refused if r != control["key"] or control["kind"] == "champ"] + [control["key"]]
                continue
            if control["kind"] == "champ":
                world.wrote[control["key"]].add(new)
            if control["kind"] == "case":   # clicked after all; another text in a field is another thing
                refused = [r for r in refused if r != control["key"]]
            if luck > .27:   # else it went nowhere
                world.set(control, new)
                window["undo"].append((control, old))
            else:
                old = new = control["value"]
            back = (lambda c=control, o=old: world.set(c, o)) if new != old else lambda: None
            if luck > .9:
                world.late.append(back)   # put back a moment later
            note(gesture)
            if control["kind"] == "champ" and rng.random() < .4:
                before, place = world.read(app)
                if luck > .85:
                    back()   # refused at once
                note({"do": "press_keys", "keys": "return"})
        elif what < .62:   # a file renamed: written, then Return
            control = rng.choice([c for c in world.shown(app) if c["kind"] == "file"])
            old, taken = control["value"], [c["value"] for c in window["rows"] if c["kind"] == "file" and c is not control]
            new = rng.choice(taken) if luck < .15 else f"n{i}.jpg"
            did.note({"do": "click", "on": place[control["key"]]}, before, before)
            world.typing = (control["key"], old)
            opened, place = world.read(app)
            did.note({"do": "press_keys", "keys": "return"}, before, opened)
            world.typing = (control["key"], new)
            world.wrote[control["key"]].update((new, new[:-4]))
            typed = world.read(app)[0]
            did.note({"do": "type_text", "on": place[control["key"]], "text": new[:-4]}, opened, typed if how != "pc" else None)
            if .15 <= luck < .3 or luck < .15 and rng.random() < .5:   # still being written, with a word that it is taken
                did.note({"do": "press_keys", "keys": "return"}, typed, world.read(app)[0])
                world.typing = None
            else:
                world.typing = None
                if luck >= .3:
                    world.set(control, new)
                    window["undo"].append((control, old))
                    if luck > .9:
                        world.late.append(lambda c=control, o=old: world.set(c, o))
                did.note({"do": "press_keys", "keys": "return"}, typed, world.read(app)[0])
        elif what < .74:   # a message
            if window["field"]:
                continue
            text, typed = f"l’m{i}", f"l'm{i}"   # the system turns the quotes round
            window["field"] = text
            full, place = world.read(app)
            if rng.random() < .5:
                did.note({"do": "type_text", "on": place["field"], "text": typed}, before, full)
            fate = "stays" if luck < .2 else "fails" if luck < .4 else "fails later" if luck < .55 else "asks" if luck < .7 else "gone"
            send, after = {"do": "click", "on": place["Envoyer"], "ask": "count", "send": {"to": "", "text": typed}}, None
            if fate == "asks":   # a question comes, and the message stays where it is
                after = {"app": app, "window": "", "controls": [{"kind": "texte", "name": "Envoyer sans objet ?"}, {"kind": "bouton", "name": "Oui"}]}
            elif fate != "stays":
                window["field"] = ""
                window["thread"] += [text] + ["Non distribué"] * (fate == "fails")
                if fate == "fails later":
                    world.late.append(lambda w=window: w["thread"].append("Non distribué"))
            did.note(send, full, after or world.read(app)[0])
            sends[text] = (app, fate)
            window["field"] = text if fate == "asks" else ""
        elif what < .84:   # undo, by Talaria
            if window["undo"]:
                control, old = window["undo"].pop()
                undo = lambda c=control, o=old: world.set(c, o)  # noqa: E731
                world.late.append(undo) if luck < .3 else undo()
            note({"do": "press_keys", "keys": "cmd+z"})
        elif what < .87:   # a password; at times the reading still gives the keyboard to the field before
            if luck < .5:
                before["controls"][place["field"]]["keyboard"] = True
                note({"do": "type_text", "text": f"s3cret{i}"})
            else:
                note({"do": "type_text", "on": place["secret"], "text": f"s3cret{i}"})
        elif what < .92:
            window["top"] = rng.choice([0, 1, 2])
            note({"do": "scroll"})
        elif what < .94:
            window["open"] = False
            did.note({"do": "press_keys", "keys": "cmd+w"}, before)
        else:
            note({"do": "click", "on": place["Suivant"]})
        if rng.random() < .3 and window["open"]:
            did.look(world.read(app)[0])
    clock.now += 5
    for do in world.late:
        do()
    for app, _ in did.again():
        if world.windows[app]["open"]:
            did.look(world.read(app)[0])
    return world, did.answer("fr"), sends, refused


def paired(left, right, fits):
    """Each of `left` with one of `right` of its own: the ones left alone."""
    owner = {}

    def place(i, tried):
        for j in range(len(right)):
            if j not in tried and fits(left[i], right[j]):
                tried.add(j)
                if j not in owner or place(owner[j], tried):
                    owner[j] = i
                    return True
        return False
    return [left[i] for i in range(len(left)) if not place(i, set())]


def labels(control):
    """What a line may call it."""
    names = [control["name"]] if control["name"] else [t for t in (control["label"], control["beside"] if control["kind"] != "case" else "") if t]
    return ["« ? »", *(f"« {name} »" for name in names), *(f"« {name} » (« {t} »)" for name in names for t in (control["beside"], control["label"]) if t and t != name)]


def says(control, old, new):
    """Every way of writing that it went from one value to the other."""
    if control["kind"] == "case":
        return [f"{label} : {'' if old == 'on' else 'dés'}activé → {'' if new == 'on' else 'dés'}activé" for label in labels(control)]
    if old and new:
        return [f"« {old} » → « {new} »", *(f"{label} : « {old} » → « {new} »" for label in labels(control))]
    bare = f"Écrit : « {new} »" if new else f"Effacé : « {old} »"
    return [bare, *(f"{bare} ({label.replace(' (', ', ').replace('»)', '»')})" for label in labels(control))]


def judged(world, how, control, line):
    """What a line says of this control: "true", "past" when it gives its hour, "doubt", or None when it speaks of another."""
    app, first, had, now = control["key"][0], world.first[control["key"]], world.had[control["key"]], control["value"]
    line, _, read = line.partition(" (lu à ")
    if not line.endswith(place := f" · {app}, {world.windows[app]['title']}"):
        return None
    line = line[:-len(place)]
    olds = {first} if how == "mac" else {*had, *([""] if how == "pc" and control["kind"] == "champ" else [])}
    for old in olds:
        for new in had | world.wrote[control["key"]]:
            for text in says(control, old, new):
                if line == text and (new == now or read and new in had):
                    return "past" if read else "true"
                if line.startswith((text + ", ", text + " : écrit")):
                    known = line.partition("mais maintenant c'est « ")[2][:-2]
                    if line.endswith("mais maintenant c'est vide"):
                        return "doubt" if read or not now else None
                    return "doubt" if read or not known or known == {"on": "activé", "off": "désactivé"}.get(now, now) else None
    # On Windows and Linux a field with no name is called by its text.
    own = [label for text in had | world.wrote[control["key"]] if control["kind"] != "case" for label in labels({**control, "name": text})]
    for label in [*labels(control), *own]:
        if line.startswith(f"{label} : changé, puis remis comme avant, "):
            return "doubt"
        if line == f"{label} : écrit, mais je n'ai pas pu le relire":
            return "doubt"
        if line == f"{label} : changé, puis remis comme avant":
            return "true" if now in olds else "past" if read else None
    return None


@pytest.mark.parametrize("how, sessions", [("mac", 2500), ("bare", 1250), ("pc", 1250)])
def test_invented_sessions_no_false_line_and_no_change_left_out(how, sessions):
    totals = {}
    for seed in range(sessions):
        world, said, sends, refused = session(random.Random(f"{how} {seed}"), how)
        groups = {group[0]: group[1:] for group in said["lines"]}
        for head, lines in groups.items():
            totals[head] = totals.get(head, 0) + len(lines)
        why = f"{how} {seed}\n" + json.dumps(said, ensure_ascii=False, indent=1)
        controls = [c for w in world.windows.values() for c in w["rows"]]
        changed, doubts = groups.get("Changé", []), groups.get("Pas vérifié", [])
        # On the Mac a control is known for itself: it has one line. Elsewhere it may have two, each of them true.
        true = lambda line, control: judged(world, how, control, line) in ("true", "past")  # noqa: E731
        false = paired(changed, controls, true) if how == "mac" else [line for line in changed if not any(true(line, c) for c in controls)]
        assert not false, f"false: {false}\n{why}"
        assert "s3cret" not in json.dumps(said), why
        own = [line for line in doubts if not line.startswith(("Appuyé", "« l’m", "« Message »", "« Mot de passe »", "« ? » · ", "« ? », "))]
        false = [line for line in own if not any(judged(world, how, c, line) for c in controls)]
        assert not false, f"of nothing: {false}\n{why}"

        folded = "".join(line for line in doubts if line.startswith("Appuyé")).partition(" : ")[2]
        presses = [name for part in folded.split(", ") if part for name, _, n in [part.partition(" ×")] for _ in range(int(n or 1))]
        moved = [c for c in controls if c["value"] != world.first[c["key"]]]
        left_out = paired(moved, changed + own + presses, lambda c, line: line in labels(c) or judged(world, how, c, line) is not None)
        assert not left_out, f"left out: {left_out}\n{why}"

        counted = [int(n) for n in "".join(c if c.isdigit() else " " for c in said["text"].replace(" un", " 1").rpartition("depuis")[0]).split()]
        backs = [line for line in changed if " : changé, puis" in line]
        assert counted == [n for n in (len(groups.get("J'ai appuyé sur Envoyer", [])), len(changed) - len(backs), len(groups.get("Pas fait", [])),
                                       len(doubts) - bool(presses) + len(presses)) if n], f"counts\n{why}"

        for text, (app, fate) in sends.items():
            gone, doubt = (sum(line.startswith((f"« {text} » · ", f"« {text} », ")) for line in groups.get(head, [])) for head in ("J'ai appuyé sur Envoyer", "Pas vérifié"))
            unread = sum(line.startswith(("« ? » · ", "« ? », ")) for line in doubts)
            assert gone + doubt == 1 or gone + doubt == 0 < unread and how == "pc", f"{text}\n{why}"
            if how == "pc" and not doubt and not gone:   # its words were read nowhere
                continue
            if fate in ("stays", "fails", "asks") or fate == "fails later" and world.windows[app]["open"] and text in world.windows[app]["thread"][-4:]:
                assert doubt, f"{text} {fate}\n{why}"
        lines = len(groups.get("Pas fait", []))
        assert lines == len(refused) if how == "mac" else lines >= len(refused), f"not done: {refused}\n{why}"
    assert len(totals) >= 4 and min(totals.values()) > 100, totals
