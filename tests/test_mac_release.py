"""The Mac app that people download: built from these sources by GitHub, never on somebody's Mac, and checked before it is offered."""
import hashlib
import importlib.util
import io
import json
import os
import re
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from talaria import mac_app

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "talaria" / "app"


@pytest.fixture
def release():
    spec = importlib.util.spec_from_file_location("mac_release", ROOT / "scripts" / "mac_release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def built(tmp_path):
    for name in mac_app.FILES:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(f"new {name}")
    return tmp_path


def test_the_archive_is_the_one_the_plugin_takes_and_twice_the_same(release, built, tmp_path):
    first = release.archive(built)
    for path in built.rglob("*"):
        os.utime(path, (1, 1))
    assert release.archive(built) == first
    out = tmp_path / "out"
    mac_app.unpack(first, out)
    assert (out / mac_app.PROGRAM).read_text() == f"new {mac_app.PROGRAM}"
    with zipfile.ZipFile(io.BytesIO(first)) as z:   # unpacked by hand too, the program can be run
        assert [e.filename for e in z.infolist() if (e.external_attr >> 16) & stat.S_IXUSR] == [mac_app.PROGRAM]


def test_an_app_with_one_more_file_is_not_offered(release, built):
    (built / mac_app.NAME / "Contents" / "more").write_text("x")
    with pytest.raises(SystemExit):
        release.archive(built)


@pytest.mark.skipif(sys.platform == "win32", reason="the Mac's build script")
def test_a_release_holds_both_processors_and_never_the_local_certificate(tmp_path):
    """That certificate is made by hand on one Mac: an app signed with it would be asked for its name on every other."""
    tools, log = tmp_path / "tools", tmp_path / "log"
    tools.mkdir()
    for name, does in {"xcrun": f'case "$1" in swiftc|lipo) echo "$@" >>"{log}"; for out; do :; done; echo new >"$out" ;; esac',
                       "security": f'echo security >>"{log}"', "codesign": f'echo "codesign $@" >>"{log}"', "uname": "echo arm64"}.items():
        (tools / name).write_text("#!/bin/sh\n" + does + "\n")
        (tools / name).chmod(0o755)

    def build(**more):
        log.write_text("")
        done = subprocess.run(["/bin/bash", str(SOURCES / "build.sh"), str(tmp_path / "out"), "hermes"], capture_output=True, text=True, check=False,
                              env={"HOME": str(tmp_path), "PATH": f"{tools}:{os.environ['PATH']}", **more})
        assert done.returncode == 0, done.stderr
        said = log.read_text()
        return re.findall(r"-target (\S+)", said), said
    targets, said = build(TALARIA_RELEASE="1")
    assert targets == ["arm64-apple-macos14.0", "x86_64-apple-macos14.0"] and "lipo -create" in said
    assert "security" not in said.replace("com.apple.security", "") and "--sign - " in said
    targets, said = build()   # a person's own
    assert targets == ["arm64-apple-macos14.0"] and "lipo" not in said and "security\n" in said


def test_the_check_says_when_everybody_would_build(release, tmp_path, monkeypatch):
    sources = tmp_path / "app"
    (sources / "Sources" / "TalariaLive").mkdir(parents=True)
    for name in ("Sources/TalariaLive/main.swift", "build.sh", "Talaria.icns"):
        (sources / name).write_text(name)
    whole = b"the archive"
    monkeypatch.setattr(release.mac_app, "APP", sources)
    monkeypatch.setattr(release.mac_app, "_open", lambda url, timeout: io.BytesIO(whole))
    monkeypatch.setattr(release.mac_app, "unpack", lambda data, folder: folder)
    with pytest.raises(SystemExit, match="no ready app"):
        release.check()
    said = {"sources": mac_app.sources(sources), "commit": "c" * 40, "size": len(whole), "sha256": hashlib.sha256(whole).hexdigest(), "cdhash": ["a" * 40]}
    (sources / "prebuilt.json").write_text(json.dumps(said))
    release.check()
    whole = b"another one"
    with pytest.raises(SystemExit, match="bad_download"):
        release.check()
    (sources / "build.sh").write_text("changed")
    with pytest.raises(SystemExit, match="no ready app"):
        release.check()


def test_what_is_promised_is_whole():
    """app/prebuilt.json is absent until the first release, then written by scripts/mac_release.py."""
    kept = SOURCES / "prebuilt.json"
    if not kept.exists():
        pytest.skip("no app was published yet")
    said = json.loads(kept.read_text(encoding="utf-8"))
    assert set(said) == {"sources", "commit", "size", "sha256", "cdhash"} and len(said["cdhash"]) == 2
    assert all(re.fullmatch(r"[0-9a-f]+", one) and len(one) == size for one, size in
               [(said["sources"], 64), (said["sha256"], 64), (said["commit"], 40), *((one, 40) for one in said["cdhash"])])


def test_the_address_is_written_in_one_place_and_no_script_of_the_page_downloads():
    """Where the app comes from is in the code that checks it, and a file of numbers cannot change it."""
    holds = [p.relative_to(ROOT).as_posix() for p in (ROOT / "talaria").rglob("*") if p.suffix in (".py", ".js", ".json", ".sh")
             and "otsoa-dubief/talaria/releases/download" in p.read_text(encoding="utf-8")]
    assert holds == ["talaria/mac_app.py"]


def test_what_builds_the_app_is_pinned():
    """The app people run comes out of this workflow: an action that changes under its name would be in it."""
    flow = (ROOT / ".github" / "workflows" / "mac-app.yml").read_text(encoding="utf-8")
    uses = re.findall(r"uses: (\S+)", flow)
    assert uses and all(re.fullmatch(r"actions/[\w-]+@[0-9a-f]{40}", one) for one in uses)
    assert re.search(r"/Applications/Xcode_\d+\.\d+\.app", flow) and "on:\n  workflow_dispatch:\n" in flow


def test_a_line_of_prebuilt_copied_wrong_stops_the_release(release):
    said = {"sources": "s", "commit": "c", "size": 1, "sha256": "h", "cdhash": ["a", "b"]}
    assert release.other(None, said) == release.other({**said, "commit": "the one before"}, said) == []
    for name, value in (("cdhash", ["a", "a"]), ("size", 2), ("sha256", "x")):
        assert release.other({**said, name: value}, said) == [name]


def test_the_first_version_can_be_published_as_it_is_written(release):
    """GitHub only runs by hand a workflow that the main branch has: sent with the rest, it would come after what it has to build."""
    steps = dict(re.findall(r"^  (\d)\. (.+(?:\n     .+)*)", release.__doc__, re.M))
    assert list(steps) == ["0", "1", "2", "3", "4"]
    assert ".github/workflows/mac-app.yml" in steps["0"] and "main" in steps["0"] and "alone" in steps["0"]
    assert "mac_release.py check" in steps["4"]   # before main has it, not after


def test_what_the_docs_say_is_true():
    readme, security, page = ((ROOT / name).read_text(encoding="utf-8") for name in ("README.md", "SECURITY.md", "talaria/desktop/plugin.js"))
    for gone in ("Nothing prebuilt is downloaded", "built on your Mac |", "signed for your Mac alone"):
        assert gone not in readme
    for text in (readme, security):
        assert "SHA-256" in text and "ad-hoc" in text and "talaria/app/build.sh" in text and "prebuilt.json" in text
    assert "gh attestation verify Talaria-Live-mac.zip --repo otsoa-dubief/talaria" in security and mac_app.ARCHIVE == "Talaria-Live-mac.zip"
    signer = re.search(r"--signer-workflow otsoa-dubief/talaria/(\S+)", security)[1]   # else any workflow of the repository would do
    assert (ROOT / signer).is_file() and "actions/attest-build-provenance" in (ROOT / signer).read_text(encoding="utf-8")
    assert "One or two minutes: the app is built on your Mac" not in page
    for text in (readme, security):   # who builds it because they do not want the download would get it at the next command
        said = " ".join(text.split())
        assert "put the downloaded app in place of one built on your Mac" in said and "build.sh /Applications" in said
