"""Nothing on the Mac may wait for macOS to be answered: its question « wants to control the browser » once held the whole app."""
import pathlib

SOURCES = pathlib.Path(__file__).parent.parent / "talaria/app/Sources/TalariaLive"


def test_a_browser_is_never_asked_through_a_script_that_waits():
    """A script runs on the main thread, and does not come back until the user has answered macOS, or for two minutes."""
    found = [path.name for path in SOURCES.glob("*.swift") if "NSAppleScript(" in path.read_text(encoding="utf-8")]
    assert found == []

