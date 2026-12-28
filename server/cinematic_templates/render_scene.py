"""Generic Cinti DEX cinematic renderer for Blender 4.5+.

Invoked by ``server/cinematic.py``:

    blender -b --factory-startup --python render_scene.py -- \
      --plan render-plan.json --out <dir> --renderer EEVEE \
      --samples 64 --report render-report.json

The plan is resolved by Python; this script only imports assets, applies the
atlas material mapping, builds lights and a keyframed camera, and renders PNGs.
"""

import argparse
import json
import math
import os
import re
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector


def utcnow():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--renderer", default="EEVEE")
    parser.add_argument("--samples", type=int, default=64)
    parser.add_argument("--report", required=True)
    return parser.parse_args(argv)


def to_blender(point):
    """Godot Y-up (x, y, z) -> Blender Z-up (x, -z, y)."""
    x, y, z = (float(value) for value in point)
    return (x, -z, y)


def load_plan(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    return scene


def image_for(path):
    return bpy.data.images.load(str(path), check_existing=True)


def make_material(image_path, name=None, mapping_scale=None):
    image = image_for(image_path)
    material = bpy.data.materials.new(name or ("DEX " + os.path.basename(str(image_path))))
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = image
    texture.interpolation = "Linear"
    links.new(texture.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value = 0.85
    bsdf.inputs["Metallic"].default_value = 0.0
    if mapping_scale:
        mapping = nodes.new("ShaderNodeMapping")
        coords = nodes.new("ShaderNodeTexCoord")
        mapping.inputs["Scale"].default_value = mapping_scale
        links.new(coords.outputs["Generated"], mapping.inputs["Vector"])
        links.new(mapping.outputs["Vector"], texture.inputs["Vector"])
    return material


class MaterialCache:
    def __init__(self, atlas, texture_map):
        self.atlas = atlas
        self.texture_map = [(str(item.get("key") or "").lower(),
                             str(item.get("path") or ""))
                            for item in texture_map if item.get("path")]
        self.cache = {}

    def image_for_material(self, material_name):
        lowered = str(material_name or "").lower()
        for key, path in self.texture_map:
            if key and key in lowered:
                return path
        if self.atlas:
            return self.atlas
        if self.texture_map:
            return self.texture_map[0][1]
        return None

    def for_path(self, path, mapping_scale=None):
        key = (str(path), tuple(mapping_scale or ()))
        if key not in self.cache:
            self.cache[key] = make_material(path, mapping_scale=mapping_scale)
        return self.cache[key]


def assign_materials(obj, cache, atlas):
    if obj.type != "MESH":
        return
    slots = list(obj.material_slots)
    if not slots:
        if atlas:
            obj.data.materials.append(cache.for_path(atlas))
        return
    for slot in slots:
        current = slot.material.name if slot.material else ""
        path = cache.image_for_material(current)
        if path:
            slot.material = cache.for_path(path)


RETARGET_SOURCE_TO_TARGET = {
    "Hips": "Pelvis",
    "Spine_01": "spine_01",
    "Spine_02": "spine_02",
    "Spine_03": "spine_03",
    "Neck": "neck_01",
    "Head": "head",
    "Eyes": "eyes",
    "Eyebrows": "eyebrows",
    "Clavicle_L": "clavicle_l",
    "Shoulder_L": "UpperArm_L",
    "Elbow_L": "lowerarm_l",
    "Hand_L": "Hand_L",
    "Clavicle_R": "clavicle_r",
    "Shoulder_R": "UpperArm_R",
    "Elbow_R": "lowerarm_r",
    "Hand_R": "Hand_R",
    "UpperLeg_L": "Thigh_L",
    "LowerLeg_L": "calf_l",
    "Ankle_L": "Foot_L",
    "Ball_L": "ball_l",
    "Toes_L": "toes_l",
    "UpperLeg_R": "Thigh_R",
    "LowerLeg_R": "calf_r",
    "Ankle_R": "Foot_R",
    "Ball_R": "ball_r",
    "Toes_R": "toes_r",
}


def retarget_idle(armature, idle_path, scene):
    """Apply the idle clip to the imported character armature."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(
        filepath=idle_path,
        use_anim=True,
        automatic_bone_orientation=True,
    )
    new_objects = [obj for obj in bpy.data.objects if obj not in before]
    clip = next((obj for obj in new_objects
                 if obj.type == "ARMATURE" and obj.animation_data
                 and obj.animation_data.action), None)
    if clip is None:
        for obj in new_objects:
            bpy.data.objects.remove(obj, do_unlink=True)
        return False
    action = clip.animation_data.action.copy()
    for curve in list(action.fcurves):
        path = curve.data_path
        if "rotation_quaternion" not in path:
            action.fcurves.remove(curve)
            continue
        match = re.search(r'pose\.bones\["([^"]+)"\]', path)
        target = RETARGET_SOURCE_TO_TARGET.get(match.group(1)) if match else None
        if not target:
            action.fcurves.remove(curve)
            continue
        curve.data_path = path.replace(f'"{match.group(1)}"', f'"{target}"')
        for modifier in list(curve.modifiers):
            curve.modifiers.remove(modifier)
        curve.modifiers.new("CYCLES")
    action.name = "DEX_Idle_" + armature.name
    action.use_fake_user = True
    if armature.animation_data is None:
        armature.animation_data_create()
    armature.animation_data.action = action
    if getattr(action, "slots", None):
        try:
            armature.animation_data.action_slot = action.slots[0]
        except (AttributeError, TypeError):
            pass
    for obj in new_objects:
        bpy.data.objects.remove(obj, do_unlink=True)
    scene.frame_set(scene.frame_start)
    return True


def pose_arms(armature, angle=55.0):
    """Lower the Synty T-pose arms into a relaxed A-pose for the camera."""
    for side, sign in (("L", 1.0), ("R", -1.0)):
        bone = armature.pose.bones.get(f"UpperArm_{side}")
        if bone is None:
            continue
        axis = (bone.bone.matrix_local.to_quaternion().inverted()
                @ Vector((0.0, 1.0, 0.0))).normalized()
        bone.rotation_mode = "QUATERNION"
        bone.rotation_quaternion = Quaternion(axis, math.radians(sign * angle))


def import_anchor(anchor, cache, atlas, scene):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(
        filepath=anchor["model"],
        use_anim=False,
        automatic_bone_orientation=True,
    )
    new_objects = [obj for obj in bpy.data.objects if obj not in before]
    empty = bpy.data.objects.new("ANCHOR_" + anchor["id"], None)
    scene.collection.objects.link(empty)
    for obj in new_objects:
        if obj.parent is None:
            obj.parent = empty
            obj.matrix_parent_inverse = Matrix.Identity(4)
    rotation = anchor.get("rotation") or [0, 0, 0]
    empty.location = to_blender(anchor["position"])
    empty.rotation_euler[2] = math.radians(float(rotation[1] if len(rotation) > 1 else 0))
    scale = float(anchor.get("scale") or 1.0)
    empty.scale = (scale, scale, scale)
    for obj in new_objects:
        assign_materials(obj, cache, atlas)
        if obj.type == "ARMATURE" and anchor.get("role") in ("player", "enemy"):
            pose_arms(obj)
    return new_objects


def build_ground(scene, ground, cache):
    if not ground:
        return
    bpy.ops.mesh.primitive_plane_add(size=80.0, location=(0, 0, 0))
    plane = bpy.context.active_object
    plane.name = "DEX_Ground"
    material = cache.for_path(ground, mapping_scale=(20.0, 20.0, 1.0))
    plane.data.materials.clear()
    plane.data.materials.append(material)


def build_lights(scene, lights):
    for index, item in enumerate(lights or []):
        kind = str(item.get("type") or "sun").lower()
        data = bpy.data.lights.new(f"DEX_Light_{index}", type="SUN" if kind == "sun" else "AREA")
        data.energy = float(item.get("energy") or 1.0)
        color = item.get("color") or [1.0, 1.0, 1.0]
        data.color = tuple(float(value) for value in color)
        obj = bpy.data.objects.new(f"DEX_Light_{index}", data)
        scene.collection.objects.link(obj)
        rotation = item.get("rotation") or [0, 0, 0]
        obj.rotation_euler = tuple(math.radians(float(value)) for value in rotation)
        if kind == "sun":
            data.angle = math.radians(float(item.get("angle") or 3.0))
            obj.location = (0, 0, 10)
        else:
            data.shape = "SQUARE"
            data.size = float(item.get("size") or 2.0)
            location = item.get("location") or [0, 4, 0]
            obj.location = to_blender(location)


def build_world(scene, environment):
    world = bpy.data.worlds.new("DEX_World")
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputWorld")
    background = nodes.new("ShaderNodeBackground")
    color = environment.get("world_color") or [0.55, 0.66, 0.78]
    background.inputs["Color"].default_value = (
        float(color[0]), float(color[1]), float(color[2]), 1.0)
    background.inputs["Strength"].default_value = float(environment.get("strength") or 0.6)
    links.new(background.outputs["Background"], output.inputs["Surface"])
    scene.world = world


def build_camera(scene, shots):
    camera_data = bpy.data.cameras.new("DEX_Camera")
    camera = bpy.data.objects.new("DEX_Camera", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    target = bpy.data.objects.new("DEX_CameraTarget", None)
    scene.collection.objects.link(target)
    constraint = camera.constraints.new("TRACK_TO")
    constraint.target = target
    constraint.track_axis = "TRACK_NEGATIVE_Z"
    constraint.up_axis = "UP_Y"

    easing_by_frame = {}
    lens_frames = set()
    for shot in shots:
        for keyframe in shot["camera"]["keyframes"]:
            frame = int(shot["start_frame"]) + int(keyframe.get("frame") or 0)
            easing_by_frame[frame] = str(keyframe.get("easing") or "ease_in_out")
            lens_frames.add(frame)
            camera.location = to_blender(keyframe["position"])
            camera.keyframe_insert("location", frame=frame)
            target.location = to_blender(keyframe["target"])
            target.keyframe_insert("location", frame=frame)
            camera_data.lens = float(keyframe.get("lens") or 35.0)
            camera_data.keyframe_insert("lens", frame=frame)

    def set_interpolation(obj):
        if not obj.animation_data or not obj.animation_data.action:
            return
        for curve in obj.animation_data.action.fcurves:
            for point in curve.keyframe_points:
                frame = int(round(point.co.x))
                easing = easing_by_frame.get(frame, "ease_in_out")
                if easing == "linear":
                    point.interpolation = "LINEAR"
                else:
                    point.interpolation = "BEZIER"
                    point.handle_left_type = "AUTO_CLAMPED"
                    point.handle_right_type = "AUTO_CLAMPED"

    set_interpolation(camera)
    set_interpolation(target)
    set_interpolation(camera_data)
    return camera


def configure_render(scene, plan, renderer, samples, out_dir):
    render = plan.get("render") or {}
    engine = str(renderer or "EEVEE").upper()
    if engine in ("EEVEE", "EEVEE_NEXT", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = "BLENDER_EEVEE_NEXT"
        except TypeError:
            scene.render.engine = "BLENDER_EEVEE"
        if hasattr(scene, "eevee"):
            scene.eevee.taa_render_samples = int(samples)
    elif engine == "CYCLES":
        scene.render.engine = "CYCLES"
        scene.cycles.samples = int(samples)
        scene.cycles.device = "CPU"
    else:
        raise ValueError(f"unknown renderer: {renderer}")

    scene.render.resolution_x = int(plan["width"])
    scene.render.resolution_y = int(plan["height"])
    scene.render.resolution_percentage = int(render.get("resolution_percentage") or 100)
    scene.render.fps = int(plan["fps"])
    scene.render.fps_base = 1.0
    scene.frame_start = int(plan["frame_start"])
    scene.frame_end = int(plan["frame_end"])
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 15
    scene.render.filepath = str(Path(out_dir) / "frames") + os.sep
    scene.render.use_file_extension = True
    scene.render.film_transparent = False
    try:
        scene.view_settings.view_transform = str(render.get("view_transform") or "AgX")
    except TypeError:
        pass


def write_report(path, report):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")


def run():
    args = parse_args()
    plan = load_plan(args.plan)
    out_dir = os.path.abspath(args.out)
    os.makedirs(os.path.join(out_dir, "frames"), exist_ok=True)
    report = {
        "schema": "cinti-dex.blender-render/1",
        "started_at": utcnow(),
        "blender_version": bpy.app.version_string,
        "renderer_requested": args.renderer,
        "samples": args.samples,
        "frames_expected": int(plan["frame_end"]) - int(plan["frame_start"]) + 1,
        "anchors": len(plan["scene"]["anchors"]),
        "shots": [shot["id"] for shot in plan["shots"]],
        "missing": list(plan.get("missing") or []),
        "warnings": [],
    }
    try:
        scene = reset_scene()
        scene.render.fps = int(plan["fps"])
        scene.frame_start = int(plan["frame_start"])
        scene.frame_end = int(plan["frame_end"])
        build_world(scene, plan["scene"].get("environment") or {})
        build_lights(scene, plan["scene"].get("lights") or [])
        cache = MaterialCache(plan["scene"].get("atlas"), plan["scene"].get("textures") or [])
        for anchor in plan["scene"]["anchors"]:
            try:
                import_anchor(anchor, cache, plan["scene"].get("atlas"), scene)
            except Exception as exc:  # noqa: BLE001
                report["warnings"].append(f"{anchor['id']}: {exc}")
        build_ground(scene, plan["scene"].get("ground"), cache)
        build_camera(scene, plan["shots"])
        configure_render(scene, plan, args.renderer, args.samples, out_dir)
        report["engine"] = scene.render.engine
        report["materials"] = len(cache.cache)
        report["camera"] = scene.camera.name if scene.camera else None
        bpy.ops.render.render(animation=True)
        frames = sorted(
            name for name in os.listdir(os.path.join(out_dir, "frames"))
            if name.lower().endswith(".png"))
        report["frames_rendered"] = len(frames)
        report["last_frame"] = frames[-1] if frames else None
        report["status"] = "pass" if len(frames) == report["frames_expected"] else "fail"
    except Exception as exc:  # noqa: BLE001
        report["status"] = "fail"
        report["error"] = str(exc)
        report["traceback"] = traceback.format_exc()
        write_report(args.report, report)
        traceback.print_exc()
        return 1
    report["finished_at"] = utcnow()
    write_report(args.report, report)
    if report["status"] != "pass":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(run())