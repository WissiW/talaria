"""Talaria Live's voice: GPT-Live (OpenAI), paid by the user's Hermes subscription (Nous credits).

GPT-Live owns the voice (mic in, speech out) over WebRTC in client delegation: it decides when the user
asked for something and hands it over; Talaria's brain (`brain.py`, a vision model on the user's Hermes
access) looks at the screen and drives the Mac, and its answer goes back to GPT-Live to be said aloud.
The Nous gateway accepts only this shape (it refuses `session.delegation.responses`), the same one
Hermes's own GPT-Live voice uses.

Hermes's part, as for Gemini: the credential never leaves Hermes. The app sends its WebRTC offer to
`hermes talaria rtc`; this module opens the session on the account Hermes already has (the Nous tool
gateway's `openai-live` route, the same one Hermes's own GPT-Live voice uses, or an OpenAI API key) and
returns only the answer. `hermes talaria rtc-close` ends a session opened on Nous credits, which are
billed per second until closed. Hermes's own voice settings are read, never changed.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Callable, Optional

from .i18n import tr

from . import live

DEFAULT_LIVE_MODEL = "gpt-live-1.2"   # supports live video (OpenAI's Live guide)
FALLBACK_LIVE_MODEL = "gpt-live-1.1"  # Hermes's own default
DEFAULT_VOICE = "cedar"
AUTH_CHOICES = {"nous": ("nous",), "api_key": ("api_key",), "auto": ("nous", "api_key")}
REQUEST_TIMEOUT_S = 30.0
_SDP_LIMIT = 256 * 1024
_ID_RE = re.compile(r"^[A-Za-z0-9_\-.:]{4,200}$")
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


# ── Credentials: Hermes's own readers, never stored or printed ─────────────────

def _hermes_credentials(order: tuple[str, ...]) -> tuple[list[Any], str, str]:
    """LiveCredentials in the order asked, from Hermes's GPT-Live module; why none, if none; and, for the trace, the
    errors met on the way."""
    try:
        from speech.voice import live as hermes_live  # noqa: PLC0415 - Hermes's own credential owner
    except Exception:  # pragma: no cover - outside Hermes
        return [], tr("cette version de Hermes n'a pas GPT-Live, mets Hermes à jour",
                      "this version of Hermes has no GPT-Live, update Hermes",
                      "esta versión de Hermes no tiene GPT-Live, actualiza Hermes",
                      "diese Version von Hermes hat kein GPT-Live, aktualisiere Hermes"), ""
    found: list[Any] = []
    reasons: list[str] = []
    errors: list[str] = []
    for kind in order:
        try:
            if kind == "nous":
                login = hermes_live._nous_login(False)
                if login.credential is not None:
                    found.append(login.credential)
                else:
                    reasons.append(login.refusal or tr("pas de compte Nous payant connecté (hermes auth add nous)",
                                                       "no paid Nous account signed in (hermes auth add nous)",
                                                       "ninguna cuenta Nous de pago conectada (hermes auth add nous)",
                                                       "kein bezahltes Nous-Konto angemeldet (hermes auth add nous)"))
            elif kind == "api_key":
                cred = hermes_live._api_key(hermes_live._live_section())
                if cred is not None:
                    found.append(cred)
                else:
                    reasons.append(tr("pas de clé OpenAI", "no OpenAI key", "ninguna clave de OpenAI", "kein OpenAI-Schlüssel"))
        except Exception as exc:
            errors.append(f"{kind} : {exc.__class__.__name__} {_scrub(exc)}")
            if isinstance(exc, (TypeError, AttributeError)):  # Hermes's functions are no longer what is called here
                from .brain import spoken  # noqa: PLC0415 - brain imports this module
                reasons.append(spoken("hermes_changed"))
    return found, " ; ".join(reasons), " | ".join(errors)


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
            from agent import account_usage_nous  # noqa: PLC0415 - Hermes's own /usage reader
            info = account_usage_nous._fetch_portal_account(10)
            info = info[0] if isinstance(info, tuple) else info
            usage_window = getattr(info, "usage_window", None)
        spent = [g for g in (getattr(usage_window, "gauges", None) or ())
                 if (getattr(g, "used_bp", 0) or 0) >= 10000 and isinstance(getattr(g, "resets_at_ms", None), int)]
        if spent:
            last = max(spent, key=lambda g: g.resets_at_ms)
            quota = quotas.get(str(getattr(last, "id", "")), quotas[""])
            return dated.format(quota=quota, when=_when(last.resets_at_ms, now, lang))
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


def _post_session(cred: Any, body: dict[str, Any], timeout: float) -> dict[str, Any]:
    try:
        from hermes_cli.urllib_security import open_credentialed_url as opener  # noqa: PLC0415
    except Exception:  # pragma: no cover - outside Hermes
        opener = urllib.request.urlopen
    req = urllib.request.Request(f"{cred.base_url}/live/sessions", data=json.dumps(body).encode("utf-8"),
                                 method="POST", headers={"Authorization": f"Bearer {cred.bearer}",
                                                         "Content-Type": "application/json"})
    with opener(req, timeout=timeout) as resp:
        return json.loads(resp.read(_SDP_LIMIT + 65536).decode("utf-8"))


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


def exchange(offer_sdp: str, setting: Callable[[str, Any], Any], *,
             post: Optional[Callable[[Any, dict[str, Any], float], dict[str, Any]]] = None,
             credentials: Optional[Callable[[tuple[str, ...]], tuple[list[Any], str, str]]] = None,
             online: Optional[Callable[[], bool]] = None) -> dict[str, Any]:
    """The app's WebRTC offer in, the Live session's answer out (never a credential)."""
    # SDP lines end with CRLF, the last one included: the parser reads a stripped offer as truncated.
    offer = (offer_sdp or "").lstrip()
    if not offer.startswith("v=0") or len(offer) > _SDP_LIMIT:
        return {"ok": False, "error": tr("Offre WebRTC invalide.", "Invalid WebRTC offer.", "Oferta WebRTC no válida.",
                                         "Ungültiges WebRTC-Angebot.")}
    offer = offer.replace("\r\n", "\n").rstrip("\n").replace("\n", "\r\n") + "\r\n"
    auth = str(setting("rtc_auth", "nous") or "nous").strip().lower()
    order = AUTH_CHOICES.get(auth, AUTH_CHOICES["nous"])
    online = online or _online
    creds, why, met = (credentials or _hermes_credentials)(order)
    if not creds:
        if not online():  # the sign-in could not be checked: nothing is wrong with the account
            return _no_internet(met or why)
        return {"ok": False, "detail": met or why, "error": tr("Aucun accès GPT-Live dans Hermes", "No GPT-Live access in Hermes",
                                         "Sin acceso a GPT-Live en Hermes", "Kein GPT-Live-Zugang in Hermes")
                + ": " + (why or tr("aucun identifiant", "no credentials", "ninguna credencial", "keine Zugangsdaten")).rstrip(".") + "."}
    post = post or _post_session
    model = str(setting("rtc_model", DEFAULT_LIVE_MODEL) or DEFAULT_LIVE_MODEL)
    models = [model] + ([FALLBACK_LIVE_MODEL] if model == DEFAULT_LIVE_MODEL else [])
    wanted = str(setting("rtc_voice", DEFAULT_VOICE) or DEFAULT_VOICE)
    extra = str(setting("live_instructions", "") or "")
    errors: list[str] = []   # for the trace
    answered = False         # someone was reached: the connection works
    refused = ""             # the first account turned away for good: waiting changes nothing
    for cred in creds:
        voice, left = wanted, list(models)
        while left:
            live_model = left[0]
            session = build_session(model=live_model, voice=voice, extra=extra)
            try:
                answer = post(cred, {"session": session, "transport": {"type": "webrtc", "sdp": offer}},
                              REQUEST_TIMEOUT_S)
            except urllib.error.HTTPError as exc:
                answered = True
                try:
                    detail = exc.read(8192).decode("utf-8", "replace")
                except OSError:
                    detail = ""
                if is_quota_refusal(exc.code, detail):
                    if cred.kind != "nous":  # the user's own OpenAI key, not the quota the model may run on
                        return {"ok": False, "error": limit_message("OpenAI", "voice"), "detail": _scrub(detail)}
                    return {"ok": False, "quota": True, "error": quota_message(instead="voice")}
                errors.append(f"{cred.source} {live_model} : {exc.code} {_scrub(detail)}")
                # An unknown model: try the fallback; a voice this account does not have: once with Cedar; else, next credential.
                named = detail.lower()
                if exc.code in (400, 404, 422) and voice != DEFAULT_VOICE and ("voice" in named or "model" not in named or len(left) == 1):
                    voice = DEFAULT_VOICE
                    continue
                if exc.code in (400, 404) and "model" in named and len(left) > 1:
                    left.pop(0)
                    continue
                if exc.code in (401, 403, 404):
                    refused = refused or ("Nous" if cred.kind == "nous" else "OpenAI")
                break
            except Exception as exc:
                answered = answered or not isinstance(exc, OSError)  # OSError: no name, no route, a timeout
                errors.append(f"{cred.source} : {_scrub(exc)}")
                break
            answered = True
            sdp = str(((answer or {}).get("transport") or {}).get("sdp") or "")
            session_id = str(((answer or {}).get("session") or {}).get("id") or "")
            if not sdp.startswith("v=0"):
                errors.append(f"{cred.source} : no WebRTC answer")
                break
            result = {"ok": True, "engine": "gpt-live", "sdp": sdp, "session_id": session_id, "model": live_model,
                      "via": cred.source, "protocol": "live"}
            if getattr(cred, "kind", "") == "nous" and session_id:
                result["release_id"] = session_id
            if voice != wanted:
                result["note"] = tr("Cette voix n'est pas disponible, j'ai pris Cedar.", "That voice is not available, I took Cedar.",
                                    "Esa voz no está disponible, he puesto Cedar.", "Diese Stimme ist nicht verfügbar, ich habe Cedar genommen.")
            return result
    if not answered and not online():
        return _no_internet(" | ".join(errors))
    if refused == "OpenAI":
        said = tr("Ta clé OpenAI ne donne pas accès à GPT-Live : vérifie-la dans Hermes.",
                  "Your OpenAI key gives no access to GPT-Live: check it in Hermes.",
                  "Tu clave de OpenAI no da acceso a GPT-Live: compruébala en Hermes.",
                  "Dein OpenAI-Schlüssel gibt keinen Zugang zu GPT-Live: Prüfe ihn in Hermes.")
    elif refused:
        said = tr("Ton compte Nous ne donne pas accès à GPT-Live : reconnecte-le dans Hermes.",
                  "Your Nous account gives no access to GPT-Live: reconnect it in Hermes.",
                  "Tu cuenta de Nous no da acceso a GPT-Live: vuelve a conectarla en Hermes.",
                  "Dein Nous-Konto gibt keinen Zugang zu GPT-Live: Verbinde es in Hermes neu.")
    else:
        said = tr("GPT-Live n'a pas pu ouvrir la session : réessaie dans un instant.",
                  "GPT-Live could not open the session: try again in a moment.",
                  "GPT-Live no ha podido abrir la sesión: vuelve a intentarlo en un momento.",
                  "GPT-Live konnte die Sitzung nicht öffnen: Versuch es gleich noch einmal.")
    return {"ok": False, "detail": " | ".join(errors), "error": said + " " + _INSTEAD[_lang()]["voice"]}


def close(release_id: str) -> dict[str, Any]:
    """End a session opened on Nous credits (billed per second until then)."""
    release_id = (release_id or "").strip()
    if not _ID_RE.match(release_id):
        return {"ok": False, "error": tr("Identifiant de session invalide.", "Invalid session id.",
                                         "Identificador de sesión no válido.", "Ungültige Sitzungskennung.")}
    creds, why, met = _hermes_credentials(("nous",))
    if not creds:
        return {"ok": False, "error": why or met or "pas de compte Nous"}
    try:
        from speech.voice import live as hermes_live  # noqa: PLC0415
        outcome = hermes_live._close_on_gateway(creds[0], release_id)
    except Exception as exc:
        return {"ok": False, "error": _scrub(exc)}
    return {"ok": True, "outcome": str(outcome.get("outcome")), "usage": outcome.get("usage")}
