"""From an artist's animal file to one finished animal: the step between the cast and the engine.

    prepare(source, asset, output, report_path)  -> report

`asset` is a cast entry with `x-animal` (see cast_finder.to_asset). Blender keeps the one body
that is asked for, gives it its real height, lets it look the way people do and cuts the
movements out of the artist's long take. Finished animals are kept beside the database, so an
animal is made once for all games.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Callable

import config
import fbx_text
from blender_normalizer import BlenderNormalizer, NormalisationError

TEMPLATE = Path(__file__).resolve().parent / "blender_templates" / "animal_model.py"


def is_animal(asset: dict) -> bool:
    return bool(asset.get("x-animal"))


def fetch_member(pack_id: str, member: str) -> bytes:
    """One file out of a pack on the asset drive."""
    with zipfile.ZipFile(Path(config.USB_ROOT) / pack_id) as archive:
        return archive.read(member)


def prepare(source: Path, asset: dict, output: Path, report_path: Path, *,
            normaliser: BlenderNormalizer | None = None,
            fetch: Callable[[str, str], bytes] | None = None, store: Path | None = None) -> dict:
    """Write the finished animal to `output` (GLB) and return Blender's report.

    The report has the keys of BlenderNormalizer.normalize and `picture`: the colour picture
    made for a body that has none (a Path beside the GLB), else None.
    Raises NormalisationError when it cannot be made.
    """
    normaliser, fetch = normaliser or BlenderNormalizer(), fetch or fetch_member
    output, report_path = Path(output), Path(report_path)
    clips, files = asset.get("x-clips") or {}, {}
    try:
        for name, clip in clips.items():
            if clip.get("member"):
                files[name] = fetch(clip["pack"], clip["member"])
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        raise NormalisationError(f"a movement of the {asset['x-animal']} cannot be read: {exc}") from exc
    job = {"role": asset["x-animal"], "height": float(asset.get("x-height") or 1.0),
           "body": list(asset.get("x-body") or []), "turn": asset.get("x-turn"),
           "flap": asset.get("x-flap") or False, "clips": clips,
           "picture": not (asset.get("x-atlas") or asset.get("x-white"))}
    data = Path(source).read_bytes()
    key = _key(job, data, files)
    store = store or Path(config.DB_PATH).parent / "animals"
    finished = store / f"{key}.json"
    if not finished.is_file():
        _make(job, data, Path(source).suffix or ".fbx", files, store, key, normaliser)
    report = json.loads(finished.read_text(encoding="utf-8"))
    for folder in (output.parent, report_path.parent):
        folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(store / f"{key}.glb", output)
    picture = output.with_suffix(".png") if job["picture"] else None
    if picture:
        shutil.copyfile(store / f"{key}.png", picture)
    dex = asset.get("dex") or {}
    if asset.get("x-white"):
        picture = output.with_suffix(".png")
        try:
            picture.write_bytes(_whitened(fetch(dex.get("pack_id"), asset["x-white"])))
        except (OSError, KeyError, zipfile.BadZipFile) as exc:
            raise NormalisationError(f"the colours of the {asset['x-animal']} cannot be read: {exc}") from exc
    report.update({"role": asset.get("x-role") or asset["x-animal"], "output": str(output),
                   "source": f"{dex.get('pack_id')}:{dex.get('member_path')}"})
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return {**report, "picture": picture}


def _make(job: dict, data: bytes, suffix: str, files: dict[str, bytes], store: Path, key: str,
          normaliser: BlenderNormalizer) -> None:
    """Let Blender make the animal and put it in the store; the report goes last."""
    blender, version = normaliser.detect_blender()
    if not blender:
        raise NormalisationError("Blender executable not found")
    store.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="making-", dir=store) as scratch:
        folder = Path(scratch).resolve()
        (folder / f"model{suffix}").write_bytes(_readable(data))
        clips = dict(job["clips"])
        for name, content in files.items():
            (folder / f"clip-{name}.fbx").write_bytes(_readable(content))
            clips[name] = {**{part: clips[name][part] for part in ("from", "to") if part in clips[name]},
                           "file": str(folder / f"clip-{name}.fbx")}
        made = {ending: folder / f"{key}.{ending}" for ending in ("glb", "png", "json")}
        (folder / "job.json").write_text(json.dumps({
            **job, "clips": clips, "input": str(folder / f"model{suffix}"), "output": str(made["glb"]),
            "picture": str(made["png"]) if job["picture"] else "", "report": str(made["json"])}),
            encoding="utf-8")
        code, log = normaliser.runner(
            [str(blender), "-b", "--factory-startup", "--python", str(TEMPLATE), "--",
             str(folder / "job.json")], normaliser.timeout)
        report = json.loads(made["json"].read_text(encoding="utf-8")) if made["json"].is_file() else {}
        endings = ["glb", "png"] if job["picture"] else ["glb"]
        if report.get("status") != "pass" or not all(made[ending].is_file() for ending in endings):
            raise NormalisationError(f"the {job['role']} could not be made (exit {code}): "
                                     f"{report.get('error') or log[-1200:]}")
        report.update({"detected_version": version,
                       "output_sha256": hashlib.sha256(made["glb"].read_bytes()).hexdigest()})
        made["json"].write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        for ending in (*endings, "json"):
            os.replace(made[ending], store / f"{key}.{ending}")


def _whitened(data: bytes) -> bytes:
    """The colour picture of a brown animal as that of a white one: fur gets light, nose and eyes stay dark."""
    from PIL import Image

    grey = Image.open(io.BytesIO(data)).convert("L")
    bright = [min(235, round(235 * (value / 85) ** 1.3)) if value < 85 else min(248, 235 + (value - 85) // 6) for value in range(256)]
    out = io.BytesIO()
    Image.merge("RGB", [grey.point([round(value * part) for value in bright]) for part in (1.0, 0.985, 0.94)]).save(out, "PNG")
    return out.getvalue()


def _readable(data: bytes) -> bytes:
    """Blender opens only binary FBX files; some movements were saved as text."""
    return fbx_text.to_binary(data) if fbx_text.is_text(data) else data


def _key(job: dict, data: bytes, files: dict[str, bytes]) -> str:
    parts = [TEMPLATE.read_bytes(), json.dumps(job, sort_keys=True).encode(), data,
             *(name.encode() + content for name, content in sorted(files.items()))]
    return hashlib.sha256(b"".join(hashlib.sha256(part).digest() for part in parts)).hexdigest()[:32]
