"""One realistic person out of one line of people.json, made with MakeHuman's MPFB2 inside Blender.

    blender -b --factory-startup --python make_person.py -- people.json <file name> <folder>

Writes <folder>/<file name>.glb: skeleton with Unreal's bone names (MPFB's "game_engine" rig), arms
hanging as MakeHuman makes them, soles on the ground, face towards +Z, no movements: the import of
DEX adds those (blender_templates/normalize_model.py). What nobody sees is left out: skin under the
clothes, teeth, tongue, eyelashes. build.py calls this for the whole table.
"""

import json
import os
import re
import sys
import tempfile

import bmesh
import bpy
import numpy as np
from mathutils import Vector

ADDON = "bl_ext.user_default.mpfb"
# How many triangles a part may keep, and how wide its pictures may be.
BUDGET = {"skin": 8000, "eyes": 400, "brows": 300, "hair": 4200, "beard": 1200, "clothes": 5200}
WIDEST = {"skin": 2048, "eyes": 256, "brows": 256, "hair": 1024, "beard": 512, "clothes": 1024}
ROUGH = {"skin": 0.62, "eyes": 0.12, "brows": 0.9, "hair": 0.7, "beard": 0.85, "clothes": 0.88}
CUTOUT = {"brows", "hair", "beard"}
# The red of the lightest skin, 0 to 1. MakeHuman's photographs already hold some light: in a game's sun
# such a face turns white.
LIGHTEST_SKIN = 0.70


def main():
    table, wanted, folder = sys.argv[sys.argv.index("--") + 1:][:3]
    with open(table, encoding="utf-8") as handle:
        line = next(item for item in json.load(handle)["people"] if item["file"] == wanted)
    os.makedirs(folder, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module=ADDON)
    with tempfile.TemporaryDirectory(prefix="dex-people-", ignore_cleanup_errors=True) as pictures:
        person = Person(line, pictures)
        person.make()
        person.save(os.path.join(folder, wanted + ".glb"))


def service(name):
    module = __import__(f"{ADDON}.services.{name.lower()}", fromlist=[name])
    return getattr(module, name)


class Person:
    def __init__(self, line, pictures):
        self.line, self.pictures = line, pictures
        os.makedirs(pictures, exist_ok=True)
        self.data = service("LocationService").get_user_data()
        self.parts = []      # (object, what it is, its settings)

    # -- body -----------------------------------------------------------------------------------

    def make(self):
        line, human = self.line, service("HumanService")
        years = line["age"]
        origin = {"asian": 0.0, "caucasian": 0.0, "african": 0.0, **line["origin"]}
        shape = {
            "gender": 1.0 if line["sex"] == "male" else 0.0,
            "age": 0.5 + (years - 25) / 130 if years >= 25 else 0.1875 + (years - 10) / 48,
            "muscle": 0.55, "weight": 0.5, "proportions": 0.7, "height": 0.5,
            "cupsize": 0.45, "firmness": 0.6, **line.get("build", {}), "race": origin}
        body = human.create_human(macro_detail_dict=shape, feet_on_ground=True, scale=0.1)
        targets = service("TargetService")
        for name, amount in line.get("face", {}).items():
            path = targets.target_full_path(name)
            if not path:
                raise SystemExit(f"MPFB has no face shape called {name}")
            targets.load_target(body, path, weight=amount)
        rig = human.add_builtin_rig(body, "game_engine")
        self.body, self.rig = body, rig
        self.parts.append((body, "skin", {"asset": line["skin"], **line.get("skin_paint", {})}))
        self.wear("eyes", "low-poly", "eyes", {"eye": line.get("eyes", "brown")})
        self.wear("eyebrows", line.get("brows", "eyebrow001"), "brows", {"dye": line.get("brows_dye")})
        for kind in ("hair", "beard"):
            if line.get(kind):
                item = line[kind] if isinstance(line[kind], dict) else {"asset": line[kind]}
                self.wear("hair" if kind == "hair" else "clothes", item["asset"], kind, item)
        for item in line["clothes"]:
            item = item if isinstance(item, dict) else {"asset": item}
            self.wear("clothes", item["asset"], "clothes", item)

    def wear(self, folder, asset, what, item):
        found = os.path.join(self.data, folder, asset)
        files = [name for name in os.listdir(found) if name.endswith(".mhclo")]
        thing = service("HumanService").add_mhclo_asset(
            os.path.join(found, files[0]), self.body, asset_type="Clothes" if folder == "clothes" else folder.capitalize(),
            subdiv_levels=0, material_type="NONE")
        self.parts.append((thing, what, {"asset": asset, **item}))

    # -- pictures -------------------------------------------------------------------------------

    def files_of(self, what, item):
        """The colour and the bump picture of a part, as its .mhmat names them."""
        if what == "eyes":
            return os.path.join(self.data, "eyes", "materials", item["eye"] + "_eye.png"), None
        folder = os.path.join(self.data, {"skin": "skins", "brows": "eyebrows", "hair": "hair"}.get(what, "clothes"),
                              item["asset"])
        named = sorted(name for name in os.listdir(folder) if name.endswith(".mhmat"))
        wanted = item.get("material")
        named = [name for name in named if not wanted or name == wanted + ".mhmat"]
        if not named:
            raise SystemExit(f"{item['asset']} has no material {wanted or ''}")
        with open(os.path.join(folder, named[0]), encoding="utf-8", errors="replace") as handle:
            text = handle.read()

        def picture(key):
            match = re.search(rf"^\s*{key}\s+(.+?)\s*$", text, re.M)
            path = os.path.join(folder, match.group(1)) if match else ""
            return path if match and os.path.isfile(path) else None

        return picture("diffuseTexture"), None if item.get("smooth") else picture("normalmapTexture")

    def paint(self, thing, what, item, number):
        colour, bump = self.files_of(what, item)
        wide = item.get("wide", WIDEST[what])
        material = bpy.data.materials.new(f"{what}_{number}")
        material.use_nodes = True
        material.use_backface_culling = what in ("skin", "eyes")
        nodes, links = material.node_tree.nodes, material.node_tree.links
        shader = nodes["Principled BSDF"]
        shader.inputs["Roughness"].default_value = item.get("rough", ROUGH[what])
        shader.inputs["Metallic"].default_value = 0.0
        if colour:
            pixels = load(colour, wide)
            for step in steps_of(item):
                pixels = change(pixels, step)
            if what == "skin":
                pixels[..., :3] *= min(1.0, LIGHTEST_SKIN / max(float(np.median(pixels[..., 0])), 0.01))
            cut = what in CUTOUT or bool(item.get("holes"))
            node = nodes.new("ShaderNodeTexImage")
            node.image = store(pixels, os.path.join(self.pictures, material.name), cut)
            links.new(node.outputs["Color"], shader.inputs["Base Color"])
            if cut:
                links.new(node.outputs["Alpha"], shader.inputs["Alpha"])
        if bump:
            pixels = load(bump, min(wide, 1024), colour=False)
            node = nodes.new("ShaderNodeTexImage")
            node.image = store(pixels, os.path.join(self.pictures, material.name + "_bump"), False, colour=False)
            turn = nodes.new("ShaderNodeNormalMap")
            turn.inputs["Strength"].default_value = item.get("bump", 1.0)
            links.new(node.outputs["Color"], turn.inputs["Color"])
            links.new(turn.outputs["Normal"], shader.inputs["Normal"])
        thing.data.materials.clear()
        thing.data.materials.append(material)

    # -- the finished file ----------------------------------------------------------------------

    def save(self, path):
        done = []
        for number, (thing, what, item) in enumerate(self.parts):
            solid = self.solid(thing, what, item)
            self.paint(solid, what, item, number)
            done.append(solid)
        for thing, _, _ in self.parts:
            bpy.data.objects.remove(thing, do_unlink=True)
        bpy.ops.object.select_all(action="DESELECT")
        for thing in done:
            thing.select_set(True)
        bpy.context.view_layer.objects.active = done[0]
        bpy.ops.object.join()
        body = bpy.context.view_layer.objects.active
        body.name = body.data.name = "person"
        self.rig.name = self.rig.data.name = "skeleton"
        lowest = min((body.matrix_world @ vertex.co).z for vertex in body.data.vertices)
        self.rig.location.z -= lowest                 # soles of the shoes on the ground
        bpy.ops.object.select_all(action="SELECT")
        bpy.context.view_layer.objects.active = self.rig
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        bpy.ops.export_scene.gltf(
            filepath=path, export_format="GLB", export_yup=True, export_apply=False, export_animations=False,
            export_rest_position_armature=True, export_image_format="AUTO", export_tangents=False,
            export_influence_nb=4, export_cameras=False, export_lights=False)
        triangles = sum(len(face.vertices) - 2 for face in body.data.polygons)
        low = [min((body.matrix_world @ v.co)[axis] for v in body.data.vertices) for axis in range(3)]
        high = [max((body.matrix_world @ v.co)[axis] for v in body.data.vertices) for axis in range(3)]
        print("PERSON " + json.dumps({"file": self.line["file"], "triangles": triangles, "bytes": os.path.getsize(path),
                                      "size": [round(high[0] - low[0], 3), round(high[2] - low[2], 3),
                                               round(high[1] - low[1], 3)]}))

    def solid(self, thing, what, item):
        """The part as it looks now: shape settings and hidden skin applied, few triangles, still skinned."""
        for modifier in thing.modifiers:
            if modifier.type in ("ARMATURE", "SUBSURF"):
                modifier.show_viewport = modifier.show_render = False
        graph = bpy.context.evaluated_depsgraph_get()
        mesh = bpy.data.meshes.new_from_object(thing.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
        made = bpy.data.objects.new(what, mesh)
        bpy.context.scene.collection.objects.link(made)
        for group in thing.vertex_groups:
            made.vertex_groups.new(name=group.name)
        made.matrix_world = thing.matrix_world
        bpy.ops.object.select_all(action="DESELECT")
        made.select_set(True)
        bpy.context.view_layer.objects.active = made
        while len(mesh.uv_layers) > 1:
            mesh.uv_layers.remove(mesh.uv_layers[-1])
        mesh.uv_layers[0].name = "UVMap"
        for name in [layer.name for layer in mesh.color_attributes]:
            mesh.color_attributes.remove(mesh.color_attributes[name])
        if item.get("below"):                          # the shaft of a boot inside a trouser leg
            self.cut(mesh, lambda place: place.z > item["below"], made.matrix_world)
        if item.get("above"):                          # the hem that is tucked into a skirt
            self.cut(mesh, lambda place: place.z < item["above"], made.matrix_world)
        if item.get("out"):                            # worn over something else
            normals = [vertex.normal.copy() for vertex in mesh.vertices]
            for vertex, way in zip(mesh.vertices, normals):
                vertex.co += way * (item["out"] / made.matrix_world.median_scale)
        have, may = sum(len(face.vertices) - 2 for face in mesh.polygons), item.get("triangles", BUDGET[what])
        if have > may:
            seams = made.vertex_groups.new(name="keep seams")
            seams.add(self.seams(mesh), 1.0, "REPLACE")
            fewer = made.modifiers.new("fewer", "DECIMATE")
            fewer.vertex_group, fewer.invert_vertex_group, fewer.vertex_group_factor = seams.name, True, 40
            fewer.ratio, fewer.use_collapse_triangulate = may / have, True
            bpy.ops.object.modifier_apply(modifier=fewer.name)
            made.vertex_groups.remove(made.vertex_groups["keep seams"])
        mesh = made.data
        bones = {bone.name for bone in self.rig.data.bones if bone.use_deform}
        for group in [group for group in made.vertex_groups if group.name not in bones]:
            made.vertex_groups.remove(group)
        if item.get("on"):                            # a helmet does not bend: one bone carries it
            made.vertex_groups.clear()
            made.vertex_groups.new(name=item["on"]).add(range(len(made.data.vertices)), 1.0, "REPLACE")
        bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
        bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
        bare = sum(1 for vertex in made.data.vertices if not vertex.groups)
        if bare:
            raise SystemExit(f"{item.get('asset')}: {bare} points hang on no bone")
        for face in made.data.polygons:
            face.use_smooth = True
        world = made.matrix_world.copy()
        made.parent = self.rig
        made.matrix_world = world
        made.modifiers.new("Armature", "ARMATURE").object = self.rig
        return made


    def seams(self, mesh):
        """The points where a picture ends or the cloth is open: thinned out there, stripes and zips tear."""
        work = bmesh.new()
        work.from_mesh(mesh)
        uv, found = work.loops.layers.uv.active, []
        for vertex in work.verts:
            spots = {(round(loop[uv].uv.x, 4), round(loop[uv].uv.y, 4)) for loop in vertex.link_loops} if uv else ()
            if len(spots) > 1 or vertex.is_boundary:
                found.append(vertex.index)
        work.free()
        return found

    def cut(self, mesh, away, world):
        """Take away what lies in a part of the room nobody sees."""
        work = bmesh.new()
        work.from_mesh(mesh)
        base = min((world @ vertex.co).z for vertex in work.verts)
        gone = [vertex for vertex in work.verts if away((world @ vertex.co) - Vector((0, 0, base)))]
        bmesh.ops.delete(work, geom=gone, context="VERTS")
        work.to_mesh(mesh)
        work.free()


# -- changing pictures ------------------------------------------------------------------------------
# Pictures are arrays [row from the top][column][red, green, blue, opacity], 0..1 as in the file.

def load(path, wide, colour=True):
    image = bpy.data.images.load(path, check_existing=False)
    if not colour:
        image.colorspace_settings.name = "Non-Color"
    width, height = image.size
    if max(width, height) > wide:
        image.scale(max(1, width * wide // max(width, height)), max(1, height * wide // max(width, height)))
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    return pixels.reshape(height, width, 4)[::-1].copy()


def store(pixels, path, cut, colour=True):
    height, width = pixels.shape[:2]
    image = bpy.data.images.new(os.path.basename(path), width, height, alpha=cut)
    if not colour:
        image.colorspace_settings.name = "Non-Color"
    if not cut:
        pixels[..., 3] = 1.0
    image.pixels.foreach_set(np.clip(pixels[::-1], 0.0, 1.0).astype(np.float32).ravel())
    image.filepath_raw = path + (".png" if cut else ".jpg")
    image.file_format = "PNG" if cut else "JPEG"
    image.save(quality=88)
    bpy.data.images.remove(image)
    image = bpy.data.images.load(path + (".png" if cut else ".jpg"))
    if not colour:
        image.colorspace_settings.name = "Non-Color"
    return image


def steps_of(item):
    """What to do with the colours: "paint" is a list of steps; "dye" alone dyes the whole part."""
    return list(item.get("paint") or []) + ([{"dye": item["dye"]}] if item.get("dye") else [])


def rgb(text):
    return np.array([int(text[place:place + 2], 16) / 255 for place in (1, 3, 5)], dtype=np.float32)


def light(pixels):
    return pixels[..., :3] @ np.array([0.30, 0.59, 0.11], dtype=np.float32)


def change(pixels, step):
    """One step. "box" is [left, top, right, bottom] in parts of the picture; without it: all of it."""
    height, width = pixels.shape[:2]
    left, top, right, bottom = step.get("box", [0, 0, 1, 1])
    rows, columns = slice(int(top * height), int(bottom * height)), slice(int(left * width), int(right * width))
    part = pixels[rows, columns]
    if "clone" in step:                                # cover a badge with the cloth beside it
        across, down = int(step["clone"][0] * width), int(step["clone"][1] * height)
        from_rows = slice(rows.start + down, rows.stop + down)
        from_columns = slice(columns.start + across, columns.stop + across)
        part[...] = pixels[from_rows, from_columns].copy()
    if "fill" in step:
        part[..., :3] = rgb(step["fill"])
    if "cross" in step:                                # a plain first-aid sign: white cross on a green disc
        y, x = np.mgrid[-1:1:part.shape[0] * 1j, -1:1:part.shape[1] * 1j]
        part[x * x + y * y < 0.62] = (*rgb(step["cross"]), 1.0)
        part[((abs(x) < 0.15) & (abs(y) < 0.5)) | ((abs(y) < 0.15) & (abs(x) < 0.5))] = 1.0
    if "dye" in step or "camo" in step:
        shade = light(part)
        chosen = np.ones(shade.shape, dtype=bool)
        if "only" in step:                             # just what is near this colour
            chosen = np.abs(part[..., :3] - rgb(step["only"])).max(axis=-1) < step.get("near", 0.25)
        seen = chosen & (part[..., 3] > 0.3) & (shade > 0.02)
        if seen.any():
            usual = float(np.median(shade[seen]))
            folds = np.clip(shade / max(usual, 0.02), 0.0, 2.2) ** step.get("folds", 1.0)
            cloth = camouflage(shade.shape, step["camo"], width) if "camo" in step else rgb(step["dye"])
            part[..., :3] = np.where(chosen[..., None], cloth * folds[..., None], part[..., :3])
    return pixels


def camouflage(shape, colours, width):
    """Soft-edged blots in these colours, the first one the ground."""
    luck = np.random.default_rng(7)
    made = np.empty((*shape, 3), dtype=np.float32)
    made[...] = rgb(colours[0])
    for colour in colours[1:]:
        noise = sum(smooth_noise(luck, shape, max(2, int(width * size))) * weight
                    for size, weight in ((0.055, 1.0), (0.022, 0.5)))
        made[noise > np.quantile(noise, 0.70)] = rgb(colour)
    return made


def smooth_noise(luck, shape, cell):
    grid = luck.random((shape[0] // cell + 3, shape[1] // cell + 3), dtype=np.float32)
    y, x = np.arange(shape[0]) / cell, np.arange(shape[1]) / cell
    row, column = y.astype(int), x.astype(int)
    down, across = (y - row)[:, None], (x - column)[None, :]
    down, across = down * down * (3 - 2 * down), across * across * (3 - 2 * across)
    upper = grid[row][:, column] * (1 - across) + grid[row][:, column + 1] * across
    lower = grid[row + 1][:, column] * (1 - across) + grid[row + 1][:, column + 1] * across
    return upper * (1 - down) + lower * down


if __name__ == "__main__":
    main()
