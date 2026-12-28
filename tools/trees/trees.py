"""Trees for every game: EZ-Tree grows them, this makes models of them that sway in the wind.

    python tools/trees/trees.py make --out FOLDER [--ez-tree FOLDER] [--only oak,pine] [--look realistic]
    python tools/trees/trees.py check FOLDER

One line in kinds.json is one kind of tree. README.md beside this file says the rest."""

from __future__ import annotations

import os

# Before numpy: it gets memory ready for every core, 800 MB in each process on a big machine.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "2")

import argparse
import io
import json
import math
import shutil
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pictures  # noqa: E402
import shape  # noqa: E402

LIBRARY = Path("G:/GameReady/ez-trees/ez-tree")
SCHEMA = "cinti-dex.game-ready/1"
LICENCE = {"id": "MIT", "name": "MIT, Daniel Greenheck 2024; bark ambientCG CC0", "file": "LICENSE.txt"}
CREDITS = ["Trees: EZ-Tree by Daniel Greenheck (MIT)", "Bark: ambientCG (CC0)"]
# look: (ending of the file, ending of the group, triangles near, triangles of a bare tree, far)
LOOKS = {"realistic": ("", "", 7000, 3200, 1700), "low_poly": ("-low", "-low", 1500, 700, 0),
         "any": ("-painted", "-painted", 2600, 1400, 700)}


class TreeError(RuntimeError):
    pass


def table() -> list[dict]:
    return json.loads((HERE / "kinds.json").read_text(encoding="utf-8"))["kinds"]


def wanted(only: set[str], looks: list[str]) -> list[dict]:
    """One entry for every model to be made."""
    jobs = []
    for line in table():
        if only and line["kind"] not in only:
            continue
        for number, seed in enumerate(line["seeds"]):
            season = line.get("season", "summer")
            job = {**line, "seed": seed, "number": number + 1,
                   "season": season[number % len(season)] if isinstance(season, list) else season}
            # No two of a kind are equally tall.
            job["height"] = round(line["height"] * (1.0, 0.88, 1.10, 0.95)[number % 4], 2)
            jobs += [{**job, "look": look} for look in looks if look in line.get("looks", list(LOOKS))]
    return jobs


def grow(jobs: list[dict], library: Path) -> dict:
    """The skeletons, from EZ-Tree in Node."""
    wishes = {f"{job['kind']}/{job['seed']}": {"base": job["base"], "seed": job["seed"], "options": job.get("options", {})} for job in jobs}
    with tempfile.TemporaryDirectory() as folder:
        ask, answer = Path(folder) / "wishes.json", Path(folder) / "skeletons.json"
        ask.write_text(json.dumps([{"id": key, **wish} for key, wish in wishes.items()]), encoding="utf-8")
        done = subprocess.run(["node", str(HERE / "grow.mjs"), str(library), str(ask), str(answer)],
                              capture_output=True, text=True, encoding="utf-8", timeout=300)
        if done.returncode:
            raise TreeError(f"EZ-Tree did not grow the trees: {done.stderr.strip()[-800:]}")
        return json.loads(answer.read_text(encoding="utf-8"))


# -- one model ----------------------------------------------------------------------------------

class Glb:
    """A .glb file written from arrays and pictures."""

    def __init__(self):
        self.binary = io.BytesIO()
        self.doc = {"asset": {"version": "2.0", "generator": "Cinti DEX trees, EZ-Tree 1.1.0",
                              "copyright": "EZ-Tree (c) 2024 Daniel Greenheck, MIT; bark ambientCG, CC0"},
                    "bufferViews": [], "accessors": [], "images": [], "textures": [], "materials": [], "meshes": [],
                    "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}],
                    "nodes": [], "scenes": [], "scene": 0}

    def _view(self, data: bytes, target: int | None = None) -> int:
        self.binary.write(b"\0" * (-self.binary.tell() % 4))
        view = {"buffer": 0, "byteOffset": self.binary.tell(), "byteLength": len(data)}
        self.binary.write(data)
        self.doc["bufferViews"].append({**view, **({"target": target} if target else {})})
        return len(self.doc["bufferViews"]) - 1

    def _numbers(self, values: np.ndarray, name: str) -> int:
        if name == "indices":
            values = values.astype(np.uint32 if values.max() > 65534 else np.uint16)
            entry = {"componentType": 5125 if values.dtype == np.uint32 else 5123, "type": "SCALAR"}
        elif name == "COLOR_0":
            values = (np.clip(values, 0, 1) * 255).round().astype(np.uint8)
            entry = {"componentType": 5121, "normalized": True, "type": "VEC4"}
        else:
            values = values.astype(np.float32)
            entry = {"componentType": 5126, "type": f"VEC{values.shape[1]}"}
        if name == "POSITION":
            entry.update(min=[float(v) for v in values.min(0)], max=[float(v) for v in values.max(0)])
        view = self._view(values.tobytes(), 34963 if name == "indices" else 34962)
        self.doc["accessors"].append({"bufferView": view, "count": len(values), **entry})
        return len(self.doc["accessors"]) - 1

    def picture(self, data: bytes, kind: str) -> int:
        self.doc["images"].append({"bufferView": self._view(data), "mimeType": f"image/{'jpeg' if kind == 'jpg' else kind}"})
        self.doc["textures"].append({"sampler": 0, "source": len(self.doc["images"]) - 1})
        return len(self.doc["textures"]) - 1

    def material(self, name: str, picture: int, bumps: int | None = None, holes: bool = False, rough: float = 0.95, both: bool = False) -> int:
        made = {"name": name, "pbrMetallicRoughness": {"baseColorTexture": {"index": picture}, "metallicFactor": 0.0, "roughnessFactor": rough}}
        if bumps is not None:
            made["normalTexture"] = {"index": bumps}
        if holes:
            made.update(alphaMode="MASK", alphaCutoff=0.5)
        if holes or both:
            made["doubleSided"] = True
        self.doc["materials"].append(made)
        return len(self.doc["materials"]) - 1

    def mesh(self, name: str, parts: list[tuple[shape.Part, int]]) -> int:
        primitives = []
        for part, material in parts:
            if part.count:
                arrays = part.joined()
                corners = self._numbers(arrays.pop("indices"), "indices")
                primitives.append({"attributes": {key: self._numbers(value, key) for key, value in arrays.items()},
                                   "indices": corners, "material": material})
        self.doc["meshes"].append({"name": name, "primitives": primitives})
        self.doc["nodes"].append({"name": name, "mesh": len(self.doc["meshes"]) - 1})
        self.doc["scenes"].append({"name": name, "nodes": [len(self.doc["nodes"]) - 1]})
        return len(primitives)

    def save(self, path: Path) -> None:
        data = self.binary.getvalue()
        data += b"\0" * (-len(data) % 4)
        doc = {key: value for key, value in self.doc.items() if value or key == "scene"}
        doc["buffers"] = [{"byteLength": len(data)}]
        text = json.dumps(doc, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        path.write_bytes(b"glTF" + struct.pack("<II", 2, 28 + len(text) + len(data)) + struct.pack("<I", len(text)) + b"JSON"
                         + text + struct.pack("<I", len(data)) + b"BIN\0" + data)


def build(job: dict, grown: dict, library: Path, path: Path) -> dict:
    """Makes one .glb and returns its line for index.json."""
    look = job["look"]
    _, _, budget, bare, far_budget = LOOKS[look]
    dead, snow = bool(job.get("dead")), float(job.get("snow", 0))
    tree = shape.read(grown, job["height"], job.get("wide", 1.0), job.get("thick", 1.0))
    tree.roots = float(job.get("roots", 1.0))
    small = min(1.0, 0.45 + job["height"] / 12)  # a bush needs fewer triangles than an oak
    budget = int((bare if dead else budget) * small)
    glb, far = Glb(), []
    if look == "low_poly":
        near = _plain(glb, job, tree, budget, dead, snow)
    else:
        near, far = _textured(glb, job, tree, budget, int(far_budget * small), dead, snow, library, look == "any")
    places = np.concatenate([part.joined()["POSITION"] for part, _ in near if part.count])
    for part, _ in near + far:
        part.bend(float(places[:, 1].max()))
    glb.mesh("near", near)
    if far:
        glb.mesh("far", far)
    glb.save(path)
    size = np.ptp(places, axis=0)
    name = job["name"]
    if look != "realistic":
        name += ", low poly" if look == "low_poly" else ", painted"
    return {"file": path.name, "name": name, "look": look, "kind": "nature", "words": job["words"], "themes": job.get("themes", []),
            "size": [round(float(size[0]), 2), round(float(places[:, 1].max()), 2), round(float(size[2]), 2)], "front": "+Z",
            "triangles": sum(part.triangles for part, _ in near), "bytes": path.stat().st_size, "animated": False, "clips": [],
            "sway": True, "group": job["kind"] + LOOKS[look][1], "credit": "",
            "far": sum(1 for part, _ in far if part.count), "far_triangles": sum(part.triangles for part, _ in far)}


@lru_cache(maxsize=4)
def _bark(folder: str, name: str, painted: bool, long_bumps: bool) -> tuple[bytes, bytes, float]:
    colour, bumps, tall = pictures.bark(folder, name, painted)
    small = bumps.resize((512, int(512 * min(tall, 1)) if long_bumps else 512))
    return pictures.packed(colour, "jpg"), pictures.packed(small, "jpg"), tall


@lru_cache(maxsize=4)
def _sheet(folder: str, leaf: str, season: str, snow: float, branch: bool) -> tuple[bytes, float, float]:
    sheet, wide, stem = pictures.leaf_sheet(folder, leaf, season, snow, branch)
    return pictures.packed(sheet, "png"), wide, stem


@lru_cache(maxsize=4)
def _fronds(season: str, painted: bool) -> bytes:
    return pictures.packed(pictures.frond_sheet(season, painted), "png")


def _textured(glb: Glb, job: dict, tree, budget: int, far_budget: int, dead: bool, snow: float, library: Path, painted: bool):
    folder = str(library / "textures")
    colour, bumps, tall = _bark(folder, job["bark"], painted, dead)
    halves, tile = job["bark"] in ("birch", "rimed"), float(job.get("bark_metres", 0.9))
    bare = job["season"] == "bare" and not dead
    share, far_share = (1.0, 1.0) if dead else (0.75 if painted else 0.4, 0.6) if bare else (job.get("wood_share", 0.30), 0.28)
    near = [shape.wood(tree, int(budget * share), tile, tall, halves, most=10 if painted else 12)]
    far = [shape.wood(tree, int(far_budget * far_share), tile, tall, halves, most=5,
                      thin=0.012 if dead or bare else 0.03, levels=9 if dead or bare else 1)]
    skin = glb.picture(colour, "jpg")
    materials = [glb.material("wind_bark", skin, None if painted else glb.picture(bumps, "jpg"))]
    if job.get("leaf") == "frond":
        near.append(shape.fronds(tree, job["fronds"], job["frond_metres"], job["seed"]))
        far.append(shape.fronds(tree, job["fronds"], job["frond_metres"], job["seed"], pieces=3))      # all of them: with half of them the crown thinned out at once
        materials.append(glb.material("wind_leaves", glb.picture(_fronds(job["season"], painted), "png"), holes=True, rough=0.7))
    elif bare:
        thick, share = job["height"] * 0.0008 + 0.0035, job.get("leaves_left", 1.0)
        near.append(shape.sprays(tree, near[0], budget - near[0].triangles, thick, job["seed"], share))
        far.append(shape.sprays(tree, far[0], far_budget - far[0].triangles, thick * 2, job["seed"], share, 4))
        materials.append(glb.material("wind_leaves", skin, rough=0.9))
    elif not dead:
        leaf = job["leaf"] if not painted or job["leaf"] == "twigs" else "painted-needles" if job["leaf"] == "pine" else "painted-leaves"
        # A painted tree shows its leaves, a real one hides them: whole branches of small twigs.
        branch = not painted and leaf != "twigs"
        sheet, wide, stem = _sheet(folder, leaf, job["season"], snow, branch)
        larger = job.get("leaf_size", 1.0) * (1.1 if painted else 1.14 if branch else 1.0)
        for parts, room in ((near, budget), (far, far_budget)):
            parts.append(shape.foliage(tree, room - parts[0].triangles, wide, stem, larger, job["seed"], job.get("leaves_left", 1.0),
                                       crossed=parts is near or painted))
        materials.append(glb.material("wind_leaves", glb.picture(sheet, "png"), holes=True, rough=0.8))
    if painted:
        near[0].tangents.clear()
        far[0].tangents.clear()
    return list(zip(near, materials)), list(zip(far, materials))


def _plain(glb: Glb, job: dict, tree, budget: int, dead: bool, snow: float):
    dead = dead or job["season"] == "bare"
    leaf = pictures.LEAVES[job["season"]]
    leaf = tuple(value * 1.12 for value in leaf)
    wood = {"birch": (196, 190, 176), "dead": (128, 116, 102), "rimed": (104, 98, 96), "palm": (142, 118, 90)}.get(job["bark"], (112, 82, 58))
    paint = glb.picture(pictures.packed(pictures.palette(leaf, wood, snow > 0), "png"), "png")
    palm = job.get("leaf") == "frond"
    skirts = tree.evergreen and job.get("crown") != "lumps"
    leaves, stones, wooden = None, [], budget if dead else 260
    if dead:
        pass
    elif palm:
        leaves = shape.fronds(tree, min(job["fronds"], 20), job["frond_metres"], job["seed"], 4, pictures.SHADES)
    elif skirts:
        leaves = shape.tiers(tree, budget - wooden, job.get("tiers", 6), pictures.SHADES, job["seed"], snow > 0)
    else:
        leaves, stones = shape.lumps(tree, budget - wooden, job.get("lumps", 9 if job["height"] > 3 else 5), pictures.SHADES, job["seed"])
    trunk = shape.plain_wood(tree, wooden, pictures.SHADES, not dead, not skirts, stones)
    near = [(trunk, glb.material("wind_bark", paint))]
    if leaves:
        near.append((leaves, glb.material("wind_leaves", paint, both=palm)))
    return near


# -- the set ------------------------------------------------------------------------------------

def licence(library: Path) -> str:
    return ("The models in this folder were grown with EZ-Tree 1.1.0 and use its twig pictures.\n"
            "The bark pictures come from ambientCG.com (Creative Commons CC0 1.0, public domain).\n\n"
            + (library / "LICENSE").read_text(encoding="utf-8").strip() + "\n")


def file_of(job: dict) -> str:
    return f"{job['kind']}-{job['number']:02d}{LOOKS[job['look']][0]}.glb"


def _batch(batch: list) -> list[dict]:
    return [build(*one) for one in batch]


def make(out: Path, library: Path, only: set[str], looks: list[str], workers: int = 4) -> dict:
    if not (library / "build" / "ez-tree.es.js").is_file():
        raise TreeError(f"no EZ-Tree in {library}: see README.md")
    out.mkdir(parents=True, exist_ok=True)
    jobs = wanted(only, looks)
    if not jobs:
        raise TreeError("nothing in kinds.json answers to that")
    grown = grow(jobs, library)
    batches: dict[tuple, list] = {}
    for job in jobs:
        batches.setdefault((job["kind"], job["look"]), []).append((job, grown[f"{job['kind']}/{job['seed']}"], library, out / file_of(job)))
    with ProcessPoolExecutor(min(workers, len(batches))) as pool:
        models = [line for lines in pool.map(_batch, batches.values()) for line in lines]
    for line in models:
        file = line["file"]
        print(f"{file:28} {line['size'][1]:5.1f} m  {line['triangles']:5} triangles, far {line['far_triangles']:4}  {line['bytes'] / 1e6:4.1f} MB")
    index = out / "index.json"
    old = json.loads(index.read_text(encoding="utf-8"))["models"] if index.is_file() else []
    fresh = {line["file"] for line in models}
    kept = [line for line in old if line["file"] not in fresh and (out / line["file"]).is_file()]
    document = {"schema": SCHEMA, "set": "ez-trees", "title": "EZ-Tree trees", "licence": LICENCE, "credits": CREDITS,
                "made_with": "EZ-Tree 1.1.0", "models": sorted(kept + models, key=lambda line: line["file"])}
    index.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    (out / "LICENSE.txt").write_text(licence(library), encoding="utf-8")
    return document


def check(folder: Path) -> list[str]:
    """What is wrong with a finished set, in sentences; nothing when it is fine."""
    wrong = []
    document = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    if not (folder / document["licence"]["file"]).is_file():
        wrong.append("the licence text is missing")
    for line in document["models"]:
        path = folder / line["file"]
        if not path.is_file():
            wrong.append(f"{line['file']} is missing")
            continue
        wrong += [f"{line['file']}: {problem}" for problem in problems(path, line)]
    return wrong


def problems(path: Path, line: dict) -> list[str]:
    data = path.read_bytes()
    size = int.from_bytes(data[12:16], "little")
    doc, binary = json.loads(data[20:20 + size]), data[28 + size:]
    kinds = {5126: np.float32, 5121: np.uint8, 5123: np.uint16, 5125: np.uint32}
    wide = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

    def numbers(index: int) -> np.ndarray:
        accessor = doc["accessors"][index]
        view = doc["bufferViews"][accessor["bufferView"]]
        return np.frombuffer(binary, kinds[accessor["componentType"]], accessor["count"] * wide[accessor["type"]],
                             view["byteOffset"]).reshape(accessor["count"], -1)
    found = []
    if len(data) != line["bytes"]:
        found.append("the index names another size of the file")
    names = [material["name"] for material in doc["materials"]]
    if any(name not in ("wind_bark", "wind_leaves") for name in names):
        found.append(f"materials {names}")
    triangles = 0
    for primitive in doc["meshes"][0]["primitives"]:
        attributes = {key: numbers(index) for key, index in primitive["attributes"].items()}
        corners = numbers(primitive["indices"])
        triangles += len(corners) // 3
        leaves = names[primitive["material"]] == "wind_leaves"
        places, wind = attributes["POSITION"], attributes["COLOR_0"] / 255
        if corners.max() >= len(places) or not np.isfinite(places).all():
            found.append("broken triangles")
        if (np.abs(np.linalg.norm(attributes["NORMAL"], axis=1) - 1) > 0.01).any():
            found.append("normals that are not of length 1")
        if not leaves and (wind[:, 0].max() > 0 or abs(places[:, 1].min()) > 0.4):
            found.append("bark that flutters, or a foot that is not at the ground")
        if leaves and wind[:, 0].min() < 0.25:
            found.append("leaves that do not flutter")
        bend = np.clip(places[:, 1] / line["size"][1], 0, 1) ** 2
        if np.abs(wind[:, 1] - bend).max() > 0.12:
            found.append("a bend that is not the square of the height")
    if triangles != line["triangles"]:
        found.append("the index names another number of triangles")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    todo = parser.add_subparsers(dest="todo", required=True)
    making = todo.add_parser("make")
    making.add_argument("--out", type=Path, required=True)
    making.add_argument("--ez-tree", type=Path, default=LIBRARY)
    making.add_argument("--only", default="")
    making.add_argument("--look", default="realistic,low_poly,any")
    todo.add_parser("check").add_argument("folder", type=Path)
    wish = parser.parse_args()
    try:
        if wish.todo == "make":
            make(wish.out, wish.ez_tree, {kind for kind in wish.only.split(",") if kind}, wish.look.split(","))
            return 0
        wrong = check(wish.folder)
        print("\n".join(wrong) or "all well")
        return bool(wrong)
    except TreeError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
