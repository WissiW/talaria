"""On a Mac, the app is taken already built, only when it is the one these very sources give; else nothing is touched."""
import hashlib
import http.client
import io
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import types
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import pytest

from talaria import mac_app

PROGRAM = "Contents/MacOS/TalariaLive"
CODESIGN = "/usr/bin/codesign"


def zipped(files, link=""):
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w") as z:
        for name, content in files:
            entry = zipfile.ZipInfo(name)
            entry.external_attr = (stat.S_IFLNK | 0o777 if name == link else 0o644) << 16
            z.writestr(entry, content)
    return held.getvalue()


ALL = [(name, f"new {name}") for name in mac_app.FILES]


class Mac:
    """A Mac with the plugin's sources, an app already there or not, and the release those sources say."""

    def __init__(self, tmp_path, monkeypatch):
        self.sources, self.dest, self.support = tmp_path / "plugin" / "app", tmp_path / "my apps", tmp_path / "support"
        (self.sources / "Sources" / "TalariaLive").mkdir(parents=True)
        for name in ("Sources/TalariaLive/main.swift", "Sources/TalariaLive/Orb.swift", "build.sh", "Talaria.icns"):
            (self.sources / name).write_text(name)
        self.asked, self.ran, self.left, self.certificate, self.signed, self.darwin = [], [], [], False, True, "24.6.0"
        self.publish(zipped(ALL))
        monkeypatch.setattr(mac_app, "APP", self.sources)
        monkeypatch.setattr(mac_app, "_marked", lambda app: False)
        monkeypatch.setattr(mac_app.platform, "release", lambda: self.darwin)
        monkeypatch.setattr(mac_app, "_open", self.open)

    def publish(self, archive, **said):
        self.archive = archive
        (self.sources / "prebuilt.json").write_text(json.dumps({
            "sources": mac_app.sources(self.sources), "commit": "c" * 40, "size": len(archive),
            "sha256": hashlib.sha256(archive).hexdigest(), "cdhash": ["a" * 40, "b" * 40], **said}))

    def open(self, url, timeout):
        self.asked.append(url)
        return io.BytesIO(self.archive)

    def run(self, argv, **how):
        self.ran.append(argv)
        self.env = how["env"]
        good = self.certificate if argv[0] == "/usr/bin/security" else self.signed and (Path(argv[-1]) / PROGRAM).read_text().startswith("new")
        return types.SimpleNamespace(returncode=0 if good else 1)

    def there(self, text="old"):
        """An app already in place, with all its files."""
        for name in mac_app.FILES:
            (self.dest / name).parent.mkdir(parents=True, exist_ok=True)
            (self.dest / name).write_text(f"{text} {name}")
        (self.dest / mac_app.PROGRAM).chmod(0o755)

    def install(self, **how):
        return mac_app.install(self.dest, how.pop("hermes", "/bin/hermes"), support=self.support, env={"PATH": "/usr/bin"},
                               leave=lambda: self.left.append((self.program(), len(self.ran))), run=self.run, **how)

    def program(self):
        return (self.dest / mac_app.NAME / PROGRAM).read_text().split()[0]

    def untouched(self):
        return self.program() == "old" and sorted(p.name for p in self.dest.iterdir()) == [mac_app.NAME]


@pytest.fixture
def mac(tmp_path, monkeypatch):
    return Mac(tmp_path, monkeypatch)


def test_the_app_is_put_in_place_and_can_be_run(mac):
    got = []
    assert mac.install(on_get=lambda: got.append(True)) == {"ok": True, "same": False}
    app = mac.dest / mac_app.NAME
    assert sorted(p.relative_to(mac.dest).as_posix() for p in app.rglob("*") if p.is_file()) == sorted(mac_app.FILES) and got == [True]
    assert os.name == "nt" or stat.S_IMODE((app / PROGRAM).stat().st_mode) == 0o755 and stat.S_IMODE((app / "Contents/Info.plist").stat().st_mode) & 0o111 == 0
    assert mac.left == [] and [p.name for p in mac.dest.iterdir()] == [mac_app.NAME]


def test_it_comes_from_this_repositorys_release_named_after_the_sources(mac):
    mac.install()
    assert mac.asked == [f"https://github.com/otsoa-dubief/talaria/releases/download/app-{mac_app.sources(mac.sources)[:16]}/Talaria-Live-mac.zip"]


@pytest.mark.parametrize("name, change", [
    ("Sources/TalariaLive/main.swift", "x"), ("Sources/TalariaLive/New.swift", "x"), ("Sources/TalariaLive/Orb.swift", None), ("build.sh", "x"), ("Talaria.icns", "x")])
def test_other_sources_are_built_here(mac, name, change):
    mac.there()
    (mac.sources / name).unlink() if change is None else (mac.sources / name).write_text(change)
    assert mac.install()["error"] == "" and mac.asked == mac.ran == [] and mac.untouched()


def test_what_the_build_does_not_read_changes_nothing(mac):
    before = mac_app.sources(mac.sources)
    for name in (".DS_Store", "Package.swift", "Sources/TalariaLive/.DS_Store", "Sources/TalariaLive/._main.swift"):
        (mac.sources / name).write_text("x")
    assert mac_app.sources(mac.sources) == before and mac.install()["ok"]


def test_two_sets_of_sources_never_give_the_same_mark(mac):
    before = mac_app.sources(mac.sources)
    first, second = (mac.sources / "Sources" / "TalariaLive" / name for name in ("Orb.swift", "main.swift"))
    first.write_text(first.read_text() + second.read_text()[:3])
    second.write_text(second.read_text()[3:])   # end to end, the same letters
    assert mac_app.sources(mac.sources) != before


@pytest.mark.parametrize("said", ["", "not json", "[]", "{}", json.dumps({"sources": None})])
def test_without_a_ready_app_nothing_is_asked_of_anyone(mac, said):
    (mac.sources / "prebuilt.json").write_text(said)
    assert mac.install()["error"] == "" and mac.asked == mac.ran == []
    (mac.sources / "prebuilt.json").unlink()
    assert mac.install()["error"] == ""


def test_a_developers_certificate_keeps_the_build(mac):
    """It keeps macOS's permissions from one build to the next: a ready app would lose them."""
    mac.certificate = True
    assert mac.install()["error"] == "" and mac.asked == []
    assert mac.ran == [["/usr/bin/security", "find-certificate", "-c", "Talaria Live Local Signing"]]


def test_a_mac_too_old_downloads_nothing(mac):
    mac.darwin = "22.6.0"   # macOS 13
    assert mac.install()["error"] == "old_macos" and mac.asked == [] and not mac.dest.exists()


# ── The download ───────────────────────────────────────────────────────────
class Cut(io.BytesIO):
    def read1(self, *a):
        raise http.client.IncompleteRead(b"half")   # neither an OSError nor a ValueError


@pytest.mark.parametrize("answer, error", [
    (lambda whole: io.BytesIO(whole[:-10]), "download"), (lambda whole: Cut(), "download"),
    (lambda whole: io.BytesIO(whole + b"more"), "bad_download"), (lambda whole: io.BytesIO(whole[:-1] + b"?"), "bad_download")],
    ids=["cut", "cut in chunks", "longer", "another"])
def test_a_download_cut_or_changed_leaves_the_app_that_is_there(mac, monkeypatch, answer, error):
    mac.there()
    monkeypatch.setattr(mac_app, "_open", lambda url, timeout: answer(mac.archive))
    done = mac.install()
    assert not done["ok"] and done["error"] == error and mac.untouched() and mac.left == []


def test_no_network_and_a_missing_file_are_said_with_their_words(mac, monkeypatch):
    for wrong, words in ((urllib.error.URLError("no route"), "no route"), (urllib.error.HTTPError("u", 404, "Not Found", {}, None), "404")):
        def fails(url, timeout, wrong=wrong):
            raise wrong
        monkeypatch.setattr(mac_app, "_open", fails)
        done = mac.install()
        assert done["error"] == "download" and words in done["detail"]


def test_a_file_that_never_ends_is_not_read_to_its_end(mac, monkeypatch):
    asked = []

    class Endless(io.BytesIO):
        def read1(self, size=-1):
            asked.append(size)
            return b"x" * size
    monkeypatch.setattr(mac_app, "_open", lambda url, timeout: Endless())
    assert mac.install()["error"] == "bad_download" and sum(asked) == len(mac.archive) + 1


def test_a_download_that_barely_moves_is_given_up(mac, monkeypatch):
    """One byte now and then: no read is ever late, and the page would say that it downloads for as long."""
    clock = [0.0]

    class Slow(io.BytesIO):
        def read1(self, size=-1):
            clock[0] += 15
            return super().read1(1)
    mac.there()
    monkeypatch.setattr(mac_app, "_open", lambda url, timeout: Slow(mac.archive))
    monkeypatch.setattr(mac_app.time, "monotonic", lambda: clock[0])
    done = mac.install()
    assert done["error"] == "download" and 0 < clock[0] <= 20 * 60 and mac.untouched()


class Web(urllib.request.HTTPSHandler):
    """github.com, which always sends to another address."""
    to = ""

    def https_open(self, request):
        found = request.host != "github.com"
        headers = http.client.HTTPMessage()
        if not found:
            headers["Location"] = self.to
        answer = urllib.request.addinfourl(io.BytesIO(b"the app"), headers, request.full_url, 200 if found else 302)
        answer.msg = "OK" if found else "Found"
        return answer


@pytest.mark.parametrize("to, follows", [
    ("https://release-assets.githubusercontent.com/a?b=c", True), ("https://objects.githubusercontent.com/a", True),
    ("http://release-assets.githubusercontent.com/a", False), ("https://example.org/a", False), ("https://githubusercontent.com.example.org/a", False),
    ("https://evilgithubusercontent.com/a", False), ("https://github.com@example.org/a", False), ("ftp://github.com/a", False), ("file:///etc/passwd", False)])
def test_githubs_own_redirect_is_followed_and_no_other(monkeypatch, to, follows):
    monkeypatch.setattr(Web, "to", to)
    said = {"sources": "5" * 64, "size": 7, "sha256": hashlib.sha256(b"the app").hexdigest()}
    way = mac_app.opener(Web).open
    if follows:
        assert mac_app.fetch(said, way) == b"the app"
    else:
        with pytest.raises(mac_app.Refused) as why:
            mac_app.fetch(said, way)
        assert why.value.error == "download"


# ── What it holds ──────────────────────────────────────────────────────────
@pytest.mark.parametrize("files, link", [
    ([*ALL, ("../out.txt", "x")], ""), ([*ALL, ("/tmp/talaria-out.txt", "x")], ""), ([*ALL, (f"{mac_app.NAME}/Contents/MacOS/Other", "x")], ""),
    ([*ALL, ("Other.app/Contents/Info.plist", "x")], ""), (ALL[1:], ""), (ALL, mac_app.FILES[1])], ids=["above", "absolute", "one more", "another app", "one less", "a link"])
def test_an_archive_with_anything_else_is_refused(mac, tmp_path, files, link):
    mac.there()
    mac.publish(zipped(files, link))
    assert mac.install()["error"] == "bad_download" and mac.untouched()
    assert not (tmp_path / "out.txt").exists() and not Path("/tmp/talaria-out.txt").exists()


def test_what_is_no_archive_is_refused(mac):
    mac.publish(b"<html>")
    assert mac.install()["error"] == "bad_download"


def test_a_signature_that_is_not_the_expected_one_is_refused(mac):
    mac.there()
    mac.signed = False
    assert mac.install()["error"] == "bad_download" and mac.untouched() and mac.left == []
    assert mac.ran[-1][:-1] == [CODESIGN, "--verify", "--deep", "--strict", f'-R=cdhash H"{"a" * 40}" or cdhash H"{"b" * 40}"']


def test_the_mark_of_a_file_from_the_internet_is_left_and_the_app_is_not_installed(mac, monkeypatch):
    mac.there()
    monkeypatch.setattr(mac_app, "_marked", lambda app: True)
    assert mac.install()["error"] == "quarantined" and mac.untouched()
    source = Path(mac_app.__file__).read_text(encoding="utf-8")
    assert "removexattr" not in source and "/usr/bin/xattr" not in source


# ── In place of the one before ─────────────────────────────────────────────
def test_the_copy_that_runs_is_asked_to_leave_once_and_last(mac):
    mac.there()
    assert mac.install()["ok"] and mac.program() == "new"
    assert mac.left == [("old", len(mac.ran))]   # every check done, the old one still there


def test_the_same_app_is_not_downloaded_again(mac):
    """Replaced by itself, it would lose nothing but its place among the apps the Mac opens."""
    mac.there("new")
    assert mac.install() == {"ok": True, "same": True} and mac.asked == [] and mac.left == []
    (mac.dest / mac_app.FILES[-1]).unlink()   # codesign does not see that one missing
    assert mac.install()["ok"] and len(mac.asked) == 1 and (mac.dest / mac_app.FILES[-1]).exists()


@pytest.mark.parametrize("why", ["marked", "not run"])
def test_the_same_app_that_cannot_open_is_replaced(mac, monkeypatch, why):
    """Dragged from a browser's download, it has macOS's mark: "already up to date" would leave the person there for good."""
    mac.there("new")
    if why == "marked":
        monkeypatch.setattr(mac_app, "_marked", lambda app: app == mac.dest / mac_app.NAME)
    else:
        monkeypatch.setattr(mac_app.os, "access", lambda path, how: False)
    assert mac.install() == {"ok": True, "same": False} and len(mac.asked) == 1


def test_two_installs_at_once_both_say_what_is_there(mac, monkeypatch):
    """The page's button and the terminal: the other one has just put the app this one brings."""
    real = Path.rename

    def rename(self, to):
        if Path(to).name == mac_app.NAME:
            mac.there("new")
            raise OSError(66, "Directory not empty")
        return real(self, to)
    monkeypatch.setattr(Path, "rename", rename)
    assert mac.install() == {"ok": True, "same": True} and mac.program() == "new"


def test_the_old_app_comes_back_when_the_new_one_cannot_be_put(mac, monkeypatch):
    mac.there()
    real, moved = Path.rename, []

    def rename(self, to):
        moved.append(Path(to).name)
        if len(moved) == 2:
            raise OSError("no space left")
        return real(self, to)
    monkeypatch.setattr(Path, "rename", rename)
    done = mac.install()
    assert done["error"] == "failed" and "no space left" in done["detail"] and len(moved) == 3
    assert mac.untouched()


def test_a_command_stopped_half_way_leaves_an_app(mac, monkeypatch):
    mac.there()
    real, moved = Path.rename, []

    def rename(self, to):
        moved.append(to)
        if len(moved) == 2:
            raise KeyboardInterrupt
        return real(self, to)
    monkeypatch.setattr(Path, "rename", rename)
    with pytest.raises(KeyboardInterrupt):
        mac.install()
    assert mac.untouched()


def test_it_never_raises(mac, monkeypatch):
    mac.dest.write_text("a file where the folder should be")
    done = mac.install()
    assert not done["ok"] and done["error"] == "failed" and done["detail"]


def test_hermes_is_remembered_and_never_overwritten(mac):
    asked = '/Users/a/my "own" bin/hermes'
    assert mac.install(hermes=asked)["ok"]
    kept = mac.support / "settings.json"
    assert json.loads(kept.read_text(encoding="utf-8")) == {"hermesPath": asked}
    kept.write_text('{"hermesPath": "/mine"}')
    mac.there()
    assert mac.install()["ok"] and json.loads(kept.read_text()) == {"hermesPath": "/mine"}


def test_none_of_apples_developer_tools_is_called_and_no_key_goes_on(mac):
    """Without them, any of these would open Apple's installer window."""
    mac.there()
    assert mac.install()["ok"]
    assert {argv[0] for argv in mac.ran} == {"/usr/bin/security", CODESIGN} and mac.env == {"PATH": "/usr/bin"}


def test_nothing_is_written_in_the_plugins_folder(mac):
    def held():
        return sorted((str(p), p.stat().st_mtime_ns) for p in mac.sources.rglob("*"))
    before = held()
    assert mac.install()["ok"] and held() == before


# ── A real Mac ─────────────────────────────────────────────────────────────
@pytest.mark.skipif(sys.platform != "darwin", reason="macOS's own codesign and marks")
def test_on_a_mac_only_the_very_app_passes(tmp_path):
    """codesign alone accepts a changed app signed again: the expected signature does not."""
    app = tmp_path / mac_app.NAME
    (app / "Contents" / "MacOS").mkdir(parents=True)
    arch = "x86_64" if platform.machine() == "x86_64" else "arm64e"
    shutil.copyfile("/bin/echo", tmp_path / "echo")
    subprocess.run(["/usr/bin/ditto", "--arch", arch, str(tmp_path / "echo"), str(app / PROGRAM)], check=True)
    (app / "Contents" / "Info.plist").write_text('<?xml version="1.0"?><plist version="1.0"><dict><key>CFBundleExecutable</key>'
                                                 '<string>TalariaLive</string><key>CFBundleIdentifier</key><string>org.example.a</string></dict></plist>')

    def sign():
        subprocess.run([CODESIGN, "--force", "--sign", "-", str(app)], check=True, capture_output=True)
        shown = subprocess.run([CODESIGN, "-dvvv", str(app)], capture_output=True, text=True, check=True).stderr
        return [line.split("=")[1] for line in shown.splitlines() if line.startswith("CDHash=")]

    def passes():
        return mac_app.genuine(app, {"cdhash": mine}, lambda argv: subprocess.run(argv, capture_output=True, check=False).returncode == 0)
    mine = sign()
    assert mine and passes()
    (app / "Contents" / "Info.plist").write_text((app / "Contents" / "Info.plist").read_text().replace("example.a", "example.b"))
    assert not passes()
    sign()
    assert subprocess.run([CODESIGN, "--verify", "--deep", "--strict", str(app)], capture_output=True, check=False).returncode == 0
    assert not passes()


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS's own codesign and marks")
def test_on_a_mac_the_mark_is_seen_wherever_it_is(tmp_path):
    inside = tmp_path / "a" / "b"
    inside.mkdir(parents=True)
    assert not mac_app._marked(tmp_path)
    subprocess.run(["/usr/bin/xattr", "-w", "com.apple.quarantine", "0081;0;Test;", str(inside)], check=True)
    assert mac_app._marked(tmp_path)
