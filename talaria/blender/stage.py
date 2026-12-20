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
bpy.ops.object.camera_add(location=(0, -10, 3.2), rotation=(math.radians(82), 0, 0))
scene.camera = bpy.context.object
scene.camera.name = "Camera"
scene.frame_end = 240
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index("--") + 1])
