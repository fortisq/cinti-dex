"""Make one finished animal out of an artist's file (runs inside Blender).

    blender.exe -b --factory-startup --python animal_model.py -- job.json

The packs keep several animals in one file, a few centimetres tall, with every movement
in one long take. The job says which body to keep, how tall it is, where each movement
begins and ends, and where it comes from; the result is a GLB with that one body, standing
on the ground at its real size, looking the way people do (glTF +Z), and one clip per
movement. Bodies that are only painted with plain colours get a small colour picture.

Job: {"input", "output", "report", "height", "body": [...], "turn": degrees or null,
      "clips": {"walk": {"take"} | {"from", "to"} | {"file"}}, "picture": path or "", "flap": bool or "loose"}
"""

import json
import math
import os
import sys
from datetime import datetime, timezone

import bpy
from mathutils import Matrix, Vector


def utcnow():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def load(path):
    """Import a file; returns its new objects and movements."""
    objects, actions = set(bpy.data.objects), set(bpy.data.actions)
    if path.lower().endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        bpy.ops.import_scene.fbx(filepath=path, use_image_search=False)     # else it looks all over the drive
    return ([obj for obj in bpy.data.objects if obj not in objects],
            [action for action in bpy.data.actions if action not in actions])


def find_action(actions, take):
    """The movement of this name: "TRex_Walk" is "Armature|Armature|TRex_Walk"."""
    return next((action for action in actions if take.lower() in action.name.lower().split("|")), None)


def play(armature, action):
    armature.animation_data_create()
    armature.animation_data.action = action
    slots = getattr(action, "slots", None)
    if slots:
        armature.animation_data.action_slot = slots[0]


def scale_of(matrix):
    return sum(matrix.to_scale()) / 3.0


def sample(armature, first, last):
    """Where every bone is in the world, frame by frame."""
    frames = []
    for frame in range(first, last + 1):
        bpy.context.scene.frame_set(frame)
        frames.append({bone.name: armature.matrix_world @ bone.matrix
                       for bone in armature.pose.bones})
    return frames


def surface_points(meshes):
    graph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in meshes:
        shown = obj.evaluated_get(graph)
        mesh = shown.to_mesh()
        points += [shown.matrix_world @ vertex.co for vertex in mesh.vertices]
        shown.to_mesh_clear()
    return points


def box(points):
    return (Vector([min(point[axis] for point in points) for axis in range(3)]),
            Vector([max(point[axis] for point in points) for axis in range(3)]))


def colour_of(material):
    nodes = material.node_tree.nodes if material and material.node_tree else []
    shader = next((node for node in nodes if node.type == "BSDF_PRINCIPLED"), None)
    linear = shader.inputs["Base Color"].default_value if shader else (0.6, 0.6, 0.6, 1.0)
    return [value * 12.92 if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055
            for value in linear[:3]]


def paint(meshes, picture):
    """One picture with a square per plain colour, and every face pointing at its square."""
    colours = []
    for obj in meshes:
        slots = [colour_of(slot) for slot in obj.data.materials] or [[0.6, 0.6, 0.6]]
        layer = obj.data.uv_layers.active or obj.data.uv_layers.new(name="UVMap")
        for polygon in obj.data.polygons:
            colour = slots[min(polygon.material_index, len(slots) - 1)]
            if colour not in colours:
                colours.append(colour)
            index = colours.index(colour)
            place = ((index % 4 + 0.5) / 4, (index // 4 + 0.5) / 4)
            for loop in polygon.loop_indices:
                layer.data[loop].uv = place
    size = 32
    image = bpy.data.images.new("colours", size, size)
    pixels = []
    for row in range(size):
        for column in range(size):
            index = (row * 4 // size) * 4 + column * 4 // size
            pixels += (colours[index] if index < len(colours) else colours[0]) + [1.0]
    image.pixels = pixels
    image.filepath_raw = picture
    image.file_format = "PNG"
    image.save()
    return image


def one_material(meshes, image):
    material = bpy.data.materials.new("animal")
    material.use_nodes = True
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = 0.9
    if image:
        node = material.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = image
        node.interpolation = "Closest"
        material.node_tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
    for obj in meshes:
        obj.data.materials.clear()
        obj.data.materials.append(material)
        for polygon in obj.data.polygons:
            polygon.material_index = 0


def beating(count, edges, away):
    """Which points belong to a wing: the loose parts of the model that reach far out to the side.

    `away`: how far to the side each point is, 1.0 at the tip of the wing. The legs and the round
    belly of a bee stay where they are, although they are wider than the root of its wings.
    """
    part = list(range(count))

    def top(point):
        while part[point] != point:
            part[point] = part[part[point]]
            point = part[point]
        return point

    for one, other in edges:
        part[top(one)] = top(other)
    reach = {}
    for point in range(count):
        reach[top(point)] = max(reach.get(top(point), 0.0), away[point])
    return [reach[top(point)] > 0.6 for point in range(count)]


def wings(meshes, report, loose=False):
    """A still bird gets a body bone and two wing bones, and a movement that beats them."""
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    low, high = box([vertex.co for obj in meshes for vertex in obj.data.vertices])
    middle, half = (low.x + high.x) / 2, (high.x - low.x) / 2
    body = 0.14 * half
    data = bpy.data.armatures.new("bird")
    rig = bpy.data.objects.new("bird", data)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    height = (low.z + high.z) / 2
    root = data.edit_bones.new("body")
    root.head, root.tail = (middle, low.y, height), (middle, high.y, height)
    for name, side in (("wing_l", 1), ("wing_r", -1)):
        inner = data.edit_bones.new(name)
        inner.head = (middle + side * body, (low.y + high.y) / 2, height)
        inner.tail = (middle + side * half * 0.55, (low.y + high.y) / 2, height)
        inner.parent = root
        outer = data.edit_bones.new(name + "_tip")
        outer.head, outer.tail = inner.tail, (middle + side * half, (low.y + high.y) / 2, height)
        outer.parent = inner
    bpy.ops.object.mode_set(mode="OBJECT")
    for obj in meshes:
        groups = {bone: obj.vertex_groups.new(name=bone) for bone in
                  ("body", "wing_l", "wing_r", "wing_l_tip", "wing_r_tip")}
        beats = beating(len(obj.data.vertices), [tuple(edge.vertices) for edge in obj.data.edges],
                        [abs(vertex.co.x - middle) / half for vertex in obj.data.vertices]) if loose else None
        for vertex in obj.data.vertices:
            away = vertex.co.x - middle
            side, far = ("l" if away > 0 else "r"), abs(away) / half
            if beats and not beats[vertex.index]:
                far = 0.0
            wing = min(max((far - 0.10) / 0.10, 0.0), 1.0)
            tip = min(max((far - 0.45) / 0.20, 0.0), 1.0)
            groups["body"].add([vertex.index], 1.0 - wing, "REPLACE")
            groups[f"wing_{side}"].add([vertex.index], wing * (1.0 - tip), "REPLACE")
            groups[f"wing_{side}_tip"].add([vertex.index], wing * tip, "REPLACE")
        modifier = obj.modifiers.new("rig", "ARMATURE")
        modifier.object = rig
        obj.parent = rig
    # Two beats, then a glide: 48 frames at 24 a second.
    bpy.context.scene.render.fps = 24
    frames = []
    rest = {bone.name: bone.matrix_local.copy() for bone in data.bones}
    for frame in range(49):
        beat = math.sin(frame / 24 * 2 * math.pi * 2) if frame < 24 else 0.0
        ease = min(frame / 4, (24 - frame) / 4, 1.0) if frame < 24 else 0.0
        lift = 0.10 + 0.75 * beat * ease
        posed = {"body": Matrix.Translation((0, 0, -0.06 * half * beat * ease)) @ rest["body"]}
        for name, side in (("wing_l", 1), ("wing_r", -1)):
            turn = Matrix.Rotation(-side * lift, 4, "Y")
            at = Matrix.Translation(rest[name].to_translation())
            posed[name] = (posed["body"] @ rest["body"].inverted()) @ at @ turn @ at.inverted() @ rest[name]
            bend = Matrix.Rotation(-side * 0.55 * math.sin(frame / 24 * 4 * math.pi - 0.9) * ease, 4, "Y")
            at = Matrix.Translation(rest[name + "_tip"].to_translation())
            posed[name + "_tip"] = (posed[name] @ rest[name].inverted()) @ at @ bend @ at.inverted() \
                @ rest[name + "_tip"]
        frames.append(posed)
    report["steps"].append("wings")
    return rig, {"walk": frames, "idle": frames}


def pin(obj, armature):
    """Loose parts with a skeleton of their own (the eyes of the bat) belong to the head."""
    head = next((bone for bone in armature.data.bones if bone.name.lower() == "head"), None) \
        or next((bone for bone in armature.data.bones if "head" in bone.name.lower()), armature.data.bones[0])
    obj.vertex_groups.clear()
    obj.vertex_groups.new(name=head.name).add(range(len(obj.data.vertices)), 1.0, "REPLACE")
    if not any(modifier.type == "ARMATURE" for modifier in obj.modifiers):
        obj.modifiers.new("rig", "ARMATURE")
    for modifier in obj.modifiers:
        if modifier.type == "ARMATURE":
            modifier.object = armature


def spare_bones(rig, meshes):
    """Take out bones that hold no flesh (leash, vest and hat holders): less to move and to write."""
    used = {obj.vertex_groups[group.group].name for obj in meshes for vertex in obj.data.vertices
            for group in vertex.groups if group.weight > 0}
    spare = [bone.name for bone in rig.data.bones
             if bone.parent and bone.name not in used
             and not any(child.name in used for child in bone.children_recursive)]
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for name in spare:
        rig.data.edit_bones.remove(rig.data.edit_bones[name])
    bpy.ops.object.mode_set(mode="OBJECT")


def place_of(obj, armature):
    """Where the body stands on its skeleton at rest.

    A few files (the sheep) store the body beside its skeleton, a hundred times too large and
    on its back. The better place has the flesh of every bone near that bone.
    """
    names = {group.index: group.name for group in obj.vertex_groups}
    flesh = {}
    for vertex in obj.data.vertices:
        for group in vertex.groups:
            if group.weight > 0.5 and names.get(group.group) in armature.data.bones:
                flesh.setdefault(names[group.group], []).append(vertex.co)

    def ways(matrix):
        return [armature.matrix_world @ armature.data.bones[name].head_local
                - matrix @ (sum(points, Vector()) / len(points)) for name, points in flesh.items()]

    def distance(matrix):
        found = ways(matrix)
        return sum(way.length for way in found) / len(found) if found else 0.0

    stored, other = obj.matrix_world.copy(), armature.matrix_world.copy()
    if flesh:
        shift = sum(ways(other), Vector()) / len(flesh)
        other = Matrix.Translation((shift.x, shift.y, 0.0)) @ other
    return other if distance(other) < 0.3 * distance(stored) else stored


def facing(armature, meshes):
    """The way the animal looks, from its tail to its head, flat on the ground."""
    def place(*words):
        found = [armature.matrix_world @ bone.head_local for bone in armature.data.bones
                 if any(word in bone.name.lower() for word in words)
                 and not any(word in bone.name.lower() for word in ("ear", "eye", "hair"))]
        return sum(found, Vector()) / len(found) if found else None

    head = place("head", "jaw", "neck", "mouth")
    back = place("tail", "hip", "pelvis", "root")
    if head is None:
        return None
    if back is None:
        points = [obj.matrix_world @ vertex.co for obj in meshes for vertex in obj.data.vertices]
        back = sum(points, Vector()) / len(points)
    way = head - back
    way.z = 0.0
    return way.normalized() if way.length > 1e-6 else None


def bake(rig, name, frames, change):
    """Write the sampled frames as a movement of the resized skeleton."""
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    play(rig, action)
    rest = {bone.name: bone.matrix_local for bone in rig.data.bones}
    before = {}
    ordered, waiting = [], [bone for bone in rig.data.bones if bone.parent is None]
    while waiting:
        bone = waiting.pop(0)
        ordered.append(bone)
        waiting.extend(bone.children)
    keys = {bone.name: {"location": [], "rotation_quaternion": [], "scale": []} for bone in ordered}
    for posed in frames:
        world = {}
        for bone in ordered:
            matrix = posed.get(bone.name)
            if matrix is None:
                parent = bone.parent
                world[bone.name] = (world[parent.name] @ rest[parent.name].inverted() @ rest[bone.name]
                                    if parent else rest[bone.name])
                continue
            world[bone.name] = change @ matrix
            if bone.parent:
                local = (rest[bone.parent.name].inverted() @ rest[bone.name]).inverted() \
                    @ world[bone.parent.name].inverted() @ world[bone.name]
            else:
                local = rest[bone.name].inverted() @ world[bone.name]
            place, turn, size = local.decompose()
            if bone.name in before:
                turn.make_compatible(before[bone.name])
            before[bone.name] = turn
            keys[bone.name]["location"].append(place)
            keys[bone.name]["rotation_quaternion"].append(turn)
            keys[bone.name]["scale"].append(size)
    for bone in rig.pose.bones:
        bone.rotation_mode = "QUATERNION"
        for path, values in keys[bone.name].items():
            if not values:
                continue
            if path == "scale" and all((Vector(size) - Vector((1, 1, 1))).length < 0.01 for size in values):
                values = values[:1]
            for axis in range(len(values[0])):
                curve = action.fcurves.new(f'pose.bones["{bone.name}"].{path}', index=axis,
                                           action_group=bone.name)
                curve.keyframe_points.add(len(values))
                curve.keyframe_points.foreach_set(
                    "co", [part for number, value in enumerate(values) for part in (number, value[axis])])
                curve.keyframe_points.foreach_set("interpolation", [1] * len(values))
                curve.update()
    play(rig, action)
    track = rig.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 0, action)
    strip.name = name
    track.mute = True
    rig.animation_data.action = None
    return action


def drift(frames, root):
    """How far the whole body travels in a movement."""
    way = frames[-1][root].to_translation() - frames[0][root].to_translation()
    way.z = 0.0
    return way


def main():
    with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as handle:
        job = json.load(handle)
    report = {"schema": "cinti-dex.normalisation/1", "status": "fail", "tool": "blender",
              "version": bpy.app.version_string, "role": job.get("role") or "animal",
              "source": job["input"], "output": job["output"], "target_height": job["height"],
              "started_at": utcnow(), "steps": [], "warnings": []}
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        objects, actions = load(job["input"])
        report["steps"].append("import")
        wanted = {name.lower() for name in job.get("body") or []}
        meshes = [obj for obj in objects if obj.type == "MESH"]
        keep = [obj for obj in meshes if not wanted or obj.name.lower() in wanted]
        if not keep:
            raise RuntimeError(f"no body called {', '.join(sorted(wanted))}; the file has "
                               + ", ".join(obj.name for obj in meshes))
        for obj in meshes:
            if obj not in keep:
                bpy.data.objects.remove(obj, do_unlink=True)
        meshes = keep
        report["steps"].append("keep-body")

        moves = {}
        if job.get("flap"):
            for obj in meshes:
                if obj.data.users > 1:
                    obj.data = obj.data.copy()
                matrix = obj.matrix_world.copy()
                obj.parent = None
                obj.matrix_world = matrix
            source, moves = wings(meshes, report, job["flap"] == "loose")
        else:
            skeletons = {obj: next((modifier.object for modifier in obj.modifiers
                                    if modifier.type == "ARMATURE" and modifier.object), None) for obj in meshes}
            source = next((skeletons[obj] for obj in sorted(meshes, key=lambda obj: -len(obj.data.vertices))
                           if skeletons[obj]), None)
            if source is None:
                raise RuntimeError("the body has no skeleton")
            for obj in meshes:
                if skeletons[obj] is not source:
                    pin(obj, source)
            for name, clip in (job.get("clips") or {}).items():
                if clip.get("file"):
                    extra, taken = load(clip["file"])
                    armature = next((obj for obj in extra if obj.type == "ARMATURE"), None)
                    if armature is None or not taken:
                        report["warnings"].append(f"no movement in the file for {name}")
                        continue
                    first, last = (round(value) for value in taken[0].frame_range)
                    moves[name] = sample(armature, clip.get("from", first), clip.get("to", last))
                    for obj in extra:
                        bpy.data.objects.remove(obj, do_unlink=True)
                    continue
                action = find_action(actions, clip["take"]) if clip.get("take") else (
                    actions[0] if actions else None)
                if action is None:
                    report["warnings"].append(f"no movement called {clip.get('take')} for {name}")
                    continue
                play(source, action)
                first, last = (round(value) for value in action.frame_range)
                moves[name] = sample(source, int(clip.get("from", first)), int(clip.get("to", last)))
        if not moves:
            raise RuntimeError("none of the movements is in the file")
        report["steps"].append("sample-movements")

        # The skeleton at rest, in the world, one unit per metre.
        source.data.pose_position = "REST"
        bpy.context.view_layer.update()
        turn = job.get("turn")
        if turn is None:
            way = facing(source, meshes)
            turn = 0.0 if way is None else math.degrees(math.atan2(-way.x, -way.y))
        # Looks along -Y in Blender, which is +Z in the finished file.
        turned = Matrix.Rotation(math.radians(turn), 4, "Z")
        rest_world = source.matrix_world.copy()
        for obj in meshes:
            matrix = place_of(obj, source)
            obj.data = obj.data.copy()
            obj.data.transform(turned @ matrix)
            obj.parent = None
            obj.matrix_world = Matrix()
        rig = bpy.data.objects.new("rig", source.data.copy())
        bpy.context.scene.collection.objects.link(rig)
        rig.data.transform(turned @ rest_world)
        rig.data.pose_position = "POSE"
        for obj in meshes:
            for modifier in [item for item in obj.modifiers if item.type == "ARMATURE"]:
                modifier.object = rig
            obj.parent = rig
        spare_bones(rig, meshes)
        own = Matrix.Diagonal((1 / scale_of(rest_world),) * 3 + (1,))
        # A sampled matrix still carries the size of the old skeleton: take it out.
        moves = {name: [{bone: matrix @ own for bone, matrix in posed.items()} for posed in frames]
                 for name, frames in moves.items()}
        for obj in list(bpy.data.objects):
            if obj is not rig and obj not in meshes:
                bpy.data.objects.remove(obj, do_unlink=True)
        bpy.context.view_layer.update()
        root = next(bone.name for bone in rig.data.bones if bone.parent is None)
        if root not in next(iter(moves.values()))[0]:
            raise RuntimeError("the movements belong to another skeleton")
        # The animal must not walk away from its own place.
        # Some skeletons have a root that stays behind; the bone below it does the travelling.
        carriers = [bone.name for bone in rig.data.bones
                    if 2 * len(bone.children_recursive) >= len(rig.data.bones)]
        for name, frames in moves.items():
            way = max((drift(frames, bone) for bone in carriers if bone in frames[0]),
                      key=lambda one: one.length, default=Vector()) if len(frames) > 2 else Vector()
            if name in ("walk", "run") and way.length > 1e-6:
                report.setdefault("travel", {})[name] = round(way.length, 5)
                for number, posed in enumerate(frames):
                    back = Matrix.Translation(-way * (number / (len(frames) - 1)))
                    for bone in posed:
                        posed[bone] = back @ posed[bone]

        def stand(change):
            """Pose the first frame of standing (or flying) and measure the skin."""
            first = moves.get("idle") or next(iter(moves.values()))
            action = bake(rig, "measure", first[:1], change)
            for track in list(rig.animation_data.nla_tracks):
                rig.animation_data.nla_tracks.remove(track)
            play(rig, action)
            bpy.context.scene.frame_set(0)
            bpy.context.view_layer.update()
            found = box(surface_points(meshes))
            rig.animation_data.action = None
            bpy.data.actions.remove(action)
            return found

        low, high = stand(turned)
        if high.z - low.z < 1e-6:
            raise RuntimeError("the animal has no height")
        size = job["height"] / (high.z - low.z)
        shift = Vector((-(low.x + high.x) / 2, -(low.y + high.y) / 2, -low.z))
        fit = Matrix.Diagonal((size, size, size, 1)) @ Matrix.Translation(shift)
        for obj in meshes:
            obj.data.transform(fit)
        rig.data.transform(fit)
        unscale = Matrix.Diagonal((1 / size, 1 / size, 1 / size, 1))
        change = fit @ turned
        moves = {name: [{bone: matrix @ unscale for bone, matrix in posed.items()} for posed in frames]
                 for name, frames in moves.items()}
        report["steps"].append("true-size")
        low, high = stand(change)
        report["dimensions"] = [round(high[axis] - low[axis], 4) for axis in range(3)]
        report["base_centre"] = [round((low.x + high.x) / 2, 4), round((low.y + high.y) / 2, 4),
                                 round(low.z, 4)]
        report["turned"] = round(turn, 1)

        report["animation_clips"] = 0
        for name, frames in moves.items():
            bake(rig, name, frames, change)
            report["animation_clips"] += 1
        for track in rig.animation_data.nla_tracks:
            track.mute = False
        for bone in rig.pose.bones:
            bone.matrix_basis.identity()
        report["steps"].append("movements")

        image = paint(meshes, job["picture"]) if job.get("picture") else None
        if image:
            report["steps"].append("colours")
        one_material(meshes, image)
        bpy.context.view_layer.objects.active = meshes[0]
        if len(meshes) > 1:
            bpy.ops.object.select_all(action="DESELECT")
            for obj in meshes:
                obj.select_set(True)
            bpy.ops.object.join()
            meshes = [bpy.context.view_layer.objects.active]
        report["steps"].append("one-material")
        bpy.ops.export_scene.gltf(
            filepath=job["output"], export_format="GLB", use_selection=False, export_apply=False,
            export_yup=True, export_materials="EXPORT", export_texcoords=True, export_normals=True,
            export_animations=True, export_animation_mode="NLA_TRACKS", export_nla_strips=True,
            export_rest_position_armature=True, export_cameras=False, export_lights=False,
            export_image_format="NONE" if not image else "AUTO")
        report["steps"].append("export-gltf")
        report.update({
            "status": "pass", "completed_at": utcnow(),
            "surfaces": [{"name": "animal", "image": "", "faces": len(meshes[0].data.polygons)}],
            "poly_count": len(meshes[0].data.polygons), "materials": 1,
            "uv_layers": len(meshes[0].data.uv_layers), "bones": len(rig.data.bones),
            "output_bytes": os.path.getsize(job["output"])})
    except Exception as exc:
        report["error"] = str(exc)
        report["completed_at"] = utcnow()
        raise
    finally:
        with open(job["report"], "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
    print("ANIMAL_OK", report["dimensions"], report["poly_count"], job["output"])


if __name__ == "__main__":
    main()
