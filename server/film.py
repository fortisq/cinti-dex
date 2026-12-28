"""Cinti DEX - the film desk.

Turns what a build already filmed into things a person can watch:

* ``encode``  - a folder of numbered PNG frames becomes an mp4 (the fly-through).
* ``trailer`` - scenes of which is known what they show (see film_scenes.py) become a cut
  trailer: the words lie over the scene that shows what they say, and the cuts fall on the
  beat of the music. Without such scenes - other engines, an older game - clips, stills and
  lines are cut as before, and the words get a dark picture of their own, because nobody can
  say what is to be seen behind them.
* ``poster``  - one frame of an mp4 as a picture.

Everything runs on this PC with Pillow and ffmpeg. Nothing here calls a service or
costs money; music and voice are files the caller hands in. Text is drawn with
Pillow instead of ffmpeg's drawtext, so a title may hold any character and no text
ever has to be escaped into a filter.
"""

from __future__ import annotations

import colorsys
import contextlib
import functools
import itertools
import json
import math
import os
import re
import subprocess
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Iterable, Iterator, Sequence

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

import cinematic
import film_sound
import sound_files
from dex_util import utcnow as _utcnow

SIZE = (1920, 1080)
BEAT = 0.5                     # every cut in the trailer lands on this grid
MIN_SECONDS, MAX_SECONDS = 10, 180
STUCK_SECONDS = 90.0            # ffmpeg gets no further for so long while we wait for it: it never will
MAX_MOMENTS = 8
SAMPLE_FPS = 4                 # how closely a clip is watched before it is cut
SAMPLE_SIZE = (96, 54)
SAMPLE_LIMIT = 240             # seconds of a clip that are looked at
LATE_WORDS = 0.7                # a film opens with the picture, and then come the words
STILL_SECONDS = 3.0            # how much screen time a picture is good for

# H.264 in yuv420p with honest colour tags and care for dark areas: plays in any browser.
_H264 = ["-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-pix_fmt", "yuv420p",
         "-aq-mode", "3", "-colorspace", "bt709", "-color_primaries", "bt709",
         "-color_trc", "bt709", "-color_range", "tv"]
_AAC = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
_TO_YUV = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
# No window, and behind everything else: DEX has to keep answering while a film is made.
_QUIETLY = (getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))


class FilmError(RuntimeError):
    """A video could not be made. The message is plain words; ``detail`` is for the log."""

    def __init__(self, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.detail = detail


class FilmStopped(FilmError):
    """The caller's ``stop`` said to give up."""


# --------------------------------------------------------------------- ffmpeg


def _ffmpeg() -> str:
    path = cinematic.find_ffmpeg()
    if not path:
        raise FilmError("The video tool (ffmpeg) is not on this PC, so no video could be made.")
    return str(path)


def _call(arguments: Sequence[str], timeout: int = 900) -> subprocess.CompletedProcess:
    """Run ffmpeg to the end. The caller judges the result; only hanging is an error here."""
    try:
        return subprocess.run([_ffmpeg(), "-nostdin", *arguments], capture_output=True,
                              timeout=timeout, creationflags=_QUIETLY)
    except subprocess.TimeoutExpired as error:
        raise FilmError("The video tool stopped answering.", str(error)) from error


def _probe(path: Path) -> dict:
    """What ffmpeg says about a media file: {seconds, video, audio, width, height}."""
    text = _call(["-hide_banner", "-i", str(path)], 120).stderr.decode("utf-8", "replace")
    length = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text)
    video = re.search(r"Stream #.*Video:.*?\b(\d{2,5})x(\d{2,5})\b", text)
    return {
        "seconds": (int(length[1]) * 3600 + int(length[2]) * 60 + float(length[3])
                    if length else 0.0),
        "video": video is not None,
        "audio": re.search(r"Stream #.*Audio:", text) is not None,
        "width": int(video[1]) if video else 0,
        "height": int(video[2]) if video else 0,
    }


def _write_video(command: list[str], chunks: Iterable[bytes], log: Path) -> int:
    """Run ffmpeg with ``chunks`` on its standard input; returns the frames it wrote."""
    with log.open("wb") as output:
        process = subprocess.Popen(
            [*command[:1], "-y", "-hide_banner", "-nostats", "-loglevel", "warning",
             "-progress", "pipe:1", *command[1:]],
            stdin=subprocess.PIPE, stdout=output, stderr=output, creationflags=_QUIETLY)
        guard = _StuckGuard(process, log)
        try:
            for chunk in chunks:
                with guard:
                    process.stdin.write(chunk)
            with guard:
                process.stdin.close()
                code = process.wait(timeout=900)
        except (OSError, subprocess.TimeoutExpired) as error:   # its log says why
            raise FilmError("The video could not be written.", guard.why() or _log_end(log) or str(error)) \
                from error
        finally:
            guard.over.set()
            if process.poll() is None:              # an error or a stop: nobody needs it now
                process.kill()
                process.wait()
            with contextlib.suppress(OSError):      # what was still buffered has nowhere to go
                process.stdin.close()
    if code:
        raise FilmError("The video could not be written.", guard.why() or _log_end(log) or f"exit code {code}")
    counted = re.findall(rb"^frame=\s*(\d+)", log.read_bytes(), re.M)
    return int(counted[-1]) if counted else 0


class _StuckGuard:
    """Ends ffmpeg when we wait for it (``with guard``) and it gets no further for STUCK_SECONDS.

    It goes on telling its progress while it stands still, so what counts is whether the numbers change. The time that a
    picture takes to be made does not count.
    """

    def __init__(self, process: subprocess.Popen, log: Path) -> None:
        self.process, self.log, self.over, self.stuck = process, log, threading.Event(), False
        self.waits_since: float | None = None
        threading.Thread(target=self._watch, daemon=True).start()

    def __enter__(self) -> None:
        self.waits_since = time.monotonic()

    def __exit__(self, *_error) -> None:
        self.waits_since = None

    def why(self) -> str:
        return f"ffmpeg got no further for {STUCK_SECONDS:g} seconds" if self.stuck else ""

    def _reached(self) -> list[bytes]:
        with contextlib.suppress(OSError), self.log.open("rb") as file:
            file.seek(max(0, self.log.stat().st_size - 4000))
            return re.findall(rb"^(?:frame|out_time)=.*", file.read(), re.M)[-2:]
        return []

    def _watch(self) -> None:
        reached, since = None, time.monotonic()
        while not self.over.wait(min(2.0, STUCK_SECONDS / 4)):
            now, waits = self._reached(), self.waits_since
            if now != reached or waits is None:
                reached, since = now, time.monotonic()
            elif time.monotonic() - max(since, waits) > STUCK_SECONDS:
                self.stuck = True
                with contextlib.suppress(OSError):
                    self.process.kill()
                return


def _log_end(log: Path) -> str:
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    return " / ".join(line.strip() for line in lines
                      if line.strip() and not re.match(r"\w+=", line))[-600:]


def _finish(part: Path, out: Path) -> dict:
    """Check a finished file, then put it in place in one move."""
    info = _probe(part) if part.is_file() and part.stat().st_size else {}
    if not info.get("video") or info["seconds"] <= 0:
        raise FilmError("The video came out empty, so it was thrown away.")
    os.replace(part, out)
    return info


def _can_crop(width: int, height: int, size: tuple[int, int]) -> bool:
    if not width or not height:
        return True
    shape, wanted = width / height, size[0] / size[1]
    return min(shape, wanted) / max(shape, wanted) > 0.72


def _fit_filter(width: int, height: int, size: tuple[int, int]) -> str:
    """Fill the picture. A shape too different to crop sits on a blurred copy of itself."""
    w, h = size
    cover = f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}"
    if _can_crop(width, height, size):
        return f"{cover},setsar=1"
    return (f"split[fit][back];[back]{cover},gblur=sigma=32,eq=brightness=-0.18[back];"
            f"[fit]scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos[fit];"
            "[back][fit]overlay=(W-w)/2:(H-h)/2,setsar=1")


# ----------------------------------------------------------- encode and poster


def encode(frames_dir: str | Path, out_mp4: str | Path, *, fps: float,
           size: tuple[int, int] = SIZE, music: str | Path | None = None,
           fade: float = 0.0, stop: Callable[[], bool] | None = None) -> dict:
    """Turn a folder of numbered PNG frames into an mp4 that plays in a browser.

    The game's own sound comes from ``sounds.json`` beside the frames. ``music`` takes the
    place of the game's music when given; with neither the track is silent. ``fade`` is how
    many seconds it takes to come up from black and go back to it. ``stop`` is asked
    before every frame.
    """
    given = sorted(Path(frames_dir).glob("*.png"), key=_frame_number)
    if not given:
        raise FilmError("There were no filmed frames to make a video from.")
    if fps <= 0:
        raise FilmError("A video needs at least one frame a second.")
    try:
        with Image.open(given[0]) as first:
            width, height = first.size
    except OSError as error:
        raise FilmError("The filmed frames could not be opened.", str(error)) from error
    out = Path(out_mp4)
    out.parent.mkdir(parents=True, exist_ok=True)
    part, log = out.with_suffix(".part.mp4"), out.with_suffix(".part.log")
    seconds = len(given) / fps
    look = [_fit_filter(width, height, (size[0] // 2 * 2, size[1] // 2 * 2))]
    if fade > 0:
        fade = min(fade, seconds / 3)
        look.append(f"fade=in:st=0:d={fade:.3f},fade=out:st={seconds - fade:.3f}:d={fade:.3f}")
    notes: list[str] = []
    track = _usable_audio(music, notes, "music")
    game = _game_sound(notes, film_sound.write, given[0].parent, out, seconds, music=not track,
                       fade=fade, ffmpeg=_ffmpeg())
    sound, mix = _sound_mix(track, [], seconds, game)
    command = [_ffmpeg(), "-f", "image2pipe", "-framerate", f"{fps:g}", "-c:v", "png", "-i", "-",
               *sound, "-filter_complex", f"[0:v]{','.join(look)},{_TO_YUV}[v];{mix}",
               "-map", "[v]", "-map", "[a]", *_H264, "-crf", "18", "-r", f"{fps:g}", *_AAC,
               "-t", f"{seconds:.4f}", "-movflags", "+faststart", str(part)]
    def pictures() -> Iterator[bytes]:
        for path in given:
            if stop and stop():
                raise FilmStopped("Stopped before the video was finished.")
            yield path.read_bytes()

    try:
        frames = _write_video(command, pictures(), log)
        info = _finish(part, out)
    finally:
        for left in (part, log, game):
            if left:
                left.unlink(missing_ok=True)
    if frames < len(given):
        notes.append(f"{len(given) - frames} of the {len(given)} filmed frames were damaged.")
    return {"ok": True, "path": str(out), "frames": frames, "fps": fps,
            "seconds": round(info["seconds"], 3), "width": info["width"],
            "height": info["height"], "bytes": out.stat().st_size,
            "audio": _heard(("music", track), ("the game", game)), "notes": notes}


def _frame_number(path: Path) -> tuple[int, str]:
    digits = re.findall(r"\d+", path.stem)
    return (int(digits[-1]) if digits else 0, path.name)


def poster(mp4: str | Path, png: str | Path, at: float = 1.0) -> Path:
    """Save the frame ``at`` seconds in as a PNG (the last one when the video is shorter)."""
    source, out = Path(mp4), Path(png)
    if not source.is_file():
        raise FilmError("There is no video to take a picture from.")
    out.parent.mkdir(parents=True, exist_ok=True)
    length = _probe(source)["seconds"]
    at = max(0.0, min(at, length - 0.1)) if length else 0.0
    part = out.with_suffix(".part.png")
    for moment in (at, max(0.0, at - 1), 0.0):
        _call(["-y", "-v", "error", "-ss", f"{moment:.3f}", "-i", str(source),
               "-frames:v", "1", "-update", "1", str(part)])
        if part.is_file() and part.stat().st_size:
            os.replace(part, out)
            return out
    raise FilmError("No picture could be taken from the video.")


def glance(mp4: str | Path, seconds: Iterable[float], folder: str | Path) -> list[Path]:
    """Small pictures of a film at these seconds, for somebody who judges it by them."""
    source, folder = Path(mp4), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for at in seconds:
        picture = folder / f"{source.stem}-{len(out) + 1:02d}.jpg"
        picture.unlink(missing_ok=True)
        _call(["-y", "-v", "error", "-ss", f"{max(0.0, at):.3f}", "-i", str(source), "-frames:v", "1", "-update", "1",
               "-vf", "scale=480:-2", str(picture)], 120)
        if not picture.is_file():
            raise FilmError("The film could not be looked at.", f"no picture at {at:.2f} s of {source}")
        out.append(picture)
    return out


# ----------------------------------------------------------------------- sound


def _usable_audio(path: str | Path | None, notes: list[str], what: str) -> Path | None:
    if not path:
        return None
    path = Path(path)
    if path.is_file():
        info = _probe(path)
        if info["audio"] and info["seconds"] >= 0.2:
            return path
    notes.append(f"A {what} file could not be played, so it was left out.")
    return None


def _game_sound(notes: list[str], make: Callable, *args, **options) -> Path | None:
    """A film without its sound is better than no film."""
    try:
        return make(*args, **options)
    except (sound_files.SoundError, OSError, subprocess.SubprocessError, LookupError, TypeError,
            ValueError, AttributeError):
        notes.append("The sound of the game could not be mixed, so it was left out.")
        return None


def _heard(*parts: tuple[str, object]) -> str:
    return " and ".join(name for name, used in parts if used) or "silent"


def beat_of(track: Path) -> tuple[float, float] | None:
    """(second of the first beat, seconds from beat to beat) of a piece of music; None when it has no clear one."""
    rate, hop, size = 11025, 110, 512
    raw = _call(["-v", "error", "-t", "90", "-i", str(track), "-vn", "-ac", "1", "-ar", str(rate),
                 "-f", "f32le", "-"], 120).stdout
    sound = np.frombuffer(raw[:len(raw) // 4 * 4], np.float32)
    if len(sound) < rate * 5:
        return None
    count = (len(sound) - size) // hop
    pieces = np.lib.stride_tricks.sliding_window_view(sound, size)[::hop][:count] * np.hanning(size)
    tones = np.log1p(30 * np.abs(np.fft.rfft(pieces, axis=1)))
    begins = np.maximum(0, np.diff(tones, axis=0, prepend=tones[:1])).sum(axis=1)     # where something new sounds
    around = np.ones(41) / 41
    begins = np.maximum(0, begins - 1.2 * np.convolve(begins, around, "same"))
    if begins.sum() <= 0:
        return None
    seconds = (np.arange(count) * hop + size / 2) / rate
    steps = np.arange(0.2, 0.8, 0.0005)
    turns = np.array([np.sum(begins * np.exp(-2j * np.pi * seconds / step)) for step in steps]) / begins.sum()
    best = int(np.argmax(np.abs(turns)))
    # A few bangs always seem to have a beat: the fewer there are, the clearer it has to be. Noise, crowds and birds reach 20
    # here, music 40 and more.
    if (begins.sum() * abs(turns[best])) ** 2 / (begins ** 2).sum() < 30:
        return None
    step, first = float(steps[best]), float(-np.angle(turns[best]) / (2 * np.pi) * steps[best])

    def loud(at: float, apart: float) -> float:
        places = np.arange(at % apart, seconds[-1], apart)
        return float(np.interp(places, seconds, np.convolve(begins, np.ones(5) / 5, "same")).mean())

    while step < 0.42:                              # the half beat was the clearest: every other one is the beat
        first = max((first, first + step), key=lambda at: loud(at, step * 2))
        step *= 2
    heard = float(seconds[int(np.argmax(begins > 0.25 * np.percentile(begins, 99)))])
    first = first % step + step * max(0, math.ceil((heard - 0.06 - first % step) / step))
    return first, step


def _filled(seconds: float) -> str:
    """Silence up to the end of the film, and nothing after it.

    Silence without an end made ffmpeg wait for itself at the end of a film with the music and the sounds of the game in it:
    in about every second one, and for ever.
    """
    return f"apad=whole_dur={seconds:.3f},atrim=0:{seconds:.3f}"


def _sound_mix(music: Path | None, voices: Sequence[tuple[Path, float]], seconds: float,
               game: Path | None = None, begin: float = 0.0) -> tuple[list[str], str]:
    """ffmpeg inputs (from number 1 on) and the filter graph that ends in [a].

    The music starts at its second ``begin``, loops to fill the film and steps back whenever a voice speaks or much happens in
    the game. With nothing there is still a silent track, because some players refuse a file
    without one.
    """
    if game:
        whole = f"{_filled(seconds)},asetpts=PTS-STARTPTS"
        form = f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,{whole}"
        if not music and not voices:
            return ["-i", str(game)], f"[1:a]{form}[a]"
        inputs, graph = _sound_mix(music, voices, seconds, begin=begin)
        return ([*inputs, "-i", str(game)],
                f"{graph.removesuffix('[a]')}[rest];"
                f"[{inputs.count('-i') + 1}:a]{form},asplit[game][loud];"
                "[rest][loud]sidechaincompress=threshold=0.06:ratio=3:attack=30:release=600[under];"
                f"[under][game]amix=inputs=2:normalize=0,alimiter=limit=0.9:level=0,{whole}[a]")
    whole = f"atrim=0:{seconds:.3f},asetpts=PTS-STARTPTS"
    form = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    if not music and not voices:
        return (["-f", "lavfi", "-t", f"{seconds:.3f}", "-i",
                 "anullsrc=channel_layout=stereo:sample_rate=48000"], f"[1:a]{whole}[a]")
    inputs: list[str] = []
    graph: list[str] = []
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        part = f"atrim={begin:.3f}:{begin + seconds:.3f},asetpts=PTS-STARTPTS" if begin else whole
        graph.append(f"[1:a]{part},loudnorm=I=-17:TP=-2:LRA=11,{form},afade=in:st=0:d=0.4,"
                     f"afade=out:st={max(0.0, seconds - 2.2):.3f}:d=2.2[music]")
    if voices:
        first = 2 if music else 1
        for number, (path, start) in enumerate(voices):
            inputs += ["-i", str(path)]
            graph.append(f"[{first + number}:a]{form},adelay={round(start * 1000)}:all=1"
                         f"[v{number}]")
        labels = "".join(f"[v{number}]" for number in range(len(voices)))
        graph.append(f"{labels}amix=inputs={len(voices)}:normalize=0,"
                     f"loudnorm=I=-15:TP=-2:LRA=11,{form},{_filled(seconds)},asetpts=PTS-STARTPTS[voice]")
    if music and voices:
        graph.append("[voice]asplit[voice][key]")
        graph.append("[music][key]sidechaincompress=threshold=0.02:ratio=9:attack=60:"
                     "release=500[low]")
        graph.append("[low][voice]amix=inputs=2:normalize=0[all]")
    last = "all" if music and voices else "music" if music else "voice"
    graph.append(f"[{last}]alimiter=limit=0.9:level=0,{_filled(seconds)},asetpts=PTS-STARTPTS[a]")
    return inputs, ";".join(graph)


def _place_voices(lines: Sequence[tuple[Path, float]], starts: Sequence[float], seconds: float,
                  notes: list[str]) -> list[tuple[Path, float]]:
    """Give each spoken line (path, length) the text it belongs to; lines never overlap."""
    placed: list[tuple[Path, float]] = []
    free_at = 0.0
    for number, (path, length) in enumerate(lines):
        beat = round(number * (len(starts) - 1) / (len(lines) - 1)) if len(lines) > 1 else 0
        start = max(starts[beat] + 0.25, free_at)
        if start + length > seconds:
            notes.append("A spoken line did not fit in the trailer, so it was left out.")
            continue
        placed.append((path, start))
        free_at = start + length + 0.15
    return placed


# ---------------------------------------------------------------------- colour


def _rgb(value: object) -> tuple[int, int, int] | None:
    if isinstance(value, dict):                     # the game template keeps {name, hex}
        value = value.get("hex")
    match = re.fullmatch(r"#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})", str(value or "").strip())
    if not match:
        return None
    digits = match[1] if len(match[1]) == 6 else "".join(c * 2 for c in match[1])
    return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))


def _luminance(color: Sequence[int]) -> float:
    parts = [c / 255 for c in color]
    parts = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def _contrast(a: Sequence[int], b: Sequence[int]) -> float:
    light, dark = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _blend(a: Sequence[int], b: Sequence[int], amount: float) -> tuple[int, int, int]:
    return tuple(round(x + (y - x) * amount) for x, y in zip(a, b))


def _colors(palette: Sequence | None) -> dict[str, tuple[int, int, int]]:
    """Three jobs for the game's own colours: ink (dark back), paper (text), accent.

    The accent is the liveliest colour, lightened until it reads on the ink.
    """
    given = [color for color in map(_rgb, palette or []) if color]

    def lively(color: Sequence[int]) -> float:
        _, saturation, value = colorsys.rgb_to_hsv(*(c / 255 for c in color))
        return saturation * value

    accent = max(given, key=lively, default=(255, 176, 46))
    if lively(accent) < 0.2:                        # a palette of greys has no accent
        accent = (255, 176, 46)
    darkest = min(given, key=_luminance, default=(12, 15, 20))
    shade = min(1.0, 40 / max(1, *darkest))         # its hue, but as dark as a night sky
    ink = _blend((8, 10, 14), [channel * shade for channel in darkest], 0.6)
    lightest = max(given, key=_luminance, default=(255, 255, 255))
    paper = _blend((255, 255, 255), lightest, 0.25 if _luminance(lightest) > 0.5 else 0.0)
    while _contrast(accent, ink) < 5.5:
        accent = _blend(accent, (255, 255, 255), 0.12)
    return {"ink": ink, "paper": paper, "accent": accent}


# ------------------------------------------------------------------------ type

# Faces in order of preference: (file, variable-font axes). Pillow finds them in the
# system font folder; names this PC lacks are skipped.
_FACES = {
    "strong": {
        "display": [("bahnschrift.ttf", (700, 75)), ("impact.ttf", None), ("framd.ttf", None),
                    ("arialbd.ttf", None), ("DejaVuSansCondensed-Bold.ttf", None),
                    ("LiberationSansNarrow-Bold.ttf", None)],
        "text": [("bahnschrift.ttf", (400, 90)), ("segoeui.ttf", None), ("arial.ttf", None),
                 ("DejaVuSans.ttf", None)],
        "upper": True, "tracking": 0.012,
    },
    "epic": {
        "display": [("palab.ttf", None), ("georgiab.ttf", None), ("constanb.ttf", None),
                    ("DejaVuSerif-Bold.ttf", None)],
        "text": [("pala.ttf", None), ("georgia.ttf", None), ("DejaVuSerif.ttf", None)],
        "upper": True, "tracking": 0.045,
    },
    "friendly": {
        "display": [("Candarab.ttf", None), ("trebucbd.ttf", None), ("seguibl.ttf", None),
                    ("DejaVuSans-Bold.ttf", None)],
        "text": [("Candara.ttf", None), ("trebuc.ttf", None), ("segoeui.ttf", None),
                 ("DejaVuSans.ttf", None)],
        "upper": False, "tracking": 0.0,
    },
}
# For writing systems the faces above do not cover.
_WORLD = [(name, None) for name in (
    "segoeuib.ttf", "arialbd.ttf", "YuGothB.ttc", "msyhbd.ttc", "malgunbd.ttf", "NirmalaB.ttf",
    "LeelaUIb.ttf", "ebrimabd.ttf", "NotoSansCJK-Bold.ttc")]
_LOOK_WORDS = {
    "epic": "fantasy medieval sword magic myth mythic mythical gothic horror viking knight "
            "dragon dungeon ancient samurai pirate kingdom",
    "friendly": "cozy cosy cute cartoon farm farming kids children whimsical family toy puzzle "
                "cheerful playful wholesome pastel storybook casual",
}


def _face_for(look: str) -> dict:
    words = set(re.findall(r"[a-z]+", look.lower()))
    scores = {name: len(words & set(known.split())) for name, known in _LOOK_WORDS.items()}
    best = max(scores, key=scores.get)
    return _FACES[best if scores[best] else "strong"]


@functools.lru_cache(maxsize=128)
def _font(name: str | None, axes: tuple | None, size: int) -> ImageFont.FreeTypeFont | None:
    if name is None:
        return ImageFont.load_default(size)         # ships with Pillow
    try:
        font = ImageFont.truetype(name, size)
        if axes:
            font.set_variation_by_axes(list(axes))
        return font
    except (OSError, NotImplementedError):
        return None


@functools.lru_cache(maxsize=4096)
def _has_glyph(name: str | None, axes: tuple | None, char: str) -> bool:
    font = _font(name, axes, 40)

    def drawn(text: str) -> bytes:
        image = Image.new("L", (90, 90))
        ImageDraw.Draw(image).text((10, 10), text, font=font, fill=255)
        return image.tobytes()

    return char.isspace() or drawn(char) not in (drawn("\U0010fffe"), drawn(" "))


def _choose_font(choices: Sequence[tuple], text: str) -> tuple[tuple, str]:
    """The first face that can write all of ``text``, else the best one without the rest."""
    options = [face for face in (*choices, *_WORLD) if _font(*face, 40)] + [(None, None)]
    letters = set(text)
    best, most = options[0], -1
    for face in options:
        count = sum(_has_glyph(*face, char) for char in letters)
        if count == len(letters):
            return face, text
        if count > most:
            best, most = face, count
    return best, "".join(char for char in text if _has_glyph(*best, char))


def _break_lines(words: Sequence[str], count: int, width: Callable[[str], float]) -> list[str]:
    """Break words into ``count`` lines whose widest line is as narrow as possible."""
    best: dict[tuple[int, int], tuple[float, int]] = {(0, 0): (0.0, 0)}
    for line in range(1, count + 1):
        for end in range(line, len(words) + 1):
            best[line, end] = min(
                (max(best[line - 1, start][0], width(" ".join(words[start:end]))), start)
                for start in range(line - 1, end) if (line - 1, start) in best)
    lines, end = [], len(words)
    for line in range(count, 0, -1):
        start = best[line, end][1]
        lines.insert(0, " ".join(words[start:end]))
        end = start
    return lines


def _set_type(parts: Sequence[str], face: dict, *, role: str, box: tuple[int, int],
              largest: int, smallest: int, max_lines: int, leading: float = 1.0,
              tracking: float | None = None) -> list[dict]:
    """Set text as large as it can be inside ``box``.

    ``parts`` always start on a new line. Returns one dict a line: {mask, part, y, size};
    ``mask`` is a greyscale picture of the line and ``y`` its middle measured from the
    middle of the block. Text that would be too small to read is shortened at a word.
    """
    if face["upper"] and role == "display":
        parts = [part.upper() for part in parts]
    name, joined = _choose_font(face[role], "\n".join(parts))
    texts = [words for words in (part.split()[:60] for part in joined.split("\n")) if words]
    if not texts:
        return []
    spacing = face["tracking"] if tracking is None else tracking
    if name not in face[role]:                      # letter by letter would break other scripts
        spacing = 0.0
    ruler = _font(*name, 200)

    @functools.lru_cache(maxsize=None)
    def width(text: str) -> float:                  # in type of 1 px
        return ruler.getlength(text) / 200 + spacing * max(0, len(text) - 1)

    while True:
        ways = [{count: _break_lines(words, count, width)
                 for count in range(1, min(max_lines, len(words)) + 1)} for words in texts]
        size, chosen = 0.0, None
        for way in sorted(itertools.product(*(options.values() for options in ways)),
                          key=lambda lines: sum(map(len, lines))):
            total = sum(map(len, way))
            if chosen is not None and total > max_lines:
                break
            widest = max(width(line) for lines in way for line in lines)
            fits = min(largest, box[0] / widest, box[1] / (total * leading))
            if fits > size * 1.08:                  # one more line has to buy larger type
                size, chosen = fits, way
        if size >= smallest or len(texts[-1]) < 2:
            break
        texts[-1] = texts[-1][:-1]
        texts[-1][-1] = texts[-1][-1].rstrip(".,;:-\u2026") + "\u2026"
    font = _font(*name, max(8, int(size)))
    rows = [(part, line) for part, lines in enumerate(chosen) for line in lines]
    return [{"mask": _draw_line(line, font, spacing * size), "part": part, "size": size,
             "y": (row - (len(rows) - 1) / 2) * size * leading}
            for row, (part, line) in enumerate(rows)]


def _draw_line(text: str, font: ImageFont.FreeTypeFont, spacing: float) -> Image.Image:
    """A line of type as a greyscale mask, cropped sideways to the ink.

    Its height follows from the size alone, so lines sit on a steady rhythm.
    """
    _, top, _, bottom = font.getbbox("H")
    margin = round(font.size * 0.35)
    length = math.ceil(font.getlength(text) + spacing * len(text)) + 2 * margin
    mask = Image.new("L", (length, bottom - top + 2 * margin))
    draw = ImageDraw.Draw(mask)
    if not spacing:
        draw.text((margin, margin - top), text, font=font, fill=255)
    else:
        x = float(margin)
        for char, following in zip(text, [*text[1:], ""]):
            draw.text((x, margin - top), char, font=font, fill=255)
            x += font.getlength(char + following) - font.getlength(following) + spacing
    ink = mask.getbbox()
    return mask.crop((ink[0], 0, ink[2], mask.height)) if ink else mask


# ------------------------------------------------------------------- the edit


def _clean(text: object) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in str(text or "")).split())


def _sentences(text: str) -> list[str]:
    """The hook as two hits when it has them: everything before, then the last sentence."""
    parts = [part for part in re.split(r"(?<=[.!?\u2026])\s+", text) if part]
    return parts if len(parts) < 3 else [" ".join(parts[:-1]), parts[-1]]


def _reading_beats(text: str, spoken: float, least: float, most: float) -> int:
    reading = min(most, max(least, 1.0 + 0.27 * len(text.split())))
    return math.ceil(max(reading, spoken + 0.5 if spoken else 0.0) / BEAT)


def _plan(seconds: float, title: str, hook: str, moments: Sequence[str], end_line: str, *,
          footage: bool, spoken: Sequence[float] = ()) -> tuple[list[dict], list[str]]:
    """Lay the trailer out on the beat grid.

    Returns the segments {kind, text, start, seconds, fade_in, fade_out} and the
    moments that found no room. ``spoken`` is how long the voice needs for the hook,
    each moment and the end; it only counts when there is one line for each.
    """
    texts = [hook] * bool(hook) + [*moments, end_line]
    said = list(spoken) if len(spoken) == len(texts) else [0.0] * len(texts)
    total = int(seconds / BEAT + 1e-6)
    end = _reading_beats(f"{title} {end_line}", said[-1], 4.5 if total >= 40 else 3.5, 6.0)
    card = _reading_beats(hook, said[0], 2.5, 5.0 if total >= 40 else 3.5) if hook else 0
    opening = (5 if total >= 40 else 3 if total >= 28 else 0) if footage else 0
    burst = 6 if footage and total >= 44 else 0     # quick cuts, then a beat of black
    wanted = [_reading_beats(text, length, 2.0, 4.0)
              for text, length in zip(moments, said[bool(hook):-1])]

    def room() -> int:
        return total - end - card - opening - (burst + 1 if burst else 0)

    if sum(wanted) > room():
        burst = 0
    kept = len(wanted)
    while kept and sum(wanted[:kept]) > room():
        kept -= 1
    spare = room() - sum(wanted[:kept])

    segments: list[dict] = []

    def add(kind: str, beats: int, text: str = "", fade_in: float = 0.0,
            fade_out: float = 0.0) -> None:
        if beats > 0:
            segments.append({"kind": kind, "text": text, "beats": beats,
                             "fade_in": fade_in, "fade_out": fade_out})

    def cuts(beats: int) -> None:
        while beats > 0:
            step = beats if beats <= 3 else 2
            add("cut", step)
            beats -= step

    add("opening", opening, fade_out=0.3)
    add("card", card, hook, 0.3, 0.3)
    for number, text in enumerate(moments[:kept]):
        slot = wanted[number] + spare // kept + (number < spare % kept)
        if not footage:                             # nothing to write over: a card of its own
            add("card", slot, text, 0.3, 0.3)
            continue
        shown = max(wanted[number], min(slot, 5))
        if slot - shown == 1:
            shown += 1
        add("moment", shown, text)
        cuts(slot - shown)
    if not kept:
        if footage:
            cuts(spare)
        else:
            end += spare
    if burst:
        for _ in range(burst):
            add("burst", 1)
        add("black", 1)
    elif segments:
        segments[-1]["fade_out"] = max(segments[-1]["fade_out"], 0.25)
    add("end", end, end_line, fade_out=0.9)

    beat = 0
    for segment in segments:
        segment["start"] = beat * BEAT
        beat += segment.pop("beats")
        segment["seconds"] = beat * BEAT - segment["start"]
    segments[-1]["seconds"] = seconds - segments[-1]["start"]
    return segments, list(moments[kept:])


def _plan_scenes(seconds: float, title: str, hook: str, scenes: Sequence[dict], end_line: str,
                 beat: float) -> tuple[list[dict], list[dict]]:
    """Lay scenes out on the beat of the music, in the order in which they are given.

    A scene is {"clip", "seconds" (how much of it there is), "begin" (where in the clip), "at" (the second in it that
    counts), "words", "panels", "light"}; one with "unseen" is only for behind the title. Quick ones give way to those
    with words. Nothing is shown twice, so with few scenes the film is shorter. Returns the segments and the scenes that
    found no room.
    """
    def beats(length: float) -> int:
        return max(1, round(length / beat))

    def reading(text: str) -> float:
        return min(3.6, max(2.3, 1.0 + 0.3 * len(text.split())))

    scenes = [scene for scene in scenes if not scene.get("unseen")]
    total = int(seconds / beat + 1e-6)
    end = math.ceil((4.5 if seconds >= 20 else 3.5) / beat)
    card = beats(min(2.8, reading(hook))) if hook and all(scene.get("words") != hook for scene in scenes) else 0
    rows = []
    for number, scene in enumerate(scenes):
        there = max(1, int(float(scene["seconds"]) / beat + 1e-6))
        words, last = str(scene.get("words") or ""), number == len(scenes) - 1
        wanted = reading(words) if words else 2.4 if number == 0 or last else 1.5
        most = 4.0 if words else 3.0 if number == 0 or last else 2.6
        if number == 0 and words:                   # the picture first, then the words over it
            wanted, most = wanted + 0.8, 4.0
        rows.append({"scene": scene, "beats": min(there, beats(wanted)), "most": min(there, beats(most)),
                     "least": min(there, beats(wanted if words else 1.4 if number == 0 or last else 0.9)),
                     "keep": number == 0 or last, "words": bool(words)})
    out: list[dict] = []
    while sum(row["beats"] for row in rows) > total - end - card:
        long = [row for row in rows if row["beats"] > row["least"]]
        spare = [row for row in rows if not row["keep"]]
        if long:
            max(long, key=lambda row: row["beats"] - row["least"])["beats"] -= 1
        elif spare:                                 # rather one scene less than all of them too short to see
            gone = min(spare, key=lambda row: (row["words"], row["scene"].get("strength", 0.0)))
            out.append(gone["scene"])
            rows.remove(gone)
        else:
            break
    while sum(row["beats"] for row in rows) < total - end - card:
        short = [row for row in rows if row["beats"] < row["most"]]
        if not short:
            break
        min(short, key=lambda row: row["beats"] / row["most"])["beats"] += 1

    segments: list[dict] = []
    for number, row in enumerate(rows):
        scene, length = row["scene"], row["beats"] * beat
        early = 0.3 if number == 0 else 0.42        # the moment itself comes soon, but not at once
        start = max(0.0, min(float(scene.get("at", 0.0)) - early * length, float(scene["seconds"]) - length))
        segments.append({"kind": "opening" if number == 0 else "moment" if row["words"] else "cut",
                         "text": str(scene.get("words") or ""), "beats": row["beats"], "scene": scene,
                         "from": round(float(scene.get("begin") or 0.0) + start, 3), "fade_in": 0.0, "fade_out": 0.0})
        if number == 0 and card:
            segments.append({"kind": "card", "text": hook, "beats": card, "scene": None, "from": None,
                             "fade_in": 0.2, "fade_out": 0.2})
    segments.append({"kind": "end", "text": end_line, "beats": end, "scene": None, "from": None,
                     "fade_in": 0.0, "fade_out": 0.9})
    at = 0
    for segment in segments:
        segment["start"] = round(at * beat, 4)
        at += segment.pop("beats")
        segment["seconds"] = round(at * beat - segment["start"], 4)
    if total == at:                                 # what is smaller than a beat belongs to the title
        segments[-1]["seconds"] = round(seconds - segments[-1]["start"], 4)
    return segments, out


def _open_scenes(scenes: Sequence[dict], notes: list[str]) -> list[dict]:
    """The scenes whose clip can be played, each with it."""
    clips: dict[str, _Clip | None] = {}
    for path in dict.fromkeys(str(scene["clip"]) for scene in scenes):
        info = _probe(Path(path)) if Path(path).is_file() else {"video": False}
        clips[path] = _Clip(Path(path), info) if info["video"] else None
        if not info["video"]:
            notes.append(f"The clip {Path(path).name} had nothing to show, so it was left out.")
    return [{**scene, "source": clips[str(scene["clip"])], "words": _clean(scene.get("words"))}
            for scene in scenes if clips[str(scene["clip"])]]


def _show_scenes(segments: list[dict], scenes: Sequence[dict]) -> None:
    """Give every segment its picture, whole and as large as it was filmed."""
    # Behind the title lies something bright that is full of things, and no blurred panels when that is possible.
    # What was made for it comes first, then what nobody has seen yet.
    shown = {id(segment["scene"]) for segment in segments}

    def back(length: float) -> dict:
        best = max(sorted(scenes, key=lambda scene: not scene.get("unseen")), key=lambda scene: (
            id(scene) not in shown, bool(scene.get("ending")) and float(scene["seconds"]) >= length - 0.2,
            min(0.5, scene.get("light", 0.3)) + scene.get("detail", 0.0) - bool(scene.get("panels"))))
        shown.add(id(best))
        return best

    for segment in reversed(segments):                  # the end chooses first
        scene = segment.pop("scene") or back(segment["seconds"])
        segment.update(source=scene["source"], dim=segment["kind"] in ("card", "end"), panels=scene.get("panels") or [],
                       focus=_while(scene, segment),
                       light=scene.get("light"), zoom=(1.0, 1.05) if segment["kind"] in ("card", "end") else (1.0, 1.0))
        if segment["from"] is None:
            segment["from"] = round(float(scene.get("begin") or 0.0) + max(0.0, min(
                float(scene.get("at", 0.0)), float(scene["seconds"]) - segment["seconds"])), 3)


def _while(scene: dict, segment: dict) -> list[list[float]]:
    """Where the main things of a scene are while words lie over it: [left, top, right, bottom, how much it counts]."""
    if segment["from"] is None or not segment["text"]:
        return []
    start = segment["from"] - float(scene.get("begin") or 0.0)
    begin, end = start + (LATE_WORDS if segment["kind"] == "opening" else 0.0), start + segment["seconds"]
    out = []
    for since, until, *box, weight in scene.get("focus") or []:
        there = (min(end, until) - max(begin, since)) / max(0.1, end - begin)
        if there > 0:
            out.append([*box, weight * min(1.0, there)])
    return out


# ------------------------------------------------------------------- footage


class _Clip:
    """A video, and which parts of it are worth showing."""

    def __init__(self, path: Path, info: dict) -> None:
        self.path, self.width, self.height = path, info["width"], info["height"]
        w, h = SAMPLE_SIZE
        raw = _call(["-v", "error", "-t", str(SAMPLE_LIMIT), "-i", str(path),
                     "-vf", f"fps={SAMPLE_FPS},scale={w}:{h}", "-pix_fmt", "gray",
                     "-f", "rawvideo", "-"]).stdout
        count = len(raw) // (w * h)
        looks = (np.frombuffer(raw[:count * w * h], np.uint8)
                 .reshape(count, h, w).astype(np.float32))
        self._judge(looks, info["seconds"])

    def _judge(self, looks: np.ndarray, seconds: float) -> None:
        """Score every sampled frame and find where the footage starts and ends."""
        light, detail = looks.mean(axis=(1, 2)), looks.std(axis=(1, 2))
        good = (light < 246) & (detail > 7)         # not blank, not a loading screen
        if not good.any():                          # perhaps it is a very plain or dark game
            good = detail > 1.5
        self.score = np.where(good, 0.3, -4.0)
        self.first = self.last = 0.0
        if not good.any():
            return
        moving = np.abs(np.diff(looks, axis=0, prepend=looks[:1])).mean(axis=(1, 2))
        # A jump inside the clip (something loading) must not pass for exciting action.
        moving = np.minimum(moving, np.percentile(moving[good], 90))
        self.score = self.score + moving / (moving.max() + 0.5)
        # A sample stands for the time around it, so keep one away from anything blank.
        shown, step = np.flatnonzero(good).tolist(), 1 / SAMPLE_FPS
        self.first = (shown[0] + 1) * step if shown[0] else 0.0
        self.last = (shown[-1] - 1) * step if shown[-1] < len(good) - 1 else len(good) * step
        self.last = max(self.first, min(self.last, seconds or math.inf))

    @property
    def seconds(self) -> float:
        return self.last - self.first

    def worth(self, start: float, length: float) -> float:
        first = int(start * SAMPLE_FPS)
        window = self.score[first:max(first + 1, math.ceil((start + length) * SAMPLE_FPS))]
        return float(window.mean()) if len(window) else -9.0

    def place(self, shots: list[dict]) -> None:
        """Choose where in the clip each shot starts: in story order, nothing shown twice
        while there is footage left."""
        lengths = [min(shot["seconds"], self.seconds) for shot in shots]
        slack = self.seconds - sum(lengths)
        reach = max(0.0, slack) / len(shots)
        free_at = self.first
        for number, (shot, length) in enumerate(zip(shots, lengths)):
            latest = self.last - length
            if slack >= 0:
                low = free_at
                high = min(low + reach * (0.5 if number == 0 else 1.5),
                           self.last - sum(lengths[number:]))
            else:                                   # not enough footage: spread and overlap
                middle = self.first + (latest - self.first) * ((number * 0.618) % 1.0)
                low, high = max(self.first, middle - 0.5), min(latest, middle + 0.5)
            steps = max(0, int((high - low) * SAMPLE_FPS))
            start = max((low + step / SAMPLE_FPS for step in range(steps + 1)),
                        key=lambda at: self.worth(at, length))
            shot["from"] = round(max(self.first, min(start, latest)), 3)
            free_at = shot["from"] + length

    def _read_size(self, dim: bool) -> tuple[int, int]:
        """No larger than the clip itself: the drawing enlarges it once, with the zoom."""
        w, h = SIZE
        if dim:                                     # it gets blurred anyway
            return w // 8 * 2, h // 8 * 2
        larger = max(w / self.width, h / self.height)
        if larger <= 1 or not _can_crop(self.width, self.height, SIZE):
            return SIZE
        return round(w / larger / 2) * 2, round(h / larger / 2) * 2

    def stands_out(self, start: float, length: float) -> np.ndarray | None:
        """What catches the eye in this part, as a small picture: a white card on a dark table, whatever the game calls it."""
        w, h = SAMPLE_SIZE
        raw = _call(["-v", "error", "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(self.path), "-vf",
                     f"fps={SAMPLE_FPS},scale={w}:{h}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], 120).stdout
        count = len(raw) // (w * h * 3)
        if not count:
            return None
        looks = np.frombuffer(raw[:count * w * h * 3], np.uint8).reshape(count, h, w, 3).astype(np.float32)
        around = [np.asarray(Image.fromarray(look.astype(np.uint8)).filter(ImageFilter.GaussianBlur(h / 5)), np.float32) for look in looks]
        strong = np.stack([np.abs(look - soft).mean(axis=2) for look, soft in zip(looks, around)]).max(axis=0)
        return np.maximum(0.0, strong - 1.5 * float(np.median(strong)))     # grass and rain are everywhere

    def frames(self, shot: dict, count: int, fps: int, colors: dict) -> Iterator[Image.Image]:
        look = (_dim_filter(shot["kind"], colors) if shot["dim"]
                else "eq=contrast=1.05:saturation=1.12" + _lift(shot.get("light")))
        shape = self._read_size(shot["dim"])
        fit = _fit_filter(self.width, self.height, shape)
        graph = f"[0:v]fps={fps},{fit},{look},format=rgb24[v]"
        process = subprocess.Popen(
            [_ffmpeg(), "-nostdin", "-v", "error", "-ss", f"{shot['from']:.3f}",
             "-t", f"{count / fps + 0.5:.3f}", "-i", str(self.path), "-an",
             "-filter_complex", graph, "-map", "[v]", "-f", "rawvideo", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=_QUIETLY)
        size, last = shape[0] * shape[1] * 3, None
        try:
            for _ in range(count):
                raw = process.stdout.read(size)
                if len(raw) == size:
                    last = Image.frombytes("RGB", shape, raw)
                elif last is None:
                    raise FilmError(f"The clip {self.path.name} could not be played.")
                yield last                          # a clip that ends early holds its last frame
        finally:
            process.kill()
            process.stdout.close()
            process.wait()


class _Still:
    """A picture that gets a slow camera move."""

    seconds = STILL_SECONDS

    def __init__(self, path: Path | None, image: Image.Image) -> None:
        self.path, self.image = path, image

    def place(self, shots: list[dict]) -> None:
        for shot in shots:
            shot["from"] = 0.0

    def frames(self, shot: dict, count: int, fps: int, colors: dict) -> Iterator[Image.Image]:
        behind_words = shot["dim"] and self.path        # the plain backdrop is dark already
        image = _dim_image(self.image, shot["kind"], colors) if behind_words else self.image
        return itertools.repeat(image, count)


def _lift(light: float | None) -> str:
    """A night stays a night, but on a small screen by day it has to be seen."""
    return "" if light is None or light >= 0.24 else f":gamma={min(1.35, 1 + 2.2 * (0.24 - light)):.3f}"


# Footage behind words: how much of its light stays and how soft it gets.
_DIM = {"card": (0.50, 12), "end": (0.42, 8), "moment": (0.5, 12)}


def _dim_filter(kind: str, colors: dict) -> str:
    """For footage read at a quarter of the film's size."""
    keep, blur = _DIM[kind]
    curves = ":".join(f"{name}='val*{keep}+{channel * (1 - keep):.1f}'"
                      for name, channel in zip("rgb", colors["ink"]))
    return f"gblur=sigma={blur / 4},hue=s=0.75,format=gbrp,lutrgb={curves}"


def _dim_image(image: Image.Image, kind: str, colors: dict) -> Image.Image:
    keep, blur = _DIM[kind]
    soft = image.filter(ImageFilter.GaussianBlur(blur))
    return Image.blend(Image.new("RGB", image.size, colors["ink"]), soft, keep)


def _open_still(path: Path) -> _Still:
    with Image.open(path) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")
    if _can_crop(*image.size, SIZE):
        return _Still(path, ImageOps.fit(image, SIZE, Image.Resampling.LANCZOS))
    back = ImageOps.fit(image, SIZE).filter(ImageFilter.GaussianBlur(40))
    back = back.point([round(value * 0.55) for value in range(256)] * 3)
    front = ImageOps.contain(image, SIZE, Image.Resampling.LANCZOS)
    back.paste(front, ((SIZE[0] - front.width) // 2, (SIZE[1] - front.height) // 2))
    return _Still(path, back)


def _backdrop(colors: dict) -> _Still:
    """Something to put words on when there is no footage: a glow in the game's colour."""
    y, x = np.mgrid[0:SIZE[1], 0:SIZE[0]].astype(np.float32)
    far = np.hypot((x / SIZE[0] - 0.5) * 1.3, y / SIZE[1] - 1.1)
    glow = np.clip(1 - far / 1.15, 0, 1)[..., None] ** 1.6
    ink, accent = (np.array(colors[name], np.float32) for name in ("ink", "accent"))
    grain = np.random.default_rng(7).normal(0, 1.6, (SIZE[1], SIZE[0], 1))    # against banding
    picture = (ink + (accent - ink) * glow * 0.6 + grain).clip(0, 255).astype(np.uint8)
    return _Still(None, Image.fromarray(picture))


def _open_sources(clips: Sequence, stills: Sequence, notes: list[str]) -> list:
    sources: list = []
    for path in map(Path, clips or ()):
        info = _probe(path) if path.is_file() else {"video": False}
        clip = _Clip(path, info) if info["video"] else None
        if clip and clip.seconds >= 0.5:
            sources.append(clip)
        else:
            notes.append(f"The clip {path.name} had nothing to show, so it was left out.")
    for path in map(Path, stills or ()):
        try:
            sources.append(_open_still(path))
        except (OSError, ValueError):               # missing, or not a picture
            notes.append(f"The picture {path.name} could not be opened, so it was left out.")
    return sources


def _cast_shots(segments: list[dict], sources: Sequence) -> None:
    """Decide which source each segment shows. Nobody knows what is in them, so words lie on a dark picture of their own."""
    left = {id(source): source.seconds for source in sources}
    clips = [source for source in sources if isinstance(source, _Clip)]
    stills = [source for source in sources if isinstance(source, _Still)]
    last, shots = None, {}
    for number, segment in enumerate(segments):
        segment["dim"] = segment["kind"] in _DIM
        if segment["kind"] == "black":
            segment.update(source=None, zoom=(1.0, 1.0))
            continue
        pool = clips if segment["text"] and clips else sources      # words go over moving footage
        others = [source for source in pool if source is not last] or pool
        fresh = [still for still in stills if left[id(still)] == STILL_SECONDS]
        if number == 0:
            source = sources[0]
        elif segment["kind"] == "burst" and fresh and isinstance(last, _Clip):
            source = fresh[0]                       # every picture gets its flash of fame
        else:
            source = max(others, key=lambda source: left[id(source)])
        left[id(source)] -= segment["seconds"]
        shots.setdefault(id(source), (source, []))[1].append(segment)
        # A picture of the game is shown whole: closer would cut through its panels and make it soft.
        segment.update(source=source, zoom=(1.0, 1.045) if segment["dim"] else (1.0, 1.0))
        last = source
    for source, wanted in shots.values():
        source.place(wanted)


# ------------------------------------------------------------------- drawing


def _ease(value: float) -> float:
    """0..1, fast first and settling softly."""
    return 1 - (1 - min(1.0, max(0.0, value))) ** 3


@functools.lru_cache(maxsize=4)
def _vignette(strength: float) -> Image.Image:
    y, x = np.mgrid[0:SIZE[1], 0:SIZE[0]].astype(np.float32)
    far = np.hypot(x / SIZE[0] - 0.5, y / SIZE[1] - 0.5) / math.hypot(0.5, 0.5)
    shade = 1 - strength * np.clip((far - 0.35) / 0.65, 0, 1) ** 2
    return Image.fromarray((shade * 255).astype(np.uint8)).convert("RGB")


@functools.lru_cache(maxsize=1)
def _scrim() -> Image.Image:
    """Darkness that rises from the lower left so words read on any footage."""
    y, x = np.mgrid[0:SIZE[1], 0:SIZE[0]].astype(np.float32)
    up = np.clip((y / SIZE[1] - 0.5) / 0.42, 0, 1)
    across = np.clip(1.25 - x / SIZE[0], 0, 1)
    return Image.fromarray((up * up * (3 - 2 * up) * across * 225).astype(np.uint8))


def _levels(amount: float) -> list[int]:
    return [round(value * amount) for value in range(256)]


def _stamp(frame: Image.Image, mask: Image.Image, color: tuple[int, int, int],
           center: tuple[float, float], scale: float = 1.0, alpha: float = 1.0) -> None:
    """Paint ``color`` through ``mask``, centred on a fractional position so it never jitters."""
    if alpha <= 0.004:
        return
    left, top = center[0] - mask.width * scale / 2, center[1] - mask.height * scale / 2
    x, y = math.floor(left), math.floor(top)
    size = (math.ceil(mask.width * scale) + 2, math.ceil(mask.height * scale) + 2)
    moved = mask.transform(size, Image.Transform.AFFINE,
                           (1 / scale, 0, (x - left) / scale, 0, 1 / scale, (y - top) / scale),
                           Image.Resampling.BICUBIC)
    if alpha < 1:
        moved = moved.point(_levels(alpha))
    frame.paste(color, (x, y), moved)


def _lay(frame: Image.Image, picture: Image.Image, center: tuple[float, float], scale: float, alpha: float) -> None:
    """The same for a picture with colours of its own."""
    left, top = center[0] - picture.width * scale / 2, center[1] - picture.height * scale / 2
    x, y = math.floor(left), math.floor(top)
    size = (math.ceil(picture.width * scale) + 2, math.ceil(picture.height * scale) + 2)
    moved = picture.transform(size, Image.Transform.AFFINE,
                              (1 / scale, 0, (x - left) / scale, 0, 1 / scale, (y - top) / scale), Image.Resampling.BICUBIC)
    frame.paste(moved.convert("RGB"), (x, y), moved.getchannel("A").point(_levels(min(1.0, alpha))))


def _bar(frame: Image.Image, color: tuple[int, int, int], center: tuple[float, float],
         width: float, height: float) -> None:
    if width >= 1 and height >= 1:
        _stamp(frame, Image.new("L", (round(width), round(height)), 255), color, center)


def _shadow(mask: Image.Image, blur: float) -> Image.Image:
    grown = ImageOps.expand(mask, border=round(blur * 3), fill=0)
    return grown.filter(ImageFilter.GaussianBlur(blur))


class _Words:
    """The type of one segment, set once and then moved every frame."""

    def __init__(self, segment: dict, title: str, face: dict, colors: dict) -> None:
        self.kind, self.seconds, self.colors = segment["kind"], segment["seconds"], colors
        self.lines: list[dict] = []
        self.under: list[dict] = []
        self.sign: Image.Image | None = None        # the lettering of the game's own title page
        text = segment["text"]
        if self.kind == "card":
            self.lines = _set_type(_sentences(text), face, role="display", box=(1500, 640),
                                   largest=190, smallest=60, max_lines=5)
        elif self.kind in ("moment", "opening"):
            first = self.kind == "opening"
            self.lines = _set_type([text.rstrip(".")] if text else [], face, role="display",
                                   box=(1400, 330) if first else (1250, 250),
                                   largest=140 if first else 112, smallest=56, max_lines=3)
            for line in self.lines:
                line["shadow"] = _shadow(line["mask"], 10)
            self.late = LATE_WORDS if first else 0.0
            self._find_room(segment.get("panels") or [], segment.get("focus") or [], segment.get("strong"))
        elif self.kind == "end":
            self.lines = _set_type([title], face, role="display", box=(1560, 470), largest=300,
                                   smallest=80, max_lines=3, leading=0.95)
            try:
                with Image.open(segment["lettering"]) as sign:
                    self.sign = ImageOps.contain(sign.convert("RGBA"), (1500, 460), Image.Resampling.LANCZOS)
                self.lines = [{"mask": self.sign.getchannel("A"), "y": 0, "size": self.sign.height}]
            except (KeyError, OSError, ValueError):
                pass                                # plain letters
            self.under = _set_type([text], face, role="text", box=(1300, 160), largest=64,
                                   smallest=34, max_lines=2, leading=1.3, tracking=0.03)

    def draw(self, frame: Image.Image, at: float) -> None:
        if self.lines:
            getattr(self, "_moment" if self.kind == "opening" else f"_{self.kind}")(frame, at)

    def _find_room(self, panels: Sequence[Sequence[float]], focus: Sequence[Sequence[float]] = (), strong: np.ndarray | None = None) -> None:
        """Where the words cover none of the game's panels and not the thing the picture is about: low on the left when it is
        free there. ``focus``: boxes [left, top, right, bottom, how much it counts]; nothing known = it is in the middle.
        ``strong``: what catches the eye in the picture itself, a small picture of numbers."""
        if not self.lines:
            return
        width = 40 + max(line["mask"].width for line in self.lines)
        height = self.lines[-1]["y"] - self.lines[0]["y"] + self.lines[0]["size"]
        taken = [(x0 * SIZE[0] - 24, y0 * SIZE[1] - 24, x1 * SIZE[0] + 24, y1 * SIZE[1] + 24) for x0, y0, x1, y1 in panels]

        things = [(*(part * side for part, side in zip(box, SIZE * 2)), weight) for *box, weight in focus or [(0.34, 0.26, 0.66, 0.7, 1.0)]]

        def under(left: float, top: float, x0: float, y0: float, x1: float, y1: float) -> float:
            return max(0.0, min(left + width, x1) - max(left, x0)) * max(0.0, min(top + height, y1) - max(top, y0))

        def covered(left: float, top: float) -> float:
            """How much of the words lies over panels, and how much of each thing lies under them."""
            hidden = sum(weight * under(left, top, *box) / max(1.0, (box[2] - box[0]) * (box[3] - box[1])) for *box, weight in things)
            if strong is not None and strong.any():     # how much of everything that catches the eye would be hidden
                rows, columns = strong.shape
                x0, x1 = (int(max(0, value) * columns / SIZE[0]) for value in (left - 40, left + width + 40))
                y0, y1 = (int(max(0, value) * rows / SIZE[1]) for value in (top - 40, top + height + 40))
                hidden += 4 * float(strong[y0:y1 + 1, x0:x1 + 1].sum() / strong.sum())
            return round(6 * sum(under(left, top, *box) for box in taken) / (width * height) + hidden,
                         1 if strong is not None else 2 if taken or focus else 0)

        low, high = SIZE[1] - 112 - height, 100
        places = [(left, top) for left in (132, max(132, SIZE[0] - 132 - width))
                  for top in range(round(low), min(round(low), high) - 1, -20)]
        left, top = min(places, key=lambda place: covered(*place))     # the first of the best
        self.left, self.middle = left, top + height / 2
        self.shade = None
        if (left, top) != places[0]:                # the darkness behind the words goes with them
            shade = Image.new("L", (SIZE[0] // 8, SIZE[1] // 8))
            ImageDraw.Draw(shade).rectangle([value / 8 for value in (
                left - 60, top - 40, left + width + 60, top + height + 40)], fill=170)
            self.shade = shade.filter(ImageFilter.GaussianBlur(9)).resize(SIZE, Image.Resampling.BICUBIC)

    def _card(self, frame: Image.Image, at: float) -> None:
        """Lines rise in one after the other while everything drifts closer."""
        push = 1.0 + 0.05 * at / self.seconds
        x, y = SIZE[0] / 2, SIZE[1] / 2
        final = self.lines[-1]["part"]
        pause = min(0.9, self.seconds * 0.28)       # between the first sentence and the second
        for row, line in enumerate(self.lines):
            shown = _ease((at - 0.12 - row * 0.10 - line["part"] * pause) / 0.45)
            color = self.colors["accent" if final and line["part"] == final else "paper"]
            _stamp(frame, line["mask"], color, (x, y + line["y"] * push + 26 * (1 - shown)),
                   push, shown)
        below = self.lines[-1]["y"] + self.lines[-1]["size"] * 0.5
        _bar(frame, self.colors["accent"], (x, y + below * push + 48),
             170 * push * _ease((at - 0.35) / 0.6), 7)

    def _moment(self, frame: Image.Image, at: float) -> None:
        """The lower third: words slide up to an accent bar and stay until the cut."""
        at -= self.late
        shown = _ease((at - 0.05) / 0.35)
        frame.paste((0, 0, 0), (0, 0), (self.shade or _scrim()).point(_levels(shown)))
        block = self.lines[-1]["y"] - self.lines[0]["y"] + self.lines[0]["size"]
        left, middle = self.left, self.middle
        for row, line in enumerate(self.lines):
            here = _ease((at - 0.10 - row * 0.09) / 0.4)
            x = left + 40 + line["mask"].width / 2 + 70 * (1 - here) + 12 * at / self.seconds
            y = middle + line["y"]
            _stamp(frame, line["shadow"], (0, 0, 0), (x, y + 5), 1.0, 0.75 * here)
            _stamp(frame, line["mask"], self.colors["paper"], (x, y), 1.0, here)
        _bar(frame, self.colors["accent"], (left, middle), 12, block * 0.94 * shown)

    def _end(self, frame: Image.Image, at: float) -> None:
        """The title lands hard, then the line below it opens."""
        push = 1.0 + 0.16 * (1 - _ease(at / 0.5)) + 0.03 * at / self.seconds
        x, y = SIZE[0] / 2, SIZE[1] / 2 - (70 if self.under else 0)
        if self.sign:
            _lay(frame, self.sign, (x, y), push, _ease(at / 0.18))
        for line in self.lines if not self.sign else ():
            _stamp(frame, line["mask"], self.colors["paper"], (x, y + line["y"] * push), push,
                   _ease(at / 0.18))
        below = y + (self.lines[-1]["y"] + self.lines[-1]["size"] * 0.5) * 1.03 + (10 if self.sign else 40)
        if not self.sign:
            _bar(frame, self.colors["accent"], (x, below), 560 * _ease((at - 0.35) / 0.7), 8)
        shown = _ease((at - 0.75) / 0.6)
        for line in self.under:
            drop = 46 + self.under[0]["size"] * 0.65 * len(self.under) + 14 * (1 - shown)
            _stamp(frame, line["mask"], self.colors["paper"], (x, below + drop + line["y"]), 1.0,
                   0.95 * shown)


def _compose(picture: Image.Image, segment: dict, words: _Words, at: float) -> bytes:
    """One finished frame of a segment, ``at`` seconds into it."""
    start, stop = segment["zoom"]
    zoom = start + (stop - start) * at / segment["seconds"]
    w, h = picture.width / zoom, picture.height / zoom
    left, top = (picture.width - w) / 2, (picture.height - h) / 2
    frame = picture if picture.size == SIZE and start == stop == 1.0 else picture.resize(
        SIZE, Image.Resampling.BICUBIC, box=(left, top, left + w, top + h))
    # The panels of a game stand in the corners: there it stays light.
    frame = ImageChops.multiply(frame, _vignette(0.45 if segment["kind"] == "card" else 0.62 if segment["dim"] else 0.15 if segment.get("panels") else 0.4))
    words.draw(frame, at)
    if segment["kind"] == "end" and at < 0.3:       # the cut out of black lands with a flash
        flash = Image.new("RGB", SIZE, _blend(words.colors["accent"], (255, 255, 255), 0.4))
        frame = Image.blend(frame, flash, 0.45 * (1 - at / 0.3) ** 2)
    light = 1.0
    if segment["fade_in"]:
        light = min(light, at / segment["fade_in"])
    if segment["fade_out"]:
        light = min(light, max(0.0, segment["seconds"] - at) / segment["fade_out"])
    if light < 1:
        frame = frame.point(_levels(light) * 3)
    return frame.tobytes()


def _film(segments: list[dict], title: str, face: dict, colors: dict, fps: int, total: int,
          stop: Callable[[], bool] | None) -> Iterator[bytes]:
    """Every frame of the trailer in order; the drawing runs on several threads."""
    workers = max(2, min(12, (os.cpu_count() or 4) - 2))

    def jobs() -> Iterator[Callable[[], bytes]]:
        black = bytes(SIZE[0] * SIZE[1] * 3)
        done = 0
        for segment in segments:
            until = total if segment is segments[-1] else round(
                (segment["start"] + segment["seconds"]) * fps)
            count, done = until - done, until
            if segment["source"] is None:
                yield from itertools.repeat(lambda: black, count)
                continue
            if segment["text"] and segment["kind"] in ("moment", "opening") and isinstance(segment["source"], _Clip):
                late = LATE_WORDS if segment["kind"] == "opening" else 0.0
                segment = {**segment, "strong": segment["source"].stands_out(segment["from"] + late, segment["seconds"] - late)}
            words = _Words(segment, title, face, colors)
            pictures = segment["source"].frames(segment, count, fps, colors)
            for number, picture in enumerate(pictures):
                yield functools.partial(_compose, picture, segment, words, number / fps)

    work, waiting = jobs(), deque()
    with ThreadPoolExecutor(workers) as pool:
        try:
            for job in work:
                if stop and stop():
                    raise FilmStopped("Stopped before the trailer was finished.")
                waiting.append(pool.submit(job))
                if len(waiting) >= workers * 2:
                    yield waiting.popleft().result()
            while waiting:
                yield waiting.popleft().result()
        finally:
            work.close()                            # ends the clip that is being read
            for job in waiting:
                job.cancel()


# ------------------------------------------------------------------- trailer


def trailer(out_mp4: str | Path, *, title: str, hook: str, moments: Sequence[str],
            end_line: str, clips: Sequence[str | Path], stills: Sequence[str | Path] = (),
            music: str | Path | None = None, voice: Sequence[str | Path] | None = None, unseen: Sequence[dict] = (),
            seconds: float = 30, work_dir: str | Path, palette: Sequence | None = None,
            look: str = "", fps: int = 30, stop: Callable[[], bool] | None = None,
            scenes: Sequence[dict] = (), lettering: str | Path | None = None) -> dict:
    """Cut a 1920x1080 trailer and return what is in it.

    ``scenes`` are filmed scenes in their order, each with the words that fit it (see _plan_scenes and
    film_scenes.arrange); with them ``moments`` and ``stills`` are not needed. ``unseen`` are more of them that are
    only shown behind the title: the one with "ending" is made for that.

    ``clips`` are videos, the best wide shot (the fly-through) first; ``stills`` fill in
    where footage runs short. ``palette`` is a list of hex colours or {name, hex};
    ``look`` a few words about the style, which picks the typeface. ``voice`` holds
    spoken lines in order: one for the hook, each moment and the end line follow the
    text exactly, any other number is spread out. ``stop`` is asked before every frame.
    ``lettering`` is the picture of the name from the game's title page (game_title); without it
    the last picture has the name in plain letters.

    Files that cannot be used are left out and named in ``notes`` in plain words.
    Raises FilmError when no trailer could be made; an older one is then untouched.
    """
    title = _clean(title) or "Untitled"
    hook, end_line = _clean(hook), _clean(end_line)
    moments = [text for text in map(_clean, moments or ()) if text]
    total = round(max(MIN_SECONDS, min(MAX_SECONDS, float(seconds))) * fps)
    seconds = total / fps
    out, work = Path(out_mp4), Path(work_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)

    notes: list[str] = []
    colors = _colors(palette)
    track = _usable_audio(music, notes, "music")
    scenes = _open_scenes(scenes, notes)
    if scenes:
        track = track or _own_song([scene["clip"] for scene in scenes], notes)
        scenes += [{**scene, "unseen": True} for scene in _open_scenes(unseen, notes)]
        begin, beat = (beat_of(track) if track else None) or (0.0, BEAT)
        segments, spare = _plan_scenes(seconds, title, hook, scenes, end_line, beat)
        _show_scenes(segments, scenes)
        segments[-1] |= {"lettering": lettering} if lettering else {}
        seconds = segments[-1]["start"] + segments[-1]["seconds"]
        silent = [scene["words"] for scene in spare if scene["words"]]
        if silent:
            notes.append(f"There was no room for {len(silent)} of the moments in {seconds:g} seconds.")
        return _cut(out, work, title, segments, colors, look, fps, round(seconds * fps), seconds, track, begin, [],
                    silent, notes, stop)
    sources = _open_sources(clips, stills, notes)
    lines = [(path, _probe(path)["seconds"])
             for path in (_usable_audio(item, notes, "voice") for item in voice or ()) if path]
    in_step = len(lines) == bool(hook) + len(moments) + 1
    segments, left_out = _plan(seconds, title, hook, moments[:MAX_MOMENTS], end_line,
                               footage=bool(sources),
                               spoken=[length for _, length in lines] if in_step else ())
    left_out += moments[MAX_MOMENTS:]
    if left_out:
        notes.append(f"There was no room for {len(left_out)} of the moments in "
                     f"{seconds:g} seconds.")
        if in_step:                                 # their spoken lines go with them
            lines = [*lines[:-1 - len(left_out)], lines[-1]]
    _cast_shots(segments, sources or [_backdrop(colors)])
    segments[-1] |= {"lettering": lettering} if lettering else {}
    voices = _place_voices(
        lines, [s["start"] for s in segments if s["kind"] in ("card", "moment", "end")],
        seconds, notes)
    if not track:                                   # nothing was made for it: the game's own music
        track = _own_song(clips or (), notes)
    return _cut(out, work, title, segments, colors, look, fps, total, seconds, track, 0.0, voices, left_out, notes, stop)


def _own_song(clips: Iterable[str | Path], notes: list[str]) -> Path | None:
    """The music the game itself plays, when a clip of it was kept."""
    songs = (film_sound.beside(path)[1] for path in clips)
    return _usable_audio(next(filter(Path.is_file, songs), None), notes, "music")


def _cut(out: Path, work: Path, title: str, segments: list[dict], colors: dict, look: str, fps: int, total: int,
         seconds: float, track: Path | None, begin: float, voices: list[tuple[Path, float]], left_out: list[str],
         notes: list[str], stop: Callable[[], bool] | None) -> dict:
    """Draw the segments, lay the sound under them and write the film."""
    timeline = [{"kind": s["kind"], "start": s["start"], "seconds": round(s["seconds"], 3),
                 "text": f"{title} - {s['text']}".strip(" -") if s["kind"] == "end" else s["text"],
                 "source": str(s["source"].path) if s["source"] and s["source"].path else None,
                 "from": s.get("from")} for s in segments]
    (work / "trailer-timeline.json").write_text(json.dumps(
        {"made_at": _utcnow(), "title": title, "seconds": seconds, "timeline": timeline,
         "notes": notes}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # The bangs under the pictures are those of the game, softer where there are words to read.
    shots = [(s["source"].path, s["from"], s["start"], s["seconds"], 0.5 if s["dim"] else 0.9)
             for s in segments if isinstance(s["source"], _Clip) and s.get("from") is not None]
    game = _game_sound(notes, film_sound.cut, shots, seconds, work / "trailer-game.ogg", _ffmpeg())
    sound, mix = _sound_mix(track, voices, seconds, game, begin)
    part = out.with_suffix(".part.mp4")
    # A little moving grain hides banding in the dark cards and ties the shots together.
    picture = f"[0:v]noise=c0s=5:c0f=t+u,{_TO_YUV}[v]"
    command = [_ffmpeg(), "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{SIZE[0]}x{SIZE[1]}",
               "-r", str(fps), "-i", "-", *sound, "-filter_complex", f"{picture};{mix}",
               "-map", "[v]", "-map", "[a]", *_H264, "-crf", "20", "-g", str(fps * 2),
               "-r", str(fps), *_AAC, "-t", f"{seconds:.4f}", "-movflags", "+faststart",
               str(part)]
    film = _film(segments, title, _face_for(look), colors, fps, total, stop)
    try:
        frames = _write_video(command, film, work / "trailer-ffmpeg.log")
        info = _finish(part, out)
    finally:
        film.close()                                # stops the drawing threads after an error
        part.unlink(missing_ok=True)
    return {"ok": True, "path": str(out), "frames": frames, "fps": fps,
            "seconds": round(info["seconds"], 3), "width": info["width"],
            "height": info["height"], "bytes": out.stat().st_size,
            "audio": _heard(("music", track), ("voice", voices), ("the game", game)), "timeline": timeline,
            "moments_left_out": left_out, "notes": notes,
            "poster_at": round(segments[-1]["start"] + segments[-1]["seconds"] * 0.6, 2)}
