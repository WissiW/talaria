"""talaria_batch: run several computer_use actions in one model round-trip, then verify once.

The model plans the steps from one capture (click the search field, type, press return) and this
executor runs them back to back through Hermes's own tool pipeline, the very path the model's direct
computer_use calls take: same driver session, same device (your Mac when the agent runs elsewhere),
same approvals, hard blocks and stop button. It stops at the first failure or refusal, and ends with
one capture of the same app so the model sees the result without another call.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Callable, Optional

from .driver import _ELEMENT_RE, UNCHECKED, painted, parse_capture
from .conversation import check, writes
from .safety import Policy, cover, covered
from .tracker import ScreenState

BATCH_ACTIONS = frozenset({
    "click", "double_click", "right_click", "middle_click", "drag", "scroll", "type", "key", "set_value", "wait",
})
_STEP_KEYS = frozenset({
    "action", "element", "coordinate", "button", "modifiers", "from_element", "to_element", "from_coordinate",
    "to_coordinate", "direction", "amount", "value", "text", "keys", "seconds", "delivery_mode", "bring_to_front",
    "device",
})
_IGNORED_KEYS = frozenset({"capture_after"})  # the batch captures once at the end anyway
VERIFY_MODES = ("som", "ax", "vision", "none")
_NO_TARGET = "no active window"

Dispatch = Callable[[str, dict[str, Any]], Any]


def _parse(result: Any) -> dict[str, Any]:
    if isinstance(result, dict):
        return result.get("action_result") or {"ok": True}
    try:
        payload = json.loads(result) if isinstance(result, str) else {}
    except ValueError:
        return {"ok": False, "error": cover(str(result))[:300]}
    return payload if isinstance(payload, dict) else {"ok": False, "error": cover(str(payload))[:300]}


def _failed(payload: dict[str, Any], decision: Optional[str]) -> bool:
    return bool(payload.get("error")) or payload.get("ok") is False or decision == "escalate"


def _decision(payload: dict[str, Any]) -> Optional[str]:
    verdict = payload.get("verdict")
    return verdict.get("decision") if isinstance(verdict, dict) else None


def _no_target(payload: dict[str, Any]) -> bool:
    text = f"{payload.get('message') or ''} {payload.get('error') or ''}".lower()
    return _NO_TARGET in text


def _step_report(index: int, step: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    report: dict[str, Any] = {"step": index, "action": step.get("action")}
    for key in ("ok", "effect", "code", "message", "error"):
        if payload.get(key) not in (None, ""):
            report[key] = payload[key]
    verdict = payload.get("verdict")
    if isinstance(verdict, dict) and verdict.get("decision"):
        report["decision"] = verdict["decision"]
        if verdict.get("hint"):
            report["hint"] = verdict["hint"]
    return report


# Hermes keeps the whole names and the picture in files, and says where: what is covered here would be read there.
_FILES_RE = re.compile(r"(?m)^ *\((?:shareable screenshot|(?:full )?element tree\b).* saved to .*\n?")
_FILE_HINT = "the full tree is in elements_file — read_file/search_files it, or "


def _sent(result: Any) -> Any:
    """The capture as it leaves this computer: cards, IBANs, keys and passwords covered, in the names, the text and the picture."""
    screen = parse_capture(result)
    names = {i: screen.sent(control) for i, control in screen.controls.items() if screen.sent(control) != control.label}

    def told(text: Any) -> str:
        lines = []
        for line in _FILES_RE.sub("", str(text or "")).replace(_FILE_HINT, "").split("\n"):
            if (m := _ELEMENT_RE.match(line)) is not None and int(m.group("index")) in names:   # a name cut short, or a piece of a number
                line = line[:m.start("label")] + repr(names[int(m.group("index"))]) + line[m.end("label"):]
            lines.append(line)
        return cover("\n".join(lines))
    if isinstance(result, dict) and isinstance(result.get("content"), list):
        image, content = painted(screen, screen.image) if screen.image else "", []
        for part in result["content"]:
            if isinstance(part, dict) and part.get("type") == "text":
                part = {**part, "text": told(part.get("text"))}
            elif screen.image and isinstance(part, dict) and part.get("type") == "image_url" and image != screen.image:
                part = {"type": "image_url", "image_url": {"url": f"data:{screen.mime};base64,{image}"}} if image else {"type": "text", "text": UNCHECKED}
            content.append(part)
        meta = {key: value for key, value in (result.get("meta") or {}).items() if key not in ("elements_file", "screenshot_path")}
        return {**result, "content": content, "text_summary": told(result.get("text_summary")), "meta": meta}
    try:
        payload = json.loads(result) if isinstance(result, str) else result
    except ValueError:
        return told(result)
    if not isinstance(payload, dict):
        return covered(payload)
    payload = {key: value for key, value in payload.items() if key not in ("elements_file", "screenshot_path")}
    if isinstance(payload.get("elements"), list):
        payload["elements"] = [{**e, "label": names[e["index"]]} if isinstance(e, dict) and e.get("index") in names else e for e in payload["elements"]]
    return covered({**payload, **({"summary": told(payload["summary"])} if payload.get("summary") else {})})


def validate_steps(steps: Any, max_steps: int) -> Optional[str]:
    if not isinstance(steps, list) or not steps:
        return "steps must be a non-empty list of computer_use actions"
    if len(steps) > max_steps:
        return f"too many steps ({len(steps)}); the limit is {max_steps}. Split the work and verify in between."
    for i, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            return f"step {i} is not an object"
        action = str(step.get("action") or "").strip().lower()
        if action not in BATCH_ACTIONS:
            return (f"step {i}: action {action!r} is not allowed in a batch (allowed: {', '.join(sorted(BATCH_ACTIONS))}). "
                    "Capture and focus_app are separate computer_use calls.")
        unknown = set(step) - _STEP_KEYS - _IGNORED_KEYS
        if unknown:
            return (f"step {i}: unknown field(s) {sorted(unknown)}; app/pid/window_id are not step fields "
                    "(input goes to the window of the latest capture)")
    return None


def run_batch(
    args: dict[str, Any], *, dispatch: Dispatch, policy: Policy, screen: Callable[[], ScreenState],
    record_capture: Callable[[Any], None], interrupted: Callable[[], bool], hooks_active: bool,
    max_steps: int = 12, guided: bool = False, guided_delay: float = 1.2, stop_on_unverified: bool = False, typed: Any = False,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    """``hooks_active``: the dispatch path runs Hermes's pre_tool_call hooks (Talaria's included), so a step that
    needs the user's OK is asked in place; without them the batch stops before such a step instead."""
    steps = args.get("steps")
    if (problem := validate_steps(steps, max_steps)) is not None:
        return json.dumps({"ok": False, "error": problem})
    verify = str(args.get("verify") or "som").lower()
    if verify not in VERIFY_MODES:
        return json.dumps({"ok": False, "error": f"verify must be one of {', '.join(VERIFY_MODES)}"})
    guided = guided or bool(args.get("guided"))
    stop_on_unverified = stop_on_unverified or bool(args.get("stop_on_unverified"))

    start = screen()
    app, device = start.app or None, start.device or None
    asks = check({"action": "run_steps", "steps": [{**step, "action": str(step["action"]).strip().lower()} for step in steps]}, start, policy, typed)
    if asks is not None and asks.kind == "several":
        return json.dumps({"ok": False, "error": asks.message})

    def capture(mode: str) -> Any:
        call: dict[str, Any] = {"action": "capture", "mode": mode}
        if app:
            call["app"] = app        # the window the model was working in, never whatever is frontmost
        if device:
            call["device"] = device  # the same computer as the model's own capture
        result = dispatch("computer_use", call)
        record_capture(result)
        return result

    reports: list[dict[str, Any]] = []
    done = 0
    stopped: Optional[str] = None
    detail: Optional[str] = None
    for i, raw in enumerate(steps, 1):
        if interrupted():
            stopped, detail = "stopped_by_user", "The user stopped; the remaining steps were not run."
            break
        step = {k: v for k, v in raw.items() if k in _STEP_KEYS}
        step["action"] = str(step["action"]).strip().lower()
        if device and "device" not in step:
            step["device"] = device
        current = screen()
        verdict = check(step, current, policy, typed or any(writes(earlier, current) for earlier in steps[:i - 1]))
        if verdict is not None and (verdict.kind == "block" or not hooks_active):
            kind, message = verdict.kind, verdict.message
            reports.append({"step": i, "action": step["action"], "ok": False, "refused": kind, "error": message})
            stopped = "blocked" if kind == "block" else "needs_confirmation"
            detail = message if kind == "block" else (
                message + " Run this step as a single computer_use call so the user is asked; do not retry it in a batch.")
            break

        payload = _parse(dispatch("computer_use", step))
        if _no_target(payload) and app:
            # The driver lost its target (idle timeout, restart). Re-capture the same app once and retry, but
            # only if the element index still names the control the model saw.
            seen = current.labels.get(step.get("element")) if step.get("element") is not None else None
            capture("ax")
            now = screen().labels.get(step.get("element")) if step.get("element") is not None else None
            if step.get("element") is None or (seen and seen == now):
                payload = _parse(dispatch("computer_use", step))
            else:
                payload = {"ok": False, "code": "stale_target",
                           "error": "The window was re-captured and its element indices changed. Look at the "
                                    "verification capture and plan again."}

        report = _step_report(i, step, payload)
        reports.append(report)
        decision = _decision(payload)
        if _failed(payload, decision):
            stopped, detail = "step_failed", report.get("error") or report.get("hint") or report.get("message") \
                or "the step did not land"
            break
        done += 1
        if stop_on_unverified and decision == "verify_fresh_state":
            stopped, detail = "unverified", "Stopped on an unconfirmed step: check the capture before going on."
            break
        if guided and i < len(steps):
            waited = 0.0
            while waited < guided_delay and not interrupted():
                sleep(min(0.1, guided_delay - waited))
                waited += 0.1

    summary: dict[str, Any] = {"ok": stopped is None, "completed": done, "planned": len(steps), "steps": reports}
    if app:
        summary["app"] = app
    if stopped:
        summary["stopped"] = stopped
        summary["detail"] = detail

    if verify == "none" or stopped == "stopped_by_user" or interrupted():
        return json.dumps(covered({"talaria_batch": summary}))

    result = _sent(capture(verify))
    report_line = json.dumps(covered({"talaria_batch": summary}))
    if isinstance(result, dict) and result.get("_multimodal") and isinstance(result.get("content"), list):
        envelope = dict(result)
        envelope["content"] = [dict(part) for part in result["content"]]
        first = envelope["content"][0] if envelope["content"] else None
        if isinstance(first, dict) and first.get("type") == "text":
            first["text"] = report_line + "\n\n" + str(first.get("text") or "")
        else:
            envelope["content"].insert(0, {"type": "text", "text": report_line})
        envelope["text_summary"] = report_line + "\n\n" + str(result.get("text_summary") or "")
        return envelope
    return json.dumps({**json.loads(report_line), "capture": result})
