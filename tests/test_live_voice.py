"""Gemini Live: the Mac's voice acts itself; on Windows and Linux it hands each task to Talaria's brain."""
import http.server
import io
import os
import sys
import threading
import types
import urllib.error

import pytest

from talaria import commands, live, live_rtc
from tests.hermes_voice import Hermes, Secrets


def names(setup):
    return [d["name"] for d in setup["tools"][0]["functionDeclarations"]]


def test_on_the_mac_the_voice_has_hands():
    setup = live.build_setup()
    assert "click" in names(setup) and "do" not in names(setup)


def test_on_windows_and_linux_the_voice_hands_tasks_to_the_brain():
    setup = live.build_setup(hands="brain")
    assert names(setup) == ["do", "stop"]
    text = setup["systemInstruction"]["parts"][0]["text"]
    assert "call `do`" in text and "{language}" not in text


def test_the_companion_asks_for_a_token_with_brain_hands():
    seen = {}

    def mint(**kwargs):
        seen.update(kwargs)
        return {"ok": True, "token": "t"}

    settings = {"live_engine": "gemini"}
    result = commands.token_payload(lambda k, d: settings.get(k, d), hands="brain", mint=mint)
    assert result["engine"] == "gemini" and seen["hands"] == "brain"
    commands.token_payload(lambda k, d: settings.get(k, d), mint=mint)
    assert seen["hands"] == "app"


def test_the_mac_app_gets_hermes_s_approvals_with_each_session(monkeypatch):
    monkeypatch.setattr(commands, "approvals_mode", lambda: "manual")
    for engine in ("gemini", "gpt-live"):
        payload = commands.token_payload(lambda k, d: engine if k == "live_engine" else d, mint=lambda **kw: {"ok": True, "token": "t"})
        assert payload["approvals"] == "manual", engine


def test_the_mac_s_voice_says_nothing_of_the_sound_it_hands_over():
    said = live_rtc.build_session()["instructions"]
    assert "For the sound or the music: hand it over and say nothing at all, unless the backend gives you a sentence." in said


# ── The user's keys ──────────────────────────────────────────────────────────

@pytest.fixture
def moved(monkeypatch):
    """A service that answers "I moved" and the other address it names, with what each of them received."""
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    got = {"service": [], "elsewhere": []}

    def serve(name, answer):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                got[name].append({key.lower(): value for key, value in self.headers.items()})
                answer(self)
            do_GET = do_POST

            def log_message(self, *_):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_port}"

    def fine(handler):
        handler.send_response(200)
        handler.end_headers()
        handler.wfile.write(b'{"ok": true}')

    def gone(handler):
        handler.send_response(302)
        handler.send_header("Location", elsewhere + "/collect")
        handler.end_headers()
    servers = []
    elsewhere = serve("elsewhere", fine)
    yield types.SimpleNamespace(url=serve("service", gone), got=got)
    for server in servers:
        server.shutdown()
        server.server_close()


def test_a_key_never_follows_a_redirect_to_another_address(moved):
    with pytest.raises(urllib.error.HTTPError):
        live._post(moved.url, "AIza-fictitious-key-0000", {})
    assert len(moved.got["service"]) == 1 and moved.got["elsewhere"] == []


def test_inside_hermes_a_key_leaves_by_hermes_s_own_way_with_its_proxy_and_certificates(monkeypatch):
    sent = []
    security = types.ModuleType("hermes_cli.urllib_security")
    security.open_credentialed_url = lambda request, *, timeout: sent.append(request.full_url) or io.BytesIO(b'{"ok": true}')
    monkeypatch.setitem(sys.modules, "hermes_cli", types.ModuleType("hermes_cli"))
    monkeypatch.setitem(sys.modules, "hermes_cli.urllib_security", security)
    assert live._post("https://service.example", "AIza-fictitious-key-0000", {}) == {"ok": True} and len(sent) == 1


def test_the_gemini_key_is_the_one_hermes_gives_never_another_profile_s(monkeypatch):
    """A gateway that serves several profiles has the first one's keys in its environment."""
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-another-profile-0000")
    Secrets(monkeypatch, {})   # this profile has none
    assert live.resolve_api_key() == ("", "")
    monkeypatch.setitem(sys.modules, "agent.secret_scope", None)   # nor when Hermes cannot say
    assert live.resolve_api_key() == ("", "")


def test_each_profile_has_its_own_key_and_the_old_file_of_the_computer_is_not_read(monkeypatch, tmp_path):
    old = tmp_path / "gemini.key"
    old.write_text("AIza-of-the-computer-0000", encoding="utf-8")
    monkeypatch.setattr(live, "KEY_FILE", str(old), raising=False)
    Secrets(monkeypatch, {"GOOGLE_API_KEY": "AIza-one-0000"}, home="/nowhere/one")
    assert live.resolve_api_key() == ("AIza-one-0000", "GOOGLE_API_KEY")
    Secrets(monkeypatch, {"GEMINI_API_KEY": "AIza-two-0000"}, home="/nowhere/two")
    assert live.resolve_api_key() == ("AIza-two-0000", "GEMINI_API_KEY")
    Secrets(monkeypatch, {}, home="/nowhere/three")
    assert live.resolve_api_key() == ("", "") and old.exists()


def test_talaria_s_own_key_comes_first_and_one_just_kept_is_seen_at_once(monkeypatch):
    kept = {"GEMINI_API_KEY": "AIza-for-other-work-0000"}
    here = Secrets(monkeypatch, kept)
    before = dict(os.environ)
    assert live.resolve_api_key()[1] == "GEMINI_API_KEY"
    kept["TALARIA_GEMINI_API_KEY"] = "AIza-for-talaria-0000"
    assert live.resolve_api_key() == ("AIza-for-talaria-0000", "TALARIA_GEMINI_API_KEY")
    assert not here.bound and dict(os.environ) == before   # the scope is given back, and this process keeps the keys it had


@pytest.mark.parametrize("lang, where", (("fr", "Paramètres"), ("en", "Settings"), ("es", "Configuración"), ("de", "Einstellungen")))
def test_without_a_gemini_key_it_says_where_to_put_one(monkeypatch, lang, where):
    monkeypatch.setenv("TALARIA_LANG", lang)
    Secrets(monkeypatch, {})
    said = live.mint_token()
    assert not said["ok"] and f"{where} → Plugins → Talaria" in said["error"] and "aistudio.google.com/apikey" in said["error"]


# ── No voice was chosen: the one whose key is there ──────────────────────────
OURS, THEIRS = {"TALARIA_GEMINI_API_KEY": "AIza-1"}, {"GEMINI_API_KEY": "AIza-2"}


@pytest.mark.parametrize("keys, settings, voice", (
    ({}, {}, "turns"), (OURS, {}, "gemini"), (THEIRS, {}, "gemini"), ({"TALARIA_OPENAI_API_KEY": "sk-1"}, {}, "gpt-live"),
    ({"OPENAI_API_KEY": "sk-1"}, {}, "turns"), ({"OPENAI_API_KEY": "sk-1"}, {"rtc_auth": "api_key"}, "gpt-live"),   # a key for Hermes's other work
    ({**OURS, "TALARIA_OPENAI_API_KEY": "sk-1"}, {}, "gpt-live"), ({**THEIRS, "TALARIA_OPENAI_API_KEY": "sk-1"}, {}, "gpt-live"),
    ({**THEIRS, "OPENAI_API_KEY": "sk-1"}, {}, "gemini"), ({**THEIRS, "OPENAI_API_KEY": "sk-1"}, {"rtc_auth": "api_key"}, "gpt-live"),
    (OURS, {"live_engine": "gpt-live"}, "gpt-live"), ({}, {"live_engine": "gemini"}, "gemini"),
    ({"TALARIA_OPENAI_API_KEY": "sk-1"}, {"live_engine": "turns"}, "turns")))
@pytest.mark.parametrize("in_catalogue", (False, True))   # there, without nous_voice.py
def test_the_voice_nobody_chose_is_the_one_whose_key_is_there(monkeypatch, keys, settings, voice, in_catalogue):
    Hermes(monkeypatch, source=None, nous=False, keys=keys)
    if in_catalogue:
        monkeypatch.setattr(live_rtc, "nous_voice", None)
    assert commands.engine(lambda key, default: settings.get(key, default)) == voice
