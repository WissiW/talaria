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
            if "clear()" in code:  # a new scene: the camera frames it, whatever the code did with it
                frame()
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
        try:
            space.shading.use_compositor = "ALWAYS"  # the glow of the stage, in the live view
        except (TypeError, AttributeError):
            pass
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


def _flat_wide(o):
    d = sorted(o.dimensions)
    return d[2] > 6 and d[0] < 0.08 * d[2]


def _ground(o, others):
    """A wide flat thing lying under everything else (ocean, floor): the setting, not the subject."""
    if not _flat_wide(o):
        return False
    top = max((o.matrix_world @ __vec(c)).z for c in o.bound_box)
    lows = [min((x.matrix_world @ __vec(c)).z for c in x.bound_box) for x in others if x is not o and not _flat_wide(x)]
    return not lows or top <= min(lows) + 0.05


def __vec(c):
    from mathutils import Vector
    return Vector(c)


def frame(*objects, margin=1.55):
    """Moves the camera (same direction) so these objects, or every object but huge grounds, fill the picture."""
    scene = bpy.context.scene
    keep_camera()
    shapes = [o for o in scene.objects if o.type in {"MESH", "CURVE", "SURFACE", "META", "FONT"} and max(o.dimensions) < 40]
    picked = list(objects) or [o for o in shapes if not _ground(o, shapes)]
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


def stars(count=600, brightness=4.0, radius=60, name="Étoiles"):
    """A starry sky as ONE object: small glowing points spread on a far dome above the horizon. Calling it again
    replaces it (count, brightness)."""
    import random
    import bmesh
    old = bpy.data.objects.get(name)
    if old:
        bpy.data.objects.remove(old)
    import math
    # One small icosphere, copied at every star in a single mesh build (bmesh ops per star slow down as it grows).
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    shape = [tuple(v.co) for v in bm.verts]
    faces = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    rng = random.Random(7)
    verts, polys = [], []
    for _ in range(int(count)):
        theta, z = rng.uniform(0.15 * math.pi, 0.85 * math.pi), rng.uniform(0.02, 1.0)  # behind the subject
        r = math.sqrt(1 - z * z)
        size = radius * rng.choice((0.0007, 0.001, 0.0014, 0.0022))
        cx, cy, cz = radius * r * math.cos(theta), radius * r * math.sin(theta), radius * z * 0.7
        base = len(verts)
        verts.extend((cx + x * size, cy + y * size, cz + w * size) for x, y, w in shape)
        polys.extend(tuple(base + i for i in f) for f in faces)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], polys)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.visible_shadow = False  # light, not matter: no dark spots on the planet
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(material(name, (0.85, 0.9, 1.0), emission=brightness))
    return obj


def spin(obj, turns=1.0, seconds=8, axis="Z"):
    """Turns an object (and what is parented to it) on itself, in place, at a steady speed, looping; then plays."""
    import math
    obj = bpy.data.objects[obj] if isinstance(obj, str) else obj
    scene = bpy.context.scene
    frames = int(seconds * scene.render.fps)
    scene.frame_start, scene.frame_end = 1, frames
    i = "XYZ".index(axis.upper())
    if obj.rotation_mode != "ZXY" and axis.upper() == "Z":
        obj.rotation_mode = "ZXY"  # Z applied first: the turn is about its own tilted axis, the rings do not wobble
    start = obj.rotation_euler[i]
    obj.keyframe_insert("rotation_euler", index=i, frame=1)
    obj.rotation_euler[i] = start + math.radians(360 * turns)
    obj.keyframe_insert("rotation_euler", index=i, frame=frames + 1)
    obj.rotation_euler[i] = start
    action = obj.animation_data.action
    for curves in _curves(action):
        for k in curves.keyframe_points:
            k.interpolation = "LINEAR"
    scene.frame_set(1)
    play()


def _curves(action):
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    out = []  # Blender 5: layered actions
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                out.extend(bag.fcurves)
    return out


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


def _ring_material(name, color, inner, outer):
    """Rings as they look: bands and gaps across their width, some see-through."""
    m = material(name, color, roughness=0.7)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    bsdf = nodes["Principled BSDF"]
    coords = nodes.new("ShaderNodeTexCoord")
    length = nodes.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    span = nodes.new("ShaderNodeMapRange")
    span.inputs["From Min"].default_value, span.inputs["From Max"].default_value = inner, outer
    ramp = nodes.new("ShaderNodeValToRGB")
    stops = ((0.0, 0.35, 0.25), (0.12, 0.75, 0.7), (0.4, 1.0, 0.95), (0.46, 0.3, 0.08), (0.5, 0.9, 0.9),
             (0.78, 0.8, 0.85), (0.86, 0.45, 0.35), (1.0, 0.3, 0.1))  # (where, light, opacity)
    elements = ramp.color_ramp.elements
    while len(elements) < len(stops):
        elements.new(0.5)
    for element, (where, light, opacity) in zip(elements, stops):
        element.position = where
        element.color = (*[c * light for c in color[:3]], opacity)
    links.new(coords.outputs["Object"], length.inputs[0])
    links.new(length.outputs["Value"], span.inputs["Value"])
    links.new(span.outputs["Result"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(ramp.outputs["Alpha"], bsdf.inputs["Alpha"])
    return m


def planet(name="Planète", radius=1.5, color=(0.85, 0.7, 0.45), rings=False, ring_color=(0.8, 0.75, 0.65),
           tilt=26.7, bands=True, location=(0, 0, 0)):
    """A planet as one clean object: smooth sphere, banded surface (a gas giant) or plain (bands=False), tilted on
    its axis. rings=True adds flat rings parented to it, named « Anneaux de <name> »: they move, tilt and turn with it,
    so spin(planet) never parts them. Calling it again with the same name replaces it. Returns the planet."""
    import math
    import bmesh
    ring_name = f"Anneaux de {name}"
    for old in (name, ring_name):
        if bpy.data.objects.get(old):
            bpy.data.objects.remove(bpy.data.objects[old])
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=radius)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    body = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(body)
    body.location = location
    body.rotation_mode = "ZXY"  # spin about its own tilted axis
    body.rotation_euler = (math.radians(tilt), 0, 0)
    skin = material(name, color, roughness=0.55)
    if bands:
        nodes, links = skin.node_tree.nodes, skin.node_tree.links
        wave = nodes.new("ShaderNodeTexWave")
        wave.bands_direction = "Z"
        wave.inputs["Scale"].default_value = 2.2
        wave.inputs["Distortion"].default_value = 0.8
        wave.inputs["Detail"].default_value = 2.0
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (*[c * 0.55 for c in color[:3]], 1)
        ramp.color_ramp.elements[1].color = (*[min(1, c * 1.15) for c in color[:3]], 1)
        links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
    mesh.materials.append(skin)
    if rings:
        inner, outer, steps = radius * 1.3, radius * 2.3, 192
        verts = [(r * math.cos(2 * math.pi * i / steps), r * math.sin(2 * math.pi * i / steps), 0)
                 for r in (inner, outer) for i in range(steps)]
        faces = [(i, (i + 1) % steps, steps + (i + 1) % steps, steps + i) for i in range(steps)]
        ring_mesh = bpy.data.meshes.new(ring_name)
        ring_mesh.from_pydata(verts, [], faces)
        ring_mesh.update()
        ring = bpy.data.objects.new(ring_name, ring_mesh)
        bpy.context.scene.collection.objects.link(ring)
        ring.parent = body  # centred on it, tilted with it, turned with it
        ring.data.materials.append(_ring_material(ring_name, ring_color, inner, outer))
        solid = ring.modifiers.new("Épaisseur", "SOLIDIFY")
        solid.thickness = radius * 0.01
    if not any(o.type == "LIGHT" for o in bpy.context.scene.objects):  # a planet needs its sun
        sun = bpy.data.objects.new("Soleil", bpy.data.lights.new("Soleil", "SUN"))
        sun.data.energy = 4.0
        sun.rotation_euler = (math.radians(55), math.radians(10), math.radians(-40))
        bpy.context.scene.collection.objects.link(sun)
    return body


scope.update(play=play, stop=stop, clear=clear, material=material, frame=frame, stars=stars, spin=spin, planet=planet)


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
    link = {"port": server.getsockname()[1], "token": token, "pid": os.getpid()}

    def write(ready):
        path.write_text(json.dumps({**link, "ready": ready}))
        os.chmod(path, 0o600)

    write(False)
    threading.Thread(target=serve, args=(server, token), daemon=True).start()
    bpy.app.timers.register(run_pending, persistent=True)
    bpy.app.timers.register(lambda: frame_view() or write(True) or None, first_interval=0.2)
    bpy.context.scene.frame_set(1)


start()
