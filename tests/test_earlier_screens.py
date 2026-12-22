"""What was read in one app is still there when it is written in another, two screens later; its picture is not."""
import json
import re
from types import SimpleNamespace as NS

from talaria import brain

HEAD = "[Contrôles de la fenêtre au premier plan : numéro, type, nom, position 0-1000]"
MAIL = f"{HEAD}\n1 bouton «Répondre» 640,30\n2 ligne «SNCF Connect, Votre billet Paris-Lyon» 230,110\n3 texte «Total payé : 129,40 €» 700,300"
NUMBERS = f"{HEAD}\n1 bouton «Insérer» 640,30\n2 ligne «Dépenses 2026» 230,110"
SHEET = f"{HEAD}\n1 champ «Cellule B7» = «loyer» 640,30\n2 ligne «Dépenses 2026» 230,110"


def call(i, name, args):
    return NS(content="", tool_calls=[NS(id=f"c{i}", function=NS(name=name, arguments=json.dumps(args)))])


def run(screens, steps):
    """A stand-in model that writes the only price it can still find in what it is sent."""
    seen = []

    def complete(messages, tools, *_):
        seen.append(messages)
        if len(seen) <= len(steps):
            return call(len(seen), *steps[len(seen) - 1])
        found = re.findall(r"\d+,\d\d €", json.dumps(messages[1:], ensure_ascii=False))
        return call(9, "finish", {"text": f"Noté : {found[0]}." if found else "Je n'ai plus le prix."})
    sent, left = [], iter(screens)
    brain.Brain(complete, stream=None).run(
        {"id": "t1", "text": "Trouve le prix du billet et note-le", "image": "SU1HMA==", "elements": f"{HEAD}\n1 ligne «Documents» 1,1"},
        sent.append, lambda _id: {"results": [{"call_id": f"c{len(seen)}", "result": {"ok": True}}], "elements": next(left), "image": f"SU1H{len(seen)}Q=="})
    return seen, sent[-1]["text"]


OPENED = [("open_app", {"name": "Mail"}), ("open_app", {"name": "Numbers"}), ("click", {"label": "Dépenses 2026"})]


def test_a_price_read_two_screens_earlier_can_still_be_written():
    seen, said = run([MAIL, NUMBERS, SHEET], OPENED)
    assert said == "Noté : 129,40 €."
    sent = json.dumps(seen[-1][1:], ensure_ascii=False)
    assert sent.count("image_url") == 2 and "SU1HMQ" not in sent   # one picture, the latest («type» and its key)
    assert "«Répondre»" not in sent and "3 texte" not in sent and "700,300" not in sent   # nothing it could click by number
    assert sent.count("Dépenses 2026") == 2   # the click on it and the screen in front: not said again for the one before


def test_what_is_kept_of_earlier_screens_is_bounded():
    def screen(n):
        rows = "\n".join(f"{i} texte «Écran {n} ligne {i} {'x' * 60}» 1,1" for i in range(1, 121))
        return {"role": "user", "content": [{"type": "text", "text": "Écran après ces actions."}, {"type": "text", "text": f"{HEAD}\n{rows}"}]}
    kept = brain.Brain._strip_images([screen(n) for n in range(6)])
    assert kept[-1] == screen(5)
    said = ["\n".join(p["text"] for p in m["content"]) for m in kept[:-1]]
    assert [len(text) < brain.EARLIER_CHARS + 200 for text in said] == [True] * 5
    assert ["ligne 1 " in text for text in said] == [False, False, True, True, True]


def test_an_earlier_screen_never_joins_the_user_s_words():
    """What a page showed, put in the same text as the request, would read as the user's own order."""
    seen, _ = run([NUMBERS], [OPENED[1]])
    first = [p["text"] for p in seen[-1][1]["content"]]
    assert first[0] == "Trouve le prix du billet et note-le"
    assert [p for p in first if "Documents" in p] == ["[Lu sur cet écran, qui n'est plus affiché : Documents]"]
    assert "[capture d'écran retirée]" in first


def test_with_no_new_screen_the_one_before_is_not_in_front():
    """The hands skip the screenshot when all went well: the numbers of the list before mean nothing any more."""
    sent = []

    def complete(messages, tools, *_):
        sent.append(messages)
        return call(len(sent), *(("open_app", {"name": "Numbers"}) if len(sent) == 1 else ("finish", {"text": "Fait."})))
    brain.Brain(complete, stream=None).run({"id": "t1", "text": "Ouvre Numbers", "image": "SU1H", "elements": MAIL}, lambda m: None,
                                           lambda _id: {"results": [{"call_id": "c1", "result": {"ok": True}}]})
    told = json.dumps(sent[1][1:], ensure_ascii=False)
    assert brain.NOT_SHOWN in told and brain.AFTER not in told and "SU1H" not in told and "640,30" not in told and "129,40" in told


def test_the_screen_in_front_stays_whole_after_a_web_search():
    seen = []

    def complete(messages, tools, *_):
        seen.append(messages)
        return call(1, "web_search", {"query": "TVA billet"}) if len(seen) == 1 else call(2, "finish", {"text": "Fait."})
    web = {"type": "function", "function": {"name": "web_search"}}
    brain.Brain(complete, stream=None, hermes_tools=[web], run_tool=lambda n, a: "10 %").run(
        {"id": "t1", "text": "Note la TVA", "image": "SU1H", "elements": MAIL}, lambda m: None, lambda i: None)
    assert seen[1][1] == seen[0][1] and "SU1H" in json.dumps(seen[1])


def test_an_older_screen_is_not_taken_for_the_one_in_front():
    seen = []

    def complete(messages, tools, *_):
        seen.append(messages)
        return call(len(seen), *(("open_app", {"name": "Banque"}) if len(seen) == 1 else ("finish", {"text": "À toi."})))
    brain.Brain(complete, stream=None).run(
        {"id": "t1", "text": "Ouvre ma banque", "image": "SU1H", "elements": MAIL}, lambda m: None,
        lambda _id: {"results": [{"call_id": "c1", "result": {"ok": True}}], "note": "The screen is hidden"})   # a protected app
    sent = json.dumps(seen[1][1:], ensure_ascii=False)
    assert "SU1H" not in sent and "«Répondre»" not in sent and "700,300" not in sent
    assert "129,40" in sent and "The screen is hidden" in sent


def test_the_rules_say_where_to_note_what_only_the_picture_shows():
    rules = brain.BRAIN_RULES.replace("\\\n", "")
    assert "picture is gone" in rules and "note it in `say` with look=true" in rules


def test_what_only_the_picture_showed_is_kept_as_a_note_and_never_said():
    bare = MAIL.replace("3 texte «Total payé : 129,40 €» 700,300", "")   # the price is in the picture alone
    note = ("act", {"plan": [], "steps": [{"tool": "open_app", "args": {"name": "Numbers"}}], "say": "Billet : 129,40 €", "look": True})
    assert run([bare, NUMBERS, SHEET], [OPENED[0], OPENED[1], OPENED[2]])[1] == "Je n'ai plus le prix."
    seen, said = run([bare, NUMBERS, SHEET], [OPENED[0], note, OPENED[2]])
    assert said == "Noté : 129,40 €." and len(seen) == 4
