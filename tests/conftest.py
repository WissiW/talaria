import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest


def _no_clipboard(text=None):
    raise OSError("the tests have their own")


@pytest.fixture(autouse=True)
def _never_the_real_app(monkeypatch, request):
    """No test may reach the Talaria Live app running on this computer (a real errand was sent once, 20/12), nor the
    network, nor the volume or the clipboard of this computer, nor the window open on it."""
    from talaria import companion_setup, driver, link, live_rtc, mac_app, sound

    monkeypatch.setattr(link, "endpoint", lambda platform=sys.platform: {})
    monkeypatch.setattr(companion_setup, "_run_value", lambda path: None)   # nor this Windows's settings
    monkeypatch.setattr(mac_app, "APP", Path("/nowhere"))   # nor the release: no test takes the app that is published
    monkeypatch.setattr(mac_app, "_open", lambda *a, **k: pytest.fail("a test downloads the app"))
    monkeypatch.setattr(live_rtc, "_online", lambda: True)
    monkeypatch.setattr(sound, "find", lambda platform=sys.platform: None)
    monkeypatch.setattr(driver, "_windows_clipboard", _no_clipboard)
    if request.path.name != "test_win_uipi.py":   # its own subject
        monkeypatch.setattr(driver, "window_elevated", lambda app="", title="": False)
    for name in ("HERMES_CRON_SESSION", "HERMES_SINGLE_QUERY_SESSION"):   # the tests may run in an agent's own terminal
        monkeypatch.delenv(name, raising=False)
