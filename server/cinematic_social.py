"""9:16 social assembly for the Cinematic Lab.

Builds a vertical PR short from a cinematic spec: banner, framed gameplay or
stills, bold captions, voice-over, music, end card, SRT, poster and evidence.
The renderer is ffmpeg + Pillow; no Blender is needed for a social cut.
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
import tempfile
import time
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import cinematic
import cinematic_voice
import config

SOCIAL_SCHEMA = "cinti-dex.cinematic-social/1"
FPS = 24
CANVAS = (1080, 1920)
BANNER_HEIGHT = 240
CARD = (1000, 562)
CARD_POS = (40, 380)
CAPTION_Y = 1235
GOLD = (251, 191, 36)
WHITE = (241, 245, 249)
MUTED = (148, 163, 184)
DARK = (7, 11, 16)


class SocialError(RuntimeError):
    pass


def _font(name: str, size: int):
    candidates = {
        "display": [r"C:\Windows\Fonts\georgiab.ttf",
                    r"C:\Windows\Fonts\arialbd.ttf"],
        "sans": [r"C:\Windows\Fonts\segoeuib.ttf",
                 r"C:\Windows\Fonts\arialbd.ttf"],
        "body": [r"C:\Windows\Fonts\segoeui.ttf",
                 r"C:\Windows\Fonts\arial.ttf"],
    }
    for path in candidates.get(name, candidates["sans"]):
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _ffmpeg() -> Path:
    found = cinematic.find_ffmpeg()
    if not found:
        raise SocialError("ffmpeg not found")
    return found


def _ffprobe() -> Path | None:
    found = shutil.which("ffprobe")
    if found:
        return Path(found)
    candidate = Path(r"G:\Tools\ffmpeg\bin\ffprobe.exe")
    return candidate if candidate.is_file() else None


def _run(command: list[str], log_path: Path, timeout: int = 600) -> tuple[int, str]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        output = (result.stdout or "") + (result.stderr or "")
        code = result.returncode
    except subprocess.TimeoutExpired:
        output = "TIMEOUT"
        code = 124
    log_path.write_text(output, encoding="utf-8", errors="replace")
    return code, output


def _duration(path: Path) -> float:
    ffprobe = _ffprobe()
    if not ffprobe:
        return 0.0
    result = subprocess.run(
        [str(ffprobe), "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=60)
    try:
        return round(float(result.stdout.strip()), 3)
    except ValueError:
        return 0.0


def _resolve(value: str, project_dir: Path) -> Path:
    path = Path(str(value))
    if path.is_absolute():
        return path
    for root in (project_dir, config.DEX_DIR):
        candidate = (root / path).resolve()
        if candidate.exists():
            return candidate
    raise SocialError(f"asset not found: {value}")


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = (current + " " + word).strip()
        if draw.textlength(trial, font=font) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def render_banner(spec: dict, project_dir: Path, path: Path) -> Path:
    style = (spec.get("style") or {}).get("banner") or {}
    width, height = CANVAS[0], BANNER_HEIGHT
    image = Image.new("RGB", (width, height), DARK)
    logo = style.get("logo_image")
    if logo:
        try:
            source = Image.open(_resolve(logo, project_dir)).convert("RGB")
            scale = max(width / source.width, height / source.height)
            source = source.resize((max(1, int(source.width * scale)),
                                    max(1, int(source.height * scale))),
                                   Image.LANCZOS)
            left = (source.width - width) // 2
            top = (source.height - height) // 2
            image = source.crop((left, top, left + width, top + height))
        except Exception:
            pass
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for y in range(height):
        alpha = int(210 - (y / height) * 90)
        draw.line([(0, y), (width, y)], fill=(5, 9, 14, alpha))
    image = Image.alpha_composite(image.convert("RGBA"), overlay)
    draw = ImageDraw.Draw(image)
    title = str(style.get("logo_text") or spec.get("title") or "OUTPOST 7").upper()
    subtitle = str(style.get("subtitle") or "COURTYARD SIEGE").upper()
    title_font = _font("display", 76)
    subtitle_font = _font("sans", 24)
    title_box = draw.textbbox((0, 0), title, font=title_font)
    subtitle_box = draw.textbbox((0, 0), subtitle, font=subtitle_font)
    draw.text(((width - (title_box[2] - title_box[0])) / 2, 54), title,
              font=title_font, fill=GOLD, stroke_width=2, stroke_fill=(40, 25, 0))
    draw.text(((width - (subtitle_box[2] - subtitle_box[0])) / 2, 150), subtitle,
              font=subtitle_font, fill=WHITE)
    draw.rectangle([0, height - 4, width, height], fill=GOLD)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(path)
    return path


def render_caption(text: str, path: Path) -> Path:
    image = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    font = _font("sans", 58)
    lines = _wrap(draw, text, font, 900)
    line_height = font.size + 16
    total_height = len(lines) * line_height
    y = CAPTION_Y - total_height // 2
    for line in lines:
        box = draw.textbbox((0, 0), line, font=font)
        x = (CANVAS[0] - (box[2] - box[0])) / 2
        draw.text((x, y), line, font=font, fill=WHITE,
                  stroke_width=5, stroke_fill=(0, 0, 0, 255))
        y += line_height
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return path


def render_end_card(spec: dict, path: Path) -> Path:
    width, height = CANVAS
    image = Image.new("RGB", (width, height), DARK)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        shade = int(8 + (y / height) * 18)
        draw.line([(0, y), (width, y)], fill=(shade, shade + 4, shade + 9))
    title = _font("display", 106)
    subtitle = _font("sans", 42)
    cta = _font("sans", 58)
    title_text = str((spec.get("style") or {}).get("banner", {}).get("logo_text")
                     or spec.get("title") or "OUTPOST 7").upper()
    box = draw.textbbox((0, 0), title_text, font=title)
    draw.text(((width - (box[2] - box[0])) / 2, 630), title_text,
              font=title, fill=GOLD, stroke_width=3, stroke_fill=(40, 25, 0))
    cta_text = "WISHLIST NOW"
    box = draw.textbbox((0, 0), cta_text, font=cta)
    draw.text(((width - (box[2] - box[0])) / 2, 820), cta_text, font=cta, fill=WHITE)
    sub_text = "OUTPOST 7"
    box = draw.textbbox((0, 0), sub_text, font=subtitle)
    draw.text(((width - (box[2] - box[0])) / 2, 920), sub_text, font=subtitle, fill=MUTED)
    draw.rectangle([190, 1040, width - 190, 1044], fill=GOLD)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return path


def render_footer(path: Path) -> Path:
    image = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rectangle([190, 1594, CANVAS[0] - 190, 1598], fill=(*GOLD, 150))
    font = _font("sans", 22)
    text = "OUTPOST 7  ·  A COURTYARD SIEGE"
    box = draw.textbbox((0, 0), text, font=font)
    draw.text(((CANVAS[0] - (box[2] - box[0])) / 2, 1620), text,
              font=font, fill=(*MUTED, 210))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return path


def _segment(spec: dict, beat: dict, shot: dict, duration: float,
             banner: Path, caption: Path, footer: Path, end_card: Path,
             out_path: Path, log_path: Path) -> Path:
    ffmpeg = _ffmpeg()
    kind = str(shot.get("kind") or "gameplay")
    if kind == "card":
        source = end_card
        command = [
            str(ffmpeg), "-y", "-loop", "1", "-i", str(source),
            "-t", f"{duration:.3f}", "-r", str(FPS),
            "-vf", "format=yuv420p", "-an",
            "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(out_path),
        ]
    else:
        clip = shot.get("clip") or shot.get("image")
        if not clip:
            raise SocialError(f"shot {shot.get('id')} has no clip/image")
        source = _resolve(str(clip), Path(spec["_project_dir"]))
        trim = shot.get("trim") or [0, duration]
        start = float(trim[0]) if trim else 0.0
        if kind == "still":
            command = [
                str(ffmpeg), "-y", "-loop", "1", "-i", str(source),
                "-i", str(banner), "-i", str(caption), "-i", str(footer),
                "-filter_complex",
                "[0:v]split=2[bgsrc][fgsrc];"
                "[bgsrc]scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,boxblur=30:2,eq=brightness=-0.24[bg];"
                f"[fgsrc]scale={CARD[0]}:{CARD[1]}:force_original_aspect_ratio=decrease,"
                f"pad={CARD[0]}:{CARD[1]}:(ow-iw)/2:(oh-ih)/2:color=0x0b0f12[fg];"
                f"[bg][fg]overlay={CARD_POS[0]}:{CARD_POS[1]}[base];"
                f"[base]drawbox=x={CARD_POS[0]}:y={CARD_POS[1]}:w={CARD[0]}:h={CARD[1]}:"
                "color=0xFBBF24@0.75:t=3[boxed];"
                "[boxed][1:v]overlay=0:0[bannered];"
                "[bannered][2:v]overlay=0:0[captioned];"
                "[captioned][3:v]overlay=0:0,format=yuv420p[v]",
                "-map", "[v]", "-t", f"{duration:.3f}", "-r", str(FPS),
                "-an", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                str(out_path),
            ]
        else:
            command = [
                str(ffmpeg), "-y", "-ss", f"{start:.3f}", "-i", str(source),
                "-i", str(banner), "-i", str(caption), "-i", str(footer),
                "-filter_complex",
                "[0:v]split=2[bgsrc][fgsrc];"
                "[bgsrc]scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,boxblur=30:2,eq=brightness=-0.24[bg];"
                f"[fgsrc]scale={CARD[0]}:{CARD[1]}:force_original_aspect_ratio=decrease,"
                f"pad={CARD[0]}:{CARD[1]}:(ow-iw)/2:(oh-ih)/2:color=0x0b0f12[fg];"
                f"[bg][fg]overlay={CARD_POS[0]}:{CARD_POS[1]}[base];"
                f"[base]drawbox=x={CARD_POS[0]}:y={CARD_POS[1]}:w={CARD[0]}:h={CARD[1]}:"
                "color=0xFBBF24@0.75:t=3[boxed];"
                "[boxed][1:v]overlay=0:0[bannered];"
                "[bannered][2:v]overlay=0:0[captioned];"
                "[captioned][3:v]overlay=0:0,format=yuv420p[v]",
                "-map", "[v]", "-t", f"{duration:.3f}", "-r", str(FPS),
                "-an", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                str(out_path),
            ]
    code, output = _run(command, log_path)
    if code != 0 or not out_path.is_file():
        raise SocialError(f"segment {shot.get('id')} failed: {output[-1200:]}")
    return out_path


def _srt_time(seconds: float) -> str:
    millis = int(round(seconds * 1000))
    hours, millis = divmod(millis, 3600000)
    minutes, millis = divmod(millis, 60000)
    secs, millis = divmod(millis, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _write_srt(beats: list[dict], path: Path) -> Path:
    lines = []
    for index, beat in enumerate(beats, 1):
        lines.append(str(index))
        lines.append(f"{_srt_time(beat['start'])} --> {_srt_time(beat['start'] + beat['duration'])}")
        lines.append(str(beat.get("narration") or ""))
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _contact_sheet(video: Path, duration: float, path: Path) -> Path:
    ffmpeg = _ffmpeg()
    with tempfile.TemporaryDirectory(dir=str(path.parent)) as tmp:
        frames = []
        for index in range(6):
            at = duration * (index + 0.5) / 6
            out = Path(tmp) / f"f{index}.png"
            subprocess.run(
                [str(ffmpeg), "-y", "-ss", f"{at:.2f}", "-i", str(video),
                 "-frames:v", "1", "-vf", "scale=640:360", str(out)],
                capture_output=True, timeout=120)
            if out.is_file():
                frames.append(out)
        sheet = Image.new("RGB", (640 * 3, 360 * 2), DARK)
        for index, frame in enumerate(frames[:6]):
            with Image.open(frame) as image:
                sheet.paste(image.convert("RGB"), ((index % 3) * 640, (index // 3) * 360))
        sheet.save(path)
    return path


def _report(progress: Callable[[float, str], None] | None,
            percent: float, stage: str) -> None:
    if progress is None:
        return
    try:
        progress(percent, stage)
    except Exception:  # noqa: BLE001 - progress must never break assembly
        pass


def assemble(spec_path: str | Path, project_dir: str | Path,
             out_dir: str | Path | None = None, *, voice: bool = True,
             music: bool = True,
             progress: Callable[[float, str], None] | None = None) -> dict:
    spec_path = Path(spec_path)
    spec = cinematic.load_spec(spec_path)
    if spec.get("schema") != cinematic.SPEC_SCHEMA:
        raise SocialError("invalid cinematic spec")
    project_dir = Path(project_dir).resolve()
    spec["_project_dir"] = str(project_dir)
    out = Path(out_dir) if out_dir else (project_dir / "cinematics" / str(spec["id"]))
    out.mkdir(parents=True, exist_ok=True)
    clean_spec = {key: value for key, value in spec.items() if not key.startswith("_")}
    (out / "cinematic.json").write_text(
        json.dumps(clean_spec, indent=2) + "\n", encoding="utf-8")
    assets = out / "social-assets"
    audio_dir = out / "audio"
    segments_dir = out / "segments"
    for directory in (assets, audio_dir, segments_dir):
        directory.mkdir(parents=True, exist_ok=True)
    _report(progress, 8, "preparing social assets")

    fmt = spec.get("format") or {}
    if list(fmt.get("resolution") or []) != [1080, 1920]:
        raise SocialError("social P3 requires a 1080x1920 format")
    fps = int(fmt.get("fps") or FPS)

    banner = render_banner(spec, project_dir, assets / "banner.png")
    end_card = render_end_card(spec, assets / "end-card.png")
    footer = render_footer(assets / "footer.png")
    _report(progress, 12, "banner and end card")
    beats = [beat for beat in (spec.get("beats") or []) if isinstance(beat, dict)]
    if not beats:
        raise SocialError("cinematic has no beats")

    voice_cfg = (spec.get("audio") or {}).get("voice") or {}
    music_cfg = (spec.get("audio") or {}).get("music") or {}
    voice_results: dict[str, dict] = {}
    voice_errors: list[str] = []
    if voice and voice_cfg.get("enabled", True):
        for beat in beats:
            text = str(beat.get("narration") or "").strip()
            if not text:
                continue
            destination = audio_dir / f"vo-{beat.get('id')}.mp3"
            if destination.is_file() and destination.stat().st_size > 0:
                voice_results[str(beat.get("id"))] = {
                    "provider": "atlascloud",
                    "model": voice_cfg.get("model"),
                    "voice": voice_cfg.get("voice_id"),
                    "path": str(destination),
                    "bytes": destination.stat().st_size,
                    "duration_seconds": cinematic_voice.probe_duration(destination),
                    "reused": True,
                }
                continue
            try:
                result = cinematic_voice.synthesize(
                    text, destination,
                    voice=str(voice_cfg.get("voice_id") or cinematic_voice.DEFAULT_VOICE),
                    speed=float(voice_cfg.get("speed") or 1.0),
                    model=str(voice_cfg.get("model") or cinematic_voice.DEFAULT_TTS_MODEL),
                )
                voice_results[str(beat.get("id"))] = result
            except Exception as exc:  # noqa: BLE001
                voice_errors.append(f"{beat.get('id')}: {exc}")
    _report(progress, 30, "voice tracks")
    total_before = 22.0
    music_result = None
    music_errors: list[str] = []
    if music and music_cfg.get("enabled", True):
        music_path = audio_dir / "music.mp3"
        if music_path.is_file() and music_path.stat().st_size > 0:
            music_result = {
                "provider": "atlascloud",
                "model": music_cfg.get("model"),
                "path": str(music_path),
                "bytes": music_path.stat().st_size,
                "duration_seconds": cinematic_voice.probe_duration(music_path),
                "reused": True,
            }
        else:
            try:
                music_result = cinematic_voice.music(
                    str(music_cfg.get("prompt") or "cinematic game trailer, low strings, percussion, instrumental"),
                    music_path,
                    duration_seconds=22.0,
                    model=str(music_cfg.get("model") or cinematic_voice.DEFAULT_MUSIC_MODEL),
                )
            except Exception as exc:  # noqa: BLE001
                music_errors.append(str(exc))
    _report(progress, 45, "music bed")

    cursor = 0.0
    timed = []
    segment_files = []
    caption_files = []
    for index, beat in enumerate(beats):
        shots = [shot for shot in (beat.get("shots") or []) if isinstance(shot, dict)]
        if not shots:
            continue
        shot = shots[0]
        trim = shot.get("trim") or []
        planned = float(shot.get("duration") or
                        (float(trim[1]) - float(trim[0]) if len(trim) >= 2 else 0) or
                        4.0)
        voice_duration = float((voice_results.get(str(beat.get("id"))) or {}).get(
            "duration_seconds") or 0.0)
        duration = max(planned, voice_duration + 0.55) if voice_duration else planned
        caption = render_caption(str(beat.get("narration") or ""),
                                 assets / f"caption-{index + 1:02d}.png")
        caption_files.append(caption)
        segment = segments_dir / f"segment-{index + 1:02d}.mp4"
        _segment(spec, beat, shot, duration, banner, caption, footer, end_card,
                 segment, out / f"segment-{index + 1:02d}.log")
        segment_files.append(segment)
        _report(progress, 45 + 35 * (index + 1) / max(1, len(beats)),
                f"segment {index + 1}/{len(beats)}")
        timed.append({
            "id": beat.get("id"),
            "narration": beat.get("narration"),
            "start": round(cursor, 3),
            "duration": round(duration, 3),
            "shot": shot.get("id"),
            "kind": shot.get("kind"),
            "voice": voice_results.get(str(beat.get("id"))),
        })
        cursor += duration

    concat_file = segments_dir / "concat.txt"
    concat_file.write_text(
        "\n".join(f"file '{path.resolve().as_posix()}'" for path in segment_files) + "\n",
        encoding="utf-8")
    body = out / "body-silent.mp4"
    code, output = _run(
        [str(_ffmpeg()), "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
         "-c", "copy", str(body)],
        out / "concat.log", timeout=300)
    if code != 0:
        raise SocialError(f"concat failed: {output[-1200:]}")

    _report(progress, 82, "captions")
    srt = _write_srt(timed, out / "captions.srt")
    final = out / "final.mp4"
    _report(progress, 88, "mixing audio")
    vo_paths = [(beat, Path(beat["voice"]["path"]))
                for beat in timed if beat.get("voice")]
    if vo_paths:
        input_paths = [str(body)]
        for _beat, path in vo_paths:
            input_paths.append(str(path))
        if music_result:
            input_paths.append(str(music_result["path"]))
        music_index = len(input_paths) - 1 if music_result else None
        inputs = []
        for path in input_paths:
            inputs += ["-i", path]
        chains = []
        labels = []
        for index, (beat, _path) in enumerate(vo_paths, 1):
            delay = int(float(beat["start"]) * 1000)
            chains.append(f"[{index}:a]adelay={delay}:all=1,volume=1.15[v{index}]")
            labels.append(f"[v{index}]")
        chains.append(
            f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=longest,"
            f"apad=whole_dur={cursor:.3f},atrim=0:{cursor:.3f},volume=1.0[vo]")
        if music_result:
            chains.append("[vo]asplit=2[voA][voB]")
            chains.append(
                f"[{music_index}:a]atrim=0:{cursor:.3f},volume=0.32,"
                f"afade=t=out:st={max(cursor - 2, 0):.2f}:d=2[bg]")
            chains.append("[bg][voA]sidechaincompress=threshold=0.02:ratio=10:"
                          "attack=5:release=300[ducked]")
            chains.append(
                f"[voB][ducked]amix=inputs=2:normalize=0:duration=longest,"
                f"volume=1.1,alimiter=limit=0.95,atrim=0:{cursor:.3f}[audio]")
        else:
            chains.append(f"[vo]volume=1.1,alimiter=limit=0.95,atrim=0:{cursor:.3f}[audio]")
        command = [
            str(_ffmpeg()), "-y", *inputs, "-filter_complex", ";".join(chains),
            "-map", "0:v", "-map", "[audio]", "-c:v", "copy", "-c:a", "aac",
            "-ac", "2", "-shortest", str(final),
        ]
        code, output = _run(command, out / "audio-mix.log", timeout=600)
    else:
        command = [str(_ffmpeg()), "-y", "-i", str(body),
                   "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                   "-shortest", "-c:v", "copy", "-c:a", "aac", str(final)]
        code, output = _run(command, out / "audio-mix.log", timeout=300)
    if code != 0 or not final.is_file():
        raise SocialError(f"final assembly failed: {output[-1500:]}")

    _report(progress, 94, "poster and contact sheet")
    poster = out / "poster.png"
    subprocess.run(
        [str(_ffmpeg()), "-y", "-ss", "0.6", "-i", str(final), "-frames:v", "1",
         str(poster)], capture_output=True, timeout=120)
    sheet = _contact_sheet(final, cursor, out / "contact-sheet.png")
    import obs_control
    video = obs_control.inspect_video(final)
    evidence = {
        "schema": SOCIAL_SCHEMA,
        "spec_id": spec.get("id"),
        "title": spec.get("title"),
        "project_dir": str(project_dir),
        "generated_at": cinematic._utcnow(),
        "spec": {"path": str(spec_path), "sha256": cinematic._hash_file(spec_path)},
        "format": {"resolution": [1080, 1920], "fps": fps, "duration_seconds": round(cursor, 3)},
        "beats": timed,
        "voice": {
            "enabled": bool(voice_results),
            "model": voice_cfg.get("model"),
            "voice_id": voice_cfg.get("voice_id"),
            "tracks": [result for result in voice_results.values()],
            "errors": voice_errors,
        },
        "music": {"enabled": bool(music_result), "result": music_result,
                  "errors": music_errors},
        "video": {"path": str(final), "bytes": final.stat().st_size,
                  "sha256": cinematic._hash_file(final), **video},
        "poster": {"path": str(poster), "bytes": poster.stat().st_size,
                   "sha256": cinematic._hash_file(poster)},
        "srt": {"path": str(srt), "bytes": srt.stat().st_size,
                "sha256": cinematic._hash_file(srt)},
        "contact_sheet": {"path": str(sheet), "bytes": sheet.stat().st_size,
                          "sha256": cinematic._hash_file(sheet)},
        "banner": {"path": str(banner), "sha256": cinematic._hash_file(banner)},
        "end_card": {"path": str(end_card), "sha256": cinematic._hash_file(end_card)},
        "ok": bool(final.stat().st_size > 0 and video.get("video_tracks") == 1),
        "note": "P3 social cut: 9:16, banner, framed gameplay/stills, captions, voice, music, end card.",
    }
    (out / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    _report(progress, 100, "completed")
    return evidence


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cinti DEX 9:16 social cut")
    parser.add_argument("--spec", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--out", default=None)
    parser.add_argument("--no-voice", action="store_true")
    parser.add_argument("--no-music", action="store_true")
    args = parser.parse_args(argv)
    evidence = assemble(args.spec, args.project, args.out,
                        voice=not args.no_voice, music=not args.no_music)
    print(json.dumps({key: evidence.get(key) for key in
                      ("schema", "spec_id", "format", "video", "voice", "ok")},
                     indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())