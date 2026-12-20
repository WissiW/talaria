"""/talaria slash command and the `hermes talaria setup` CLI command.

Talaria never rewrites Hermes's own settings (models, voice, wake word, cursor): setup only turns on
the two toolsets it drives, and lists the rest as suggestions you apply yourself if you want them."""

from __future__ import annotations

import json
import time
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Optional

from . import brain, live, live_rtc
from .safety import Policy
from .tracker import SessionState

HELP = (
    "/talaria            état du mode live\n"
    "/talaria on | off   active ou coupe le mode live pour cette conversation\n"
    "/talaria guide on | off   mode guidé : une action à la fois, avec une pause, pour suivre\n"
    "/talaria setup      ce qu'il faut activer dans Hermes\n"
    "Pour arrêter : le bouton Stop de Hermes, /stop, ou « stop » à voix haute."
)

REQUIRED = [["tools", "enable", "computer_use", "browser"]]

SUGGESTIONS = (
    "Suggestions, à appliquer seulement si tu le veux (Talaria ne touche à aucun de ces réglages) :\n"
    "  • Un modèle rapide pour la conversation où tu pilotes : /model dans cette conversation (ex. DeepSeek)\n"
    "  • Ta clé DeepSeek : hermes config set DEEPSEEK_API_KEY <ta clé>\n"
    "  • Voir le curseur de l'agent : hermes config set computer_use.no_overlay false\n"
    "  • Lancer à la voix : « Hey Hermes » (réglage wake_word de Hermes)\n"
    "  • Autorisations macOS : hermes computer-use doctor, puis Accessibilité et Enregistrement de l'écran\n"
    "  • Tes applis web avec tes connexions : /browser connect dans la conversation"
)


def handle_slash(raw_args: str, state: SessionState, *, always_on: bool, blocked_apps: int,
                 blocked_domains: int, guard_scope: str = "talaria") -> str:
    words = raw_args.strip().lower().split()
    if not words or words[0] in {"status", "etat", "état"}:
        live = state.live if state.live is not None else always_on
        source = "réglage always_on" if state.live is None else "cette conversation"
        scope = "partout" if guard_scope == "everywhere" else "le travail de Talaria seulement"
        lines = [
            f"Mode live : {'activé' if live else 'coupé'} ({source})",
            f"Mode guidé : {'activé' if state.guided else 'coupé'}",
            f"Dernière appli vue : {state.screen.app or '—'}"
            + (f" (sur {'ton Mac' if state.screen.device == 'user' else state.screen.device})" if state.screen.device else ""),
            f"Garde-fous : {blocked_apps} applis et {blocked_domains} sites bloqués, pour {scope}",
        ]
        return "\n".join(lines)
    command = words[0]
    if command in {"on", "start"}:
        state.live = True
        return "Mode live activé pour cette conversation."
    if command == "off":
        state.live = False
        return "Mode live coupé."
    if command in {"guide", "guided", "guidé"}:
        value = words[1] if len(words) > 1 else "on"
        state.guided = value not in {"off", "non", "0"}
        return f"Mode guidé {'activé' if state.guided else 'coupé'}."
    if command in {"setup", "installer", "config"}:
        return ("À lancer une fois dans un terminal :\n"
                + "\n".join("  hermes " + " ".join(c) for c in REQUIRED) + "\n\n" + SUGGESTIONS)
    if command in {"stop", "arret", "arrêt"}:
        return "Pour arrêter, utilise le Stop de Hermes : le bouton Stop, /stop, ou « stop » à voix haute."
    if command in {"help", "aide", "?"}:
        return HELP
    return "Commande inconnue.\n" + HELP


# ── hermes talaria … ───────────────────────────────────────────────────────
APP_DIR = Path(__file__).resolve().parent / "app"


def setup_cli(subparser: Any) -> None:
    sub = subparser.add_subparsers(dest="talaria_command")
    setup = sub.add_parser("setup", help="Active les outils dont Talaria a besoin (computer_use, browser)")
    setup.add_argument("--apply", action="store_true", help="Appliquer (sinon, affiche seulement la commande)")
    token = sub.add_parser("token", help="Jeton Gemini Live à usage unique pour l'app Talaria Live (JSON)")
    token.add_argument("--resume", default="", help="Reprendre une session Gemini Live (poignée de reprise)")
    rtc = sub.add_parser("rtc", help="Ouvre une session GPT-Live pour l'app (offre WebRTC sur l'entrée standard, JSON)")
    rtc.add_argument("--offer-file", default="", help="Lire l'offre WebRTC dans ce fichier plutôt que sur l'entrée")
    pick = sub.add_parser("choose", help="Garde la voix ou le modèle de Talaria (demandé par sa page dans Hermes, JSON)")
    pick.add_argument("--voice", default="", help="gpt-live ou gemini")
    pick.add_argument("--provider", default="", help="Fournisseur Hermes du modèle qui regarde l'écran")
    pick.add_argument("--model", default="", help="Ce modèle")
    pick.add_argument("--effort", default="", help="L'effort de réflexion, avec les mots de Hermes : minimal, low, medium, high, ou default")
    pick.add_argument("--journal", default="", choices=["", "on", "one", "off"],
                      help="Écrire les sessions dans Hermes : une discussion par session (on), toutes dans une seule (one)")
    pick.add_argument("--color", default="", help="#rrggbb, ou theme pour la couleur du thème")
    think = sub.add_parser("brain", help="Le cerveau de Talaria Live pour l'app (lignes JSON sur l'entrée et la sortie)")
    think.add_argument("--drive", action="store_true", help="Le cerveau agit lui-même à l'écran (Windows, Linux)")
    look = sub.add_parser("screen", help="Ce que Talaria voit à l'écran sous Windows et Linux, et un essai de gestes (JSON)")
    look.add_argument("--do", default="", help='Gestes à faire avant de regarder, ex. \'[{"name":"open_app","args":{"name":"Notes"}}]\'')
    journal = sub.add_parser("journal", help="Écrit une session de l'app dans une discussion Hermes (JSON)")
    journal.add_argument("session", help="Identifiant de la session dans l'app")
    close = sub.add_parser("rtc-close", help="Termine une session GPT-Live ouverte sur les crédits Nous")
    close.add_argument("release_id")
    app = sub.add_parser("app", help="Installe l'app Talaria Live (Mac : la compile ; Windows, Linux : l'app compagnon)")
    app.add_argument("--dest", default=str(Path.home() / "Applications"), help="Dossier d'installation")
    app.add_argument("--open", action="store_true", help="Lancer l'app après l'installation")


def _guard(setting: Callable[[str, Any], Any]) -> dict[str, Any]:
    policy = Policy.from_settings(setting)
    return {"blocked_apps": list(policy.blocked_apps), "blocked_domains": list(policy.blocked_domains),
            "confirm_words": list(policy.confirm_words)}


ENGINES = ("gpt-live", "gemini")


def engine(setting: Callable[[str, Any], Any]) -> str:
    # Not chosen: Gemini Live (one model that hears, sees and acts) when Talaria has its own key, else GPT-Live.
    default = "gemini" if live.own_api_key() else "gpt-live"
    value = str(setting("live_engine", "") or default).strip().lower()
    return value if value in ENGINES else default


def choices(setting: Callable[[str, Any], Any]) -> dict[str, Any]:
    """What Talaria runs on, for its page in Hermes. ``gemini_key``: the Gemini voice can start."""
    return {"engine": engine(setting), "model": str(setting("brain_model", brain.DEFAULT_MODEL) or brain.DEFAULT_MODEL),
            "provider": str(setting("brain_provider", brain.DEFAULT_PROVIDER) or brain.DEFAULT_PROVIDER),
            "effort": str(setting("brain_effort", brain.DEFAULT_EFFORT) or brain.DEFAULT_EFFORT),
            "journal": bool(setting("journal", True)),
            "journal_one": bool(setting("journal_one", False)),
            "color": str(setting("color", "") or ""),
            "approvals": approvals_mode(),
            "gemini_key": bool(live.resolve_api_key()[0])}


def approvals_mode() -> str:
    """Hermes's own approval mode (manual, smart, off): Talaria asks before a send, payment or deletion only when
    Hermes would. Its three fixed refusals (password apps, bank and tax sites, card numbers) hold whatever it is."""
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
           provider: str = "", model: str = "", effort: str = "", journal: str = "", color: str = "") -> dict[str, Any]:
    """`hermes talaria choose`: keeps the voice, or the model that looks at the screen, in Talaria's own settings."""
    if save is None:
        return {"ok": False, "error": "Cette version de Hermes ne garde pas les réglages des plugins."}
    if voice:
        if voice not in ENGINES:
            return {"ok": False, "error": f"Voix inconnue : {voice}"}
        save("live_engine", voice)
        return {"ok": True, **choices(lambda key, default: voice if key == "live_engine" else setting(key, default))}
    if effort:
        effort = "" if effort == "default" else effort
        if effort not in brain.EFFORTS:
            return {"ok": False, "error": f"Effort inconnu : {effort}"}
        save("brain_effort", effort)
        return {"ok": True, **choices(lambda key, default: effort if key == "brain_effort" else setting(key, default))}
    if color:
        value = "" if color == "theme" else color.lower()
        if value and not re.fullmatch(r"#[0-9a-f]{6}", value):
            return {"ok": False, "error": f"Couleur inconnue : {color}"}
        save("color", value)
        return {"ok": True, **choices(lambda key, default: value if key == "color" else setting(key, default))}
    if journal:
        on, one = journal != "off", journal == "one"
        save("journal", on)
        if on:
            save("journal_one", one)
        chosen = {"journal": on, **({"journal_one": one} if on else {})}
        return {"ok": True, **choices(lambda key, default: chosen[key] if key in chosen else setting(key, default))}
    if not provider or not model:
        return {"ok": False, "error": "Il faut un fournisseur et un modèle."}
    if sees(provider, model) is False:
        return {"ok": False, "error": f"{model} ne voit pas les images : Talaria ne pourrait pas lire l'écran."}
    save("brain_provider", provider)
    save("brain_model", model)
    chosen = {"brain_provider": provider, "brain_model": model}
    return {"ok": True, **choices(lambda key, default: chosen.get(key) or setting(key, default))}


def token_payload(setting: Callable[[str, Any], Any], *, resume: str = "",
                  mint: Optional[Callable[..., dict[str, Any]]] = None) -> dict[str, Any]:
    """What the Mac app asks first. On GPT-Live (the default, paid by the Hermes subscription): which engine,
    and the rails' lists; the session itself opens through `hermes talaria rtc`. On Gemini: the single-use
    token too. The rails' lists come from the plugin so the app and the plugin share one source of truth."""
    if engine(setting) == "gpt-live":
        return {"ok": True, "engine": "gpt-live", "guard": _guard(setting)}
    mint = mint or live.mint_token
    result = mint(model=str(setting("live_model", live.DEFAULT_MODEL) or live.DEFAULT_MODEL),
                  voice=str(setting("live_voice", live.DEFAULT_VOICE) or live.DEFAULT_VOICE),
                  extra_instructions=str(setting("live_instructions", "") or ""), resume_handle=resume,
                  turn_detection=str(setting("turn_detection", live.DEFAULT_TURN) or live.DEFAULT_TURN))
    if result.get("ok"):
        result["engine"] = "gemini"
        result["guard"] = _guard(setting)
    return result


def build_app(dest: str, *, open_after: bool, runner: Optional[Callable[[list[str]], int]] = None,
              out: Callable[[str], None] = print) -> int:
    script = APP_DIR / "build.sh"
    if not script.exists():
        out("Sources de l'app introuvables dans le plugin.")
        return 2
    if sys.platform != "darwin" and runner is None:
        return install_companion(open_after=open_after, out=out)
    run = runner or (lambda argv: subprocess.run(argv, check=False).returncode)
    hermes = shutil.which("hermes") or sys.argv[0] or ""
    code = run(["/bin/bash", str(script), dest, hermes])
    if code != 0:
        out("La compilation a échoué. Le détail est juste au-dessus ; sans les outils de développement d'Apple : "
            "xcode-select --install")
        return code
    if open_after:
        run(["/usr/bin/open", str(Path(dest) / "Talaria Live.app")])
    return 0


def install_companion(*, open_after: bool = True, out: Callable[[str], None] = print,
                      install: Optional[Callable[..., dict[str, Any]]] = None) -> int:
    """Windows, Linux: the companion app (Electron, pinned and checked), in Talaria's own folder."""
    from . import companion_setup  # noqa: PLC0415

    out("Installation de Talaria Live (téléchargement d'Electron " + companion_setup.ELECTRON + ", une fois)…")
    done = (install or companion_setup.install)(shutil.which("hermes") or sys.argv[0] or "", start=open_after)
    if not done.get("ok"):
        why = {"unsupported": "ce système ou ce processeur n'est pas pris en charge",
               "bad_checksum": "le fichier téléchargé ne correspond pas à la version attendue, il a été supprimé",
               "download": "le téléchargement a échoué (" + str(done.get("detail") or "") + ")",
               "missing_sources": "les fichiers de l'app manquent dans le plugin"}.get(str(done.get("error")), str(done.get("error")))
        out("Échec : " + why + ".")
        return 1
    out("Talaria Live est installée dans " + str(done.get("home")) + ". Raccourci : Ctrl+Espace.")
    out("Pour agir à l'écran, Talaria utilise l'outil computer_use de Hermes : hermes computer-use install")
    return 0


def screen_cli(args: Any, *, setting: Callable[[str, Any], Any], dispatch: Optional[Callable[..., Any]],
               out: Callable[[str], None] = print) -> int:
    """`hermes talaria screen`: the driver's view of the screen, for a check on Windows or Linux."""
    from .driver import Driver  # noqa: PLC0415
    from .safety import Policy  # noqa: PLC0415

    if dispatch is None:
        out(json.dumps({"ok": False, "error": "Hermes ne donne pas accès à ses outils ici."}))
        return 1
    from .driver import load_computer_use  # noqa: PLC0415

    if not load_computer_use():
        out(json.dumps({"ok": False, "error": "L'outil computer_use de Hermes manque : hermes computer-use install"}, ensure_ascii=False))
        return 1
    driver = Driver(lambda a: dispatch("computer_use", a), Policy.from_settings(setting), approvals=approvals_mode())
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
            save: Optional[Callable[[str, Any], None]] = None, dispatch: Optional[Callable[..., Any]] = None) -> int:
    command = getattr(args, "talaria_command", None)
    setting = setting or (lambda key, default: default)
    if command == "token":
        out(json.dumps(token_payload(setting, resume=getattr(args, "resume", "") or "")))
        return 0
    if command == "choose":
        out(json.dumps(choose(setting, save, voice=args.voice, provider=args.provider, model=args.model,
                              effort=getattr(args, "effort", ""), journal=getattr(args, "journal", ""),
                              color=getattr(args, "color", ""))))
        return 0
    if command == "rtc":
        path = getattr(args, "offer_file", "") or ""
        source = stdin or sys.stdin
        if path:
            offer = Path(path).read_bytes().decode("utf-8")
        else:  # bytes, so the SDP's CRLF line endings survive
            offer = source.buffer.read().decode("utf-8") if hasattr(source, "buffer") else source.read()
        out(json.dumps(live_rtc.exchange(offer, setting)))
        return 0
    if command == "brain":
        return brain.serve(setting, stdin=stdin, dispatch=dispatch, drive=bool(getattr(args, "drive", False)), save=save)
    if command == "screen":
        return screen_cli(args, setting=setting, dispatch=dispatch, out=out)
    if command == "journal":
        from . import journal  # noqa: PLC0415 - opens Hermes's storage, only when asked
        try:
            result = journal.sync(str(args.session), one=bool(setting("journal_one", False))) if setting("journal", True) else {"ok": True, "written": 0, "off": True}
        except Exception as exc:  # the app reads one JSON line, whatever happens
            result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        out(json.dumps(result, ensure_ascii=False))
        return 0 if result.get("ok") else 1
    if command == "rtc-close":
        out(json.dumps(live_rtc.close(getattr(args, "release_id", ""))))
        return 0
    if command == "app":
        return build_app(args.dest, open_after=bool(args.open), runner=runner, out=out)
    if command != "setup":
        out("Usage : hermes talaria setup [--apply] | app [--open] | token | rtc | rtc-close <id>")
        return 2
    hermes = shutil.which("hermes") or sys.argv[0] or "hermes"
    failures = 0
    if not args.apply:
        out("Commande prévue (relance avec --apply pour l'exécuter) :")
        for command in REQUIRED:
            out("  hermes " + " ".join(command))
    else:
        run = runner or (lambda argv: subprocess.run([hermes, *argv], check=False).returncode)
        for command in REQUIRED:
            out("→ hermes " + " ".join(command))
            if run(command) != 0:
                failures += 1
                out("  ⚠ cette commande a échoué, à refaire à la main")
    out("")
    out(SUGGESTIONS)
    return 1 if failures else 0
