"""The lists the plugin sends the Mac app, for its self-test (--selftest --routing)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from talaria import commands  # noqa: E402

print(json.dumps(commands._guard(lambda key, default: default)))
