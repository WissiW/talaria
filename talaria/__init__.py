"""Talaria: live, voice-driven control of the computer for Hermes.

Talaria only adds; it never replaces or reconfigures what Hermes already does (voice, wake word,
computer_use, browser, the Stop button, approvals, models). What it adds:
  * talaria_batch   several desktop actions per model round-trip, run through Hermes's own tool
                    pipeline, then one verification capture of the same app
  * live mode       short per-turn instructions, only in conversations where you turn it on
  * guided mode     one action at a time with a pause, to follow along ("show me how")
  * safety rails    password/banking apps and sites blocked, card numbers and IBANs never typed,
                    sends/publications/payments/deletions put to Hermes's approvals; they apply to
                    Talaria's own work only, so your other Hermes agents keep working exactly as before
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import logging
import os
import re
import sys
import unicodedata
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

from . import brain, commands, connector_policy, conversation
from .batch import run_batch
from .context import BEHIND, NO_SCREEN, build_context
from .safety import INPUT_ACTIONS, Policy, off_limits
from .errand import run_errand
from .i18n import tr
from .schemas import TALARIA_DO, batch_schema
from .tracker import Tracker, parse_capture, session_key

logger = logging.getLogger(__name__)

_BROWSER_TOOLS = frozenset({"browser_exec", "browser_cdp"})
_HANDS = frozenset({"talaria_do", "talaria_batch", "computer_use"})
_IN_BATCH: contextvars.ContextVar[bool] = contextvars.ContextVar("talaria_in_batch", default=False)
_PROGRAMS = frozenset({"webhook", "msgraph_webhook", "api_server"})   # what Hermes takes for a program, not a person
NOBODY = ("Not done: nobody is there to say yes in this run, so Talaria does not touch the screen. Do not do it another way and do not "
          "hand it over again: say that it waits for the user, who can ask for it in a conversation.")


def _hermes_pipeline() -> Optional[Callable[..., Any]]:
    """Hermes's full tool-call path (hooks, device routing, approvals, stop): the one the model's own calls
    take. Falls back to ctx.dispatch_tool when this Hermes does not expose it, and inside the isolated plugin
    host (plugins.isolation: host), where only ctx.dispatch_tool reaches the gateway's own driver sessions."""
    if "hermes_cli.plugin_host_child" in sys.modules:
        return None
    try:
        from tools.calls import handle_function_call  # noqa: PLC0415 - optional, resolved at call time
        return handle_function_call
    except Exception:  # pragma: no cover - depends on the Hermes build
        try:
            from model_tools import handle_function_call  # noqa: PLC0415 - older alias
            return handle_function_call
        except Exception:
            return None


def _hermes_interrupted() -> bool:
    """True once the user pressed Stop (or said stop) in Hermes for the running turn."""
    try:
        from tools.context import is_interrupted  # noqa: PLC0415
        return bool(is_interrupted())
    except Exception:  # pragma: no cover
        return False


class Talaria:
    """All runtime state lives here so tests can build one against a fake context."""

    def __init__(self, ctx: Any, *, pipeline: Optional[Callable[..., Any]] = None,
                 interrupted: Optional[Callable[[], bool]] = None, use_hermes_pipeline: bool = True) -> None:
        self.ctx = ctx
        self.tracker = Tracker()
        self._pipeline = pipeline
        self._use_hermes_pipeline = use_hermes_pipeline
        self._interrupted = interrupted or _hermes_interrupted

    # ── settings ────────────────────────────────────────────────────────────
    def setting(self, key: str, default: Any) -> Any:
        try:
            value = self.ctx.get_config(key, default)
        except Exception:  # settings must never break a tool call
            logger.debug("talaria: could not read setting %s", key, exc_info=True)
            return default
        return default if value is None else value

    def batch_max_steps(self) -> int:
        try:
            return max(1, int(self.setting("batch_max_steps", 12)))
        except (TypeError, ValueError):   # read when Hermes starts too: a wrong value must not keep the plugin out
            return 12

    def policy(self) -> Policy:
        from .driver import their_policy  # noqa: PLC0415 - an app the person protected runs under another name than its menu's
        return their_policy(self.setting)

    def live_for(self, key: str) -> bool:
        state = self.tracker.get(key)
        return state.live if state.live is not None else bool(self.setting("always_on", False))

    def surface(self) -> str:
        """Where the conversation runs (desktop, cli, telegram...), from Hermes; "" when this Hermes cannot say."""
        try:
            return str(self.ctx.session_surface() or "")
        except Exception:
            return ""

    def guards_apply(self, key: str) -> bool:
        """Talaria's rails cover its own work: its batches and conversations in live mode. Elsewhere Hermes's own
        rules alone decide, unless the user widened the scope to every conversation."""
        return _IN_BATCH.get() or self.live_for(key) or str(self.setting("guard_scope", "talaria")) == "everywhere"

    def handed(self) -> bool:
        """A run that another program started, as Talaria starts the agent it hands a request to (`--source tool`): what is protected
        stays so there. Hermes says it of the turn; this process is its gateway, that every conversation shares."""
        source = getattr(self.ctx, "session_source", None)
        try:
            return callable(source) and source() == "tool"
        except Exception:   # not known: what is protected stays so
            return True

    def nobody_there(self) -> bool:
        """A run where nobody can say yes: a cron job, `hermes chat -q`, a program's call, a turn Hermes starts by itself, a helper
        of another agent. Hermes's own approvals can be set to say yes there. When it cannot be known, nobody is."""
        def ask(name: str) -> Any:
            return getter() if callable(getter := getattr(self.ctx, name, None)) else None
        try:
            if any(ask(name) for name in ("current_cron_execution", "in_delegated_child", "fork_origin", "turn_origin")):
                return True
            if str(ask("session_surface") or "").lower() in _PROGRAMS:
                return True
            if "hermes_cli.plugin_host_child" in sys.modules:   # this process belongs to no turn: only the ways above know
                return ask("session_source") in ("oneshot", "tool")
            try:
                from gateway.session_context import get_session_env  # noqa: PLC0415
            except ImportError:
                get_session_env = os.environ.get
            try:
                from gateway.session_finite import is_finite_turn  # noqa: PLC0415 - one taken in by a gateway leaves no other mark
                single = is_finite_turn()
            except ImportError:
                single = get_session_env("HERMES_SINGLE_QUERY_SESSION")
            return bool(single or get_session_env("HERMES_CRON_SESSION"))
        except Exception:   # raised from the hook, Hermes would run the errand without a question
            logger.warning("talaria: could not tell whether somebody is there", exc_info=True)
            return True

    # ── tool ────────────────────────────────────────────────────────────────
    def batch_handler(self, args: dict[str, Any], **kwargs: Any) -> Any:
        key = session_key(kwargs)
        state = self.tracker.get(key)
        pipeline = self._pipeline or (_hermes_pipeline() if self._use_hermes_pipeline else None)
        ids = {k: kwargs[k] for k in ("task_id", "session_id", "conversation_id") if kwargs.get(k)}
        call_prefix = f"talaria-{uuid.uuid4().hex[:8]}"
        counter = iter(range(1, 1000))

        def dispatch(tool: str, tool_args: dict[str, Any]) -> Any:
            if pipeline is not None:
                return pipeline(tool, dict(tool_args), tool_call_id=f"{call_prefix}-{next(counter)}",
                                user_task=kwargs.get("user_task"), **ids)
            forward = dict(ids)
            if kwargs.get("parent_agent") is not None:
                forward["parent_agent"] = kwargs["parent_agent"]
            return self.ctx.dispatch_tool(tool, tool_args, **forward)

        token = _IN_BATCH.set(True)
        try:
            return run_batch(
                args or {}, dispatch=dispatch, policy=self.policy(), screen=lambda: self.tracker.get(key).screen,
                record_capture=lambda result: self.tracker.record_capture(key, result),
                interrupted=self._interrupted, hooks_active=pipeline is not None,
                max_steps=self.batch_max_steps(), guided=state.guided,
                guided_delay=float(self.setting("follow_along_delay", 1.2)),
                stop_on_unverified=bool(self.setting("stop_on_unverified", False)), typed=state.typed,
            )
        except Exception as exc:  # handlers never raise
            logger.exception("talaria_batch failed")
            return json.dumps({"ok": False, "error": f"talaria_batch failed: {exc}"})
        finally:
            _IN_BATCH.reset(token)

    def errand_handler(self, args: dict[str, Any], **kwargs: Any) -> Any:
        try:
            if self.nobody_there():
                return json.dumps({"ok": False, "error": NOBODY})
            return run_errand(str((args or {}).get("task") or ""), interrupted=self._interrupted)
        except Exception as exc:  # handlers never raise
            logger.exception("talaria_do failed")
            return json.dumps({"ok": False, "error": f"talaria_do failed: {exc}"})

    # ── hooks ───────────────────────────────────────────────────────────────
    def pre_tool_call(self, tool_name: str = "", args: Any = None, task_id: str = "", **kwargs: Any) -> Any:
        key = session_key({"task_id": task_id, **kwargs})
        if tool_name in _HANDS and self.tracker.get(key).behind:
            return {"action": "block", "message": NO_SCREEN}
        if tool_name == "talaria_do" and self.nobody_there():
            return {"action": "block", "message": NOBODY}
        if tool_name == "talaria_do" and (task := str((args if isinstance(args, dict) else {}).get("task") or "").strip()):
            # Hermes's own approval; its "always" is for this exact text, the one errand.py hands over.
            return {"action": "approve", "rule_key": "talaria:errand:" + hashlib.sha256(task.encode()).hexdigest(),
                    "message": tr(f"Talaria va faire ça sur ton écran : {task}", f"Talaria will do this on your screen: {task}",
                                  f"Talaria va a hacer esto en tu pantalla: {task}", f"Talaria macht das auf deinem Bildschirm: {task}")}
        if connector_policy.classify(tool_name):
            # Only Talaria's own work, whatever guard_scope says: holding every Hermes send would stop a night task
            # that mails a report. Protecting all of Hermes comes later, as its own switch (issue #15).
            mine = _IN_BATCH.get() or self.live_for(key)
            return connector_policy.verdict(tool_name, args, self.surface()) if mine else None
        if tool_name != "computer_use" and tool_name not in _BROWSER_TOOLS:
            return None
        whole = self.guards_apply(key)
        if not whole and not self.handed():
            return None
        args = args if isinstance(args, dict) else {}
        state = self.tracker.get(key)
        if tool_name == "computer_use":
            verdict = conversation.check(args, state.screen, self.policy(), state.typed)
            if verdict is not None and verdict.kind in ("unread", "several") and not whole:
                return None
        else:
            verdict = self.policy().check_browser(tool_name, args)
        if verdict is None:
            return None
        if verdict[0] == "approve":
            if not whole:   # nobody is in front of that agent to say yes: Hermes's own rules decide, as before
                return None
            screen = state.screen
            typed = state.typed if state.typed_in == (screen.app, screen.title) else ""
            known = (typed or conversation.writes(args, screen)) and not state.pasted and not conversation.pastes(args, screen)
            if tool_name == "computer_use" and verdict.about not in ("pay", "delete", "allow") and not known:
                return {"action": "approve", "rule_key": f"talaria:once:{uuid.uuid4().hex}",
                        "message": verdict.message + " Talaria does not know what text may leave with it, so this yes is only for this once."}
            return {"action": "approve", "message": verdict[1], "rule_key": self._confirm_key(args, screen, typed)}
        return {"action": "block", "message": verdict[1]}

    @staticmethod
    def _confirm_key(args: dict[str, Any], screen: Any, typed: str) -> str:
        """What a "Session" or "Always" answer is for: this very call, on this very window, with this very text."""
        what = json.dumps([screen.app, screen.title, screen.labels, args, typed], sort_keys=True, default=str)
        name = re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", screen.app).encode("ascii", "ignore").decode().lower())
        return f"talaria:{name.strip('-')[:40]}-{hashlib.sha256(what.encode()).hexdigest()}"

    def post_tool_call(self, tool_name: str = "", args: Any = None, result: Any = None, task_id: str = "",
                       **kwargs: Any) -> None:
        if tool_name != "computer_use":
            return
        args = args if isinstance(args, dict) else {}
        state = self.tracker.get(session_key({"task_id": task_id, **kwargs}))
        if conversation.writes(args, state.screen):
            state.typed_in, state.pasted = (state.screen.app, state.screen.title), state.pasted or conversation.pastes(args, state.screen)
            state.typed += json.dumps(args, sort_keys=True, default=str)
        elif state.typed and conversation.sends(args, state.screen) and conversation.done(result):
            state.typed, state.pasted = "", False
        elif state.typed and any(action in INPUT_ACTIONS for action, _ in conversation.each(args)):   # a key may erase of it, a click put the rest elsewhere
            state.typed += json.dumps(args, sort_keys=True, default=str)
        if args.get("action") == "capture" or args.get("capture_after"):
            self.tracker.record_capture(session_key({"task_id": task_id, **kwargs}), result,
                                        device=str(args.get("device") or ""))

    def transform_tool_result(self, tool_name: str = "", args: Any = None, result: Any = None, **kwargs: Any) -> Optional[str]:
        """What the agent Talaria started sees of a protected window: nothing. Which one it is shows only once it is captured."""
        if tool_name != "computer_use" or not self.handed() or (screen := parse_capture(result)) is None:
            return None
        policy = self.policy()
        name = screen.app if policy.app_blocked(screen.app, running=True) else policy.page_blocked(screen.app, screen.title)
        return json.dumps({"ok": False, "error": off_limits(name)}) if name else None

    def pre_llm_call(self, session_id: str = "", task_id: str = "", **kwargs: Any) -> Any:
        key = session_key({"session_id": session_id, "task_id": task_id})
        asked = kwargs.get("user_message")
        self.tracker.get(key).behind = isinstance(asked, str) and any(line in asked for line in BEHIND.values())
        if not self.live_for(key):
            return None
        return {"context": build_context(guided=self.tracker.get(key).guided) + "\n" + connector_policy.LIVE_NOTE}

    def on_session_finalize(self, session_id: str = "", **kwargs: Any) -> None:
        if session_id:
            self.tracker.drop(session_id)

    # ── slash command ───────────────────────────────────────────────────────
    def slash(self, raw_args: str = "", *, session_id: str = "", **kwargs: Any) -> str:
        state = self.tracker.get(session_key({"session_id": session_id, **kwargs}))
        policy = self.policy()
        return commands.handle_slash(raw_args or "", state, always_on=bool(self.setting("always_on", False)),
                                     blocked_apps=len(policy.blocked_apps), blocked_domains=len(policy.blocked_domains),
                                     guard_scope=str(self.setting("guard_scope", "talaria")))


async def link_state(params: dict, **kwargs: Any) -> dict:
    """``plugin.talaria.state``: the page's way to this computer while another machine's agent is on screen."""
    from .dashboard import plugin_api
    return await plugin_api.state()


async def link_command(params: dict, **kwargs: Any) -> dict:
    """``plugin.talaria.command``: the page's buttons, by the same way."""
    from .dashboard import plugin_api
    return await plugin_api.command(plugin_api.Command(**{k: params[k] for k in ("cmd", "text", "which") if k in params}))


async def link_blind(params: dict, **kwargs: Any) -> dict:
    """``plugin.talaria.blind``: among these models, those Hermes's catalogue says cannot look at an image."""
    asked = params.get("models") if isinstance(params.get("models"), dict) else {}
    return {"models": {str(provider): [m for m in names[:1000] if commands.sees(str(provider), str(m)) is False]
                       for provider, names in list(asked.items())[:100] if isinstance(names, list)}}


def register(ctx: Any) -> None:
    plugin = Talaria(ctx)
    if callable(getattr(ctx, "register_rpc", None)):  # older Hermes: the page keeps its first way only
        ctx.register_rpc("state", link_state)
        ctx.register_rpc("command", link_command)
        ctx.register_rpc("blind", link_blind)
    ctx.register_tool(name="talaria_batch", toolset="talaria", schema=batch_schema(plugin.batch_max_steps()), handler=plugin.batch_handler,
                      description="Several desktop actions in one call, verified once", emoji="🪽")
    ctx.register_tool(name="talaria_do", toolset="talaria", schema=TALARIA_DO, handler=plugin.errand_handler,
                      description="An on-screen errand on this computer, done fast by Talaria Live", emoji="🪽")
    ctx.register_hook("pre_tool_call", plugin.pre_tool_call)
    ctx.register_hook("post_tool_call", plugin.post_tool_call)
    ctx.register_hook("transform_tool_result", plugin.transform_tool_result)
    ctx.register_hook("pre_llm_call", plugin.pre_llm_call)
    ctx.register_hook("on_session_finalize", plugin.on_session_finalize)
    ctx.register_hook("pre_transcription", brain.heard_in)
    ctx.register_command("talaria", plugin.slash, description="Talaria live mode: on, off, guide",
                         args_hint="[on|off|guide on|guide off|setup]", busy_policy="dispatch")
    ctx.register_cli_command("talaria", "Talaria: live control of this computer", commands.setup_cli,
                             lambda args: commands.run_cli(args, setting=plugin.setting, save=getattr(ctx, "set_config", None),
                                                          dispatch=getattr(ctx, "dispatch_tool", None), media=getattr(ctx, "media", None)),
                             description="hermes talaria setup [--apply] | app [--open] | token")
    skill = Path(__file__).parent / "skills" / "live-control" / "SKILL.md"
    if skill.exists():
        ctx.register_skill("live-control", skill, description="How to drive the screen fast and safely with Talaria")
