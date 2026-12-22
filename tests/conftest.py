import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest


@pytest.fixture(autouse=True)
def _never_the_real_app(monkeypatch):
    """No test may reach the Talaria Live app running on this computer (a real errand was sent once, 20/12), nor the
    network, nor the volume of this computer."""
    from talaria import link, live_rtc, sound

    monkeypatch.setattr(link, "endpoint", lambda platform=sys.platform: {})
    monkeypatch.setattr(live_rtc, "_online", lambda: True)
    monkeypatch.setattr(sound, "find", lambda platform=sys.platform: None)
