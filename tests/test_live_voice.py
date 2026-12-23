"""Gemini Live: the Mac's voice acts itself; on Windows and Linux it hands each task to Talaria's brain."""
import http.server
import io
import sys
import threading
import types
import urllib.error

import pytest

from talaria import commands, live, live_rtc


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


SENDS = {"Gemini": lambda url: live._post(url, "AIza-fictitious-key-0000", {}),
         "GPT-Live": lambda url: live_rtc._post_session(types.SimpleNamespace(base_url=url, bearer="fictitious-bearer"), {}, 5.0)}


@pytest.mark.parametrize("send", SENDS.values(), ids=SENDS.keys())
def test_a_key_never_follows_a_redirect_to_another_address(moved, send):
    with pytest.raises(urllib.error.HTTPError):
        send(moved.url)
    assert len(moved.got["service"]) == 1 and moved.got["elsewhere"] == []


@pytest.mark.parametrize("send", SENDS.values(), ids=SENDS.keys())
def test_inside_hermes_a_key_leaves_by_hermes_s_own_way_with_its_proxy_and_certificates(monkeypatch, send):
    sent = []
    security = types.ModuleType("hermes_cli.urllib_security")
    security.open_credentialed_url = lambda request, *, timeout: sent.append(request.full_url) or io.BytesIO(b'{"ok": true}')
    monkeypatch.setitem(sys.modules, "hermes_cli", types.ModuleType("hermes_cli"))
    monkeypatch.setitem(sys.modules, "hermes_cli.urllib_security", security)
    assert send("https://service.example") == {"ok": True} and len(sent) == 1


def secrets(monkeypatch, get_secret):
    scope = types.ModuleType("agent.secret_scope")
    scope.get_secret = get_secret
    monkeypatch.setitem(sys.modules, "agent", types.ModuleType("agent"))
    monkeypatch.setitem(sys.modules, "agent.secret_scope", scope)
    monkeypatch.setattr(live, "KEY_FILE", "/nowhere/gemini.key")
    for name in live.KEY_NAMES:
        monkeypatch.delenv(name, raising=False)


def test_the_gemini_key_is_the_one_hermes_gives_never_another_profile_s(monkeypatch):
    """A gateway that serves several profiles has the first one's keys in its environment: Hermes refuses to read them for no profile."""
    def refuses(name, default=None):
        raise RuntimeError("no profile secret scope active while multiplexing is on")
    secrets(monkeypatch, refuses)
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-another-profile-0000")
    assert live.resolve_api_key() == ("", "")
    secrets(monkeypatch, lambda name, default=None: None)   # this profile has none
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-another-profile-0000")
    assert live.resolve_api_key() == ("", "")


def test_the_gemini_key_hermes_gives_is_used(monkeypatch):
    secrets(monkeypatch, lambda name, default=None: "AIza-this-profile-0000" if name == "GOOGLE_API_KEY" else default)
    assert live.resolve_api_key() == ("AIza-this-profile-0000", "GOOGLE_API_KEY")
