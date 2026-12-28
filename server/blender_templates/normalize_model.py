"""Blender headless model normaliser.

Invoked by the DEX Unity adapter:

    blender.exe -b --factory-startup --python normalize_model.py -- \
      --input <source> --output <fbx> --role player --target-height 1.8 \
      --report <json>

The script imports the source, applies transforms, cleans/merges geometry,
recalculates normals, creates UVs if missing, scales to the role target height,
moves the pivot to the base centre, exports FBX for Unity, and writes validation
evidence as JSON.
"""

import argparse
import bmesh
import bpy
import hashlib
import json
import math
import os
import re
import sys
from datetime import datetime, timezone
from mathutils import Matrix, Quaternion, Vector

# Clips are kept at this many pictures a second, whatever their file uses.
CLIP_FPS = 30


def utcnow():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--role", default="prop")
    parser.add_argument("--target-height", type=float, default=1.0)
    parser.add_argument("--target-longest", type=float, default=0.0,
                        help="for flat things: how long the longest side becomes, in metres")
    parser.add_argument("--lay", choices=("", "flat", "upright", "over", "back", "face", "on-left", "on-right"), default="",
                        help="a card lies, a poster hangs, however its file has it")
    parser.add_argument("--report", required=True)
    parser.add_argument("--static", action="store_true")
    parser.add_argument("--as-made", action="store_true",
                        help="a model made for games: its surfaces are not repaired")
    parser.add_argument("--animation", action="append", default=[])
    return parser.parse_args(argv)


def _bones():
    """A bone of the Synty clips: the same bone of the Synty characters of today."""
    names = {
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
    for base, count in (("Thumb", 3), ("IndexFinger", 4), ("Finger", 4)):
        lower = base[0].lower() + base[1:]
        for number in range(1, count + 1):
            suffix = f"{number:02d}"
            names[f"{base}_{suffix}"] = f"{lower}_{suffix}_l"
            names[f"{base}_{suffix}_1"] = f"{lower}_{suffix}_r"
    return names


BONES = _bones()


def animation_bone_map(target_bones):
    by_name = {name.lower(): name for name in target_bones}
    resolved = {}
    for source, target in BONES.items():
        # Some characters use the clip rig's own bone names.
        actual = by_name.get(target.lower()) or by_name.get(source.lower())
        if actual:
            resolved[source] = actual
    return resolved


CORE_BONES = ("Hips", "Spine_01", "Shoulder_L", "Shoulder_R", "Elbow_L", "Elbow_R",
              "UpperLeg_L", "UpperLeg_R", "LowerLeg_L", "LowerLeg_R")


def clip_bones(target_bones, clip_bones_):
    """Which bone of the clip moves which bone of the character: {character: clip}.

    Two kinds of clip rigs are known: Synty's own (Hips, Shoulder_L) and the usual one of
    Unreal (pelvis, upperarm_l), which names most bones as the Synty characters do.
    """
    mapping = {target: source for source, target in animation_bone_map(target_bones).items()
               if source in clip_bones_}
    if "Hips" in mapping.values():
        return mapping, "Hips"
    there = {name.lower(): name for name in clip_bones_}
    names = {"indexfinger": "index", "finger": "middle"}
    mapping = {}
    for source, target in animation_bone_map(target_bones).items():
        # The Synty characters of today carry Unreal's names, except for the fingers.
        usual = BONES[source].lower()
        finger = usual.split("_")[0]
        found = there.get(usual.replace(finger, names.get(finger, finger), 1))
        if found:
            mapping[target] = found
    return mapping, there.get("pelvis", "pelvis")


FINGER = re.compile(r"(thumb|index|middle|ring|pinky)_(0[123])_([lr])$", re.IGNORECASE)


def finger_bones(target_bones, clip_bones_):
    """Fingers with Unreal's names: {character: clip}. Synty's rig has a thumb, an index finger
    and one more; that one leads all the others."""
    there = {name.lower(): name for name in clip_bones_}
    found = {}
    for name in target_bones:
        parts = FINGER.match(name)
        if not parts:
            continue
        finger, number, side = (part.lower() for part in parts.groups())
        usual = {"thumb": "thumb", "index": "indexfinger"}.get(finger, "finger")
        source = there.get(name.lower()) or there.get(f"{usual}_{number}" + ("_1" if side == "r" else ""))
        if source:
            found[name] = source
    return found


SLANT = math.radians(12)  # arms that hang lower than this were not made in a T-pose


def own_tpose(armature, mapping):
    """How the bones of this character stand in a T-pose: {bone: rotation in the armature}.

    Synty's characters are made in a T-pose, so that is how they are at rest. MakeHuman's
    people hold their arms slanting down, which bends the shoulders better; the turns of a
    clip count from the T-pose, so work out where the bones of these people would be in one.
    """
    bones = armature.data.bones
    rest = {bone.name: bone.matrix_local.to_quaternion() for bone in bones}
    world = armature.matrix_world

    def at(name):
        return world @ bones[name].head_local

    corrected = {}  # bone -> turn in the world
    for side, end in (("L", "_l"), ("R", "_r")):
        arm = [mapping.get(f"{part}_{side}") for part in ("Shoulder", "Elbow", "Hand")]
        if None in arm:
            return rest
        reach = at(arm[2]) - at(arm[0])
        out = Vector((math.copysign(1.0, reach.x), 0.0, 0.0))
        if reach.angle(out) < SLANT:
            return rest
        fingers = {}
        for bone in bones:
            parts = FINGER.match(bone.name)
            if parts and bone.name.lower().endswith(end):
                fingers.setdefault(parts.group(1).lower(), []).append(bone.name)
        for name in fingers:
            fingers[name].sort()

        def line_up(chain, wanted, turned):
            for bone, following in zip(chain, chain[1:] + [None]):
                tip = at(following) if following else world @ bones[bone].tail_local
                turned = (turned @ (tip - at(bone))).rotation_difference(wanted) @ turned
                corrected[bone] = turned
            return turned

        turned = line_up(arm[:2] + [arm[2]], out, Quaternion())
        first = {name: at(chain[0]) for name, chain in fingers.items()}
        if {"index", "middle", "pinky"} <= set(first):
            # The palm looks down: fingers outwards, the index finger in front.
            ahead = (first["middle"] - at(arm[2])).normalized()
            across = first["index"] - first["pinky"]
            across = (across - ahead * across.dot(ahead)).normalized()
            front = Vector((0.0, -1.0, 0.0))
            is_now = Matrix((ahead, across, ahead.cross(across))).transposed()
            wanted = Matrix((out, front, out.cross(front))).transposed()
            turned = corrected[arm[2]] = (wanted @ is_now.inverted()).to_quaternion()
        for name, chain in fingers.items():
            if name == "thumb":
                corrected.update(dict.fromkeys(chain, turned))
            else:
                line_up(chain, out, turned)
        leg = [mapping.get(f"{part}_{side}") for part in ("UpperLeg", "LowerLeg", "Ankle")]
        if None not in leg:
            down = Vector((0.0, 0.0, -1.0))
            thigh = (at(leg[1]) - at(leg[0])).rotation_difference(down)
            corrected[leg[0]] = thigh
            corrected[leg[1]] = (thigh @ (at(leg[2]) - at(leg[1]))).rotation_difference(down) @ thigh
    turn = world.to_quaternion()
    return {name: (turn.inverted() @ corrected[name] @ turn @ own if name in corrected else own)
            for name, own in rest.items()}


def play(armature, action):
    """Let exactly this action move the armature."""
    data = armature.animation_data
    for track in data.nla_tracks:
        track.mute = True
    data.action = action
    if getattr(data, "action_slot", True) is None and len(action.slots):
        data.action_slot = action.slots[0]


def read_tpose(source_armature, actions):
    """The T-pose of a clip rig: out of the clip file when it brings one, else Synty's."""
    own = next((action for action in actions if "tpose" in action.name.lower()), None)
    if own is None:
        return load_tpose()
    play(source_armature, own)
    bpy.context.scene.frame_set(int(own.frame_range[0]))
    world = source_armature.matrix_world
    rotations = {bone.name: (world @ bone.matrix).to_quaternion()
                 for bone in source_armature.pose.bones}
    hips = next(bone for bone in source_armature.pose.bones if bone.name.lower() == "pelvis")
    return rotations, (world @ hips.matrix).to_translation().z


def load_tpose():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "synty_polygon_tpose.json")
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    return ({name: Quaternion(value) for name, value in data["rotations"].items()},
            float(data["hips_height"]))


def bake_retargeted_action(source_action, source_armature, target_armature, name, report,
                           reference=None):
    """Pose the character like the clip, frame by frame.

    The clip rig and the characters have different bone axes, and a clip file has no
    T-pose: its rest pose is its own first frame. Copying local rotations therefore
    leaves the character in a T-pose with wobbling limbs. Instead, take how far each
    clip bone has turned away from the rig's real T-pose, in world space, and turn the
    character's bone by the same amount from its own T-pose.
    """
    if source_armature is None:
        return None
    tpose, tpose_hips = reference or load_tpose()
    target_names = {bone.name for bone in target_armature.data.bones}
    mapping = animation_bone_map(target_names)
    pairs, hips_source = clip_bones(target_names, {bone.name for bone in source_armature.pose.bones})
    pairs = {**finger_bones(target_names, {bone.name for bone in source_armature.pose.bones}), **pairs}
    pairs = {target: source for target, source in pairs.items() if source in tpose}
    missing = [bone for bone in CORE_BONES if mapping.get(bone) not in pairs]
    if missing:
        report["warnings"].append(
            f"clip {name} skipped: its skeleton does not match the character "
            f"(missing {', '.join(missing[:4])})")
        return None

    scene = bpy.context.scene
    first, last = (int(round(value)) for value in source_action.frame_range)
    step = scene.render.fps / scene.render.fps_base / CLIP_FPS
    root_name = next((bone.name for bone in source_armature.pose.bones
                      if bone.name.lower() == "root" and bone.name in tpose), None)
    target_world = target_armature.matrix_world.to_quaternion()
    to_target = target_armature.matrix_world.inverted()
    rest = {bone.name: bone.matrix_local.to_quaternion()
            for bone in target_armature.data.bones}
    stand = own_tpose(target_armature, mapping)
    ordered = []
    pending = [bone for bone in target_armature.data.bones if bone.parent is None]
    while pending:
        bone = pending.pop(0)
        ordered.append(bone)
        pending.extend(bone.children)
    hips = target_armature.data.bones[mapping["Hips"]]
    hips_rest = target_armature.matrix_world @ hips.head_local
    size = hips_rest.z / tpose_hips

    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    target_armature.animation_data.action = action
    for pose_bone in target_armature.pose.bones:
        pose_bone.rotation_mode = "QUATERNION"
        pose_bone.matrix_basis.identity()
    previous = {}
    for frame in range(first, first + int(round((last - first) / step)) + 1):
        moment = first + (frame - first) * step
        scene.frame_set(int(moment), subframe=moment - int(moment))
        source_world = source_armature.matrix_world
        root = source_armature.pose.bones.get(root_name) if root_name else None
        # Relative to Root, so clips with root motion play on the spot.
        root_turn = Quaternion()
        root_place = Vector((0.0, 0.0, 0.0))
        if root is not None:
            root_matrix = source_world @ root.matrix
            root_turn = root_matrix.to_quaternion() @ tpose[root_name].inverted()
            root_place = root_matrix.to_translation()
        posed = {}
        for bone in ordered:
            parent = bone.parent
            if parent is None:
                inherited = rest[bone.name]
            else:
                inherited = (posed[parent.name] @ rest[parent.name].inverted()
                             @ rest[bone.name])
            source_name = pairs.get(bone.name)
            if source_name is None:
                posed[bone.name] = inherited
                continue
            matrix = source_world @ source_armature.pose.bones[source_name].matrix
            turn = (root_turn.inverted() @ matrix.to_quaternion()
                    @ tpose[source_name].inverted())
            wanted = target_world.inverted() @ turn @ target_world @ stand[bone.name]
            posed[bone.name] = wanted
            pose_bone = target_armature.pose.bones[bone.name]
            local = (inherited.inverted() @ wanted).normalized()
            if bone.name in previous:
                local.make_compatible(previous[bone.name])
            previous[bone.name] = local
            pose_bone.rotation_quaternion = local
            pose_bone.keyframe_insert("rotation_quaternion", frame=frame - first)
        source_hips = source_world @ source_armature.pose.bones[hips_source].matrix
        offset = root_turn.inverted() @ (source_hips.to_translation() - root_place)
        place = Vector((hips_rest.x + offset.x * size, hips_rest.y + offset.y * size,
                        offset.z * size))
        pose_hips = target_armature.pose.bones[hips.name]
        moved = (to_target @ place) - hips.head_local
        pose_hips.location = rest[hips.name].inverted() @ moved
        pose_hips.keyframe_insert("location", frame=frame - first)

    bpy.data.actions.remove(source_action)
    report["retargeted_actions"] = report.get("retargeted_actions", 0) + 1
    report["retargeted_bones"] = report.get("retargeted_bones", 0) + len(pairs)
    report["retarget_method"] = "world-space-tpose/1"
    return action


def bring_in(path):
    """Import a file that holds movements: (its armature, its new actions, all its objects)."""
    before_objects = set(bpy.context.scene.objects)
    before_actions = set(bpy.data.actions)
    if os.path.splitext(path)[1].lower() in (".glb", ".gltf"):
        bpy.context.scene.render.fps, bpy.context.scene.render.fps_base = CLIP_FPS, 1.0
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        bpy.ops.import_scene.fbx(filepath=path, use_anim=True, ignore_leaf_bones=True)
    objects = [item for item in bpy.context.scene.objects if item not in before_objects]
    actions = [action for action in bpy.data.actions if action not in before_actions]
    return next((item for item in objects if item.type == "ARMATURE"), None), actions, objects


def keep_clip(target, action, name):
    """Store a finished action, so the export writes it as one clip of this name."""
    track = target.animation_data.nla_tracks.new()
    track.name = name
    track.strips.new(name, 0, action).name = name
    target.animation_data.action = None
    track.mute = True


def import_animations(paths, report):
    armatures = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
    if not armatures:
        report["warnings"].append("animation clips supplied but the model has no armature")
        return 0
    target = armatures[0]
    target.animation_data_create()
    imported = 0
    skins = [obj for obj in bpy.context.scene.objects if obj.type == "MESH" and not obj.hide_viewport]
    for obj in skins:
        obj.hide_viewport = True  # else every picture of every clip bends them, unseen
    for path in paths:
        try:
            source_armature, new_actions, new_objects = bring_in(path)
        except Exception as exc:  # noqa: BLE001
            report["warnings"].append(f"animation import failed for {path}: {exc}")
            continue
        stem = os.path.splitext(os.path.basename(path))[0]
        reference = None
        moves = [action for action in new_actions if "tpose" not in action.name.lower()]
        if source_armature is None:
            report["warnings"].append(f"no source armature for {path}")
            moves = []
        elif len(moves) < len(new_actions):
            reference = read_tpose(source_armature, new_actions)
        for index, action in enumerate(moves):
            tag = stem if len(moves) == 1 else f"{stem}_{index}"
            play(source_armature, action)
            baked = bake_retargeted_action(action, source_armature, target, tag, report, reference)
            if baked is not None:
                keep_clip(target, baked, tag)
                imported += 1
        target.animation_data.action = None
        for obj in new_objects:
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception:  # noqa: BLE001
                pass
    for obj in skins:
        obj.hide_viewport = False
    for track in target.animation_data.nla_tracks:
        track.mute = False
    bpy.context.scene.render.fps, bpy.context.scene.render.fps_base = CLIP_FPS, 1.0
    report["steps"].append("import-animations")
    report["animation_clips"] = imported
    return imported


def stand_on_the_ground(armature, meshes, report):
    """Nobody sinks into the ground, standing or lying.

    The hips of a clip are as high as its own figure needs. Other feet are thicker: raise a whole
    clip by what its lowest foot lacks. Who lies has no feet to go by: he rests on the lower
    part of his body, picture by picture. Not on its lowest point, for pouches, skirts and
    fingers give way; on one of them everything else would hover.
    """
    bones = {bone.name.lower(): bone for bone in armature.pose.bones}
    hips = bones.get("pelvis") or bones.get("hips")
    balls = [bones[name] for name in ("ball_l", "ball_r") if name in bones]
    if hips is None or not balls or not armature.animation_data:
        return
    scene, stands = bpy.context.scene, hips.bone.head_local.z
    sole = min(ball.bone.head_local.z for ball in balls)
    upright = hips.bone.matrix_local.to_quaternion().inverted() @ Vector((0.0, 0.0, 1.0))
    followers = [item for obj in meshes for item in obj.modifiers if item.type == "ARMATURE"]
    lying, raised = 0, {}
    tracks = armature.animation_data.nla_tracks
    for track in tracks:
        track.mute = True
    for track in tracks:
        action = track.strips[0].action
        play(armature, action)
        first, last = (int(round(value)) for value in action.frame_range)
        scene.frame_set(last)
        flat = hips.head.z <= 0.45 * stands
        for follower in followers:
            follower.show_viewport = flat              # the bones alone are measured much faster
        places = []
        for frame in range(first, last + 1):
            scene.frame_set(frame)
            short = max(0.0, sole - min(ball.head.z for ball in balls))
            if flat:                                   # from his feet onto his side
                stood = min(1.0, max(0.0, (hips.head.z / stands - 0.35) / 0.35))
                short = stood * short - (1.0 - stood) * resting_height(meshes)
            places.append((frame, hips.location.copy(), short))
        if flat:
            lying += 1
            shorts = [short for _, _, short in places]
            places = [(frame, place, sum(near) / len(near)) for number, (frame, place, _) in enumerate(places)
                      for near in [shorts[max(0, number - 2):number + 3]]]
        else:
            lift = max(short for _, _, short in places)
            places = [(frame, place, lift) for frame, place, _ in places]
            raised[track.name] = round(lift, 3)
        for frame, place, short in places:
            hips.location = place + upright * short
            hips.keyframe_insert("location", frame=frame)
    for follower in followers:
        follower.show_viewport = True
    armature.animation_data.action = None
    for track in tracks:
        track.mute = False
    report["lying_clips_lifted"] = lying
    report["clips_raised_by"] = raised


def resting_height(meshes, part=0.05):
    """So high is the point that this part of all points lies below."""
    graph, heights = bpy.context.evaluated_depsgraph_get(), []
    for obj in meshes:
        shown = obj.evaluated_get(graph)
        mesh = shown.to_mesh()
        points = [0.0] * (3 * len(mesh.vertices))
        mesh.vertices.foreach_get("co", points)
        heights += points[2::3]
        shown.to_mesh_clear()
    return sorted(heights)[int(part * (len(heights) - 1))]


def skin_loose_parts(meshes):
    """A pouch or a sheath that hangs on a bone becomes part of the skin of that bone.

    Scaling and moving the model would tear such a part off: its place is measured from the bone.
    """
    loose = [obj for obj in meshes if obj.parent_type == "BONE" and obj.parent is not None
             and obj.parent.type == "ARMATURE" and obj.parent_bone in obj.parent.data.bones]
    for obj in loose:
        armature, bone = obj.parent, obj.parent_bone
        world = armature.matrix_world
        at_rest = (world @ armature.data.bones[bone].matrix_local
                   @ armature.pose.bones[bone].matrix.inverted() @ world.inverted()
                   @ obj.matrix_world)
        obj.parent_type, obj.parent_bone = "OBJECT", ""
        obj.parent = armature
        obj.matrix_parent_inverse = world.inverted()
        obj.matrix_basis = at_rest
        group = obj.vertex_groups.new(name=bone)
        group.add(range(len(obj.data.vertices)), 1.0, "REPLACE")
        obj.modifiers.new("Armature", "ARMATURE").object = armature
    return len(loose)


def bounds(meshes):
    minimum = Vector((math.inf, math.inf, math.inf))
    maximum = Vector((-math.inf, -math.inf, -math.inf))
    for obj in meshes:
        for corner in obj.bound_box:
            point = obj.matrix_world @ Vector(corner)
            minimum.x = min(minimum.x, point.x)
            minimum.y = min(minimum.y, point.y)
            minimum.z = min(minimum.z, point.z)
            maximum.x = max(maximum.x, point.x)
            maximum.y = max(maximum.y, point.y)
            maximum.z = max(maximum.z, point.z)
    return minimum, maximum


def clean_mesh(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.mesh.remove_doubles(threshold=0.0001)
    bpy.ops.object.mode_set(mode="OBJECT")
    uv_generated = False
    if not obj.data.uv_layers:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project()
        bpy.ops.object.mode_set(mode="OBJECT")
        uv_generated = True
    return uv_generated


def surfaces(meshes):
    """What each material is: its name, the picture it names and how much it covers."""
    found = {}
    for obj in meshes:
        slots = obj.data.materials
        for polygon in obj.data.polygons:
            material = slots[polygon.material_index] if polygon.material_index < len(slots) else None
            if material is None:
                continue
            entry = found.get(material.name)
            if entry is None:
                image = None
                nodes = material.node_tree.nodes if material.node_tree else []
                shader = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
                links = shader.inputs["Base Color"].links if shader else []
                if links and links[0].from_node.type == "TEX_IMAGE":
                    image = links[0].from_node.image
                entry = found[material.name] = {
                    "name": material.name,
                    "image": (image.filepath or image.name) if image else "",
                    "faces": 0,
                }
            entry["faces"] += 1
    return list(found.values())


def non_manifold(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    count = sum(1 for edge in bm.edges if not edge.is_manifold)
    bm.free()
    return count


FLAT = 0.02          # as thin as this against its longest side, a thing is flat


def turn_flat(meshes, how):
    """Lays a thin thing on its back ("flat") or stands it up with its face to the front ("upright")."""
    minimum, maximum = bounds(meshes)
    sides = maximum - minimum
    thin = min(range(3), key=lambda axis: sides[axis])
    if sides[thin] > 0.2 * max(sides) or thin == (2 if how == "flat" else 1):
        return False
    turn = Matrix()
    if thin == 0:                                    # its face looks to the side: first to the front
        turn = Matrix.Rotation(math.radians(-90.0), 4, "Z")
        thin = 1
    if how == "flat" and thin == 1:
        turn = Matrix.Rotation(math.radians(-90.0), 4, "X") @ turn
    elif how == "upright" and thin == 2:
        turn = Matrix.Rotation(math.radians(90.0), 4, "X") @ turn
    for obj in meshes:
        obj.data.transform(obj.matrix_world.inverted() @ turn @ obj.matrix_world)
    return True


# A model that was saved lying down or on its head: what is turned to make it stand, about which axis and how far.
STANDS_UP = {"over": ("X", 180.0), "back": ("X", 90.0), "face": ("X", -90.0), "on-left": ("Y", -90.0), "on-right": ("Y", 90.0)}


def stand_up(meshes, how):
    """Puts a model on its foot that lies or stands on its head in its file."""
    axis, angle = STANDS_UP[how]
    turn = Matrix.Rotation(math.radians(angle), 4, axis)
    for obj in meshes:
        obj.data.transform(obj.matrix_world.inverted() @ turn @ obj.matrix_world)


def main():
    args = parse_args()
    report = {
        "schema": "cinti-dex.normalisation/1",
        "status": "fail",
        "tool": "blender",
        "version": bpy.app.version_string,
        "role": args.role,
        "source": args.input,
        "output": args.output,
        "target_height": args.target_height,
        "started_at": utcnow(),
        "steps": [],
        "warnings": [],
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        extension = os.path.splitext(args.input)[1].lower()
        if extension == ".fbx":
            bpy.ops.import_scene.fbx(filepath=args.input)
        elif extension in (".glb", ".gltf"):
            # Without the balls Blender draws for bones: they would be measured like the model.
            bpy.ops.import_scene.gltf(filepath=args.input, disable_bone_shape=True)
        elif extension == ".obj":
            bpy.ops.wm.obj_import(filepath=args.input)
        else:
            raise RuntimeError("unsupported model format: " + extension)
        report["steps"].append("import")

        meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
        if not meshes:
            raise RuntimeError("no mesh objects imported")
        if skin_loose_parts(meshes):
            report["steps"].append("skin-loose-parts")

        bpy.ops.object.select_all(action="SELECT")
        bpy.context.view_layer.objects.active = meshes[0]
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        report["steps"].append("apply-transforms")

        uv_generated = False
        non_manifold_total = 0
        for obj in meshes if not args.as_made else ():
            if clean_mesh(obj):
                uv_generated = True
            non_manifold_total += non_manifold(obj)
        if not args.as_made:
            report["steps"].append("clean-normals-uv")
        if uv_generated:
            report["warnings"].append("UVs were generated for at least one mesh")

        if args.lay in STANDS_UP:
            stand_up(meshes, args.lay)
            report["steps"].append("stood-up-" + args.lay)
        elif args.lay and turn_flat(meshes, args.lay):
            report["steps"].append("turned-" + args.lay)
        minimum, maximum = bounds(meshes)
        height = maximum.z - minimum.z
        longest = max(maximum - minimum)
        if longest <= 0.0001:
            raise RuntimeError("model has no measurable size")
        if args.target_longest > 0:
            factor = args.target_longest / longest
        elif height < FLAT * longest:
            # A card or a rug has no height to go by: it keeps the size it was made in.
            factor = 1.0 if longest >= 0.01 else 1.0 / longest
        elif args.target_height > 0:
            factor = args.target_height / height
        else:
            # No height asked for: the artist's own size. A model of a few centimetres
            # was saved in other units; make that one metre high.
            factor = 1.0 if height >= 0.1 else 1.0 / height
        report["factor"] = round(factor, 5)
        roots = [obj for obj in bpy.context.scene.objects
                 if obj.parent is None and obj.type in ("MESH", "ARMATURE", "EMPTY")]
        if not roots:
            roots = meshes
        for root in roots:
            root.scale = root.scale * factor
        bpy.ops.object.select_all(action="SELECT")
        bpy.context.view_layer.objects.active = roots[0]
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        report["steps"].append("scale-to-target-height")

        if args.static:
            # Bake the bind pose into a plain static mesh. UE's FBX importer
            # keeps UVs on rigid meshes but drops them for skinned ones, and the
            # adapter still imports the skinned FBX separately for clips.
            if args.target_longest > 0:
                # Eyes, brows and hair are hung on a head: as they were bound to it, not as somebody
                # left the bones when the file was saved (the brows of the children: tilted by eight degrees).
                for obj in bpy.context.scene.objects:
                    if obj.type == "ARMATURE":
                        obj.data.pose_position = "REST"
                bpy.context.view_layer.update()
            for obj in meshes:
                if obj.parent is not None:
                    bpy.ops.object.select_all(action="DESELECT")
                    obj.select_set(True)
                    bpy.context.view_layer.objects.active = obj
                    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
            for obj in meshes:
                bpy.ops.object.select_all(action="DESELECT")
                obj.select_set(True)
                bpy.context.view_layer.objects.active = obj
                for modifier in list(obj.modifiers):
                    if modifier.type == "ARMATURE":
                        try:
                            bpy.ops.object.modifier_apply(modifier=modifier.name)
                        except RuntimeError as exc:
                            report["warnings"].append(
                                "armature modifier apply failed: " + str(exc))
            for obj in [item for item in bpy.context.scene.objects
                        if item.type == "ARMATURE"]:
                bpy.data.objects.remove(obj, do_unlink=True)
            meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
            report["steps"].append("apply-armature-static")

        minimum, maximum = bounds(meshes)
        centre_x = (minimum.x + maximum.x) / 2.0
        centre_y = (minimum.y + maximum.y) / 2.0
        bpy.context.scene.cursor.location = Vector((centre_x, centre_y, minimum.z))
        for obj in meshes:
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
        report["steps"].append("base-centre-pivot")

        minimum, maximum = bounds(meshes)
        dimensions = [round(maximum.x - minimum.x, 4),
                      round(maximum.y - minimum.y, 4),
                      round(maximum.z - minimum.z, 4)]
        poly_count = sum(len(obj.data.polygons) for obj in meshes)
        base_centre = [round((minimum.x + maximum.x) / 2.0, 4),
                       round((minimum.y + maximum.y) / 2.0, 4), round(minimum.z, 4)]
        material_count = sum(len(obj.data.materials) for obj in meshes)

        if not args.static and args.animation:
            import_animations(args.animation, report)
            rigs = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
            if args.as_made and rigs:
                stand_on_the_ground(rigs[0], meshes, report)

        if not args.static and args.animation:
            for armature in [obj for obj in bpy.context.scene.objects
                             if obj.type == "ARMATURE"]:
                for pose_bone in armature.pose.bones:
                    pose_bone.matrix_basis.identity()
                armature.data.pose_position = "POSE"
            report["steps"].append("reset-rest-pose")

        bpy.ops.object.select_all(action="SELECT")
        extension = os.path.splitext(args.output)[1].lower()
        if extension in (".glb", ".gltf"):
            bpy.ops.export_scene.gltf(
                filepath=args.output,
                export_format="GLB" if extension == ".glb" else "GLTF_SEPARATE",
                use_selection=False,
                export_apply=False,
                export_yup=True,
                export_materials="EXPORT",
                export_texcoords=True,
                export_normals=True,
                export_animations=bool(args.animation),
                export_animation_mode="NLA_TRACKS",
                export_nla_strips=True,
                export_rest_position_armature=True,
                export_cameras=False,
                export_lights=False,
            )
            report["steps"].append("export-gltf")
        else:
            bpy.ops.export_scene.fbx(
                filepath=args.output,
                use_selection=False,
                object_types={"MESH", "ARMATURE"},
                apply_scale_options="FBX_SCALE_ALL",
                axis_forward="-Z",
                axis_up="Y",
                bake_anim=False,
                path_mode="COPY",
                embed_textures=True,
            )
            report["steps"].append("export-fbx")
        report.update({
            "status": "pass",
            "completed_at": utcnow(),
            "dimensions": dimensions,
            "base_centre": base_centre,
            "surfaces": surfaces(meshes),
            "poly_count": poly_count,
            "materials": material_count,
            "uv_layers": min((len(obj.data.uv_layers) for obj in meshes), default=0),
            "uv_generated": uv_generated,
            "non_manifold_edges": non_manifold_total,
            "output_bytes": os.path.getsize(args.output) if os.path.exists(args.output) else 0,
            "output_sha256": (
                hashlib.sha256(open(args.output, "rb").read()).hexdigest()
                if os.path.exists(args.output) else None
            ),
        })
        if non_manifold_total:
            report["warnings"].append(f"{non_manifold_total} non-manifold edges remain")
    except Exception as exc:
        report["status"] = "fail"
        report["error"] = str(exc)
        report["completed_at"] = utcnow()
        with open(args.report, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
        print("BLENDER_NORMALISE_FAILED", exc)
        raise

    with open(args.report, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print("BLENDER_NORMALISE_OK", report["dimensions"], report["poly_count"], args.output)


if __name__ == "__main__":
    main()