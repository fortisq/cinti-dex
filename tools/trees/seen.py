"""Up to which size on the screen the far shape of each tree may stand in for the near one. The number
goes into index.json as "far_points", measured like that of every other finished model
(tools/unreal_packs/convert.py): four sides, near and far, drawn by the processor and compared.

  python tools/trees/seen.py <folder with index.json> --work <folder for the pictures> [--only oak,pine]

A crown of leaves gets no number: its far shape has other leaves in other places, so no size passes a comparison point by
point, and "never" would forbid it for good. There the host goes by the height of the tree. What passes is bare or dead wood.

A tree is a little different: its file shows the near shape and keeps the far one in a scene of its own,
and the colour of its corners is the wind of the game, which Blender would paint with. So both shapes
are drawn from plain copies. What has been drawn stays in the work folder and is not drawn again.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "unreal_packs"))
import far  # noqa: E402
from convert import BLENDER  # noqa: E402

WIND = "COLOR_0"


def plain(source: Path, target: Path, shape: int) -> None:
    """A copy with one of the two shapes (0 near, 1 far) and without the wind."""
    document, binary = far.read(source)
    if len(document["meshes"]) != 2 or [node.get("mesh") for node in document["nodes"]] != [0, 1]:
        raise SystemExit(f"{source.name} is not a tree with a near and a far shape")
    document["nodes"] = [{"name": source.stem, "mesh": shape}]
    document["scenes"], document["scene"] = [{"nodes": [0]}], 0
    for mesh in document["meshes"]:
        for part in mesh["primitives"]:
            part["attributes"].pop(WIND, None)
    far.write(target, document, binary)


def draw(folder: Path, rows: list, work: Path) -> None:
    work.mkdir(parents=True, exist_ok=True)
    jobs = []
    for row in rows:
        name = row["file"][:-4]
        mark = work / name / "bytes.txt"                       # a tree made anew is drawn anew
        if (work / name / "far-300.png").exists() and mark.exists() and mark.read_text() == str(row["bytes"]):
            continue
        near, simple = work / f"{name}.near.glb", work / f"{name}.far.glb"
        plain(folder / row["file"], near, 0)
        plain(folder / row["file"], simple, 1)
        jobs.append([str(near), str(simple), str(work / name)])
    if not jobs:
        return
    (work / "jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
    subprocess.run([str(BLENDER), "-b", "--factory-startup", "-t", "6", "-P", str(HERE.parent / "unreal_packs" / "seen_in_blender.py"), "--",
                    str(work / "jobs.json")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    sizes = {row["file"][:-4]: row["bytes"] for row in rows}
    for near, simple, target in jobs:
        if (Path(target) / "far-300.png").exists():
            (Path(target) / "bytes.txt").write_text(str(sizes[Path(target).name]))
        Path(near).unlink()
        Path(simple).unlink()


def measured(work: Path, row: dict) -> int:
    views = sorted((work / row["file"][:-4]).glob("near-*.png"))
    if len(views) != 4:
        raise SystemExit(f"{row['file']} was not drawn, nothing written")
    opened = lambda file: numpy.asarray(Image.open(file).convert("RGBA"), numpy.float32)
    return far.fits_from([(opened(view), opened(view.with_name(view.name.replace("near", "far")))) for view in views])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--only", default="", help="only files with one of these words in their name")
    options = parser.parse_args()
    index = json.loads((options.folder / "index.json").read_text(encoding="utf-8"))
    words = [word for word in options.only.split(",") if word]
    rows = [row for row in index["models"] if row.get("far") and (not words or any(word in row["file"] for word in words))]
    draw(options.folder, rows, options.work)
    for row in rows:
        points = measured(options.work, row)
        row.pop("far_points", None)
        if points:
            row["far_points"] = points
        across = sum(side ** 2 for side in row["size"]) ** 0.5
        print(f"{row['file']:28} up to {points:3} points" + (f", from {across * 1304 / points:.0f} m" if points else ""))
    (options.folder / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
