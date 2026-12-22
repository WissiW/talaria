from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_ci_runs_every_companion_test():
    """Named one by one: the shell of Windows does not expand « * »."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    missing = [f.name for f in (ROOT / "talaria/companion/test").glob("*.test.js") if f"test/{f.name}" not in ci]
    assert not missing
