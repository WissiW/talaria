"""Model-facing schema for talaria_batch. Kept compact: it rides every request."""

TALARIA_BATCH = {
    "name": "talaria_batch",
    "description": (
        "Run several computer_use input actions in ONE call, then take one capture of the same app to verify. Use it "
        "right after a computer_use capture when the next steps are all valid on the screen you just saw, e.g. click "
        "a field, type, press return. Steps go to the window (and device) of that capture. Each step is a "
        "computer_use argument object without app/pid/window_id "
        "(actions: click, double_click, right_click, middle_click, drag, scroll, type, key, set_value, wait). "
        "Element indices refer to the latest capture; a step that changes the screen should be the last one that "
        "uses indices. A send, payment or deletion waits for the user's confirmation. Stops at the first step that "
        "fails or is blocked, and when the user presses Stop; read `talaria_batch.stopped` and follow `detail`. "
        "Same approvals as computer_use."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "steps": {
                "type": "array",
                "minItems": 1,
                "maxItems": 24,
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
