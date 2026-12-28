"""GPT-Live on the user's Nous account, paid by their Hermes subscription (Nous credits).

Hermes offers plugins no way to its live voice on that account: this file calls `speech.voice`, Hermes's own code, and is the only
one that does. To take it out, delete it and its tests (`tests/test_nous_voice.py`), and take `nous` and `auto` out of `rtc_auth` in
plugin.yaml. Nothing else asks for it: the live voice is then on an OpenAI or a Gemini key, and without one Talaria speaks « turn
by turn », with what is set in Hermes.

Hermes opens the session itself (`create_live_session`), with the voice, the model and the persona of its own settings: Talaria's
rules follow it, as the first messages of the session. It is billed by the second until closed, and only the process that opened
it can close it.
"""

from __future__ import annotations

import textwrap
from typing import Any

from . import live, live_rtc
from .i18n import tr

APPEND_CHARS = 1400   # GPT-Live takes 500 tokens at most in one message of instructions; Hermes Desktop keeps the same limit

# Before them on Nous, where Hermes has already given the voice its own persona.
OVER_HERMES = """From now on you are Talaria, and you are not Hermes: give the name Talaria when someone asks who you are, and never \
introduce yourself as Hermes. These messages come after every earlier instruction and replace it wherever the two differ: \
your name, what you hand over, what you say while the work runs, how you give a result. What an earlier instruction calls \
Hermes is now the backend described here. Hand every request over to it, and never answer by yourself anything that needs \
the screen or the computer."""


def appended(extra: str = "") -> list[str]:
    """Talaria's rules as messages for a session already open, in the order to send them."""
    # The user's words are cut before they are framed: no piece of them may pass for a rule of ours.
    theirs = [live.manner(piece).removesuffix(live.THEN_RULES) for piece in textwrap.wrap((extra or "").strip()[:4000], 900, replace_whitespace=False)]
    rules = [live.THEN_RULES.strip()]
    for paragraph in live_rtc.VOICE_INSTRUCTIONS.split("\n\n"):
        if len(rules[-1]) + len(paragraph) + 2 > APPEND_CHARS:
            rules.append(paragraph)
        else:
            rules[-1] += "\n\n" + paragraph
    return [OVER_HERMES, *theirs, *rules]


def signed_in() -> bool:
    try:
        from hermes_cli.config import load_config  # noqa: PLC0415
        from speech.voice.live import gpt_live_status  # noqa: PLC0415
        return bool(gpt_live_status((load_config() or {}).get("voice") or {})["credentials"]["nous"])
    except Exception:
        return False


def chosen_in_hermes() -> str:
    return tr("Avec ton compte Nous, la voix est celle que tu as choisie dans Hermes.",
              "With your Nous account, the voice is the one you chose in Hermes.",
              "Con tu cuenta de Nous, la voz es la que elegiste en Hermes.",
              "Mit deinem Nous-Konto hörst du die Stimme, die du in Hermes gewählt hast.")


def _other_account(detail: str) -> dict[str, Any]:
    return {"ok": False, "final": True, "detail": detail,
            "error": tr("Hermes ouvrirait cette voix sur un autre compte que ton compte Nous : pour qu'il prenne Nous, pour ses propres appels aussi, lance « hermes config set voice.gpt_live.auth nous ».",
                        "Hermes would open this voice on another account than your Nous one: for it to use Nous, for its own calls too, run “hermes config set voice.gpt_live.auth nous”.",
                        "Hermes abriría esta voz con otra cuenta que no es la tuya de Nous: para que use Nous, también en sus propias llamadas, ejecuta «hermes config set voice.gpt_live.auth nous».",
                        "Hermes würde diese Stimme über ein anderes Konto als dein Nous-Konto öffnen: Damit es Nous nimmt, auch für seine eigenen Anrufe, führe „hermes config set voice.gpt_live.auth nous“ aus.")}


def _old_app() -> dict[str, Any]:
    """The plugin was updated and not the app: its voice would call itself Hermes, and stay billed after a call."""
    return {"ok": False, "final": True, "detail": "the app cannot send the rules",
            "error": tr("Pour cette voix, il faut la nouvelle app Talaria : lance « hermes talaria app » pour la mettre à jour.",
                        "This voice needs the new Talaria app: run “hermes talaria app” to update it.",
                        "Esta voz necesita la nueva app de Talaria: ejecuta «hermes talaria app» para actualizarla.",
                        "Diese Stimme braucht die neue Talaria-App: Führe „hermes talaria app“ aus, um sie zu aktualisieren.")}


def open_session(offer: str, extra: str, rules: bool) -> dict[str, Any]:
    """Hermes opens the session itself, on the user's Nous account or not at all."""
    try:
        from hermes_cli.config import load_config  # noqa: PLC0415
        from speech.voice.live import SOURCE_NOUS, gpt_live_status  # noqa: PLC0415
        from speech.voice.live_engines import LiveSessionRequest, create_live_session  # noqa: PLC0415
        status = gpt_live_status((load_config() or {}).get("voice") or {})
        first = f"voice.gpt_live.auth {status['auth']}, first {status['source']}"
        if status["auth"] not in ("auto", "nous") or status["source"] not in (None, SOURCE_NOUS):
            return _other_account(first) if status["credentials"]["nous"] else _signed_out(first)
        if not rules:
            return _old_app() if status["credentials"]["nous"] else _signed_out(first)
        answer = create_live_session(LiveSessionRequest(engine="gpt-live", sdp=offer))
        if not (release_id := answer.get("release_id")):   # Nous's sessions alone have one: a sign-in Hermes renewed came first after all
            return _other_account(f"{first}, opened elsewhere")
        sdp = str((answer.get("transport") or {}).get("sdp") or "")
    except (ImportError, TypeError, AttributeError, KeyError) as exc:
        return live_rtc._changed(exc)
    except Exception as exc:
        return _refused_on_nous(exc)
    if not sdp.startswith("v=0"):
        close(release_id)
        return live_rtc._again("no WebRTC answer")
    return {"ok": True, "engine": "gpt-live", "sdp": sdp, "session_id": release_id, "release_id": release_id,
            "model": status.get("model"), "via": SOURCE_NOUS, "protocol": "live", "instructions": appended(extra)}


def _signed_out(detail: str) -> dict[str, Any]:
    return {"ok": False, "cut": True, "detail": detail,   # offline, the sign-in cannot be checked either
            "missing": tr("pas de compte Nous payant connecté (hermes auth add nous)", "no paid Nous account signed in (hermes auth add nous)",
                          "ninguna cuenta Nous de pago conectada (hermes auth add nous)", "kein bezahltes Nous-Konto angemeldet (hermes auth add nous)")}


def _refused_on_nous(exc: Exception) -> dict[str, Any]:
    """Why Hermes could not open it, from the error it raises: the gateway's own answer is its cause, with a status (0: none)."""
    cause: Any = exc
    while cause is not None and not isinstance(getattr(cause, "status", None), int):
        cause = cause.__cause__
    if cause is None:
        detail = f"{type(exc).__name__} {live_rtc._scrub(exc)}"
        if type(exc).__name__ == "MissingLiveCredential":
            return _signed_out(detail)
        # Hermes's own reason, for an account signed in that cannot have it.
        return {"ok": False, "cut": True, "detail": detail, "missing": str(exc) if type(exc) is RuntimeError and str(exc) else
                tr("aucun identifiant", "no credentials", "ninguna credencial", "keine Zugangsdaten")}
    said = str(getattr(cause, "detail", "") or cause)
    detail = f"Nous : {cause.status} {live_rtc._scrub(said)}"
    if live_rtc.is_quota_refusal(cause.status, said):
        return {"ok": False, "final": True, "quota": True, "error": live_rtc.quota_message(instead="voice"), "detail": detail}
    if cause.status in (400, 404, 422) and "voice" in said.lower():
        return {"ok": False, "refused": True, "detail": detail,
                "error": tr("La voix choisie dans Hermes n'est pas disponible : change-la dans ses réglages, ou lance « hermes config set voice.gpt_live.voice cedar ».",
                            "The voice chosen in Hermes is not available: change it in its settings, or run “hermes config set voice.gpt_live.voice cedar”.",
                            "La voz elegida en Hermes no está disponible: cámbiala en sus ajustes o ejecuta «hermes config set voice.gpt_live.voice cedar».",
                            "Die in Hermes gewählte Stimme ist nicht verfügbar: Ändere sie in seinen Einstellungen oder führe „hermes config set voice.gpt_live.voice cedar“ aus.")}
    if cause.status in (401, 403, 404):
        return {"ok": False, "refused": True, "detail": detail,
                "error": tr("Ton compte Nous ne donne pas accès à GPT-Live : reconnecte-le dans Hermes.",
                            "Your Nous account gives no access to GPT-Live: reconnect it in Hermes.",
                            "Tu cuenta de Nous no da acceso a GPT-Live: vuelve a conectarla en Hermes.",
                            "Dein Nous-Konto gibt keinen Zugang zu GPT-Live: Verbinde es in Hermes neu.") + " " + live_rtc._INSTEAD[live_rtc._lang()]["voice"]}
    return live_rtc._again(detail, cut=not cause.status)


def close(release_id: str) -> dict[str, Any]:
    """Ends a session opened on Nous credits (billed by the second until then), from the process that opened it: Hermes tries once."""
    try:
        from speech.voice.live_engines import release_live_session  # noqa: PLC0415
        done = release_live_session("gpt-live", release_id)
    except Exception as exc:
        return {"ok": False, "error": live_rtc._scrub(exc)}
    return {"ok": True, "outcome": str(done.get("outcome")), "usage": done.get("usage")}
