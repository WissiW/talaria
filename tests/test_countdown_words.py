"""Before a send, the question says what leaves and to whom: what was typed, and what the screen shows."""
import json
import re

import pytest

from talaria import live, live_rtc
from talaria.driver import Driver, parse_capture
from talaria.safety import Policy

SLACK = """capture mode=ax 1000x500 app=Slack window='Paul Martin (DM) - Slack'
  #1 AXTextField 'Message Paul Martin' @ (300, 400, 300, 30)
  #2 AXButton 'Envoyer' @ (900, 450, 80, 40)
"""
WHATSAPP = """capture mode=ax 1000x500 app=WhatsApp.exe window='WhatsApp'
  #3 AXRow 'Paul Martin, hier, à demain' @ (10, 100, 200, 40)
  #4 AXHeading 'Famille' @ (300, 10, 300, 30)
  #1 AXTextField 'Écrire à Famille' @ (300, 400, 300, 30)
  #2 AXButton 'Envoyer' @ (900, 450, 80, 40)
"""
WORD = """capture mode=ax 1000x500 app=WINWORD.EXE window='Rapport.docx - Word'
  #1 AXTextArea 'Page 1' @ (300, 400, 300, 30)
"""
GMAIL = SLACK.replace("app=Slack window='Paul Martin (DM) - Slack'",
                      "app=chrome.exe window='Boîte de réception (12) - sarah@exemple.fr - Gmail - Google Chrome'").replace("Message Paul Martin", "Corps du message")
TEAM = SLACK.replace("Paul Martin (DM)", "Équipe").replace("Message Paul Martin", "Message Équipe")


def sends(summary, *steps, lang="fr", monkeypatch=None, looks=False, whole=False, **kw):
    """The questions asked while these steps run, a yes to each, a turn each when `looks`. A step None: another request, ten minutes later."""
    shown, clock = [], {"t": 0.0}
    monkeypatch.setenv("TALARIA_LANG", lang)
    d = Driver(lambda a: summary if a["action"] == "capture" else json.dumps({"ok": True}), Policy.from_settings(lambda k, v: v),
               show=lambda m: shown.append(m) or m.get("ask") and d.yes(m["ask"]), sleep=lambda s: clock.__setitem__("t", clock["t"] + s),
               clock=lambda: clock["t"], platform="linux", browser=lambda u: None, **kw)
    d.look()
    for step in steps:
        if step is None:
            clock["t"] += 600
            d.person(None, errand=False)
            continue
        d.run([{"call_id": "c", "name": step[0], "args": step[1]}], lambda: False)
        if looks:
            d.look()
    return [m if whole else m["text"] for m in shown if m["type"] == "countdown" and m.get("ask")]


SEND = ("click", {"element": 2, "label": "Envoyer", "intent": "send", "to": "Paul Martin"})
TEXT = ("type_text", {"element": 1, "text": "ok pour demain"})


@pytest.mark.parametrize("looks", [False, True])
def test_a_send_says_the_words_and_the_person(monkeypatch, looks):
    assert sends(SLACK, TEXT, SEND, monkeypatch=monkeypatch, looks=looks) == ["J'envoie à Paul Martin : « ok pour demain » ?"]


def test_a_person_the_screen_does_not_show_is_not_named(monkeypatch):
    assert sends(TEAM, TEXT, SEND, monkeypatch=monkeypatch) == ["J'envoie dans « Équipe » : « ok pour demain » ?"]


def test_a_name_beside_the_open_conversation_is_not_who_gets_it(monkeypatch):
    assert sends(WHATSAPP, TEXT, SEND, monkeypatch=monkeypatch) == ["J'envoie dans « Écrire à Famille » : « ok pour demain » ?"]
    at_once = ("type_text", {"element": 1, "text": "ok pour demain", "submit": True, "intent": "send", "to": "Paul Martin"})
    assert sends(WHATSAPP, at_once, monkeypatch=monkeypatch) == ["J'envoie dans « Écrire à Famille » : « ok pour demain » ?"]
    assert sends(WHATSAPP, ("type_text", {"text": "ok"}), SEND, monkeypatch=monkeypatch) == ["J'envoie : « ok » ?"]
    web = WHATSAPP.replace("app=WhatsApp.exe window='WhatsApp'", "app=chrome.exe window='WhatsApp - Google Chrome'")
    assert sends(web, TEXT, SEND, monkeypatch=monkeypatch) == ["J'envoie dans « Écrire à Famille » : « ok pour demain » ?"]
    paul = WHATSAPP.replace("Famille", "Paul Martin")
    for steps in ((TEXT, SEND), (at_once,)):
        assert sends(paul, *steps, monkeypatch=monkeypatch) == ["J'envoie à Paul Martin : « ok pour demain » ?"]


def test_a_box_that_names_somebody_else_is_right_whatever_the_title_says(monkeypatch):
    marie = SLACK.replace("Message Paul Martin", "Message à Marie Durand")
    for to in ({"to": "Paul Martin"}, {}):
        send = ("click", {"element": 2, "label": "Envoyer", "intent": "send", **to})
        assert sends(marie, TEXT, send, monkeypatch=monkeypatch) == ["J'envoie dans « Message à Marie Durand » : « ok pour demain » ?"]
    reply = SLACK.replace("Message Paul Martin", "Répondre à Marie Durand")
    assert sends(reply, TEXT, SEND, monkeypatch=monkeypatch) == ["J'envoie dans « Paul Martin (DM) » : « ok pour demain » ?"]
    for box in ("Écrivez un message ici…", "Nachricht eingeben"):
        assert sends(SLACK.replace("Message Paul Martin", box), TEXT, SEND, monkeypatch=monkeypatch) == ["J'envoie à Paul Martin : « ok pour demain » ?"]


def test_where_nobody_knows_which_box_has_the_keyboard_no_name_is_said(monkeypatch):
    two = SLACK + "  #3 AXTextField 'Message à Marie Durand' @ (600, 400, 300, 30)\n"
    key = ("press_keys", {"keys": "return", "intent": "send", "to": "Paul Martin"})
    for summary in (two, SLACK.replace("Message Paul Martin", "Message à Marie Durand")):
        assert "Paul" not in sends(summary, key, monkeypatch=monkeypatch)[0]
        assert sends(summary, ("type_text", {"text": "ok"}), key, monkeypatch=monkeypatch) == ["J'envoie : « ok » ?"]
    assert sends(two, TEXT, key, monkeypatch=monkeypatch) == ["J'envoie à Paul Martin : « ok pour demain » ?"]


def test_words_typed_in_another_conversation_are_not_what_leaves(monkeypatch):
    now, clock = {"is": SLACK}, {"t": 0.0}
    monkeypatch.setenv("TALARIA_LANG", "fr")
    said = []
    d = Driver(lambda a: now["is"] if a["action"] == "capture" else json.dumps({"ok": True}), Policy.from_settings(lambda k, v: v),
               show=said.append, sleep=lambda s: clock.__setitem__("t", clock["t"] + s), clock=lambda: clock["t"], platform="linux", browser=lambda u: None)
    d.look()
    d.run([{"call_id": "a", "name": TEXT[0], "args": TEXT[1]}], lambda: False)
    now["is"] = SLACK.replace("Paul Martin", "Marie Durand")
    d.look()
    d.run([{"call_id": "b", "name": SEND[0], "args": SEND[1]}], lambda: False)
    words = [m["text"] for m in said if m["type"] == "countdown"][-1]
    assert "Paul" not in words and "ok pour demain" not in words and "Marie Durand" in words
    now["is"] = SLACK.replace("window='", "window='(2) ")   # an unread message is no other conversation
    d.look()
    d.run([{"call_id": "c", "name": TEXT[0], "args": TEXT[1]}], lambda: False)
    now["is"] = SLACK
    d.look()
    d.run([{"call_id": "d", "name": SEND[0], "args": SEND[1]}], lambda: False)
    assert [m["text"] for m in said if m["type"] == "countdown"][-1] == "J'envoie à Paul Martin : « ok pour demainok pour demain » ?", "nothing has left: both are in his box"


def test_the_address_field_of_a_mail_says_who_gets_it(monkeypatch):
    assert "Paul" not in sends(GMAIL + "  #3 AXRow 'À : Paul Martin, hier' @ (0, 0, 9, 9)\n", TEXT, SEND, monkeypatch=monkeypatch)[0]
    for field in ("À : Paul Martin", "To: Paul Martin", "Destinataires Paul Martin"):
        assert sends(GMAIL + f"  #3 AXTextField '{field}' @ (0, 0, 9, 9)\n", TEXT, SEND, monkeypatch=monkeypatch) == ["J'envoie à Paul Martin : « ok pour demain » ?"]


def test_the_message_can_be_read_in_the_two_lines_of_the_capsule(monkeypatch):
    long = ("type_text", {"element": 1, "text": "Bonjour Paul, je te confirme le rendez-vous de vendredi à midi"})
    for to in ("Paul Martin", ""):
        said = sends(GMAIL.replace("Corps du message", "Message Paul Martin"), long, ("click", {**SEND[1], "to": to}), monkeypatch=monkeypatch)[0]
        assert "je te confirme" in said[:78], said


def test_a_page_break_is_not_a_send(monkeypatch):
    text = ("type_text", {"element": 1, "text": "Fin du chapitre"})
    assert sends(WORD, text, ("press_keys", {"keys": "cmd+return"}), monkeypatch=monkeypatch) == []   # its three seconds: test_send_yes.py
    assert sends(GMAIL, text, ("press_keys", {"keys": "cmd+return"}), monkeypatch=monkeypatch)[0].startswith("J'envoie dans « Boîte de réception (12)")


def test_the_send_button_alone_and_the_return_key_say_it_too(monkeypatch):
    quiet = ("click", {"element": 2, "label": "Envoyer"})   # the model did not say it sends: the button does
    key = ("press_keys", {"keys": "return", "intent": "send"})
    for step in (quiet, key, ("press_keys", {"keys": "cmd+return"})):
        assert sends(SLACK, TEXT, step, monkeypatch=monkeypatch) == ["J'envoie dans « Paul Martin (DM) » : « ok pour demain » ?"]


def test_one_message_typed_and_sent_at_once_is_asked_once(monkeypatch):
    step = ("type_text", {"element": 1, "text": "ok pour demain", "submit": True, "intent": "send", "to": "Paul Martin"})
    assert sends(SLACK, step, monkeypatch=monkeypatch) == ["J'envoie à Paul Martin : « ok pour demain » ?"]


def test_nothing_typed_by_talaria_the_window_says_what_leaves(monkeypatch):
    mail = SLACK.replace("Paul Martin (DM) - Slack", "Re: Billet - Thunderbird").replace("app=Slack", "app=Thunderbird")
    assert sends(mail, SEND, monkeypatch=monkeypatch) == ["J'envoie : « Re: Billet » ?"]
    assert sends(mail, TEXT, SEND, monkeypatch=monkeypatch) == ["J'envoie à Paul Martin : « ok pour demain » ?"]
    bare = ("click", {"element": 2, "label": "Envoyer", "intent": "send"})
    assert sends(mail, bare, monkeypatch=monkeypatch) == ["J'envoie : « Re: Billet » ?"]
    assert sends(mail.replace(" window='Re: Billet - Thunderbird'", ""), bare, monkeypatch=monkeypatch) == ["Je clique sur « Envoyer » ?"]


def test_a_message_typed_as_a_send_then_sent_is_asked_once(monkeypatch):
    typed = ("type_text", {"element": 1, "text": "ok pour demain", "intent": "send"})
    said = "J'envoie dans « Paul Martin (DM) » : « ok pour demain » ?"
    assert sends(SLACK, typed, ("click", {"element": 2, "label": "Envoyer"}), monkeypatch=monkeypatch) == [said]


def test_words_already_sent_or_searched_are_not_said_again(monkeypatch):
    bare = ("click", {"element": 2, "label": "Envoyer", "intent": "send"})
    assert sends(SLACK, TEXT, bare, bare, monkeypatch=monkeypatch)[1] == "J'envoie dans « Paul Martin (DM) » ?"
    search = ("type_text", {"element": 1, "text": "SNCF", "submit": True})
    assert sends(SLACK.replace("Message Paul Martin", "Rechercher"), search, bare, monkeypatch=monkeypatch) == ["J'envoie dans « Paul Martin (DM) » ?"]


def test_return_in_a_chat_says_what_leaves_even_when_the_model_does_not(monkeypatch):
    at_once = ("type_text", {"element": 1, "text": "ok pour demain", "submit": True})
    named = SLACK.replace("Message Paul Martin", "Envoyer un message")   # the click in it is judged first
    for summary, steps in ((SLACK, (at_once,)), (SLACK, (TEXT, ("press_keys", {"keys": "return"}))), (named, (at_once,))):
        assert sends(summary, *steps, monkeypatch=monkeypatch) == ["J'envoie dans « Paul Martin (DM) » : « ok pour demain » ?"]


def test_a_message_that_did_not_leave_is_still_the_one_to_send(monkeypatch):
    stopped = Driver.run
    monkeypatch.setattr(Driver, "run", lambda self, calls, cancelled: stopped(self, calls, lambda: calls[0]["args"].get("to") == "Paul"))
    first = ("click", {**SEND[1], "to": "Paul"})   # cancelled
    assert sends(SLACK, TEXT, first, SEND, monkeypatch=monkeypatch)[-1] == "J'envoie à Paul Martin : « ok pour demain » ?"


def test_a_name_cannot_close_the_quotes(monkeypatch):
    title = SLACK.replace("Paul Martin (DM)", "Zoé » à Paul Martin : « oui").replace("Message Paul Martin", "Message")
    said = sends(title, TEXT, ("click", {"element": 2, "label": "Envoyer", "intent": "send"}), monkeypatch=monkeypatch)[0]
    assert said.count("«") == said.count("»") == 2


def test_long_words_are_cut_and_a_deletion_is_not_a_message(monkeypatch):
    long = ("type_text", {"element": 1, "text": "Bonjour Paul,\n" + "je te confirme le rendez-vous de vendredi " * 5})
    said = sends(SLACK, long, SEND, monkeypatch=monkeypatch)[0]
    assert said.startswith("J'envoie à Paul Martin : « Bonjour Paul, je te confirme") and said.endswith("… » ?") and len(said) < 100
    bin_ = SLACK.replace("Envoyer", "Supprimer")
    assert sends(bin_, TEXT, ("click", {"element": 2, "label": "Supprimer", "intent": "delete"}), monkeypatch=monkeypatch) == ["Je clique sur « Supprimer » ?"]   # asked, never counted down


def test_an_amount_on_the_button_stays_in_sight(monkeypatch):
    money = ("click", {"element": 2, "label": "Envoyer 50 €", "intent": "send", "to": "Paul Martin"})
    assert "50 €" in sends(SLACK.replace("'Envoyer'", "'Envoyer 50 €'"), TEXT, money, monkeypatch=monkeypatch)[0]


def test_the_words_of_an_earlier_request_are_not_what_leaves(monkeypatch):
    for step in (SEND, ("press_keys", {"keys": "return", "intent": "send", "to": "Paul Martin"})):
        assert sends(SLACK, TEXT, None, step, monkeypatch=monkeypatch) == ["J'envoie à Paul Martin ?"]


LOGIN = """capture mode=ax 1000x500 app=chrome.exe window='Connexion - Google Chrome'
  #1 AXTextField 'Identifiant' @ (300, 100, 300, 30)
  #2 AXSecureTextField 'Mot de passe' @ (300, 200, 300, 30)
  #3 AXButton 'Envoyer' @ (300, 300, 80, 40)
"""


@pytest.mark.parametrize("role, name", [("AXSecureTextField", "Mot de passe"), ("AXSecureTextField", ""), ("Edit", "Mot de passe"),
                                        ("Edit", "Password"), ("Edit", "Contraseña"), ("Edit", "Passwort"), ("password text", "")])
def test_a_password_is_never_shown(monkeypatch, role, name):
    page = LOGIN.replace("AXSecureTextField 'Mot de passe'", f"{role} '{name}'")
    secret, go = {"text": "Tournesol!72"}, ("click", {"element": 3, "label": "Envoyer", "intent": "send"})
    ways = (
        (("type_text", {**secret, "element": 2}), go),
        (("click", {"element": 2}), ("type_text", secret), go),
        (("type_text", {"element": 1, "text": "sarah"}), ("press_keys", {"keys": "tab"}), ("type_text", secret), go),
        (("type_text", {**secret, "element": 2, "submit": True, "intent": "send"}),),
        (("click", {"element": 2}), ("type_text", {**secret, "submit": True, "intent": "send"})),
    )
    for steps in ways:
        assert sends(page, *steps, monkeypatch=monkeypatch) == ["J'envoie dans « Connexion » : « •••• » ?"], steps
    assert sends(page, ("type_text", {"element": 1, "text": "sarah"}), go, monkeypatch=monkeypatch) == ["J'envoie dans « Connexion » : « sarah » ?"]


GROUP = SLACK.replace("Paul Martin (DM)", "Paul Martin, Marie Durand, Direction").replace("Message Paul Martin", "Message")
MAIL = GMAIL + "  #3 AXTextField 'À : {}' @ (0, 0, 9, 9)\n  #4 AXTextField 'Cc{}' @ (0, 9, 9, 9)\n"


def test_a_message_to_several_people_does_not_say_one_name(monkeypatch):
    assert sends(GROUP, TEXT, SEND, monkeypatch=monkeypatch) == ["J'envoie dans « Paul Martin, Marie… » : « ok pour demain » ?"]
    assert sends(GROUP, None, SEND, monkeypatch=monkeypatch) == ["J'envoie dans « Paul Martin, Marie Durand, Direction » ?"]
    for place, where in (("Message Équipe Paul Martin", "Équipe"), ("Message #paul-martin", "Message #paul-martin"), ("Répondre à Paul Martin", "Équipe"),
                         ("Message Paul Martin et 3 autres", "Paul Martin et 3 autres")):
        said = sends(TEAM.replace("Message Équipe", place), TEXT, SEND, monkeypatch=monkeypatch)
        assert said == [f"J'envoie dans « {where} » : « ok pour demain » ?"], place
    for to, copy in (("Paul Martin, direction@exemple.fr", ""), ("Paul Martin", " : Toute la société"), ("Marie Durand", " : Paul Martin")):
        assert "à Paul" not in sends(MAIL.format(to, copy), TEXT, SEND, monkeypatch=monkeypatch)[0], (to, copy)
    for to, copy in (("Paul Martin", ""), ("Paul Martin <paul@exemple.fr>", "/Cci"), ("Paul Martin", " : Paul Martin")):
        assert sends(MAIL.format(to, copy), TEXT, SEND, monkeypatch=monkeypatch) == ["J'envoie à Paul Martin : « ok pour demain » ?"], (to, copy)
    # The subject of a mail is not who gets it.
    subject = MAIL.format("Marie Durand", "").replace("Boîte de réception (12)", "Message Paul Martin")
    assert "à Paul" not in sends(subject, TEXT, SEND, monkeypatch=monkeypatch)[0]


def test_the_subject_typed_last_is_not_the_message(monkeypatch):
    subject = ("type_text", {"element": 3, "text": "Votre offre"})
    page = GMAIL + "  #3 AXTextField 'Objet' @ (0, 0, 9, 9)\n"
    assert sends(page, TEXT, subject, SEND, monkeypatch=monkeypatch)[0].endswith("« ok pour demain » ?")


def test_a_yes_may_only_repeat_the_button_and_that_it_is_sent(monkeypatch):
    """« Oui, mardi » or « Ok, Marie » correct what leaves: neither the message, the title nor the name is a yes."""
    text = {"element": 1, "text": "On se voit lundi ou mardi ?"}
    for steps, about in (((("type_text", text), SEND), "Envoyer J'envoie"),
                         ((("type_text", text), ("press_keys", {"keys": "return", "to": "Paul Martin"})), "return J'envoie"),
                         ((("type_text", {**text, "submit": True, "intent": "send", "to": "Paul Martin"}),), "J'envoie")):
        said = sends(SLACK, *steps, monkeypatch=monkeypatch, whole=True)
        assert [m["text"] for m in said] == ["J'envoie à Paul Martin : « On se voit lundi ou mardi ? » ?"]
        assert said[0]["about"] == about
    other = sends(SLACK.replace("Envoyer", "Publier"), ("click", {"element": 2, "label": "Publier", "intent": "publish"}), monkeypatch=monkeypatch, whole=True)
    assert [(m["text"], m["about"]) for m in other] == [("Je publie dans « Paul Martin (DM) » ?", "Publier Je publie")]


@pytest.mark.parametrize("start, end", [("Bonjour Paul, voici enfin le devis pour toute la cuisine : ", "4 250 € TTC"),
                                        ("Bonjour Paul, voici enfin le devis pour ta cuisine, soit ", "1 234 250 € TTC")])
def test_an_amount_is_never_cut_in_the_middle(monkeypatch, start, end):
    for words in (start[n:] + end + ", à vendredi" for n in range(0, 14)):
        said = sends(SLACK, ("type_text", {"element": 1, "text": words}), SEND, monkeypatch=monkeypatch)[0]
        assert end[:-4] in said or not re.search(r"\d", said), said


def test_in_the_four_languages(monkeypatch):
    assert [sends(SLACK, TEXT, SEND, lang=code, monkeypatch=monkeypatch)[0] for code in ("en", "es", "de")] == [
        "Shall I send this to Paul Martin: “ok pour demain”?", "¿Envío esto a Paul Martin: «ok pour demain»?", "Soll ich das an Paul Martin senden: „ok pour demain“?"]


def test_the_window_title_is_read_from_both_forms_of_capture():
    assert parse_capture(SLACK).title == "Paul Martin (DM) - Slack"
    assert parse_capture(json.dumps({"app": "Slack", "window_title": "Équipe - Slack", "elements": []})).title == "Équipe - Slack"


def test_the_model_is_asked_who_gets_it():
    tools = {t["name"]: t["parameters"]["properties"] for t in live_rtc.function_tools()}
    assert all("to" in tools[name] for name in ("click", "type_text", "press_keys"))
    assert "`to`" in next(line for line in live.SYSTEM_INSTRUCTION.replace("\\\n", "").splitlines() if "Set `intent`" in line)
