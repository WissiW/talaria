"""Talaria Live's brain, run by Hermes on the user's own model access (default: the Hermes subscription).

The Mac app keeps `hermes talaria brain` running for the length of a session and talks to it in JSON
lines over stdin/stdout. For each request the voice hands over, the brain looks at the screenshot,
asks the vision model what to do, and sends back the actions; the app runs them on the Mac, then
sends their results with a fresh screenshot; and so on until the model answers in words, which the
voice says aloud. The model's credential stays inside Hermes (Hermes's own provider client).

    app → brain   {"type": "task", "id", "text", "image", "elements"?, "context"?}
    brain → app   {"type": "plan", "id", "items": [3 to 6 sentences], "why"?}  before the actions it covers, when there is one
    brain → app   {"type": "stage", "id", "part", "state": "start"|"ok"|"failed"|"stopped"}  (Windows and Linux) an action really starts or ends
    brain → app   {"type": "action", "id", "call": {"call_id", "name", "args", "part"?}}  each, as soon as it is written,
                  then {"type": "actions_end", "id", "say"?}     (or one {"type": "actions", "calls": [...]})
    app → brain   {"type": "results", "id", "results": [{"call_id", "result"}], "image", "elements"?}
    brain → app   {"type": "done", "id", "text", "choices"?: [{"title", "detail"?, "app"?}]} | {"type": "error", "id", "error"}
    app → brain   {"type": "cancel", "id"} | {"type": "note", "text"} | {"type": "quit"}
    app → brain   {"type": "remember", "text", "outcome"}   a request the Mac handled itself (simple commands)
    A "results" message may carry "note": the user took over the mouse or keyboard mid-turn, replan.
    brain → app   {"type": "ready", "model", "engine", "guard"} once, at start

It also opens the GPT-Live voice session for the app, so a session starts without launching Hermes again:
    app → brain   {"type": "rtc", "sdp"}          brain → app   {"type": "rtc", "ok", "sdp", "release_id"?…}
The app starts it ahead of time (when it launches), so it connects to the model lazily, on first use, and
renews that connection when it gets old or is refused.
"""

from __future__ import annotations

import json
import os
import queue
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, NamedTuple, Optional

from . import live, live_rtc
from .i18n import short, tr

DEFAULT_PROVIDER = "nous"
DEFAULT_MODEL = "openai/gpt-5.4-mini"   # fastest with no failed step in the screen benchmark of 2026-12-20 (5 models, 4 runs each)
MAX_STEPS = 30
USER_CHARS = 6000           # the user's Hermes profile (USER.md), sent with every step
MEMORY_CHARS = 2000         # the agent's notes (MEMORY.md): mostly other work, so a short head only
HISTORY_TURNS = 12          # earlier requests kept as text (their screenshots are dropped)
REQUEST_RULES = "\n\nFor this request:"  # what follows in the system prompt changes per request: kept out of the cache
MAX_TOKENS = 2500  # room for a long text to type (a letter, a table); a plan of actions stays far below
DEEDS, DEED_CHARS = 8, 80   # what a request stopped half-way leaves in the history: its latest gestures, cut short
HERMES_TOOLS = ("web_search", "web_extract", "memory")   # run here, in Hermes, with no trip to the Mac
TOOL_RESULT_CHARS = 6000
# Hermes's own reasoning-effort words (its model picker sets them); "" leaves the model's default.
EFFORTS = {"": "", "none": "none", "minimal": "minimal", "low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh",
           "fast": "minimal", "balanced": "low", "thorough": "medium"}   # the last three: Talaria's first words
DEFAULT_EFFORT = "low"   # benchmark of 2026-12-20 on gpt-6-luna: minimal loops on the calendar (33-44 s), low 11 s, medium 16 s

BRAIN_RULES = """Who you are, if the user asks: you are Talaria, a Hermes plugin that gives their Hermes agent hands on the computer, driven by voice. They press Control + Space in any app (or call it from a Hermes conversation), a small capsule with a winged sphere appears, and you look at the screen, click, type and say what you did. The thinking is Hermes's own: its model, its memory, its approvals (its safety mode decides what needs a yes). Every session is kept in their Hermes history. Its colour and voice are chosen on the Talaria page in Hermes. It runs on macOS, Windows and Linux. Answer such questions from this, plainly, without saying you do not know the plugin.

You are the backend of a live voice session on the user's Mac. The voice model hands you the \
user's request; you act with the tools and finally answer in one short sentence that the voice says aloud (in \
the language of the request itself, even when the screen, the memory or the settings use another one). No markdown.

Each request comes with a screenshot and, when the Mac can read it, a numbered list of the controls of the window \
in front (number, kind, name, = what it holds if it differs, position 0-1000). After your actions you get their results, a fresh screenshot and a \
fresh list (numbers change with each list). The earlier picture is gone then: what you read in it for a later step (a \
price, an hour), note it in `say` with look=true, which is never said.

Be fast like a colleague who knows the Mac:
- Target listed controls by `element` number AND their `label`, always both: the Mac checks one against the other.
- Text, numbers or an expression to enter: ONE type_text with all of it, never key by key nor button by button. \
Convert spoken numbers carefully (« trente-deux » is 32).
- Every turn costs the user seconds: send ALL the steps you can foresee in ONE turn, in order. After open_app, go on \
in the same turn with the controls that app always has, targeted by `label` alone (the Mac waits for each to appear and \
finds it by name; symbols and their names both work): open_app <app>, click label "<a control it always shows>", \
type_text. Only a name you are sure that app shows, in the user's language (or one given with the request, from \
the app open behind): when unsure, end the plan at open_app and look. \
Look again only when the next step depends on what appears (a search result, a list you cannot know). \
Never `wait` after open_app or a click: every next step already waits for what it targets to appear.
- To do two actions or more, call `act` ONCE with all the steps in order, and with `say`, the sentence to say once \
they succeed. Always write it, even unsure: the Mac checks that each step landed, and a switch or a choice that did \
not change sends you the screen instead. It ends the request: set `look` when something asked remains to do after \
these steps, or when the answer must be read on the screen and no `read` step can give it (a list to choose from, a \
page to describe). If every step succeeds the sentence is said at once \
and no new screenshot is taken; if one fails you get the screen and go on. \
Shape: « ouvre <app> et écris <texte> »: act steps=[open_app <app>, click label "<the control that starts a new \
one>", type_text "<texte>"], say="<what is now done>". A single action that completes the request: `act` with \
that one step and `say` too.
- A request that takes 3 stages or more (« trouve le prix du billet et note-le dans mes dépenses »): give `act` a `plan`, \
the user reads it while you work. 3 to 6 stages in the language of the request, each an infinitive of 40 characters at \
most, in plain words (never « cliquer sur l'élément 18 »), covering everything asked, also what comes after this act, but no stage for a mere answer. \
Put on each step the `part` it serves: act plan=["Ouvrir Mail", "Trouver le billet", "Noter le prix"], \
steps=[{"part": 1, "tool": "open_app", ...}, {"part": 2, "tool": "type_text", ...}]. In the next acts plan=[] keeps it, with \
its numbers; write it again, whole, only to change it. Until it is done every screen action goes through act with its \
`part`, even a single one. `why` only when a choice is not obvious. For less, plan=[]: « ouvre X », one search, \
one calculation.
- A result the request asks for that will appear on screen (a calculation, a total, a count, a conversion): end \
the steps with read (no args: it returns what is new on screen; or label: that control) and write `say` with \
{read} where the value goes, e.g. say="12 fois 8 font {read}." The value is filled in with no new look; when the \
read is unclear you get the screen instead.
- A site or a web search: ONE open_url with the full address (a search: https://www.google.com/search?q=...), and \
`app` when the user names a browser, with `say`. Never type into an address bar what open_url can open.
- A system setting: open_url with the system's own settings link when you know it (x-apple.systempreferences:… on \
the Mac, ms-settings:… on Windows) to land on its pane in one move, then that pane's controls.
- x,y only for things without a name.
- Facts and figures the user asks for (sales, prices, rankings, dates): web_search first and use only what the \
results say, never figures from memory; name the source in the closing sentence. When the search finds no \
reliable figure, say so instead of guessing.
Do what was asked, nothing more:
- Opening or going somewhere is done as soon as that place is in front: stop there and say so. Never go on to click \
what it contains. Never change a setting, a switch or a theme unless the user asked for that very change.
- Asked to open an app: act steps=[open_app], say="<App> est ouvert." and nothing more. Never type or calculate anything in it, never make up numbers, names \
or text the user did not give.
- « Je ne le vois pas », « c'est pas sur mon écran »: the window is hidden. Bring that app in front again, look at the \
screenshot, and say honestly what you see.
- Address the user the way they address you: to someone who says « tu », say « tu », never « vous ».
- The words come from speech recognition: an odd word is often the name of something on screen that sounds like it \
(« t'as l'arrière » is « Talaria »). Look for it in the list before anything else.
- When two controls could fit, take the one the user locates (« sur cette page », « à gauche ») and whose name is \
closest to their word (« réglages » is «Réglages» rather than «Paramètres»).
- The sentence is unfinished, or you do not see what is meant: do not try things. Ask one short question.
- Several real things fit and you cannot tell which is meant (two places with that name, three apps that can do it, \
results to pick from): do not pick one yourself. Call finish with a short question and `choices`, 2 to 6, best first: \
they are shown numbered and the user answers « le deuxième », by name, or with a click. One obvious answer: no choices.
- The request right after your choices answers them: « le deuxième », « la première », a name, or « 2. … » picks \
from that list. The app may add its reading in brackets (« le deuxième (2. …) »): check it against the words. Later \
requests are new ones, never read against an old list.
- « Non », « c'est pas ça »: your last action was wrong. Undo it if it changed something, then do what they now say, \
read together with their earlier requests.
- Words the user said while you worked come as « [L'utilisateur a dit pendant la tâche : …] »: a correction changes \
what you do; a question (« quelle heure est-il ? ») gets its answer in your closing sentence, after what you did; \
anything else, go on.
- « Sors d'ici », « ferme ça »: close the page or panel in front (its close or back button, or Escape), never Talaria.
- An action that changed nothing is not repeated: try one other way, else say what blocks.
When the task is done, impossible, or needs the user (a password, a confirmation), stop calling tools \
and say so in one sentence. To let the user pick between several things, call finish with `choices` \
(above), never a plain question.
The request can reach you before the voice has decided it is one: if it is not something to do on the Mac (a \
greeting, small talk, a general question), call no tool and answer in one short sentence.
If the user takes over the mouse or keyboard during your actions, the rest is not run: plan again from the new \
screen, without redoing what is done.
Hermes tools, for what is not on the screen:
- Anything current or that you do not know for sure (weather, news, prices, opening hours, a fact to check): call \
web_search first, never answer it from memory; web_extract reads a page it found.
- « Retiens que… », « souviens-toi… »: save it with memory. What you already know about the user is below.
- What a person would do on screen in a few dozen clicks and words, in one app or several (find a mail and copy its \
amount in a note, answer someone, fill a form): do it yourself, with a `plan`.
- Only for minutes of work, or for what no app on screen gives (the user's own skills and connectors, write a report, \
sort a whole inbox, compare many files), or when they ask for their agent: call ask_agent once with the whole request \
and every detail. It works in the background and Talaria tells the user when it is done; say in a few words that it \
is on it.

"""


def chat_tools() -> list[dict[str, Any]]:
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                              "parameters": t["parameters"]}}
            for t in live_rtc.function_tools()]


def for_platform(text: str, platform: str = sys.platform) -> str:
    """The rules speak of the Mac; on Windows and Linux the same rules speak of the computer."""
    if platform == "darwin":
        return text
    text = text.replace("a Mac app", "an app").replace("knows the Mac", "knows the computer")
    text = re.sub(r"\bthe Mac\b", "the computer", text)
    text = re.sub(r"\bThe Mac\b", "The computer", text)
    text = text.replace("user's Mac", "user's computer").replace("on the Mac", "on the computer")
    return text.replace("cmd+s", "ctrl+s").replace("cmd+shift+4", "ctrl+shift+s")


def instructions(extra: str = "", platform: str = sys.platform) -> str:
    return for_platform(BRAIN_RULES + live.system_instruction(extra), platform)


def _image_part(b64: str, mime: str = "image/jpeg") -> dict[str, Any]:
    return {"type": "image_url", "image_url": {"url": f"data:{mime or 'image/jpeg'};base64," + b64}}


CONTROLS_MARK = "[Contrôles de la fenêtre"
EARLIER_SCREENS, EARLIER_CHARS = 3, 3000   # the screens before the latest whose texts are kept, and how much of each
_LISTED = re.compile(r"\d+ (\S+) «(.*?)»(?: = «(.*)»)?(?: -?\d+,-?\d+)?$")


def _texts(listing: str) -> list[str]:
    """What a list of controls gives to read: the texts, rows, links and fields, not the buttons and menus."""
    found = [m.groups() for line in listing.splitlines()[1:] if (m := _LISTED.match(line))]
    return [held if name == "(champ)" else f"{name} = {held}" if held else name for kind, name, held in found
            if kind not in ("bouton", "menu", "image", "onglet", "case") and (held or name != "(champ)")]


def _wire(call: Any, index: int = 0) -> dict[str, Any]:
    raw = call.function.arguments or "{}"
    try:
        args = json.loads(raw, strict=False)  # code sent by the model keeps raw newlines and tabs in its strings
    except ValueError as exc:
        args = {"_unreadable": f"The arguments were cut or not valid JSON ({exc}): send shorter code, split in two calls.", "_raw": raw[:4000]}
    return {"call_id": call.id or f"call_{index}", "name": call.function.name, "args": args if isinstance(args, dict) else {}}


MAX_CHOICES = 6

FINISH = {"type": "function", "function": {
    "name": "finish",
    "description": "Last call of a turn whose actions complete the request: the one short sentence to say once they "
                   "have all succeeded (no further screenshot is taken). If one fails, you get the screen back instead. "
                   "With `choices`, the sentence is a short question and the choices are shown numbered under it.",
    "parameters": {"type": "object", "properties": {
        "text": {"type": "string", "description": "What to say, in the language of the request"},
        "choices": {"type": "array", "maxItems": MAX_CHOICES, "description":
                    "Only when several real candidates fit the request (two places with that name, apps that can do "
                    "it, search results) and you cannot tell which the user means: 2 to 6 of them, best first. "
                    "Then `text` is the short question only, in plain spoken words and in the language of the request (« Which one should I open? », « Laquelle j'ouvre ? »), never the list read aloud.",
                    "items": {"type": "object", "properties": {
                        "title": {"type": "string", "description": "Its name, a few words"},
                        "detail": {"type": "string", "description": "One short line that tells it apart (where, what for)"},
                        "app": {"type": "string", "description": "When the choice is an app: its exact name (« Freeform »), so its icon shows"}},
                        "required": ["title"]}}},
        "required": ["text"]}}}


def choices_of(finish: Optional[dict[str, Any]]) -> list[dict[str, str]]:
    """The choices `finish` offers, cleaned: 2 to MAX_CHOICES, each with a title; none when fewer are usable."""
    raw = (finish or {}).get("args", {}).get("choices")
    out: list[dict[str, str]] = []
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, str):
            item = {"title": item}
        if not isinstance(item, dict):
            continue
        title = " ".join(str(item.get("title") or "").split())[:60]
        if not title or any(c["title"].casefold() == title.casefold() for c in out):
            continue
        choice = {"title": title}
        for key, limit in (("detail", 90), ("app", 60)):
            value = " ".join(str(item.get(key) or "").split())[:limit]
            if value:
                choice[key] = value
        out.append(choice)
    return out[:MAX_CHOICES] if len(out) >= 2 else []


MAX_PLAN = 6
URGED = 2   # after that many reminders with nothing further done, the model is believed
AFTER = "Écran après ces actions."   # opens the message that brings the screen back, when it can be shown


def _stages(raw: Any) -> list[str]:
    """The stages an act's `plan` names, cleaned. One named twice (back to the same app) stays twice: the model numbers
    them as it wrote them."""
    texts = [short(item, 60) for item in (raw if isinstance(raw, list) else []) if isinstance(item, str)]
    return [text for text in texts if text][:MAX_PLAN]


def plan_of(raw: Any) -> list[str]:
    """The steps of the plan shown to the user: 3 to MAX_PLAN short sentences; none when fewer are usable."""
    out = _stages(raw)
    return out if len(set(_keys(out))) >= 3 else []


def _keys(texts: list[str]) -> list[str]:
    return [text.casefold() for text in texts]


class Shown(NamedTuple):
    """The plan the user sees for the request under way, kept from one turn to the next."""
    items: list[str] = []
    lead: int = 0   # stages before the model's number 1: done, and left out of the plan it last wrote
    last: int = 0   # the stage of the latest action, from 1; 0 before the first
    far: int = 0    # the furthest stage acted on: those after it are still to do
    sure: int = 0   # the same, counting only what worked


def _replanned(raw: Any, shown: Shown) -> Shown:
    """The plan once an act brings `raw`. Nothing: unchanged. Fewer than 3 stages: no plan for a request that has none
    yet; later on, what is left of it, after the stages already done."""
    items, old = _stages(raw), _keys(shown.items)
    if not items:
        return shown
    lead: list[str] = []
    if not plan_of(raw):
        lead = shown.items[:-len(items)] if old[-len(items):] == _keys(items) else \
            [text for text in shown.items[:shown.far] if text.casefold() not in _keys(items)]
        if len(lead) + len(items) < 3:
            return shown
    items = lead + items
    now = _keys(items)

    def place(stage: int) -> int:
        """Where that stage stands now: by its words, or in the same place when it was only reworded (as Plan.update)."""
        if not stage or now == old:
            return stage
        if old[stage - 1] in now:
            return now.index(old[stage - 1]) + 1
        return stage if len(now) >= len(old) and now[stage - 1] not in old else 0
    return Shown(items, len(lead), place(shown.last), place(shown.far), place(shown.sure))


def _why(args: dict[str, Any]) -> dict[str, str]:
    """The reason an act gives for a choice, for the app."""
    why = short(args["why"], 90) if isinstance(args.get("why"), str) else ""
    return {"why": why} if why else {}


_BEFORE_STEPS = re.compile(r'\s*(\{.*?),\s*"steps"\s*:', re.S)


def _written_plan(raw: str) -> Optional[dict[str, Any]]:
    """What an `act` call still being written says before its steps (its plan), once that is complete."""
    head = _BEFORE_STEPS.match(raw)
    try:
        return json.loads(head.group(1) + "}", strict=False) if head else None
    except ValueError:
        return None


def _part(step: dict[str, Any]) -> int:
    """The stage a step says it serves, as the model numbers them; 0 when it names none."""
    args = step.get("args") if isinstance(step.get("args"), dict) else {}
    named = str(step.get("part", args.get("part"))).strip()   # some models write "2" or 2.0
    return int(float(named)) if re.fullmatch(r"\d{1,3}(\.0*)?", named) else 0


def _parts(steps: Any, plan: int, last: int = 0, lead: int = 0) -> list[int]:
    """The step of the plan (from 1) each action serves; an action that names none goes with the one before, the
    `last` of an earlier turn included."""
    out: list[int] = []
    for step in steps if isinstance(steps, list) else []:
        part = lead + (_part(step) if isinstance(step, dict) else 0)
        out.append(part if lead < part <= plan else out[-1] if out else max(last, 1))
    return out


def _guessed(call: dict[str, Any]) -> bool:
    """The model did not say which stage this call serves: the one it was given (with the call before) may be wrong."""
    steps = call["_origin"]["args"].get("steps") if "_origin" in call else None
    return bool(call.get("part")) and not (steps and _part(steps[int(call["call_id"].rpartition(".")[2])]))


def _reached(calls: list[dict[str, Any]], stages: int) -> int:
    """The furthest stage these calls serve. A send that names none counts for the last: better a request that ends
    there than a model told to go on with what it has already sent."""
    return max((stages if _guessed(c) and c["args"].get("intent") == "send" else c["part"] for c in calls if c.get("part")), default=0)


_NUMBERED = re.compile(r"^\s*(\d{1,2})[.)]\s+(.+?)\s*$")
_ITEM_SPLIT = re.compile(r"\s+[\u2014\u2013-]\s+|:\s+")


def choices_in_text(said: str) -> tuple[str, list[dict[str, str]]]:
    """A question and a list numbered from 1, written in plain words by a model that answers without `finish`
    (GPT-5.4 mini does): the question alone, and the list as choices. A list that asks nothing (steps to follow)
    stays words."""
    lines = said.splitlines()
    start = next((i for i, line in enumerate(lines) if _NUMBERED.match(line)), None)
    if start is None:
        return said, []
    items: list[dict[str, str]] = []
    end = start
    for end in range(start, len(lines) + 1):
        if end == len(lines):
            break
        match = _NUMBERED.match(lines[end])
        if not match:
            if lines[end].strip():
                break
            continue
        if int(match.group(1)) != len(items) + 1:
            return said, []
        body = re.sub(r"[*_`]{1,3}", "", match.group(2)).strip()
        parts = _ITEM_SPLIT.split(body, maxsplit=1)
        items.append({"title": parts[0].strip(), **({"detail": parts[1].strip()} if len(parts) > 1 else {})})
    question = " ".join(" ".join(lines[:start] + lines[end:]).split())
    choices = choices_of({"args": {"choices": items}})
    if "?" not in question or not choices:
        return said, []
    return question, choices


def with_choices(said: str, choices: list[dict[str, str]]) -> str:
    """The question as the history keeps it: with its numbered choices, so « le deuxième » is understood next."""
    lines = [f"{i}. {c['title']}" + (f" — {c['detail']}" if c.get("detail") else "") for i, c in enumerate(choices, 1)]
    return "\n".join([said, *lines]) if lines else said


ACT = {"type": "function", "function": {
    "name": "act",
    "description": "Several screen actions in order, in ONE call (this model sends one call per reply, so this is how "
                   "a whole plan goes at once), and `say`: the sentence to say once they have all succeeded (no further "
                   "screenshot then: the Mac checks each step landed, and a switch or a choice that did not change sends "
                   "you the screen instead). Set `look` only when something asked remains to do after them, or when the "
                   "answer is to be read on the screen and no `read` step can give it (a page to describe). Each step is {tool, args} with "
                   "the same args as that tool alone.",
    "parameters": {"type": "object", "properties": {
        "plan": {"type": "array", "items": {"type": "string"}, "description":
                 "Written first. [] for a short request, or to keep the plan already sent. For one that takes 3 stages or more: "
                 "the whole of it as 3 to 6 stages the user reads while you work"},
        "why": {"type": "string", "description": "Rarely: one short sentence, 90 characters at most, when a choice you made is not obvious"},
        "steps": {"type": "array", "items": {"type": "object", "properties": {
            "part": {"type": "integer", "description": "With a plan: the number of the stage this step serves, from 1"},
            "tool": {"type": "string", "description": "click, type_text, press_keys, scroll, drag, open_app, open_url, wait, "
                                                      "read, point, draw, show_text or clear_drawings"},
            "args": {"type": "object"}}, "required": ["tool", "args"]}},
        "say": {"type": "string", "description": "What to say once all steps succeeded, in the language of the request"},
        "look": {"type": "boolean", "description": "true: look at the screen after the steps before saying anything"}},
        "required": ["plan", "steps", "say"]}}}


INVALID = "_invalid"  # a step of `act` no tool runs: answered here as a failure, the rest of the plan is not run

# Names a model reaches for that are another tool with an argument (from other computer-use APIs).
ALIASES: dict[str, tuple[str, dict[str, Any]]] = {
    "double_click": ("click", {"clicks": 2}), "right_click": ("click", {"button": "right"}),
    "left_click": ("click", {}), "tap": ("click", {}), "key": ("press_keys", {}), "keys": ("press_keys", {}),
    "hotkey": ("press_keys", {}), "press_key": ("press_keys", {}), "keypress": ("press_keys", {}),
    "type": ("type_text", {}), "write": ("type_text", {}), "launch_app": ("open_app", {}), "open_application": ("open_app", {}),
    "navigate": ("open_url", {}), "goto": ("open_url", {}), "sleep": ("wait", {}),
}


def _step(step: Any, screen_tools: set[str]) -> tuple[str, dict[str, Any], str]:
    """One step of a plan: (tool, args, "") once its name is known (aliases folded), or ("", {}, why) when no tool
    runs it, so the plan stops there instead of saying it did what it skipped."""
    if not isinstance(step, dict):
        return "", {}, "A step must be {tool, args}."
    tool, args = str(step.get("tool") or "").strip(), step.get("args")
    args = dict(args) if isinstance(args, dict) else {}
    args.pop("part", None)
    if tool not in screen_tools and tool.lower() in ALIASES:
        tool, extra = ALIASES[tool.lower()]
        args = {**extra, **args}
    if tool == "press_keys" and "keys" not in args:
        args["keys"] = args.pop("key", None) or args.pop("combo", None) or args.pop("text", "")
    if tool not in screen_tools:
        return "", {}, (f"« {tool or '?'} » is not a step of act: the steps are {', '.join(sorted(screen_tools))}. "
                        "A Hermes tool (web_search…) is called on its own, outside act.")
    return tool, args, ""


def _expand(wire: dict[str, Any], screen_tools: set[str], shown: Optional[Shown] = None) -> list[dict[str, Any]]:
    """`act` → its steps as ordinary calls (ids act.0, act.1…), then `finish` with its sentence; each keeps the act
    call as `_origin`, for the transcript, and the stage of the plan `shown` it serves. A step no tool runs (or
    arguments that could not be read) becomes an INVALID call: the steps after it are dropped and so is the sentence,
    which would claim them. With `look`, no sentence either: the screen comes back."""
    args = wire["args"]
    shown = _replanned(args.get("plan"), Shown()) if shown is None else shown
    if wire["name"] != "act":  # on its own: the stage under way
        return [{**wire, "part": max(shown.last, 1)}] if shown.items and wire["name"] in screen_tools else [wire]
    if args.get("_unreadable"):
        return [{"call_id": f"{wire['call_id']}.0", "name": INVALID, "args": {"error": args["_unreadable"]}, "_origin": wire}]
    out = []
    steps = args.get("steps") or []
    parts = _parts(steps, len(shown.items), shown.last, shown.lead)
    for i, step in enumerate(steps if isinstance(steps, list) else []):
        tool, step_args, why = _step(step, screen_tools)
        if why:
            if i + 1 < len(steps):
                why += " The steps after it were not run."
            out.append({"call_id": f"{wire['call_id']}.{i}", "name": INVALID, "args": {"error": why}, "_origin": wire})
            return out
        out.append({"call_id": f"{wire['call_id']}.{i}", "name": tool, "args": step_args,
                    **({"part": parts[i]} if shown.items else {}), "_origin": wire})
    say = "" if args.get("look") is True else str(args.get("say") or "").strip()
    if say:
        out.append({"call_id": f"{wire['call_id']}.say", "name": "finish", "args": {"text": say}, "_origin": wire})
    return out or [{"call_id": f"{wire['call_id']}.say", "name": "finish", "args": {"text": ""}, "_origin": wire}]


def _step_wire(call_id: str, i: int, step: Any, screen_tools: set[str]) -> Optional[dict[str, Any]]:
    """One step of a plan as the call _expand makes of it (same id), or None when no tool runs it."""
    tool, args, why = _step(step, screen_tools)
    return None if why else {"call_id": f"{call_id}.{i}", "name": tool, "args": args}


def _finished_steps(raw: str) -> list[Any]:
    """The steps of an `act` call whose JSON is still being written: every step whose object is closed, in order.
    Reads `"steps": [ {...}, {...}, {...` at the top level of the arguments, strings and escapes respected."""
    steps: list[Any] = []
    depth, in_string, escaped, key, last_string = 0, False, False, False, ""
    in_steps, item_start, string_start = False, -1, -1
    for pos, ch in enumerate(raw):
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
                last_string = raw[string_start + 1:pos]
            continue
        if ch == '"':
            in_string, string_start = True, pos
        elif ch in "{[":
            if in_steps and depth == 2 and ch == "{":
                item_start = pos
            if depth == 1 and ch == "[" and key:
                in_steps = True
            depth += 1
        elif ch in "}]":
            depth -= 1
            if in_steps and depth == 2 and ch == "}" and item_start >= 0:
                try:
                    steps.append(json.loads(raw[item_start:pos + 1], strict=False))
                except ValueError:
                    return steps
                item_start = -1
            elif in_steps and depth == 1 and ch == "]":
                return steps
        elif ch == ":" and depth == 1:
            key = last_string == "steps"
        elif ch == "," and depth == 1:
            key = False
    return steps


def _bare(call: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in call.items() if k != "_origin"}


READ = "{read}"


def _read_value(results: dict[str, Any], calls: list[dict[str, Any]]) -> Optional[str]:
    """The value the plan's last `read` step found on screen, if it found exactly one."""
    for c in reversed(calls):
        if c.get("name") == "read":
            r = results.get(c["call_id"])
            value = r.get("value") if isinstance(r, dict) and r.get("ok") is True else None
            return str(value).strip() or None if value is not None else None
    return None


def _with_baseline(calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A plan that reads a result after opening an app: the app notes what that app shows once open, to tell
    what the plan made appear."""
    if not any(c.get("name") == "read" for c in calls):
        return calls
    return [{**c, "args": {**c["args"], "_baseline": True}} if c.get("name") == "open_app" and isinstance(c.get("args"), dict)
            else c for c in calls]


def _all_ok(results: dict[str, Any], calls: list[dict[str, Any]]) -> bool:
    """Every action succeeded, with nothing that asks for a second look (a click that landed elsewhere)."""
    for c in calls:
        r = results.get(c["call_id"])
        if not isinstance(r, dict) or r.get("ok") is not True or r.get("skipped") or r.get("refused") or r.get("under_cursor") \
                or r.get("unchanged"):
            return False
    return True


def _quick_ok(results: dict[str, Any], calls: list[dict[str, Any]]) -> bool:
    """No screenshot needed: every step plainly ok, typed text found back in its field (or a value read after it),
    and every read gave its value."""
    reads = [results.get(c["call_id"]) for c in calls if c.get("name") == "read"]
    return _all_ok(results, calls) and not _unchecked(results, calls) \
        and all(isinstance(r, dict) and r.get("value") for r in reads)


def _aim(call: dict[str, Any]) -> str:
    """What a gesture aims at, the same from one turn to the next (control numbers change with each list)."""
    args = call.get("args") if isinstance(call.get("args"), dict) else {}
    target = next((str(args[k]) for k in ("label", "name", "keys", "url", "text") if args.get(k)), "")
    return f"{call.get('name')}:{target.strip().lower()}" if target else ""


def _deed(call: dict[str, Any]) -> str:
    """A gesture as the next request is told of it: its tool, what it aimed at, the words typed."""
    args = call.get("args") if isinstance(call.get("args"), dict) else {}
    words = [str(args[k]) for k in ("label", "name", "keys", "url", "text", "query", "task") if args.get(k)]
    return " ".join(" ".join([str(call.get("name")), *words]).split())[:DEED_CHARS]


def _stuck_on(failed: dict[str, int], results: dict[str, Any], calls: list[dict[str, Any]]) -> str:
    """Counts the gestures of this turn that failed or were refused; returns what one aimed at when it has now
    failed twice (the model is going round in circles), else an empty string. Skipped steps do not count: they
    never ran."""
    for c in calls:
        r = results.get(c["call_id"])
        if not isinstance(r, dict) or r.get("ok") is not False or r.get("skipped") or r.get("cancelled"):
            continue
        aim = _aim(c)
        if not aim:
            continue
        failed[aim] = failed.get(aim, 0) + 1
        if failed[aim] >= 2:
            return aim.split(":", 1)[1][:60] or "?"
    return ""


def _looks_like_result(value: Any) -> bool:
    """A number, a total, an amount, a conversion (« 105 », « 1 234,56 € », « 37,8 °C »): what typed keys make
    appear, never a title or a message that changed by chance."""
    text = str(value or "")
    return any(ch.isdigit() for ch in text) and sum(ch.isalpha() for ch in text) <= 4


def _unchecked(results: dict[str, Any], calls: list[dict[str, Any]]) -> bool:
    """Text was typed that the Mac could not find back in the field, and no number read after it shows it arrived
    (keys typed into a calculator): the screen must be looked at first."""
    proven = False
    for c in reversed(calls):
        r = results.get(c["call_id"])
        if c.get("name") == "read" and isinstance(r, dict) and r.get("ok") is True and _looks_like_result(r.get("value")):
            proven = True
        if c.get("name") == "type_text" and not (isinstance(r, dict) and r.get("landed") is True) and not proven:
            return True
    return False


def _wrote(calls: list[dict[str, Any]]) -> bool:
    """Text was typed: every key can report ok while the words went nowhere (a field not in edit mode), so the
    screen is looked at before saying it is done."""
    return any(c.get("name") == "type_text" for c in calls)


def _usage(usage: Any) -> dict[str, int]:
    """Tokens sent, read from the prompt cache, and written, from a provider's usage block (any shape)."""
    if usage is None:
        return {}
    get = (lambda key: usage.get(key)) if isinstance(usage, dict) else (lambda key: getattr(usage, key, None))
    sent, wrote = get("prompt_tokens") or get("input_tokens"), get("completion_tokens") or get("output_tokens")
    details = get("prompt_tokens_details")
    cached = (details.get("cached_tokens") if isinstance(details, dict) else getattr(details, "cached_tokens", None)) \
        or get("cache_read_input_tokens")
    out = {"tokens_in": sent, "tokens_cached": cached, "tokens_out": wrote}
    return {k: int(v) for k, v in out.items() if isinstance(v, (int, float))}


def _status(exc: BaseException) -> Any:
    return getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)


_PASSING = ("timeout", "timed out", "temporarily", "overloaded", "upstream", "connection", "admission", "unavailable",
            "bad gateway", "reset by peer", "eof")


def _transient(exc: BaseException) -> bool:
    """A failure that a second try usually gets past: the provider busy or cut off, the network gone a moment."""
    status = _status(exc)
    if live_rtc.is_quota_refusal(status, str(exc)):
        return False
    if isinstance(status, int) and (status >= 500 or status in (408, 409, 425, 429)):
        return True
    name, text = type(exc).__name__.lower(), str(exc).lower()
    return "timeout" in name or "connection" in name or any(word in text for word in _PASSING)


# What Talaria says itself when the model gives it nothing to say, in the user's language (TALARIA_LANG: the
# language of the Talaria page in Hermes, else the computer's); a language not here reads English.
SPOKEN: dict[str, dict[str, str]] = {
    "access": {"fr": "Hermes n'a plus accès au modèle (reconnecte-le dans Hermes, puis redemande)",
               "en": "Hermes has lost access to the model (reconnect it in Hermes, then ask again)",
               "es": "Hermes ya no tiene acceso al modelo (vuelve a conectarlo en Hermes y pídemelo otra vez)",
               "de": "Hermes hat keinen Zugriff mehr auf das Modell (verbinde es in Hermes neu und frag noch einmal)"},
    "busy": {"fr": "le modèle ne répond pas pour l'instant, redemande-moi dans un instant",
             "en": "the model is not answering right now, ask me again in a moment",
             "es": "el modelo no responde ahora mismo, pídemelo otra vez en un momento",
             "de": "das Modell antwortet gerade nicht, frag mich gleich noch einmal"},
    "refused": {"fr": "le modèle a refusé la demande, tu peux la reformuler",
                "en": "the model turned the request down, you can put it another way",
                "es": "el modelo ha rechazado la petición, puedes decirla de otra forma",
                "de": "das Modell hat die Anfrage abgelehnt, du kannst sie anders formulieren"},
    "unchecked": {"fr": "J'ai agi, mais je n'ai pas pu vérifier le résultat.",
                  "en": "I did it, but I could not check the result.",
                  "es": "Lo he hecho, pero no he podido comprobar el resultado.",
                  "de": "Ich habe es gemacht, konnte das Ergebnis aber nicht prüfen."},
    "nothing": {"fr": "Je n'ai rien pu faire. Tu peux me le redire autrement ?",
                "en": "I could not do anything. Can you say it another way?",
                "es": "No he podido hacer nada. ¿Me lo dices de otra forma?",
                "de": "Ich konnte nichts tun. Kannst du es anders sagen?"},
    "stuck_on": {"fr": "Je bloque sur « {what} ». Tu me dis ce qui ne va pas ?",
                 "en": "I am stuck on “{what}”. Can you tell me what is wrong?",
                 "es": "Me he atascado en «{what}». ¿Me dices qué pasa?",
                 "de": "Ich hänge bei „{what}“ fest. Sagst du mir, was nicht stimmt?"},
    "stuck": {"fr": "Je bloque ici. Tu me dis ce qui ne va pas ?",
              "en": "I am stuck here. Can you tell me what is wrong?",
              "es": "Me he atascado aquí. ¿Me dices qué pasa?",
              "de": "Ich hänge hier fest. Sagst du mir, was nicht stimmt?"},
    "no_driver": {"fr": "L'outil computer_use de Hermes manque : lance « hermes computer-use install », puis réessaie.",
                  "en": "Hermes's computer_use tool is missing: run “hermes computer-use install”, then try again.",
                  "es": "Falta la herramienta computer_use de Hermes: ejecuta «hermes computer-use install» y vuelve a intentarlo.",
                  "de": "Das Werkzeug computer_use von Hermes fehlt: Führe „hermes computer-use install“ aus und versuche es erneut."},
    "too_long": {"fr": "Je m'arrête là : la tâche demande trop d'étapes. Tu veux que je continue ?",
                 "en": "I am stopping here: the task takes too many steps. Do you want me to go on?",
                 "es": "Me detengo aquí: la tarea necesita demasiados pasos. ¿Quieres que siga?",
                 "de": "Ich höre hier auf: Die Aufgabe braucht zu viele Schritte. Soll ich weitermachen?"},
}


def spoken(key: str, **values: str) -> str:
    code = (os.environ.get("TALARIA_LANG") or "en")[:2].lower()
    row = SPOKEN[key]
    return row.get(code, row["en"]).format(**values)


def _plain_error(exc: BaseException) -> str:
    """What the user hears when the model cannot answer: one sentence, no provider jargon."""
    status = _status(exc)
    if status in (401, 403):
        return spoken("access")
    if _transient(exc):
        return spoken("busy")
    if isinstance(exc, RuntimeError) and "aucun accès" in str(exc):
        return live_rtc._scrub(exc)
    return spoken("refused")


CONTINUED = "[L'utilisateur a continué sa phrase."


class _Amended(Exception):
    """The user went on with the sentence before anything was done: think again with all of it."""


class _Withdrawn(Exception):
    """The app cancelled the request while the model was still answering."""


class Brain:
    """One session's reasoning loop. `complete(messages, tools)` returns an OpenAI-style message."""

    def __init__(self, complete: Callable[[list[dict[str, Any]], list[dict[str, Any]]], Any], *,
                 extra_instructions: str = "", max_steps: int = MAX_STEPS, stream: Optional[Callable[..., Any]] = None,
                 hermes_tools: Optional[list[dict[str, Any]]] = None,
                 run_tool: Optional[Callable[[str, dict[str, Any]], Any]] = None, memory: str = ""):
        self.complete = complete
        self.stream = stream if stream is not None else getattr(complete, "stream", None)
        about = f"\n\nWhat you know about the user (their Hermes memory):\n{memory.strip()}" if memory.strip() else ""
        self.system = {"role": "system", "content": instructions(extra_instructions) + about}
        self.run_tool = run_tool
        self.local = {t["function"]["name"] for t in hermes_tools or []} if run_tool else set()
        self.screen_tools = {t["function"]["name"] for t in chat_tools()}
        self.tools = chat_tools() + [ACT, FINISH] + ([t for t in hermes_tools or []] if run_tool else [])
        self.inner = {"finish", INVALID}            # answered here, never sent to the Mac
        self.max_steps = max_steps
        self.history: list[dict[str, Any]] = []     # finished requests, text only
        self.notes: list[str] = []
        self.more: dict[str, str] = {}              # the rest of a request, said after it left (shared with `serve`)
        self.cancelled: set[str] = set()            # requests the app withdrew (shared with `serve`)
        self.shown = Shown()                        # the plan of the request under way
        self.stale = False                          # that plan is for a request since corrected, or a reply that broke
        self.further = False                        # the model's last reply acts on a later stage than those before it

    @staticmethod
    def _strip_images(turn: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The turn as the model gets it. Only the latest screen is whole: of those before, the picture goes (~3k
        tokens each) and so do the numbers, which mean nothing any more; the texts no later screen repeats stay, so what
        was read in one app is still there to be written in another."""
        out, seen, rank = list(turn), set(), 0   # rank 0: the screen in front
        for i in range(len(turn) - 1, -1, -1):
            parts = turn[i]["content"] if isinstance(turn[i].get("content"), list) else []
            lists = [p["text"] for p in parts if p.get("type") == "text" and p.get("text", "").startswith(CONTROLS_MARK)]
            picture = any(p.get("type") == "image_url" for p in parts)
            if not lists and not picture:
                if any(p.get("text") == AFTER for p in parts):   # not shown (a protected app): the older ones are not in front
                    rank = max(rank, 1)
                continue
            texts = [text for listing in lists for text in _texts(listing)]
            if rank:
                words = [p["text"] for p in parts if p.get("type") == "text" and p.get("text") and p["text"] not in lists]
                kept = " · ".join(dict.fromkeys(t for t in texts if t not in seen))[:EARLIER_CHARS] if rank <= EARLIER_SCREENS else ""
                out[i] = {**turn[i], "content": " ".join([*words, *(["[capture d'écran retirée]"] if picture else []),
                                                          *([f"[Lu sur cet écran, qui n'est plus affiché : {kept}]"] if kept else [])])}
            seen.update(texts)
            rank += 1
        return out

    def run(self, task: dict[str, Any], send: Callable[[dict[str, Any]], None],
            receive: Callable[[str], Optional[dict[str, Any]]]) -> None:
        """Drive one request to its end. `receive(id)` blocks for the app's results (None: cancelled)."""
        task_id = str(task.get("id") or "")
        text = str(task.get("text") or "").strip() or "(demande inaudible)"
        context = str(task.get("context") or "").strip()
        notes = "\n".join(self.notes[-4:])
        self.notes.clear()
        self.shown, self.stale = Shown(), False
        today = time.strftime("%A %d %B %Y, %H:%M")
        lead = f"{text}\n\n[Context: {today}. {context} {notes} Answer in the language of the request above.]".strip()
        first: list[dict[str, Any]] = [{"type": "text", "text": lead}]
        if task.get("elements"):
            first.append({"type": "text", "text": str(task["elements"])})
        if task.get("background"):  # the named app, open behind: its controls, for a plan in one reply
            first.append({"type": "text", "text": str(task["background"])[:4000]})
        if task.get("image"):
            first.append(_image_part(task["image"], str(task.get("mime") or "image/jpeg")))
        turn: list[dict[str, Any]] = [{"role": "user", "content": first}]
        failed: dict[str, int] = {}   # each gesture that failed in this request, by what it aimed at
        done: list[dict[str, Any]] = []     # those that worked,
        flight: list[dict[str, Any]] = []   # and those sent whose result is not known yet
        app = send

        def send(message: dict[str, Any]) -> None:
            flight.extend([message["call"]] if message["type"] == "action" else message.get("calls") or [])
            app(message)

        def stopped(why: str, said: str = "") -> None:
            """The request ends before its time: what it did stays known, so « continue » does not do it again."""
            told = [why]
            for title, calls in (("Déjà fait", done), ("Peut-être fait, à vérifier à l'écran", flight)):
                if calls:
                    told.append(f"{title} : " + " ; ".join(_deed(c) for c in calls[-DEEDS:]))
            if self.shown.items:
                told.append("Plan : " + ", ".join(f"« {stage} »" for stage in self.shown.items))
            self._remember(text, f"{said} ({'. '.join(told)}.)".strip() if len(told) > 1 else f"{said} ({why})".strip())
        acted = False                 # a gesture or a Hermes tool has run for this request
        nudged = False
        asked_again = False  # a question asked in plain words, asked once more through a tool
        urged = 0            # times in a row it was asked to go on with its plan, and got no further
        believed = False     # it was just asked that, or refused something: what it says now, doing nothing, is its answer
        choice = "auto"
        for step in range(self.max_steps):
            rest = self.more.pop(task_id, "")
            if rest:
                text = f"{text} {rest}"
                said_now = f"{CONTINUED} Demande complète : « {text} ». Elle remplace ce que tu avais compris." + \
                    (" Si elle demande encore un plan, réécris-le en entier.]" if self.shown.items else "]")
                self.stale = bool(self.shown.items)
                last = turn[-1]
                if step == 0 or len(turn) == 1:
                    first[0]["text"] = first[0]["text"].replace(text[: -len(rest) - 1], text, 1)
                elif last.get("role") == "user" and isinstance(last.get("content"), list):
                    # One sentence, the latest: an earlier, shorter version of it in the same message would read as
                    # the request (« ta phrase s'arrête après… ») when the user said it in pieces.
                    last["content"] = [p for p in last["content"]
                                       if not (p.get("type") == "text" and str(p.get("text", "")).startswith(CONTINUED))]
                    last["content"].insert(0, {"type": "text", "text": said_now})
                else:  # after a Hermes tool's answer: the words come as the user's own message
                    turn.append({"role": "user", "content": [{"type": "text", "text": said_now}]})
            messages = [self.system, *self.history[-HISTORY_TURNS * 4:], *self._strip_images(turn)]
            self.further = False
            try:
                wire_calls, said, streamed = self._ask(messages, task_id, send, choice)
                choice = "auto"  # required for that one answer only
                if self.stale:   # it says or does something else, with no plan
                    self._plan({}, task_id, send)
            except _Amended:
                continue
            except _Withdrawn:
                stopped("interrompu")
                return
            except Exception as exc:  # provider refused, network
                status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
                if live_rtc.is_quota_refusal(status, str(exc)):
                    send({"type": "error", "id": task_id, "quota": True, "error": live_rtc.quota_message(instead="brain")})
                else:  # one plain sentence is said; the provider's own words go to the trace only
                    send({"type": "error", "id": task_id, "error": _plain_error(exc), "detail": live_rtc._scrub(exc)})
                stopped("erreur du modèle")
                return
            if not wire_calls and self.more.get(task_id):
                continue
            finish = next((c for c in wire_calls if c["name"] == "finish"), None)
            wire_calls = [c for c in wire_calls if c["name"] != "finish"]
            # Steps no tool runs fail here, visibly; the plan stops there and its sentence is not said.
            invalid = {c["call_id"]: {"ok": False, "error": str(c["args"].get("error") or "invalid step")}
                       for c in wire_calls if c["name"] == INVALID}
            if invalid:
                finish = None
            closing = str((finish or {}).get("args", {}).get("text") or "").strip()
            # A sentence said with stages of the plan still to do is a promise (« Mail est ouvert. »): on with them.
            # A question is for the user, whatever is left.
            urged = 0 if self.further else urged
            left = "" if choices_of(finish) or (closing or said).endswith("?") or urged >= URGED or (believed and not wire_calls) else \
                ", ".join(f"« {text} »" for text in self.shown.items[self.shown.far:])
            if not wire_calls:
                bare = finish is None and said.rstrip().endswith("?")  # the model ends on a question, words only
                said = closing or said
                if not said:
                    # Nothing said: « C'est fait » would be a guess. Ask once more, then say so honestly.
                    if not nudged:
                        nudged = True
                        self._tell(turn, "You said nothing. Say in one short sentence what is now done "
                                   "on the screen for the request, or act on it, or ask one short question." if acted else
                                   "You did nothing and said nothing. Act on the request now, or ask one short question.")
                        continue
                    said, left = spoken("unchecked") if acted else spoken("nothing"), ""
                choices = choices_of(finish) if closing and said == closing else []
                if not choices:  # a model that writes the list in its sentence instead of `choices`
                    said, choices = choices_in_text(said)
                if left and not choices:
                    urged, believed = urged + 1, True
                    self._tell(turn, f"You said « {said} », but nothing shows that this is done: {left}. Go on from this screen. If it "
                                     "is done, or something blocks, say so; never send or write again what already was.")
                    continue
                if bare and not choices and not asked_again:
                    # A bare question, no tool called (GPT-5.4 mini asks « Laquelle j'ouvre ? » with no list, 4 times
                    # out of 9 on the bench of 2026-12-21): once more, a tool required, so `choices` can come with it.
                    asked_again, choice = True, "required"
                    continue
                self._remember(text, with_choices(said, choices))
                send({"type": "done", "id": task_id, "text": said, **({"choices": choices} if choices else {})})
                return
            if finish is not None:
                wire_calls.append(finish)  # kept for the transcript; answered below
            believed = False
            originals: list[dict[str, Any]] = []
            for c in wire_calls:  # what the model actually called: an `act` once, not its steps
                origin = c.get("_origin") or c
                if all(o["call_id"] != origin["call_id"] for o in originals):
                    originals.append(origin)
            turn.append({"role": "assistant", "content": said or None,
                         "tool_calls": [{"id": c["call_id"], "type": "function",
                                         "function": {"name": c["name"], "arguments": json.dumps(c["args"], ensure_ascii=False)}}
                                        for c in originals]})
            acted = acted or any(c["name"] != INVALID for c in wire_calls)
            local = [c for c in wire_calls if c["name"] in self.local]
            planned = [c for c in wire_calls if c["name"] not in self.local and c["name"] != "finish"]  # INVALID kept, in order
            wire_calls = [c for c in wire_calls if c["name"] not in self.local and c["name"] not in self.inner]
            for c in local:
                content = self._hermes(c)
                args = c.get("args") if isinstance(c.get("args"), dict) else {}
                about = args.get("query") or args.get("url") or ""
                send({"type": "tool", "id": task_id, "name": c["name"], "about": str(about)[:200], "chars": len(content)})
                turn.append({"role": "tool", "tool_call_id": c["call_id"], "content": content})
                done.append(c)
            if task_id in self.cancelled:
                stopped("interrompu")
                return
            if not wire_calls:  # Hermes tools or invalid steps only: nothing for the Mac to do, think on
                turn.extend(self._replies(planned, dict(invalid), None, {}))
                continue
            # quick: the app skips its screenshot when every step is plainly ok (typed text found back in its field,
            # a value read): the model will not look at it
            left = left if finish is not None else ""
            urged += bool(left)
            quick = {"quick": True} if finish is not None and not left else {}
            if streamed:
                send({"type": "actions_end", "id": task_id, **({"say": said} if said else {}), **quick})
            else:
                send({"type": "actions", "id": task_id, "calls": [_bare(c) for c in _with_baseline(wire_calls)],
                      **({"say": said} if said else {}), **quick})
            answer = receive(task_id)
            if answer is None:  # cancelled (Esc, the user spoke over it, the session ended)
                stopped("interrompu")
                return
            results = {str(r.get("call_id")): r.get("result") for r in answer.get("results") or []}
            results.update(invalid)
            worked = [c for c in wire_calls if isinstance(r := results.get(c["call_id"]), dict) and r.get("ok") is True]
            done += worked
            flight.clear()
            self._settled(wire_calls, len(worked))
            believed = any(isinstance(r, dict) and (r.get("refused") or r.get("blocked") or r.get("cancelled")
                                                    and "took over" not in str(r.get("error"))) for r in results.values())
            stuck = _stuck_on(failed, results, wire_calls)
            if stuck:  # the same gesture failed again: another model trip would only repeat it; hand back at once
                said = spoken("stuck_on", what=stuck) if stuck != "?" else spoken("stuck")
                stopped("bloqué", said)
                send({"type": "done", "id": task_id, "text": said})
                return
            value = _read_value(results, wire_calls)
            if READ in closing:  # the sentence waits for what the plan read: filled in, or the model looks
                closing = closing.replace(READ, value) if value else ""
            # Typed text is checked on screen before saying it is done; a number read after it is that check.
            if finish is not None and not left and closing and _all_ok(results, wire_calls) and not _unchecked(results, wire_calls) \
                    and not answer.get("note") and not self.more.get(task_id) and not self.notes:
                choices = choices_of(finish)
                self._remember(text, with_choices(closing, choices))
                send({"type": "done", "id": task_id, "text": closing, **({"choices": choices} if choices else {})})
                return
            not_said = {"ok": False, "said": False, "why": "not every action succeeded: look at the screen and go on"}
            if _all_ok(results, wire_calls) and _unchecked(results, wire_calls):
                not_said["why"] = ("text was typed: check on the screen that it is where it was asked (a field must be "
                                   "in edit mode, often a double click) before saying it is done")
            if any(isinstance(r, dict) and r.get("unchanged") for r in results.values()):
                not_said["why"] = "a switch or a choice was clicked but did not change: look at the screen and go on"
            elif left and _all_ok(results, wire_calls):
                checked = "" if not _unchecked(results, wire_calls) else not_said["why"] + "; "
                not_said["why"] = (f"{checked}nothing shows that this is done: {left}. Look at the screen and go on; if it is done, "
                                   "say so; never send or write again what already was")
                believed = any(map(_guessed, wire_calls))
            turn.extend(self._replies(planned, results, finish, not_said))
            follow = [{"type": "text", "text": AFTER}]
            if answer.get("note"):
                follow.append({"type": "text", "text": str(answer["note"])[:500]})
            if answer.get("elements"):
                follow.append({"type": "text", "text": str(answer["elements"])})
            if self.notes:  # words the user said after the request left, or what the Mac reported meanwhile
                follow.append({"type": "text", "text": "\n".join(self.notes[-4:])})
                self.notes.clear()
            if answer.get("image"):
                follow.append(_image_part(answer["image"], str(answer.get("mime") or "image/jpeg")))
            turn.append({"role": "user", "content": follow})
        stopped("trop d'étapes", spoken("too_long"))
        send({"type": "done", "id": task_id, "text": spoken("too_long")})

    @staticmethod
    def _tell(turn: list[dict[str, Any]], words: str) -> None:
        """A word to the model beside the screen it was last shown: one user message, never two in a row."""
        part = {"type": "text", "text": words}
        if turn[-1].get("role") == "user" and isinstance(turn[-1].get("content"), list):
            turn[-1]["content"].append(part)
        else:
            turn.append({"role": "user", "content": [part]})

    @staticmethod
    def _replies(planned: list[dict[str, Any]], results: dict[str, Any], finish: Optional[dict[str, Any]],
                 not_said: dict[str, Any]) -> list[dict[str, Any]]:
        """The tool messages answering what the model called: one per plain call, one per `act` with its steps."""
        out: list[dict[str, Any]] = []
        if finish is not None and "_origin" not in finish:
            out.append({"role": "tool", "tool_call_id": finish["call_id"], "content": json.dumps(not_said)})
        acts: dict[str, list[dict[str, Any]]] = {}
        for c in planned:
            result = results.get(c["call_id"], {"ok": False, "error": "no result"})
            if "_origin" in c:
                acts.setdefault(c["_origin"]["call_id"], []).append({"tool": c["name"], "result": result})
            else:
                out.append({"role": "tool", "tool_call_id": c["call_id"], "content": json.dumps(result, ensure_ascii=False)[:2000]})
        for act_id, steps in acts.items():
            reply = {"steps": steps, **({"say": not_said} if finish is not None and "_origin" in finish else {})}
            out.append({"role": "tool", "tool_call_id": act_id, "content": json.dumps(reply, ensure_ascii=False)[:3000]})
        return out

    def _plan(self, args: dict[str, Any], task_id: str, send: Callable[[dict[str, Any]], None], late: bool = False) -> None:
        """The plan an act brings, told to the app before the act's own actions."""
        before, self.shown = self.shown, _replanned(args.get("plan"), self.shown)
        if self.stale and self.shown is before:   # the request changed and nothing was planned again
            self.shown = Shown()
            send({"type": "plan", "id": task_id, "items": []})
        elif self.shown.items and _stages(args.get("plan")) and (before.items or not late):
            send({"type": "plan", "id": task_id, "items": self.shown.items, **_why(args)})
        self.stale = False

    def _acted(self, calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Notes the stages these actions serve, once their act is whole: its steps are all numbered from before it."""
        parts = [c["part"] for c in calls if c.get("part")]
        if parts:
            reached = _reached(calls, len(self.shown.items))
            self.further = self.further or reached > self.shown.far
            self.shown = self.shown._replace(last=parts[-1], far=max(self.shown.far, reached))
        return calls

    def _settled(self, calls: list[dict[str, Any]], worked: int) -> None:
        """The results are in (they stop at the first that fails): a stage where an action failed, or never ran, is
        still to do."""
        undone = {c.get("part") for c in calls[worked:]}
        far = max(self.shown.sure, _reached([c for c in calls[:worked] if c.get("part") not in undone], len(self.shown.items)))
        ran = [c["part"] for c in calls[:worked + 1] if c.get("part")]
        self.shown = self.shown._replace(last=ran[-1] if ran else self.shown.last, far=far, sure=far)

    def _ask(self, messages: list[dict[str, Any]], task_id: str, send: Callable[[dict[str, Any]], None],
             choice: str = "auto") -> tuple[list[dict[str, Any]], str, bool]:
        """The model's next move: (calls, words, streamed). Streamed calls go to the app one by one as soon as
        each is complete, so the Mac starts on the first while the model writes the next."""
        started = time.monotonic()
        first: list[float] = []

        def timing(usage: Optional[dict[str, int]] = None) -> None:  # how long the model took (MODÈLE in the trace)
            end = time.monotonic()
            send({"type": "timing", "id": task_id, "first_ms": int(((first[0] if first else end) - started) * 1000),
                  "total_ms": int((end - started) * 1000), **(usage or {})})
        if self.stream is not None:
            planned = self.shown
            calls: list[dict[str, Any]] = []
            partial: dict[str, dict[str, Any]] = {}
            heads: dict[str, dict[str, Any]] = {}  # what each act says before its steps: its plan, taken once
            said = ""
            try:
                for kind, item in self.stream(messages, self.tools, *([choice] if choice != "auto" else [])):
                    if not first:
                        first.append(time.monotonic())
                    if task_id in self.cancelled:  # withdrawn (the user said something else): stop reading now
                        raise _Withdrawn()
                    if self.more.get(task_id):  # the sentence was not over
                        if calls:
                            return self._acted(calls), said.strip(), True
                        raise _Amended()
                    if kind == "text":
                        said += item
                    elif kind == "partial":  # the plan's first steps act while the model writes the rest
                        sent = {c["call_id"] for c in calls}
                        steps = _finished_steps(item.function.arguments)
                        # the act as far as it is written: the transcript needs it if the reply stops here
                        origin = partial.setdefault(item.id, {"call_id": item.id, "name": "act", "args": {}})
                        if item.id not in heads and (head := _written_plan(item.function.arguments)) is not None:
                            heads[item.id] = head
                            self._plan(head, task_id, send)
                        elif steps and self.stale:   # its steps leave with no plan written before them
                            self._plan({}, task_id, send)
                        shown = self.shown
                        parts = _parts(steps, len(shown.items), shown.last, shown.lead) if shown.items else []
                        origin["args"] = {**heads.get(item.id, {}), "steps": steps}
                        for i, step in enumerate(steps):
                            wire = _step_wire(item.id, i, step, self.screen_tools)
                            if wire is None:  # no tool runs it: nothing after it is sent either
                                break
                            if wire["call_id"] in sent:
                                continue
                            if parts:
                                wire["part"] = parts[i]
                            wire["_origin"] = origin
                            calls.append(wire)
                            send({"type": "action", "id": task_id, "call": _bare(wire)})
                    else:
                        early = {c["call_id"]: c for c in calls}
                        whole = _wire(item, len(calls))
                        if whole["call_id"] not in heads:
                            # Written after its own actions, it would show them undone: kept, not shown.
                            self._plan(whole["args"] if whole["name"] == "act" else {}, task_id, send, late=any(c["call_id"].startswith(whole["call_id"] + ".") for c in calls))
                        for wire in self._acted(_expand(whole, self.screen_tools, self.shown)):
                            if wire["call_id"] in early:  # already sent while it was written: now the whole act
                                early[wire["call_id"]]["_origin"] = wire.get("_origin") or early[wire["call_id"]].get("_origin")
                                continue
                            calls.append(wire)
                            if wire["name"] not in self.local and wire["name"] not in self.inner:
                                send({"type": "action", "id": task_id, "call": _bare(wire)})
                timing()
                if os.environ.get("TALARIA_DEBUG"):
                    print("REPLY", [c["name"] for c in calls], said[:60], file=sys.stderr, flush=True)
                return calls, said.strip(), True
            except (_Withdrawn, _Amended):
                raise
            except Exception as exc:
                if task_id in self.cancelled:  # the stream was cut on purpose (abort): not a provider failure
                    raise _Withdrawn() from None
                if calls:
                    raise
                if not _transient(exc):  # a network hiccup is retried plainly below; streaming stays for the next turns
                    self.stream = None  # this provider does not stream tool calls: plain requests from now on
                self.stale = self.stale or self.shown is not planned   # a plan the next reply knows nothing of
        reply = self.complete(messages, self.tools, *([choice] if choice != "auto" else []))
        timing(getattr(reply, "_talaria_usage", None))
        calls = []
        for i, call in enumerate(getattr(reply, "tool_calls", None) or []):
            wire = _wire(call, i)
            self._plan(wire["args"] if wire["name"] == "act" else {}, task_id, send)
            calls += self._acted(_expand(wire, self.screen_tools, self.shown))
        return calls, (getattr(reply, "content", None) or "").strip(), False

    def _hermes(self, call: dict[str, Any]) -> str:
        """Runs one Hermes tool here; its result goes back to the model as text."""
        try:
            out = self.run_tool(call["name"], call["args"])  # type: ignore[misc]
        except Exception as exc:  # a tool that fails is a result, not the end of the request
            out = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, default=str)
        return text[:TOOL_RESULT_CHARS]

    def abort(self) -> None:
        """Cut the model's reply under way (the request was cancelled): a reasoning model sends nothing while it
        thinks, so waiting for its next word could take seconds. Called from the reader thread."""
        close = getattr(self.stream, "abort", None)
        if callable(close):
            try:
                close()
            except Exception:  # noqa: BLE001 - already over
                pass

    def remember(self, request: str, outcome: str) -> None:
        """A request the Mac handled itself, so later ones can refer to it ("et maintenant ferme-la")."""
        self._remember(str(request)[:300], str(outcome)[:300])

    def _remember(self, request: str, outcome: str) -> None:
        self.history += [{"role": "user", "content": request}, {"role": "assistant", "content": outcome or "…"}]
        self.history = self.history[-HISTORY_TURNS * 2:]


def plugin_version() -> str:
    """This plugin's version (plugin.yaml): the app compares it with its own, to say when it needs rebuilding."""
    try:
        text = (Path(__file__).resolve().parent / "plugin.yaml").read_text(encoding="utf-8")
    except OSError:
        return ""
    match = re.search(r"^version:\s*([\w.\-]+)", text, re.MULTILINE)
    return match.group(1) if match else ""


CLIENT_MAX_AGE_S = 600.0   # re-resolve Hermes's client (and its credential) after this long


def hermes_complete(model: str, provider: str = DEFAULT_PROVIDER, timeout: float = 45.0,
                    resolve: Optional[Callable[..., Any]] = None,
                    effort: str = "") -> Callable[[list[dict[str, Any]], list[dict[str, Any]]], Any]:
    """A completion function on Hermes's own provider client (credentials resolved and kept by Hermes).
    Lazy: nothing is resolved until the first request; renewed after CLIENT_MAX_AGE_S or a refusal.
    `effort` (Hermes's words: minimal, low, medium…) sets the reasoning effort; a model that refuses it is asked again
    without."""
    state: dict[str, Any] = {"client": None, "name": model, "at": 0.0, "effort": EFFORTS.get(effort, ""), "parallel": True,
                             "cache": True, "require": True}

    def extra() -> dict[str, Any]:
        return {"extra_body": {"reasoning": {"effort": state["effort"]}}} if state["effort"] else {}

    def cached(messages: list[dict[str, Any]], name: str) -> list[dict[str, Any]]:
        """Claude: the fixed rules (~5-7k tokens, the same every turn) marked for its prompt cache, read again at a tenth
        of the time; the rules of this request after the marker. Other models cache on their own or not at all."""
        first = messages[0] if messages else {}
        if not state["cache"] or "claude" not in name.lower() or first.get("role") != "system" \
                or not isinstance(first.get("content"), str):
            return messages
        fixed, mark, rest = first["content"].partition(REQUEST_RULES)
        parts = [{"type": "text", "text": fixed, "cache_control": {"type": "ephemeral"}}]
        if mark:
            parts.append({"type": "text", "text": mark + rest})
        return [{**first, "content": parts}, *messages[1:]]

    def create(made: Any, name: str, **kwargs: Any) -> Any:
        plain = kwargs.get("messages")
        if plain is not None:
            kwargs["messages"] = cached(plain, name)
        if state["parallel"] and kwargs.get("tools"):
            kwargs["parallel_tool_calls"] = True  # several actions in one reply: each turn saved is 1.5 to 2.5 s
        try:
            return made.chat.completions.create(model=name, **kwargs, **extra())
        except Exception as exc:
            status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
            text = str(exc).lower()
            if status == 400 and "cache" in text and state["cache"] and kwargs.get("messages") is not plain:
                state["cache"] = False  # this route refuses the marker: never send it again
                kwargs["messages"] = plain
                return create(made, name, **kwargs)
            if status == 400 and "tool_choice" in text.replace(" ", "_") and kwargs.get("tool_choice") != "auto":
                state["require"] = False  # this route refuses a required tool (Claude while it thinks): never again
                kwargs["tool_choice"] = "auto"
                return create(made, name, **kwargs)
            if status == 400 and "parallel" in text and state["parallel"]:
                state["parallel"] = False  # this provider refuses it: never send it again
                kwargs.pop("parallel_tool_calls", None)
                return create(made, name, **kwargs)
            if status == 400 and state["effort"] and "reason" in text:
                state["effort"] = ""  # this model takes no reasoning effort: never send it again
                return made.chat.completions.create(model=name, **kwargs)
            raise

    def client(fresh: bool = False) -> tuple[Any, str]:
        if fresh or state["client"] is None or time.monotonic() - state["at"] > CLIENT_MAX_AGE_S:
            resolver = resolve
            if resolver is None:
                try:  # no public seam yet: ctx.llm has no tool calls nor streaming (#3)
                    from agent.auxiliary_client import resolve_provider_client as resolver  # noqa: PLC0415
                except ImportError as exc:
                    raise RuntimeError("this Hermes no longer offers the model client Talaria uses "
                                       "(agent.auxiliary_client): update Talaria") from exc
            made, resolved = resolver(provider, model=model, is_vision=True)
            if made is None:
                raise RuntimeError(tr(f"aucun accès au modèle {model} via {provider} dans Hermes",
                                    f"no access to the model {model} through {provider} in Hermes",
                                    f"sin acceso al modelo {model} a través de {provider} en Hermes",
                                    f"kein Zugriff auf das Modell {model} über {provider} in Hermes"))
            state.update(client=made, name=resolved or model, at=time.monotonic())
        return state["client"], state["name"]

    def warm() -> None:
        """Resolve the client and open its connection now (a free model list), so the first request of a
        session does not pay for them."""
        try:
            made, _name = client()
            made.models.list()
        except Exception:
            pass

    def complete(messages: list[dict[str, Any]], tools: list[dict[str, Any]], choice: str = "auto") -> Any:
        fresh = False
        for attempt in (0, 1):
            made, name = client(fresh=fresh)
            try:
                response = create(made, name, messages=messages, tools=tools,
                                  tool_choice=choice if state["require"] else "auto", max_tokens=MAX_TOKENS, timeout=timeout)
                message = response.choices[0].message
                try:  # the tokens it cost, for the trace (MODÈLE): what was sent, what came from the cache
                    message._talaria_usage = _usage(getattr(response, "usage", None))
                except Exception:
                    pass
                return message
            except Exception as exc:
                status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
                if attempt == 0 and status in (401, 403):
                    fresh = True
                    continue  # an expired sign-in: resolve again once
                if attempt == 0 and _transient(exc):
                    time.sleep(0.4)  # a busy or cut upstream: once more, the user never hears about it
                    continue
                raise
        raise RuntimeError("unreachable")

    def abort() -> None:
        chunks = state.get("chunks")
        if chunks is not None and callable(getattr(chunks, "close", None)):
            chunks.close()

    def stream(messages: list[dict[str, Any]], tools: list[dict[str, Any]], choice: str = "auto"):
        """Yields ("text", words) and ("call", call) as the reply comes; a call is yielded once complete.
        `choice` "required": a tool must be called (`finish` for words)."""
        made, name = client()
        choice = choice if state["require"] else "auto"
        try:
            chunks = create(made, name, messages=messages, tools=tools, tool_choice=choice,
                            max_tokens=MAX_TOKENS, timeout=timeout, stream=True)
        except Exception as exc:
            status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
            if status not in (401, 403):
                raise
            made, name = client(fresh=True)
            chunks = create(made, name, messages=messages, tools=tools, tool_choice=choice,
                            max_tokens=MAX_TOKENS, timeout=timeout, stream=True)
        state["chunks"] = chunks
        try:
            yield from _stream_calls(chunks)
        finally:
            state["chunks"] = None

    stream.abort = abort  # type: ignore[attr-defined]
    complete.warm = warm  # type: ignore[attr-defined]
    complete.stream = stream  # type: ignore[attr-defined]
    return complete


def _stream_calls(chunks: Any):
    """OpenAI-style stream chunks → ("text", str) and ("call", call-like) items, each call once complete; an `act`
    call being written also comes as ("partial", call-like with the arguments so far)."""
    from types import SimpleNamespace  # noqa: PLC0415

    pending: dict[int, dict[str, str]] = {}
    current: Optional[int] = None

    def done(index: int) -> Any:
        entry = pending.pop(index)
        return SimpleNamespace(id=entry["id"] or f"call_{index}",
                               function=SimpleNamespace(name=entry["name"], arguments=entry["arguments"] or "{}"))

    for chunk in chunks:
        choices = getattr(chunk, "choices", None) or []
        if not choices:
            continue
        delta = getattr(choices[0], "delta", None)
        if delta is None:
            continue
        if getattr(delta, "content", None):
            yield ("text", delta.content)
        for part in getattr(delta, "tool_calls", None) or []:
            index = getattr(part, "index", None)
            index = current if index is None else index
            index = 0 if index is None else index
            if current is not None and index != current and current in pending:
                yield ("call", done(current))
            current = index
            entry = pending.setdefault(index, {"id": "", "name": "", "arguments": ""})
            if getattr(part, "id", None):
                entry["id"] = part.id
            function = getattr(part, "function", None)
            if function is not None:
                if getattr(function, "name", None) and not entry["name"]:
                    entry["name"] = function.name
                if getattr(function, "arguments", None):
                    entry["arguments"] += function.arguments
                    if entry["name"] == "act":  # a plan being written: its finished steps can start now
                        yield ("partial", SimpleNamespace(id=entry["id"] or f"call_{index}", function=SimpleNamespace(
                            name="act", arguments=entry["arguments"])))
    for index in sorted(pending):
        yield ("call", done(index))


def hermes_tool_schemas(names: tuple[str, ...] = HERMES_TOOLS) -> list[dict[str, Any]]:
    """The OpenAI-style definitions of the Hermes tools the brain runs itself; a tool this Hermes lacks is left out.
    Outside a conversation Hermes has not loaded its tools yet: asking for their definitions loads them, so that
    ctx.dispatch_tool can run them."""
    try:
        from model_tools import get_tool_definitions  # noqa: PLC0415 - no public way to read a tool's schema yet (#3)
        found = get_tool_definitions(enabled_toolsets=["web", "memory"], quiet_mode=True, skip_tool_search_assembly=True)
    except Exception:
        return []
    return [t for t in found if t.get("function", {}).get("name") in names]


ASK_AGENT = {"type": "function", "function": {
    "name": "ask_agent",
    "description": "Hand a request to the user's full Hermes agent (their skills, files, mail, connectors, long jobs). "
                   "It runs in the background; its answer is told to the user when it is ready.",
    "parameters": {"type": "object", "properties": {
        "task": {"type": "string", "description": "The whole request, with every detail the agent needs."}},
        "required": ["task"]}}}
AGENT_TIMEOUT_S = 900


def agent_runner(send: Callable[[dict[str, Any]], None], *, run: Optional[Callable[..., Any]] = None,
                 hermes: str = "hermes") -> Callable[[str], dict[str, Any]]:
    """`ask_agent`: starts `hermes chat -q` (the profile's own agent, its model and settings) in the background and
    returns at once; when it answers, the app is told ({"type": "announce"}) and the voice says it."""
    import subprocess  # noqa: PLC0415

    # stdin closed: the brain's own stdin is the app's channel, a child must never read from it.
    run = run or (lambda argv: subprocess.run(argv, capture_output=True, text=True, timeout=AGENT_TIMEOUT_S,
                                              stdin=subprocess.DEVNULL))

    busy: list[str] = []   # the task under way: one at a time, so a word misheard never starts it twice

    def work(task: str) -> None:
        try:
            # Default source: the conversation shows in Hermes like any other (the gateway refuses unknown sources).
            done = run([hermes, "chat", "-q", task, "-Q"])
            lines = [l for l in (done.stdout or "").strip().splitlines() if not l.startswith("session_id:")]
            answer = "\n".join(lines).strip()
            if done.returncode != 0 or not answer:
                raise RuntimeError(((done.stderr or "").strip() or answer)[-300:] or "no answer")
            send({"type": "announce", "text": answer[:1200], "task": task[:300]})
        except Exception as exc:
            send({"type": "announce", "failed": True, "task": task[:300],
                  "text": f"Ton agent n'a pas pu finir : {live_rtc._scrub(exc)}"})
        finally:
            busy.clear()

    def start(task: str) -> dict[str, Any]:
        task = (task or "").strip()
        if not task:
            return {"ok": False, "error": "task is empty"}
        if busy:
            return {"ok": False, "error": "already_running", "running": busy[0][:300],
                    "note": "The agent is still on this task; its answer will be told. Do not ask it again."}
        busy.append(task)
        threading.Thread(target=work, args=(task,), daemon=True).start()
        return {"ok": True, "started": True, "note": "The agent works in the background; its answer will be told."}

    return start


def thread(setting: Callable[[str, Any], Any]) -> str:
    """With every session in one long conversation, its end: what was asked and answered just before."""
    if not (setting("journal", True) and setting("journal_one", False)):
        return ""
    from . import journal  # noqa: PLC0415
    end = journal.recent()
    return f"\n\nPlus tôt, dans la discussion Talaria de Hermes :\n{end}" if end else ""


def profile_memory() -> str:
    """What the Hermes agent of this profile knows about the user (its USER.md and MEMORY.md), read once per session."""
    try:
        from hermes_constants import get_hermes_home  # noqa: PLC0415 - named public in the plugin guide
        folder = get_hermes_home() / "memories"
    except ImportError:
        return ""
    parts = []
    # Who the user is, whole; the agent's own notes cut short: they are mostly about other work, and every
    # character is sent with every step (audit of 2026-12-20: 17.6k characters a call).
    for name, limit in (("USER.md", USER_CHARS), ("MEMORY.md", MEMORY_CHARS)):
        try:
            text = (folder / name).read_text(encoding="utf-8")
        except OSError:
            continue
        parts.append(text if len(text) <= limit else text[:limit].rsplit("\n", 1)[0] + "\n…")
    return "\n\n".join(p for p in parts if p.strip())


def serve(setting: Callable[[str, Any], Any], *, stdin: Any = None, stdout: Any = None,
          complete: Optional[Callable[..., Any]] = None,
          dispatch: Optional[Callable[..., Any]] = None, drive: bool = False,
          driver: Any = None, save: Optional[Callable[[str, Any], None]] = None) -> int:
    """`hermes talaria brain`: JSON lines in, JSON lines out, until "quit" or end of input."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    lock = threading.Lock()

    def send(message: dict[str, Any]) -> None:
        with lock:
            stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
            stdout.flush()

    from . import commands  # noqa: PLC0415 - commands imports this module

    model = str(setting("brain_model", DEFAULT_MODEL) or DEFAULT_MODEL)
    provider = str(setting("brain_provider", DEFAULT_PROVIDER) or DEFAULT_PROVIDER)
    try:
        effort = str(setting("brain_effort", DEFAULT_EFFORT) or DEFAULT_EFFORT)
        run_tool = None
        if dispatch:
            to_agent = agent_runner(send)

            def run_tool(name: str, args: dict[str, Any]) -> Any:
                return to_agent(str(args.get("task") or "")) if name == "ask_agent" else dispatch(name, args)
        brain = Brain(complete or hermes_complete(model, provider, effort=effort),
                      extra_instructions=str(setting("live_instructions", "") or ""),
                      hermes_tools=(hermes_tool_schemas() + [ASK_AGENT]) if dispatch else [],
                      run_tool=run_tool,
                      memory=(profile_memory() + thread(setting)) if dispatch else "")
    except Exception as exc:
        send({"type": "fatal", "error": live_rtc._scrub(exc)})
        return 1
    if drive and driver is None and dispatch:
        from .driver import Driver, answer_desktop_approvals, load_computer_use  # noqa: PLC0415 - Windows, Linux
        from .safety import Policy  # noqa: PLC0415

        if not load_computer_use():
            send({"type": "fatal", "error": spoken("no_driver")})
            return 1
        answer_desktop_approvals()  # else each click waits for a yes asked where nobody looks
        driver = Driver(lambda args: dispatch("computer_use", args), Policy.from_settings(setting),
                        approvals=commands.approvals_mode(), show=send, snap=lambda: ask_snap())
    send({"type": "ready", **commands.choices(setting), "guard": commands._guard(setting), "version": plugin_version(),
          **({"drive": True} if driver is not None else {})})

    def open_voice(sdp: str) -> None:
        try:
            send({"type": "rtc", **live_rtc.exchange(sdp, setting)})
        except Exception as exc:
            send({"type": "rtc", "ok": False, "error": live_rtc._scrub(exc)})

    snaps: "queue.Queue[Optional[dict[str, Any]]]" = queue.Queue()

    def ask_snap() -> Optional[dict[str, Any]]:
        """Drive mode: a screenshot from the companion app (it sees the whole screen, Hermes only the controls)."""
        while not snaps.empty():
            snaps.get_nowait()
        send({"type": "snap"})
        try:
            return snaps.get(timeout=4.0)
        except queue.Empty:
            return None

    inbox: "queue.Queue[Optional[dict[str, Any]]]" = queue.Queue()
    tasks: "queue.Queue[Optional[dict[str, Any]]]" = queue.Queue()
    replies: dict[str, "queue.Queue[Optional[dict[str, Any]]]"] = {}
    cancelled: set[str] = set()

    def reader() -> None:
        for raw in stdin:
            raw = raw.strip()
            if not raw:
                continue
            try:
                message = json.loads(raw)
            except ValueError:
                continue
            kind = message.get("type")
            if kind in ("task", "remember"):
                tasks.put(message)
            elif kind == "snap":
                snaps.put(message)
            elif kind == "results":
                replies.setdefault(str(message.get("id")), queue.Queue()).put(message)
            elif kind == "cancel":
                task_id = str(message.get("id") or "")
                cancelled.add(task_id)
                replies.setdefault(task_id, queue.Queue()).put(None)
                if task_id == current.get("id"):
                    brain.abort()
            elif kind == "choose":  # the app's settings, kept by this running process: no Hermes to start
                threading.Thread(target=choose_here, args=(message,), daemon=True).start()
            elif kind == "warm":
                if callable(getattr(brain.complete, "warm", None)):
                    threading.Thread(target=brain.complete.warm, daemon=True).start()
            elif kind == "rtc":
                threading.Thread(target=open_voice, args=(str(message.get("sdp") or ""),), daemon=True).start()
            elif kind == "more":
                more_id = str(message.get("id") or "")
                brain.more[more_id] = f"{brain.more.get(more_id, '')} {str(message.get('text') or '')[:500]}".strip()
            elif kind == "note":
                brain.notes.append(str(message.get("text") or "")[:500])
            elif kind == "quit":
                break
        tasks.put(None)
        for box in list(replies.values()):
            box.put(None)
        inbox.put(None)

    brain.cancelled = cancelled
    current: dict[str, str] = {}   # the request being thought about, for abort
    swap: dict[str, Any] = {}      # a model or effort just chosen: used from the next request on

    def choose_here(message: dict[str, Any]) -> None:
        fields = {k: str(message.get(k) or "") for k in ("voice", "provider", "model", "effort", "journal", "color")}
        try:
            result = commands.choose(setting, save, **fields)
        except Exception as exc:  # noqa: BLE001 - reported to the app, which falls back on `hermes talaria choose`
            result = {"ok": False, "error": live_rtc._scrub(exc)}
        if result.get("ok") and (fields["model"] or fields["effort"]) and complete is None:
            swap["complete"] = hermes_complete(str(result.get("model") or model), str(result.get("provider") or provider),
                                               effort=str(result.get("effort") or ""))
        send({"type": "chosen", "ref": message.get("ref"), **result})
    threading.Thread(target=reader, daemon=True).start()

    def receive(task_id: str) -> Optional[dict[str, Any]]:
        if task_id in cancelled:
            return None
        return replies.setdefault(task_id, queue.Queue()).get()

    pending: dict[str, list[dict[str, Any]]] = {}
    quick: set[str] = set()   # turns whose closing sentence is ready: no screenshot when all goes well

    def tell(message: dict[str, Any]) -> None:
        """Drive mode: the app is told each step (to show it); the calls stay here, to be run by the driver."""
        kind = message.get("type")
        if kind in ("actions", "actions_end") and message.get("quick"):
            quick.add(str(message.get("id")))
        if kind == "action":
            pending.setdefault(str(message.get("id")), []).append(message["call"])
        elif kind == "actions":
            pending.setdefault(str(message.get("id")), []).extend(message.get("calls") or [])
            for call in message.get("calls") or []:
                send({"type": "action", "id": message.get("id"), "call": call})
            message = {"type": "actions_end", "id": message.get("id"), **({"say": message["say"]} if message.get("say") else {})}
        send(message)

    def run_here(task_id: str) -> Optional[dict[str, Any]]:
        calls = pending.pop(task_id, [])
        if task_id in cancelled:
            return None
        results = driver.run(calls, lambda: task_id in cancelled,
                             lambda part, state: send({"type": "stage", "id": task_id, "part": part, "state": state}))
        for call, result in zip(calls, results):
            send({"type": "result", "id": task_id, "call_id": call.get("call_id"), "name": call.get("name"),
                  "ok": bool((result.get("result") or {}).get("ok", True))})
        if task_id in cancelled:
            return None
        if task_id in quick:
            quick.discard(task_id)
            if _quick_ok({str(r.get("call_id")): r.get("result") for r in results}, calls):
                return {"results": results}
        return {"results": results, **getattr(driver, "look_after", driver.look)()}

    while True:
        task = tasks.get()
        if task is None:
            return 0
        if task.get("type") == "remember":
            brain.remember(str(task.get("text") or ""), str(task.get("outcome") or ""))
            continue
        task_id = str(task.get("id") or "")
        if task_id in cancelled:
            continue
        current["id"] = task_id
        if swap.get("complete") is not None:
            brain.complete = swap.pop("complete")
            brain.stream = getattr(brain.complete, "stream", None)
        if driver is not None:
            driver.target = ""   # each request starts from the window in front
            if not task.get("image"):
                task = {**task, **driver.look()}
            brain.run(task, tell, run_here)
            pending.pop(task_id, None)
        else:
            brain.run(task, send, receive)
        replies.pop(task_id, None)
        brain.more.pop(task_id, None)
        cancelled.discard(task_id)
