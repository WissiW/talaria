"""Blender, driven live: Talaria opens Blender on a clean stage with a small bridge (bridge.py) and sends it Python
(bpy) to build and animate what the user asks; each step appears in the open window as it runs."""
from __future__ import annotations

import ast
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

FOLDER = Path(os.environ.get("TALARIA_BLENDER_DIR") or Path.home() / ".talaria-blender")
BRIDGE = Path(__file__).with_name("bridge.py")
STAGE = Path(__file__).with_name("stage.py")
ALLOWED_IMPORTS = {"bpy", "bmesh", "mathutils", "math", "random", "colorsys"}
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "breakpoint", "input"}

SCHEMA = {"type": "function", "function": {
    "name": "blender",
    "description": "Build, change or animate a 3D scene in Blender, live in its window: run Python (bpy) there. "
                   "Blender opens by itself on an empty stage (camera, world, real-time render) at the first call. "
                   "Imports allowed: bpy, bmesh, mathutils, math, random, colorsys; no files, no system access. "
                   "Ready to use: clear() empties the scene but keeps the camera; material(name, (r,g,b), roughness, metallic, "
                   "emission) makes a material; frame() moves the camera so the subject fills the picture; stars(count, "
                   "brightness) makes a starry sky as one object; planet(name, radius, (r,g,b), rings=True, ring_color, tilt, bands) "
                   "makes a lit, banded planet whose rings are parented to it (it adds a sun when the scene has no light); spin(object, turns, seconds) turns an object on "
                   "itself in place and plays; play() plays the animation in the window, stop() stops it. "
                   "Each answer ends with what the scene now holds. "
                   "What the code prints comes back; an error comes back with its line.",
    "parameters": {"type": "object", "properties": {
        "code": {"type": "string", "description": "Python run in Blender's open scene."},
        "say": {"type": "string", "description": "One short sentence for the user, in their language, on what now "
                                                 "stands in the scene: said as soon as the code runs without error."}},
        "required": ["code", "say"]}}}


def find() -> Optional[str]:
    """Blender's program, or None when it is not installed."""
    if sys.platform == "darwin":
        for app in (Path("/Applications/Blender.app"), Path.home() / "Applications" / "Blender.app"):
            if (app / "Contents" / "MacOS" / "Blender").exists():
                return str(app / "Contents" / "MacOS" / "Blender")
    if sys.platform == "win32":
        root = Path(os.environ.get("ProgramFiles") or r"C:\Program Files") / "Blender Foundation"
        found = sorted(root.glob("Blender*/blender.exe"), reverse=True)
        if found:
            return str(found[0])
    return shutil.which("blender")


def refusal(code: str) -> str:
    """Why this code is not sent to Blender, or "" when it may run. A rail against mistakes, not a sandbox."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return f"Syntax error line {exc.lineno}: {exc.msg}"
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for name in names:
                if name.split(".")[0] not in ALLOWED_IMPORTS:
                    return f"Import of {name} refused: only {', '.join(sorted(ALLOWED_IMPORTS))}."
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            return f"{node.id} is not allowed here."
        elif isinstance(node, ast.Attribute) and (node.attr.startswith("__") or node.attr in ("save_as_mainfile", "save_mainfile", "quit_blender")):
            return f"{node.attr} is not allowed here."
    return ""


def _link() -> dict[str, Any]:
    """The open Blender's link, once its window and 3D view are ready; {} otherwise."""
    try:
        link = json.loads((FOLDER / "link.json").read_text())
        os.kill(int(link["pid"]), 0)
        return link if link.get("ready") else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _stage_file(program: str) -> Path:
    """An empty scene to open Blender on: no splash, nothing of the user's last session."""
    path = FOLDER / "stage.blend"
    if not path.exists() or path.stat().st_mtime < STAGE.stat().st_mtime:  # a newer stage.py: build it again
        FOLDER.mkdir(parents=True, exist_ok=True)
        subprocess.run([program, "-b", "--factory-startup", "--python", str(STAGE), "--", str(path)],
                       capture_output=True, timeout=120)
    return path


_opening = __import__("threading").Lock()


def ensure_open(timeout: float = 40) -> dict[str, Any]:
    with _opening:
        return _ensure_open(timeout)


def _ensure_open(timeout: float) -> dict[str, Any]:
    if (link := _link()):
        return link
    program = find()
    if not program:
        return {}
    stage = _stage_file(program)
    (FOLDER / "link.json").unlink(missing_ok=True)
    env = {**os.environ, "TALARIA_BLENDER_DIR": str(FOLDER)}
    subprocess.Popen([program, str(stage), "--python", str(BRIDGE)], env=env, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if (link := _link()):
            return link
        time.sleep(0.05)
    return {}


def _journal(code: str, answer: dict[str, Any]) -> None:
    """The last exchanges with Blender, to see what a scene was built from (kept short)."""
    try:
        path = FOLDER / "journal.log"
        old = path.read_text()[-60000:] if path.exists() else ""
        stamp = time.strftime("%H:%M:%S")
        path.write_text(old + f"\n=== {stamp}\n{code}\n--> {json.dumps(answer, ensure_ascii=False)[:1500]}\n")
    except OSError:
        pass


def run(code: str) -> dict[str, Any]:
    answer = _run(code)
    _journal(code, answer)
    return answer


def _run(code: str) -> dict[str, Any]:
    if (why := refusal(code)):
        return {"ok": False, "error": why}
    link = ensure_open()
    if not link:
        return {"ok": False, "error": "Blender is not installed here, or did not open."}
    try:
        with socket.create_connection(("127.0.0.1", int(link["port"])), 10) as s:
            s.settimeout(150)
            s.sendall((json.dumps({"token": link["token"], "code": code}) + "\n").encode())
            data = b""
            while not data.endswith(b"\n"):
                chunk = s.recv(1 << 16)
                if not chunk:
                    break
                data += chunk
        return json.loads(data or b"{}") or {"ok": False, "error": "Blender did not answer."}
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": f"Blender link: {exc}"}
