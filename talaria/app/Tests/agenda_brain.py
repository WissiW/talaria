"""The plugin's real brain (talaria/brain.py) for the app's self-test of the calendar (--selftest --agenda): no Hermes, and a
stand-in model. « libre » in the request: it reads the calendar of tomorrow. Anything else: it says how many of the titles of that
stand-in calendar it was ever shown.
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
    if "libre" in json.dumps(messages[-1], ensure_ascii=False):
        day = date.today() + timedelta(days=1)
        read = {"tool": "read", "args": {"agenda": {"from": f"{day}T00:00", "to": f"{day}T24:00"}}}
        asked = json.dumps({"plan": [], "steps": [read], "say": "Voilà : {read}."})
        return NS(content="", tool_calls=[NS(id="c1", function=NS(name="act", arguments=asked))])
    told = json.dumps(messages, ensure_ascii=False)
    return NS(content=f"Titres vus : {sum(told.count(title) for title in TITLES)}.", tool_calls=[])


sys.exit(brain.serve(lambda key, default: {"live_engine": "gpt-live"}.get(key, default), complete=model))
