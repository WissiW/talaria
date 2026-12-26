#!/usr/bin/env python3
"""The Mac app that `hermes talaria app` downloads, already built (talaria/mac_app.py takes it).

    python3 scripts/mac_release.py build OUT   its archive and its prebuilt.json, in OUT (a Mac with Apple's developer tools)
    python3 scripts/mac_release.py check       prebuilt.json is for these sources, and its archive is online, whole

.github/workflows/mac-app.yml runs `build` and publishes what comes out: what people download is built there, from this public
code. Run by hand, it is only a trial. For a version:
  0. the first time only: put .github/workflows/mac-app.yml on main, alone. GitHub only runs by hand a workflow that main has;
  1. run scripts/check_mac.sh on a real Mac: the workflow only sees that the app opens. Push its sources on a branch, run the
     workflow there, then publish the draft release it makes;
  2. commit its prebuilt.json as talaria/app/prebuilt.json, and nothing else;
  3. run the workflow again: it builds the same app, or fails, and attests it for that commit too;
  4. run `mac_release.py check` on that branch, and only then let main have it: without prebuilt.json or its archive, everybody
     builds the app, while the page and the README say that it is downloaded.
None of it for a version that leaves the app as it is: build.sh keeps its number, and prebuilt.json is still the good one.
An archive that was published is never replaced nor deleted: an older plugin still asks for it.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Swift writes the path of some sources in the program: always the same one, so that the same sources give the same app anywhere.
WORK = Path("/private/tmp/talaria-live-build")
RIGHTS = {"com.apple.security.device.audio-input", "com.apple.security.automation.apple-events", "com.apple.security.personal-information.calendars"}

spec = importlib.util.spec_from_file_location("mac_app", ROOT / "talaria" / "mac_app.py")
mac_app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mac_app)


def tool(*argv: str) -> str:
    done = subprocess.run(argv, check=True, capture_output=True, text=True)
    return done.stdout or done.stderr   # codesign describes on stderr


def cdhashes(app: Path) -> list[str]:
    return [re.search(r"^CDHash=(\w+)$", tool("/usr/bin/codesign", "-dvvv", "-a", arch, str(app)), re.M)[1] for arch in ("arm64", "x86_64")]


def faults(app: Path) -> list[str]:
    """What would make this app another one than build.sh gives, or one that opens on fewer Macs."""
    program = str(app / "Contents" / "MacOS" / "TalariaLive")
    version = re.search(r"CFBundleShortVersionString</key><string>([\d.]+)", (ROOT / "talaria" / "app" / "build.sh").read_text(encoding="utf-8"))[1]
    rights = subprocess.run(["/usr/bin/codesign", "-d", "--entitlements", "-", "--xml", str(app)], check=True, capture_output=True).stdout
    libraries = [line.split()[0] for line in tool("xcrun", "otool", "-L", program).splitlines() if line.startswith("\t")]
    signed = [tool("/usr/bin/codesign", "-dvvv", "-a", arch, str(app)) for arch in ("arm64", "x86_64")]
    checks = {
        "both processors": sorted(tool("xcrun", "lipo", "-archs", program).split()) == ["arm64", "x86_64"],
        "macOS 14": re.findall(r"minos (\S+)", tool("xcrun", "vtool", "-show-build", program)) == ["14.0", "14.0"],
        "macOS's own libraries only": all(name.startswith(("/System/Library/", "/usr/lib/")) for name in libraries),
        "ad-hoc signature, hardened runtime": all("(adhoc,runtime)" in said and "Signature=adhoc" in said for said in signed),
        "its three rights": plistlib.loads(rights) == dict.fromkeys(RIGHTS, True),
        "the version of build.sh": plistlib.loads((app / "Contents" / "Info.plist").read_bytes())["CFBundleShortVersionString"] == version,
        "nobody's folder": os.fsencode(Path.home()) not in Path(program).read_bytes(),
        "whole": subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app)], check=False).returncode == 0,
    }
    return [name for name, good in checks.items() if not good]


def archive(folder: Path) -> bytes:
    """The app in `folder`: the same files give the same bytes."""
    held = sorted(path.relative_to(folder).as_posix() for path in (folder / mac_app.NAME).rglob("*") if not path.is_dir())
    if held != sorted(mac_app.FILES):
        sys.exit(f"not the expected files: {held}")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in held:
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system, entry.compress_type = 3, zipfile.ZIP_DEFLATED
            entry.external_attr = (0o100755 if name == mac_app.PROGRAM else 0o100644) << 16
            z.writestr(entry, (folder / name).read_bytes())
    return out.getvalue()


def other(kept: "dict | None", said: dict) -> list[str]:
    """What the prebuilt.json of these sources says otherwise than this build. A wrong cdhash alone, and every Mac refuses the app."""
    return [name for name in said if kept and name != "commit" and kept[name] != said[name]]


def build(out: Path, work: Path = WORK) -> None:
    work.mkdir()   # not there: nobody else's files go in
    try:
        shutil.copytree(ROOT / "talaria" / "app", work / "talaria" / "app")
        (work / "home").mkdir()
        subprocess.run(["/bin/bash", str(work / "talaria" / "app" / "build.sh"), str(work)], check=True, stdout=sys.stderr,
                       env={**os.environ, "HOME": str(work / "home"), "TALARIA_RELEASE": "1"})
        app = work / mac_app.NAME
        if wrong := faults(app):
            sys.exit("not as expected: " + ", ".join(wrong))
        data = archive(work)
        said = {"sources": mac_app.sources(work / "talaria" / "app"), "commit": tool("git", "-C", str(ROOT), "rev-parse", "HEAD").strip(),
                "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "cdhash": cdhashes(app)}
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if wrong := other(mac_app.ready(), said):
        sys.exit(f"these sources gave another app before, or prebuilt.json was changed by hand: {wrong}")
    out.mkdir(parents=True, exist_ok=True)
    (out / mac_app.ARCHIVE).write_bytes(data)
    (out / "prebuilt.json").write_text(json.dumps(said, indent=2) + "\n", encoding="utf-8")
    print(mac_app.tag(said["sources"]))   # the release's name


def check() -> None:
    said = mac_app.ready()
    if said is None:
        sys.exit("no ready app for these sources: everybody would build it")
    try:
        with tempfile.TemporaryDirectory() as folder:
            mac_app.unpack(mac_app.fetch(said), Path(folder))
    except mac_app.Refused as why:
        sys.exit(f"the ready app does not come: {why.error} {why.detail}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["build"] and len(sys.argv) in (3, 4):
        build(Path(sys.argv[2]), *map(Path, sys.argv[3:]))   # a work folder of one's own, for a trial
    elif sys.argv[1:] == ["check"]:
        check()
    else:
        sys.exit(__doc__)
