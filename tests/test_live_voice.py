"""Gemini Live: the Mac's voice acts itself; on Windows and Linux it hands each task to Talaria's brain."""
from talaria import commands, live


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
    from talaria import live_rtc
    said = live_rtc.build_session()["instructions"]
    assert "For the sound or the music: hand it over and say nothing at all, unless the backend gives you a sentence." in said
