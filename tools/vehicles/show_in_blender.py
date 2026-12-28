"""Pictures of finished models by the processor (Cycles).

  blender -b --factory-startup -t 6 -P show_in_blender.py -- <job.json>
"land": {"size": [w, l], "step": metres, "ruts": [[[x, y], ...], ...]} makes sand with a relief instead of the flat ground;
the ruts are pressed by tracks 1.43 m left and right of the line. Job: {"to", "size": [w, h], "samples", "ground": [r, g, b] (linear), "sun": [turn, height, strength], "sky": strength,
      "camera": {"from": [x, y, z], "at": [x, y, z], "metres": width of the picture (parallel) or "angle": degrees},
      "models": [{"file", "at": [x, y, z], "turn": degrees, "turret": degrees, "gun": degrees, "scale": 1, "clip": "idle"}]}; z is up, a model's front looks to -y.
"""
import json
import math
import sys

import bpy
from mathutils import Matrix, Vector

job = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
kept = {}
for told in job["models"]:
    before, moves = set(bpy.data.objects), set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=told["file"])
    new = [thing for thing in bpy.data.objects if thing not in before]
    for thing in new:
        name = thing.name.split(".")[0]
        if name in ("turret", "gun") and told.get(name):
            thing.rotation_mode = "XYZ"
            if name == "turret":
                thing.rotation_euler.z += math.radians(told[name])
            else:
                thing.rotation_euler.x -= math.radians(told[name])
    place = Matrix.Translation(Vector(told.get("at", (0, 0, 0)))) @ Matrix.Rotation(math.radians(told.get("turn", 0)), 4, "Z") @ Matrix.Scale(told.get("scale", 1), 4)
    clip = next((one for one in bpy.data.actions if one not in moves and one.name.split("_")[0].split(".")[0] == told.get("clip")), None)
    for thing in new:                                               # a person stands or aims instead of holding the arms out
        if clip and thing.type == "ARMATURE":
            data = thing.animation_data or thing.animation_data_create()
            for track in data.nla_tracks:
                track.mute = True
            data.action = clip
            if getattr(clip, "slots", None):
                data.action_slot = clip.slots[0]
    for thing in new:
        if thing.parent is None:
            thing.matrix_world = place @ thing.matrix_world


def land(told, tone):
    """Sand with low dunes, wind ripples, and the marks of tracks that went along lines."""
    import numpy as np
    wide, long = told["size"]
    step = told.get("step", 0.06)
    nx, ny = int(wide / step) + 1, int(long / step) + 1
    x, y = np.meshgrid(np.linspace(-wide / 2, wide / 2, nx, dtype=np.float32), np.linspace(-long / 2, long / 2, ny, dtype=np.float32))

    def soft(size, seed):
        cells = np.random.default_rng(seed).random((int(long / size) + 4, int(wide / size) + 4)).astype(np.float32)
        u, v = (x + wide / 2) / size, (y + long / 2) / size
        i, j = np.floor(u).astype(int), np.floor(v).astype(int)
        a, b = u - i, v - j
        a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
        return (cells[j, i] * (1 - a) + cells[j, i + 1] * a) * (1 - b) + (cells[j + 1, i] * (1 - a) + cells[j + 1, i + 1] * a) * b
    high = 0.16 * (soft(9.0, 1) - 0.5) + 0.05 * (soft(2.3, 2) - 0.5) + 0.020 * (soft(0.5, 3) - 0.5) + 0.010 * (soft(0.14, 5) - 0.5)
    bend = 5 * soft(6.0, 6)
    high += 0.010 * np.sin((x * 0.5 + y) * 11 + bend * 2.2) * soft(5.0, 7)
    tint = 0.72 + 0.34 * soft(5.0, 8) + 0.22 * (soft(0.9, 9) - 0.5) + 0.16 * (soft(0.16, 10) - 0.5)
    pressed, banks, bars = np.zeros_like(high), np.zeros_like(high), np.zeros_like(high)
    for line in told.get("ruts", []):
        gone = 0.0
        for (ax, ay), (bx, by) in zip(line, line[1:]):
            size = math.hypot(bx - ax, by - ay)
            dx, dy = (bx - ax) / size, (by - ay) / size
            box_ = (x > min(ax, bx) - 2.6) & (x < max(ax, bx) + 2.6) & (y > min(ay, by) - 2.6) & (y < max(ay, by) + 2.6)
            px, py = x[box_] - ax, y[box_] - ay
            s, t = px * dx + py * dy, np.abs(-px * dy + py * dx)
            ends = np.clip((s + 0.25) / 0.25, 0, 1) * np.clip((size + 0.25 - s) / 0.25, 0, 1)
            off = np.abs(t - 1.43)
            band = np.clip((0.33 - off) / 0.05, 0, 1) * ends
            bank = np.exp(-((off - 0.42) / 0.10) ** 2) * ends
            bar = band * (0.5 + 0.5 * np.sign(np.sin((s + gone) * 2 * np.pi / 0.172)))
            pressed[box_], banks[box_], bars[box_] = np.maximum(pressed[box_], band), np.maximum(banks[box_], bank), np.where(band > 0.5, bar, bars[box_])
            gone += size
    rough = 0.6 + 0.8 * soft(0.35, 11)
    high = high * (1 - pressed) + pressed * (-0.045 + 0.018 * bars) + banks * (1 - pressed) * 0.050 * rough
    for tx, ty, turn_ in told.get("stand", []):                      # under a vehicle the ground is flat and level with its tracks
        c, s = math.cos(math.radians(turn_)), math.sin(math.radians(turn_))
        u, v = (x - tx) * c + (y - ty) * s, -(x - tx) * s + (y - ty) * c
        inside = np.clip((2.3 - np.abs(u)) / 0.5, 0, 1) * np.clip((4.1 - np.abs(v)) / 0.6, 0, 1)
        off = np.abs(np.abs(u) - 1.43)
        heap = np.exp(-((off - 0.40) / 0.11) ** 2) * (np.abs(v) < 2.6) + np.exp(-((np.abs(v) - 2.75) / 0.16) ** 2) * (off < 0.36)
        high = high * (1 - inside) + inside * (0.055 * heap * rough + 0.010 * (rough - 1))
        tint = tint * (1 - 0.10 * inside)
    tint = tint * (1 - 0.20 * pressed - 0.10 * bars) + 0.06 * banks
    mesh = bpy.data.meshes.new("land")
    mesh.vertices.add(nx * ny)
    mesh.vertices.foreach_set("co", np.stack([x, y, high], axis=2).astype(np.float32).ravel())
    first = (np.arange(ny - 1)[:, None] * nx + np.arange(nx - 1)[None]).ravel()
    corners = np.stack([first, first + 1, first + nx + 1, first + nx], axis=1).astype(np.int32)
    mesh.loops.add(corners.size)
    mesh.polygons.add(len(corners))
    mesh.loops.foreach_set("vertex_index", corners.ravel())
    mesh.polygons.foreach_set("loop_start", np.arange(0, corners.size, 4, dtype=np.int32))
    mesh.polygons.foreach_set("use_smooth", np.ones(len(corners), bool))
    colour = mesh.color_attributes.new("tone", "FLOAT_COLOR", "POINT")
    rows = np.ones((nx * ny, 4), np.float32)
    rows[:, :3] = np.clip(tint.ravel()[:, None] * np.array(tone, np.float32), 0, 1)
    colour.data.foreach_set("color", rows.ravel())
    mesh.update()
    thing = bpy.data.objects.new("land", mesh)
    scene.collection.objects.link(thing)
    sand = bpy.data.materials.new("sand")
    sand.use_nodes = True
    node = sand.node_tree.nodes.new("ShaderNodeVertexColor")
    node.layer_name = "tone"
    sand.node_tree.links.new(node.outputs["Color"], sand.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    sand.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
    mesh.materials.append(sand)


if job.get("land"):
    land(job["land"], job["ground"])
elif job.get("ground"):
    bpy.ops.mesh.primitive_plane_add(size=400)
    floor = bpy.data.materials.new("floor")
    floor.use_nodes = True
    tree = floor.node_tree
    shader = tree.nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = 0.95
    grain, ramp, coordinates, bump = (tree.nodes.new(kind) for kind in ("ShaderNodeTexNoise", "ShaderNodeValToRGB", "ShaderNodeNewGeometry", "ShaderNodeBump"))
    grain.inputs["Scale"].default_value, grain.inputs["Detail"].default_value = 0.7, 12
    tone = job["ground"]
    ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (*[v * 0.72 for v in tone], 1), (*[min(1, v * 1.2) for v in tone], 1)
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.3, 0.7
    tree.links.new(coordinates.outputs["Position"], grain.inputs["Vector"])
    tree.links.new(grain.outputs["Fac"], ramp.inputs["Fac"])
    tree.links.new(ramp.outputs["Color"], shader.inputs["Base Color"])
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.5, 0.25
    tree.links.new(grain.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    bpy.context.active_object.data.materials.append(floor)
turn, height, strength = job.get("sun", (215, 42, 4.5))
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy, sun.data.angle, sun.data.color = strength, math.radians(0.6), job.get("sun_colour", (1.0, 0.92, 0.80))
sun.rotation_euler = (math.radians(90 - height), 0, math.radians(turn))
scene.collection.objects.link(sun)
world = bpy.data.worlds.new("world")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (*job.get("sky_colour", (0.55, 0.70, 1.0)), 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = job.get("sky", 0.55)
scene.world = world
eye = bpy.data.objects.new("eye", bpy.data.cameras.new("eye"))
scene.collection.objects.link(eye)
told = job["camera"]
eye.location = told["from"]
eye.rotation_euler = (Vector(told["at"]) - Vector(told["from"])).to_track_quat("-Z", "Y").to_euler()
eye.data.clip_end = 2000
if "metres" in told:
    eye.data.type, eye.data.ortho_scale = "ORTHO", told["metres"]
else:
    eye.data.angle = math.radians(told["angle"])
scene.camera = eye
scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
scene.render.threads_mode, scene.render.threads = "FIXED", 6
scene.cycles.samples, scene.cycles.use_denoising = job.get("samples", 48), True
scene.cycles.max_bounces = 4
scene.render.resolution_x, scene.render.resolution_y = job["size"]
scene.view_settings.view_transform = job.get("view", "AgX")
scene.view_settings.look = job.get("tone", "AgX - Medium High Contrast") if scene.view_settings.view_transform == "AgX" else "None"
scene.view_settings.exposure = job.get("exposure", 0.0)
scene.render.image_settings.file_format, scene.render.image_settings.quality = "JPEG", 92
scene.render.filepath = job["to"]
bpy.ops.render.render(write_still=True)
print("SHOW", job["to"], flush=True)
