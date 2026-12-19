# Local vision model as Talaria's brain: same prompt, tools and controls list as the app. Free (local).
import base64, json, math, os, sys, time
from hermes_constants import get_default_hermes_root
os.environ.setdefault("HERMES_HOME", str(get_default_hermes_root()))
sys.path.insert(0, os.path.expanduser("~/.hermes/plugins"))
from talaria import brain as tb
from openai import OpenAI

BASE, MODEL = sys.argv[1], sys.argv[2]
MOCK = "/tmp/talaria-mock"
screens = json.load(open(os.path.join(MOCK, "screens.json")))
images = {n: base64.b64encode(open(os.path.join(MOCK, n + ".jpg"), "rb").read()).decode() for n in screens}
client = OpenAI(base_url=BASE, api_key="local")
tools = tb.chat_tools()
system = {"role": "system", "content": tb.instructions()}
tasks = [("Clique sur Factures dans le menu de gauche.", "Factures"), ("Clique sur le bouton Filtrer.", "Filtrer"),
         ("Ouvre le menu Présentation en haut.", "Présentation"), ("Ouvre la facture de Cave des Halles.", "Cave des Halles")]

def controls(meta):
    items = sorted(meta["rects"].items(), key=lambda kv: (round(kv[1][1] / 4), kv[1][0]))
    lines = ["[Contrôles de la fenêtre au premier plan : numéro, type, nom, position 0-1000]"]
    ids = {}
    for i, (name, (x, y, w, h)) in enumerate(items, 1):
        ids[i] = name
        cx, cy = (x + w / 2) / meta["width"] * 1000, (y + h / 2) / meta["height"] * 1000
        lines.append(f"{i} bouton «{name}» {round(cx)},{round(cy)}")
    return "\n".join(lines), ids

for screen, meta in screens.items():
    text, ids = controls(meta)
    for say, target in tasks:
        msgs = [system, {"role": "user", "content": [{"type": "text", "text": say}, {"type": "text", "text": text},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + images[screen]}}]}]
        t0 = time.monotonic()
        try:
            r = client.chat.completions.create(model=MODEL, messages=msgs, tools=tools, tool_choice="auto", max_tokens=300,
                                               timeout=120, extra_body={"think": False})
        except Exception as e:
            print(json.dumps({"screen": screen, "task": target, "error": str(e)[:200]})); continue
        ms = round((time.monotonic() - t0) * 1000)
        calls = r.choices[0].message.tool_calls or []
        got = None
        for c in calls:
            a = json.loads(c.function.arguments or "{}")
            if c.function.name == "click":
                got = ids.get(int(a["element"])) if a.get("element") is not None else f"label:{a.get('label')}"
                break
        print(json.dumps({"screen": screen, "task": target, "ms": ms, "clicked": got, "ok": got == target,
                          "tools": [c.function.name for c in calls]}, ensure_ascii=False), flush=True)
