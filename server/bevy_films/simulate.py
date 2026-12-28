"""Simulates and renders one effect with Blender and saves its pictures for make_films.py.

    blender -b --factory-startup -t 4 -P simulate.py -- KIND RESOLUTION PIXELS PICTURES SAMPLES FOLDER

KIND is "fire" (burns for a while before the first picture, so it can go round) or "jet" (the
flash of a gun). Every picture is lit from six sides at once, each side in a light group of its
own: FOLDER/KIND-RESOLUTION-PIXELS.npy holds right, left, top, solid, bottom, front, back, heat.
"""
import math
import os
import random
import shutil
import sys

import bpy
import numpy as np

KIND, RESOLUTION, PIXELS, PICTURES, SAMPLES, FOLDER = (
    lambda a: (a[0], *map(int, a[1:5]), a[5]))(sys.argv[sys.argv.index("--") + 1:])
FIRE = KIND == "fire"
OUT = os.path.join(FOLDER, f"{KIND}-{RESOLUTION}")
SIDE = 4.0
SIDES = ("right", "left", "top", "bottom", "front", "back")
BEFORE = 50 if FIRE else 0

shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 30
random.seed(2 if FIRE else 6)

# -- the air ------------------------------------------------------------------
tall = 1.3 if FIRE else 1.0
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, SIDE * tall / 2))
air = bpy.context.object
air.scale = (SIDE, SIDE, SIDE * tall)
bpy.ops.object.transform_apply(scale=True, location=False)
fluid = air.modifiers.new("fluid", "FLUID")
fluid.fluid_type = "DOMAIN"
domain = fluid.domain_settings
settings = dict(domain_type="GAS", resolution_max=RESOLUTION, use_adaptive_domain=True, adapt_margin=6,
                adapt_threshold=0.004, cache_directory=OUT + "/cache", cache_type="ALL",
                cache_frame_start=1, cache_frame_end=PICTURES + BEFORE, use_noise=RESOLUTION >= 90,
                noise_scale=2, noise_strength=1.6, noise_pos_scale=1.6, use_collision_border_bottom=FIRE,
                cfl_condition=4, timesteps_max=4, timesteps_min=1, use_dissolve_smoke=True,
                use_dissolve_smoke_log=True)
settings |= dict(vorticity=0.22, alpha=0.2, beta=3.2, burning_rate=0.42, flame_smoke=0.15, flame_vorticity=0.9,
                 flame_ignition=1.5, flame_max_temp=3.4, dissolve_speed=12) if FIRE else dict(
                 vorticity=0.1, alpha=0.0, beta=0.4, burning_rate=1.1, flame_smoke=0.9, flame_vorticity=0.5,
                 flame_ignition=1.3, flame_max_temp=2.6, dissolve_speed=34)
for name, value in settings.items():
    setattr(domain, name, value)
scene.frame_start, scene.frame_end = 1, PICTURES + BEFORE


def source(place, size, stop, speed, fuel, heat, smoke, flat=1.0):
    """An uneven ball that gives off burning gas until the picture `stop`."""
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=size, location=place)
    ball = bpy.context.object
    ball.scale.z = flat
    cloud = bpy.data.textures.new("cloud", "CLOUDS")
    cloud.noise_scale = size * 0.6
    uneven = ball.modifiers.new("uneven", "DISPLACE")
    uneven.texture, uneven.strength, uneven.texture_coords = cloud, size * 0.8, "GLOBAL"
    flow = ball.modifiers.new("fluid", "FLUID")
    flow.fluid_type = "FLOW"
    flow = flow.flow_settings
    for name, value in dict(flow_type="BOTH", flow_behavior="INFLOW", fuel_amount=fuel, temperature=heat,
                            density=smoke, use_initial_velocity=True, velocity_coord=speed, velocity_normal=0.6,
                            surface_distance=0.6, volume_density=1.0).items():
        setattr(flow, name, value)
    for picture, on in ((1, True), (stop, False)):
        flow.use_inflow = on
        flow.keyframe_insert("use_inflow", frame=picture)
    ball.hide_render = True


some = random.uniform
if FIRE:
    for number in range(7):
        turn = number * 0.9 + some(-0.3, 0.3)
        away = 0.05 if number == 0 else some(0.25, 0.72)
        source((math.cos(turn) * away, math.sin(turn) * away, 0.10), some(0.10, 0.22), 9999, (0, 0, 1.6),
               some(0.7, 1.0), 1.8, 0.1, 0.5)
else:
    for number in range(3):
        source((some(-0.05, 0.05), some(-0.05, 0.05), 0.3 + number * 0.1), 0.13, 3 + number,
               (some(-1.5, 1.5), some(-1.5, 1.5), 17 - number * 4), 1.5, 1.8, 0.6)
with bpy.context.temp_override(object=air, active_object=air, selected_objects=[air]):
    bpy.ops.fluid.bake_all()

# -- how it looks: white smoke, grey fire; its colours come in the game ---------
material = bpy.data.materials.new("smoke")
material.use_nodes = True
tree = material.node_tree
tree.nodes.clear()
volume = tree.nodes.new("ShaderNodeVolumePrincipled")
tree.links.new(volume.outputs[0], tree.nodes.new("ShaderNodeOutputMaterial").inputs["Volume"])
volume.inputs["Color"].default_value = (0.8, 0.8, 0.8, 1)
volume.inputs["Anisotropy"].default_value = 0.25
volume.inputs["Density Attribute"].default_value = ""
volume.inputs["Emission Color"].default_value = (1, 1, 1, 1)


def grid(name, power, strength, socket):
    value = tree.nodes.new("ShaderNodeAttribute")
    value.attribute_name = name
    last = value.outputs["Fac"]
    for operation, amount in (("POWER", power), ("MULTIPLY", strength)):
        step = tree.nodes.new("ShaderNodeMath")
        step.operation = operation
        step.inputs[1].default_value = amount
        tree.links.new(last, step.inputs[0])
        last = step.outputs[0]
    tree.links.new(last, volume.inputs[socket])


grid("density", 1.0, 3.0 if FIRE else 16.0, "Density")
grid("flame", 1.6, 3.2 if FIRE else 40.0, "Emission Strength")
air.data.materials.append(material)
view = scene.view_layers[0]
for name in (*SIDES, "heat"):
    view.lightgroups.add(name=name)
air.lightgroup = "heat"

height = math.radians(25 if FIRE else 0)
aim = 1.85 if FIRE else 2.0
camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
scene.collection.objects.link(camera)
scene.camera = camera
camera.data.type, camera.data.ortho_scale = "ORTHO", SIDE
camera.location = (0, -20 * math.cos(height), aim + 20 * math.sin(height))
camera.rotation_euler = (math.pi / 2 - height, 0, 0)
bpy.context.view_layer.update()
right, up, back = (camera.matrix_world.to_3x3().col[axis] for axis in range(3))
for name, way in zip(SIDES, (right, -right, up, -up, back, -back)):
    light = bpy.data.objects.new(name, bpy.data.lights.new(name, "SUN"))
    scene.collection.objects.link(light)
    light.data.energy, light.data.angle, light.lightgroup = math.pi, 0.35, name
    light.rotation_euler = way.to_track_quat("Z", "Y").to_euler()

render = scene.render
render.engine, render.film_transparent, render.resolution_percentage = "CYCLES", True, 100
render.resolution_x = render.resolution_y = PIXELS
for name, value in dict(device="CPU", samples=SAMPLES, use_denoising=False, volume_bounces=3, max_bounces=4,
                        volume_step_rate=1.0, volume_max_steps=256, use_adaptive_sampling=True,
                        adaptive_threshold=0.03).items():
    setattr(scene.cycles, name, value)
scene.use_nodes = True
tree = scene.node_tree
tree.nodes.clear()
layers = tree.nodes.new("CompositorNodeRLayers")
tree.links.new(layers.outputs["Image"], tree.nodes.new("CompositorNodeComposite").inputs[0])
files = tree.nodes.new("CompositorNodeOutputFile")
files.base_path = OUT + "/exr"
files.format.file_format, files.format.color_mode, files.format.color_depth = "OPEN_EXR", "RGBA", "16"
files.file_slots.clear()
for name in (*SIDES, "heat", "alpha"):
    files.file_slots.new(name + "_")
    calm = tree.nodes.new("CompositorNodeDenoise")
    calm.use_hdr = True
    tree.links.new(layers.outputs["Alpha" if name == "alpha" else "Combined_" + name], calm.inputs["Image"])
    tree.links.new(calm.outputs[0], files.inputs[len(files.file_slots) - 1])


def read(name, picture):
    image = bpy.data.images.load(f"{OUT}/exr/{name}_{picture:04d}.exr")
    values = np.empty(PIXELS * PIXELS * 4, np.float32)
    image.pixels.foreach_get(values)
    bpy.data.images.remove(image)
    return values.reshape(PIXELS, PIXELS, 4)[::-1, :, 0]


film = np.zeros((PICTURES, PIXELS, PIXELS, 8), np.float16)
for number in range(PICTURES):
    picture = number + 1 + BEFORE
    scene.frame_set(picture)
    bpy.ops.render.render(write_still=False)
    film[number] = np.stack([read(name, picture) for name in
                             ("right", "left", "top", "alpha", "bottom", "front", "back", "heat")], -1)
np.save(os.path.join(FOLDER, f"{KIND}-{RESOLUTION}-{PIXELS}.npy"), film)
