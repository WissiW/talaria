"""Runs inside Blender (blender --python bridge.py): a local link through which Talaria sends Python to run in the
open scene. Code runs on Blender's main thread, one piece at a time; its printout or its error comes back."""
import contextlib
import io
import json
import os
import queue
import secrets
import socket
import threading
import traceback
from pathlib import Path

import bpy  # noqa: F401 - given to the code that is sent

FOLDER = Path(os.environ.get("TALARIA_BLENDER_DIR") or Path.home() / ".talaria-blender")
jobs: "queue.Queue[tuple[str, dict, threading.Event]]" = queue.Queue()
scope: dict = {"bpy": bpy}


def run_pending():
    while not jobs.empty():
        code, answer, done = jobs.get()
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                exec(compile(code, "<talaria>", "exec"), scope)
            keep_camera()
            answer.update(ok=True, output=out.getvalue()[-3000:], scene=summary()[:1500])
            frame_view()
        except Exception:
            keep_camera()
            answer.update(ok=False, output=out.getvalue()[-2000:], error=traceback.format_exc(limit=3)[-2000:],
                          scene=summary()[:1500])
        done.set()
    return 0.05


def frame_view():
    """The 3D view alone, full window, in real-time render, through the camera: what is built is seen at once."""
    try:
        win = bpy.context.window_manager.windows[0]
        area = next((a for a in win.screen.areas if a.type == "VIEW_3D"), None)
        if area is None:
            return
        if len(win.screen.areas) > 1:
            region = next(r for r in area.regions if r.type == "WINDOW")
            with bpy.context.temp_override(window=win, area=area, region=region):
                bpy.ops.screen.screen_full_area(use_hide_panels=True)
            area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
        space = area.spaces[0]
        space.shading.type = "RENDERED"
        space.overlay.show_overlays = False
        space.show_gizmo = False
        if bpy.context.scene.camera:
            r3d = space.region_3d
            r3d.view_perspective = "CAMERA"
            region = next(r for r in area.regions if r.type == "WINDOW")
            with bpy.context.temp_override(window=win, area=area, region=region, space_data=space, region_data=r3d):
                bpy.ops.view3d.view_center_camera()
    except Exception:
        pass


def _in_view(op):
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    with bpy.context.temp_override(window=win, area=area):
        op()


def play():
    """Plays the scene's animation in the window (looping), from wherever it is."""
    if not bpy.context.screen or not bpy.context.screen.is_animation_playing:
        _in_view(bpy.ops.screen.animation_play)


def stop():
    if bpy.context.screen and bpy.context.screen.is_animation_playing:
        _in_view(bpy.ops.screen.animation_cancel)


def clear():
    """Removes every object but the camera: a fresh start for a new scene."""
    stop()
    for o in list(bpy.data.objects):
        if o != bpy.context.scene.camera:
            bpy.data.objects.remove(o)
    bpy.context.scene.frame_set(1)


def material(name, color, roughness=0.4, metallic=0.0, emission=0.0):
    """A Principled BSDF material: color as (r, g, b) from 0 to 1; emission > 0 makes it glow in that color."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = (*color[:3], 1)
    p.inputs["Roughness"].default_value = roughness
    p.inputs["Metallic"].default_value = metallic
    p.inputs["Emission Color"].default_value = (*color[:3], 1)
    p.inputs["Emission Strength"].default_value = emission
    return m


def frame(*objects, margin=1.15):
    """Moves the camera (same direction) so these objects, or every object but huge grounds, fill the picture."""
    scene = bpy.context.scene
    keep_camera()
    picked = [o for o in (objects or scene.objects) if o.type in {"MESH", "CURVE", "SURFACE", "META", "FONT"}
              and (objects or max(o.dimensions) < 40)]
    if not picked:
        return
    for o in scene.objects:
        o.select_set(o in picked)
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.view3d.camera_to_view_selected()
    cam = scene.camera
    from mathutils import Vector
    forward = cam.matrix_world.to_quaternion() @ Vector((0, 0, -1))
    center = sum((o.matrix_world.translation for o in picked), Vector()) / len(picked)
    cam.location = center - (center - cam.location).length * margin * forward
    for o in picked:
        o.select_set(False)


def keep_camera():
    scene = bpy.context.scene
    if scene.camera is None or scene.camera.name not in scene.objects:
        import math
        data = bpy.data.cameras.new("Camera")
        cam = bpy.data.objects.new("Camera", data)
        scene.collection.objects.link(cam)
        cam.location, cam.rotation_euler = (0, -10, 3.2), (math.radians(82), 0, 0)
        scene.camera = cam


def summary():
    scene = bpy.context.scene
    groups = {}
    for o in scene.objects:
        mats = [m.name for m in getattr(o.data, "materials", []) if m] if o.data else []
        base = o.name.rsplit(".", 1)[0].rstrip("0123456789 _-") or o.name
        key = (base, o.type.lower(), ", ".join(mats))
        groups.setdefault(key, []).append(o.name)
    parts = [(names[0] if len(names) == 1 else f"{len(names)} × {base}") + f" ({kind}{', ' + mats if mats else ''})"
             for (base, kind, mats), names in groups.items()]
    playing = bool(bpy.context.screen and bpy.context.screen.is_animation_playing)
    return f"Scene now: {'; '.join(parts)}. Frames 1-{scene.frame_end}{', playing' if playing else ''}."


scope.update(play=play, stop=stop, clear=clear, material=material, frame=frame)


def serve(server, token):
    while True:
        conn, _ = server.accept()
        with conn:
            data = b""
            while not data.endswith(b"\n"):
                chunk = conn.recv(1 << 16)
                if not chunk:
                    break
                data += chunk
            try:
                request = json.loads(data)
            except ValueError:
                continue
            if request.get("token") != token:
                continue
            answer, done = {}, threading.Event()
            jobs.put((str(request.get("code") or ""), answer, done))
            done.wait(120)
            conn.sendall((json.dumps(answer or {"ok": False, "error": "Blender did not answer."}) + "\n").encode())


def start():
    FOLDER.mkdir(parents=True, exist_ok=True)
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(4)
    token = secrets.token_hex(16)
    path = FOLDER / "link.json"
    path.write_text(json.dumps({"port": server.getsockname()[1], "token": token, "pid": os.getpid()}))
    os.chmod(path, 0o600)
    threading.Thread(target=serve, args=(server, token), daemon=True).start()
    bpy.app.timers.register(run_pending, persistent=True)
    bpy.app.timers.register(lambda: frame_view() or None, first_interval=0.5)
    bpy.context.scene.frame_set(1)


start()
