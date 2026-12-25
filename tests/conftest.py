import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest


@pytest.fixture(autouse=True)
def _never_the_real_app(monkeypatch):
    """No test may reach the Talaria Live app running on this computer (a real errand was sent once, 20/12), nor the
    network, nor the volume of this computer."""
    from talaria import companion_setup, link, live_rtc, mac_app, sound

    monkeypatch.setattr(link, "endpoint", lambda platform=sys.platform: {})
    monkeypatch.setattr(companion_setup, "_run_value", lambda path: None)   # nor this Windows's settings
    monkeypatch.setattr(mac_app, "APP", Path("/nowhere"))   # nor the release: no test takes the app that is published
    monkeypatch.setattr(mac_app, "_open", lambda *a, **k: pytest.fail("a test downloads the app"))
    monkeypatch.setattr(live_rtc, "_online", lambda: True)
    monkeypatch.setattr(sound, "find", lambda platform=sys.platform: None)
    for name in ("HERMES_CRON_SESSION", "HERMES_SINGLE_QUERY_SESSION"):   # the tests may run in an agent's own terminal
        monkeypatch.delenv(name, raising=False)
