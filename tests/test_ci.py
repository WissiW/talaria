import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def test_ci_runs_every_companion_test():
    """Named one by one: the shell of Windows does not expand « * »."""
    missing = [f.name for f in (ROOT / "talaria/companion/test").glob("*.test.js") if f"test/{f.name}" not in CI]
    assert not missing


# ── The Mac's job, more than an hour: only when something of the Mac app changed ──
@pytest.mark.skipif(sys.platform == "win32", reason="this job runs on Linux")
def test_the_mac_is_tried_for_what_its_app_reads_and_whenever_it_is_not_known(tmp_path):
    jobs = yaml.safe_load(CI)["jobs"]
    look = jobs["mac-changed"]["steps"][-1]["run"]

    def git(*argv):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *argv], cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()

    def runs(before):
        out = tmp_path / ".git" / "out"
        out.write_text("")
        subprocess.run(["bash", "-e", "-c", look], cwd=tmp_path, check=True, capture_output=True, env={**os.environ, "BEFORE": before, "GITHUB_OUTPUT": str(out)})
        return {"run=true\n": True, "run=false\n": False}[out.read_text()]

    def changed(name):
        before = git("rev-parse", "HEAD")
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(name)
        git("add", "-A")
        git("commit", "-qm", name)
        return before
    git("init", "-q")
    git("commit", "-qm", "first", "--allow-empty")
    # What its self-tests open, by the path written in them; those of the plugin's modules load the whole package.
    swift = ROOT / "talaria/app/Sources/TalariaLive"
    opened = {(swift / path).resolve().relative_to(ROOT.resolve()).as_posix()
              for file in swift.glob("*.swift") for path in re.findall(r'trial\("([^"\\]+)"\)', file.read_text(encoding="utf-8"))}
    assert {"tests/secrets.json", "tests/ring_cases.json", "talaria/app/Tests/agenda_brain.py"} <= opened
    for name in sorted({*opened, "talaria/app/build.sh", "talaria/app/Sources/TalariaLive/Orb.swift", "talaria/brain.py", "talaria/safety.py", "talaria/plugin.yaml",
                        "scripts/check_mac.sh", ".github/workflows/ci.yml"}):
        assert runs(changed(name)), name
    first = changed("README.md")
    for name in ("talaria/companion/main.js", "talaria/desktop/plugin.js", "talaria/dashboard/plugin_api.py", "tests/test_ci.py", "CHANGELOG.md", ".github/workflows/mac-app.yml"):
        assert not runs(changed(name)), name
    assert not runs(first), "several commits at once"
    changed("talaria/driver.py")
    changed("README.txt")
    assert runs(first), "not only the last one"
    for unknown in ("", "0" * 40, "1" * 40):   # by hand, a first push, a history that was rewritten
        assert runs(unknown), unknown
    assert jobs["mac"]["needs"] == "mac-changed"
    # That small job failing: it runs too. Not on main, whose app was tried on two Macs before it could be published, and is checked there.
    assert jobs["mac"]["if"] == "${{ !cancelled() && github.event_name != 'push' && needs.mac-changed.outputs.run != 'false' }}"
    assert jobs["ready-app"]["if"] == "github.event_name == 'push'" and jobs["ready-app"]["steps"][-1]["run"] == "python3 scripts/mac_release.py check"
    published = yaml.safe_load((ROOT / ".github/workflows/mac-app.yml").read_text(encoding="utf-8"))["jobs"]
    assert published["publish"]["needs"] == ["build", "try"] and len(published["try"]["strategy"]["matrix"]["os"]) == 2
    assert '"$app" & sleep 15; kill $!' in published["try"]["steps"][-1]["run"], "the app people get is opened first"
