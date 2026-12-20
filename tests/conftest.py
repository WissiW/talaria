import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest


@pytest.fixture(autouse=True)
def _never_the_real_app(monkeypatch):
    """No test may reach the Talaria Live app running on this computer (a real errand was sent once, 20/12)."""
    from talaria import link

    monkeypatch.setattr(link, "endpoint", lambda platform=sys.platform: {})
