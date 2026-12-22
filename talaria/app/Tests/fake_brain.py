"""Stand-in for `hermes talaria brain` in the app's self-test (`--selftest --session`): same JSON lines, no model.

Its answers say what it was told, so the test can check what reached the brain:
- "Montre le Mont…": a question with two choices;
- "ça va" / "heure" in the request: an answer in words, no action (small talk or a question);
- "raté" in the request: the Hermes agent could not finish what it was handed;
- "quota" in the request: refused, as when the Hermes quota is used up;
- "long" in the request: action A at once, action B 1.6 s later (time for the user to say stop or take the mouse);
- "voyage": action A at once, then 1.6 s later an app to open and action B in it;
- "juin": Hermes's approvals, off at the start, are said to be back on;
- "payer": a click on « Payer 45 € »; "supprimer": a click on « Supprimer », said to delete Rapport.pdf ("deux": two);
- "puis la corbeille": once done, asks « Je vide aussi la corbeille ? »;
- "veille": handed to the Hermes agent, which works until it is told to stop; "agent": it hands it over, or is about to;
- anything else: one action, then "Fait".
"""
import json
import sys
import threading
import time

lock = threading.Lock()
remembered = []
notes = []
cancelled = set()
plans = {}
handed = []


def send(message):
    with lock:
        sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def later(seconds, task_id, message):
    def go():
        time.sleep(seconds)
        if task_id not in cancelled:
            send(message)
    threading.Thread(target=go, daemon=True).start()


def act(task_id, label, n, **args):
    return {"type": "action", "id": task_id, "call": {"call_id": f"c{n}", "name": "click", "args": {"label": label, **args}}}


def start(task):
    task_id, text = task["id"], task.get("text", "")
    plans[task_id] = text
    if "agent" in text:
        handed.append(task_id)
    if "raté" in text:
        later(0.2, task_id, {"type": "announce", "failed": True, "task": text, "text": "Ton agent n'a pas pu finir.", "detail": "boom"})
    if "juin" in text:   # the approvals were turned back on in Hermes meanwhile
        send({"type": "approvals", "mode": "manual"})
    if text.startswith("Montre le Mont"):   # two places fit: the brain asks which, with choices
        later(0.4, task_id, {"type": "done", "id": task_id, "text": "Il y a deux Mont-Saint-Michel. Lequel ?", "choices": [
            {"title": "Le Mont-Saint-Michel", "detail": "L'île et son abbaye, dans la Manche"},
            {"title": "Mont Saint-Michel de Brasparts", "detail": "La chapelle des monts d'Arrée, dans le Finistère"}]})
    elif "ça va" in text or "heure" in text.lower():
        later(0.4, task_id, {"type": "done", "id": task_id, "text": f"Réponse : {text}"})
    elif "quota" in text.lower():   # refused, as when the Hermes quota is used up
        later(0.4, task_id, {"type": "error", "id": task_id, "quota": True, "error": "Quota Hermes du jour épuisé"})
    elif "fois cinq fois" in text:   # many actions, over 5 s
        def many():
            for n in range(12):
                time.sleep(0.45)
                if task_id in cancelled:
                    return
                send(act(task_id, str(n), n))
            send({"type": "actions_end", "id": task_id})
        threading.Thread(target=many, daemon=True).start()
    elif "voyage" in text:   # a click, then an app to open and a click in it: time to take the mouse before the opening
        later(0.4, task_id, act(task_id, "A", 1))
        def trip():
            time.sleep(2.0)
            if task_id not in cancelled:
                send({"type": "action", "id": task_id, "call": {"call_id": "c2", "name": "open_app", "args": {"name": "Plans"}}})
                send(act(task_id, "B", 3))
                send({"type": "actions_end", "id": task_id})
        threading.Thread(target=trip, daemon=True).start()
    elif "payer" in text:
        later(0.4, task_id, act(task_id, "Payer 45 €", 1))
        later(0.45, task_id, {"type": "actions_end", "id": task_id})
    elif "supprimer" in text:
        later(0.4, task_id, act(task_id, "Supprimer", 1, intent="delete", about="Rapport.pdf"))
        if "deux" in text:
            later(0.42, task_id, act(task_id, "Supprimer", 2, intent="delete", about="Devis.pdf"))
        later(0.45, task_id, {"type": "actions_end", "id": task_id})
    elif "veille" in text:
        later(0.4, task_id, {"type": "tool", "id": task_id, "name": "ask_agent", "about": text, "chars": 0})
        later(0.5, task_id, {"type": "done", "id": task_id, "text": "Ton agent s'en occupe."})
    elif "le mot" in text:   # a send, which waits for its countdown
        later(0.4, task_id, act(task_id, "Envoyer", 1))
        later(0.45, task_id, {"type": "actions_end", "id": task_id})
    elif "long" in text:
        later(0.4, task_id, act(task_id, "A", 1))
        def rest():
            time.sleep(2.0)
            if task_id not in cancelled:
                send(act(task_id, "B", 2))
                send({"type": "actions_end", "id": task_id})
        threading.Thread(target=rest, daemon=True).start()
    else:
        def plan():
            time.sleep(0.4)
            if task_id in cancelled:
                return
            send(act(task_id, "X", 1))
            send({"type": "actions_end", "id": task_id})
        threading.Thread(target=plan, daemon=True).start()


def finish(results):
    task_id = results["id"]
    ended = next((r["result"]["ended"] for r in results.get("results") or [] if (r.get("result") or {}).get("ended")), "")
    if ended:   # it needed a yes and did not get it: said as it is
        send({"type": "done", "id": task_id, "text": ended, "ended": True})
        return
    states = ",".join("ok" if (r.get("result") or {}).get("ok") else "non" for r in results.get("results") or [])
    note = "oui" if results.get("note") else "non"
    text = plans.get(task_id, "")
    if "puis la corbeille" in text:
        later(0.2, task_id, {"type": "done", "id": task_id, "text": "C'est supprimé. Je vide aussi la corbeille ?"})
        return
    later(0.2, task_id, {"type": "done", "id": task_id,
                         "text": f"Fait : {text} | actions={states} | note={note} | mémoire={' / '.join(remembered)}"})


send({"type": "ready", "model": "fake", "provider": "test", "engine": "gpt-live", "approvals": "off", "guard": {}})
for raw in sys.stdin:
    try:
        message = json.loads(raw)
    except ValueError:
        continue
    kind = message.get("type")
    if kind == "task":
        start(message)
    elif kind == "results":
        finish(message)
    elif kind == "cancel":
        cancelled.add(str(message.get("id")))
    elif kind == "remember":
        remembered.append(str(message.get("text")))
    elif kind == "more":
        plans[str(message.get("id"))] = plans.get(str(message.get("id")), "") + " " + str(message.get("text"))
    elif kind == "note":
        notes.append(str(message.get("text")))
    elif kind == "stop_agent" and handed:   # says nothing with no agent to stop, as the real one
        handed.clear()
        send({"type": "announce", "failed": True, "text": "Ton agent est arrêté."})
    elif kind == "quit":
        break
