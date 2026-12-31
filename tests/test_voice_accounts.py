"""The voice: through what Hermes offers to plugins, on the person's key. On their Nous account: test_nous_voice.py."""
import ast
import json
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
import yaml

from talaria import brain, commands, live_rtc
from tests.hermes_voice import KEY, Hermes

ROOT = Path(__file__).resolve().parent.parent
LANGS = ("fr", "en", "es", "de")
OFFER = "v=0\r\noffer\r\n"


def call(online=True, rules=True, **settings):
    return live_rtc.exchange(OFFER, lambda key, default: settings.get(key, default), rules=rules, online=lambda: online)


# ── Only what Hermes offers ────────────────────────────────────────────────
def hermes_modules(file):
    """What a file takes from Hermes: each module and name, and what it calls on them."""
    ours, found = set(), []
    tree = ast.parse(file.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and not node.level and node.module.split(".")[0] in ("agent", "hermes_cli", "speech", "tools"):
            ours |= {alias.asname or alias.name for alias in node.names}
            found += [f"{node.module}.{alias.name}" for alias in node.names]
        elif isinstance(node, ast.Import):
            names = [alias.name for alias in node.names if alias.name.split(".")[0] in ("agent", "hermes_cli", "speech", "tools")]
            ours |= {name.split(".")[0] for name in names}
            found += names
    return found + [f"{node.value.id}.{node.attr}" for node in ast.walk(tree)
                    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in ours]


@pytest.mark.parametrize("name", ("live.py", "live_rtc.py", "nous_voice.py"))
def test_the_voice_calls_no_private_function_of_hermes(name):
    if (file := ROOT / "talaria" / name).exists():
        found = hermes_modules(file)
        assert found and not [name for name in found if any(part.startswith("_") for part in name.split("."))]


def test_the_voice_of_hermes_is_used_in_one_file_that_can_be_taken_out():
    """Hermes offers plugins no way to its live voice on the Nous account: without that file, nothing else asks for one."""
    users = {file.name for file in (ROOT / "talaria").rglob("*.py") if any(name.startswith("speech.voice") for name in hermes_modules(file))}
    choices = yaml.safe_load((ROOT / "talaria" / "plugin.yaml").read_text(encoding="utf-8"))["config_schema"]["rtc_auth"]["choices"]
    there = (ROOT / "talaria" / "nous_voice.py").exists()
    assert users == ({"nous_voice.py"} if there else set()) and ("nous" in choices) is ("auto" in choices) is there


def test_talaria_s_rules_are_not_said_twice_on_a_key(monkeypatch):
    hermes = Hermes(monkeypatch, keys={"OPENAI_API_KEY": "sk-one"})
    done = call(rtc_auth="api_key", live_instructions="Réponds court.")
    assert "instructions" not in done and "release_id" not in done
    assert "Réponds court." in hermes.sent[0].session["instructions"] and live_rtc.VOICE_INSTRUCTIONS in hermes.sent[0].session["instructions"]


def test_the_plugin_says_it_uses_the_nous_sign_in():
    """For the model and its quota too."""
    assert yaml.safe_load((ROOT / "talaria" / "plugin.yaml").read_text(encoding="utf-8"))["requires_auth"] == ["nous"]


@pytest.mark.parametrize("lang, words", (("fr", "mets Hermes à jour"), ("en", "update Hermes"), ("es", "actualiza Hermes"), ("de", "aktualisiere Hermes")))
def test_a_hermes_too_old_asks_for_its_update(monkeypatch, lang, words):
    monkeypatch.setenv("TALARIA_LANG", lang)
    Hermes(monkeypatch, keys={"OPENAI_API_KEY": "sk-one"})
    monkeypatch.setitem(sys.modules, "hermes_cli.urllib_security", None)
    assert words in call(rtc_auth="api_key")["error"]


# ── On the user's OpenAI key ───────────────────────────────────────────────
def test_the_key_is_talaria_s_own_then_the_one_kept_for_the_voice_then_the_other(monkeypatch):
    hermes = Hermes(monkeypatch, source=KEY, keys={"OPENAI_API_KEY": "sk-one"})
    done = call(rtc_auth="api_key", rtc_voice="quartz")
    hermes.keys["VOICE_TOOLS_OPENAI_KEY"] = "sk-voice"   # kept while this process runs: there at the next call
    call(rtc_auth="api_key")
    hermes.keys["TALARIA_OPENAI_API_KEY"] = "sk-talaria"
    call(rtc_auth="api_key")
    assert done["ok"] and [s.key for s in hermes.sent] == ["sk-one", "sk-voice", "sk-talaria"] and not hermes.asked
    assert hermes.sent[0].url == "https://api.openai.com/v1/live/sessions"
    assert hermes.sent[0].session["audio"]["output"]["voice"] == "quartz" and hermes.sent[0].session["model"] == "gpt-live-1.2"


@pytest.mark.parametrize("lang, where", zip(LANGS, ("Paramètres", "Settings", "Configuración", "Einstellungen")))
def test_without_a_key_for_the_voice_it_says_which_and_where_to_put_it(monkeypatch, lang, where):
    """Hermes may well have one elsewhere (« hermes auth add openai-api »): `get_secret` does not see it."""
    monkeypatch.setenv("TALARIA_LANG", lang)
    Hermes(monkeypatch, source=KEY, nous=False)
    for auth in ("api_key", "auto"):
        said = call(rtc_auth=auth)["error"]
        assert f"{where} → Plugins → Talaria" in said and "OpenAI" in said and "Gemini" in said


def test_a_gemini_key_kept_since_the_app_learnt_the_voice_sends_it_there(monkeypatch):
    """The app opens GPT-Live, as this process said when it started, days ago on Windows and Linux."""
    hermes, app = Hermes(monkeypatch, keys={"VOICE_TOOLS_OPENAI_KEY": "sk-one"}), App()   # on the Nous account, or on that key without nous_voice.py
    assert app.told[0]["engine"] == "gpt-live"
    hermes.keys["TALARIA_GEMINI_API_KEY"] = "AIza-new"
    app.say(type="rtc", sdp=OFFER, rules=True)
    app.until(app.answers)
    assert app.answers() == [{"type": "rtc", "ok": False, "engine": "gemini"}] and not hermes.asked
    app.say(type="quit")
    assert app.over.wait(5)


@pytest.mark.parametrize("section, keys, goes", (
    ({"base_url": "https://voice.example/v1/"}, {"OPENAI_API_KEY": "sk-one"}, True),
    ({"base_url": "https://voice.example/v1", "api_key": "sk-theirs"}, {"OPENAI_API_KEY": "sk-one"}, False),
    ({"base_url": "https://voice.example/v1", "api_key": "sk-theirs"}, {}, False),
    ({"api_key": "sk-theirs"}, {"OPENAI_API_KEY": "sk-one"}, False),   # another key would be billed than the one Hermes uses
    ({"base_url": "https://voice.example/v1", "api_key": "sk-theirs"}, {"VOICE_TOOLS_OPENAI_KEY": "sk-theirs", "OPENAI_API_KEY": "sk-one"}, True)))
@pytest.mark.parametrize("lang", LANGS)
def test_a_key_goes_only_to_its_own_address(monkeypatch, lang, section, keys, goes):
    monkeypatch.setenv("TALARIA_LANG", lang)
    hermes = Hermes(monkeypatch, config={"voice": {"gpt_live": section}}, keys=keys)
    said = call(rtc_auth="api_key")
    assert said["ok"] is goes and [s.url for s in hermes.sent] == (["https://voice.example/v1/live/sessions"] if goes else [])
    if not goes:
        assert "VOICE_TOOLS_OPENAI_KEY" in said["error"] and "config.yaml" in said["error"] and "sk-" not in json.dumps(said)


class App:
    """The app's side of `hermes talaria brain`, in this process."""

    def __init__(self, broken=False, complete=None, settings={}):
        self.lines, self.told, self.broken = queue.Queue(), [], broken
        self.over = threading.Event()

        def go():
            try:
                brain.serve(lambda key, default: settings.get(key, default), stdin=iter(self.lines.get, None), stdout=self, complete=complete)
            except BrokenPipeError:
                pass
            self.over.set()
        threading.Thread(target=go, daemon=True).start()
        self.until(lambda: any(m["type"] == "ready" for m in self.told))

    def write(self, line):
        if self.broken and '"ready"' not in line:
            raise BrokenPipeError
        self.told.append(json.loads(line))

    def flush(self): pass

    def say(self, **message):
        self.lines.put(json.dumps(message))

    def leave(self):
        self.lines.put(None)

    def answers(self):
        return [m for m in self.told if m["type"] == "rtc"]

    @staticmethod
    def until(test, seconds=5):
        limit = time.monotonic() + seconds
        while not test():
            assert time.monotonic() < limit
            time.sleep(0.005)


def test_no_command_opens_a_session_that_nothing_could_close():
    import argparse
    parser = argparse.ArgumentParser()
    commands.setup_cli(parser)
    for argv in (["rtc"], ["rtc-close", "live_1"]):
        with pytest.raises(SystemExit):
            parser.parse_args(argv)


# ── With nous_voice.py taken out ───────────────────────────────────────────
def test_talaria_starts_without_the_voice_on_the_nous_account():
    code = ("import sys; sys.path.insert(0, sys.argv[1]); sys.modules['talaria.nous_voice'] = None\n"
            "from talaria import brain, commands, live_rtc; assert live_rtc.nous_voice is None")
    subprocess.run([sys.executable, "-c", code, str(ROOT)], check=True)


@pytest.mark.parametrize("lang, where", zip(LANGS, ("Paramètres", "Settings", "Configuración", "Einstellungen")))
def test_without_it_the_app_hears_which_key_gives_the_voice_and_the_brain_goes_on(monkeypatch, lang, where):
    monkeypatch.setenv("TALARIA_LANG", lang)
    monkeypatch.setattr(live_rtc, "nous_voice", None)
    hermes, app = Hermes(monkeypatch), App(complete=lambda *a, **k: NS(content="Vingt heures.", tool_calls=[]),
                                             settings={"live_engine": "gpt-live"})   # signed in to Nous all the same
    app.say(type="rtc", sdp=OFFER, rules=True)
    app.until(app.answers)
    said = app.answers()[0]["error"]
    assert f"{where} → Plugins → Talaria" in said and "OpenAI" in said and "Gemini" in said and "Nous" not in said and not hermes.asked
    app.say(type="task", id="t1", text="Quelle heure est-il à Tokyo ?")
    app.until(lambda: any(m["type"] == "done" for m in app.told))
    app.say(type="quit")
    assert app.over.wait(5)


def test_without_it_a_key_opens_the_voice_as_before(monkeypatch):
    monkeypatch.setattr(live_rtc, "nous_voice", None)
    hermes = Hermes(monkeypatch, keys={"OPENAI_API_KEY": "sk-one"})
    assert not call()["ok"] and not call(rtc_auth="nous")["ok"] and not hermes.sent   # kept from before, that is no choice of this key
    assert call(rtc_auth="api_key")["ok"] and call(rtc_auth="auto")["ok"]
    hermes.keys["TALARIA_OPENAI_API_KEY"] = "sk-talaria"
    assert call()["ok"] and [s.key for s in hermes.sent] == ["sk-one", "sk-one", "sk-talaria"]


def test_without_it_the_page_offers_the_voices_and_a_gemini_key_is_enough(monkeypatch):
    monkeypatch.setattr(live_rtc, "nous_voice", None)
    hermes = Hermes(monkeypatch)
    read = lambda key, default: default
    now = commands.choices(lambda key, default: "gpt-live" if key == "live_engine" else default)
    assert now["engine"] == "gpt-live" and "cedar" in now["voices"] and "marin" in now["voices"]
    assert commands.choices(read)["engine"] == "turns"
    hermes.keys["GEMINI_API_KEY"] = "AIza-1"
    assert commands.choices(read)["engine"] == "gemini"


def test_an_account_signed_out_since_the_app_learnt_the_voice_leaves_turn_by_turn(monkeypatch):
    hermes, app = Hermes(monkeypatch), App()
    hermes.nous = False
    app.say(type="rtc", sdp=OFFER, rules=True)
    app.until(app.answers)
    assert app.answers() == [{"type": "rtc", "ok": False, "engine": "turns"}] and not hermes.asked
    app.say(type="quit")
    assert app.over.wait(5)
