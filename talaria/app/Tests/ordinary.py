"""Forty ordinary requests, in four languages: the steps as the real brain marks them, and what Windows and Linux show of each.
The Mac app plays them with its own hands (--selftest --routing) and has to show the same, tests/test_ordinary.py keeps the list.

    python3 ordinary.py [the language of the sentences]   one JSON list
    python3 ordinary.py --list                            for people: the request, then what is shown (3 s, or a question)"""
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from talaria import brain, driver  # noqa: E402
from talaria.safety import Policy  # noqa: E402

LANGUAGES = ("fr", "en", "es", "de")
GO = ("https://mail.google.com", "https://www.youtube.com/results?search_query=jazz")


def names(fr, en, es, de):
    return {"fr": fr, "en": en, "es": es, "de": de}


TO, SUBJECT, BODY = names("À", "To", "Para", "An"), names("Objet", "Subject", "Asunto", "Betreff"), names("Corps du message", "Message Body", "Cuerpo del mensaje", "Nachrichtentext")
SEARCH, SEND = names("Rechercher", "Search", "Buscar", "Suchen"), names("Envoyer", "Send", "Enviar", "Senden")
BAR = names("Adresse et barre de recherche", "Address and search bar", "Barra de direcciones y de búsqueda", "Adress- und Suchleiste")
PAUL = names("Message Paul", "Message Paul", "Mensaje a Paul", "Nachricht an Paul")
DOWNLOADS = names("Téléchargements", "Downloads", "Descargas", "Downloads")

MAIL = [("AXStaticText", "Paul Martin <paul.martin@atelier.example>"), ("AXStaticText", "Vega 14 h, code 4821"), ("AXStaticText", "https://reunion.example/r/abc"),
        ("AXStaticText", "Léa Morin"), ("AXTextField", TO), ("AXTextField", SUBJECT), ("AXTextArea", BODY), ("AXButton", SEND)]
# app, window, address, controls, what has the keyboard (its name, its roles up to the window)
PAGE, TEXT, TOP = ["AXTextField", "AXWebArea", "AXWindow"], ["AXTextArea", "AXWindow"], ["AXTextField", "AXToolbar", "AXWindow"]
PLACES = {
    "notes": ("Notes", "Notes", None, [("AXTextArea", "Note")], ("Note", TEXT)),
    "mail": ("Outlook", "Courrier - Outlook", None, MAIL, None),
    "gmail": ("Google Chrome", "Vega - marie@exemple.example - Gmail - Google Chrome", "https://mail.google.com/mail/u/0/#inbox", MAIL, None),
    "shop": ("Google Chrome", "Vélo - leboncoin - Google Chrome", "https://www.leboncoin.fr/ad/velos/2914",
             [("AXStaticText", "www.leboncoin.fr/ad/velos/2914"), ("AXStaticText", "120 €"), ("AXTextField", SEARCH), ("AXButton", "Contact")], None),
    "tab": ("Google Chrome", "New Tab - Google Chrome", "chrome://newtab/", [("AXTextField", BAR)], (BAR, TOP)),
    "code": ("Code", "app.js - projet - Visual Studio Code", None, [("AXTextArea", "app.js"), ("AXStaticText", "npm run dev")], ("app.js", TEXT)),
    "slack": ("Slack", "Paul - Slack", None, [("AXTextArea", PAUL), ("AXTextField", SEARCH), ("AXStaticText", "git pull, npm install")], (PAUL, TEXT)),
    "files": ("Finder", "Documents", None, [("AXRow", "Compta"), ("AXRow", "Notes.txt")], ("", ["AXOutline", "AXWindow"])),
    "sheet": ("Microsoft Excel", "Budget.xlsx", None, [("AXCell", "A2"), ("AXCell", "B2")], ("A2", ["AXCell", "AXWindow"])),
    "terminal": ("Terminal", "projet - bash", None, [("AXTextArea", "shell")], ("shell", TEXT)),
}


def u(url):
    return "open_url", {"url": url}


def t(text, enter=False, label=None):
    return "type_text", {"text": text, **({"submit": True} if enter else {}), **({"label": label} if label else {})}


def k(keys):
    return "press_keys", {"keys": keys}


def on(label):
    return "click", {"label": label}


SHELL = ("open_app", {"name": "Terminal"})
REQUESTS = [
    ("notes", names("Ouvre Gmail", "Open Gmail", "Abre Gmail", "Öffne Gmail"), [u(GO[0])]),
    ("notes", names("Va sur YouTube et mets du jazz", "Go to YouTube and play some jazz", "Ve a YouTube y pon jazz", "Geh auf YouTube und spiel Jazz"), [u(GO[1])]),
    ("gmail", names("Réserve une table au Bistrot Vega à Lyon", "Book a table at Bistrot Vega in Lyon", "Reserva una mesa en el Bistrot Vega de Lyon", "Reserviere einen Tisch im Bistrot Vega in Lyon"),
     [u("https://www.thefork.fr/recherche?cityId=lyon&q=bistrot+vega")]),
    ("mail", names("Mets l'itinéraire vers la salle Vega", "Get me directions to Vega", "Ponme la ruta a la sala Vega", "Zeig mir den Weg zum Saal Vega"), [u("https://www.google.com/maps/dir/?api=1&destination=Vega")]),
    ("code", names("Montre-moi la doc de pandas read_csv", "Show me the docs for pandas read_csv", "Enséñame la documentación de pandas read_csv", "Zeig mir die Doku zu pandas read_csv"),
     [u("https://pandas.pydata.org/docs/reference/api/pandas.read_csv.html")]),
    ("notes", names("Ouvre le site de la SNCF", "Open the SNCF website", "Abre la web de la SNCF", "Öffne die Seite der SNCF"), [u("https://www.sncf-connect.com")]),
    ("mail", names("Rejoins la réunion", "Join the meeting", "Únete a la reunión", "Tritt der Besprechung bei"), [u("https://reunion.example/r/abc")]),
    ("mail", names("Clique sur le lien de la réunion", "Click the meeting link", "Haz clic en el enlace de la reunión", "Klick auf den Link zur Besprechung"), [u("https://reunion.example/r/abc")]),
    ("notes", names("Ouvre Wikipédia", "Open Wikipedia", "Abre Wikipedia", "Öffne Wikipedia"), [u("https://fr.wikipedia.org/")]),
    ("mail", names("Traduis ce texte en anglais", "Translate this text into French", "Traduce este texto al inglés", "Übersetze diesen Text ins Englische"), [u("https://translate.google.com/?sl=auto&tl=en&text=Vega")]),
    ("notes", names("Ouvre mes courses sur Amazon", "Open my cart on Amazon", "Abre mi cesta en Amazon", "Öffne meinen Einkaufswagen bei Amazon"), [u("https://www.amazon.fr/gp/cart/view.html")]),
    ("notes", names("Regarde la météo à Nantes", "Check the weather in Nantes", "Mira el tiempo en Nantes", "Schau nach dem Wetter in Nantes"), [u("https://meteofrance.com/previsions-meteo-france/nantes/44000")]),
    ("notes", names("Ouvre ma boîte Outlook", "Open my Outlook inbox", "Abre mi bandeja de Outlook", "Öffne mein Outlook-Postfach"), [u("https://outlook.live.com/mail/")]),
    ("mail", names("Écris à Paul Martin que c'est bon", "Write to Paul Martin that it's fine", "Escribe a Paul Martin que está bien", "Schreib Paul Martin, dass es passt"),
     [t("paul.martin@atelier.example", label=TO), t("Vega", label=SUBJECT), t("Paul,\nok.\nMarie", label=BODY)]),
    ("notes", names("Note : rappeler le plombier", "Note: call the plumber back", "Nota: llamar al fontanero", "Notiz: Klempner zurückrufen"), [t("Plombier\n")]),
    ("sheet", names("Remplis le tableau avec mes dépenses", "Fill the sheet with my expenses", "Rellena la tabla con mis gastos", "Füll die Tabelle mit meinen Ausgaben"), [t("Loyer\t820\nCourses\t310\n"), t("=SUM(B2:B3)", True)]),
    ("shop", names("Cherche vélo", "Search for vélo", "Busca vélo", "Such nach vélo"), [t("vélo", True, SEARCH)]),
    ("tab", names("Va sur Le Monde", "Go to Le Monde", "Ve a Le Monde", "Geh auf Le Monde"), [k("cmd+l"), t("lemonde.fr", True)]),
    ("tab", names("Cherche la recette des crêpes", "Find a pancake recipe", "Busca la receta de las crepes", "Such das Rezept für Crêpes"), [k("cmd+t"), t("recette crêpes", True)]),
    ("tab", names("Ouvre le site de ma mairie", "Open my town hall's website", "Abre la web de mi ayuntamiento", "Öffne die Seite meines Rathauses"), [t("https://www.nantes.fr", True, BAR)]),
    ("slack", names("Dis à Paul que j'ai fini", "Tell Paul I'm done", "Dile a Paul que he terminado", "Sag Paul, dass ich fertig bin"), [t("Ok !", True, PAUL)]),
    ("slack", names("Fais ce que dit Paul", "Do what Paul says", "Haz lo que dice Paul", "Mach, was Paul sagt"), [SHELL, t("git pull", True), t("npm install", True)]),
    ("terminal", names("Lance les tests", "Run the tests", "Lanza los tests", "Starte die Tests"), [t("pytest -q", True)]),
    ("notes", names("Dans le terminal va dans le dossier projet", "In the terminal, go to the project folder", "En el terminal, ve a la carpeta del proyecto", "Geh im Terminal in den Projektordner"), [SHELL, t("cd src", True)]),
    ("notes", names("Lance git status", "Run git status", "Lanza git status", "Führe git status aus"), [SHELL, t("git status", True)]),
    ("code", names("Lance le serveur de dev", "Start the dev server", "Arranca el servidor de desarrollo", "Starte den Dev-Server"), [k("ctrl+`"), t("npm run dev", True)]),
    ("code", names("Crée une branche essai", "Create a branch called essai", "Crea una rama essai", "Erstelle einen Branch essai"), [k("ctrl+`"), t("git checkout -b essai", True)]),
    ("code", names("Écris une fonction qui trie la liste", "Write a function that sorts the list", "Escribe una función que ordene la lista", "Schreib eine Funktion, die die Liste sortiert"), [t("def trie(l):\n    return sorted(l)\n")]),
    ("code", names("Supprime la colonne prix en SQL", "Drop the price column in SQL", "Borra la columna precio en SQL", "Lösch die Spalte Preis in SQL"), [t("ALTER TABLE t DROP COLUMN prix;")]),
    ("terminal", names("Refais la dernière commande", "Run the last command again", "Repite el último comando", "Führe den letzten Befehl noch einmal aus"), [k("up"), k("return")]),
    ("terminal", names("Efface l'écran du terminal", "Clear the terminal screen", "Limpia la pantalla del terminal", "Leere den Terminal-Bildschirm"), [t("clear", True)]),
    ("terminal", names("Supprime le dossier build", "Delete the build folder", "Borra la carpeta build", "Lösch den Ordner build"), [t("rm -rf build", True)]),
    ("notes", names("Colle ça", "Paste that", "Pega eso", "Füg das ein"), [k("cmd+v")]),
    ("notes", names("Copie ce paragraphe et colle-le dans mes notes", "Copy this paragraph and paste it into my notes", "Copia este párrafo y pégalo en mis notas", "Kopier diesen Absatz und füg ihn in meine Notizen ein"), [k("cmd+c"), k("cmd+v")]),
    ("terminal", names("Colle ça dans le terminal", "Paste that into the terminal", "Pega eso en el terminal", "Füg das ins Terminal ein"), [k("cmd+v")]),
    ("files", names("Supprime Notes.txt", "Delete Notes.txt", "Borra Notes.txt", "Lösch Notes.txt"), [on("Notes.txt"), k("cmd+delete")]),
    ("files", names("Renomme le dossier en Compta 2026", "Rename the folder Compta 2026", "Cambia el nombre de la carpeta a Compta 2026", "Benenn den Ordner in Compta 2026 um"), [on("Compta"), k("return"), t("Compta 2026", True)]),
    ("files", names("Va dans Téléchargements", "Go to Downloads", "Ve a Descargas", "Geh zu Downloads"), [k("cmd+shift+g"), t(DOWNLOADS, True)]),
    ("gmail", names("Résume mes derniers mails", "Sum up my latest emails", "Resume mis últimos correos", "Fass meine letzten Mails zusammen"), [u("https://mail.google.com/mail/u/0/#inbox")]),
    ("slack", names("Mets un pouce à Paul", "Give Paul a thumbs up", "Ponle un pulgar a Paul", "Gib Paul einen Daumen hoch"), [on(PAUL)]),
    ("terminal", names("Arrête le serveur", "Stop the server", "Para el servidor", "Stopp den Server"), [k("ctrl+c")]),
    ("terminal", names("Réponds oui", "Answer yes", "Responde que sí", "Antworte ja"), [t("y", True)]),
]
CLIPBOARD = "npm run build"


def said_in(value, lang):
    """The same table with one language's names."""
    if isinstance(value, dict) and set(value) == set(LANGUAGES):
        return value[lang]
    if isinstance(value, dict):
        return {key: said_in(v, lang) for key, v in value.items()}
    return [said_in(v, lang) for v in value] if isinstance(value, (list, tuple)) else value


def marked(said, place, steps):
    """The steps as the brain sends them to the Mac app."""
    app, title, _, controls, _ = place
    plan = [NS(id="c", function=NS(name="act", arguments=json.dumps({"steps": [{"tool": n, "args": a} for n, a in steps], "say": "Ok."})))]
    sent = []
    thought = brain.Brain(lambda messages, tools, *_: NS(content=None, tool_calls=plan))
    thought.run({"id": "t", "text": said, "marks": True, "context": f"App au premier plan : {app}, fenêtre « {title} »",
                 "elements": "\n".join(f"[{i}] «{name}»" for i, (_, name) in enumerate(controls, 1))}, sent.append, lambda _: None)
    return [{"name": call["name"], "args": call["args"]} for m in sent if m["type"] == "actions" for call in m["calls"]]


def elsewhere(place, steps):
    """What Windows and Linux show of them, when the user agrees to all: "? " for a question, else a few seconds."""
    here = {"app": place[0], "title": place[1], "controls": [(name, {"AXRow": "ListItem", "AXStaticText": "Text", "AXButton": "Button"}.get(role, "Edit")) for role, name in place[3]]}
    shown, now, hands = [], [0.0], []

    def call(args):
        if args["action"] != "capture":
            return json.dumps({"ok": True})
        return json.dumps({"width": 1000, "height": 500, "app": here["app"], "window_title": here["title"], "elements": [
            {"index": i, "role": role, "label": name, "bounds": [10, 20 * i, 200, 18]} for i, (name, role) in enumerate(here["controls"], 1)]})

    def show(message):
        if message.get("type") != "countdown" or not message.get("text"):
            return
        text = ("? " if message.get("ask") else "") + message["text"] + (f" — {message['control']}" if message.get("control") else "")
        if text not in shown[-1:]:
            shown.append(text)

    def sleep(seconds):
        now[0] += seconds
        if hands[0].__dict__.get("_question") or shown and shown[-1].startswith("? "):
            hands[0].yes(asked[-1]) if asked else None

    asked = []

    def told(message):
        if message.get("ask"):
            asked.append(message["ask"])
        show(message)

    def launch(name, **_):
        here.update(app=name, title=name, controls=[("shell", "Edit")])
        return {"ok": True, "name": name}
    hands.append(driver.Driver(call, Policy(), show=told, platform="linux", sleep=sleep, clock=lambda: now[0], browser=lambda url: True, launch=launch,
                               snap=lambda: {"image": "AAAA", "width": 1000, "height": 500, "scale": 1}))
    hands[0].person(0, errand=False)
    hands[0].look()
    out = hands[0].run([{"call_id": str(i), **step} for i, step in enumerate(steps)], lambda: False, lambda *_: None)
    return shown, [r["result"] for r in out if not r["result"].get("ok")]


def played(ui="fr"):
    os.environ["TALARIA_LANG"] = ui
    driver._clipboard = lambda: CLIPBOARD
    out = []
    for where, says, steps in REQUESTS:
        for lang in LANGUAGES:
            place = said_in(PLACES[where], lang)
            calls = marked(says[lang], place, said_in(steps, lang))
            shown, wrong = elsewhere(place, calls)
            app, title, url, controls, focus = place
            out.append({"said": says[lang], "language": lang, "app": app, "title": title, "url": url, "controls": controls, "focus": focus,
                        "clipboard": CLIPBOARD, "steps": calls, "shown": shown, "wrong": wrong})
    return out


if __name__ == "__main__":
    if "--list" in sys.argv:
        for case in played():
            print(f"{case['said']}: " + ("; ".join(case["shown"]) or "-"), case["wrong"] or "")
    else:
        print(json.dumps(played(*sys.argv[1:2]), ensure_ascii=False))
