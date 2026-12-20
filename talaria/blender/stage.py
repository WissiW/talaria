"""Run once in the background (blender -b --factory-startup --python stage.py -- <file>): saves the empty stage."""
import math
import sys

import bpy

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
world = scene.world or bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.02, 0.022, 0.03, 1)
# A cinematic look out of the box: contrast, glow on what is bright, ray-traced light, in the live view too.
try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
except TypeError:
    pass
eevee = scene.eevee
for name, value in (("use_raytracing", True), ("use_shadows", True), ("taa_samples", 32), ("use_gtao", True)):
    if hasattr(eevee, name):
        setattr(eevee, name, value)
try:  # Blender 5: the compositor is a node group of the scene
    tree = bpy.data.node_groups.new("Talaria glow", "CompositorNodeTree")
    scene.compositing_node_group = tree
    nodes, links = tree.nodes, tree.links
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    # The picture comes from a Render Layers node: a group input is fed nothing, and every render came out empty.
    inp, out = nodes.new("CompositorNodeRLayers"), nodes.new("NodeGroupOutput")
    glare = nodes.new("CompositorNodeGlare")
    for key, val in (("glare_type", "BLOOM"), ("quality", "HIGH")):
        if hasattr(glare, key):
            setattr(glare, key, val)
    for sock, val in (("Type", "Bloom"), ("Strength", 0.9), ("Size", 0.6), ("Threshold", 0.8)):
        if sock in glare.inputs:
            try:
                glare.inputs[sock].default_value = val
            except (TypeError, AttributeError):
                pass
    links.new(inp.outputs["Image"], glare.inputs["Image"])
    links.new(glare.outputs["Image"], out.inputs[0])
except Exception as exc:  # an older Blender keeps the plain look
    print("stage: no glow", exc)
bpy.ops.object.camera_add(location=(0, -10, 3.2), rotation=(math.radians(82), 0, 0))
scene.camera = bpy.context.object
scene.camera.name = "Camera"
scene.frame_end = 240
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index("--") + 1])
