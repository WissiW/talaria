"""/talaria slash command and the `hermes talaria setup` CLI command.

Talaria never rewrites Hermes's own settings (models, voice, wake word, cursor): setup only turns on
the two toolsets it drives, and lists the rest as suggestions you apply yourself if you want them."""

from __future__ import annotations

import json
import os
import time
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Optional

from . import brain, link, live, live_rtc, local_voice, mac_app, safety
from .companion_setup import hermes_command, mac_app_runs, own_environment
from .i18n import tr
from .safety import Policy
from .tracker import SessionState

def help_text() -> str:
    return tr(
        "/talaria            état du mode live\n"
        "/talaria on | off   active ou coupe le mode live pour cette conversation\n"
        "/talaria guide on | off   mode guidé : une action à la fois, avec une pause, pour suivre\n"
        "/talaria setup      ce qu'il faut activer dans Hermes\n"
        "Pour arrêter : le bouton Stop de Hermes, /stop, ou « stop » à voix haute.",
        "/talaria            live mode status\n"
        "/talaria on | off   turn live mode on or off for this conversation\n"
        "/talaria guide on | off   guided mode: one action at a time, with a pause, to follow along\n"
        "/talaria setup      what to turn on in Hermes\n"
        "To stop: Hermes's Stop button, /stop, or say « stop ».")

REQUIRED = [["tools", "enable", "computer_use", "browser"]]

def suggestions() -> str:
    return tr(
        "Suggestions, à appliquer seulement si tu le veux (Talaria ne touche à aucun de ces réglages) :\n"
        "  • Un modèle rapide pour la conversation où tu pilotes : /model dans cette conversation (ex. DeepSeek)\n"
        "  • Ta clé DeepSeek : hermes config set DEEPSEEK_API_KEY <ta clé>\n"
        "  • Voir le curseur de l'agent : hermes config set computer_use.no_overlay false\n"
        "  • Lancer à la voix : « Hey Hermes » (réglage wake_word de Hermes)\n"
        "  • Autorisations macOS : hermes computer-use doctor, puis Accessibilité et Enregistrement de l'écran\n"
        "  • Tes applis web avec tes connexions : /browser connect dans la conversation",
        "Suggestions, to apply only if you want them (Talaria changes none of these settings):\n"
        "  • A fast model for the conversation you drive from: /model in that conversation (e.g. DeepSeek)\n"
        "  • Your DeepSeek key: hermes config set DEEPSEEK_API_KEY <your key>\n"
        "  • See the agent's cursor: hermes config set computer_use.no_overlay false\n"
        "  • Start by voice: « Hey Hermes » (Hermes's wake_word setting)\n"
        "  • macOS permissions: hermes computer-use doctor, then Accessibility and Screen Recording\n"
        "  • Your web apps with your sign-ins: /browser connect in the conversation")


def handle_slash(raw_args: str, state: SessionState, *, always_on: bool, blocked_apps: int,
                 blocked_domains: int, guard_scope: str = "talaria") -> str:
    words = raw_args.strip().lower().split()
    if not words or words[0] in {"status", "etat", "état"}:
        live = state.live if state.live is not None else always_on
        on_off = (lambda on: tr("activé", "on") if on else tr("coupé", "off"))
        source = tr("réglage always_on", "always_on setting") if state.live is None else tr("cette conversation", "this conversation")
        scope = tr("partout", "everywhere") if guard_scope == "everywhere" else tr("le travail de Talaria seulement", "Talaria's own work only")
        device = tr("ton Mac", "your Mac") if state.screen.device == "user" else state.screen.device
        lines = [
            tr("Mode live", "Live mode") + f" : {on_off(live)} ({source})",
            tr("Mode guidé", "Guided mode") + f" : {on_off(state.guided)}",
            tr("Dernière appli vue", "Last app seen") + f" : {state.screen.app or '—'}"
            + (f" ({tr('sur', 'on')} {device})" if state.screen.device else ""),
            tr(f"Garde-fous : {blocked_apps} applis et {blocked_domains} sites bloqués, pour {scope}",
               f"Rails: {blocked_apps} apps and {blocked_domains} sites blocked, for {scope}"),
        ]
        return "\n".join(lines)
    command = words[0]
    if command in {"on", "start"}:
        state.live = True
        return tr("Mode live activé pour cette conversation.", "Live mode on for this conversation.")
    if command == "off":
        state.live = False
        return tr("Mode live coupé.", "Live mode off.")
    if command in {"guide", "guided", "guidé"}:
        value = words[1] if len(words) > 1 else "on"
        state.guided = value not in {"off", "non", "0"}
        return tr(f"Mode guidé {'activé' if state.guided else 'coupé'}.", f"Guided mode {'on' if state.guided else 'off'}.")
    if command in {"setup", "installer", "config"}:
        return (tr("À lancer une fois dans un terminal :", "Run once in a terminal:") + "\n"
                + "\n".join("  hermes " + " ".join(c) for c in REQUIRED) + "\n\n" + suggestions())
    if command in {"stop", "arret", "arrêt"}:
        return tr("Pour arrêter, utilise le Stop de Hermes : le bouton Stop, /stop, ou « stop » à voix haute.",
                  "To stop, use Hermes's Stop: the Stop button, /stop, or say « stop ».")
    if command in {"help", "aide", "?"}:
        return help_text()
    return tr("Commande inconnue.", "Unknown command.") + "\n" + help_text()


# ── hermes talaria … ───────────────────────────────────────────────────────
APP_DIR = Path(__file__).resolve().parent / "app"


def setup_cli(subparser: Any) -> None:
    sub = subparser.add_subparsers(dest="talaria_command")
    setup = sub.add_parser("setup", help="Active les outils dont Talaria a besoin (computer_use, browser)")
    setup.add_argument("--apply", action="store_true", help="Appliquer (sinon, affiche seulement la commande)")
    token = sub.add_parser("token", help="One-time Gemini Live token for the Talaria Live app (JSON)")
    token.add_argument("--resume", default="", help="Resume a Gemini Live session (resumption handle)")
    token.add_argument("--hands", default="app", choices=["app", "brain"],
                       help="brain: the voice hands each task to Talaria's brain (Windows and Linux)")
    pick = sub.add_parser("choose", help="Keep Talaria's voice or model (asked by its page in Hermes, JSON)")
    pick.add_argument("--voice", default="", help="turns, gpt-live, gemini or local")
    pick.add_argument("--provider", default="", help="Hermes provider of the model that looks at the screen")
    pick.add_argument("--model", default="", help="That model")
    pick.add_argument("--effort", default="", help="Reasoning effort, in Hermes's words: minimal, low, medium, high, or default")
    pick.add_argument("--journal", default="", choices=["", "on", "one", "off"],
                      help="Écrire les sessions dans Hermes : une discussion par session (on), toutes dans une seule (one)")
    pick.add_argument("--color", default="", help="#rrggbb, or theme for the theme's color")
    pick.add_argument("--stdin", action="store_true", help="Read the choice as JSON on stdin: what a person typed is never an argument")
    think = sub.add_parser("brain", help="Talaria Live's brain for the app (JSON lines on stdin and stdout)")
    think.add_argument("--drive", action="store_true", help="The brain acts on screen itself (Windows, Linux)")
    look = sub.add_parser("screen", help="What Talaria sees on screen on Windows and Linux, and a trial of gestures (JSON)")
    look.add_argument("--do", default="", help='Gestures to do before looking, e.g. \'[{"name":"open_app","args":{"name":"Notes"}}]\'')
    journal = sub.add_parser("journal", help="Écrit une session de l'app dans une discussion Hermes (JSON)")
    journal.add_argument("session", help="Identifiant de la session dans l'app")
    app = sub.add_parser("app", help="Installe l'app Talaria Live (Mac : déjà construite, sinon il la compile ; Windows, Linux : l'app compagnon)")
    app.add_argument("--dest", default="", help="Dossier d'installation (sinon là où est l'app, ou ~/Applications)")
    app.add_argument("--open", action="store_true", help="Open the app after installing it")


def _guard(setting: Callable[[str, Any], Any]) -> dict[str, Any]:
    policy = Policy.from_settings(setting)
    return {"blocked_apps": list(policy.blocked_apps), "bank_apps": list(safety.BANK_APPS), "blocked_domains": list(policy.blocked_domains),
            "confirm_words": list(policy.confirm_words),
            "terminals": safety.TERMINALS, "editors": safety.EDITORS, "code_editors": safety._CODE, "receives": safety.RECEIVES, "erases": safety.ERASES, "risky": list(safety.RISKY),
            "consent": safety.CONSENT,
            # What tells a site that was named, for a voice with no brain behind it.
            "goes": safety._GOES, "little": sorted(safety.little_words()), "owners": sorted(safety._OWNERS), "shared_hosts": sorted(safety._SHARED_HOSTS), "known_as": safety._KNOWN_AS}


ENGINES = ("turns", "gpt-live", "gemini", "local")


def engine(setting: Callable[[str, Any], Any]) -> str:
    """Not chosen: the one Talaria was given a key for. A Gemini key Hermes has for other work counts only when nothing opens GPT-Live.
    With neither, `turns`: « turn by turn », on what hears and speaks in Hermes (`ctx.media`)."""
    value = str(setting("live_engine", "") or "").strip().lower()
    if value in ENGINES:
        return value
    name = live.resolve_api_key()[1]
    if live.key(live_rtc.OWN_KEY)[0] or name != live.OWN_KEY and live_rtc.can_open(setting):
        return "gpt-live"
    return "gemini" if name else "turns"


# Where each service keeps the voice one hears, the one it starts with, and those it has. With `turns`, it is Hermes's.
HEARD = {"gpt-live": ("rtc_voice", live_rtc.DEFAULT_VOICE, live_rtc.VOICES), "gemini": ("live_voice", live.DEFAULT_VOICE, live.VOICES), "local": ("local_tts", "off", local_voice.TTS_ENGINES)}


def voices(service: str) -> list[str]:
    """The service's voices, the starting one first."""
    _, start, names = HEARD[service]
    if service == "local":
        return list(names)
    return sorted(names, key=lambda name: name != start)


# What the person added to the rails, by kind; ours are never among them.
THEIRS = {"site": ("blocked_domains", "extra_blocked_domains"), "app": ("blocked_apps",)}


def _theirs(setting: Callable[[str, Any], Any], key: str) -> list[str]:
    value = setting(key, [])
    return [str(entry).strip() for entry in ([value] if isinstance(value, str) else value or []) if str(entry).strip()]


def _shown(kind: str, entry: str) -> str:
    return safety.bare_domain(entry) if kind == "site" else entry


def protected(setting: Callable[[str, Any], Any]) -> list[dict[str, str]]:
    found = [(kind, _shown(kind, entry)) for kind, keys in THEIRS.items() for key in keys for entry in _theirs(setting, key)]
    return [{"kind": kind, "name": name} for kind, name in dict.fromkeys(found)]


def choices(setting: Callable[[str, Any], Any]) -> dict[str, Any]:
    """What Talaria runs on, for its page in Hermes. ``gemini_key``: the Gemini voice can start. ``heard``: the voice of the
    service in use; ``heard_start``: the one it starts with; no ``voices``: it is chosen in Hermes. ``protected``: the sites and apps the person added."""
    service = engine(setting)
    key, start, _ = HEARD.get(service, ("", "", ()))
    heard = str(setting(key, start) or start) if key else ""
    ours = service == "gemini" or service == "gpt-live" and live_rtc.own_voice(setting)
    return {"heard": heard, "heard_start": start, "voices": voices(service) if ours else [],
            "rules": str(setting("live_instructions", "") or "").strip(), "protected": protected(setting),
            "engine": service, "local_hands_free": local_voice.as_bool(setting("local_hands_free", False), False),
            "model": str(setting("brain_model", brain.DEFAULT_MODEL) or brain.DEFAULT_MODEL),
            "provider": str(setting("brain_provider", brain.DEFAULT_PROVIDER) or brain.DEFAULT_PROVIDER),
            "effort": str(setting("brain_effort", brain.DEFAULT_EFFORT) or brain.DEFAULT_EFFORT),
            "journal": bool(setting("journal", True)),
            "journal_one": bool(setting("journal_one", False)),
            "color": str(setting("color", "") or ""),
            "approvals": approvals_mode(),
            "gemini_key": bool(live.resolve_api_key()[0])}


def approvals_mode() -> str:
    """Hermes's own approval mode (manual, smart, off). Off takes away Talaria's three seconds and its questions about commands.
    Its yes before a send, a payment, a deletion, an access or an agent, and its fixed refusals, hold whatever it is."""
    try:
        from hermes_cli.config import load_config  # noqa: PLC0415 - no public reader for core settings yet (#3)
        mode = str(((load_config() or {}).get("approvals") or {}).get("mode") or "manual")
    except Exception:
        return "manual"
    return mode if mode in ("manual", "smart", "off") else "manual"


def sees(provider: str, model: str) -> Optional[bool]:
    """Whether the model can look at a screenshot, from Hermes's own model catalogue; None when it does not say."""
    try:
        from agent.models_dev import get_model_capabilities  # noqa: PLC0415
        # Nous serves models under their public names, which the OpenRouter catalogue describes.
        for catalogue in [provider] + (["openrouter"] if "/" in model else []):
            found = get_model_capabilities(catalogue, model)
            if found is not None and found.supports_vision is not None:
                return found.supports_vision
        return None
    except Exception:  # the catalogue only advises: without it, every model stays available
        return None


def choose(setting: Callable[[str, Any], Any], save: Optional[Callable[[str, Any], None]], *, voice: str = "",
           provider: str = "", model: str = "", effort: str = "", journal: str = "", color: str = "", heard: str = "",
           rules: Optional[str] = None, protect: str = "", app: str = "", unprotect: str = "") -> dict[str, Any]:
    """`hermes talaria choose`: keeps the voice, or the model that looks at the screen, in Talaria's own settings."""
    if save is None:
        return {"ok": False, "error": tr("Cette version de Hermes ne garde pas les réglages des plugins.", "This Hermes version does not keep plugin settings.")}
    if voice:
        if voice not in ENGINES:
            return {"ok": False, "error": tr("Voix inconnue", "Unknown voice") + f" : {voice}"}
        save("live_engine", voice)
        return {"ok": True, **choices(lambda key, default: voice if key == "live_engine" else setting(key, default))}
    if effort:
        effort = "" if effort == "default" else effort
        if effort not in brain.EFFORTS:
            return {"ok": False, "error": tr("Effort inconnu", "Unknown effort") + f" : {effort}"}
        save("brain_effort", effort)
        return {"ok": True, **choices(lambda key, default: effort if key == "brain_effort" else setting(key, default))}
    if color:
        value = "" if color == "theme" else color.lower()
        if value and not re.fullmatch(r"#[0-9a-f]{6}", value):
            return {"ok": False, "error": tr("Couleur inconnue", "Unknown color") + f" : {color}"}
        save("color", value)
        return {"ok": True, **choices(lambda key, default: value if key == "color" else setting(key, default))}
    if journal:
        on, one = journal != "off", journal == "one"
        save("journal", on)
        if on:
            save("journal_one", one)
        chosen = {"journal": on, **({"journal_one": one} if on else {})}
        return {"ok": True, **choices(lambda key, default: chosen[key] if key in chosen else setting(key, default))}
    if heard:
        service = engine(setting)
        if service == "turns":
            return {"ok": False, "error": tr("Avec « Chacun son tour », la voix se règle dans Hermes.", "With “Turn by turn”, the voice is set in Hermes.",
                                             "Con «Por turnos», la voz se elige en Hermes.", "Mit „Abwechselnd“ stellst du die Stimme in Hermes ein.")}
        key = HEARD[service][0]
        if service == "gpt-live" and not live_rtc.own_voice(setting):
            return {"ok": False, "error": live_rtc.nous_voice.chosen_in_hermes()}
        if heard not in voices(service):
            return {"ok": False, "error": tr("Voix inconnue", "Unknown voice", "Voz desconocida", "Unbekannte Stimme") + f" : {heard}"}
        return _keep(setting, save, {key: heard})
    if rules is not None:
        rules = rules.strip()
        if len(rules) > max(RULES_CHARS, len(str(setting("live_instructions", "") or "").strip())):   # one kept longer can be shortened
            return {"ok": False, "error": tr("500 caractères au plus.", "500 characters at most.", "500 caracteres como máximo.", "Höchstens 500 Zeichen.")}
        return _keep(setting, save, {"live_instructions": rules})
    if protect or app:
        return _protect(setting, save, protect, app)
    if unprotect:
        return _unprotect(setting, save, unprotect)
    if not provider or not model:
        return {"ok": False, "error": tr("Il faut un fournisseur et un modèle.", "A provider and a model are needed.")}
    if sees(provider, model) is False:
        return {"ok": False, "error": tr(f"{model} ne voit pas les images : Talaria ne pourrait pas lire l'écran.", f"{model} does not see images: Talaria could not read the screen.")}
    save("brain_provider", provider)
    save("brain_model", model)
    chosen = {"brain_provider": provider, "brain_model": model}
    return {"ok": True, **choices(lambda key, default: chosen.get(key) or setting(key, default))}


RULES_CHARS = 500


def _keep(setting: Callable[[str, Any], Any], save: Callable[[str, Any], None], chosen: dict[str, Any]) -> dict[str, Any]:
    """What is shown as kept is, once Hermes has: `save` raises when it refuses."""
    for key, value in chosen.items():
        save(key, value)
    return {"ok": True, **choices(lambda key, default: chosen[key] if key in chosen else setting(key, default))}


def _with_rails(setting: Callable[[str, Any], Any], save: Callable[[str, Any], None], chosen: dict[str, Any]) -> dict[str, Any]:
    done = _keep(setting, save, chosen)
    return {**done, "guard": _guard(lambda key, default: chosen[key] if key in chosen else setting(key, default))}   # for the Mac app


def _protect(setting: Callable[[str, Any], Any], save: Callable[[str, Any], None], text: str, app: str) -> dict[str, Any]:
    """Adds one site or app to the person's own. ``app``: the installed app of that very name, found by the Mac app. A name that is
    neither is refused: « Banque du Lac » would be shown here and protect nothing."""
    from .driver import app_called  # noqa: PLC0415 - Windows, Linux
    policy = Policy.from_settings(setting)
    app = app or app_called(text, sys.platform)
    # « bitwarden.app » is the app's file, not a site; an address is only compared with addresses.
    site = "" if app or re.fullmatch(r"(?i)[^./]+\.(?:app|exe)", text.strip()) and policy.app_blocked(text, running=True) else safety.site_of(text)
    if policy.host_blocked(safety.bare_domain(text)) if site else policy.app_blocked(app or text, running=True):
        return {"ok": False, "error": tr("Déjà protégé.", "Already protected.", "Ya está protegido.", "Schon geschützt.")}
    if not app and not site:
        return {"ok": False, "error": tr("Pour un site, colle son adresse, par exemple mabanque.fr.", "For a site, paste its address, for example mybank.com.",
                                         "Para un sitio, pega su dirección, por ejemplo mibanco.es.", "Für eine Website füge die Adresse ein, zum Beispiel meinebank.de.")}
    key = THEIRS["app" if app else "site"][0]
    return _with_rails(setting, save, {key: [*_theirs(setting, key), app or site]})


def _unprotect(setting: Callable[[str, Any], Any], save: Callable[[str, Any], None], line: str) -> dict[str, Any]:
    """« site mabanque.fr » or « app Notes », as the page has it from `protected`: only what the person added can go."""
    kind, _, name = line.partition(" ")
    lists = {key: _theirs(setting, key) for key in THEIRS.get(kind, ())}
    left = {key: [entry for entry in entries if _shown(kind, entry) != name] for key, entries in lists.items()}
    changed = {key: entries for key, entries in left.items() if entries != lists[key]}
    if not changed:
        return {"ok": False, "error": tr("Il n'est plus dans ta liste.", "It is no longer in your list.", "Ya no está en tu lista.", "Es steht nicht mehr in deiner Liste.")}
    return _with_rails(setting, save, changed)


# What the app sends for a choice, the same on the brain's line and on the input of `hermes talaria choose --stdin`.
CHOICE = ("voice", "provider", "model", "effort", "journal", "color", "heard", "protect", "app", "unprotect")


def choice(message: dict[str, Any]) -> dict[str, Any]:
    return {**{key: str(message.get(key) or "") for key in CHOICE}, **({"rules": str(message["rules"] or "")} if "rules" in message else {})}


def token_payload(setting: Callable[[str, Any], Any], *, resume: str = "", hands: str = "app",
                  mint: Optional[Callable[..., dict[str, Any]]] = None) -> dict[str, Any]:
    """What the Mac app asks first. On GPT-Live and « turn by turn »: which engine, and the rails' lists; the
    session itself is opened by the brain. On Gemini: the single-use token too. The rails' lists come from
    the plugin so the app and the plugin share one source of truth. ``error`` with ``ok``: for a Mac app from
    before « turn by turn » alone, which takes it for Gemini, finds no token and shows that."""
    service = engine(setting)
    if service == "local":
        return {"ok": False, "engine": "local",
                "error": tr("La voix locale tourne sur cet ordinateur (Windows et Linux) et ne demande pas de jeton cloud. Choisis GPT-Live ou Gemini Live sur Mac.",
                            "Local voice runs on device (Windows and Linux) and does not mint a cloud token. Choose GPT-Live or Gemini Live on Mac.",
                            "La voz local funciona en el equipo (Windows y Linux) y no pide un token en la nube. Elige GPT-Live o Gemini Live en Mac.",
                            "Die lokale Stimme läuft auf dem Gerät (Windows und Linux) und fordert kein Cloud-Token an. Wähle GPT-Live oder Gemini Live auf dem Mac.")}
    if service != "gemini":
        old_app = tr("Pour cette voix, il faut la nouvelle app Talaria : lance « hermes talaria app » pour la mettre à jour.",
                     "This voice needs the new Talaria app: run “hermes talaria app” to update it.",
                     "Esta voz necesita la nueva app de Talaria: ejecuta «hermes talaria app» para actualizarla.",
                     "Diese Stimme braucht die neue Talaria-App: Führe „hermes talaria app“ aus, um sie zu aktualisieren.")
        return {"ok": True, "engine": service, **({"error": old_app} if service == "turns" else {}), "guard": _guard(setting), "approvals": approvals_mode()}
    mint = mint or live.mint_token
    result = mint(model=str(setting("live_model", live.DEFAULT_MODEL) or live.DEFAULT_MODEL),
                  voice=str(setting("live_voice", live.DEFAULT_VOICE) or live.DEFAULT_VOICE),
                  extra_instructions=str(setting("live_instructions", "") or ""), resume_handle=resume,
                  turn_detection=str(setting("turn_detection", live.DEFAULT_TURN) or live.DEFAULT_TURN),
                  hands="brain" if hands == "brain" else "app")
    if result.get("ok"):
        result["engine"] = "gemini"
        result["guard"] = _guard(setting)
        result["approvals"] = approvals_mode()   # no brain runs with this voice on the Mac to say when they change
    return result


def prepare_first_install(*, out: Callable[[str], None] = print, steps: Any = None) -> bool:
    """A first install, so that one command does it all: Hermes's computer_use and browser tools on, and on Windows and
    Linux computer_use's driver, from Hermes. False when the app cannot be installed yet."""
    if steps is None:
        from . import setup_steps as steps  # noqa: PLC0415
    cli = steps.hermes()
    out(tr("→ Activation des outils computer_use et browser de Hermes", "→ Turning on Hermes's computer_use and browser tools"))
    if not steps.enable_tools(cli):
        out(tr("  ⚠ échec : à refaire avec hermes talaria setup --apply", "  ⚠ failed: run hermes talaria setup --apply"))
    if sys.platform != "darwin":
        out(tr("→ Pilote de computer_use (installé par Hermes)…", "→ computer_use's driver (installed by Hermes)…"))
        if not steps.install_driver(cli):
            out(tr("  ⚠ échec : lance hermes computer-use install, puis réessaie",
                   "  ⚠ failed: run hermes computer-use install, then try again"))
            return False
    return True


def get_apple_tools(*, out: Callable[[str], None] = print) -> bool:
    """A first install that builds the app here: Apple's command line tools, from Apple's own installer window."""
    from . import setup_steps as steps  # noqa: PLC0415
    if not steps.apple_tools_ready():
        out(tr("Les outils de développement d'Apple manquent : la fenêtre d'installation d'Apple s'ouvre. Clique sur "
               "Installer ; la suite se fait toute seule.",
               "Apple's developer tools are missing: Apple's installer window opens. Click Install; the rest follows "
               "by itself."))
        if not steps.get_apple_tools():
            out(tr("Les outils d'Apple ne sont toujours pas là : installe-les (xcode-select --install), puis relance.",
                   "Apple's tools are still missing: install them (xcode-select --install), then run this again."))
            return False
    return True


APP_FOLDERS = (Path.home() / "Applications", Path("/Applications"))


def app_folder() -> Path:
    """Where the Mac app already is: an update built beside it would leave two, and macOS could open the old one at login."""
    for folder in APP_FOLDERS:
        app = folder / "Talaria Live.app"
        if app.exists() and os.access(folder, os.W_OK) and os.access(app, os.W_OK):
            return folder
    return APP_FOLDERS[0]


def app_present(dest: str) -> bool:
    if sys.platform != "darwin":
        from . import companion_setup  # noqa: PLC0415
        return bool(companion_setup.installed())
    return (Path(dest) / "Talaria Live.app").exists()


def _no_ready_app(done: dict[str, Any], out: Callable[[str], None]) -> int:
    """The app already built did not come (mac_app.install): says why. 0 when it is built here instead."""
    from . import setup_steps  # noqa: PLC0415
    error = str(done.get("error") or "")
    if not error:
        return 0   # these sources have none: built here, as ever
    why = {"download": tr("L'app n'a pas pu être téléchargée", "The app could not be downloaded",
                          "No se ha podido descargar la app", "Die App konnte nicht heruntergeladen werden"),
           "bad_download": tr("Le fichier téléchargé n'était pas l'app attendue : il a été supprimé", "The downloaded file was not the expected app: it was deleted",
                              "El archivo descargado no era la app esperada: se ha borrado", "Die heruntergeladene Datei war nicht die erwartete App: Sie wurde gelöscht"),
           "quarantined": tr("macOS a marqué l'app téléchargée comme venant d'internet et refuserait de l'ouvrir : elle n'a pas été installée",
                             "macOS marked the downloaded app as coming from the internet and would not open it: it was not installed",
                             "macOS ha marcado la app descargada como procedente de internet y no la abriría: no se ha instalado",
                             "macOS hat die heruntergeladene App als aus dem Internet stammend markiert und würde sie nicht öffnen: Sie wurde nicht installiert"),
           "old_macos": tr("Talaria demande macOS 14 ou plus récent", "Talaria needs macOS 14 or later", "Talaria necesita macOS 14 o posterior", "Talaria braucht macOS 14 oder neuer"),
           "failed": tr("L'app n'a pas pu être mise en place, rien n'a été remplacé", "The app could not be put in place, nothing was replaced",
                        "No se ha podido colocar la app, no se ha reemplazado nada", "Die App konnte nicht eingesetzt werden, nichts wurde ersetzt")}[error]
    why += f" ({done['detail']})." if done.get("detail") else "."
    if error in mac_app.FINAL:
        print(why, file=sys.stderr)   # the page shows the last line of it
        return mac_app.STOPPED[error]
    out(why)
    if setup_steps.apple_tools_ready():
        out(tr("Ton Mac la construit lui-même : compte plusieurs minutes.", "Your Mac builds it itself: allow several minutes.",
               "Tu Mac la construye él mismo: calcula varios minutos.", "Dein Mac baut sie selbst: Rechne mit mehreren Minuten."))
        return 0
    out(tr("Réessaie. Ou installe les outils de développement d'Apple (xcode-select --install), puis réessaie : ton Mac la construira lui-même.",
           "Try again. Or install Apple's developer tools (xcode-select --install), then try again: your Mac will build it itself.",
           "Vuelve a intentarlo. O instala las herramientas de desarrollo de Apple (xcode-select --install) y vuelve a intentarlo: tu Mac la construirá él mismo.",
           "Versuch es noch einmal. Oder installiere Apples Entwicklerwerkzeuge (xcode-select --install) und versuch es dann noch einmal: Dein Mac baut sie dann selbst."))
    return mac_app.STOPPED[error]


def _installed(dest: str, first: bool, same: bool, out: Callable[[str], None]) -> None:
    if same:   # macOS's permissions stay with it
        return out(tr("✓ Talaria Live est déjà à jour.", "✓ Talaria Live is already up to date.", "✓ Talaria Live ya está al día.", "✓ Talaria Live ist schon aktuell."))
    out(tr("✓ Talaria Live est installée : ", "✓ Talaria Live is installed: ", "✓ Talaria Live está instalada: ", "✓ Talaria Live ist installiert: ") + str(Path(dest) / mac_app.NAME))
    out(tr("  Au premier lancement, une petite fenêtre te guide dans les autorisations de macOS. Puis Contrôle-Espace pour démarrer.",
           "  On first launch, a small card guides you through macOS's permissions. Then Control-Space to start.",
           "  En el primer inicio, una pequeña ventana te guía por los permisos de macOS. Luego Control-Espacio para empezar.",
           "  Beim ersten Start führt dich ein kleines Fenster durch die Zugriffe von macOS. Dann Control-Leertaste zum Starten.") if first else
        tr("  Après une mise à jour, retire Talaria Live des listes d'autorisations avec −, puis remets-la. La petite fenêtre te guide.",
           "  After an update, remove Talaria Live from the permission lists with −, then add it again. The small card guides you.",
           "  Después de una actualización, quita Talaria Live de las listas de permisos con − y vuelve a añadirla. La pequeña ventana te guía.",
           "  Nach einem Update entferne Talaria Live mit − aus den Listen der Zugriffe und füge sie wieder hinzu. Das kleine Fenster führt dich."))


def build_app(dest: str, *, open_after: bool, runner: Optional[Callable[[list[str]], int]] = None,
              out: Callable[[str], None] = print, pause: Callable[[float], None] = time.sleep,
              prepare: Optional[Callable[[], bool]] = None) -> int:
    script = APP_DIR / "build.sh"
    if not script.exists():
        out(tr("Sources de l'app introuvables dans le plugin.", "The app's sources are missing from the plugin."))
        return 2
    # A first install also prepares Hermes and the system; an update never touches Hermes's settings again.
    first = not app_present(dest)
    if prepare is None and runner is None and first:
        prepare = lambda: prepare_first_install(out=out)  # noqa: E731
    if prepare is not None and not prepare():
        return 1
    if sys.platform != "darwin" and runner is None:
        return install_companion(open_after=open_after, out=out)
    run = runner or (lambda argv: subprocess.run(argv, check=False, env=own_environment()).returncode)   # the app gets that of `open`
    hermes = shutil.which("hermes") or sys.argv[0] or ""
    # macOS may tell one build of an app from the next and keep both among those it opens at login: once the new one is
    # there, the app it replaces is asked to leave that list; the new one takes its place when it opens.
    leave = {"cmd": "autostart", "which": "update", "app": str(Path(dest).resolve() / "Talaria Live.app"), **link.named()}
    done = mac_app.install(Path(dest), hermes, support=link.support_dir("darwin"), env=own_environment(), leave=lambda: link.ask(leave),
                           on_get=lambda: out(tr("→ Téléchargement de Talaria Live…", "→ Downloading Talaria Live…", "→ Descargando Talaria Live…", "→ Talaria Live wird heruntergeladen…")))
    if done["ok"]:
        _installed(dest, first, bool(done.get("same")), out)
    elif code := _no_ready_app(done, out):
        return code
    elif runner is None and first and not get_apple_tools(out=out):
        return 1
    elif code := run(["/bin/bash", str(script), dest, hermes, sys.executable, "-I", link.__file__, json.dumps(leave)]):
        from . import setup_steps  # noqa: PLC0415
        out(tr("La compilation a échoué. Le détail est juste au-dessus.", "The build failed. Details are just above.") + (
            "" if setup_steps.apple_tools_ready() else
            tr(" Il manque les outils de développement d'Apple : ", " Apple's developer tools are missing: ") + "xcode-select --install"))
        return code
    # An app left open keeps running the old version (and its brain) until it quits: an update would not show.
    # Quit it cleanly and open the new one.
    running = mac_app_runs()
    was_open = run(running) == 0
    if was_open:
        told = False
        def uses() -> str:
            now = link.ask({"cmd": "state"}) or {}
            state = now.get("state") or {}
            return "session" if now.get("busy") or state.get("phase", "idle") != "idle" else "behind" if state.get("behind") else ""
        while (use := uses()):   # never in the middle of a session, nor of what is done with the key held down
            if not told:
                out(tr("Talaria est en train de servir : elle redémarrera dès que tu l'auras fermée.",
                       "Talaria is in use: it restarts as soon as you close it.",
                       "Talaria se está usando: se reiniciará en cuanto la cierres.",
                       "Talaria wird gerade benutzt: Sie startet neu, sobald du sie schließt.") if use == "session" else
                    tr("Talaria fait encore quelque chose pour toi : elle redémarrera dès qu'elle aura fini.",
                       "Talaria is still doing something for you: it restarts as soon as it is done.",
                       "Talaria todavía está haciendo algo para ti: se reiniciará en cuanto termine.",
                       "Talaria erledigt noch etwas für dich: Sie startet neu, sobald das fertig ist."))
                told = True
            pause(1.0)
        if not (link.ask({"cmd": "quit"}) or {}).get("ok"):   # an app from before 0.18: macOS may ask whether Hermes may close it
            run(["/usr/bin/osascript", "-e", 'tell application id "app.talaria.live" to quit'])
        for _ in range(60):  # closing its session and its brain can take more than 10 s
            if run(running) != 0:
                break
            pause(0.5)
    link.attach()
    if open_after or was_open:
        opened = False
        for _ in range(3):  # macOS refuses (-600) while the old one is still closing: again once it is gone
            # --installed: the person is there, macOS's permissions can be asked. Opened any other way, it stays quiet.
            if run(["/usr/bin/open", str(Path(dest) / "Talaria Live.app"), "--args", "--installed"]) == 0:
                opened = True
                break
            pause(2.0)
        if was_open:
            # The same app opens again too: the plugin it works with may be a newer one.
            out((tr("Talaria Live relancée.", "Talaria Live restarted.", "Talaria Live reiniciada.", "Talaria Live neu gestartet.") if done.get("same") else
                 tr("Talaria Live relancée sur la nouvelle version.", "Talaria Live restarted on the new version."))
                if opened else
                tr("Talaria Live est à jour mais ne s'est pas rouverte : ouvre-la depuis Applications.",
                   "Talaria Live is up to date but did not reopen: open it from Applications."))
    return 0


def install_companion(*, open_after: bool = True, out: Callable[[str], None] = print,
                      install: Optional[Callable[..., dict[str, Any]]] = None) -> int:
    """Windows, Linux: the companion app (Electron, pinned and checked), in Talaria's own folder."""
    from . import companion_setup  # noqa: PLC0415

    out(tr("Installation de Talaria Live (téléchargement d'Electron ", "Installing Talaria Live (downloading Electron ")
        + companion_setup.ELECTRON + tr(", une fois)…", ", once)…"))
    done = (install or companion_setup.install)(shutil.which("hermes") or sys.argv[0] or "", start=open_after)
    if not done.get("ok"):
        detail = str(done.get("detail") or "")
        why = {"unsupported": tr("ce système ou ce processeur n'est pas pris en charge", "this system or processor is not supported"),
               "bad_checksum": tr("le fichier téléchargé ne correspond pas à la version attendue, il a été supprimé",
                                  "the downloaded file does not match the expected version; it was deleted"),
               "download": tr("le téléchargement a échoué", "the download failed") + " (" + detail + ")",
               "still_open": tr("Talaria Live est encore ouverte et ne se ferme pas : redémarre ton ordinateur, puis réessaie",
                                "Talaria Live is still open and does not close: restart your computer, then try again",
                                "Talaria Live sigue abierta y no se cierra: reinicia el ordenador y vuelve a intentarlo",
                                "Talaria Live ist noch offen und schließt sich nicht: Starte deinen Computer neu und versuch es noch einmal"),
               "missing_sources": tr("les fichiers de l'app manquent dans le plugin", "the app's files are missing from the plugin"),
               }.get(str(done.get("error")), str(done.get("error")))
        out(tr("Échec : ", "Failed: ") + why + ".")
        return 1
    if done.get("restarted"):
        out(tr("Talaria Live relancée sur la nouvelle version.", "Talaria Live restarted on the new version."))
        return 0
    out(tr("Talaria Live est installée dans ", "Talaria Live is installed in ") + str(done.get("home"))
        + ("." if done.get("hotkey") else tr(". Raccourci : Ctrl+Espace.", ". Shortcut: Ctrl+Space.")))   # the keys they chose are on the page
    return 0


def screen_cli(args: Any, *, setting: Callable[[str, Any], Any], dispatch: Optional[Callable[..., Any]],
               out: Callable[[str], None] = print) -> int:
    """`hermes talaria screen`: the driver's view of the screen, for a check on Windows or Linux."""
    from .driver import Driver, their_policy  # noqa: PLC0415

    if dispatch is None:
        out(json.dumps({"ok": False, "error": tr("Hermes ne donne pas accès à ses outils ici.", "Hermes gives no access to its tools here.")}))
        return 1
    from .driver import load_computer_use  # noqa: PLC0415

    if not load_computer_use():
        out(json.dumps({"ok": False, "error": brain.spoken("no_driver")}, ensure_ascii=False))
        return 1
    brain.nobody_to_ask()
    if sys.stdin.isatty():   # the person is there: Hermes asks them itself, in this terminal
        os.environ["HERMES_INTERACTIVE"] = "1"
    driver = Driver(lambda a: dispatch("computer_use", a), their_policy(setting), approvals=approvals_mode())
    started = time.monotonic()
    first = driver.look()
    report: dict[str, Any] = {"ok": bool(first.get("elements") or first.get("image")), "app": driver.screen.app,
                              "size": [driver.screen.width, driver.screen.height], "scale": driver.screen.scale,
                              "controls": len(driver.screen.controls), "image_bytes": len(first.get("image") or "") * 3 // 4,
                              "seconds": round(time.monotonic() - started, 2), **({"note": first["note"]} if first.get("note") else {})}
    if getattr(args, "do", ""):
        calls = [{"call_id": f"c{i}", **c} for i, c in enumerate(json.loads(args.do))]
        report["results"] = [r["result"] for r in driver.run(calls, lambda: False)]
        again = time.monotonic()
        after = driver.look()
        report["after"] = {"app": driver.screen.app, "controls": len(driver.screen.controls),
                           "seconds": round(time.monotonic() - again, 2), **({"note": after["note"]} if after.get("note") else {})}
        report["elements"] = (after.get("elements") or "").splitlines()[:25]
    else:
        report["elements"] = (first.get("elements") or "").splitlines()[:25]
    out(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if report["ok"] else 1


def run_cli(args: Any, *, runner: Callable[[list[str]], int] | None = None, out: Callable[[str], None] = print,
            setting: Optional[Callable[[str, Any], Any]] = None, stdin: Any = None,
            save: Optional[Callable[[str, Any], None]] = None, dispatch: Optional[Callable[..., Any]] = None, media: Any = None) -> int:
    command = getattr(args, "talaria_command", None)
    setting = setting or (lambda key, default: default)
    if command == "token":
        out(json.dumps(token_payload(setting, resume=getattr(args, "resume", "") or "",
                                     hands=getattr(args, "hands", "app") or "app")))
        return 0
    if command == "choose" and getattr(args, "stdin", False):
        source = stdin or sys.stdin
        try:   # bytes: Windows would read the person's accents in its own code page
            asked = json.loads(source.buffer.read().decode("utf-8") if hasattr(source, "buffer") else source.read())
            done = choose(setting, save, **choice(asked))
        except Exception as exc:  # noqa: BLE001 - the app reads one JSON line, whatever happens
            done = {"ok": False, "error": live_rtc._scrub(exc)}
        out(json.dumps(done))
        return 0
    if command == "choose":
        out(json.dumps(choose(setting, save, voice=args.voice, provider=args.provider, model=args.model,
                              effort=getattr(args, "effort", ""), journal=getattr(args, "journal", ""),
                              color=getattr(args, "color", ""))))
        return 0
    if command == "brain":
        return brain.serve(setting, stdin=stdin, dispatch=dispatch, drive=bool(getattr(args, "drive", False)), save=save, media=media)
    if command == "screen":
        return screen_cli(args, setting=setting, dispatch=dispatch, out=out)
    if command == "journal":
        from . import journal  # noqa: PLC0415 - opens Hermes's storage, only when asked
        result = journal.keep(str(args.session), setting)
        out(json.dumps(result, ensure_ascii=False))
        return 0 if result.get("ok") else 1
    if command == "app":
        return build_app(args.dest or str(app_folder()), open_after=bool(args.open), runner=runner, out=out)
    if command != "setup":
        out("Usage: hermes talaria setup [--apply] | app [--open] | token")
        return 2
    hermes = shutil.which("hermes") or sys.argv[0] or "hermes"
    failures = 0
    if not args.apply:
        out(tr("Commande prévue (relance avec --apply pour l'exécuter) :", "Planned command (run again with --apply to run it):"))
        for command in REQUIRED:
            out("  hermes " + " ".join(command))
    else:
        run = runner or (lambda argv: subprocess.run(hermes_command(argv, hermes), check=False, env=own_environment()).returncode)
        for command in REQUIRED:
            out("→ hermes " + " ".join(command))
            if run(command) != 0:
                failures += 1
                out(tr("  ⚠ cette commande a échoué, à refaire à la main", "  ⚠ this command failed, run it by hand"))
    out("")
    out(suggestions())
    return 1 if failures else 0
