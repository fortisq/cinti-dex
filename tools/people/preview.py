"""Pictures of finished people, drawn by the processor (never the graphics card).

    blender -b --factory-startup --python preview.py -- <picture.png> <one.glb> [<two.glb> ...] [--face] [--turn 18] [--clip run --at 0,0.3]
"""

import math
import sys

import bpy
from mathutils import Vector


def main():
    said = sys.argv[sys.argv.index("--") + 1:]

    def option(name):
        if name not in said:
            return None
        place = said.index(name)
        return (said.pop(place), said.pop(place))[1]

    clip, moments = option("--clip"), option("--at") or "0"
    turn = math.radians(float(option("--turn") or 18))
    face = "--face" in said
    picture, *files = [word for word in said if word != "--face"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    moments = [float(moment) for moment in moments.split(",")]
    shown = [(path, moment) for path in files for moment in moments]
    gap = 0.62 if face else 1.15
    height = 0.0
    right = Vector((math.cos(turn), math.sin(turn), 0.0))
    for number, (path, moment) in enumerate(shown):
        before = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=path, disable_bone_shape=True)
        new = [thing for thing in scene.objects if thing not in before]
        rig = next(thing for thing in new if thing.type == "ARMATURE")
        if clip:
            track = next(track for track in rig.animation_data.nla_tracks if track.name.split(".")[0] == clip)
            for other in rig.animation_data.nla_tracks:
                other.mute = True
            action = track.strips[0].action
            rig.animation_data.action = action
            if len(action.slots):
                rig.animation_data.action_slot = action.slots[0]
            first, last = action.frame_range
            scene.frame_set(int(first + (last - first) * moment))
            # Freeze the pose, so that every copy can show another moment.
            graph = bpy.context.evaluated_depsgraph_get()
            for thing in [thing for thing in new if thing.type == "MESH"]:
                still = bpy.data.objects.new("still", bpy.data.meshes.new_from_object(thing.evaluated_get(graph)))
                still.matrix_world = thing.matrix_world
                scene.collection.objects.link(still)
                still.location += right * (number * gap)
                height = max(height, max((still.matrix_world @ v.co).z for v in still.data.vertices))
            for thing in new:
                bpy.data.objects.remove(thing, do_unlink=True)
        else:
            for thing in new:
                if thing.parent is None:
                    thing.location += right * (number * gap)
            bpy.context.view_layer.update()
            height = max([height] + [(thing.matrix_world @ Vector(corner)).z for thing in new if thing.type == "MESH"
                                     for corner in thing.bound_box])
    middle = (len(shown) - 1) * gap / 2
    bpy.ops.mesh.primitive_plane_add(size=60)
    ground = bpy.data.materials.new("ground")
    ground.use_nodes = True
    ground.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.32, 0.32, 0.3, 1)
    bpy.context.object.data.materials.append(ground)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.data.angle = 3.2, 0.03
    sun.rotation_euler = (math.radians(48), 0, math.radians(-32))
    scene.collection.objects.link(sun)
    world = bpy.data.worlds.new("sky")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.62, 0.72, 0.85, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.65
    scene.world = world
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    scene.collection.objects.link(camera)
    wide, tall = (len(shown) * gap, 0.56) if face else (len(shown) * gap + 0.4, 2.1)
    camera.data.type, camera.data.ortho_scale = "ORTHO", max(wide, tall)
    aim = right * middle + Vector((0.0, 0.0, height - 0.2 if face else 0.98))
    camera.location = aim + Vector((math.sin(turn) * 8, -math.cos(turn) * 8, 0.0 if face else 0.9))
    camera.rotation_euler = (aim - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.device, scene.cycles.samples, scene.cycles.use_denoising = "CPU", 20, True
    scene.render.threads_mode, scene.render.threads = "FIXED", 5
    scene.view_settings.view_transform = "Standard"
    scale = min(1900 / wide, (620 if face else 700) / tall)
    scene.render.resolution_x, scene.render.resolution_y = int(wide * scale), int(tall * scale)
    scene.render.filepath = picture
    bpy.ops.render.render(write_still=True)


main()
