"""Talaria Live's voice: GPT-Live (OpenAI), paid by the user's Hermes subscription (Nous credits), or by their OpenAI key.

GPT-Live owns the voice (mic in, speech out) over WebRTC in client delegation: it decides when the user
asked for something and hands it over; Talaria's brain (`brain.py`, a vision model on the user's Hermes
access) looks at the screen and drives the Mac, and its answer goes back to GPT-Live to be said aloud.
The Nous gateway accepts only this shape (it refuses `session.delegation.responses`), the same one
Hermes's own GPT-Live voice uses.

The app sends its WebRTC offer to the brain and gets only the answer. On Nous, Hermes opens the session itself
(`create_live_session`), with the voice, the model and the persona of its own settings: Talaria's rules follow it, as the
first messages of the session. It is billed by the second until closed, and only the process that opened it can close it. On
an OpenAI key, the profile's own (`live.key`), the session is Talaria's from the start. Hermes's voice settings are read, never changed.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import textwrap
import urllib.error
import urllib.request
from typing import Any, Callable, Optional

from .i18n import tr

from . import live

DEFAULT_LIVE_MODEL = "gpt-live-1.2"   # supports live video (OpenAI's Live guide)
FALLBACK_LIVE_MODEL = "gpt-live-1.1"  # Hermes's own default
DEFAULT_VOICE = "cedar"
OPENAI_URL = "https://api.openai.com/v1"
OWN_KEY = "TALARIA_OPENAI_API_KEY"   # the field of the plugin's settings (plugin.yaml)
ACCOUNT_URL = "https://portal.nousresearch.com/api/oauth/account"
APPEND_CHARS = 1400   # GPT-Live takes 500 tokens at most in one message of instructions; Hermes Desktop keeps the same limit
REQUEST_TIMEOUT_S = 30.0
_SDP_LIMIT = 256 * 1024
_SECRET_RE = re.compile(r"(sk-[A-Za-z0-9_\-]{12,}|eyJ[A-Za-z0-9_\-.]{20,}|Bearer\s+\S+)")

VOICE_INSTRUCTIONS = """You are the voice of Talaria, a co-pilot that operates the user's Mac in real time, like a \
fast colleague sitting next to them. A backend does the work on the Mac: it sees the screen and clicks, types and \
scrolls.

Delegate at once every request about the screen, an app, a website, a file, their calendar or the Mac. Do not describe the screen \
yourself and never claim you did something the backend has not reported. When the backend's result arrives, say \
it as given, briefly.

Speak little, in the language the user speaks, and with « tu » to someone who says « tu »: a couple of words when you start (« Je m'en occupe »), \
a few words when something needs the user, one short sentence when the backend reports it is done. No filler while \
the backend works. If the user corrects you or says stop (« stop », « arrête »), pass it to the backend \
immediately. The backend often starts on the user's words before you delegate and may already be done: delegate \
anyway, and just say its result.

For the sound or the music: hand it over and say nothing at all, unless the backend gives you a sentence."""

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
    for paragraph in VOICE_INSTRUCTIONS.split("\n\n"):
        if len(rules[-1]) + len(paragraph) + 2 > APPEND_CHARS:
            rules.append(paragraph)
        else:
            rules[-1] += "\n\n" + paragraph
    return [OVER_HERMES, *theirs, *rules]


def _schema(node: Any) -> Any:
    """Gemini's OpenAPI-style declaration (types in capitals) → JSON Schema for Responses tools."""
    if isinstance(node, dict):
        out = {}
        for key, value in node.items():
            out[key] = value.lower() if key == "type" and isinstance(value, str) else _schema(value)
        return out
    if isinstance(node, list):
        return [_schema(item) for item in node]
    return node


def function_tools() -> list[dict[str, Any]]:
    """Talaria's tools (the same twelve the Gemini engine has) as Responses function tools."""
    tools = []
    for decl in live.function_declarations():
        params = _schema(decl.get("parameters") or {"type": "OBJECT", "properties": {}, "required": []})
        tools.append({"type": "function", "name": decl["name"], "description": decl["description"],
                      "parameters": params, "strict": False})
    return tools


def build_session(*, model: str = DEFAULT_LIVE_MODEL, voice: str = DEFAULT_VOICE, extra: str = "") -> dict[str, Any]:
    """The `session` for `POST /live/sessions`: the voice only; the work is delegated to the client."""
    session: dict[str, Any] = {
        "model": model or DEFAULT_LIVE_MODEL,
        "instructions": live.manner(extra) + VOICE_INSTRUCTIONS,
        "delegation": {"type": "client"},
    }
    if voice:
        session["audio"] = {"output": {"voice": voice}}
    return session


def _lang() -> str:
    """The user's language (TALARIA_LANG: the Talaria page's, else the computer's); English when not one of four."""
    code = (os.environ.get("TALARIA_LANG") or "en")[:2].lower()
    return code if code in ("fr", "en", "es", "de") else "en"


def _when(reset_ms: int, now: Optional[_dt.datetime] = None, lang: str = "fr") -> str:
    """"demain à 10 h 50", "tomorrow at 10:50", "le 26/12 à 10 h 50", in the computer's time zone."""
    at = _dt.datetime.fromtimestamp(reset_ms / 1000).astimezone()
    today = (now or _dt.datetime.now().astimezone()).date()
    if lang == "fr":
        hour = f"{at.hour} h {at.minute:02d}" if at.minute else f"{at.hour} h"
    else:
        hour = f"{at.hour}:{at.minute:02d}"
    words = {"fr": ("aujourd'hui à {h}", "demain à {h}", "le {d} à {h}", "%d/%m"),
             "en": ("today at {h}", "tomorrow at {h}", "on {d} at {h}", "%d/%m"),
             "es": ("hoy a las {h}", "mañana a las {h}", "el {d} a las {h}", "%d/%m"),
             "de": ("heute um {h}", "morgen um {h}", "am {d} um {h}", "%d.%m.")}[lang]
    if at.date() == today:
        return words[0].format(h=hour)
    if at.date() == today + _dt.timedelta(days=1):
        return words[1].format(h=hour)
    return words[2].format(d=at.strftime(words[3]), h=hour)


# The quota line in the pill, in the user's language: the quota by its period ("" when unknown), then the lines.
_QUOTA = {
    "fr": ({"day": "Quota Hermes du jour", "week": "Quota Hermes de la semaine", "month": "Quota Hermes du mois",
            "": "Quota Hermes"}, "{quota} épuisé : reprise {when}.",
           "Quota Hermes épuisé : attends la remise à zéro ou active « Keep going on credits »."),
    "en": ({"day": "Hermes daily quota", "week": "Hermes weekly quota", "month": "Hermes monthly quota",
            "": "Hermes quota"}, "{quota} used up: back {when}.",
           "Hermes quota used up: wait for the reset or turn on “Keep going on credits”."),
    "es": ({"day": "Cuota diaria de Hermes", "week": "Cuota semanal de Hermes", "month": "Cuota mensual de Hermes",
            "": "Cuota de Hermes"}, "{quota} agotada: vuelve {when}.",
           "Cuota de Hermes agotada: espera a que se reinicie o activa «Keep going on credits»."),
    "de": ({"day": "Hermes-Tageskontingent", "week": "Hermes-Wochenkontingent", "month": "Hermes-Monatskontingent",
            "": "Hermes-Kontingent"}, "{quota} aufgebraucht: wieder verfügbar {when}.",
           "Hermes-Kontingent aufgebraucht: warte auf das Zurücksetzen oder schalte „Keep going on credits“ ein."),
}


# What else to do, by what ran out: the brain can run on any other model of the user's Hermes (a ChatGPT
# subscription, an API key), the voice on Gemini Live (a Gemini key). Users asked why their own keys were not used.
_INSTEAD = {
    "fr": {"brain": "Ou choisis un autre modèle sur la page Talaria.", "voice": "Ou prends Gemini Live sur la page Talaria."},
    "en": {"brain": "Or pick another model on the Talaria page.", "voice": "Or pick Gemini Live on the Talaria page."},
    "es": {"brain": "O elige otro modelo en la página de Talaria.", "voice": "O elige Gemini Live en la página de Talaria."},
    "de": {"brain": "Oder wähle auf der Talaria-Seite ein anderes Modell.",
           "voice": "Oder wähle auf der Talaria-Seite Gemini Live."},
}


def quota_message(usage_window: Any = None, now: Optional[_dt.datetime] = None, lang: Optional[str] = None,
                  instead: str = "") -> str:
    """One short line for the pill when the Hermes subscription's included usage is used up; `instead` ("brain",
    "voice"): what ran out, to say what else to pick."""
    lang = lang or _lang()
    tail = (" " + _INSTEAD[lang][instead]) if instead in _INSTEAD[lang] else ""
    return _quota_line(usage_window, now, lang) + tail


def _quota_line(usage_window: Any, now: Optional[_dt.datetime], lang: str) -> str:
    quotas, dated, plain = _QUOTA[lang]
    try:
        if usage_window is None:
            from hermes_cli.plugin_provider_requests import credentialed_provider_request  # noqa: PLC0415
            usage_window = credentialed_provider_request("nous", "GET", ACCOUNT_URL, headers={"Accept": "application/json"},
                                                         timeout=10).json()["usage_window"]
        spent = [g for g in usage_window["gauges"] if (g.get("used_bp") or 0) >= 10000 and isinstance(g.get("resets_at_ms"), int)]
        if spent:
            last = max(spent, key=lambda g: g["resets_at_ms"])
            return dated.format(quota=quotas.get(str(last.get("id")), quotas[""]), when=_when(last["resets_at_ms"], now, lang))
    except Exception:
        pass
    return plain


# The same for any other account the user picked (ChatGPT subscription, API key): Hermes knows no reset date for it.
_LIMIT = {
    "fr": "Ton compte {account} est à sa limite : attends ou recharge-le.",
    "en": "Your {account} account has reached its limit: wait or top it up.",
    "es": "Tu cuenta de {account} ha llegado a su límite: espera o recárgala.",
    "de": "Dein {account}-Konto hat sein Limit erreicht: Warte oder lade es auf.",
}


def limit_message(provider: str, instead: str) -> str:
    account = {"openai-codex": "ChatGPT"}.get(provider, provider.removeprefix("custom:"))
    return _LIMIT[_lang()].format(account=account) + " " + _INSTEAD[_lang()][instead]


# Nothing left on the account, whatever the status it comes with: a second try would only be refused again.
# Hermes keeps the full list of these words (agent/error_classifier.py).
_SPENT = ("usage_window", "credits_exhausted", "usage_limit_reached", "insufficient_quota", "insufficient_credits",
          "insufficient credits", "credit balance", "credit_balance_exhausted", "out of extra usage", "key limit exceeded",
          "budget limit exceeded", "spend_limit_exceeded", "usage_limit_exceeded", "spending-limit", "weekly usage limit",
          "session usage limit", "free-models-per-day")


def is_quota_refusal(status: Any, detail: str = "") -> bool:
    text = (detail or "").lower()
    if status == 402 or any(word in text for word in _SPENT):
        return True
    # Gemini says it of a limit per minute too, with the seconds to wait; "PerDay" is in the name of the day's.
    return "exceeded your current quota" in text and ("retry in" not in text or "perday" in text)


def _scrub(text: Any) -> str:
    return _SECRET_RE.sub("[redacted]", str(text))[:600]


def _online() -> bool:
    """Whether anything answers at Hermes's own portal, where the sign-in was just checked."""
    try:
        urllib.request.urlopen("https://portal.nousresearch.com", timeout=4).close()
    except urllib.error.HTTPError:
        return True
    except OSError:
        return False
    return True


def _no_internet(detail: str) -> dict[str, Any]:
    return {"ok": False, "detail": detail,
            "error": tr("Pas de connexion Internet. Vérifie-la, puis réessaie.", "No Internet connection. Check it, then try again.",
                        "Sin conexión a Internet. Compruébala y vuelve a intentarlo.",
                        "Keine Internetverbindung. Prüfe sie und versuch es noch einmal.")}


# ── Opening the session ────────────────────────────────────────────────────

def _no_access(why: str) -> str:
    return tr("Aucun accès GPT-Live dans Hermes", "No GPT-Live access in Hermes", "Sin acceso a GPT-Live en Hermes",
              "Kein GPT-Live-Zugang in Hermes") + ": " + why.rstrip(".") + ". " + tr(
                  "Pour la voix en direct, mets une clé OpenAI ou Gemini dans Hermes : Paramètres → Plugins → Talaria.",
                  "For the live voice, put an OpenAI or Gemini key in Hermes: Settings → Plugins → Talaria.",
                  "Para la voz en directo, pon una clave de OpenAI o de Gemini en Hermes: Configuración → Plugins → Talaria.",
                  "Für die Live-Stimme trag einen OpenAI- oder Gemini-Schlüssel in Hermes ein: Einstellungen → Plugins → Talaria.")


def _changed(exc: BaseException) -> dict[str, Any]:
    """Hermes has not, or no longer, what is called here."""
    from .brain import spoken  # noqa: PLC0415 - brain imports this module
    why = tr("cette version de Hermes n'a pas GPT-Live, mets Hermes à jour", "this version of Hermes has no GPT-Live, update Hermes",
             "esta versión de Hermes no tiene GPT-Live, actualiza Hermes",
             "diese Version von Hermes hat kein GPT-Live, aktualisiere Hermes") if isinstance(exc, ImportError) else spoken("hermes_changed")
    return {"ok": False, "missing": why, "detail": f"{type(exc).__name__} {_scrub(exc)}"}


def _again(detail: str, *, cut: bool = False) -> dict[str, Any]:
    """`cut`: nobody answered at all."""
    return {"ok": False, "cut": cut, "detail": detail,
            "error": tr("GPT-Live n'a pas pu ouvrir la session : réessaie dans un instant.",
                        "GPT-Live could not open the session: try again in a moment.",
                        "GPT-Live no ha podido abrir la sesión: vuelve a intentarlo en un momento.",
                        "GPT-Live konnte die Sitzung nicht öffnen: Versuch es gleich noch einmal.") + " " + _INSTEAD[_lang()]["voice"]}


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


def _on_nous(offer: str, extra: str, rules: bool) -> dict[str, Any]:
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
        return _changed(exc)
    except Exception as exc:
        return _refused_on_nous(exc)
    if not sdp.startswith("v=0"):
        close(release_id)
        return _again("no WebRTC answer")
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
        detail = f"{type(exc).__name__} {_scrub(exc)}"
        if type(exc).__name__ == "MissingLiveCredential":
            return _signed_out(detail)
        # Hermes's own reason, for an account signed in that cannot have it.
        return {"ok": False, "cut": True, "detail": detail, "missing": str(exc) if type(exc) is RuntimeError and str(exc) else
                tr("aucun identifiant", "no credentials", "ninguna credencial", "keine Zugangsdaten")}
    said = str(getattr(cause, "detail", "") or cause)
    detail = f"Nous : {cause.status} {_scrub(said)}"
    if is_quota_refusal(cause.status, said):
        return {"ok": False, "final": True, "quota": True, "error": quota_message(instead="voice"), "detail": detail}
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
                            "Dein Nous-Konto gibt keinen Zugang zu GPT-Live: Verbinde es in Hermes neu.") + " " + _INSTEAD[_lang()]["voice"]}
    return _again(detail, cut=not cause.status)


def _key(setting: Callable[[str, Any], Any]) -> str:
    """The OpenAI key. The one Hermes has for everything is never billed for the voice unless the person chose their key."""
    return live.key(OWN_KEY, "VOICE_TOOLS_OPENAI_KEY", *(["OPENAI_API_KEY"] if setting("rtc_auth", "") else []))[0]


def _openai_key(setting: Callable[[str, Any], Any]) -> tuple[str, str, dict[str, Any]]:
    """The key and its address, else why there is none."""
    from hermes_cli.config import load_config  # noqa: PLC0415
    section = ((load_config() or {}).get("voice") or {}).get("gpt_live") or {}
    key = _key(setting)
    written = str(section.get("api_key") or "").strip()
    if written and written != key:   # made for the address beside it, or for another account: no other key takes its place
        return "", "", {"ok": False, "final": True, "detail": "voice.gpt_live.api_key",
                        "error": tr("Ta clé pour la voix est écrite dans config.yaml, où Talaria ne la prend pas : enregistre-la avec « hermes config set VOICE_TOOLS_OPENAI_KEY », suivi de la clé.",
                                    "Your key for the voice is written in config.yaml, where Talaria does not take it: save it with “hermes config set VOICE_TOOLS_OPENAI_KEY”, followed by the key.",
                                    "Tu clave para la voz está escrita en config.yaml, donde Talaria no la toma: guárdala con «hermes config set VOICE_TOOLS_OPENAI_KEY», seguido de la clave.",
                                    "Dein Schlüssel für die Stimme steht in config.yaml, wo Talaria ihn nicht nimmt: Speichere ihn mit „hermes config set VOICE_TOOLS_OPENAI_KEY“, gefolgt vom Schlüssel.")}
    if not key:
        return "", "", {"ok": False, "cut": True, "detail": "", "missing":   # one kept with « hermes auth add » is not seen by get_secret
                        tr("pas de clé OpenAI pour la voix", "no OpenAI key for the voice", "ninguna clave de OpenAI para la voz",
                           "kein OpenAI-Schlüssel für die Stimme")}
    return key, str(section.get("base_url") or OPENAI_URL).strip().rstrip("/"), {}


def _on_key(offer: str, extra: str, setting: Callable[[str, Any], Any]) -> dict[str, Any]:
    """Talaria opens the session on the user's own key, with its own rules, voice and model."""
    try:
        from hermes_cli.urllib_security import open_credentialed_url  # noqa: PLC0415
        key, address, refusal = _openai_key(setting)
    except (ImportError, TypeError, AttributeError) as exc:
        return _changed(exc)
    if refusal:
        return refusal
    wanted = str(setting("rtc_voice", DEFAULT_VOICE) or DEFAULT_VOICE)
    model = str(setting("rtc_model", DEFAULT_LIVE_MODEL) or DEFAULT_LIVE_MODEL)
    left = [model] + ([FALLBACK_LIVE_MODEL] if model == DEFAULT_LIVE_MODEL else [])
    voice, tried = wanted, []
    while True:
        body = {"session": build_session(model=left[0], voice=voice, extra=extra), "transport": {"type": "webrtc", "sdp": offer}}
        request = urllib.request.Request(f"{address}/live/sessions", data=json.dumps(body).encode("utf-8"), method="POST",
                                         headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        try:
            with open_credentialed_url(request, timeout=REQUEST_TIMEOUT_S) as response:
                answer = json.loads(response.read(_SDP_LIMIT + 65536).decode("utf-8"))
            sdp, session_id = str(answer["transport"]["sdp"]), str((answer.get("session") or {}).get("id") or "")
        except urllib.error.HTTPError as exc:
            try:
                said = exc.read(8192).decode("utf-8", "replace")
            except OSError:
                said = ""
            tried.append(f"OpenAI {left[0]} : {exc.code} {_scrub(said)}")
            if is_quota_refusal(exc.code, said):   # the user's own key, not the quota the model may run on
                return {"ok": False, "final": True, "error": limit_message("OpenAI", "voice"), "detail": " | ".join(tried)}
            # A voice this account does not have: once with Cedar; an unknown model: the one before.
            named = said.lower()
            if exc.code in (400, 404, 422) and voice != DEFAULT_VOICE and ("voice" in named or "model" not in named or len(left) == 1):
                voice = DEFAULT_VOICE
                continue
            if exc.code in (400, 404) and "model" in named and len(left) > 1:
                left.pop(0)
                continue
            if exc.code not in (401, 403, 404):
                return _again(" | ".join(tried))
            return {"ok": False, "refused": True, "detail": " | ".join(tried),
                    "error": tr("Ta clé OpenAI ne donne pas accès à GPT-Live : vérifie-la dans Hermes.",
                                "Your OpenAI key gives no access to GPT-Live: check it in Hermes.",
                                "Tu clave de OpenAI no da acceso a GPT-Live: compruébala en Hermes.",
                                "Dein OpenAI-Schlüssel gibt keinen Zugang zu GPT-Live: Prüfe ihn in Hermes.") + " " + _INSTEAD[_lang()]["voice"]}
        except Exception as exc:
            return _again(" | ".join([*tried, f"OpenAI : {_scrub(exc)}"]), cut=isinstance(exc, OSError))   # no name, no route, a timeout
        if not sdp.startswith("v=0"):
            return _again("OpenAI : no WebRTC answer")
        done = {"ok": True, "engine": "gpt-live", "sdp": sdp, "session_id": session_id, "model": left[0], "via": "OpenAI API key", "protocol": "live"}
        if voice != wanted:
            done["note"] = tr("Cette voix n'est pas disponible, j'ai pris Cedar.", "That voice is not available, I took Cedar.",
                              "Esa voz no está disponible, he puesto Cedar.", "Diese Stimme ist nicht verfügbar, ich habe Cedar genommen.")
        return done


def auth(setting: Callable[[str, Any], Any]) -> str:
    """Not chosen: the key given to Talaria, else the Nous account."""
    value = str(setting("rtc_auth", "") or "").strip().lower()
    return value if value in ("nous", "api_key", "auto") else "api_key" if live.key(OWN_KEY)[0] else "nous"


def _signed_in() -> bool:
    try:
        from hermes_cli.config import load_config  # noqa: PLC0415
        from speech.voice.live import gpt_live_status  # noqa: PLC0415
        return bool(gpt_live_status((load_config() or {}).get("voice") or {})["credentials"]["nous"])
    except Exception:
        return False


def own_voice(setting: Callable[[str, Any], Any]) -> bool:
    """Whether the voice heard is Talaria's to choose: on Nous it is the one of Hermes's settings."""
    return (account := auth(setting)) == "api_key" or account == "auto" and not _signed_in()


def can_open(setting: Callable[[str, Any], Any]) -> bool:
    """Whether an account is there for it."""
    account = auth(setting)
    return account != "nous" and bool(_key(setting)) or account != "api_key" and _signed_in()


def exchange(offer_sdp: str, setting: Callable[[str, Any], Any], *, rules: bool = True, online: Optional[Callable[[], bool]] = None) -> dict[str, Any]:
    """The app's WebRTC offer in, the Live session's answer out (never a credential). `rules`: this app sends Talaria's to the voice,
    and says when the voice is over."""
    # SDP lines end with CRLF, the last one included: the parser reads a stripped offer as truncated.
    offer = (offer_sdp or "").lstrip()
    if not offer.startswith("v=0") or len(offer) > _SDP_LIMIT:
        return {"ok": False, "error": tr("Offre WebRTC invalide.", "Invalid WebRTC offer.", "Oferta WebRTC no válida.",
                                         "Ungültiges WebRTC-Angebot.")}
    offer = offer.replace("\r\n", "\n").rstrip("\n").replace("\n", "\r\n") + "\r\n"
    extra = str(setting("live_instructions", "") or "")
    account = auth(setting)
    failed: list[dict[str, Any]] = []
    for kind in ("nous", "api_key") if account == "auto" else (account,):
        done = _on_nous(offer, extra, rules) if kind == "nous" else _on_key(offer, extra, setting)
        if done["ok"] or done.pop("final", False):
            return done
        failed.append(done)
    detail = " | ".join(f["detail"] for f in failed if f["detail"])
    if all(f.get("cut") for f in failed) and not (online or _online)():
        return _no_internet(detail)
    there = [f for f in failed if "missing" not in f]   # an account signed in, turned away for good first: waiting changes nothing
    if there:
        return {"ok": False, "detail": detail, "error": next((f for f in there if f.get("refused")), there[0])["error"]}
    why = " ; ".join(dict.fromkeys(f["missing"] for f in failed))
    return {"ok": False, "detail": detail or why, "error": _no_access(why)}


def close(release_id: str) -> dict[str, Any]:
    """Ends a session opened on Nous credits (billed by the second until then), from the process that opened it: Hermes tries once."""
    try:
        from speech.voice.live_engines import release_live_session  # noqa: PLC0415
        done = release_live_session("gpt-live", release_id)
    except Exception as exc:
        return {"ok": False, "error": _scrub(exc)}
    return {"ok": True, "outcome": str(done.get("outcome")), "usage": done.get("usage")}
