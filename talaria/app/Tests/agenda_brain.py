"""The plugin's real brain (talaria/brain.py) for the app's self-test of the calendar (--selftest --agenda): no Hermes, and a
stand-in model. « libre » in the request: it reads the calendar of tomorrow; « Prépare »: the same, in a plan of three stages;
« ensuite »: the same alone, then a click. Anything else: it says how many of the titles of that stand-in calendar it was ever shown.
"""
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
os.environ["TALARIA_LANG"] = "fr"
from talaria import brain, gestures  # noqa: E402

gestures.PROVEN.clear()   # nothing on this Mac moves, its volume included
TITLES = ("Dentiste", "Appel avec Léa")


def model(messages, tools, *_):
    def call(name, **args):
        return NS(content="", tool_calls=[NS(id=f"c{len(messages)}", function=NS(name=name, arguments=json.dumps(args)))])

    def click(label):
        return {"tool": "click", "args": {"label": label}}
    last, day = json.dumps(messages[-1], ensure_ascii=False), date.today() + timedelta(days=1)
    times = {"agenda": {"from": f"{day}T00:00", "to": f"{day}T24:00"}}
    read = {"tool": "read", "args": times}
    if "libre" in last:
        return call("act", plan=[], steps=[read], say="Voilà : {read}.")
    if "Prépare" in last:
        steps = [read, {"tool": "open_app", "args": {"name": "Mail"}}, click("Nouveau message")]
        return call("act", plan=["Regarder ton agenda", "Ouvrir Mail", "Écrire à Léa"], steps=[{"part": n, **one} for n, one in enumerate(steps, 1)], say="Voilà : {read}.")
    if "ensuite" in last:
        return call("read", **times)
    if messages[-1]["role"] == "tool" and "kept for the user" in last:
        return call("act", plan=[], steps=[click("A")], say="Fait. {read}")
    told = json.dumps(messages, ensure_ascii=False)
    return NS(content=f"Titres vus : {sum(told.count(title) for title in TITLES)}.", tool_calls=[])


sys.exit(brain.serve(lambda key, default: {"live_engine": "gpt-live"}.get(key, default), complete=model))
