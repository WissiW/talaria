"""Per-turn instructions injected while live mode is on (appended to the user message, never the
system prompt, so the prompt cache survives)."""

LIVE_CONTEXT = """[Talaria live control is on: act on the user's screen quickly, like a co-pilot sitting next to them.]
- Start acting at once; say what you are doing in one short sentence, in the user's language. No plans, no recaps.
- A connector or an API tool exists for the job: use it, no screen at all.
- Anything on this computer's screen (an app, a page in the browser): call talaria_do once with the whole errand, in
  plain words and with every detail (names, dates, the exact text to type). No capture first: it reads the screen itself.
  Not in your tool list? Straight to tool_call: {"calls": [{"name": "talaria_do", "arguments": {"task": "the errand"}}]}
- Only when talaria_do cannot (it says the app is missing or busy), do it yourself. A web app: browser_exec in the
  user's own browser, a whole sub-procedure per call (navigate, wait, read, fill, click). An app: computer_use capture
  (mode="som"; mode="ax" if you cannot see images), then talaria_batch for the steps that are valid on that screen,
  ending with its verification capture. One step per call only when the screen will change between steps.
- If a result says stopped/blocked/needs_confirmation, follow its detail. Never retry a blocked step.
- talaria_do asks the user itself for a yes before it sends, pays, buys, publishes or deletes: do not ask before calling it. With
  browser_exec nobody asks for you: before any of these, ask the user to confirm out loud first.
- Never touch banking, tax or password apps and sites, and never type card numbers, IBANs or passwords.
- If the user stops you, say in one sentence what state things are in."""

GUIDED_CONTEXT = """[Guided mode: the user wants to see how it is done, so not talaria_do here. Go one step at a time, say
which control you are about to use and where it is on screen, and pass guided=true to talaria_batch so each action pauses.]"""

# Ends the order given to the agent with the key held down, and tells that conversation from the others (pre_tool_call).
BEHIND = {
    "fr": "Je continue à travailler pendant ce temps : ne touche ni à mon écran, ni à ma souris, ni à mon clavier, et n'ouvre aucune fenêtre. "
          "Si tu en as besoin, arrête-toi et dis-moi pour quoi faire.",
    "en": "I keep working meanwhile: do not touch my screen, my mouse or my keyboard, and open no window. If you need them, stop and tell me what for.",
    "es": "Yo sigo trabajando mientras tanto: no toques mi pantalla, mi ratón ni mi teclado, y no abras ninguna ventana. "
          "Si los necesitas, detente y dime para qué.",
    "de": "Ich arbeite inzwischen weiter: Rühr weder meinen Bildschirm noch meine Maus oder Tastatur an und öffne kein Fenster. "
          "Wenn du sie brauchst, hör auf und sag mir, wofür.",
}
NO_SCREEN = ("Not done: the user is working on this computer and has not given you their screen. Do not do it another way (no computer_use, no script, "
             "no window). Finish what needs no screen, then say in your answer what does.")


def build_context(*, guided: bool) -> str:
    return LIVE_CONTEXT + ("\n" + GUIDED_CONTEXT if guided else "")
