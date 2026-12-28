"""Realistic military vehicles made by this DEX itself: shape by Blender, paint worked out by numpy.

  python tools/vehicles/vehicles.py shape tank        build, unfold and bake the shape (about 5 minutes)
  python tools/vehicles/vehicles.py paint tank        colour it in all its paints and write the .glb files
  python tools/vehicles/vehicles.py seen tank         measure from which size on the screen the simple shapes will do
  python tools/vehicles/vehicles.py publish           write the finished set to the shelf

Every .glb has the nodes hull, turret (turns on the ring), gun (child of the turret, turns on its trunnion), track_l and
track_r. Mesh 1 of the file is the simple shape for a distance: its parts follow the order of the near ones.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "unreal_packs")]
import far  # noqa: E402
import paint  # noqa: E402

NODES = ("hull", "turret", "gun", "track_l", "track_r", "wheel_fr", "wheel_fl", "wheel_mr", "wheel_ml", "wheel_rr", "wheel_rl")      # as in parts.py
BLENDER = Path(os.environ.get("DEX_BLENDER") or "C:/Program Files/Blender Foundation/Blender 4.5/blender.exe")
READY = Path(os.environ.get("DEX_GAME_READY") or "G:/GameReady")
SETS = {"dex-vehicles": "Military vehicles made by this DEX", "dex-weapons": "Hand weapons and helmets made by this DEX",
        "dex-village": "Northern village and town made by this DEX",
        "dex-stone-walls": "Walls of field stone, rough blocks and mud brick made by this DEX",
        "dex-fieldworks": "Trenches, sandbags, obstacles and wire made by this DEX"}
SMALL = 5000                                                        # so many triangles may be drawn whole at every distance
BUILT = ("dex-village", "dex-stone-walls")                          # all colours of a building share relief and roughness
SNOWED = (*BUILT, "dex-fieldworks")                                 # sets whose snow can be left out
LICENCE = {"id": "Made-for-DEX", "name": "Made for this DEX, owner: Cinti Labs", "file": "LICENSE.txt"}
SINK = 0.035                                                        # so deep a vehicle of its weight stands in the ground
ORDER = ("hull", *(name for name in NODES if name.startswith("wheel")), "track_l", "track_r", "turret", "gun")      # the order in which a host meets the parts
WAR, OLD = ["modern war"], ["modern war", "zombie"]
VEHICLES = {
    "tank": {"far": 3480, "looks": {
        "sand": ("battle-tank-sand", "Battle tank, sand paint", "battle tank mbt armour tracked desert sand military modern gun turret"),
        "green": ("battle-tank-green", "Battle tank, green and brown camouflage", "battle tank mbt armour tracked green camouflage military modern gun turret"),
        "winter": ("battle-tank-winter", "Battle tank, worn winter white", "battle tank mbt armour tracked winter snow white military modern gun turret")}},
    "tank:wreck": {"far": 3350, "group": "tank-wreck", "themes": OLD, "looks": {
        "burnt": ("battle-tank-wreck", "Burnt-out battle tank, turret askew, track thrown", "wreck wrecked burnt destroyed battle tank rust soot ruin battlefield")}},
    "carrier": {"far": 3700, "looks": {
        "sand": ("infantry-carrier-sand", "Infantry carrier with a gun turret, sand paint", "infantry fighting vehicle ifv apc armoured personnel carrier tracked troop transport desert sand military modern gun turret"),
        "green": ("infantry-carrier-green", "Infantry carrier, green and brown camouflage", "infantry fighting vehicle ifv apc armoured personnel carrier tracked troop transport green camouflage military modern gun turret"),
        "winter": ("infantry-carrier-winter", "Infantry carrier, worn winter white", "infantry fighting vehicle ifv apc armoured personnel carrier tracked troop transport winter snow white military modern gun turret")}},
}
_WORDS = "military truck lorry army transport supply six wheels 6x6 modern"
for _design, _name, _title, _more in (("canvas", "truck-canvas", "Army truck with a canvas cover", "canvas tarpaulin cover convoy"), ("open", "truck-open", "Army truck with an open bed", "open bed flatbed benches crates")):
    VEHICLES[f"truck:{_design}"] = {"far": 3200, "group": "army-truck", "looks": {
        "desert": (f"{_name}-sand", f"{_title}, sand paint", f"{_WORDS} {_more} desert sand"), "army": (f"{_name}-olive", f"{_title}, olive", f"{_WORDS} {_more} olive green"),
        "army-snow": (f"{_name}-olive-snow", f"{_title}, olive, light snow", f"{_WORDS} {_more} olive winter snow snowy")}}
del _WORDS, _design, _name, _title, _more
# How it is held is what weapon_hold.py knows: "rifle" (both hands, butt at the shoulder) or "pistol"; "type" says what it is.
GEAR = {"set": "dex-weapons", "side": 1024, "kind": "prop", "group": "weapon", "themes": ["modern war", "zombie", "crime"]}
VEHICLES |= {
    "weapons:rifle-west": {**GEAR, "far": 420, "more": {"weapon": "rifle", "type": "assault-rifle"}, "looks": {
        "coyote": ("rifle-carbine-sand", "Assault rifle with a sight, sand and black", "assault rifle carbine gun weapon automatic infantry soldier modern sight sand")}},
    "weapons:rifle-east": {**GEAR, "far": 420, "more": {"weapon": "rifle", "type": "assault-rifle"}, "looks": {
        "wood": ("rifle-wood", "Assault rifle with wooden stock and bent magazine", "assault rifle gun weapon automatic infantry soldier rebel militia guerrilla wood curved magazine")}},
    "weapons:machine-gun": {**GEAR, "far": 480, "more": {"weapon": "rifle", "type": "machine-gun"}, "looks": {
        "black": ("light-machine-gun", "Light machine gun with a belt", "light machine gun lmg saw belt fed weapon automatic infantry support soldier modern")}},
    "weapons:pistol": {**GEAR, "far": 180, "side": 512, "more": {"weapon": "pistol", "type": "pistol"}, "looks": {
        "black": ("pistol-service", "Service pistol", "pistol handgun gun weapon sidearm police soldier modern")}},
    "weapons:launcher": {**GEAR, "far": 420, "more": {"weapon": "rifle", "type": "rocket-launcher", "shoots": "rocket.glb"}, "looks": {
        "olive": ("rocket-launcher", "Shoulder-fired rocket launcher", "rocket launcher bazooka anti tank at weapon shoulder missile infantry soldier modern")}},
    "weapons:rocket": {**GEAR, "far": 120, "side": 512, "group": "projectile", "more": {"type": "rocket"}, "looks": {
        "olive": ("rocket", "Rocket in flight, fins out", "rocket missile projectile grenade shot ammunition")}},
    "weapons:helmet": {**GEAR, "far": 420, "group": "headgear", "more": {"worn_on": "head", "fits": "makehuman-people"}, "looks": {
        "helmet-sand": ("helmet-sand", "Combat helmet, sand camouflage", "helmet combat headgear soldier armour protection sand desert camouflage"),
        "helmet-green": ("helmet-green", "Combat helmet, green camouflage", "helmet combat headgear soldier armour protection green woodland camouflage")}},
}
del GEAR
# A look that ends in "-snow" has the snow on it; without it the same picture serves a model without the snow part.
RURAL, TOWN = ["modern war", "world war", "zombie", "farm"], ["modern war", "zombie", "city", "crime"]
HOUSE = "house village rural cottage farmhouse northern eastern europe slavic plaster sheet metal roof"


def seasons(file: str, title: str, words: str, *looks: str) -> dict:
    """{look: (file, title, words)}, with and without snow; "{}" in file and title is the colour."""
    made = {}
    for look in looks:
        colour, snow = look.removesuffix("-snow"), look.endswith("-snow")
        made[look] = (file.format(colour) + ("-snow" if snow else ""), title.format(colour) + (", snow" if snow else ""), words + (" snow snowy winter" if snow else ""))
    return made


VILLAGE = {"set": "dex-village", "kind": "building", "themes": RURAL}
FENCE, POLE = {**VILLAGE, "side": 1024, "kind": "prop", "group": "fence"}, {**VILLAGE, "side": 1024, "kind": "prop", "group": "power-pole"}
VEHICLES |= {
    "village:house-long": {**VILLAGE, "far": 5000, "group": "village-house", "looks": seasons("village-house-{}", "Village house, {} sheet-metal roof", HOUSE, "red-snow", "green-snow", "grey-snow", "ochre-snow", "red", "grey")},
    "village:house-small": {**VILLAGE, "far": 4300, "group": "village-house", "looks": seasons("village-cottage-{}", "Small village house, {} sheet-metal roof", HOUSE + " small", "blue-snow", "red-snow", "green")},
    "village:house-shelled": {**VILLAGE, "far": 2400, "group": "ruin", "looks": seasons("village-house-shelled-{}", "Village house with a shell hole, {} roof", HOUSE + " ruin ruined shelled bombed destroyed burnt war", "grey-snow", "red-snow", "grey")},
    "village:shed": {**VILLAGE, "far": 700, "side": 1024, "group": "village-shed", "looks": seasons("village-shed", "Shed of planks with firewood", "shed barn hut outhouse planks firewood village northern farm", "raw-snow", "raw")},
    "village:fence-planks": {**FENCE, "far": 160, "looks": seasons("fence-planks", "Tall plank fence, 3 m", "fence planks boards wooden village northern yard", "painted-green-snow", "painted-green")},
    "village:fence-planks-broken": {**FENCE, "far": 160, "looks": seasons("fence-planks-broken", "Broken plank fence, 3 m", "fence planks broken wooden village northern", "painted-green-snow", "painted-green")},
    "village:fence-pickets": {**FENCE, "far": 200, "looks": seasons("fence-pickets", "Picket fence, 3 m", "fence pickets low garden wooden village northern", "painted-white-snow", "painted-white")},
    "village:pole": {**POLE, "far": 160, "looks": seasons("power-pole-village", "Wooden power pole with a lamp", "power pole utility telegraph electric street lamp wooden village northern", "raw-snow", "raw")},
    "village:pole-broken": {**POLE, "far": 200, "looks": seasons("power-pole-village-broken", "Power pole, snapped", "power pole broken snapped fallen utility wooden village northern war", "raw-snow", "raw")},
    "village:block": {**VILLAGE, "far": 4500, "themes": TOWN, "group": "apartment-block", "looks": seasons("apartment-block", "Apartment block of concrete panels, five floors", "apartment block flats panel building soviet northern eastern europe concrete residential city town", "concrete-snow", "concrete")},
    "village:block-ruin": {**VILLAGE, "far": 6000, "themes": TOWN, "group": "ruin", "looks": seasons("apartment-block-ruin", "Apartment block, one end collapsed", "apartment block flats panel building soviet northern eastern europe concrete ruin ruined collapsed destroyed shelled bombed war", "concrete-snow", "concrete")},
}
STONES = "wall stone stones dry fieldstone masonry low field compound boundary garden farm cover"
for _part, _file, _title, _words in (("straight", "stone-wall", "Dry stone wall, 3 m", ""), ("second", "stone-wall-b", "Dry stone wall, 3 m, second kind", ""),
                                     ("breach", "stone-wall-breach", "Dry stone wall with a breach, 3 m", " broken gap breach rubble"), ("end", "stone-wall-end", "Dry stone wall that ends in rubble, 3 m", " broken end rubble"),
                                     ("corner", "stone-wall-corner", "Corner of a dry stone wall, 1.5 m each way", " corner")):
    VEHICLES[f"fieldstone:{_part}"] = {"set": "dex-stone-walls", "kind": "prop", "side": 1024, "far": 420, "group": "stone-wall", "themes": ["modern war", "western", "ancient", "farm", "wilderness"], "looks": {
        "stone-sand": (f"{_file}-sand", f"{_title}, sandstone", f"{STONES}{_words} sand sandstone desert arid"), "stone-grey": (f"{_file}-grey", f"{_title}, grey", f"{STONES}{_words} grey mossy northern"),
        "stone-grey-snow": (f"{_file}-grey-snow", f"{_title}, grey, snow", f"{STONES}{_words} grey northern snow snowy winter")}}
FIELD = {"set": "dex-fieldworks", "kind": "prop", "side": 1024, "themes": ["modern war", "world war"]}
BAGS, WORKS = {**FIELD, "group": "sandbags"}, {**FIELD, "side": 2048, "group": "trench"}
SACKS, DITCH = "sandbag wall sandbags barricade cover defence trench bunker emplacement", "trench earth dug soldiers defence front line cover piece fits together"


def bags(design: str, far_: int, file: str, title: str, words: str = "") -> dict:
    return {f"fieldworks:{design}": {**BAGS, "far": far_, "looks": {
        "bags-sand": (f"{file}-sand", f"{title}, sand", f"{SACKS}{words} desert sand tan"), "bags-olive": (f"{file}-olive", f"{title}, olive", f"{SACKS}{words} green olive field forest"),
        "bags-olive-snow": (f"{file}-olive-snow", f"{title}, olive, snow", f"{SACKS}{words} winter snow snowy")}}}


def trench(design: str, far_: int, title: str, words: str) -> dict:
    return {f"fieldworks:trench-{design}": {**WORKS, "far": far_, "looks": {
        "earth": (f"trench-{design}-earth", f"{title}, dry earth", f"{DITCH} {words} summer dry"), "mud": (f"trench-{design}-mud", f"{title}, mud", f"{DITCH} {words} mud muddy wet rain autumn"),
        "earth-snow": (f"trench-{design}-snow", f"{title}, snow", f"{DITCH} {words} winter snow snowy frozen")}}}


def obstacle(design: str, far_: int, group: str, file: str, title: str, words: str, paint_: str) -> dict:
    return {f"fieldworks:{design}": {**FIELD, "group": group, "far": far_, "looks": {paint_: (file, title, words), f"{paint_}-snow": (f"{file}-snow", f"{title}, snow", f"{words} winter snow snowy")}}}


VEHICLES |= {
    **bags("bags-straight", 560, "sandbag-wall", "Sandbag wall, straight, 3 m"), **bags("bags-curved", 640, "sandbag-wall-curved", "Sandbag wall, curved, 3.5 m", " curved round"),
    **bags("bags-low", 380, "sandbag-wall-low", "Low sandbag wall, 3 m", " low"), **bags("bags-broken", 560, "sandbag-wall-broken", "Broken sandbag wall, 3 m", " broken breach destroyed"),
    **bags("bags-nest", 1100, "sandbag-nest", "Round sandbag position with a way in", " nest round ring gun position machine gun mortar"),
    **trench("straight", 860, "Trench, straight, 4 m, boards hold one wall", "straight"), **trench("bags", 920, "Trench, straight, 4 m, sandbags along the edge", "straight sandbags parapet firing step"),
    **trench("bend", 860, "Trench, bend of 45 degrees", "bend corner curve"), **trench("junction", 920, "Trench, junction of three ways", "junction crossing branch t"),
    **trench("end", 800, "Trench, closed end with a ladder", "end ladder exit"), **trench("dugout", 1400, "Dugout: a trench under a roof of logs and earth", "dugout bunker shelter logs roof covered"),
    **obstacle("hedgehog", 150, "tank-obstacle", "tank-obstacle-steel", "Anti-tank obstacle, three crossed steel beams", "anti tank obstacle hedgehog steel beams beach barricade roadblock defence", "iron"),
    **obstacle("tooth", 60, "tank-obstacle", "tank-obstacle-concrete", "Anti-tank obstacle, one concrete tooth", "anti tank obstacle dragon teeth concrete pyramid block roadblock defence line", "cement"),
    **obstacle("teeth", 220, "tank-obstacle", "tank-obstacle-concrete-row", "Anti-tank obstacle, four concrete teeth", "anti tank obstacle dragon teeth concrete pyramid blocks row roadblock defence line", "cement"),
    **obstacle("wire", 900, "barbed-wire", "barbed-wire-coil", "Coil of barbed wire, 4 m", "barbed wire razor concertina coil roll fence obstacle entanglement front line defence", "iron"),
    **obstacle("wire-triple", 2100, "barbed-wire", "barbed-wire-coils-stacked", "Three coils of barbed wire on top of each other, 4 m", "barbed wire razor concertina coils stacked high fence obstacle entanglement front line defence", "iron"),
}
YARD = "wall yard compound courtyard enclosure rough blocks tall desert arid village middle east cover"
for _part, _file, _title, _words in (("yard", "yard-wall", "Yard wall of rough blocks, 3 m long and 2 m high", ""), ("yard-second", "yard-wall-b", "Yard wall of rough blocks, 3 m, second kind", ""),
                                     ("yard-worn", "yard-wall-worn", "Yard wall that steps down, 3 m", " worn crumbled end"), ("yard-breach", "yard-wall-breach", "Yard wall with a breach, 3 m", " broken gap breach rubble destroyed"),
                                     ("yard-low", "yard-wall-low", "Foundations of a yard wall, 3 m", " low rest ruin foundations rubble"), ("yard-corner", "yard-wall-corner", "Corner of a yard wall, 1.5 m each way", " corner"),
                                     ("yard-gate", "yard-wall-gate", "Yard wall with a gate of planks, 3 m", " gate door entrance planks")):
    VEHICLES[f"fieldstone:{_part}"] = {"set": "dex-stone-walls", "kind": "prop", "side": 1024, "far": 640, "group": "yard-wall", "themes": ["modern war", "ancient", "western", "egypt"], "looks": {
        "mud-brick": (f"{_file}-mud", f"{_title}, mud brick", f"{YARD}{_words} mud brick adobe brown"), "stone-sand": (f"{_file}-stone", f"{_title}, sandstone", f"{YARD}{_words} sandstone stone pale")}}
del VILLAGE, FENCE, POLE, _part, _file, _title, _words, FIELD, BAGS, WORKS, YARD


def set_of(name: str) -> str:
    return VEHICLES[name].get("set", "dex-vehicles")


def ready_of(name: str, options) -> Path:
    """The vehicles lie in work/ready, every other set in a folder of its own."""
    return options.work / ("ready" if set_of(name) == "dex-vehicles" else "ready-" + set_of(name))


def say(text: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {text}", flush=True)


def blender(script: str, *words) -> str:
    """One Blender, six threads, behind everything else."""
    command = [str(BLENDER), "-b", "--factory-startup", "-t", "6", "-P", str(HERE / script), "--", *map(str, words)]
    result = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=3000,
                            creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    lines = [line for line in (result.stdout + result.stderr).splitlines() if line.startswith(("SHAPE", "SHOW", "Traceback", "  File", "    ")) or "Error" in line]
    print("\n".join(lines[-40:]), flush=True)
    if result.returncode or any("Error" in line or line.startswith("Traceback") for line in lines):
        raise SystemExit(f"Blender stopped in {script}")
    return result.stdout


def side_of(name: str, options) -> int:
    return options.side or VEHICLES[name].get("side", 2048)


def step_shape(name: str, options) -> None:
    blender("shape_in_blender.py", name, options.work / name.replace(":", "-"), side_of(name, options), VEHICLES[name]["far"], *(["unlit"] if options.unlit else ["quick"] if options.quick else []))


def write_glb(path: Path, name: str, folder: Path, pictures: dict, sink: float = SINK, without=()) -> dict:
    """The model with its nodes and pictures; what the index says about it."""
    from PIL import Image
    shape, marks = np.load(folder / "shape.npz"), json.loads((folder / "marks.json").read_text(encoding="utf-8"))
    nodes = [node for node in ORDER if f"near_{node}_vertex" in shape and node not in without]
    called = marks["facts"].get("names") or {}
    document = {"asset": {"version": "2.0", "generator": "Cinti DEX vehicles"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": name, "translation": [0, -sink, 0], "children": []}],
                "meshes": [], "images": [], "textures": [], "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
                "materials": [{"name": name, "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicRoughnessTexture": {"index": 2}},
                               "normalTexture": {"index": 1}, "occlusionTexture": {"index": 2}}]}
    binary = bytearray()

    def primitive(kind: str, node: str) -> dict:
        vertex, index = shape[f"{kind}_{node}_vertex"], shape[f"{kind}_{node}_index"]
        names = {"POSITION": far.add(document, binary, vertex[:, :3].copy(), "VEC3", 34962, True), "NORMAL": far.add(document, binary, unit(vertex[:, 3:6]), "VEC3", 34962)}
        if kind == "near":
            names["TANGENT"] = far.add(document, binary, np.concatenate([unit(vertex[:, 6:9]), np.where(vertex[:, 9:10] < 0, -1, 1)], axis=1).astype(np.float32), "VEC4", 34962)
        names["TEXCOORD_0"] = far.add(document, binary, vertex[:, 10:12].copy(), "VEC2", 34962)
        return {"attributes": names, "indices": far.add(document, binary, index.astype(np.uint32), "SCALAR", 34963), "material": 0}

    numbers, low, high, triangles = {}, [], [], 0
    for node in nodes:
        numbers[node] = len(document["meshes"])
        document["meshes"].append({"name": called.get(node, node), "primitives": [primitive("near", node)]})
        if not numbers[node]:                                         # mesh 1 is the simple shape, all parts in one
            document["meshes"].append({"name": "far", "primitives": [primitive("far", one) for one in nodes]})
        pivot = axes(marks["pivots"].get(node, (0, 0, 0)))
        place = shape[f"near_{node}_vertex"][:, :3] + pivot
        low.append(place.min(axis=0))
        high.append(place.max(axis=0))
        triangles += len(shape[f"near_{node}_index"]) // 3
    places = {}
    for node in nodes:
        pivot = axes(marks["pivots"].get(node, (0, 0, 0)))
        parent = "turret" if node == "gun" else None
        places[node] = len(document["nodes"])
        document["nodes"].append({"name": called.get(node, node), "mesh": numbers[node], "translation": [round(float(v), 5) for v in pivot - (axes(marks["pivots"].get(parent, (0, 0, 0))) if parent else 0)]})
        document["nodes"][places[parent] if parent else 0].setdefault("children", []).append(places[node])
    for number, key in enumerate(("base", "normal", "orm")):
        data = io.BytesIO()
        Image.fromarray(pictures[key]).save(data, "JPEG", quality={"base": 90, "normal": 92, "orm": 86}[key], subsampling=0)
        binary.extend(b"\0" * (-len(binary) % 4))
        document["bufferViews"].append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(data.getvalue())})
        binary.extend(data.getvalue())
        document["images"].append({"bufferView": len(document["bufferViews"]) - 1, "mimeType": "image/jpeg", "name": f"{name}-{key}"})
        document["textures"].append({"source": number, "sampler": 0})
    path.parent.mkdir(parents=True, exist_ok=True)
    far.write(path, document, binary)
    low, high = np.min(low, axis=0), np.max(high, axis=0)
    return {"size": [round(float(v), 2) for v in high - low], "triangles": triangles, "bytes": path.stat().st_size, "far": len(nodes),
            "far_triangles": sum(len(shape[f"far_{node}_index"]) // 3 for node in nodes),
            "parts": None if "wreck" in name or called or len(nodes) == 1 else {node: [round(float(v), 3) for v in axes(marks["pivots"].get(node, (0, 0, 0)))] for node in nodes},
            "muzzle": [round(float(v), 3) for v in axes(marks["facts"]["muzzle"])] if "muzzle" in marks["facts"] else None}


def axes(point) -> np.ndarray:
    x, y, z = point
    return np.array([-x, z, y], np.float32)


def unit(rows) -> np.ndarray:
    return (rows / np.maximum(np.linalg.norm(rows, axis=1, keepdims=True), 1e-6)).astype(np.float32)


def step_paint(name: str, options) -> None:
    told, folder = VEHICLES[name], options.work / name.replace(":", "-")
    side, ready = side_of(name, options), ready_of(name, options)
    skin, rows, note, before, shared = paint.Skin(folder, side), {}, ready / "index.json", None, {}
    for look, (file, title, words) in sorted(told["looks"].items()):
        if options.only and look not in options.only.split(","):
            continue
        built, snowed, winter = set_of(name) in BUILT, set_of(name) in SNOWED, look.endswith("-snow")
        colour = look.removesuffix("-snow") if built else look
        if snowed or colour != before:
            made = paint.paint(folder, colour, side, skin, snowy=snowed and winter)
            # all colours of a building share relief and roughness, byte for byte: a host needs them only once (winter has its own)
            before, pictures = colour, {**made, **(shared.setdefault(snowed and winter, {key: made[key] for key in ("normal", "orm")}) if built else {})}
        facts = write_glb(ready / f"{file}.glb", file, folder, pictures, sink=SINK if told.get("kind", "vehicle") == "vehicle" else 0,
                          without=("turret",) if snowed and not winter else ())
        rows[f"{file}.glb"] = {"file": f"{file}.glb", "name": title, "look": "realistic", "kind": told.get("kind", "vehicle"), "words": words,
                               "themes": told.get("themes", WAR), "front": "+Z", "animated": False, "clips": [], "sway": False,
                               "group": told.get("group", name), "credit": "", **told.get("more", {}), **({"season": "winter"} if look.endswith("-snow") else {}), **{key: value for key, value in facts.items() if value is not None}}
        if "joins" in skin.marks["facts"]:                           # where the next piece goes on: x, z of the game, and its turn around the upright
            rows[f"{file}.glb"]["joins"] = [[round(-x, 3), round(y, 3), turned] for x, y, turned in skin.marks["facts"]["joins"]]
        say(f"{file}: {facts['triangles']} triangles, far {facts['far_triangles']}, {facts['bytes'] / 2 ** 20:.1f} MB, {facts['size']} m")
    if note.exists():
        rows = {row["file"]: row for row in json.loads(note.read_text(encoding="utf-8"))["models"]} | rows
    note.write_text(json.dumps({"schema": "cinti-dex.game-ready/1", "set": set_of(name), "title": SETS[set_of(name)], "licence": LICENCE, "credits": [],
                                "made_with": "tools/vehicles (Blender shape, computed paint)", "models": list(rows.values())}, indent=1, ensure_ascii=False), encoding="utf-8")


def too_smeared(folder: Path, most: float = 0.02) -> list:
    """Files whose far shape draws more than this share of its surface with a picture that is pulled out of shape."""
    found = ((path.name, far.smeared(path, plain="snow")[0]) for path in sorted(folder.glob("*.glb")))
    return [(name, share) for name, share in found if share > most]


def back_in_place(spots, now, before, triangles, simple):
    """The surface may have been unfolded onto other places in the picture since the model was made: every triangle of the
    simple shape goes the way of that triangle of the near one in whose picture its middle lies."""
    if np.abs(now - before).max() < 1e-4:
        return spots
    a, b, c = (now[triangles[:, k]].astype(np.float64) for k in range(3))
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    good = np.abs(area) > 1e-12
    a, b, c, area, corners = a[good], b[good], c[good], area[good], triangles[good]
    way = np.linalg.solve(np.concatenate([np.stack([a, b, c], axis=1), np.ones((len(a), 3, 1))], axis=2), before[corners].astype(np.float64))
    spots = spots.astype(np.float64)
    placed, middle = spots.copy(), spots[simple].mean(axis=1)
    for start in range(0, len(simple), 200):
        x, y = (middle[start:start + 200, k, None] - a[None, :, k] for k in range(2))
        u = (x * (c[:, 1] - a[:, 1]) - y * (c[:, 0] - a[:, 0])) / area
        v = ((b[:, 0] - a[:, 0]) * y - (b[:, 1] - a[:, 1]) * x) / area
        inside = np.minimum(np.minimum(u, v), 1 - u - v).argmax(axis=1)              # the one it lies deepest in
        for three, which in zip(simple[start:start + 200], inside):
            placed[three] = np.c_[spots[three], np.ones(3)] @ way[which]
    return placed


def step_far(name: str, options) -> None:
    """A new simple shape for finished models. Shape, picture and light of the near one stay; they must be the same as before."""
    folder, ready = options.work / name.replace(":", "-"), ready_of(name, options)
    shape = np.load(folder / "shape.npz")
    index = json.loads((ready / "index.json").read_text(encoding="utf-8"))
    for file, *_ in VEHICLES[name]["looks"].values():
        path = ready / f"{file}.glb"
        document, binary = far.read(path)
        near = [number for number in range(len(document["meshes"])) if number != 1]
        nodes = [node for node in ORDER if f"near_{node}_vertex" in shape]
        if set_of(name) in SNOWED and len(near) < len(nodes):         # this one is without snow
            nodes.remove("turret")
        spots = {}
        for node, number in zip(nodes, near, strict=True):
            part, vertex = document["meshes"][number]["primitives"][0], shape[f"near_{node}_vertex"]
            places, picture = (far.values(document, binary, part["attributes"][key]) for key in ("POSITION", "TEXCOORD_0"))
            # corner by corner of every triangle: where the unfolding came out differently, the list of corners has another order
            mine, theirs = shape[f"near_{node}_index"].reshape(-1), far.values(document, binary, part["indices"]).reshape(-1)
            if places.shape != (len(vertex), 3) or mine.shape != theirs.shape or np.abs(places[theirs] - vertex[mine, :3]).max() > 1e-4:
                raise SystemExit(f"{file}: {node} is not the shape this model was made of, nothing changed")
            spots[node] = back_in_place(shape[f"far_{node}_vertex"][:, 10:12], vertex[mine, 10:12], picture[theirs], np.arange(len(mine)).reshape(-1, 3), shape[f"far_{node}_index"].reshape(-1, 3))
        binary = far.take_out(document, binary, 1)
        for node in nodes:
            vertex = shape[f"far_{node}_vertex"]
            document["meshes"][1]["primitives"].append({"attributes": {
                "POSITION": far.add(document, binary, vertex[:, :3].copy(), "VEC3", 34962, True), "NORMAL": far.add(document, binary, unit(vertex[:, 3:6]), "VEC3", 34962),
                "TEXCOORD_0": far.add(document, binary, spots[node].astype(np.float32), "VEC2", 34962)},
                "indices": far.add(document, binary, shape[f"far_{node}_index"].astype(np.uint32), "SCALAR", 34963), "material": 0})
        far.write(path, document, binary)
        row = next(row for row in index["models"] if row["file"] == path.name)
        row["far_triangles"], row["bytes"] = sum(len(shape[f"far_{node}_index"]) // 3 for node in nodes), path.stat().st_size
        say(f"{path.name}: far {row['far_triangles']}, {100 * far.smeared(path, plain="snow")[0]:.1f} % stretched")
    (ready / "index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False), encoding="utf-8")


def step_seen(name: str, options) -> None:
    """For the whole set this one belongs to: up to which size on the screen the simple shape may stand in for the model, for the game."""
    from convert import Shelf, seen_from
    ready = ready_of(name, options)
    index = json.loads((ready / "index.json").read_text(encoding="utf-8"))
    rows = [row for row in index["models"] if row.get("far")]
    with Shelf(None, options.work) as shelf:
        told = seen_from(ready, rows, options.work / f"seen-{set_of(name)}", shelf)
    for row in rows:
        row["far_points"] = max(1, told[row["file"]]["points"])       # 0 would mean: never measured
    (ready / "index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False), encoding="utf-8")


def step_publish(name: str, options) -> None:
    from convert import Shelf
    source, target = ready_of(name, options), options.ready / set_of(name)
    index = json.loads((source / "index.json").read_text(encoding="utf-8"))
    smeared = dict(too_smeared(source)) if set_of(name) in BUILT else {}
    if bad := [(row["file"], smeared[row["file"]]) for row in index["models"] if row["file"] in smeared and row["triangles"] > SMALL]:
        raise SystemExit(f"not published, far shape smeared: {bad}")
    for row in index["models"]:                                      # a game had black heaps of splinters for walls: what is not
        if row.get("far") and (row.get("far_points") == 1 or row["file"] in smeared):      # right from afar is drawn whole everywhere
            row["far"] = 0
            say(f"{row['file']}: its far shape " + ("is smeared" if row["file"] in smeared else "fits at no size") + " and is not offered")
    with Shelf(options.polite, options.work) as shelf:
        target.mkdir(parents=True, exist_ok=True)
        (target / "LICENSE.txt").write_text(f"{LICENCE['name']}\n\nThese models were made by the scripts in tools/vehicles of the DEX: no bought or downloaded\n"
                                            "asset is in them. They follow no real maker's design and carry no real army's marks.\n", encoding="utf-8")
        for row in index["models"]:
            here, there = source / row["file"], target / row["file"]
            if there.exists() and there.stat().st_size == here.stat().st_size and there.read_bytes() == here.read_bytes():
                continue                                            # a game may be reading it: what is right stays untouched
            shelf.copy(here, there)
        # what lies there already and was not made anew stays in the set
        made, old = {row["file"] for row in index["models"]}, target / "index.json"
        kept = [row for row in json.loads(old.read_text(encoding="utf-8"))["models"] if row["file"] not in made and (target / row["file"]).exists()] if old.exists() else []
        index["models"] = kept + index["models"]
        (target / "index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False), encoding="utf-8")
    say(f"{len(index['models'])} models in {target}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("shape", "paint", "far", "seen", "publish"))
    parser.add_argument("vehicle", nargs="?", default="tank")
    parser.add_argument("--work", type=Path, default=Path("tmp-vehicles"))
    parser.add_argument("--ready", type=Path, default=READY)
    parser.add_argument("--side", type=int, help="pictures of this size instead of the usual")
    parser.add_argument("--only", help="some paints only: sand,winter")
    parser.add_argument("--quick", action="store_true", help="few light samples: to look at the shape")
    parser.add_argument("--unlit", action="store_true", help="no light at all: only to look at shapes and pictures")
    parser.add_argument("--polite", help="address of a live server that must stay quick while the shelf is used")
    options = parser.parse_args()
    options.work = options.work.resolve()
    {"shape": step_shape, "paint": step_paint, "far": step_far, "seen": step_seen, "publish": step_publish}[options.step](options.vehicle, options)


if __name__ == "__main__":
    main()
