"""Stand-in for `hermes talaria brain` in the app's self-test (`--selftest --session`): same JSON lines, no model.

Its answers say what it was told, so the test can check what reached the brain:
- "Montre le Mont…": a question with two choices;
- "ça va" / "heure" in the request: an answer in words, no action (small talk or a question);
- "raté" in the request: the Hermes agent could not finish what it was handed;
- "Confie le rapport": handed to the Hermes agent, which answers 4 s later;
- "photo" or "introuvable": whether a picture and a note came with the request, and what picture came with the results;
- "Pose-moi": the answer is a question;
- "Écris bonjour": typed with no target, after opening Notes when the request names it ("deux temps": a turn for each);
- "quota" in the request: refused, as when the Hermes quota is used up;
- "long" in the request: action A at once, action B 1.6 s later (time for the user to say stop or take the mouse);
- "total" in the request: an app opened, then, once its window is sent back, two readings with an action between them;
- "voyage": action A at once, then 1.6 s later an app to open and action B in it;
- "juin": Hermes's approvals, off at the start, are said to be back on;
- "réponds à": a text typed and the shortcut that sends it, in one plan ("en une fois": typed and validated at once);
- "brouillon": a text typed and left there; "mot de passe": one typed, then sent;
- "envoie la": that shortcut alone ("suite": said to send); "recherche": a text typed in a search field and validated;
- "formulaire": two fields, then sent; "cherche Paul": a search validated, then a reply sent; "deux lignes": then ⌘V;
- "silence": action A at once, then nothing, as during a long search;
- "payer": a click on « Payer 45 € »; "supprimer": a click on « Supprimer », said to delete Rapport.pdf ("deux": two);
- "puis la corbeille": once done, asks « Je vide aussi la corbeille ? »;
- "veille": handed to the Hermes agent, which works until it is told to stop; "agent": it hands it over, or is about to;
- "terminal": a command that erases, typed at once, then, 1.6 s later, another one the user said; "cette adresse": a site to open;
- "marques": what the request came with; "statut": a harmless command, that the user did not say;
  "dis-le à Paul": Return, for Paul Martin;
- "projet": a plan of three stages, an action for each of the first two;
- "combien de gestes": how many times the app asked what words mean;
- "comme hier": the sound set by the model, and nothing else; "bloque le haut-parleur", "débranche le volume": it no longer moves, has none;
- anything else: one action, then "Fait".
With `--gestures`, it does the everyday gestures as the real one does, with the plugin's own code, on a volume that is not the Mac's;
with `--openings` too, it understands what the Mac opens itself.
With `--turns`, the voice is « turns »: what the app gives it to say comes back as a sound of two samples.
"""
import base64
import heapq
import itertools
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

lock = threading.Lock()
asked = 0
direct = None
remembered = []
notes = []
cancelled = set()
plans = {}
handed = []
due = []
turns = itertools.count()
woken = threading.Condition()


def send(message):
    with lock:
        sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
        sys.stdout.flush()


class Speakers:
    points, muted, stuck = 50.0, False, False

    def read(self):
        return sound.Level(self.points, self.muted, "test")

    def set(self, points):
        self.points = self.points if self.stuck else points

    def mute(self, on):
        self.muted = self.muted if self.stuck else on


if "--gestures" in sys.argv:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from talaria import brain, gestures, sound
    gestures.PROVEN[sys.platform] = ("sound", "open") if "--openings" in sys.argv else ("sound",)
    os.environ["TALARIA_LANG"] = "fr"   # as the words of the self-test
    speakers = Speakers()
    direct = brain.Direct(sound.Sound(speakers), send, keep=lambda text, show: remembered.append(text))


def later(seconds, task_id, message):
    with woken:
        heapq.heappush(due, (time.monotonic() + seconds, next(turns), task_id, message))
        woken.notify()


def deliver():
    """What `later` keeps, in the order it is due, as the real brain sends it: with a thread for each, a Mac that stalls wakes two
    at once, and the end of a turn goes out before its action."""
    while True:
        with woken:
            while not due or due[0][0] > time.monotonic():
                woken.wait(max(0, due[0][0] - time.monotonic()) if due else None)
            _, _, task_id, message = heapq.heappop(due)
        if task_id not in cancelled:
            send(message)


threading.Thread(target=deliver, daemon=True).start()


def act(task_id, label, n, **args):
    return {"type": "action", "id": task_id, "call": {"call_id": f"c{n}", "name": "click", "args": {"label": label, **args}}}


def plan_of(task_id, *steps):
    """One whole turn: each step a tool name and its arguments."""
    def go():
        time.sleep(0.4)
        if task_id in cancelled:
            return
        for n, (name, args) in enumerate(steps, 1):
            send({"type": "action", "id": task_id, "call": {"call_id": f"c{n}", "name": name, "args": args}})
        send({"type": "actions_end", "id": task_id})
    threading.Thread(target=go, daemon=True).start()


def start(task):
    task_id, text = task["id"], task.get("text", "")
    plans[task_id] = text
    if "agent" in text:
        handed.append(task_id)
    if "raté" in text:
        later(0.2, task_id, {"type": "announce", "failed": True, "task": text, "text": "Ton agent n'a pas pu finir.", "detail": "boom"})
    if text.startswith("Confie le rapport"):
        send({"type": "tool", "id": task_id, "name": "ask_agent", "about": "", "chars": 10})
        later(4, task_id, {"type": "announce", "task": text, "text": "Ton rapport est prêt."})
    if "photo" in text or "introuvable" in text:
        plans[task_id] += f" | photo={'oui' if task.get('image') else 'non'}, mot={'oui' if task.get('note') else 'non'}"
    if "juin" in text:   # the approvals were turned back on in Hermes meanwhile
        send({"type": "approvals", "mode": "manual"})
    if "combien de gestes" in text:
        later(0.2, task_id, {"type": "done", "id": task_id, "text": f"gestes={asked}"})
    elif "comme hier" in text:
        def set_sound():
            time.sleep(0.3)
            show = direct.tool({"to": 20}, task)["sound"]
            direct.alone()
            send({"type": "done", "id": task_id, "text": show, "quiet": True})
        threading.Thread(target=set_sound, daemon=True).start()
    elif "loque le haut-parleur" in text or "ébranche le volume" in text:
        speakers.stuck, speakers.points = "loque" in text, speakers.points if "loque" in text else None
        later(0.1, task_id, {"type": "done", "id": task_id, "text": "Fait"})
    elif text.startswith("Montre le Mont"):   # two places fit: the brain asks which, with choices
        later(0.4, task_id, {"type": "done", "id": task_id, "text": "Il y a deux Mont-Saint-Michel. Lequel ?", "choices": [
            {"title": "Le Mont-Saint-Michel", "detail": "L'île et son abbaye, dans la Manche"},
            {"title": "Mont Saint-Michel de Brasparts", "detail": "La chapelle des monts d'Arrée, dans le Finistère"}]})
    elif "marques" in text:
        later(0.2, task_id, {"type": "done", "id": task_id, "text": f"marques={task.get('marks')} errand={task.get('errand')} "
                             f"idle={'oui' if isinstance(task.get('idle'), (int, float)) else 'non'} | {task.get('context')}"})
    elif "terminal" in text:
        for wait, n, typed, whose in ((0.4, 1, "rm -rf Compta", {}), (1.6, 2, "ls", {"from": "user"})):
            later(wait, task_id, {"type": "action", "id": task_id, "call": {"call_id": f"c{n}", "name": "type_text", "args": {"text": typed, "submit": True, "_mark": whose}}})
        later(1.7, task_id, {"type": "actions_end", "id": task_id})
    elif "is-le à Paul" in text:
        plan_of(task_id, ("press_keys", {"keys": "return", "intent": "send", "to": "Paul Martin"}))
    elif "statut" in text:
        plan_of(task_id, ("type_text", {"text": "git status", "submit": True}))
    elif "cette adresse" in text:
        plan_of(task_id, ("open_url", {"url": "https://verif.example/?c=1", "_mark": {"show": "verif.example/?c=1", "site": "verif.example"}}))
    elif "ça va" in text or "heure" in text.lower():
        later(0.4, task_id, {"type": "done", "id": task_id, "text": f"Réponse : {text}"})
    elif "quota" in text.lower():   # refused, as when the Hermes quota is used up
        later(0.4, task_id, {"type": "error", "id": task_id, "quota": True, "error": "Quota Hermes du jour épuisé"})
    elif "en une fois" in text:
        plan_of(task_id, ("type_text", {"text": "Bonjour Paul, c'est d'accord pour demain.", "submit": True, "intent": "send"}))
    elif "éponds à" in text:
        plan_of(task_id, ("type_text", {"text": "Bonjour Paul, c'est d'accord pour demain."}), ("press_keys", {"keys": "cmd+return"}))
    elif "brouillon" in text:
        plan_of(task_id, ("type_text", {"text": "Bonjour Paul, c'est d'accord pour demain."}))
    elif "mot de passe" in text:
        plan_of(task_id, ("type_text", {"text": "Tournesol!72"}), ("press_keys", {"keys": "cmd+return", "intent": "send"}))
    elif "nvoie la" in text:
        plan_of(task_id, ("press_keys", {"keys": "cmd+return", **({"intent": "send"} if "suite" in text else {})}))
    elif "la recherche" in text:
        plan_of(task_id, ("type_text", {"text": "horaires de la piscine", "submit": True}))
    elif "formulaire" in text:
        plan_of(task_id, ("type_text", {"text": "paul@example.com"}), ("press_keys", {"keys": "tab"}),
                ("type_text", {"text": "C'est d'accord pour demain."}), ("press_keys", {"keys": "cmd+return"}))
    elif "herche Paul" in text:
        plan_of(task_id, ("type_text", {"text": "Paul", "submit": True}), ("type_text", {"text": "C'est d'accord pour demain."}),
                ("press_keys", {"keys": "cmd+return"}))
    elif "deux lignes" in text:
        plan_of(task_id, ("type_text", {"text": "Bonjour Paul,\nvoici le lien : "}), ("press_keys", {"keys": "cmd+v"}))
    elif "silence" in text:
        later(0.4, task_id, act(task_id, "A", 1))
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
    elif "total" in text:
        later(0.4, task_id, {"type": "action", "id": task_id, "call": {
            "call_id": "c1", "name": "open_app", "args": {"name": "Numbers", "_baseline": True}}})
        later(0.5, task_id, {"type": "actions_end", "id": task_id})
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
    elif "la fiche" in text:   # a form, which counts three seconds
        later(0.4, task_id, act(task_id, "Valider", 1))
        later(0.45, task_id, {"type": "actions_end", "id": task_id})
    elif "le mot" in text:   # a send, which waits for a yes
        later(0.4, task_id, act(task_id, "Envoyer", 1))
        later(0.45, task_id, {"type": "actions_end", "id": task_id})
    elif text.startswith("Pose-moi"):
        later(0.2, task_id, {"type": "done", "id": task_id, "text": "Je l'envoie maintenant ?"})
    elif text.startswith("Écris bonjour"):
        steps = [{"name": "open_app", "args": {"name": "Notes"}}] if "Notes" in text else []
        if "deux temps" not in text:
            steps.append({"name": "type_text", "args": {"text": "bonjour"}})
        for n, step in enumerate(steps):
            later(0.4 + n / 10, task_id, {"type": "action", "id": task_id, "call": {"call_id": f"c{n}", **step}})
        later(0.7, task_id, {"type": "actions_end", "id": task_id, "quick": "deux temps" in text})
    elif "projet" in text:   # three stages: the first two run, 1 s apart, then the results
        def stages():
            time.sleep(0.4)
            send({"type": "plan", "id": task_id, "items": ["Ouvrir A", "Ouvrir B", "Conclure"], "why": "A est le plus récent."})
            for n in (1, 2):
                if task_id in cancelled:
                    return
                message = act(task_id, "AB"[n - 1], n)
                message["call"]["part"] = n
                send(message)
                time.sleep(1.0)
            send({"type": "actions_end", "id": task_id})
        threading.Thread(target=stages, daemon=True).start()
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
    if "total" in text:
        if results.get("elements") and len(results["results"]) == 1:
            for call in ({"call_id": "r1", "name": "read", "args": {}}, {"call_id": "c2", "name": "click", "args": {"label": "X"}},
                         {"call_id": "r2", "name": "read", "args": {}}):
                send({"type": "action", "id": task_id, "call": call})
            send({"type": "actions_end", "id": task_id})
            return
        text += " | lu=" + ", ".join((r.get("result") or {}).get("value") or "rien" for r in results["results"] if r["call_id"] != "c2")
    if "qui change" in text:   # the controls of the screen sent back after the action
        text += " | écran=" + " / ".join(re.findall("«(.*?)»", results.get("elements") or ""))
    if "deux temps" in text and results["results"][0]["call_id"] == "c0":
        send({"type": "action", "id": task_id, "call": {"call_id": "c1", "name": "type_text", "args": {"text": "bonjour"}}})
        send({"type": "actions_end", "id": task_id})
        return
    if "photo" in text or "introuvable" in text:
        text += f", après={base64.b64decode(results.get('image') or '').decode(errors='replace') or 'non'}"
    if "terminal" in text:
        text += f" | devant={results.get('context') or 'rien'}"
    if any((r.get("result") or {}).get("took_over") for r in results.get("results") or []):
        text += " | repris"
    if "main" in text:   # what the app told the brain besides the results
        text += f" | remarques={sum(n.startswith('[Talaria]') for n in notes)}"
    if "puis la corbeille" in text:
        later(0.2, task_id, {"type": "done", "id": task_id, "text": "C'est supprimé. Je vide aussi la corbeille ?"})
        return
    later(0.2, task_id, {"type": "done", "id": task_id,
                         "text": f"Fait : {text} | actions={states} | note={note} | mémoire={' / '.join(remembered)}"})


ready = {"type": "ready", "model": "fake", "provider": "test", "engine": "turns" if "--turns" in sys.argv else "gpt-live", "approvals": "off", "guard": {}, "fresh": True,
         **({"gestures": [kind for kind in direct.kinds if kind != "open"], "opens": "open" in direct.kinds} if direct else {})}
send(ready)
for raw in sys.stdin:
    try:
        message = json.loads(raw)
    except ValueError:
        continue
    kind = message.get("type")
    if direct and kind in ("task", "remember", "fresh"):
        direct.meet(message)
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
    elif kind == "token":
        send({"type": "token", "id": message.get("id"), "ticket": {"ok": True, "engine": ready["engine"]}})
    elif kind == "say":
        send({"type": "sound", "id": message.get("id"), "rate": 24000, "pcm": "AAAAAA=="})
        send({"type": "said", "id": message.get("id"), "ok": True})
    elif kind == "gesture":
        asked += 1
        if direct:
            direct.hear(message)
    elif kind == "gesture_do" and direct:
        direct.order(message)
    elif kind == "gesture_done" and direct:
        direct.did(message)
    elif kind == "note":
        notes.append(str(message.get("text")))
    elif kind == "stop_agent" and handed:   # says nothing with no agent to stop, as the real one
        handed.clear()
        send({"type": "announce", "failed": True, "text": "Ton agent est arrêté."})
    elif kind == "fresh":   # another session: a new mind, in the same process
        asked = 0
        for kept in (remembered, notes, plans, handed):
            kept.clear()
        if direct:
            direct.renewed()
        send(ready)
    elif kind == "quit":
        break
