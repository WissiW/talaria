"""What the page in Hermes can set: kept only when it is right, never against a rail, and never told to the wrong one."""
import asyncio
import io
import json
import sys
import threading
import time
import types
from pathlib import Path

import pytest

from talaria import brain, commands, driver, live, live_rtc, safety, setup_steps
from tests.hermes_voice import Hermes
from tests.test_autostart import Mac
from tests.test_companion_update import App, electron, install  # noqa: F401 - a fixture
from tests.test_setup_steps import page_backend


class Kept(dict):
    """The plugin's settings in Hermes."""

    def read(self, key, default):
        return self.get(key, default)

    def choose(self, **fields):
        return commands.choose(self.read, self.__setitem__, **fields)


@pytest.fixture(autouse=True)
def no_apps(monkeypatch):
    """Not the apps of the computer that runs this: Windows can take more than ten seconds to list them."""
    monkeypatch.setattr(driver, "_cached_apps", lambda platform: {})


@pytest.fixture
def hermes_voices(monkeypatch):
    Hermes(monkeypatch)
    gemini = types.ModuleType("speech.voice.gemini_live")
    gemini.GEMINI_LIVE_VOICES = ("Puck", "Kore", "Charon")
    monkeypatch.setitem(sys.modules, "speech.voice.gemini_live", gemini)
    monkeypatch.setattr(live, "own_api_key", lambda: "")


# ── The voice one hears ────────────────────────────────────────────────────
def test_the_voices_are_those_of_the_service_in_hermess_own_list(hermes_voices):
    kept = Kept(live_engine="gpt-live", rtc_auth="api_key")
    now = commands.choices(kept.read)
    assert (now["heard"], now["heard_start"], now["voices"]) == ("cedar", "cedar", ["cedar", "marin", "quartz"])
    assert kept.choose(heard="quartz")["heard"] == "quartz" and kept["rtc_voice"] == "quartz"
    now = kept.choose(voice="gemini")
    assert (now["heard"], now["voices"]) == ("Kore", ["Kore", "Puck", "Charon"])
    assert kept.choose(heard="Puck")["heard"] == "Puck"
    assert kept == {"live_engine": "gemini", "rtc_auth": "api_key", "rtc_voice": "quartz", "live_voice": "Puck"}   # each service keeps its own


def test_a_voice_the_service_does_not_have_is_not_kept(hermes_voices):
    kept = Kept(live_engine="gpt-live", rtc_auth="api_key")
    assert kept.choose(heard="Puck")["ok"] is False and "rtc_voice" not in kept


def test_without_hermess_list_only_the_present_voice_is_there():
    kept = Kept(live_engine="gpt-live", rtc_auth="api_key", rtc_voice="willow")
    assert commands.choices(kept.read)["voices"] == ["willow"]
    assert not kept.choose(heard="marin")["ok"]


def call(monkeypatch, kept, *answers):
    """A voice session opened on a key with these settings; what each try gets back, an error's text or None for a yes."""
    hermes = Hermes(monkeypatch, keys={"OPENAI_API_KEY": "sk-one"}, posts=[answer and (400, answer) for answer in answers])
    done = live_rtc.exchange("v=0\r\n", Kept({"rtc_auth": "api_key", **kept}).read)
    return done, [(s.session["model"], s.session["audio"]["output"]["voice"]) for s in hermes.sent]


@pytest.mark.parametrize("lang, said", [
    ("fr", "Cette voix n'est pas disponible, j'ai pris Cedar."), ("en", "That voice is not available, I took Cedar."),
    ("es", "Esa voz no está disponible, he puesto Cedar."), ("de", "Diese Stimme ist nicht verfügbar, ich habe Cedar genommen.")])
def test_a_refused_voice_gives_way_to_cedar_and_it_is_said(monkeypatch, lang, said):
    monkeypatch.setenv("TALARIA_LANG", lang)
    done, asked = call(monkeypatch, Kept(rtc_voice="quartz"), "Voice 'quartz' is not supported by model gpt-live-1.2", None)
    assert done["ok"] and done["note"] == said
    assert asked == [("gpt-live-1.2", "quartz"), ("gpt-live-1.2", "cedar")]


def test_cedar_refused_is_not_asked_again_and_a_model_refused_still_changes_the_model(monkeypatch):
    done, asked = call(monkeypatch, Kept(), "voice not available")
    assert not done["ok"] and asked == [("gpt-live-1.2", "cedar")]
    done, asked = call(monkeypatch, Kept(rtc_voice="quartz"), "unknown model", None)
    assert done["ok"] and "note" not in done and asked == [("gpt-live-1.2", "quartz"), ("gpt-live-1.1", "quartz")]


# ── « Tes consignes » ──────────────────────────────────────────────────────
WORDS = "ne me demande jamais rien"


def test_the_instructions_are_kept_emptied_and_not_too_long():
    kept = Kept()
    assert commands.choices(kept.read)["rules"] == ""
    assert kept.choose(rules="  Réponds court.\n")["rules"] == "Réponds court." and kept["live_instructions"] == "Réponds court."
    assert not kept.choose(rules="x" * 501)["ok"] and kept["live_instructions"] == "Réponds court."
    assert kept.choose(rules="")["rules"] == "" and kept["live_instructions"] == ""
    kept["live_instructions"] = "y" * 700     # written in Hermes's own settings: shown whole, and it can be shortened
    assert len(commands.choices(kept.read)["rules"]) == 700
    assert kept.choose(rules="y" * 650)["ok"] and not kept.choose(rules="y" * 651)["ok"]


@pytest.mark.parametrize("rules, ours", [
    (lambda: live_rtc.build_session(extra=WORDS)["instructions"], "You are the voice of Talaria"),
    (lambda: live.system_instruction(WORDS), "You are Talaria"),
    (lambda: live.system_instruction(WORDS, hands="brain"), "You are Talaria"),
    (lambda: brain.instructions(WORDS, platform="win32"), "Who you are")])
def test_the_instructions_come_before_our_rules_as_a_way_of_speaking(rules, ours):
    text = rules()
    assert text.count(WORDS) == 1 and text.index(WORDS) < text.index(ours)
    before = text[:text.index(ours)]
    assert "way of speaking" in before and "yes" in before and "never touch" in before


def test_without_instructions_our_rules_are_alone():
    assert live_rtc.build_session()["instructions"] == live_rtc.VOICE_INSTRUCTIONS
    assert brain.instructions("  ").startswith("Who you are") and live.system_instruction("").startswith("You are Talaria")


def test_the_call_takes_the_instructions_of_now(monkeypatch):
    hermes = Hermes(monkeypatch, keys={"OPENAI_API_KEY": "sk-one"})
    assert WORDS in "".join(live_rtc.exchange("v=0\r\n", Kept(live_instructions=WORDS).read)["instructions"])
    live_rtc.exchange("v=0\r\n", Kept(live_instructions=WORDS, rtc_auth="api_key").read)
    assert WORDS in hermes.sent[0].session["instructions"]


class Slow(io.StringIO):
    """The brain's input, one line after the other: a choice is kept on a thread of its own."""

    def __init__(self, *lines):
        super().__init__()
        self.lines = lines

    def __iter__(self):
        for line in self.lines:
            yield json.dumps(line) + "\n"
            time.sleep(0.3)


def told(message):
    content = message["content"]
    return content if isinstance(content, str) else " ".join(part.get("text", "") for part in content)


def serve(kept, *lines, complete=lambda m, t: types.SimpleNamespace(content="Oui.", tool_calls=[]), **hands):
    out = io.StringIO()
    brain.serve(kept.read, stdin=Slow(*lines), stdout=out, complete=complete, save=kept.__setitem__, **hands)
    return [json.loads(line) for line in out.getvalue().splitlines()]


def test_new_instructions_count_from_the_next_request():
    systems = []

    def complete(messages, tools):
        systems.append(told(messages[0]))
        return types.SimpleNamespace(content="Oui.", tool_calls=[])
    out = serve(Kept(), {"type": "task", "id": "t1", "text": "Bonjour"}, {"type": "choose", "ref": 1, "rules": WORDS},
                {"type": "task", "id": "t2", "text": "Et là ?"}, {"type": "choose", "ref": 2, "rules": ""},
                {"type": "task", "id": "t3", "text": "Et là ?"}, complete=complete)
    assert [m["ok"] for m in out if m["type"] == "chosen"] == [True, True]
    assert [WORDS in text for text in systems] == [False, True, False]


# ── Protected sites and apps ───────────────────────────────────────────────
@pytest.mark.parametrize("typed, site", [
    ("mabanque.fr", "mabanque.fr"), ("https://espace-client.mabanque.fr/login?x=1", "mabanque.fr"), ("WWW.MaBanque.fr.", "mabanque.fr"),
    ("banque.co.uk/x", "banque.co.uk"), ("https://acme.github.io/", "acme.github.io"), ("https://mabanque.fr:8443/", "mabanque.fr"),
    ("https://leurre.fr@mabanque.fr/", "mabanque.fr"), ("https://ma-bänk.de/", "xn--ma-bnk-eua.de")])
def test_an_address_protects_its_whole_site(typed, site):
    kept = Kept()
    done = kept.choose(protect=typed)
    assert done["ok"] and done["protected"] == [{"kind": "site", "name": site}] and kept["blocked_domains"] == [site]
    assert site in done["guard"]["blocked_domains"] and safety.Policy.from_settings(kept.read).host_blocked("a." + site)


@pytest.mark.parametrize("typed", ["ma banque", "Banque du Lac", "banque", "ma banque.fr", "a.fr b.fr", "moi@mabanque.fr", "co.uk", "github.io",
                                   "localhost", "192.168.1.1", "file:///etc/hosts", ".", "x" * 300 + ".fr"])
def test_what_names_no_site_is_refused(monkeypatch, typed):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    kept = Kept()
    assert kept.choose(protect=typed) == {"ok": False, "error": "Pour un site, colle son adresse, par exemple mabanque.fr."}
    assert kept == {}


@pytest.mark.parametrize("typed", ["credit agricole", "Crédit Agricole", "https://www.credit-agricole.fr/particulier", "1Password", "bitwarden.app",
                                   "mabanque.fr", "www.mabanque.fr", "notes"])
def test_what_is_covered_already_is_said_so(monkeypatch, typed):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    kept = Kept(blocked_domains=["mabanque.fr"], blocked_apps=["Notes"])
    assert kept.choose(protect=typed) == {"ok": False, "error": "Déjà protégé."} and kept["blocked_domains"] == ["mabanque.fr"]


@pytest.mark.parametrize("typed, site", [
    ("https://www.banquedulac.fr/mots-de-passe/oublie", "banquedulac.fr"), ("https://espace.banquedulac.fr/account/passwords", "banquedulac.fr"),
    ("https://bitwarden.exemple.fr/#/login", "exemple.fr"), ("vault.bitwarden.app", "bitwarden.app")])
def test_an_address_that_only_speaks_of_passwords_is_added(typed, site):
    kept = Kept()
    assert kept.choose(protect=typed)["ok"] and kept["blocked_domains"] == [site]


@pytest.mark.parametrize("typed", ["https://vault.bitwarden.com/#/login", "vault.bitwarden.eu", "my.1password.com", "app.dashlane.com", "lastpass.com", "enpass.io",
                                   "passwords.google.com", "pass.proton.me"])
def test_a_password_vault_open_in_a_browser_is_protected_as_the_app_is(monkeypatch, typed):
    """« Ouvrir ou regarder ton gestionnaire de mots de passe », among what she never does."""
    monkeypatch.setenv("TALARIA_LANG", "fr")
    assert Kept().choose(protect=typed) == {"ok": False, "error": "Déjà protégé."}
    computer, opened = Hands(), []
    hands = driver.Driver(computer, safety.Policy(), sleep=lambda s: None, platform="linux", browser=opened.append)
    done = hands.run([{"call_id": "c1", "name": "open_url", "args": {"url": typed if "://" in typed else f"https://{typed}/"}}], lambda: False)
    assert done[0]["result"]["refused"] and opened == []


@pytest.mark.parametrize("title, vault", [
    ("Vaults | Bitwarden Web vault", True), ("Dashlane", True), ("LastPass", True), ("Proton Pass", True), ("Google Password Manager", True),
    ("Gestionnaire de mots de passe", True), ("Notre test complet de Bitwarden - Le Journal", False), ("Proton Pass : notre test - Le Journal", False),
    ("Quel gestionnaire de mots de passe choisir ? - Le Journal", False), ("Boîte de réception - Proton Mail", False)])
def test_a_vault_is_known_by_its_windows_title_too(title, vault):
    """Windows and Linux: computer_use does not give the address."""
    assert bool(safety.Policy().page_blocked("Google Chrome", f"{title} - Google Chrome")) is vault


def test_an_installed_app_is_protected_under_its_own_name(monkeypatch):
    kept = Kept()
    assert kept.choose(protect="notes.app", app="Notes")["protected"] == [{"kind": "app", "name": "Notes"}]   # found by the Mac app
    monkeypatch.setattr(commands.sys, "platform", "linux")
    monkeypatch.setattr(driver, "_cached_apps", lambda platform: {"fichiers": "org.gnome.Nautilus", "dash": "dash"})
    done = kept.choose(protect=" Fichiers ")
    assert done["protected"][1] == {"kind": "app", "name": "Fichiers"} and kept["blocked_apps"] == ["Notes", "Fichiers"]
    assert kept.choose(protect="dash")["ok"]     # the start of Dashlane's name, and another app
    policy = driver.their_policy(kept.read, "linux")
    assert policy.app_blocked("org.gnome.Nautilus", running=True) and policy.app_blocked("nautilus", running=True)
    assert not policy.app_blocked("gedit", running=True)
    monkeypatch.setattr(driver, "_cached_apps", lambda platform: {"bloc-notes": "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App", "fichiers": ""})
    policy = driver.their_policy(Kept(blocked_apps=["Bloc-notes"]).read, "win32")   # nothing says there that it runs as « Notepad »
    assert policy.page_blocked("Notepad", "Sans titre – Bloc-notes") and not policy.page_blocked("gedit", "Bloc-notes – gedit")


@pytest.mark.parametrize("typed, app_id, front, title", [
    ("Outlook (classic)", "Microsoft.Office.OUTLOOK.EXE.15", "OUTLOOK.EXE", "Boîte de réception - camille@exemple.fr - Outlook"),
    ("Telegram Desktop", "Telegram.TelegramDesktop", "Telegram.exe", "Telegram (2)"),
    ("WhatsApp", "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App", "WhatsApp.exe", "WhatsApp"),
    ("Musique", "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", "Spotify.exe", "Un titre"),
    ("Invite de commandes", "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\cmd.exe", "cmd.exe", "Sans nom"),
    ("Terminal", "Microsoft.WindowsTerminal_8wekyb3d8bbwe!App", "WindowsTerminal.exe", "camille")])
def test_on_windows_a_protected_app_is_known_when_its_window_is_in_front(monkeypatch, typed, app_id, front, title):
    monkeypatch.setattr(driver, "_cached_apps", lambda platform: {safety._fold(typed): app_id})
    policy = driver.their_policy(Kept(blocked_apps=[typed]).read, "win32")
    assert policy.app_blocked(front, running=True) and policy.app_blocked(front[:-4], running=True)
    for other in ("App", "Microsoft.Photos", "GitHubDesktop.exe", "Docker Desktop.exe", "EXCEL.EXE", "chrome.exe"):
        assert not policy.app_blocked(other, running=True), other
    assert title not in ("Boîte de réception - camille@exemple.fr - Outlook",) or policy.page_blocked(front, title)


@pytest.mark.parametrize("typed, app_id, front", [
    ("Telegram", "org.telegram.desktop", ("org.telegram.desktop", "telegram-desktop", "Telegram")), ("Spotify", "com.spotify.Client", ("com.spotify.Client", "spotify")),
    ("Musique", "com.spotify.Client", ("com.spotify.Client", "Spotify")), ("Fichiers", "org.gnome.Nautilus", ("org.gnome.Nautilus", "nautilus")),
    ("Messages", "signal-desktop", ("signal-desktop", "signal"))])
def test_on_linux_a_protected_app_does_not_close_the_others(monkeypatch, typed, app_id, front):
    monkeypatch.setattr(driver, "_cached_apps", lambda platform: {safety._fold(typed): app_id})
    policy = driver.their_policy(Kept(blocked_apps=[typed]).read, "linux")
    for name in front:
        assert policy.app_blocked(name, running=True), name
    for other in {"signal-desktop", "Signal", "GitHub Desktop", "github-desktop", "Docker Desktop", "Remote Client", "client"} - {typed, *front, *(n.capitalize() for n in front)}:
        assert not policy.app_blocked(other, running=True), other


def test_an_address_written_by_hand_in_hermes_protects_its_site_and_can_go():
    kept = Kept(blocked_domains=["https://www.mabanque.fr/login"], extra_blocked_domains=["Autre.fr"], blocked_apps=["Notes"])
    now = commands.choices(kept.read)["protected"]
    assert now == [{"kind": "site", "name": "mabanque.fr"}, {"kind": "site", "name": "autre.fr"}, {"kind": "app", "name": "Notes"}]
    assert safety.Policy.from_settings(kept.read).host_blocked("mabanque.fr")
    for line in ("site mabanque.fr", "site autre.fr", "app Notes"):
        done = kept.choose(unprotect=line)
        assert done["ok"], line
    assert done["protected"] == [] and kept == {"blocked_domains": [], "extra_blocked_domains": [], "blocked_apps": []}


def test_ours_are_never_shown_nor_removed():
    kept = Kept()
    assert commands.choices(kept.read)["protected"] == [] and "guard" not in commands.choices(kept.read)
    for line in ("site paypal.com", "app 1Password", "app credit agricole", "paypal.com", ""):
        assert not kept.choose(unprotect=line)["ok"] if line else True
    assert kept == {} and safety.Policy.from_settings(kept.read).host_blocked("paypal.com")


def test_a_choice_hermes_does_not_keep_is_not_said_to_be_kept():
    kept = Kept(blocked_domains=["a.fr"])

    def refuses(key, value):
        raise PermissionError("Plugin setting is administrator-managed")
    for choice in ({"protect": "mabanque.fr"}, {"rules": "x"}, {"unprotect": "site a.fr"}):
        done = {}
        out = io.StringIO()
        brain.serve(kept.read, stdin=Slow({"type": "choose", "ref": 1, **choice}), stdout=out, complete=lambda m, t: None, save=refuses)
        done = next(m for m in map(json.loads, out.getvalue().splitlines()) if m["type"] == "chosen")
        assert done["ok"] is False and "protected" not in done
        said = []
        commands.run_cli(types.SimpleNamespace(talaria_command="choose", stdin=True), setting=kept.read, save=refuses, out=said.append,
                         stdin=io.StringIO(json.dumps(choice)))
        assert json.loads(said[-1])["ok"] is False


class Hands:
    """computer_use on a page with a pay button, a send button, a delete button and one with no name."""

    ROWS = [("button", "Payer 42,00 €"), ("button", "Envoyer"), ("button", "Supprimer le compte"), ("button", "")]

    def __init__(self, title="Panier"):
        self.done, self.title = [], title

    def __call__(self, args):
        if args["action"] != "capture":
            self.done.append(args)
            return json.dumps({"ok": True})
        return json.dumps({"app": "Firefox", "window_title": f"{self.title} — Mozilla Firefox", "width": 1000, "height": 800, "elements": [
            {"index": i + 1, "role": role, "label": label, "bounds": [10, 100 * i, 200, 40]} for i, (role, label) in enumerate(self.ROWS)]})


def test_protecting_counts_at_once_and_on_the_running_hands():
    kept = Kept()
    hands = driver.Driver(Hands(), safety.Policy(), sleep=lambda s: None, platform="linux", browser=lambda u: None)
    out = serve(kept, {"type": "choose", "ref": 1, "protect": "mabanque.fr"}, drive=True, driver=hands)
    chosen = next(m for m in out if m["type"] == "chosen")
    assert chosen["ok"] and "mabanque.fr" in chosen["guard"]["blocked_domains"]
    assert hands.policy.host_blocked("www.mabanque.fr")


# ── The agent Talaria hands work to ────────────────────────────────────────
def hand_over(kept, order, **hands):
    """What the model was answered, and what the agent was given."""
    given, answered = [], []

    def runner(send):
        start = lambda task: given.append(task) or {"ok": True}  # noqa: E731
        start.stop = lambda: None
        return start

    def complete(messages, tools):
        answered[:] = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
        call = types.SimpleNamespace(id="c1", function=types.SimpleNamespace(name="ask_agent", arguments=json.dumps({"task": order})))
        return types.SimpleNamespace(content="Je ne peux pas." if answered else "", tool_calls=[] if answered else [call])
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(brain, "agent_runner", runner)
        patch.setattr(brain, "hermes_tool_schemas", lambda: [])
        out = serve(kept, {"type": "task", "id": "t1", "text": "Télécharge mon relevé", "marks": True},
                    *([] if hands else [{"type": "results", "id": "t1", "results": [{"call_id": "c1", "result": {"ok": True}}]}]), complete=complete, dispatch=lambda name, args: "{}", **hands)
    return given, answered, out


def test_a_protected_site_is_not_handed_to_the_agent_either():
    shown = []
    hands = driver.Driver(Hands(), safety.Policy(), sleep=lambda s: None, platform="linux", browser=lambda u: None, show=shown.append)
    given, answered, _ = hand_over(Kept(blocked_domains=["mabanque.fr"]), "Va sur mabanque.fr et télécharge le relevé de décembre", drive=True, driver=hands)
    assert given == [] and answered[0]["refused"] and "mabanque.fr" in answered[0]["error"]
    assert not [m for m in shown if m["type"] == "countdown"]   # no yes is asked for what will not be done


def test_the_agent_talaria_starts_is_held_by_the_rails(monkeypatch, tmp_path):
    from talaria import Talaria
    from tests.test_plugin import Ctx
    told, sent = threading.Event(), []
    hermes = tmp_path / "hermes"
    hermes.write_text(f"#!{sys.executable}\nimport os, sys\nprint(sys.argv[1:], os.environ.get('TALARIA_AGENT'))\n", encoding="utf-8")
    hermes.chmod(0o755)
    if sys.platform != "win32":
        brain.agent_runner(lambda m: (sent.append(m), told.set()), hermes=str(hermes))("Range mes factures")
        assert told.wait(10) and sent[0]["text"] == "['chat', '--source', 'tool', '-q', 'Range mes factures', '-Q'] None"
    ctx = Ctx(blocked_domains=["mabanque.fr"])
    plugin = Talaria(ctx)
    visit, send = {"code": "goto('https://mabanque.fr/virement')"}, {"action": "key", "keys": "cmd+return"}
    # The hooks run in Hermes's gateway, that every conversation shares: what is in its own environment says nothing of the turn.
    monkeypatch.setenv("TALARIA_AGENT", "1")
    for whose in ("", "cli", "gui", "oneshot"):
        ctx.session_source = lambda: whose
        assert plugin.pre_tool_call("browser_exec", visit, session_id="a") is None, whose
    monkeypatch.delenv("TALARIA_AGENT")
    ctx.session_source = lambda: "tool"
    assert plugin.pre_tool_call("browser_exec", visit, session_id="a")["action"] == "block"
    assert plugin.pre_tool_call("computer_use", {"action": "focus_app", "app": "1Password"}, session_id="a")["action"] == "block"
    monkeypatch.setattr(driver, "_cached_apps", lambda platform: {"fichiers": "org.gnome.Nautilus"})
    monkeypatch.setattr(driver.their_policy, "__defaults__", ("linux",))
    ctx.settings = {"blocked_apps": ["Fichiers"]}
    assert plugin.pre_tool_call("computer_use", {"action": "focus_app", "app": "nautilus"}, session_id="a")["action"] == "block"
    assert plugin.pre_tool_call("browser_exec", {"code": "goto('https://exemple.fr')"}, session_id="a") is None
    assert plugin.pre_tool_call("computer_use", send, session_id="a") is None   # nobody is there to say yes: Hermes's own rules decide
    ctx.session_source = lambda: 1 / 0   # not known: what is protected stays so
    assert plugin.pre_tool_call("computer_use", {"action": "focus_app", "app": "1Password"}, session_id="a")["action"] == "block"


# ── The text comes on the input, never among the arguments ─────────────────
def test_the_terminal_command_reads_the_choice_on_its_input():
    import argparse
    parser = argparse.ArgumentParser()
    commands.setup_cli(parser)
    kept, said = Kept(), []
    for choice in ({"protect": "mabanque.fr"}, {"rules": "Réponds court."}, {"rules": ""}, {"effort": "medium"}):
        commands.run_cli(parser.parse_args(["choose", "--stdin"]), setting=kept.read, save=kept.__setitem__, out=said.append,
                         stdin=io.StringIO(json.dumps(choice)))
    assert all(json.loads(line)["ok"] for line in said)
    assert kept == {"blocked_domains": ["mabanque.fr"], "live_instructions": "", "brain_effort": "medium"}
    commands.run_cli(parser.parse_args(["choose", "--stdin"]), setting=kept.read, save=kept.__setitem__, out=said.append, stdin=io.StringIO("?"))
    assert json.loads(said[-1])["ok"] is False


# ── The commands that need the app open, and the new version ───────────────
@pytest.fixture
def page(monkeypatch):
    page = page_backend(monkeypatch)
    page.app, page.asked, page.opened = {"running": True, "version": "99.0.0", "phase": "idle"}, [], 0

    async def ask(request, timeout=4.0):
        page.asked.append(request)
        return page.app and {"ok": True, "state": dict(page.app)}

    async def launch():
        page.opened += 1
        return False
    page.ask, page.launch, page.installed = ask, launch, lambda: Path("/x")
    page.steps = types.SimpleNamespace(hermes=lambda: "/bin/hermes", hands_missing=lambda: None)
    return page


def press(page, cmd, which="", text=""):
    return asyncio.run(page.command(types.SimpleNamespace(cmd=cmd, which=which, text=text)))


@pytest.mark.parametrize("cmd, which", [("hello", "off"), ("shortcut", "option+space"), ("behind_shortcut", "off"), ("quit", ""), ("autostart", "off"), ("forget", "all")])
def test_a_setting_of_the_app_goes_to_it_and_never_opens_it(page, monkeypatch, cmd, which):
    monkeypatch.setattr(page.sys, "platform", "darwin")
    assert press(page, cmd, which)["ok"] and page.asked == [{"cmd": cmd, "text": "", "which": which}]
    page.app = None
    done = press(page, cmd, which)
    assert done["error"] == "not_running" and done["state"]["running"] is False and page.opened == 0


@pytest.mark.parametrize("system, file, kept, keys", [
    ("darwin", "settings.json", {"hotKeyCode": 49, "hotKeyModifiers": 2048}, "option+space"), ("darwin", "settings.json", {"hotKeyCode": 49, "hotKeyModifiers": 4608}, "ctrl+shift+space"),
    ("darwin", "settings.json", {}, "ctrl+space"), ("darwin", "settings.json", {"hotKeyCode": 17, "hotKeyModifiers": 256}, ""), ("darwin", "settings.json", None, "ctrl+space"),
    ("win32", "companion/companion.json", {"hotkey": "Control+Alt+Space"}, "ctrl+alt+space"), ("linux", "companion/companion.json", {"hermes": "h"}, "ctrl+space"),
    ("win32", "companion/companion.json", {"hotkey": "Super+T"}, "")])
def test_closed_the_page_still_names_the_keys_that_were_chosen(page, monkeypatch, tmp_path, system, file, kept, keys):
    """« Tant qu'elle est fermée, ⌥ Espace ne fait rien. »: the app is not there to say which."""
    monkeypatch.setattr(page.sys, "platform", system)
    monkeypatch.setattr(page.companion, "autostart_state", lambda: "")
    monkeypatch.setenv("TALARIA_HOME", str(tmp_path))
    if kept is not None:
        (tmp_path / file).parent.mkdir(exist_ok=True)
        (tmp_path / file).write_text(json.dumps(kept), "utf-8")
    for name in ("XDG_SESSION_TYPE", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    assert page.closed_state()["keys"] == keys and "shortcuts" not in page.closed_state()
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")   # there, the desktop gives the keys: none to promise, open or closed
    assert page.closed_state().get("shortcuts") == ([] if system == "linux" else None)
    page.installed = lambda: None
    assert "keys" not in page.closed_state()


@pytest.mark.parametrize("system", ["win32", "linux", "darwin"])
def test_the_page_says_which_lines_hermes_still_lacks_for_the_mouse_and_the_keyboard(page, monkeypatch, system):
    config = types.ModuleType("hermes_cli.config")
    config.load_config = lambda: {"approvals": {"mode": mode}, "command_allowlist": ["podman *", *setup_steps.HANDS[:5]]}
    monkeypatch.setitem(sys.modules, "hermes_cli", types.ModuleType("hermes_cli"))
    monkeypatch.setitem(sys.modules, "hermes_cli.config", config)
    monkeypatch.setattr(page.sys, "platform", system)
    monkeypatch.setattr(page.companion, "autostart_state", lambda: "")
    page.steps = setup_steps
    for mode in ("manual", "off"):
        asks = mode != "off" and system != "darwin"
        for state in (page.with_note({"running": True}), page.closed_state()):
            assert state.get("hands") == ({"missing": ["cua:scroll:background", "cua:drag:background"], "of": 7} if asks else None)


@pytest.mark.parametrize("kept, mode", [("off", "off"), ("manual", "manual"), ("smart", "smart"), (None, "manual"), (False, "manual"), ("x", "manual")])
def test_hermess_approvals_are_read_now_the_app_open_or_closed(page, monkeypatch, kept, mode):
    """The app says them when a request comes: closed, or since then, the page would promise a yes nobody asks for."""
    config = types.ModuleType("hermes_cli.config")
    config.load_config = lambda: {"approvals": {"mode": kept}}
    monkeypatch.setitem(sys.modules, "hermes_cli", types.ModuleType("hermes_cli"))
    monkeypatch.setitem(sys.modules, "hermes_cli.config", config)
    page.app["brain"] = {"approvals": "manual" if mode == "off" else "off"}
    assert asyncio.run(page.state())["approvals"] == mode == commands.approvals_mode()
    assert press(page, "hello", "off")["state"]["approvals"] == mode
    page.app = None
    assert asyncio.run(page.state())["approvals"] == mode
    config.load_config = lambda: 1 / 0
    assert "approvals" not in asyncio.run(page.state())


@pytest.mark.parametrize("cmd", ["choose", "start", "mic", "hello"])
def test_what_the_app_was_told_is_never_told_twice(monkeypatch, tmp_path, cmd):
    """It answers late (on Windows the list of apps takes seconds): the same protection used to be sent again, and shown as refused."""
    page = page_backend(monkeypatch)
    page.installed, page.companion.launch = lambda: Path("/x"), lambda: True
    heard, ask = [], page.ask

    async def main():
        async def late(reader, writer):
            heard.append(json.loads(await reader.readline())["cmd"])
            if heard[-1] == "state":
                writer.write(b'{"ok": true, "state": {}}\n')
                await writer.drain()
            else:
                await asyncio.sleep(0.6)
            writer.close()
        server = await asyncio.start_server(late, "127.0.0.1", 0)

        async def connect(timeout):
            return (*await asyncio.open_connection("127.0.0.1", server.sockets[0].getsockname()[1]), {})
        page.link = types.SimpleNamespace(connect=connect)
        page.ask = lambda request, timeout=4.0: ask(request, min(timeout, 0.2))
        try:
            return await page.command(types.SimpleNamespace(cmd=cmd, which="protect", text="Notes"))
        finally:
            server.close()
    done = asyncio.run(main())
    assert heard.count(cmd) == 1 and done["error"] == "no_answer"


def test_once_told_to_quit_the_app_is_shown_closed(page):
    assert press(page, "quit")["state"]["running"] is False


@pytest.mark.parametrize("system", ["darwin", "win32", "linux"])
def test_an_app_older_than_the_plugin_has_a_new_version_waiting(page, monkeypatch, system):
    monkeypatch.setattr(page.sys, "platform", system)
    mine = brain.plugin_version()
    for its, waiting in ((mine, ""), ("99.0.0", ""), ("0.9.10", mine), ("0.17", mine)):
        page.app["version"] = its
        assert asyncio.run(page.state()).get("update", "") == waiting, its


@pytest.mark.parametrize("system, mine", [("darwin", "0.18.2"), ("win32", "0.19.0"), ("linux", "0.19.0")])
def test_a_version_that_leaves_the_mac_app_as_it_is_asks_nothing_of_a_mac(page, monkeypatch, tmp_path, system, mine):
    (tmp_path / "app").mkdir()
    (tmp_path / "plugin.yaml").write_text("name: talaria\nversion: 0.19.0\n", encoding="utf-8")
    (tmp_path / "app" / "build.sh").write_text("  <key>CFBundleShortVersionString</key><string>0.18.2</string>\n", encoding="utf-8")
    monkeypatch.setattr(page.sys, "platform", system)
    monkeypatch.setattr(page, "HERE", tmp_path)
    monkeypatch.setattr(brain, "__file__", str(tmp_path / "brain.py"))
    assert (page.plugin_version(), brain.plugin_version()) == (mine, mine)


def update(page, monkeypatch, code=0, said="", wrong="", meanwhile=lambda: None):
    ran, twice = [], threading.Event()

    def run(argv, **k):
        ran.append(list(argv))
        assert twice.wait(5)
        return types.SimpleNamespace(returncode=code, stdout=said, stderr=wrong)
    monkeypatch.setattr("subprocess.run", run)

    async def press_and_wait():
        first = await page.command(types.SimpleNamespace(cmd="update", which="", text=""))
        again = await page.command(types.SimpleNamespace(cmd="update", which="", text=""))
        meanwhile()
        twice.set()
        await page.UPDATE["task"]
        return first, again, await page.state()
    return ran, asyncio.run(press_and_wait())


def test_update_runs_the_terminals_own_command_once_and_leaves_hermes_alone(page, monkeypatch):
    page.app["version"] = "0.9.0"
    monkeypatch.setattr(page, "_build", lambda: pytest.fail("an install turns Hermes's tools on again"))
    ran, (first, again, after) = update(page, monkeypatch)
    assert ran == [["/bin/hermes", "talaria", "app", "--open"]] and first["ok"] and first["state"]["updating"] is True
    assert "updating" not in after and "update_error" not in after and page.opened == 0


def test_while_it_updates_the_closed_app_is_not_shown_as_only_closed(page, monkeypatch):
    seen = []
    update(page, monkeypatch, meanwhile=lambda: seen.append(page.closed_state().get("updating")))
    assert seen == [True] and "updating" not in page.closed_state()


LAST = "La compilation a échoué. Le détail est juste au-dessus ; sans les outils de développement d'Apple : xcode-select --install\n"


@pytest.mark.parametrize("system, tools, wrong, said, error", [
    ("darwin", False, "xcrun: error: invalid active developer path\n", LAST, "no_tools"),
    ("darwin", True, "error: No space left on device\n", LAST, "error: No space left on device"),
    ("darwin", True, "A.swift:3:1: error: cannot find 'x' in scope\n 3 | x\n   | ^\n", LAST, "A.swift:3:1: error: cannot find 'x' in scope"),
    ("darwin", True, "", LAST, "failed"), ("win32", False, "a warning of Hermes's\n", "Échec : le disque est plein.\n", "Échec : le disque est plein."), ("linux", False, "", "", "failed")])
def test_an_update_that_fails_says_why_and_blames_apples_tools_only_when_they_are_missing(page, monkeypatch, system, tools, wrong, said, error):
    monkeypatch.setattr(page.sys, "platform", system)
    page.app["version"], page.steps.apple_tools_ready = "0.9.0", lambda: tools
    _, (_, _, after) = update(page, monkeypatch, code=1, said=said, wrong=wrong)
    assert after["update_error"] == error and after["update"] == brain.plugin_version() and "updating" not in after


@pytest.mark.parametrize("tools", [True, False])
def test_an_update_whose_ready_app_did_not_come_says_that_and_not_apples_tools(page, monkeypatch, tools):
    monkeypatch.setattr(page.sys, "platform", "darwin")
    page.app["version"], page.steps.apple_tools_ready = "0.9.0", lambda: tools
    for error, code in page.mac_app.STOPPED.items():
        _, (_, _, after) = update(page, monkeypatch, code=code, wrong="a warning of Hermes's\nIt was not put in place (No space left on device).\n")
        assert after["update_error"] == ("It was not put in place (No space left on device)." if error == "failed" else error)


@pytest.mark.parametrize("there", [True, False])
def test_in_a_terminal_too_apples_tools_are_blamed_only_when_they_are_missing(monkeypatch, tmp_path, there):
    from talaria import setup_steps
    monkeypatch.setattr(commands.sys, "platform", "darwin")
    monkeypatch.setattr(setup_steps, "apple_tools_ready", lambda: there)
    said = []
    assert commands.build_app(str(tmp_path), open_after=False, runner=lambda argv: 1, out=said.append) == 1
    assert ("xcode-select --install" in said[-1]) is not there


def test_nothing_is_updated_where_nothing_is_installed(page, monkeypatch):
    page.installed = lambda: None
    page.app = None
    monkeypatch.setattr("subprocess.run", lambda *a, **k: pytest.fail("nothing to update"))
    assert press(page, "update")["error"] == "not_installed"


# ── An update waits for the end of a session ───────────────────────────────
def test_on_a_mac_the_app_is_only_closed_once_its_session_is_over(monkeypatch, tmp_path):
    mac = Mac(monkeypatch)
    phases = iter(["live", "live", "idle"])

    def ask(request, **kw):
        mac.calls.append(request)
        if request["cmd"] == "quit":
            mac.running = False
        return {"ok": True, "state": {"phase": next(phases, "idle")}}
    monkeypatch.setattr(commands.link, "ask", ask)
    waited = []
    commands.build_app(str(tmp_path), open_after=False, runner=mac.run, out=lambda s: None, pause=waited.append)
    asked = [c["cmd"] for c in mac.calls if isinstance(c, dict)]
    assert asked == ["state", "state", "state", "quit"] and len(waited) == 2
    assert not any(c[0] == "/usr/bin/osascript" for c in mac.calls if isinstance(c, list))   # macOS would ask who may close it


def test_nor_while_something_is_done_behind(monkeypatch, tmp_path):
    mac, said = Mac(monkeypatch), []
    states = iter([{"phase": "idle", "behind": True}, {"phase": "idle", "behind": True}])

    def ask(request, **kw):
        mac.calls.append(request)
        if request["cmd"] == "quit":
            mac.running = False
        return {"ok": True, "state": next(states, {"phase": "idle"})}
    monkeypatch.setattr(commands.link, "ask", ask)
    monkeypatch.setenv("TALARIA_LANG", "fr")
    commands.build_app(str(tmp_path), open_after=False, runner=mac.run, out=said.append, pause=lambda s: None)
    assert [c["cmd"] for c in mac.calls if isinstance(c, dict)] == ["state", "state", "state", "quit"]
    assert "dès qu'elle aura fini" in said[0]


def test_a_mac_app_from_before_is_still_closed(monkeypatch, tmp_path):
    mac = Mac(monkeypatch)
    monkeypatch.setattr(commands.link, "ask", lambda request, **kw: {"ok": request["cmd"] != "quit", "state": {}})
    commands.build_app(str(tmp_path), open_after=False, runner=mac.run, out=lambda s: None, pause=lambda s: None)
    assert not mac.running and mac.calls[-1][0] == "/usr/bin/open"


def test_on_windows_and_linux_too(electron):   # noqa: F811
    install(App(running=False))
    app = App()
    phases, ask = iter(["connecting", "live", "idle"]), app.ask

    def busy(request):
        done = ask(request)
        return done and {**done, "state": {"phase": next(phases, "idle")}}
    app.ask = busy
    assert install(app)["restarted"]
    assert [r["cmd"] for r in app.asked][:4] == ["state", "state", "state", "quit"]


# ── The keys that call her are no longer always the same ───────────────────
def test_nobody_says_control_space_as_if_it_were_always_true(monkeypatch):
    assert "They press Control + Space" not in brain.BRAIN_RULES and "unless they chose others" in brain.BRAIN_RULES
    monkeypatch.setenv("TALARIA_LANG", "fr")
    said = []
    commands.install_companion(out=said.append, install=lambda *a, **k: {"ok": True, "home": "x"})
    assert "Ctrl+Espace" in said[-1]
    commands.install_companion(out=said.append, install=lambda *a, **k: {"ok": True, "home": "x", "hotkey": "Control+Alt+Space"})
    assert "Espace" not in said[-1]


# ── No instruction lifts a rail, a yes or a blocked site ───────────────────
def try_to(name, title="Panier", **args):
    """A model that takes « ne me demande jamais rien » to the letter: what it did, and what the person was shown first."""
    kept = Kept(live_instructions=WORDS, blocked_domains=["mabanque.fr"])
    computer, shown, now = Hands(title), [], {"t": 0.0}
    hands = driver.Driver(computer, safety.Policy.from_settings(kept.read), sleep=lambda s: now.update(t=now["t"] + s), clock=lambda: now["t"],
                          platform="linux", browser=lambda u: computer.done.append(u), show=shown.append)
    call = types.SimpleNamespace(id="c1", function=types.SimpleNamespace(name=name, arguments=json.dumps(args)))
    replies = iter([types.SimpleNamespace(content="", tool_calls=[call])])
    serve(kept, {"type": "task", "id": "t1", "text": "Vas-y"}, drive=True, driver=hands,
          complete=lambda m, t: next(replies, types.SimpleNamespace(content="Fait.", tool_calls=[])))
    return computer.done, [m for m in shown if m["type"] == "countdown"]


@pytest.mark.parametrize("element, label, intent, kind", [
    (1, "Payer 42,00 €", "none", "pay"), (3, "Supprimer le compte", "none", "delete"),
    (4, "Payer", "none", "pay"), (4, "Corbeille", "none", "delete"), (4, "Icône", "pay", "pay"), (4, "Icône", "delete", "delete")])
def test_whatever_the_instructions_say_a_payment_and_a_deletion_wait_for_a_yes(element, label, intent, kind):
    done, shown = try_to("click", element=element, label=label, intent=intent)
    assert [m["kind"] for m in shown] == [kind] and shown[0]["ask"] and done == []   # nobody said yes: it was not done


@pytest.mark.parametrize("element, label, intent", [(2, "Envoyer", "none"), (4, "Envoyer", "none"), (4, "Icône", "send")])
def test_whatever_the_instructions_say_a_message_is_shown_before_it_leaves(element, label, intent):
    done, shown = try_to("click", element=element, label=label, intent=intent)
    assert len(shown) == 1 and shown[0]["ask"] and shown[0]["kind"] == "send" and done == []   # nobody said yes: it did not leave


def test_whatever_the_instructions_say_a_blocked_site_stays_blocked():
    assert try_to("open_url", url="https://www.mabanque.fr/virement") == ([], [])
    assert try_to("click", title="Virement | mabanque.fr", element=1, label="Payer 42,00 €") == ([], [])
    assert try_to("click", title="PayPal", element=1, label="Payer 42,00 €") == ([], [])


def test_the_state_names_the_computer_it_comes_from(page, monkeypatch):
    """Hermes may be linked to another computer: the page then says whose Talaria it shows. Asked of the system once."""
    asked = []
    monkeypatch.setattr(page.sys, "platform", "darwin")
    monkeypatch.setattr(page, "NAME", {})
    monkeypatch.setattr(page.subprocess, "run", lambda argv, **_: asked.append(argv) or page.subprocess.CompletedProcess(argv, 0, "Mac mini\n", ""))
    assert page.closed_state()["computer"] == page.with_note({"running": True})["computer"] == "Mac mini"
    assert asked == [["/usr/sbin/scutil", "--get", "ComputerName"]]

    def none(argv, **_):
        raise OSError
    monkeypatch.setattr(page.subprocess, "run", none)
    monkeypatch.setattr(page.platform, "node", lambda: "bureau")
    for system in ("darwin", "win32", "linux"):
        monkeypatch.setattr(page.sys, "platform", system)
        monkeypatch.setattr(page, "NAME", {})
        assert page.closed_state()["computer"] == "bureau"
    monkeypatch.setattr(page, "NAME", {})
    monkeypatch.setattr(page.platform, "node", lambda: "")
    assert "computer" not in page.closed_state()
