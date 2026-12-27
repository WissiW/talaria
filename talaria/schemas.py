"""Model-facing schema for talaria_batch. Kept compact: it rides every request."""

HIDDEN = ("“[masqué]” or a plain grey box in what comes back is a card number, an IBAN, a key or a password that Talaria keeps from you: say that it is hidden, "
          "never guess it, never give it as text to type.")

TALARIA_BATCH = {
    "name": "talaria_batch",
    "description": (
        "Run several computer_use input actions in ONE call, then take one capture of the same app to verify. Use it "
        "right after a computer_use capture when the next steps are all valid on the screen you just saw, e.g. click "
        "a field, type, press return. Steps go to the window (and device) of that capture. Each step is a "
        "computer_use argument object without app/pid/window_id "
        "(actions: click, double_click, right_click, middle_click, drag, scroll, type, key, set_value, wait). "
        "Element indices refer to the latest capture; a step that changes the screen should be the last one that "
        "uses indices. A send, publication, payment or deletion goes to Hermes's own approval; when the user turned approvals "
        "off, nothing is asked, so get their explicit yes in the conversation first. Stops at the first step that "
        "fails or is blocked, and when the user presses Stop; read `talaria_batch.stopped` and follow `detail`. "
        "Same approvals as computer_use. " + HIDDEN
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "steps": {
                "type": "array",
                "minItems": 1,
                "maxItems": 12,   # the setting batch_max_steps: see batch_schema
                "items": {"type": "object"},
                "description": "Ordered computer_use argument objects, e.g. "
                               "[{\"action\":\"click\",\"element\":14},{\"action\":\"type\",\"text\":\"facture\"},"
                               "{\"action\":\"key\",\"keys\":\"return\"}]",
            },
            "verify": {
                "type": "string",
                "enum": ["som", "ax", "vision", "none"],
                "default": "som",
                "description": "Capture taken after the steps: som (image + numbered elements), ax (text only, for "
                               "models without vision), vision (image only) or none.",
            },
            "guided": {
                "type": "boolean",
                "description": "Pause between steps so the user can follow along (when they asked to be shown how).",
            },
            "stop_on_unverified": {
                "type": "boolean",
                "description": "Stop as soon as a step is delivered but not confirmed by the driver.",
            },
        },
        "required": ["steps"],
    },
}


def batch_schema(max_steps: int) -> dict:
    """The schema with the limit the tool applies."""
    parameters = TALARIA_BATCH["parameters"]
    steps = {**parameters["properties"]["steps"], "maxItems": max_steps}
    return {**TALARIA_BATCH, "parameters": {**parameters, "properties": {**parameters["properties"], "steps": steps}}}


TALARIA_DO = {
    "name": "talaria_do",
    "description": (
        # Its first sentence is all Hermes's tool search shows of it: 80 characters, no more.
        "Use this instead of computer_use, on any app or screen: {\"task\": \"the errand\"}. "
        "Talaria Live reads the front window, opens apps, clicks and types in a few seconds, shows it in its capsule, and "
        "returns its answer and the steps. It is for anything on this computer (open an app, fill a field, move an event, "
        "write a note). Give the whole errand in one call, in plain words, with every detail it needs (names, dates, text "
        "to type); it cannot ask you questions. "
        "Sending, publishing, paying, deleting or giving an access waits there for the user's own yes: you cannot give it "
        "for them, and no answer means it is not done (also when Hermes's approvals are off). Banking, tax and "
        "password apps are off limits. Report its answer to the user in your own words. " + HIDDEN
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "task": {"type": "string", "description": "The errand, e.g. \"In Calendar, move tomorrow's call with Sarah "
                                                      "to 4 pm\"."},
        },
        "required": ["task"],
    },
}
