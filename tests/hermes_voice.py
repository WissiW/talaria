"""The functions of Hermes the voice calls, with the names, the arguments and the answers of the real ones (Hermes 1.0.8 and later)."""
import io
import json
import sys
import urllib.error
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, Optional

NOUS, CHATGPT, KEY = "Nous subscription", "ChatGPT subscription", "OpenAI API key"
ANSWER = "v=0\r\nanswer\r\n"


def other_voice(said: str) -> bool:
    """Whether it ends on the way out: another voice, in the user's language."""
    from talaria import live_rtc

    return any(said.endswith(words["voice"]) for words in live_rtc._INSTEAD.values())


class VendorRefusal(Exception):   # speech.voice.live_auth
    def __init__(self, status, detail):
        super().__init__(f"{status} {detail}")
        self.status, self.detail = status, detail


class VendorUnreachable(VendorRefusal):
    def __init__(self, reason):
        super().__init__(0, reason)


class MissingLiveCredential(ValueError):   # speech.voice.live_policy
    pass


@dataclass(frozen=True)
class LiveSessionRequest:   # speech.voice.live_engines
    engine: str
    sdp: str = ""
    history: Optional[list] = None
    model: Optional[str] = None
    voice: Optional[str] = None
    resume_handle: str = ""
    no_search: bool = False


def put(monkeypatch, modules):
    for name, inside in modules.items():
        module = ModuleType(name)
        vars(module).update(inside)
        monkeypatch.setitem(sys.modules, name, module)
        parent, _, child = name.rpartition(".")
        if parent:
            setattr(sys.modules[parent], child, module)


class Secrets:
    """`agent.secret_scope`. `keys`: what this profile keeps now, read only in a scope built for it, and never put in this process."""

    def __init__(self, monkeypatch, keys, home="/nowhere/hermes"):
        self.keys, self.home, self.bound = keys, Path(home), []
        put(monkeypatch, {
            "agent": {}, "hermes_constants": {"get_hermes_home": lambda: self.home},
            "agent.secret_scope": {"build_profile_secret_scope": self.build, "set_secret_scope": self.bind,
                                   "reset_secret_scope": self.bound.remove, "get_secret": self.get}})

    def build(self, home):
        assert home == self.home
        return dict(self.keys)

    def bind(self, secrets, *, profile_home=None):
        assert profile_home == str(self.home)
        self.bound.append(secrets)
        return secrets

    def get(self, name, default=None):
        return self.bound[-1].get(name, default) if self.bound else default


class Hermes:
    """`source`: the account its next call would take. `nous`: a paid Nous account is signed in. `opens`: what each try to
    open gives, an account to open on or an error; Nous when none is left. `keys`: those of the profile. `posts`: what
    OpenAI answers to each try, None for a yes."""

    def __init__(self, monkeypatch, *, source=NOUS, auth="auto", nous=True, opens=(), config=None, keys=None, posts=(), gauges=None):
        self.source, self.auth, self.nous, self.opens, self.gauges = source, auth, nous, list(opens), gauges
        self.config, self.keys, self.posts = config or {}, keys or {}, list(posts)
        self.asked, self.opened, self.released, self.sent, self.portal = [], [], [], [], []
        self.online = True
        modules = {
            "speech": {}, "speech.voice": {}, "hermes_cli": {},
            "speech.voice.live": {"gpt_live_status": self.gpt_live_status, "SOURCE_NOUS": NOUS},
            "speech.voice.live_engines": {"LiveSessionRequest": LiveSessionRequest, "create_live_session": self.create_live_session,
                                          "release_live_session": self.release_live_session},
            "hermes_cli.config": {"load_config": lambda: self.config},
            "hermes_cli.urllib_security": {"open_credentialed_url": self.open_credentialed_url},
            "hermes_cli.plugin_provider_requests": {"credentialed_provider_request": self.credentialed_provider_request},
        }
        put(monkeypatch, modules)
        self.secrets = Secrets(monkeypatch, self.keys)

    def gpt_live_status(self, voice: dict) -> dict:
        assert voice == (self.config.get("voice") or {})
        return {"available": bool(self.source), "reason": None if self.source else "Sign in to a paid Nous account", "source": self.source,
                "auth": self.auth, "credentials": {"subscription": self.source == CHATGPT, "api_key": self.source == KEY, "nous": self.nous},
                "nous_login": "ready" if self.nous else None, "model": "gpt-live-1.1", "voice": "marin"}

    def create_live_session(self, req: LiveSessionRequest) -> dict:
        self.asked.append(req)
        turn = self.opens.pop(0) if self.opens else NOUS
        if callable(turn):
            turn = turn()
        if isinstance(turn, dict):   # an answer with something missing
            self.opened.append(turn["release_id"])
            return turn
        if isinstance(turn, Exception):
            if isinstance(turn, VendorRefusal):
                raise RuntimeError("GPT-Live session creation failed") from turn
            raise turn
        name = f"live_{len(self.asked)}"
        answer: dict[str, Any] = {"session": {"id": name}, "transport": {"type": "webrtc", "sdp": ANSWER}}
        if turn == NOUS:
            answer["release_id"] = name
            self.opened.append(name)
        if turn == CHATGPT:
            answer["protocol"] = "frameless_bidi"
        return {**answer, "engine": "gpt-live", "greeting": "Hi, what can I do for you?"}

    def release_live_session(self, engine: str, release_id: str) -> dict:
        assert engine == "gpt-live"
        if release_id not in self.opened:
            return {"outcome": "unknown", "usage": None}
        self.opened.remove(release_id)   # before it tries, and it tries once
        if not self.online:
            return {"outcome": "unconfirmed", "usage": None}
        self.released.append(release_id)
        return {"outcome": "confirmed", "usage": {"seconds": 12}}

    def open_credentialed_url(self, request, *, timeout):
        self.sent.append(SimpleNamespace(url=request.full_url, key=request.get_header("Authorization").removeprefix("Bearer "),
                                         session=json.loads(request.data)["session"]))
        if (error := self.posts.pop(0) if self.posts else None) is not None:
            if isinstance(error, Exception):
                raise error
            status, body = error
            raise urllib.error.HTTPError(request.full_url, status, "", None, io.BytesIO(body.encode()))
        return io.BytesIO(json.dumps({"session": {"id": "live_key"}, "transport": {"type": "webrtc", "sdp": ANSWER}}).encode())

    def credentialed_provider_request(self, provider, method, url, *, json=None, headers=None, timeout=30.0):
        self.portal.append((provider, method, url))
        if self.gauges is None:
            raise PermissionError("the plugin does not declare requires_auth: [nous]")
        return SimpleNamespace(status=200, headers={}, json=lambda: {"usage_window": {"gauges": self.gauges}})
