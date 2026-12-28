"""Cinti DEX - Cinematic Lab P1.

Builds a deterministic render plan from a ``cinti-dex.cinematic/1`` spec,
writes a self-contained inline-SVG animatic, copies the generic bpy renderer,
runs Blender headless, encodes the frames with ffmpeg, and records evidence.

The first production slice is a 12-second outpost flyover. Studio UI and API
integration are P2; this module is the reusable engine they will call.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import config
from blender_normalizer import BlenderNormalizer

TEMPLATES_DIR = Path(__file__).resolve().parent / "cinematic_templates"
SPEC_SCHEMA = "cinti-dex.cinematic/1"
PLAN_SCHEMA = "cinti-dex.cinematic-render/1"
EVIDENCE_SCHEMA = "cinti-dex.cinematic-verify/1"
ROLE_COLORS = {
    "player": "#38bdf8",
    "enemy": "#f87171",
    "banner": "#fbbf24",
    "crate": "#a3e635",
    "tree": "#22c55e",
    "rock": "#94a3b8",
}


class CinematicError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow
import dex_util

def _hash_bytes(data: bytes) -> str:
    return dex_util.hash_bytes(data)


def _hash_file(path: Path) -> str:
    return dex_util.hash_file(path)


def load_spec(path: str | Path) -> dict:
    path = Path(path)
    if not path.is_file():
        raise CinematicError(f"cinematic spec not found: {path}")
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CinematicError(f"cinematic spec is not valid JSON: {exc}") from exc
    if not isinstance(spec, dict):
        raise CinematicError("cinematic spec must be a JSON object")
    if spec.get("schema") != SPEC_SCHEMA:
        raise CinematicError(f"cinematic spec schema must be {SPEC_SCHEMA}")
    if not spec.get("id"):
        raise CinematicError("cinematic spec needs an id")
    return spec


def _res_path(project_dir: Path, resource: str) -> Path:
    value = str(resource or "").strip()
    if not value:
        raise CinematicError("empty resource path")
    if value.startswith("res://"):
        return (project_dir / "Godot" / value[6:]).resolve()
    candidate = Path(value)
    if candidate.is_absolute():
        return candidate.resolve()
    return (project_dir / candidate).resolve()


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise CinematicError(f"required file not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CinematicError(f"invalid JSON in {path}: {exc}") from exc


def build_render_plan(spec: dict, project_dir: str | Path) -> dict:
    project_dir = Path(project_dir).resolve()
    fmt = spec.get("format") or {}
    fps = int(fmt.get("fps") or 30)
    resolution = fmt.get("resolution") or [1920, 1080]
    if len(resolution) != 2:
        raise CinematicError("format.resolution must be [width, height]")
    width, height = int(resolution[0]), int(resolution[1])
    if fps <= 0 or width <= 0 or height <= 0:
        raise CinematicError("format fps/resolution must be positive")

    scene = spec.get("scene") or {}
    manifest_path = project_dir / str(scene.get("manifest") or "")
    composition_path = project_dir / str(scene.get("composition") or "")
    manifest = _load_json(manifest_path)
    composition = _load_json(composition_path)

    models: dict[str, str] = {}
    for role, resource in (manifest.get("roles") or {}).items():
        if not isinstance(resource, str) or not resource:
            continue
        try:
            path = _res_path(project_dir, resource)
        except CinematicError:
            continue
        if path.suffix.lower() in (".fbx", ".glb", ".gltf"):
            models[str(role)] = str(path)

    textures: list[dict] = []
    for entry in manifest.get("texture_map") or []:
        if not isinstance(entry, dict):
            continue
        try:
            path = _res_path(project_dir, str(entry.get("resource") or ""))
        except CinematicError:
            continue
        textures.append({"key": str(entry.get("key") or "").lower(),
                         "path": str(path)})

    atlas = None
    ground = None
    catalogue = {str(key): value for key, value in (manifest.get("roles") or {}).items()}
    if catalogue.get("atlas"):
        atlas = str(_res_path(project_dir, catalogue["atlas"]))
    if catalogue.get("ground"):
        ground = str(_res_path(project_dir, catalogue["ground"]))

    anchors: list[dict] = []
    missing: list[str] = []
    for index, anchor in enumerate(composition.get("anchors") or []):
        if not isinstance(anchor, dict):
            continue
        role = str(anchor.get("role") or "")
        model = models.get(role)
        if not model:
            missing.append(f"anchor {index} role {role!r} has no model")
            continue
        position = anchor.get("position") or [0, 0, 0]
        rotation = anchor.get("rotation") or [0, 0, 0]
        idle_role = {"player": "player_idle", "enemy": "enemy_idle"}.get(role)
        anchors.append({
            "id": str(anchor.get("id") or f"{role}-{index + 1:02d}"),
            "role": role,
            "model": model,
            "idle": models.get(idle_role) if idle_role else None,
            "position": [float(value) for value in position],
            "rotation": [float(value) for value in rotation],
            "scale": float(anchor.get("scale") or 1.0),
        })

    for override in scene.get("anchor_overrides") or []:
        if not isinstance(override, dict):
            continue
        for anchor in anchors:
            if ((override.get("id") and anchor["id"] == override["id"])
                    or (override.get("role") and anchor["role"] == override["role"])):
                if override.get("rotation"):
                    anchor["rotation"] = [float(value) for value in override["rotation"]]
                if override.get("position"):
                    anchor["position"] = [float(value) for value in override["position"]]
                if override.get("scale") is not None:
                    anchor["scale"] = float(override["scale"])

    shots: list[dict] = []
    frame_cursor = 1
    for beat in spec.get("beats") or []:
        if not isinstance(beat, dict):
            continue
        for shot in beat.get("shots") or []:
            if not isinstance(shot, dict) or shot.get("kind") != "blender":
                continue
            duration = float(shot.get("duration") or beat.get("duration") or 0)
            if duration <= 0:
                raise CinematicError(f"shot {shot.get('id')!r} has no duration")
            frame_count = max(1, int(round(duration * fps)))
            start = frame_cursor
            end = frame_cursor + frame_count - 1
            camera = shot.get("camera") or {}
            keyframes = camera.get("keyframes") or []
            if not keyframes:
                raise CinematicError(f"shot {shot.get('id')!r} has no camera keyframes")
            shots.append({
                "id": str(shot.get("id") or f"S{len(shots) + 1}"),
                "beat": str(beat.get("id") or ""),
                "name": str(shot.get("name") or shot.get("id") or ""),
                "start_frame": start,
                "end_frame": end,
                "duration": round(duration, 3),
                "camera": {
                    "preset": str(camera.get("preset") or "custom"),
                    "keyframes": keyframes,
                },
            })
            frame_cursor = end + 1

    if not shots:
        raise CinematicError("cinematic spec has no 'blender' shots to render")
    if not anchors:
        raise CinematicError("composition has no renderable anchors")

    render_settings = dict(spec.get("render") or {})
    render_settings.setdefault("renderer", "EEVEE")
    render_settings.setdefault("fallback_renderer", "CYCLES")
    render_settings.setdefault("samples", 64)
    render_settings.setdefault("view_transform", "AgX")
    render_settings.setdefault("resolution_percentage", 100)
    encode = render_settings.get("encode") or {}
    encode.setdefault("codec", "h264")
    encode.setdefault("crf", 18)
    encode.setdefault("pix_fmt", "yuv420p")
    encode.setdefault("fps", fps)
    render_settings["encode"] = encode

    plan = {
        "schema": PLAN_SCHEMA,
        "spec_id": str(spec["id"]),
        "title": str(spec.get("title") or spec["id"]),
        "project_dir": str(project_dir),
        "coordinate_system": "godot-y-up",
        "fps": fps,
        "width": width,
        "height": height,
        "frame_start": 1,
        "frame_end": frame_cursor - 1,
        "total_frames": frame_cursor - 1,
        "shots": shots,
        "scene": {
            "anchors": anchors,
            "textures": textures,
            "atlas": atlas,
            "ground": ground,
            "ground_size": 80.0,
            "lights": list(scene.get("lights") or []),
            "environment": dict(scene.get("environment") or {}),
        },
        "render": render_settings,
        "missing": missing,
        "generated_at": _utcnow(),
    }
    return plan


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _svg_map(plan: dict) -> str:
    points: list[tuple[float, float]] = []
    for anchor in plan["scene"]["anchors"]:
        x, _y, z = anchor["position"]
        points.append((float(x), float(z)))
    for shot in plan["shots"]:
        for keyframe in shot["camera"]["keyframes"]:
            for field in ("position", "target"):
                point = keyframe.get(field) or [0, 0, 0]
                points.append((float(point[0]), float(point[2])))
    if not points:
        points = [(-10, -10), (10, 10)]
    xs = [point[0] for point in points]
    zs = [point[1] for point in points]
    min_x, max_x = min(xs), max(xs)
    min_z, max_z = min(zs), max(zs)
    pad_x = max(2.0, (max_x - min_x) * 0.18)
    pad_z = max(2.0, (max_z - min_z) * 0.18)
    min_x -= pad_x
    max_x += pad_x
    min_z -= pad_z
    max_z += pad_z
    if math.isclose(min_x, max_x):
        max_x = min_x + 1
    if math.isclose(min_z, max_z):
        max_z = min_z + 1

    def px(value: float) -> float:
        return 70.0 + (value - min_x) / (max_x - min_x) * (1600.0 - 140.0)

    def py(value: float) -> float:
        return 830.0 - (value - min_z) / (max_z - min_z) * (830.0 - 70.0)

    parts = ['<svg viewBox="0 0 1600 900" role="img" aria-label="Top-down camera path">']
    parts.append('<rect width="1600" height="900" fill="#0b1117"/>')
    for step in range(1, 8):
        x = 70 + step * (1600 - 140) / 8
        y = 70 + step * (830 - 70) / 8
        parts.append(f'<line x1="{x:.1f}" y1="70" x2="{x:.1f}" y2="830" stroke="#16222e"/>')
        parts.append(f'<line x1="70" y1="{y:.1f}" x2="1530" y2="{y:.1f}" stroke="#16222e"/>')
    parts.append('<text x="70" y="44" fill="#7dd3fc" font-size="22">COURTYARD / TOP-DOWN CAMERA PATH</text>')
    parts.append('<text x="70" y="68" fill="#64748b" font-size="14">Godot X/Z plane, camera targets included</text>')
    for anchor in plan["scene"]["anchors"]:
        x, _y, z = anchor["position"]
        color = ROLE_COLORS.get(anchor["role"], "#cbd5e1")
        parts.append(
            f'<circle cx="{px(x):.1f}" cy="{py(z):.1f}" r="7" fill="{color}" fill-opacity="0.85" '
            f'stroke="#020617" stroke-width="2"/>')
    for index, shot in enumerate(plan["shots"]):
        keyframes = shot["camera"]["keyframes"]
        points_attr = " ".join(f"{px(float(k['position'][0])):.1f},{py(float(k['position'][2])):.1f}"
                               for k in keyframes)
        color = ["#fbbf24", "#38bdf8", "#f472b6", "#a3e635"][index % 4]
        parts.append(f'<polyline points="{points_attr}" fill="none" stroke="{color}" '
                     f'stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')
        for keyframe in keyframes:
            x = float(keyframe["position"][0])
            z = float(keyframe["position"][2])
            parts.append(f'<circle cx="{px(x):.1f}" cy="{py(z):.1f}" r="5" fill="{color}"/>')
            target = keyframe.get("target") or [0, 0, 0]
            tx, tz = float(target[0]), float(target[2])
            parts.append(f'<line x1="{px(x):.1f}" y1="{py(z):.1f}" x2="{px(tx):.1f}" '
                         f'y2="{py(tz):.1f}" stroke="{color}" stroke-width="1.5" '
                         f'stroke-dasharray="5 5" opacity="0.7"/>')
        first = keyframes[0]["position"]
        parts.append(f'<text x="{px(float(first[0])) + 12:.1f}" y="{py(float(first[2])) - 12:.1f}" '
                     f'fill="{color}" font-size="20" font-weight="700">{_esc(shot["id"])}</text>')
    legend_y = 860
    for index, (role, color) in enumerate(ROLE_COLORS.items()):
        x = 70 + index * 150
        parts.append(f'<circle cx="{x}" cy="{legend_y}" r="6" fill="{color}"/>')
        parts.append(f'<text x="{x + 12}" y="{legend_y + 5}" fill="#94a3b8" font-size="14">{role}</text>')
    parts.append("</svg>")
    return "".join(parts)


def _timeline_html(plan: dict) -> str:
    total = max(1, plan["frame_end"] - plan["frame_start"] + 1)
    bars = []
    for index, shot in enumerate(plan["shots"]):
        left = (shot["start_frame"] - plan["frame_start"]) / total * 100
        width = (shot["end_frame"] - shot["start_frame"] + 1) / total * 100
        color = ["#fbbf24", "#38bdf8", "#f472b6", "#a3e635"][index % 4]
        bars.append(
            f'<div class="bar" style="left:{left:.3f}%;width:{width:.3f}%;'
            f'background:{color}"><span>{_esc(shot["id"])}</span></div>')
    labels = "".join(
        f'<span style="left:{(shot["start_frame"] - plan["frame_start"]) / total * 100:.3f}%">'
        f'{shot["duration"]:.1f}s</span>'
        for shot in plan["shots"])
    return (
        '<div class="timeline" id="timeline">'
        f'{"".join(bars)}'
        '<div class="playhead" id="playhead"></div>'
        f'<div class="ticks">{labels}</div></div>'
    )


def _shot_rows(plan: dict) -> str:
    rows = []
    for shot in plan["shots"]:
        camera = shot["camera"]
        rows.append(
            "<tr>"
            f"<td><strong>{_esc(shot['id'])}</strong></td>"
            f"<td>{_esc(shot['name'])}</td>"
            f"<td>{shot['duration']:.1f} s</td>"
            f"<td>{shot['start_frame']}-{shot['end_frame']}</td>"
            f"<td>{_esc(camera.get('preset') or 'custom')}</td>"
            f"<td>{len(camera.get('keyframes') or [])}</td>"
            "</tr>")
    return "".join(rows)


ANIMATIC_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ - Cinematic Animatic</title>
<style>
:root{color-scheme:dark;--bg:#070b10;--panel:#0e1620;--line:#203040;--text:#e2e8f0;--muted:#94a3b8;--accent:#38bdf8;--gold:#fbbf24}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at 20% 0%,#12202e 0,#070b10 55%);color:var(--text);font:15px/1.5 Segoe UI,system-ui,sans-serif}
main{max-width:1180px;margin:0 auto;padding:32px 24px 56px}
header{display:flex;justify-content:space-between;gap:24px;align-items:flex-end;margin-bottom:22px}
h1{margin:0;font-size:30px;letter-spacing:.01em}h2{font-size:16px;letter-spacing:.12em;text-transform:uppercase;color:var(--accent);margin:28px 0 12px}
.meta{color:var(--muted);font-size:14px;text-align:right}.meta strong{color:var(--text)}
.panel{background:linear-gradient(180deg,#0e1620,#0a1119);border:1px solid var(--line);border-radius:12px;padding:16px;box-shadow:0 18px 44px rgba(0,0,0,.25)}
.map svg{width:100%;height:auto;display:block;border-radius:8px}
.timeline{position:relative;height:64px;margin:18px 0 8px;border:1px solid var(--line);border-radius:8px;background:#081018;overflow:hidden}
.bar{position:absolute;top:8px;height:34px;border-radius:5px;opacity:.82;display:flex;align-items:center;justify-content:center;color:#020617;font-weight:700;font-size:13px;border-right:2px solid #020617}
.bar span{pointer-events:none}.playhead{position:absolute;top:0;bottom:0;width:2px;background:#fff;left:0;box-shadow:0 0 10px #fff}
.ticks{position:relative;height:20px;color:var(--muted);font-size:12px}.ticks span{position:absolute;top:0;transform:translateX(-50%)}
.controls{display:flex;gap:10px;align-items:center;margin-top:12px}.controls button{background:#173247;color:#e0f2fe;border:1px solid #2b5572;border-radius:7px;padding:7px 14px;font:inherit;cursor:pointer}
.controls button:hover{background:#1d4560}.controls .time{color:var(--muted);font-variant-numeric:tabular-nums}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:9px 10px;border-bottom:1px solid #152230}th{color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.08em;font-size:11px}
tr:last-child td{border-bottom:0}.badge{display:inline-block;padding:2px 8px;border-radius:99px;background:#123047;color:#7dd3fc;font-size:11px;letter-spacing:.08em;text-transform:uppercase}
details{margin-top:18px;color:var(--muted)}pre{max-height:420px;overflow:auto;background:#060b11;border:1px solid #152230;border-radius:8px;padding:14px;color:#bae6fd;font-size:12px}
.grid{display:grid;grid-template-columns:1.5fr 1fr;gap:18px}@media(max-width:800px){header{display:block}.meta{text-align:left;margin-top:8px}.grid{grid-template-columns:1fr}}
.note{color:var(--muted);font-size:13px;margin:8px 0 0}.note b{color:var(--text)}
</style>
</head>
<body><main>
<header>
  <div><span class="badge">animatic</span><h1>__TITLE__</h1><p class="note">__BRIEF__</p></div>
  <div class="meta"><strong>__TYPE__</strong><br>__RESOLUTION__ · __FPS__ fps<br>__DURATION__ s · __FRAMES__ frames<br>renderer __RENDERER__</div>
</header>
<section class="grid">
  <div class="panel map">__MAP__</div>
  <div class="panel"><h2 style="margin-top:0">Shot list</h2>
    <table><thead><tr><th>Shot</th><th>Name</th><th>Duration</th><th>Frames</th><th>Move</th><th>Keys</th></tr></thead>
    <tbody>__SHOT_ROWS__</tbody></table>
    <p class="note"><b>__ANCHORS__ anchors</b> · __TEXTURES__ textures · ground __GROUND__</p>
  </div>
</section>
<h2>Timeline</h2>
<div class="panel">__TIMELINE__
  <div class="controls"><button id="play">Play</button><button id="reset">Reset</button><span class="time" id="time">0.0 / __DURATION__ s</span></div>
</div>
<details><summary>cinematic spec JSON</summary><pre id="spec-json">__SPEC_JSON__</pre></details>
<p class="note">This animatic is generated from the same spec as the bpy renderer. It is a previs, not the final render.</p>
</main>
<script>
const total=__DURATION__;let playing=false,started=0,offset=0,raf=0;
const playhead=document.getElementById('playhead'),time=document.getElementById('time'),timeline=document.getElementById('timeline');
function setTime(t){offset=Math.max(0,Math.min(total,t));playhead.style.left=(offset/total*100)+'%';time.textContent=offset.toFixed(1)+' / '+total.toFixed(1)+' s';}
function tick(now){if(!playing)return;if(!started)started=now;setTime(offset+(now-started)/1000);if(offset>=total){playing=false;started=0;document.getElementById('play').textContent='Play';return;}raf=requestAnimationFrame(tick);}
document.getElementById('play').onclick=()=>{if(playing){playing=false;cancelAnimationFrame(raf);document.getElementById('play').textContent='Play';}else{if(offset>=total)offset=0;playing=true;started=0;document.getElementById('play').textContent='Pause';raf=requestAnimationFrame(tick);}};
document.getElementById('reset').onclick=()=>{playing=false;cancelAnimationFrame(raf);started=0;setTime(0);document.getElementById('play').textContent='Play';};
setTime(0);
</script>
</body></html>
"""


def write_animatic(spec: dict, plan: dict, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    duration = (plan["frame_end"] - plan["frame_start"] + 1) / max(1, plan["fps"])
    spec_json = json.dumps(spec, indent=2, ensure_ascii=False).replace("</", "<\\/")
    html_text = (ANIMATIC_TEMPLATE
                 .replace("__TITLE__", _esc(spec.get("title") or spec["id"]))
                 .replace("__BRIEF__", _esc(spec.get("brief") or ""))
                 .replace("__TYPE__", _esc(spec.get("type") or "cinematic"))
                 .replace("__RESOLUTION__", f'{plan["width"]}x{plan["height"]}')
                 .replace("__FPS__", str(plan["fps"]))
                 .replace("__DURATION__", f"{duration:.2f}")
                 .replace("__FRAMES__", str(plan["total_frames"]))
                 .replace("__RENDERER__", _esc(plan["render"].get("renderer") or "EEVEE"))
                 .replace("__MAP__", _svg_map(plan))
                 .replace("__SHOT_ROWS__", _shot_rows(plan))
                 .replace("__TIMELINE__", _timeline_html(plan))
                 .replace("__ANCHORS__", str(len(plan["scene"]["anchors"])))
                 .replace("__TEXTURES__", str(len(plan["scene"]["textures"])))
                 .replace("__GROUND__", "present" if plan["scene"].get("ground") else "missing")
                 .replace("__SPEC_JSON__", html.escape(spec_json)))
    path.write_text(html_text, encoding="utf-8")
    return path


def default_out_dir(spec: dict, project_dir: str | Path | None = None) -> Path:
    project = Path(project_dir) if project_dir else config.PROJECTS_ROOT / str(spec.get("project_id"))
    return project / "cinematics" / str(spec["id"])


def build(spec_path: str | Path, project_dir: str | Path | None = None,
          out_dir: str | Path | None = None) -> dict:
    spec_path = Path(spec_path)
    spec = load_spec(spec_path)
    project = Path(project_dir) if project_dir else config.PROJECTS_ROOT / str(spec.get("project_id"))
    if not project.is_dir():
        raise CinematicError(f"project directory not found: {project}")
    out = Path(out_dir) if out_dir else default_out_dir(spec, project)
    out.mkdir(parents=True, exist_ok=True)
    (out / "cinematic.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    plan = build_render_plan(spec, project)
    (out / "render-plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    animatic = write_animatic(spec, plan, out / "animatic.html")
    script = out / "render_scene.py"
    template = TEMPLATES_DIR / "render_scene.py"
    if not template.is_file():
        raise CinematicError(f"render script template not found: {template}")
    shutil.copy2(template, script)
    (out / "README.md").write_text(
        "# {title}\n\n"
        "Built by Cinti DEX Cinematic Lab P1.\n\n"
        "```powershell\n"
        "python -m cinematic render --out \"{out}\"\n"
        "```\n\n"
        "- `cinematic.json` - source spec\n"
        "- `render-plan.json` - resolved assets, anchors, lights, camera\n"
        "- `animatic.html` - self-contained inline-SVG previs\n"
        "- `render_scene.py` - generic bpy renderer\n".format(
            title=spec.get("title") or spec["id"], out=out),
        encoding="utf-8")
    return {
        "ok": True,
        "spec": str(out / "cinematic.json"),
        "plan": str(out / "render-plan.json"),
        "animatic": str(animatic),
        "script": str(script),
        "out_dir": str(out),
        "total_frames": plan["total_frames"],
        "shots": [shot["id"] for shot in plan["shots"]],
    }


def find_blender() -> tuple[Path | None, str | None]:
    return BlenderNormalizer().detect_blender()


def find_ffmpeg() -> Path | None:
    for name in ("DEX_FFMPEG", "FFMPEG"):
        value = os.environ.get(name)
        if value and Path(value).is_file():
            return Path(value)
    found = shutil.which("ffmpeg")
    if found:
        return Path(found)
    candidates = [
        Path(r"G:\Tools\ffmpeg\bin\ffmpeg.exe"),
        Path(r"C:\ffmpeg\bin\ffmpeg.exe"),
        Path(r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"),
    ]
    return next((path for path in candidates if path.is_file()), None)


def _run(command: list[str], log_path: Path, timeout: int) -> tuple[int, str]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        output = (result.stdout or "") + (result.stderr or "")
        code = result.returncode
    except subprocess.TimeoutExpired:
        output = "TIMEOUT"
        code = 124
    log_path.write_text(output, encoding="utf-8", errors="replace")
    log_path.with_suffix(log_path.suffix + ".json").write_text(json.dumps({
        "command": command,
        "exit_code": code,
        "duration_seconds": round(time.time() - started, 2),
        "finished_at": _utcnow(),
    }, indent=2) + "\n", encoding="utf-8")
    return code, output


def _frame_files(frames_dir: Path) -> list[Path]:
    return sorted(frames_dir.glob("*.png"))


def _sample_stats(frames: list[Path], limit: int = 6) -> dict:
    from PIL import Image, ImageStat
    if not frames:
        return {"samples": 0, "min_mean": None, "max_mean": None, "min_stddev": None}
    picks = [frames[round(i * (len(frames) - 1) / max(1, limit - 1))]
             for i in range(min(limit, len(frames)))]
    means = []
    stddevs = []
    for path in picks:
        with Image.open(path) as image:
            stat = ImageStat.Stat(image.convert("RGB"))
            means.append(sum(stat.mean) / 3.0)
            stddevs.append(sum(stat.stddev) / 3.0)
    return {
        "samples": len(picks),
        "min_mean": round(min(means), 2),
        "max_mean": round(max(means), 2),
        "min_stddev": round(min(stddevs), 2),
        "non_black": min(means) >= 8.0 and min(stddevs) >= 2.0,
    }


def _contact_sheet(frames: list[Path], path: Path) -> Path | None:
    from PIL import Image, ImageDraw
    if not frames:
        return None
    picks = [frames[round(i * (len(frames) - 1) / 5)] for i in range(6)]
    thumbs = []
    for frame in picks:
        with Image.open(frame) as image:
            thumb = image.convert("RGB")
            thumb.thumbnail((640, 360))
            thumbs.append(thumb.copy())
    width, height = 640, 360
    sheet = Image.new("RGB", (width * 3, height * 2), (7, 11, 16))
    draw = ImageDraw.Draw(sheet)
    for index, thumb in enumerate(thumbs):
        x = (index % 3) * width
        y = (index // 3) * height
        sheet.paste(thumb, (x, y))
        draw.text((x + 12, y + 12), f"{picks[index].stem}", fill=(226, 232, 240))
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)
    return path


def _report(progress: Callable[[float, str], None] | None,
            percent: float, stage: str) -> None:
    if progress is None:
        return
    try:
        progress(percent, stage)
    except Exception:  # noqa: BLE001 - progress must never break a render
        pass


def render(out_dir: str | Path, *, renderer: str | None = None,
           samples: int | None = None, timeout: int = 7200,
           progress: Callable[[float, str], None] | None = None) -> dict:
    out = Path(out_dir)
    _report(progress, 3, "loading render plan")
    plan_path = out / "render-plan.json"
    plan = _load_json(plan_path)
    if plan.get("missing"):
        raise CinematicError(
            "render plan has missing assets: " + ", ".join(plan["missing"][:5]))
    script = out / "render_scene.py"
    if not script.is_file():
        raise CinematicError(f"render script not found: {script}")
    blender, version = find_blender()
    if not blender:
        raise CinematicError("Blender executable not found")
    frames_dir = out / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    chosen = (renderer or plan["render"].get("renderer") or "EEVEE").upper()
    if chosen in ("EEVEE_NEXT", "BLENDER_EEVEE_NEXT"):
        chosen = "EEVEE"
    fallback = str(plan["render"].get("fallback_renderer") or "CYCLES").upper()
    sample_count = int(samples or plan["render"].get("samples") or 64)
    report_path = out / "render-report.json"
    attempts = [chosen]
    if chosen != fallback:
        attempts.append(fallback)
    last_output = ""
    report = None
    used = chosen
    for attempt in attempts:
        used = attempt
        command = [
            str(blender), "-b", "--factory-startup", "--python", str(script), "--",
            "--plan", str(plan_path), "--out", str(out), "--renderer", attempt,
            "--samples", str(sample_count), "--report", str(report_path),
        ]
        code, last_output = _run(command, out / f"blender-render-{attempt.lower()}.log", timeout)
        if report_path.is_file():
            try:
                report = json.loads(report_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                report = None
        produced = len(_frame_files(frames_dir))
        if code == 0 and produced > 0:
            break
        if attempt != attempts[-1]:
            # A partially rendered EEVEE attempt is overwritten by the fallback.
            continue
        raise CinematicError(
            f"Blender render failed ({attempt}, exit {code}, {produced} frames): "
            + (last_output[-1500:] if last_output else "no output"))
    frames = _frame_files(frames_dir)
    if not frames:
        raise CinematicError("Blender finished but produced no PNG frames")
    _report(progress, 85, "encoding video")
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise CinematicError("ffmpeg executable not found")
    encode = plan["render"].get("encode") or {}
    final = out / "final.mp4"
    encode_command = [
        str(ffmpeg), "-y", "-framerate", str(encode.get("fps") or plan["fps"]),
        "-i", str(frames_dir / "%04d.png"), "-c:v", "libx264",
        "-crf", str(encode.get("crf") or 18), "-pix_fmt", str(encode.get("pix_fmt") or "yuv420p"),
        str(final),
    ]
    code, output = _run(encode_command, out / "ffmpeg-encode.log", 900)
    if code != 0 or not final.is_file():
        raise CinematicError(f"ffmpeg encode failed (exit {code}): {output[-1200:]}")

    _report(progress, 92, "poster and contact sheet")
    poster = out / "poster.png"
    poster_frame = frames[min(len(frames) - 1, max(0, int(plan["fps"]) - 1))]
    shutil.copy2(poster_frame, poster)
    sheet = _contact_sheet(frames, out / "contact-sheet.png")
    stats = _sample_stats(frames)
    import obs_control
    video = obs_control.inspect_video(final)
    evidence = {
        "schema": EVIDENCE_SCHEMA,
        "spec_id": plan["spec_id"],
        "title": plan["title"],
        "project_dir": plan["project_dir"],
        "generated_at": _utcnow(),
        "spec": {
            "path": str(out / "cinematic.json"),
            "sha256": _hash_file(out / "cinematic.json"),
        },
        "plan": {
            "path": str(plan_path),
            "sha256": _hash_file(plan_path),
        },
        "render": {
            "renderer_requested": chosen,
            "renderer_used": used,
            "fallback": fallback,
            "samples": sample_count,
            "blender_path": str(blender),
            "blender_version": version,
            "report": report,
            "log": str(out / f"blender-render-{used.lower()}.log"),
        },
        "frames": {
            "expected": plan["total_frames"],
            "rendered": len(frames),
            "first": str(frames[0]),
            "last": str(frames[-1]),
        },
        "video": {
            "path": str(final),
            "bytes": final.stat().st_size,
            "sha256": _hash_file(final),
            **video,
        },
        "poster": {"path": str(poster), "bytes": poster.stat().st_size,
                   "sha256": _hash_file(poster)},
        "contact_sheet": ({"path": str(sheet), "bytes": sheet.stat().st_size,
                           "sha256": _hash_file(sheet)} if sheet else None),
        "frame_stats": stats,
        "ok": bool(
            len(frames) == plan["total_frames"]
            and final.stat().st_size > 0
            and stats.get("non_black")
        ),
        "note": "P1 proof render from the Godot outpost import manifest; no audio track.",
    }
    (out / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    _report(progress, 100, "completed")
    return evidence


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cinti DEX Cinematic Lab P1")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("build", "render", "all"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--spec", default=r"docs\examples\cinematic-outpost-flyover.json")
        cmd.add_argument("--project", default=None)
        cmd.add_argument("--out", default=None)
        cmd.add_argument("--renderer", default=None)
        cmd.add_argument("--samples", type=int, default=None)
        cmd.add_argument("--timeout", type=int, default=7200)
    args = parser.parse_args(argv)
    spec = None
    if args.out:
        out = Path(args.out)
    else:
        spec = load_spec(args.spec)
        out = default_out_dir(spec, args.project)
    if args.command in ("build", "all"):
        spec = spec or load_spec(args.spec)
        built = build(args.spec, args.project, out)
        print(json.dumps(built, indent=2))
    if args.command in ("render", "all"):
        evidence = render(out, renderer=args.renderer, samples=args.samples,
                          timeout=args.timeout)
        print(json.dumps({key: evidence.get(key) for key in
                          ("schema", "spec_id", "video", "frames", "ok")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())