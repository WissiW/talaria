"""Talaria Live's brain, run by Hermes on the user's own model access (default: the Hermes subscription).

The Mac app keeps `hermes talaria brain` running for the length of a session and talks to it in JSON
lines over stdin/stdout. For each request the voice hands over, the brain looks at the screenshot,
asks the vision model what to do, and sends back the actions; the app runs them on the Mac, then
sends their results with a fresh screenshot; and so on until the model answers in words, which the
voice says aloud. The model's credential stays inside Hermes (Hermes's own provider client).

    app → brain   {"type": "task", "id", "text", "image", "elements"?, "context"?}
    brain → app   {"type": "action", "id", "call": {"call_id", "name", "args"}}  each, as soon as it is written,
                  then {"type": "actions_end", "id", "say"?}     (or one {"type": "actions", "calls": [...]})
    app → brain   {"type": "results", "id", "results": [{"call_id", "result"}], "image", "elements"?}
    brain → app   {"type": "done", "id", "text"} | {"type": "error", "id", "error"}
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
import queue
import re
import sys
import threading
import time
from typing import Any, Callable, Optional

from . import live, live_rtc

DEFAULT_PROVIDER = "nous"
DEFAULT_MODEL = "openai/gpt-5.4-mini"   # fastest with no failed step in the screen benchmark of 2026-12-20 (5 models, 4 runs each)
MAX_STEPS = 30
HISTORY_TURNS = 12          # earlier requests kept as text (their screenshots are dropped)
MAX_TOKENS = 600
HERMES_TOOLS = ("web_search", "web_extract", "memory")   # run here, in Hermes, with no trip to the Mac
TOOL_RESULT_CHARS = 6000
# Hermes's own reasoning-effort words (its model picker sets them); "" leaves the model's default.
EFFORTS = {"": "", "none": "none", "minimal": "minimal", "low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh",
           "fast": "minimal", "balanced": "low", "thorough": "medium"}   # the last three: Talaria's first words
DEFAULT_EFFORT = "low"   # benchmark of 2026-12-20 on gpt-6-luna: minimal loops on the calendar (33-44 s), low 11 s, medium 16 s

BRAIN_RULES = """You are the backend of a live voice session on the user's Mac. The voice model hands you the \
user's request; you act with the tools and finally answer in one short sentence that the voice says aloud (in \
the language the user speaks). No markdown.

Each request comes with a screenshot and, when the Mac can read it, a numbered list of the controls of the window \
in front (number, kind, name, = what it holds if it differs, position 0-1000). After your actions you get their results, a fresh screenshot and a \
fresh list (numbers change with each list).

Be fast like a colleague who knows the Mac:
- Target listed controls by `element` number AND their `label`, always both: the Mac checks one against the other.
- Only when the user gives a calculation to do: open_app Calculette, press_keys "escape", then ONE type_text with the whole expression in digits, \
e.g. "9*5*10*32=". Never click its keys one by one. Convert spoken numbers carefully (« trente-deux » is 32).
- When you know the steps, send them all in ONE turn, in order: e.g. open_app Notes, then \
click label "Nouvelle note", then type_text. A control that is not listed yet is targeted by `label` alone; the Mac waits for it to appear \
and finds it by name (symbols and their names both work). Look again only when the next step depends on what \
appears.
- x,y only for things without a name.
Do what was asked, nothing more:
- Opening or going somewhere is done as soon as that place is in front: stop there and say so. Never go on to click \
what it contains. Never change a setting, a switch or a theme unless the user asked for that very change.
- Asked to open an app: open_app, then stop. Never type or calculate anything in it, never make up numbers, names \
or text the user did not give.
- « Je ne le vois pas », « c'est pas sur mon écran »: the window is hidden. Bring that app in front again, look at the \
screenshot, and say honestly what you see.
- Address the user the way they address you: to someone who says « tu », say « tu », never « vous ».
- The words come from speech recognition: an odd word is often the name of something on screen that sounds like it \
(« t'as l'arrière » is « Talaria »). Look for it in the list before anything else.
- When two controls could fit, take the one the user locates (« sur cette page », « à gauche ») and whose name is \
closest to their word (« réglages » is «Réglages» rather than «Paramètres»).
- The sentence is unfinished, or you do not see what is meant: do not try things. Ask one short question.
- « Non », « c'est pas ça »: your last action was wrong. Undo it if it changed something, then do what they now say, \
read together with their earlier requests.
- « Sors d'ici », « ferme ça »: close the page or panel in front (its close or back button, or Escape), never Talaria.
- An action that changed nothing is not repeated: try one other way, else say what blocks.
When the task is done, impossible, or needs the user (a password, a choice, a confirmation), stop calling tools \
and say so in one sentence.
The request can reach you before the voice has decided it is one: if it is not something to do on the Mac (a \
greeting, small talk, a general question), call no tool and answer in one short sentence.
If the user takes over the mouse or keyboard during your actions, the rest is not run: plan again from the new \
screen, without redoing what is done.
Hermes tools, for what is not on the screen:
- Anything current or that you do not know for sure (weather, news, prices, opening hours, a fact to check): call \
web_search first, never answer it from memory; web_extract reads a page it found.
- « Retiens que… », « souviens-toi… »: save it with memory. What you already know about the user is below.
- Anything that needs the user's own skills, files, mail, documents or connectors, or minutes of work (write a \
report, sort an inbox, prepare a file): call ask_agent once with the whole request and every detail. Their Hermes \
agent does it in the background and Talaria tells the user when it is done; say in a few words that it is on it.

"""


def chat_tools() -> list[dict[str, Any]]:
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                              "parameters": t["parameters"]}}
            for t in live_rtc.function_tools()]


def for_platform(text: str, platform: str = sys.platform) -> str:
    """The rules speak of the Mac; on Windows and Linux the same rules speak of the computer."""
    if platform == "darwin":
        return text
    text = text.replace("open_app Calculette", "open_app Calculator").replace("Calculette", "Calculator")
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


def _wire(call: Any, index: int = 0) -> dict[str, Any]:
    try:
        args = json.loads(call.function.arguments or "{}")
    except ValueError:
        args = {}
    return {"call_id": call.id or f"call_{index}", "name": call.function.name, "args": args if isinstance(args, dict) else {}}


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
        self.tools = chat_tools() + ([t for t in hermes_tools or []] if run_tool else [])
        self.max_steps = max_steps
        self.history: list[dict[str, Any]] = []     # finished requests, text only
        self.notes: list[str] = []
        self.more: dict[str, str] = {}              # the rest of a request, said after it left (shared with `serve`)
        self.cancelled: set[str] = set()            # requests the app withdrew (shared with `serve`)

    @staticmethod
    def _strip_images(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Earlier screenshots out of the context: only the latest one matters, and each costs ~3k tokens."""
        out = []
        for message in messages:
            content = message.get("content")
            if isinstance(content, list):
                texts = [p.get("text", "") for p in content if p.get("type") == "text"
                         and not p.get("text", "").startswith(CONTROLS_MARK)]
                if any(p.get("type") == "image_url" for p in content):
                    texts.append("[capture d'écran retirée]")
                message = {**message, "content": " ".join(t for t in texts if t)}
            out.append(message)
        return out

    def run(self, task: dict[str, Any], send: Callable[[dict[str, Any]], None],
            receive: Callable[[str], Optional[dict[str, Any]]]) -> None:
        """Drive one request to its end. `receive(id)` blocks for the app's results (None: cancelled)."""
        task_id = str(task.get("id") or "")
        text = str(task.get("text") or "").strip() or "(demande inaudible)"
        context = str(task.get("context") or "").strip()
        notes = "\n".join(self.notes[-4:])
        self.notes.clear()
        today = time.strftime("%A %d %B %Y, %H:%M")
        lead = f"{text}\n\n[Contexte : {today}. {context} {notes}]".strip()
        first: list[dict[str, Any]] = [{"type": "text", "text": lead}]
        if task.get("elements"):
            first.append({"type": "text", "text": str(task["elements"])})
        if task.get("image"):
            first.append(_image_part(task["image"], str(task.get("mime") or "image/jpeg")))
        turn: list[dict[str, Any]] = [{"role": "user", "content": first}]
        for step in range(self.max_steps):
            rest = self.more.pop(task_id, "")
            if rest:
                text = f"{text} {rest}"
                said_now = f"[L'utilisateur a continué sa phrase. Demande complète : « {text} ». Elle remplace ce que tu avais compris.]"
                if step == 0 or len(turn) == 1:
                    first[0]["text"] = first[0]["text"].replace(text[: -len(rest) - 1], text, 1)
                else:
                    turn[-1]["content"].insert(0, {"type": "text", "text": said_now})
            messages = [self.system, *self.history[-HISTORY_TURNS * 4:], *self._strip_images(turn[:-1]), turn[-1]]
            try:
                wire_calls, said, streamed = self._ask(messages, task_id, send)
            except _Amended:
                continue
            except _Withdrawn:
                self._remember(text, "(interrompu)")
                return
            except Exception as exc:  # provider refused, network
                status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
                if live_rtc.is_quota_refusal(status, str(exc)):
                    send({"type": "error", "id": task_id, "quota": True, "error": live_rtc.quota_message()})
                else:
                    send({"type": "error", "id": task_id, "error": live_rtc._scrub(exc)})
                return
            if not wire_calls and self.more.get(task_id):
                continue
            if not wire_calls:
                self._remember(text, said)
                send({"type": "done", "id": task_id, "text": said or "C'est fait."})
                return
            turn.append({"role": "assistant", "content": said or None,
                         "tool_calls": [{"id": c["call_id"], "type": "function",
                                         "function": {"name": c["name"], "arguments": json.dumps(c["args"])}}
                                        for c in wire_calls]})
            local = [c for c in wire_calls if c["name"] in self.local]
            wire_calls = [c for c in wire_calls if c["name"] not in self.local]
            for c in local:
                turn.append({"role": "tool", "tool_call_id": c["call_id"], "content": self._hermes(c)})
            if task_id in self.cancelled:
                self._remember(text, "(interrompu)")
                return
            if not wire_calls:  # Hermes tools only: nothing for the Mac to do, think on
                continue
            if streamed:
                send({"type": "actions_end", "id": task_id, **({"say": said} if said else {})})
            else:
                send({"type": "actions", "id": task_id, "calls": wire_calls, **({"say": said} if said else {})})
            answer = receive(task_id)
            if answer is None:  # cancelled (Esc, the user spoke over it, the session ended)
                self._remember(text, "(interrompu)")
                return
            results = {str(r.get("call_id")): r.get("result") for r in answer.get("results") or []}
            for c in wire_calls:
                turn.append({"role": "tool", "tool_call_id": c["call_id"],
                             "content": json.dumps(results.get(c["call_id"], {"ok": False, "error": "no result"}),
                                                   ensure_ascii=False)[:2000]})
            follow = [{"type": "text", "text": "Écran après ces actions."}]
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
        self._remember(text, "(trop d'étapes)")
        send({"type": "done", "id": task_id, "text": "Je m'arrête là : la tâche demande trop d'étapes. Tu veux que je continue ?"})

    def _ask(self, messages: list[dict[str, Any]], task_id: str,
             send: Callable[[dict[str, Any]], None]) -> tuple[list[dict[str, Any]], str, bool]:
        """The model's next move: (calls, words, streamed). Streamed calls go to the app one by one as soon as
        each is complete, so the Mac starts on the first while the model writes the next."""
        started = time.monotonic()
        first: list[float] = []

        def timing() -> None:  # how long the model took: the trace shows it (MODÈLE), to tell model from hands
            end = time.monotonic()
            send({"type": "timing", "id": task_id, "first_ms": int(((first[0] if first else end) - started) * 1000),
                  "total_ms": int((end - started) * 1000)})
        if self.stream is not None:
            calls: list[dict[str, Any]] = []
            said = ""
            try:
                for kind, item in self.stream(messages, self.tools):
                    if not first:
                        first.append(time.monotonic())
                    if task_id in self.cancelled:  # withdrawn (the user said something else): stop reading now
                        raise _Withdrawn()
                    if self.more.get(task_id):  # the sentence was not over
                        if calls:
                            return calls, said.strip(), True
                        raise _Amended()
                    if kind == "text":
                        said += item
                    else:
                        wire = _wire(item, len(calls))
                        calls.append(wire)
                        if wire["name"] not in self.local:
                            send({"type": "action", "id": task_id, "call": wire})
                timing()
                return calls, said.strip(), True
            except (_Withdrawn, _Amended):
                raise
            except Exception:
                if calls:
                    raise
                self.stream = None  # this provider does not stream tool calls: plain requests from now on
        reply = self.complete(messages, self.tools)
        timing()
        calls = [_wire(call, i) for i, call in enumerate(getattr(reply, "tool_calls", None) or [])]
        return calls, (getattr(reply, "content", None) or "").strip(), False

    def _hermes(self, call: dict[str, Any]) -> str:
        """Runs one Hermes tool here; its result goes back to the model as text."""
        try:
            out = self.run_tool(call["name"], call["args"])  # type: ignore[misc]
        except Exception as exc:  # a tool that fails is a result, not the end of the request
            out = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, default=str)
        return text[:TOOL_RESULT_CHARS]

    def remember(self, request: str, outcome: str) -> None:
        """A request the Mac handled itself, so later ones can refer to it ("et maintenant ferme-la")."""
        self._remember(str(request)[:300], str(outcome)[:300])

    def _remember(self, request: str, outcome: str) -> None:
        self.history += [{"role": "user", "content": request}, {"role": "assistant", "content": outcome or "…"}]
        self.history = self.history[-HISTORY_TURNS * 2:]


CLIENT_MAX_AGE_S = 600.0   # re-resolve Hermes's client (and its credential) after this long


def hermes_complete(model: str, provider: str = DEFAULT_PROVIDER, timeout: float = 45.0,
                    resolve: Optional[Callable[..., Any]] = None,
                    effort: str = "") -> Callable[[list[dict[str, Any]], list[dict[str, Any]]], Any]:
    """A completion function on Hermes's own provider client (credentials resolved and kept by Hermes).
    Lazy: nothing is resolved until the first request; renewed after CLIENT_MAX_AGE_S or a refusal.
    `effort` (Hermes's words: minimal, low, medium…) sets the reasoning effort; a model that refuses it is asked again
    without."""
    state: dict[str, Any] = {"client": None, "name": model, "at": 0.0, "effort": EFFORTS.get(effort, "")}

    def extra() -> dict[str, Any]:
        return {"extra_body": {"reasoning": {"effort": state["effort"]}}} if state["effort"] else {}

    def create(made: Any, name: str, **kwargs: Any) -> Any:
        try:
            return made.chat.completions.create(model=name, **kwargs, **extra())
        except Exception as exc:
            status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
            if status == 400 and state["effort"] and "reason" in str(exc).lower():
                state["effort"] = ""  # this model takes no reasoning effort: never send it again
                return made.chat.completions.create(model=name, **kwargs)
            raise

    def client(fresh: bool = False) -> tuple[Any, str]:
        if fresh or state["client"] is None or time.monotonic() - state["at"] > CLIENT_MAX_AGE_S:
            resolver = resolve
            if resolver is None:
                from agent.auxiliary_client import resolve_provider_client as resolver  # noqa: PLC0415
            made, resolved = resolver(provider, model=model, is_vision=True)
            if made is None:
                raise RuntimeError(f"aucun accès au modèle {model} via {provider} dans Hermes")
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

    def complete(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        for attempt in (0, 1):
            made, name = client(fresh=attempt == 1)
            try:
                response = create(made, name, messages=messages, tools=tools,
                                  tool_choice="auto", max_tokens=MAX_TOKENS, timeout=timeout)
                return response.choices[0].message
            except Exception as exc:
                status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
                if attempt == 0 and status in (401, 403):
                    continue  # an expired sign-in: resolve again once
                raise
        raise RuntimeError("unreachable")

    def stream(messages: list[dict[str, Any]], tools: list[dict[str, Any]]):
        """Yields ("text", words) and ("call", call) as the reply comes; a call is yielded once complete."""
        made, name = client()
        try:
            chunks = create(made, name, messages=messages, tools=tools, tool_choice="auto",
                            max_tokens=MAX_TOKENS, timeout=timeout, stream=True)
        except Exception as exc:
            status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
            if status not in (401, 403):
                raise
            made, name = client(fresh=True)
            chunks = create(made, name, messages=messages, tools=tools, tool_choice="auto",
                            max_tokens=MAX_TOKENS, timeout=timeout, stream=True)
        yield from _stream_calls(chunks)

    complete.warm = warm  # type: ignore[attr-defined]
    complete.stream = stream  # type: ignore[attr-defined]
    return complete


def _stream_calls(chunks: Any):
    """OpenAI-style stream chunks → ("text", str) and ("call", call-like) items, each call once complete."""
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
                raise RuntimeError(((done.stderr or "").strip() or answer)[-300:] or "pas de réponse")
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
    for name in ("USER.md", "MEMORY.md"):
        try:
            parts.append((folder / name).read_text(encoding="utf-8")[:20_000])
        except OSError:
            continue
    return "\n\n".join(p for p in parts if p.strip())


def serve(setting: Callable[[str, Any], Any], *, stdin: Any = None, stdout: Any = None,
          complete: Optional[Callable[..., Any]] = None,
          dispatch: Optional[Callable[..., Any]] = None, drive: bool = False,
          driver: Any = None) -> int:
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
                      hermes_tools=(hermes_tool_schemas() + [ASK_AGENT]) if dispatch else [], run_tool=run_tool,
                      memory=(profile_memory() + thread(setting)) if dispatch else "")
    except Exception as exc:
        send({"type": "fatal", "error": live_rtc._scrub(exc)})
        return 1
    if drive and driver is None and dispatch:
        from .driver import Driver, load_computer_use  # noqa: PLC0415 - Windows, Linux: the brain acts itself
        from .safety import Policy  # noqa: PLC0415

        if not load_computer_use():
            send({"type": "fatal", "error": "L'outil computer_use de Hermes manque : lance « hermes computer-use install »."})
            return 1
        driver = Driver(lambda args: dispatch("computer_use", args), Policy.from_settings(setting),
                        approvals=commands.approvals_mode(), show=send, snap=lambda: ask_snap())
    send({"type": "ready", **commands.choices(setting), "guard": commands._guard(setting),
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
    threading.Thread(target=reader, daemon=True).start()

    def receive(task_id: str) -> Optional[dict[str, Any]]:
        if task_id in cancelled:
            return None
        return replies.setdefault(task_id, queue.Queue()).get()

    pending: dict[str, list[dict[str, Any]]] = {}

    def tell(message: dict[str, Any]) -> None:
        """Drive mode: the app is told each step (to show it); the calls stay here, to be run by the driver."""
        kind = message.get("type")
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
        results = driver.run(calls, lambda: task_id in cancelled)
        for call, result in zip(calls, results):
            send({"type": "result", "id": task_id, "call_id": call.get("call_id"), "name": call.get("name"),
                  "ok": bool((result.get("result") or {}).get("ok", True))})
        if task_id in cancelled:
            return None
        return {"results": results, **driver.look()}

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
