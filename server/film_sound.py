"""The sound of a film, mixed from what the game would have played.

While a game is filmed nobody listens, so it plays nothing. It writes `sounds.json` beside the
pictures instead: which file (near, middle or far) starts at which second, how loud left and
right, how wide and how dull, and for engines, rain and music how that changes. The game has
already chosen, delayed what is far away and pushed the surroundings aside for an explosion.
Here the same files are added up with the same sums and the same limiter as in sound.rs, so film
and game sound the same.

    beside(clip)               -> the files of a clip: its own sound and the music of the game
    write(frames, out, ...)    -> those files, and the track for the film itself
    cut(segments, ...)         -> the sound under the shots of a trailer
"""

from __future__ import annotations

import functools
import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Iterable

import numpy as np

import sound_files

RATE = sound_files.RATE
AIM = -20.0            # dB; a quiet film is lifted towards it, a loud one is left alone
MOST_LIFT = 6.0        # dB; silence stays silence
CLEAR = 19_800.0       # Hz; from here on the air takes nothing away (sound.rs: CLEAR * 0.99)
LETS_GO = 0.025        # seconds in which a sound ends that had to make room for a bigger one
AT_A_TIME = 4          # sounds worked on side by side
SCHEMA = "cinti-dex.sounds/1"


def log_of(frames_dir: str | Path) -> dict | None:
    """What was heard while these pictures were filmed; None for a film without that list."""
    try:
        log = json.loads((Path(frames_dir) / "sounds.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(log, dict) or log.get("schema") != SCHEMA:
        return None
    for name in ("sounds", "loops"):
        items = log.get(name)
        log[name] = [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []
    return log if log.get("sounds") or log.get("loops") else None


def _dull(sound: np.ndarray, air: float) -> np.ndarray:
    """What the air leaves of it: two soft low-passes in a row, as in sound.rs."""
    if air >= CLEAR or not len(sound):
        return sound
    keep = np.exp(-2 * np.pi * max(20.0, air) / RATE)
    size = sound_files.quick(len(sound) + 4096)
    turn = np.exp(-2j * np.pi * np.fft.rfftfreq(size))
    answer = (((1 - keep) / (1 - keep * turn)) ** 2)[:, None]
    return np.fft.irfft(np.fft.rfft(sound, size, axis=0) * answer, size, axis=0)[:len(sound)]


def _once(sound: np.ndarray, item: dict, length: int) -> tuple[int, np.ndarray] | None:
    """What is heard of this sound in a track of this length, and where it begins."""
    speed = max(0.25, min(4.0, float(item.get("speed") or 1.0)))
    begin = round(float(item["at"]) * RATE)
    count = int((len(sound) - 1) / speed)
    if item.get("until") is not None:
        count = min(count, round((float(item["until"]) + LETS_GO) * RATE) - begin)
    first, last = max(0, -begin), min(count, length - begin)
    if last <= first:
        return None
    piece = _dull(sound_files.between(sound, np.arange(last) * speed), float(item.get("air") or CLEAR))[first:]
    piece = sound_files.wide(piece, float(item.get("width", 1.0))) * (float(item["left"]), float(item["right"]))
    if item.get("low"):                 # something bigger came after it, or a long battle: [[second, factor], ...]
        turned = np.asarray(item["low"], float)
        piece *= np.interp((begin + first + np.arange(len(piece))) / RATE, turned[:, 0], turned[:, 1])[:, None]
    if item.get("until") is not None and last == count:
        size = min(len(piece), round(LETS_GO * RATE))
        piece[len(piece) - size:] *= np.linspace(1, 0, size)[:, None]
    return begin + first, piece


def _line(sound: np.ndarray, line: dict, length: int) -> tuple[int, np.ndarray] | None:
    """A key: second, left, right, speed, and since the second build air and width."""
    keys = np.asarray([[*key, CLEAR, 1.0][:6] if len(key) == 4 else key[:6]
                       for key in line.get("keys") or [] if len(key) == 4 or len(key) >= 6], float)
    if not len(keys):
        return None
    first, last = max(0, round(keys[0, 0] * RATE)), length
    if len(keys) > 1 and keys[-1, 1] == keys[-1, 2] == 0:
        last = min(last, round(keys[-1, 0] * RATE))                         # it ended before the film
    if last <= first:
        return None
    seconds = np.arange(first, last) / RATE
    now = {name: np.interp(seconds, keys[:, 0], keys[:, number])
           for number, name in enumerate(("left", "right", "speed", "air", "width"), 1)}
    before = max(0.0, (seconds[0] - keys[0, 0]) * RATE * keys[0, 3])        # it began before the film
    before += float(line.get("from") or 0.0) * RATE
    where = (before + np.cumsum(now["speed"]) - now["speed"][0]) % len(sound)
    piece = sound_files.between(np.concatenate([sound[-1:], sound, sound[:2]]), where + 1)
    if now["air"].min() < CLEAR:
        piece = _in_changing_air(piece, now["air"])
    middle = piece.mean(axis=1, keepdims=True)
    piece = middle + (piece - middle) * now["width"][:, None]
    return first, piece * np.stack([now["left"], now["right"]], axis=1)


def _in_changing_air(sound: np.ndarray, air: np.ndarray) -> np.ndarray:
    """In pieces of half a second that go over into each other, each with its own air."""
    out, step, before = np.zeros_like(sound), RATE // 4, 4096
    for middle in range(0, len(sound) + step, step):
        first, last = max(0, middle - step), min(len(sound), middle + step)
        if first < last:
            low = max(0, first - before)
            piece = _dull(sound[low:last], float(air[min(middle, len(air) - 1)]))[first - low:]
            out[first:last] += piece * (1 - np.abs(np.arange(first, last) - middle) / step)[:, None]
    return out


def mix(log: dict, assets: Path, seconds: float, *, wanted: Callable[[str], bool] = lambda kind: True,
        ffmpeg: Path) -> np.ndarray:
    """Everything that was heard as one track with two channels. Files that are gone are left out."""
    track = np.zeros((max(1, round(seconds * RATE)), 2))
    root = assets.resolve()

    @functools.lru_cache(maxsize=None)
    def sound(file: str) -> np.ndarray | None:
        path = (root / file).resolve()
        if not path.is_relative_to(root):
            return None
        try:
            return sound_files.heard(path, ffmpeg).astype("f4")
        except (sound_files.SoundError, OSError, subprocess.SubprocessError):
            return None

    def heard(job: tuple[Callable, dict]) -> tuple[int, np.ndarray] | None:
        work, item = job
        data = sound(str(item.get("file") or ""))
        return work(data, item, len(track)) if data is not None and len(data) > 2 else None

    jobs = [(work, item) for work, items in ((_once, log.get("sounds")), (_line, log.get("loops")))
            for item in items or [] if wanted(str(item.get("kind") or ""))]
    with ThreadPoolExecutor(AT_A_TIME) as pool:
        list(pool.map(sound, {str(item.get("file") or "") for _, item in jobs}))
        for number in range(0, len(jobs), 4 * AT_A_TIME):       # not all at once: a minute of sound is 20 MB
            for begin, piece in filter(None, pool.map(heard, jobs[number:number + 4 * AT_A_TIME])):
                track[begin:begin + len(piece)] += piece
    return track


def finished(track: np.ndarray, fade: float = 0.0) -> np.ndarray:
    """A little louder when it is quiet, no clipped peaks, no click at the ends."""
    loud = sound_files.loudness(track)
    if loud > -60:
        track = track * 10 ** (min(MOST_LIFT, max(0.0, AIM - loud)) / 20)
    track = sound_files.held(track)
    size = min(len(track) // 2, max(int(fade * RATE), RATE // 50))
    ramp = np.linspace(0, 1, size)[:, None]
    track[:size] *= ramp
    track[len(track) - size:] *= ramp[::-1]
    return track


def beside(clip: str | Path) -> tuple[Path, Path]:
    """The sound of a clip without music, and the music of its game."""
    clip = Path(clip)
    return clip.with_suffix(".game.ogg"), clip.with_suffix(".music.ogg")


def write(frames_dir: str | Path, clip: str | Path, seconds: float, *, music: bool,
          fade: float, ffmpeg: str | Path) -> Path | None:
    """The track of this film, or None when nothing is known of its sound.

    The files for a trailer are left beside the clip. `music` = the game's own music belongs
    into the track; without it the caller lays something else under the film.
    """
    own, song = beside(clip)
    for old in (own, song):
        old.unlink(missing_ok=True)
    log = log_of(frames_dir)
    assets = Path(str((log or {}).get("assets") or ""))
    if not log or not (log or {}).get("assets") or not assets.is_dir():
        return None
    ffmpeg = Path(ffmpeg)
    raw = mix(log, assets, seconds, wanted=lambda kind: kind != "music", ffmpeg=ffmpeg)
    sound_files.write(finished(raw), own, ffmpeg)
    songs = [line for line in log.get("loops") or [] if line.get("kind") == "music"]
    longest = max(songs, key=lambda line: line["keys"][-1][0] - line["keys"][0][0], default=None)
    if longest and (assets / longest["file"]).is_file():
        shutil.copyfile(assets / longest["file"], song)
    if music:
        raw = raw + mix(log, assets, seconds, wanted=lambda kind: kind == "music", ffmpeg=ffmpeg)
    track = Path(clip).with_suffix(".part.ogg")
    sound_files.write(finished(raw, fade), track, ffmpeg)
    return track


def cut(segments: Iterable[tuple[Path, float, float, float, float]], seconds: float, out: Path,
        ffmpeg: str | Path) -> Path | None:
    """The sound of the clips under a trailer. A segment: clip, second in it, start, length, loudness."""
    track, heard = np.zeros((round(seconds * RATE), 2)), False
    for clip, begin, start, length, loudness in segments:
        source = beside(clip)[0]
        if not source.is_file() or length < 0.1:
            continue
        piece = sound_files.read(source, "", begin, length, 2, Path(ffmpeg))
        size = min(RATE // 25, len(piece) // 2)
        ramp = np.linspace(0, 1, size)[:, None]
        piece[:size] *= ramp
        piece[-size:] *= ramp[::-1]
        first = round(start * RATE)
        room = track[first:first + len(piece)]
        room += piece[:len(room)] * loudness
        heard = True
    if not heard:
        return None
    sound_files.write(sound_files.held(track), out, Path(ffmpeg))
    return out
