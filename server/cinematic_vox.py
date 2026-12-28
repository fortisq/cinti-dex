"""Cinematic Lab P6: import a vox-director explainer.

Vox Director is an MIT agent skill that produces a paper-collage explainer
``final.mp4`` plus ``beats.json``. This adapter does not vendor or re-run the
skill; it validates the local output, copies it into a DEX project cinematic,
and records source/attribution/cost evidence.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cinematic
import obs_control

SCHEMA = "cinti-dex.cinematic-vox/1"
DEFAULT_SOURCE = "https://github.com/Alisa0808/vox-director"
DEFAULT_ATTRIBUTION = (
    "Vox Director by Alisa0808, MIT licence, "
    "https://github.com/Alisa0808/vox-director"
)


class VoxImportError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow

def _local_file(value: str, label: str) -> Path:
    text = str(value or "").strip()
    if not text:
        raise VoxImportError(f"{label} path is required")
    if text.startswith("\\\\"):
        raise VoxImportError(
            f"{label} path is a UNC/NAS path; Cinematic Lab is local-only")
    path = Path(text)
    if not path.is_file():
        raise VoxImportError(f"{label} not found: {path}")
    return path.resolve()


def _slug(value: str, limit: int = 48) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return (cleaned or "vox")[:limit]


def _beats(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise VoxImportError(f"beats.json is invalid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise VoxImportError("beats.json must be an object")
    beats = payload.get("beats")
    if not isinstance(beats, list) or not beats:
        raise VoxImportError("beats.json needs a non-empty beats list")
    return payload


def _spec_beats(payload: dict) -> list[dict]:
    result = []
    for index, beat in enumerate(payload.get("beats") or [], 1):
        if not isinstance(beat, dict):
            continue
        shots = beat.get("shots") or []
        duration = 0.0
        for shot in shots if isinstance(shots, list) else []:
            if isinstance(shot, dict):
                try:
                    duration += float(shot.get("dur") or 0)
                except (TypeError, ValueError):
                    pass
        result.append({
            "id": str(beat.get("id") or index),
            "narration": str(beat.get("narration") or ""),
            "shots": [{
                "id": f"vox-{index}",
                "kind": "video",
                "duration": round(duration, 3) or 5.0,
                "source": "vox-director",
            }],
        })
    return result


def _unique_dir(root: Path, base: str) -> Path:
    candidate = base
    index = 2
    while (root / candidate).exists():
        candidate = f"{base}-{index}"
        index += 1
    return root / candidate


def _poster(video: Path, destination: Path) -> dict | None:
    ffmpeg = cinematic.find_ffmpeg()
    if not ffmpeg:
        return None
    result = subprocess.run(
        [str(ffmpeg), "-y", "-ss", "0.5", "-i", str(video),
         "-frames:v", "1", str(destination)],
        capture_output=True, timeout=120,
    )
    if result.returncode != 0 or not destination.is_file():
        return None
    return {
        "path": str(destination),
        "bytes": destination.stat().st_size,
        "sha256": cinematic._hash_file(destination),
    }


def import_vox(project: dict, *, source_video: str, source_beats: str,
               source_poster: str | None = None, title: str | None = None,
               topic: str | None = None, source_url: str = DEFAULT_SOURCE,
               source_commit: str | None = None,
               attribution: str = DEFAULT_ATTRIBUTION,
               cost_usd: float = 0.0,
               cinematic_id: str | None = None) -> dict:
    project_dir = Path(project["directory"]).resolve()
    video = _local_file(source_video, "source video")
    beats_path = _local_file(source_beats, "beats")
    if video.suffix.lower() not in (".mp4", ".mov", ".webm", ".mkv"):
        raise VoxImportError("source video must be a video file")
    beats_payload = _beats(beats_path)
    info = obs_control.inspect_video(video)
    if not info.get("video_tracks"):
        raise VoxImportError("source video has no video track")
    title = (title or beats_payload.get("project") or
             beats_payload.get("topic") or "Vox explainer")
    topic = topic or str(beats_payload.get("topic") or title)
    fmt = beats_payload.get("format") or {}
    aspect = str(beats_payload.get("aspect") or fmt.get("aspect") or "9:16")
    resolution = [1080, 1920] if aspect == "9:16" else [1920, 1080]
    duration = float(info.get("duration_seconds") or 0)
    fps = 24
    base_id = cinematic_id or ("CIN-vox-" + _slug(title))
    root = (project_dir / "cinematics").resolve()
    root.mkdir(parents=True, exist_ok=True)
    target = _unique_dir(root, base_id)
    target.mkdir(parents=True, exist_ok=False)
    final = target / "final.mp4"
    beats_out = target / "beats.json"
    shutil.copy2(video, final)
    shutil.copy2(beats_path, beats_out)
    poster = None
    if source_poster:
        poster_source = _local_file(source_poster, "poster")
        poster_path = target / "poster.png"
        shutil.copy2(poster_source, poster_path)
        poster = {
            "path": str(poster_path),
            "bytes": poster_path.stat().st_size,
            "sha256": cinematic._hash_file(poster_path),
        }
    else:
        poster = _poster(final, target / "poster.png")
    spec = {
        "schema": cinematic.SPEC_SCHEMA,
        "id": target.name,
        "project_id": project["id"],
        "type": "vox_explainer",
        "title": title,
        "brief": "Imported vox-director paper-collage explainer.",
        "format": {
            "aspect": aspect,
            "resolution": resolution,
            "fps": fps,
            "duration_target": round(duration, 3),
        },
        "style": {
            "look": "paper-collage",
            "theme": beats_payload.get("theme") or "",
            "arc": beats_payload.get("arc") or "",
        },
        "scene": {"source": "vox-director", "video": "final.mp4",
                  "beats": "beats.json"},
        "beats": _spec_beats(beats_payload),
        "audio": {"voice": {"enabled": True}, "music": {"enabled": True},
                  "sfx": []},
        "captions": {"enabled": True, "style": "vox"},
        "overlays": [],
        "render": {"engine": "vox-director", "renderer": "imported"},
        "approvals": [],
        "source": {
            "channel": "vox-director",
            "url": source_url,
            "commit": source_commit,
            "licence": "MIT",
            "attribution": attribution,
            "topic": topic,
            "source_video": str(video),
            "source_beats": str(beats_path),
        },
    }
    spec_path = target / "cinematic.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    evidence = {
        "schema": SCHEMA,
        "ok": bool(info.get("video_tracks")),
        "spec_id": spec["id"],
        "title": title,
        "generated_at": _utcnow(),
        "spec": {"path": str(spec_path),
                 "sha256": cinematic._hash_file(spec_path)},
        "source": {
            "channel": "vox-director",
            "url": source_url,
            "commit": source_commit,
            "licence": "MIT",
            "attribution": attribution,
            "topic": topic,
            "video": {"path": str(video), "bytes": video.stat().st_size,
                      "sha256": cinematic._hash_file(video)},
            "beats": {"path": str(beats_path),
                      "bytes": beats_path.stat().st_size,
                      "sha256": cinematic._hash_file(beats_path)},
        },
        "beats": {
            "count": len(spec["beats"]),
            "titles": [beat.get("title_en") or beat.get("title") or ""
                       for beat in beats_payload.get("beats") or []
                       if isinstance(beat, dict)],
        },
        "video": {**info, "path": str(final), "bytes": final.stat().st_size,
                  "sha256": cinematic._hash_file(final)},
        "poster": poster,
        "render": {"engine": "vox-director", "renderer": "imported",
                   "model": beats_payload.get("video_model")},
        "cost_usd": round(float(cost_usd or 0.0), 6),
        "note": ("Imported vox-director output. DEX did not generate or "
                 "re-render this video; attribution and source hashes are "
                 "recorded."),
    }
    (target / "evidence.json").write_text(
        json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    return {"spec": spec, "evidence": evidence, "directory": target}