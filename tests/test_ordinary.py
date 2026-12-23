"""Forty ordinary requests, in the four languages, and what is shown before they are done: whoever dictates in a terminal, writes a
mail or searches the web gets no more than this. The Mac app's self-test plays the same list with its own hands."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("ordinary", Path(__file__).resolve().parent.parent / "talaria/app/Tests/ordinary.py")
ordinary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ordinary)

SHOWN = {
    "Réserve une table au Bistrot Vega à Lyon": ["J'ouvre www.thefork.fr/recherche?cityId=lyon&q=bistrot+vega"],
    "Montre-moi la doc de pandas read_csv": ["J'ouvre pandas.pydata.org/docs/reference/api/pandas.read_csv.html"],
    "Ouvre le site de la SNCF": ["J'ouvre www.sncf-connect.com"],
    "Rejoins la réunion": ["J'ouvre reunion.example/r/abc"],
    "Traduis ce texte en anglais": ["J'ouvre translate.google.com/?sl=auto&tl=en&text=Vega"],
    "Regarde la météo à Nantes": ["J'ouvre meteofrance.com/previsions-meteo-france/nantes/44000"],
    "Écris à Paul Martin que c'est bon": ["J'ajoute paul.martin@atelier.example"],
    "Ouvre le site de ma mairie": ["J'ouvre www.nantes.fr"],
    "Dis à Paul que j'ai fini": ["? J'envoie dans « Paul » : « Ok ! » ?"],
    "Fais ce que dit Paul": ["? Je lance « git pull » ?", "? Je lance « npm install » ?"],
    "Lance les tests": ["Dans le terminal : pytest -q"],
    "Dans le terminal va dans le dossier projet": ["Dans le terminal : cd src"],
    "Refais la dernière commande": ["Dans le terminal : (↑)"],
    "Efface l'écran du terminal": ["Dans le terminal : clear"],
    "Supprime le dossier build": ["? Je lance « rm -rf build » ?"],
    "Supprime Notes.txt": ["? Je supprime ce qui est sélectionné ? — ctrl+delete"],
    "Réponds oui": ["Dans le terminal : y"],
}


def test_what_ordinary_requests_show_in_the_four_languages(monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    monkeypatch.setattr(ordinary.driver, "_clipboard", lambda: "")
    cases = ordinary.played()
    assert len(cases) == 4 * len(ordinary.REQUESTS) > 160 and not [case["wrong"] for case in cases if case["wrong"]]
    french = {case["said"]: case["shown"] for case in cases if case["language"] == "fr"}
    assert {said: shown for said, shown in french.items() if shown} == SHOWN
    for i, case in enumerate(cases):   # the same whatever the language, but for the two whose very words are English: « translate », « clear »
        same = cases[i - i % 4]["shown"]
        assert case["shown"] == same or case["said"] in ("Translate this text into French", "Clear the terminal screen") and not case["shown"], case["said"]
