"""Make the whole stock of realistic people from people.json: python build.py FOLDER [name ...]

Every line of the table becomes one .glb (make_person.py inside Blender, three at once). Next to them go index.json, which the server reads (cast_real, ready_models), and
LICENSE.txt with a credit for everybody whose work is in it. With names only those are made
again; the index always lists what the folder holds.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "server"))

import glb  # noqa: E402
import movements  # noqa: E402  (the server's list of movements every person gets at the import)

BLENDER = os.environ.get("BLENDER", "blender")
CREDITS = Path(os.environ.get("MAKEHUMAN_CREDITS", "G:/FreeAssets/MakeHuman/CREDITS.md"))
WARDROBE = Path(os.environ.get("MPFB_DATA") or Path(os.environ.get("APPDATA", "")) /
                "Blender Foundation/Blender/4.5/extensions/.user/user_default/mpfb/data")
AT_ONCE = 3


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--table", type=Path, default=HERE / "people.json")
    args = parser.parse_args()
    table = json.loads(args.table.read_text(encoding="utf-8"))
    people = table["people"]
    unknown = set(args.names) - {line["file"] for line in people}
    if unknown:
        raise SystemExit(f"not in the table: {', '.join(sorted(unknown))}")
    thanks = {line["file"]: credits(line) for line in people}      # stops before the work when a licence does not fit
    args.folder.mkdir(parents=True, exist_ok=True)
    todo = [line for line in people if not args.names or line["file"] in args.names]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        for line, size in zip(todo, pool.map(lambda line: make(args.table, line["file"], args.folder), todo)):
            print(line["file"], size, flush=True)
    write_index(args.folder, table, thanks)


def make(table: Path, name: str, folder: Path) -> str:
    run = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(HERE / "make_person.py"), "--",
                          str(table), name, str(folder)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    said = [line for line in run.stdout.splitlines() if line.startswith("PERSON ")]
    if run.returncode or not said:
        raise SystemExit(f"{name}: {(run.stdout + run.stderr)[-1500:]}")
    cut_out(folder / f"{name}.glb")
    return said[-1][7:]


def cut_out(path: Path) -> None:
    """Hair, brows and beards are there or not there. Blender writes them as half transparent like glass:
    such strands are drawn in the wrong order and throw no shadow."""
    document, binary = glb.read(path)
    for material in document.get("materials") or []:
        if material.get("alphaMode") == "BLEND":
            material.update(alphaMode="MASK", alphaCutoff=0.4)
    glb.write(path, document, binary)


def worn(line: dict) -> list[str]:
    """Names of everything of the wardrobe that is in this model."""
    items = [line.get("hair"), line.get("beard"), *line.get("clothes", [])]
    return [item["asset"] if isinstance(item, dict) else item for item in items if item]


def credits(line: dict) -> list[str]:
    """One credit for each CC-BY thing this model wears; stops when something may not be used."""
    found = []
    for asset in worn(line):
        files = sorted(WARDROBE.glob(f"*/{asset}/*.mhclo"))
        if not files:
            raise SystemExit(f"{line['file']}: MPFB has no {asset}")
        header = files[0].read_text(encoding="utf-8", errors="replace")[:3000]
        if re.search(r"AGPL", header):
            raise SystemExit(f"{line['file']}: {asset} says AGPL in its own file; choose something else")
        row = re.search(rf"^\| {re.escape(asset)} \| ([^|]+) \| [^|]+ \| (\S+) \|", _credits(), re.MULTILINE)
        if row:
            version = re.search(r"CC[ -]BY[ -]?(\d\.\d)", header, re.IGNORECASE)
            found.append(f"{asset} by {row[1].strip()}, CC BY{' ' + version[1] if version else ''}, {row[2]} "
                         "(changed: colours, fewer triangles)")
    return found


def _credits() -> str:
    return CREDITS.read_text(encoding="utf-8")


def measure(path: Path) -> dict:
    """Triangles, bytes and [width, height, length] of a model that is there."""
    data = path.read_bytes()
    sheet = json.loads(data[20:20 + struct.unpack_from("<I", data, 12)[0]])
    parts = [part for mesh in sheet["meshes"] for part in mesh["primitives"]]
    spots = [sheet["accessors"][part["attributes"]["POSITION"]] for part in parts]
    size = [max(spot["max"][axis] for spot in spots) - min(spot["min"][axis] for spot in spots) for axis in range(3)]
    return {"size": [round(value, 3) for value in size], "front": "+Z",
            "triangles": sum(sheet["accessors"][part["indices"]]["count"] for part in parts) // 3, "bytes": len(data)}


def write_index(folder: Path, table: dict, thanks: dict[str, list[str]]) -> None:
    models = []
    for line in table["people"]:
        path = folder / f"{line['file']}.glb"
        if not path.is_file():
            continue
        models.append({
            "file": path.name, "name": line["name"], "look": "realistic", "kind": "character",
            "words": line["words"], "themes": line["themes"], **measure(path), "animated": True,
            "clips": [clip.name for clip in movements.PEOPLE], "sway": False, "group": line["group"],
            "credit": "; ".join(thanks[line["file"]]), **{key: line[key] for key in ("holds",) if key in line}})
    every = sorted({credit for line in models for credit in thanks[Path(line["file"]).stem]})
    index = {"schema": "cinti-dex.game-ready/1", "set": folder.name, "title": "MakeHuman people",
             "licence": {"id": "CC0+CC-BY", "name": "CC0 1.0 and CC BY (credits required)", "file": "LICENSE.txt"},
             "credits": every, "made_with": "MakeHuman/MPFB2 2.0.18", "models": models}
    (folder / "index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (folder / "LICENSE.txt").write_text(LICENCE + "".join(f"- {credit}\n" for credit in every), encoding="utf-8")
    print(f"{len(models)} models, {len(every)} credits -> {folder}")


LICENCE = """MakeHuman people - finished characters for games

The bodies, faces, skins, eyes and hair come from MakeHuman / MPFB2 and are CC0 1.0 (public domain):
https://creativecommons.org/publicdomain/zero/1.0/
Most clothes are CC0 too. The things below are CC BY: they may be used in games, also in games that
are sold, as long as their authors are named (https://creativecommons.org/licenses/by/4.0/ ; 3.0 where
it says so). So a game with one of these people shows that model's "credit" from index.json, for
example in its credits or its about box. Colours, pictures and the number of triangles were changed.

The files hold no movements. They are added when a game is made, from the packs of the person who
makes it, under the licences of those packs.

"""

if __name__ == "__main__":
    main()
