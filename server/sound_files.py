"""Build the sounds of a game from real recordings, measure them, and say in plain words what is wrong.

A recipe (sound_bank_war, sound_bank_life, sound_bank_small) names layers: pieces of recordings, cut at the shot.
`render` puts them together the way sound designers do: pitch, equaliser, width, fades, a gentle
saturation and a limiter, and three versions by distance: near is full and wide, middle has less
treble and more echo, far is dull, soft at the start and mostly echo.

    prepare(pieces)                          -> cuts every piece once; each recording is read once
    render(recipe, take, distance, out, ff)  -> measures; made once, then taken from the cache
    measure(path) / faults(measures, recipe) -> numbers / sentences

Nobody has listened: loudness is measured (ITU-R BS.1770 weighting, without its gating), and the
owner chooses by ear. `make` cuts a single piece the simple way, for sounds without a recipe.
"""

from __future__ import annotations

import functools
import hashlib
import importlib
import io
import json
import os
import shutil
import struct
import subprocess
import threading
import uuid
import wave
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterable, NamedTuple

import numpy as np

import cinematic
import config

RATE = 48000                  # what nearly every sound card of a PC runs at
VERSION = 4                   # raise it when the same piece would come out differently
GOES_ON = ("music", "ambience", "loop")
LOUDEST_MOMENT = -16.0        # dB, the loudest 0.4 s of an effect without a recipe
WHOLE_PIECE = -20.0           # dB, a loop, surroundings or music without a recipe, from start to end
CEILING = 10 ** (-1.0 / 20)   # peaks stay 1 dB below full scale
MOST_LIMITING = 2.8           # a shot may lose at most two thirds of its highest peak, or its punch is gone
MOST_IN_LOOPS = 8.0           # a drop in a cave or the crack of a fire more: it must not hide the rest
MOST_IN_BEDS = 12.0           # dB, so much may a moment of surroundings or weather stand out: a knock of the microphone would startle
MOST_WIDTH = 0.9              # wider, and a speaker or an ear that hears both sides at once loses more than 3 dB
MOST_DEEP = 3.0               # dB, so much may a cannon or a blast lose on speakers that play nothing below DEEP
DEEP = 200                    # hertz
JOINT = {"loop": 1.0, "ambience": 2.0, "music": 2.0}      # seconds in which the end runs into the start
MOMENT = 0.4                  # seconds, the window of the loudest moment
DISTANCES = ("near", "middle", "far")
QUIETER = {"near": 0.0, "middle": -3.0, "far": -6.0}      # dB; sound.rs knows the same numbers
CACHE = Path(os.environ.get("DEX_SOUND_CACHE") or config.DEX_DIR / "cache" / "sounds")
MOST_CACHE = 3_000_000_000    # bytes of cuts; the oldest go first
_QUIETLY = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class SoundError(ValueError):
    """This sound cannot be used; the text says why."""


class Class(NamedTuple):
    """What is expected of a kind of sound. Shares are parts of the whole energy, 0 = no rule."""
    loud: float               # LUFS: the loudest 0.4 s, of a loop the whole
    drive: float = 1.3        # gentle saturation; 1 = none
    least: float = 0.1        # seconds
    echo: float = 0.0         # dB: so much must be left half a second after the loudest moment
    bass: float = 0.0         # share below 250 Hz
    treble: float = 0.0       # share above 1 kHz
    width: float = 0.0        # what differs between the ears against what they share
    tones: bool = False       # may sing: a voice, a spell, a horn
    big: bool = False         # keeps two channels from far away too


CLASSES: dict[str, Class] = {
    "cannon": Class(-11, 2.0, 1.8, -42, .25, .01, .08, big=True),
    "explosion": Class(-10, 2.0, 1.8, -40, .25, .005, .08, big=True),
    "launch": Class(-14, 1.6, 1.2, -45, .03, .02, .05, big=True),
    "heavy-gun": Class(-13, 1.7, 0.6, -50, .08, .03, .05, big=True),
    "burst": Class(-14, 1.6, 0.6, -55, .02, .05, .05, big=True),
    "gun": Class(-15, 1.6, 0.6, -60, .02, .05, .05, big=True),
    "impact": Class(-14, 1.7, 0.5, 0, .05, .02, .03, big=True),
    "debris": Class(-20, 1.3, 0.4, 0, 0, .03),
    "hit": Class(-20, 1.4, 0.1),
    "swing": Class(-23, 1.1, 0.1),
    "body": Class(-26, 1.1, 0.1),
    "step": Class(-30, 1.1, 0.08),
    "voice": Class(-20, 1.1, 0.15, tones=True),
    "animal": Class(-20, 1.1, 0.2, tones=True),
    "magic": Class(-18, 1.2, 0.3, tones=True),
    "fire": Class(-26, 1.0, 5.0),
    "engine": Class(-23, 1.2, 5.0, 0, .05, tones=True),
    "machine": Class(-24, 1.1, 0.2, tones=True),
    "weather": Class(-30, 1.0, 10.0, width=.1),
    "bed": Class(-34, 1.0, 12.0, width=.1, tones=True),
    "music": Class(-26, 1.0, 20.0, width=.05, tones=True),
    "menu": Class(-26, 1.0, 0.03, tones=True),
    "effect": Class(-20, 1.2, 0.1),
}
_OF_KIND = {"loop": "fire", "ambience": "bed", "music": "music", "voice": "voice", "menu": "menu"}


def class_of(recipe: dict) -> Class:
    kind = str(recipe.get("kind") or "effect")
    return CLASSES.get(str(recipe.get("class") or "")) or CLASSES[_OF_KIND.get(kind, "effect")]


# ---------------------------------------------------------------------------
# Reading recordings
# ---------------------------------------------------------------------------

def _wave_head(stream) -> tuple[bytes, int, int, int]:
    """What stands before the sound of a WAV file, its moments per second, the bytes of one moment
    and how many moments there are. Names and notes can follow the sound; they are no sound."""
    head = bytearray(stream.read(12))
    if head[:4] not in (b"RIFF", b"RF64") or head[8:12] != b"WAVE":
        raise SoundError("not a WAV file")
    rate = block = long = 0
    while True:
        name = stream.read(8)
        if len(name) < 8:
            raise SoundError("a WAV file without sound in it")
        size = struct.unpack("<I", name[4:])[0]
        if name[:4] == b"data":
            break
        if size > 50_000_000:
            raise SoundError("a WAV file with a broken header")
        body = stream.read(size + size % 2)
        if name[:4] == b"ds64":                # a file for more than 4 GB says it here
            long = struct.unpack("<Q", body[8:16])[0]
        if name[:4] == b"fmt ":
            rate, _, block = struct.unpack("<IIH", body[4:14])
            head += name + body
    if not rate or not block:
        raise SoundError("a WAV file that does not say what is in it")
    if size in (0, 0xFFFFFFFF):                # written while recording: up to the end of the file
        size = long or 1 << 62
    return bytes(head), rate, block, size // block


def _as_wave(head: bytes, data: bytes) -> bytes:
    out = bytearray(head + b"data" + struct.pack("<I", len(data)) + data)
    out[:8] = b"RIFF" + struct.pack("<I", len(out) - 8)
    return bytes(out)


class _Stored(io.RawIOBase):
    """A member that lies unpacked in its archive: jumped to instead of read from the front."""

    def __init__(self, path: Path, entry: zipfile.ZipInfo):
        super().__init__()
        self.file = open(path, "rb")
        self.file.seek(entry.header_offset)
        head = self.file.read(30)
        self.begin = entry.header_offset + 30 + sum(struct.unpack("<HH", head[26:30]))
        self.size, self.place = entry.file_size, 0

    def read(self, count: int = -1) -> bytes:
        left = max(0, self.size - self.place)
        count = left if count is None or count < 0 else min(count, left)
        self.file.seek(self.begin + self.place)
        data = self.file.read(count)
        self.place += len(data)
        return data

    def close(self) -> None:
        if not self.closed:
            self.file.close()
        super().close()


def _open(pack: Path, member: str):
    if not (member and pack.is_file() and zipfile.is_zipfile(pack)):
        return open(pack, "rb")
    archive = zipfile.ZipFile(pack)
    entry = archive.getinfo(member)
    if entry.compress_type == zipfile.ZIP_STORED and not entry.flag_bits & 1:
        archive.close()
        return _Stored(pack, entry)
    return archive.open(entry)


def _skip(stream, count: int) -> None:
    if isinstance(stream, _Stored):
        stream.place += count
        return
    while count > 0:
        got = len(stream.read(min(count, 1 << 20)))
        if not got:
            raise SoundError("the piece starts after the end of the file")
        count -= got


def _wave_piece(stream, start: float, seconds: float) -> bytes:
    """The wanted part of a WAV file as a WAV file, read without the rest."""
    head, rate, block, count = _wave_head(stream)
    first = min(int(start * rate), count)
    _skip(stream, first * block)
    data = stream.read(min(int(seconds * rate + 1), count - first) * block)
    if len(data) < block:
        raise SoundError("the piece starts after the end of the file")
    return _as_wave(head, data[:len(data) // block * block])


def _decode(data: bytes, start: float, seconds: float | None, channels: int, ffmpeg: Path, name: str = "") -> np.ndarray:
    """Any sound file as numbers between -1 and 1: one row per moment, one column per channel."""
    command = [str(ffmpeg), "-v", "error", "-hide_banner", "-i", "pipe:0"]
    command += ["-ss", f"{start:.4f}"] if start else []
    command += ["-t", f"{seconds:.4f}"] if seconds else []
    if channels == 2 and "ambix" in name.lower():   # W Y Z X: all around one point, not four loudspeakers
        command += ["-af", "pan=stereo|c0=0.7*c0+0.7*c1|c1=0.7*c0-0.7*c1"]
    command += ["-map", "0:a:0", "-ac", str(channels), "-ar", str(RATE), "-f", "f32le", "pipe:1"]
    done = subprocess.run(command, input=data, capture_output=True, timeout=300, creationflags=_QUIETLY)
    whole = len(done.stdout) // (4 * channels) * 4 * channels
    sound = np.frombuffer(done.stdout[:whole], "<f4")
    if sound.size < RATE // 50:
        raise SoundError("no sound in it: " + done.stderr.decode("utf-8", "replace")[-200:].strip())
    return np.nan_to_num(sound.reshape(-1, channels).astype(np.float64))


def read(source: Path, member: str, start: float, seconds: float | None, channels: int,
         ffmpeg: Path) -> np.ndarray:
    """A piece of a recording that lies in an archive or on its own."""
    begin = start
    try:
        with _open(source, member) as stream:
            if (member or source.name).lower().endswith(".wav") and seconds:
                data, begin = _wave_piece(stream, start, seconds), 0.0
            else:
                data = stream.read()
    except (OSError, KeyError, zipfile.BadZipFile, struct.error, RuntimeError) as exc:
        raise SoundError(f"cannot be read: {exc}") from exc
    return _decode(data, begin, seconds, channels, ffmpeg, member or source.name)


def _has_one_channel(data: bytes) -> bool:
    if data[:4] == b"OggS" and b"\x01vorbis" in data[:200]:
        return data[data.index(b"\x01vorbis") + 11] == 1
    return data[:4] == b"RIFF" and data[12:16] == b"fmt " and data[22:24] == b"\x01\0"


def heard(path: Path, ffmpeg: Path) -> np.ndarray:
    """A finished sound as both ears get it. One channel goes to both, together as loud as it was."""
    data = Path(path).read_bytes()
    if _has_one_channel(data):
        return np.repeat(_decode(data, 0.0, None, 1, ffmpeg), 2, axis=1) * np.sqrt(0.5)
    return _decode(data, 0.0, None, 2, ffmpeg)


# ---------------------------------------------------------------------------
# The cuts: every piece is read once from the slow drive and kept small
# ---------------------------------------------------------------------------

BEFORE, AFTER = 0.06, 0.30    # seconds around a piece: room to find the shot in


class Piece(NamedTuple):
    file: str                 # key of the pack in sound_data
    member: str
    start: float
    seconds: float            # 0 = up to the end

    def kept(self) -> Path:
        key = json.dumps([2, self.file, self.member, round(self.start, 4), round(self.seconds, 4)])
        return CACHE / "cuts" / (hashlib.sha256(key.encode()).hexdigest()[:24] + ".npz")


def _piece(layer: dict) -> Piece:
    return Piece(str(layer.get("file") or ""), str(layer.get("member") or ""),
                 float(layer.get("start") or 0), float(layer.get("seconds") or 0))


def pieces(recipe: dict, take: int | None = None) -> list[Piece]:
    """Everything a recipe, or one of its takes, is cut from."""
    takes = recipe.get("takes") or []
    return [_piece(layer) for one in (takes if take is None else [takes[take]]) for layer in one["layers"]]


def sources(recipe: dict, take: int | None = None) -> list[tuple[str, str]]:
    """(pack, name of the recording) of every layer, each once: for the credits."""
    return list(dict.fromkeys((piece.file, piece.member) for piece in pieces(recipe, take)))


def pack_path(file: str) -> Path:
    """Where a pack lies. Only packs whose licence allows games have a key."""
    import sound_data
    pack = sound_data.ALLOWED.get(file)
    if not pack:
        raise SoundError(f"the pack {file or '?'} is not one of those DEX may use in a game")
    return Path(config.USB_ROOT) / pack.path


def _put(part: Path, target: Path) -> None:
    try:
        part.replace(target)
    except PermissionError:                    # somebody else has just finished the same one
        part.unlink(missing_ok=True)
        if not target.is_file():
            raise


def _part(target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    return target.with_name(f"{target.stem}.{uuid.uuid4().hex[:8]}.part{target.suffix}")


def _keep(piece: Piece, sound: np.ndarray, first: float) -> None:
    peak = max(float(np.abs(sound).max()), 1e-9)
    part = _part(piece.kept())
    np.savez(part, sound=np.round(sound / peak * 32000).astype("<i2"), peak=peak, first=first, flat=_flat_tops(sound))
    _put(part, piece.kept())


def _wave_cuts(stream, wanted: list[Piece]) -> list[tuple[Piece, bytes, float]]:
    """(piece, WAV file, second in it at which the piece begins), read in one go from the front."""
    head, rate, block, count = _wave_head(stream)
    place, begin, kept, out = 0, 0, b"", []            # `kept` holds the moments begin..place
    for piece in sorted(wanted, key=lambda piece: piece.start):
        first = max(0, int((piece.start - BEFORE) * rate))
        last = min(int((piece.start + piece.seconds + AFTER) * rate), count) if piece.seconds else count
        if first >= last:
            raise SoundError("the piece starts after the end of the file")
        if first >= place:
            _skip(stream, (first - place) * block)
            place, kept = first, b""
        else:
            kept = kept[(first - begin) * block:]
        begin = first
        if last > place:
            more = stream.read(-1 if last > 1 << 50 else (last - place) * block)
            kept, place = kept + more, place + len(more) // block
        data = kept[:(last - begin) * block]
        if len(data) < block * rate // 50:
            raise SoundError("the piece starts after the end of the file")
        out.append((piece, _as_wave(head, data[:len(data) // block * block]), piece.start - first / rate))
    return out


def _cut_member(source: Path, member: str, wanted: list[Piece], ffmpeg: Path) -> None:
    try:
        with _open(source, member) as stream:
            if member.lower().endswith(".wav"):
                jobs = [(piece, data, 0.0, first) for piece, data, first in _wave_cuts(stream, wanted)]
            else:
                data = stream.read()
                jobs = [(piece, data, max(0.0, piece.start - BEFORE), min(piece.start, BEFORE)) for piece in wanted]
    except (OSError, KeyError, zipfile.BadZipFile, struct.error, RuntimeError) as exc:
        raise SoundError(f"{member}: cannot be read: {exc}") from exc

    def work(job) -> None:
        piece, data, skip, first = job
        length = piece.seconds + first + AFTER if piece.seconds else None
        _keep(piece, _decode(data, skip, length, 2, ffmpeg, member), first)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(work, jobs))


_READING = threading.Lock()


def prepare(wanted: Iterable[Piece], ffmpeg: Path | None = None) -> dict[Piece, str]:
    """Cut what is not there yet, one recording after the other because the drive is slow.
    Returns what could not be cut, and why."""
    ffmpeg, bad = _ffmpeg(ffmpeg), {}
    with _READING:
        groups: dict[tuple[str, str], list[Piece]] = defaultdict(list)
        for piece in dict.fromkeys(wanted):
            if not piece.kept().is_file():
                groups[piece.file, piece.member].append(piece)
        for (file, member), group in sorted(groups.items()):
            try:
                _cut_member(pack_path(file), member, group, ffmpeg)
            except (SoundError, OSError, subprocess.SubprocessError) as exc:
                bad.update(dict.fromkeys(group, str(exc)))
        if groups:
            _tidy()
    return bad


def _tidy() -> None:
    files = []
    for path in (CACHE / "cuts").glob("*.npz"):
        try:
            files.append((path.stat().st_mtime, path.stat().st_size, path))
        except OSError:
            pass        # another build has just finished or removed it
    total = 0
    for _, size, path in sorted(files, reverse=True):
        total += size
        if total > MOST_CACHE:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass    # somebody reads it at this moment


def _cut(piece: Piece, ffmpeg: Path) -> tuple[np.ndarray, int]:
    """The recording from a little before the piece to a little after it, and where the piece begins."""
    if not piece.kept().is_file():
        bad = prepare([piece], ffmpeg)
        if bad:
            raise SoundError(bad[piece])
    with np.load(piece.kept()) as file:
        return file["sound"] * np.float32(file["peak"] / 32000), round(float(file["first"]) * RATE)


# ---------------------------------------------------------------------------
# Tools of the sound desk
# ---------------------------------------------------------------------------

def quick(size: int) -> int:
    """The next length that is 1, 3, 5 or 9 times a power of two; others can be a hundred times slower."""
    return min(factor << max(0, (-(-size // factor) - 1).bit_length()) for factor in (1, 3, 5, 9))


def _lines(sound: np.ndarray, size: int) -> np.ndarray:
    """The spectrum. Counted with 32 bits: twice as fast, and 120 dB finer than any recording."""
    return np.fft.rfft(sound.astype("f4", copy=False), size, axis=0)


def _back(lines: np.ndarray, size: int) -> np.ndarray:
    return np.fft.irfft(lines.astype("c8", copy=False), size, axis=0)


def _shaped(sound: np.ndarray, gain, room: float = 0.1) -> np.ndarray:
    """The sound with `gain(frequencies)` applied, without a shift in time."""
    size = quick(len(sound) + int(RATE * room)) if room else len(sound)
    return _back(_lines(sound, size) * gain(np.fft.rfftfreq(size, 1 / RATE)).astype("f4")[:, None], size)[:len(sound)]


def _curve(points: Iterable[Iterable[float]], frequency: np.ndarray) -> np.ndarray:
    points = sorted((float(hertz), float(level)) for hertz, level in points)
    level = np.interp(np.log(frequency + 1), [np.log(hertz + 1) for hertz, _ in points], [level for _, level in points])
    return 10 ** (np.maximum(level, -70) / 20)


@functools.lru_cache(maxsize=64)
def _answer(points: tuple) -> np.ndarray:
    """The equaliser as an echo of a sixth of a second. Nothing of it comes before the sound itself
    (least phase), so no shot gets a ring in front of it."""
    size = 16384
    fold = np.fft.irfft(np.log(_curve(points, np.fft.rfftfreq(size, 1 / RATE))), size)
    fold[1:size // 2] *= 2
    fold[size // 2 + 1:] = 0
    answer = np.fft.irfft(np.exp(np.fft.rfft(fold)), size)[:size // 2]
    answer[size // 4:] *= np.cos(np.linspace(0, np.pi / 2, size // 4)) ** 2
    return answer.astype("f4")


def equal(sound: np.ndarray, points, goes_on: bool = False) -> np.ndarray:
    """A smooth equaliser through (hertz, dB). In a loop the end runs on into the start."""
    answer = _answer(tuple((float(hertz), float(level)) for hertz, level in points))
    before = min(len(answer), len(sound)) if goes_on else 0
    if goes_on:
        sound = np.concatenate([sound[-before:], sound])
    size, step = 32768, 32768 - len(answer)    # in blocks that fit into the memory beside the processor
    blocks = np.pad(sound.astype("f4", copy=False), ((0, -len(sound) % step), (0, 0))).T.reshape(sound.shape[1], -1, step)
    done = np.fft.irfft(np.fft.rfft(blocks, size) * np.fft.rfft(answer, size), size)
    out = np.zeros((blocks.shape[1] * step + size, sound.shape[1]), "f4")
    for number in range(blocks.shape[1]):
        out[number * step:number * step + size] += done[:, number].T
    return out[before:len(sound)]


def between(sound: np.ndarray, places: np.ndarray) -> np.ndarray:
    """The sound at places between its samples, along a smooth curve through four of them."""
    low = np.clip(places.astype(np.int64), 0, len(sound) - 1)
    part = (places - low).astype("f4")[:, None]
    a, b, c, d = (sound[np.clip(low + step, 0, len(sound) - 1)] for step in (-1, 0, 1, 2))
    return b + 0.5 * part * (c - a + part * (2 * a - 5 * b + 4 * c - d + part * (3 * (b - c) + d - a)))


def pitched(sound: np.ndarray, factor: float) -> np.ndarray:
    """Slower and lower (below 1) or faster and higher, like a tape at another speed."""
    if abs(factor - 1) < 1e-4:
        return sound
    if factor > 1.1:                           # what would be too high for the file must go first
        sound = _shaped(sound, lambda hertz: 1 / np.sqrt(1 + (hertz * factor / 21000) ** 16))
    return between(sound, np.arange(int((len(sound) - 1) / factor)) * factor)


def wide(sound: np.ndarray, width: float) -> np.ndarray:
    middle = sound.mean(axis=1, keepdims=True)
    return middle + (sound - middle) * width


def _to_one(sound: np.ndarray) -> np.ndarray:
    """The highest peak becomes 1."""
    return sound / max(float(np.abs(sound).max()), 1e-9)


def driven(sound: np.ndarray, drive: float) -> np.ndarray:
    """Gentle saturation: denser, no hard edges. Expects peaks near 1."""
    return sound if drive <= 1 else np.tanh(sound * drive) / np.tanh(drive)


def _hearing(frequency: np.ndarray) -> np.ndarray:
    """How strongly each tone counts for loudness: the K weighting of BS.1770."""
    z = np.exp(-2j * np.pi * frequency / RATE)
    out = np.ones_like(frequency, dtype=complex)
    for middle, quality, high in ((1681.974450955533, 0.7071752369554196, 3.999843853973347),
                                  (38.13547087602444, 0.5003270373238773, None)):
        k = np.tan(np.pi * middle / RATE)
        below = 1 + k / quality + k * k
        if high is not None:
            top = 10 ** (high / 20)
            half = top ** 0.4996667741545416
            b = ((top + half * k / quality + k * k) / below, 2 * (k * k - top) / below,
                 (top - half * k / quality + k * k) / below)
        else:
            b = (1.0, -2.0, 1.0)
        a = (1.0, 2 * (k * k - 1) / below, (1 - k / quality + k * k) / below)
        out *= (b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)
    return np.abs(out)


HOP = 2048                    # samples between two looks at the spectrum


def _looks(sound: np.ndarray) -> np.ndarray:
    """The power of each tone, look after look, both ears together: (time, line)."""
    window = np.sin(np.pi * (np.arange(2 * HOP) + 0.5) / (2 * HOP)).astype("f4")      # squared and overlapped it is 1
    size = max(1, -(-len(sound) // HOP)) + 1
    padded = np.pad(sound.astype("f4", copy=False), ((HOP, size * HOP - len(sound)), (0, 0)))
    out = 0.0
    for ear in padded.T:
        lines = np.fft.rfft(np.lib.stride_tricks.sliding_window_view(ear, 2 * HOP)[::HOP][:size] * window)
        out = out + (lines.real ** 2 + lines.imag ** 2)
    out[:, 1:-1] *= 2
    return out / (2 * HOP)


def _loudness_of(looks: np.ndarray, samples: int, window: float | None) -> float:
    power = looks.astype("f8") @ _weights()    # energy of about HOP samples around each look
    if window and samples > window * RATE:
        total = np.concatenate([[0.0], np.cumsum(power)])
        size = window * RATE / HOP
        begins = np.arange(0, len(power) - size, 0.25)
        ends = np.interp(begins + size, np.arange(len(total)), total) - np.interp(begins, np.arange(len(total)), total)
        mean = float(ends.max(initial=0)) / (window * RATE)
    else:
        mean = float(power.sum()) / (window * RATE if window else samples)
    return -0.691 + 10 * float(np.log10(max(mean, 1e-12)))


@functools.lru_cache(maxsize=1)
def _weights() -> np.ndarray:
    return _hearing(np.fft.rfftfreq(2 * HOP, 1 / RATE)) ** 2


def loudness(sound: np.ndarray, window: float | None = None) -> float:
    """Loudness in dB (LUFS without gating): of everything, or of the loudest `window` seconds."""
    return _loudness_of(_looks(sound), len(sound), window) if len(sound) else -120.0


LIMIT_STEP = 192              # samples, 4 ms; the limiter in sound.rs works in the same steps
LIMIT_BACK = float(np.exp(-LIMIT_STEP / (0.12 * RATE)))   # it lets go within 0.12 s


def held(sound: np.ndarray, ceiling: float = CEILING) -> np.ndarray:
    """No peak above the ceiling: turned down a few milliseconds before it comes, let go slowly."""
    peak = np.abs(sound).max(axis=1)
    if not len(peak) or peak.max() <= ceiling:
        return sound
    blocks = np.concatenate([peak, np.zeros(-len(peak) % LIMIT_STEP)]).reshape(-1, LIMIT_STEP).max(axis=1)
    need = np.pad(np.minimum(1.0, ceiling / np.maximum(blocks, 1e-9)), 1, constant_values=1.0)
    gain = np.minimum(need[1:-1], np.minimum(need[:-2], need[2:])).tolist()
    for number in range(1, len(gain)):
        gain[number] = min(gain[number], 1 - (1 - gain[number - 1]) * LIMIT_BACK)
    middle = (np.arange(len(gain)) + 0.5) * LIMIT_STEP
    return np.clip(sound * np.interp(np.arange(len(sound)), middle, gain)[:, None], -ceiling, ceiling)


def levelled(sound: np.ndarray, wanted: float, window: float | None, most: float) -> np.ndarray:
    """At this loudness with the peaks held; quieter than wanted where it would be crushed."""
    peak = max(float(np.abs(sound).max()), 1e-9)
    highest = most * CEILING / peak
    gain = min(10 ** ((wanted - loudness(sound, window)) / 20), highest)
    out = held(sound * gain)
    for _ in range(3):                          # what the limiter took is given back, within reason
        if gain * peak <= CEILING or gain >= highest * 0.999:
            break
        short = wanted - loudness(out, window)
        if short < 0.2:
            break
        gain = min(gain * 10 ** (short / 20), highest)
        out = held(sound * gain)
    return out


def _usual_peak(sound: np.ndarray) -> float:
    """The peak of an ordinary tenth of a second."""
    size = RATE // 10
    peak = np.abs(sound[:len(sound) // size * size]).max(axis=1).reshape(-1, size).max(axis=1)
    return float(np.median(peak)) if len(peak) else 0.0


def calm(sound: np.ndarray, most: float = MOST_IN_BEDS) -> np.ndarray:
    """Surroundings without sudden knocks: no moment stands out by more than `most` dB."""
    return held(sound, max(_usual_peak(sound) * 10 ** (most / 20), 1e-6))


def _faded(sound: np.ndarray, begin: float, end: float) -> np.ndarray:
    sound, first = sound.copy(), max(1, min(int(begin * RATE), len(sound)))
    last = max(1, min(int(end * RATE), len(sound)))
    sound[:first] *= np.linspace(0, 1, first)[:, None]
    sound[-last:] *= (np.cos(np.linspace(0, np.pi, last)) * 0.5 + 0.5)[:, None]
    return sound


def _without_silence(sound: np.ndarray) -> np.ndarray:
    step = RATE // 200
    blocks = np.abs(sound[:len(sound) // step * step]).max(axis=1).reshape(-1, step).max(axis=1)
    if not len(blocks) or blocks.max() <= 1e-5:
        raise SoundError("nothing but silence")
    begins = int(np.argmax(blocks > blocks.max() * 0.012))
    ends = len(blocks) - int(np.argmax(blocks[::-1] > blocks.max() * 0.0012))
    piece = sound[max(0, begins - 1) * step:max(ends + 1, begins + 6) * step]
    return _faded(piece, 0.0005, min(0.15, 0.2 * len(piece) / RATE))


def _seamless(sound: np.ndarray, joint: float) -> np.ndarray:
    """The end runs into the start, so that nobody hears where the loop begins again."""
    size = int(min(joint, len(sound) / RATE / 4) * RATE)
    body = sound[:-size].copy()
    turn = np.linspace(0, np.pi / 2, size)[:, None]
    body[:size] = body[:size] * np.sin(turn) + sound[-size:] * np.cos(turn)
    return body


def _repeated(sound: np.ndarray, size: int, joint: float) -> np.ndarray:
    """Long enough, by laying the piece after itself again and again without a seam."""
    over = int(min(joint, len(sound) / RATE / 4) * RATE)
    turn, out = np.linspace(0, np.pi / 2, over)[:, None], sound
    while len(out) < size:
        out = np.concatenate([out[:-over], out[-over:] * np.cos(turn) + sound[:over] * np.sin(turn), sound[over:]])
    return out[:size]


@functools.lru_cache(maxsize=1)
def _open_air() -> np.ndarray:
    """How open land answers a bang: a few reflections and a roll that loses its treble first.
    Calculated, for the middle and far versions of sounds that bring no recorded echo."""
    dice, time = np.random.default_rng(1868), np.arange(3 * RATE) / RATE
    out = np.zeros((len(time), 2))
    for low, high, falls, part in ((30, 160, 0.75, 1.0), (160, 700, 0.55, 0.8), (700, 2600, 0.30, 0.35)):
        noise = _shaped(dice.normal(0, 1, out.shape), lambda hertz, low=low, high=high: 1 / np.sqrt(
            (1 + (low / np.maximum(hertz, 1)) ** 6) * (1 + (hertz / high) ** 6)))
        out += part * noise / noise.std() * (np.exp(-time / falls) * np.minimum(1, time / 0.06))[:, None]
    size = RATE // 20
    for at in (0.07, 0.16, 0.29, 0.47, 0.71):
        begin = int(at * RATE)
        out[begin:begin + size] *= 1 + 1.6 * np.hanning(size)[:, None] * dice.uniform(0.6, 1.0, 2)
    return _faded(out / np.sqrt((out ** 2).sum(axis=0)), 0.002, 1.0).astype("f4")


@functools.lru_cache(maxsize=6)
def _open_air_lines(size: int) -> np.ndarray:
    return _lines(_open_air()[:size], size)


def _echo_of(sound: np.ndarray, goes_on: bool) -> np.ndarray:
    """Only the echo of this sound in the open."""
    longer = len(sound) + len(_open_air())
    size = len(sound) if goes_on else quick(longer)
    out = _back(_lines(sound.mean(axis=1, keepdims=True), size) * _open_air_lines(size), size)
    return out if goes_on else out[:longer]


# ---------------------------------------------------------------------------
# A recipe becomes a sound
# ---------------------------------------------------------------------------

class _Way(NamedTuple):
    """How a sound changes on its way to the ear."""
    parts: dict               # dB for each part
    air: tuple                # equaliser
    soft: float               # seconds in which it begins
    echo: float               # dB, the calculated echo against the sound itself


_WAYS = {
    "near": _Way({}, (), 0.0, -99.0),
    "middle": _Way({"crack": -5, "debris": -5, "bass": -1, "tail": 6},
                   ((20, -6), (60, -3), (150, 0), (1500, -3), (5000, -9), (14000, -18)), 0.003, -13.0),
    "far": _Way({"crack": -20, "debris": -14, "body": -5, "whole": -5, "tail": 12},
                ((20, -14), (50, -7), (100, 0), (260, -1), (900, -9), (2500, -23), (8000, -46)), 0.035, 0.0),
}


def _name_of(distance: str | int) -> str:
    return DISTANCES[distance] if isinstance(distance, int) else str(distance or "near")


def _shot(sound: np.ndarray, first: int, layer: dict) -> int:
    """Where the piece begins: at the shot itself when it is clearly there, else as written."""
    if layer.get("part") not in ("crack", "body") or layer.get("exact"):
        return first
    low = max(0, first - int(0.04 * RATE))
    peak = np.abs(sound[low:first + RATE // 4]).max(axis=1)
    if not len(peak) or not peak.max():
        return first
    jump, before = int(np.argmax(peak > 0.12 * peak.max())), RATE // 500
    if jump < before or peak[max(0, jump - RATE // 50):jump - before + 1].max() > 0.08 * peak.max():
        return first
    return low + jump - before


@functools.lru_cache(maxsize=48)
def _worked(layer: str, goes_on: str, size: int, ffmpeg: Path) -> np.ndarray:
    """One layer, cut, pitched, shaped and faded; the same for all three distances."""
    layer = json.loads(layer)
    part, piece = str(layer.get("part") or "whole"), _piece(layer)
    raw, first = _cut(piece, ffmpeg)
    if not goes_on:
        first = _shot(raw, first, layer)
    sound = raw[first:first + int(piece.seconds * RATE)] if piece.seconds else raw[first:]
    sound = _to_one(pitched(sound, float(layer.get("pitch") or 1)))
    if layer.get("eq"):
        sound = _to_one(equal(sound, layer["eq"]))
    if part == "tail":                         # only the echo: the shot in it is turned down
        soft = min(len(sound), int(0.09 * RATE))
        sound = _to_one(np.concatenate([sound[:soft] * (np.linspace(0, 1, soft) ** 2)[:, None], sound[soft:]]))
    sound = wide(sound, float(layer.get("width", 1.0)))
    if layer.get("pan"):                       # -1 left to 1 right
        turn = (max(-1.0, min(1.0, float(layer["pan"]))) + 1) * np.pi / 4
        sound = sound * (np.cos(turn) * np.sqrt(2), np.sin(turn) * np.sqrt(2))
    if goes_on and not layer.get("delay"):
        sound = _repeated(sound, size, JOINT[goes_on])
    else:
        slow, fade = part in ("tail", "debris") or goes_on, layer.get("fade")
        sound = _faded(sound, float(layer.get("rise") or (0.04 if slow else 0.002)),
                       0.3 * len(sound) / RATE if fade is None else float(fade))
    return sound.astype("f4")


def built(recipe: dict, take: int, distance: str | int = "near", ffmpeg: Path | None = None) -> np.ndarray:
    """This take as numbers: all layers, saturated, on its way to the ear, at its loudness."""
    distance, ffmpeg, rules = _name_of(distance), _ffmpeg(ffmpeg), class_of(recipe)
    kind, layers = str(recipe.get("kind") or "effect"), recipe["takes"][take]["layers"]
    if not layers:
        raise SoundError("a take without layers")
    goes_on, way, size = kind in GOES_ON, _WAYS[distance], 0
    if goes_on:
        size = max((min(len(_cut(piece, ffmpeg)[0]) / RATE, piece.seconds or 1e9) / float(layer.get("pitch") or 1)
                    for layer in layers if not layer.get("delay") for piece in [_piece(layer)]), default=0)
        if size < 1.5:
            raise SoundError("too short for a loop")
        size = int(size * RATE)
    done = [(_worked(json.dumps(layer, sort_keys=True), kind if goes_on else "", size, ffmpeg),
             int(float(layer.get("delay") or 0) * RATE),
             10 ** ((float(layer.get("db") or 0) + way.parts.get(str(layer.get("part") or "whole"), 0)) / 20))
            for layer in layers]
    sound = np.zeros((size or max(begin + len(piece) for piece, begin, _ in done), 2), "f4")
    for piece, begin, gain in done:
        room = sound[begin:begin + len(piece)]
        room += piece[:len(room)] * np.float32(gain)
    if goes_on:
        sound = _seamless(sound, JOINT[kind])
    sound = driven(_to_one(sound), float(recipe.get("drive") or rules.drive))
    if distance != "near":
        sound = _away(sound, way, goes_on, any(layer.get("part") == "tail" for layer in layers))
    if not goes_on:
        sound = _without_silence(sound)
    if (distance != "near" and not rules.big and kind not in ("ambience", "music")) or _width(sound) < 0.01:
        sound = sound.mean(axis=1, keepdims=True)       # a small thing from afar is one point
    if _width(sound) > MOST_WIDTH:
        sound = wide(sound, MOST_WIDTH / _width(sound))
    if _is_even(recipe):
        sound = calm(sound)
    loud = float(recipe["loud"]) if recipe.get("loud") is not None else rules.loud
    return levelled(sound, loud + QUIETER[distance], None if goes_on else MOMENT,
                    MOST_IN_LOOPS if goes_on else MOST_LIMITING)


def _is_even(recipe: dict) -> bool:
    """Surroundings and weather go on evenly."""
    return str(recipe.get("class")) in ("bed", "weather") and str(recipe.get("kind")) in GOES_ON


def _away(sound: np.ndarray, way: _Way, goes_on: bool, has_echo: bool) -> np.ndarray:
    """The air takes the treble, the start gets soft, the echo of the land comes along."""
    sound = equal(sound, way.air, goes_on)
    if not goes_on:
        soft = max(1, int(way.soft * RATE))
        sound[:soft] *= (np.linspace(0, 1, len(sound[:soft])) ** 2)[:, None]
    echo = _echo_of(sound, goes_on)
    part = way.echo - (6 if has_echo else 0) + loudness(sound, MOMENT) - loudness(echo, MOMENT)
    echo *= 10 ** (part / 20)                  # beside a recorded echo the calculated one only helps
    echo[:len(sound)] += sound
    return echo


def recipe_named(name: str) -> dict | None:
    """A recipe of the banks by its name, "tank-shot" or "tank-shot/heavy"."""
    for bank in ("sound_bank_war", "sound_bank_life", "sound_bank_small"):
        try:
            found = importlib.import_module(bank).RECIPES.get(name)
        except ImportError:
            continue
        if found:
            return found
    return None


def key_of(recipe: dict, take: int, distance: str | int = "near") -> str:
    """Everything that decides how it comes out: the same key is the same sound."""
    parts = [VERSION, recipe["takes"][take]["layers"], _name_of(distance), class_of(recipe),
             *(recipe.get(name) for name in ("kind", "loud", "drive"))]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:24]


def made(recipe: dict, take: int, distance: str | int = "near", ffmpeg: Path | None = None) -> tuple[Path, Path]:
    """The finished sound and what was measured, both in DEX's own store: whoever changes a game can make sure of them first."""
    kept = CACHE / "made" / (key_of(recipe, take, distance) + ".ogg")
    notes = kept.with_suffix(".json")
    if not (kept.is_file() and notes.is_file()):
        ffmpeg = _ffmpeg(ffmpeg)
        sound = built(recipe, take, distance, ffmpeg)
        write(sound, kept, ffmpeg)
        part = _part(notes)
        part.write_text(json.dumps({**measured(sound), "distance": _name_of(distance),
                                    "source_clipped": _clipped_layers(recipe, take, ffmpeg)}), encoding="utf-8")
        _put(part, notes)
    return kept, notes


def render(recipe: dict, take: int, distance: str | int, out: Path, ffmpeg: Path | None = None) -> dict:
    """Write this take for this distance and say what was measured. Made once, then copied."""
    (kept, notes), out = made(recipe, take, distance, ffmpeg), Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(kept, out)
    return json.loads(notes.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Measuring
# ---------------------------------------------------------------------------

BANDS = ((20, 80), (80, 250), (250, 1000), (1000, 4000), (4000, 16000))


def _width(sound: np.ndarray) -> float:
    """What differs between the ears against what they share: 0 = one point, 1 = two different sounds."""
    if sound.shape[1] < 2:
        return 0.0
    middle, side = sound[:, 0] + sound[:, 1], sound[:, 0] - sound[:, 1]
    return float(np.sqrt((side ** 2).mean() / max((middle ** 2).mean(), 1e-12)))


def _flat_tops(sound: np.ndarray) -> int:
    """How often the wave runs into its ceiling and stays flat for four samples or longer. A deep
    tone is flat on top too, but bends into it slowly."""
    count = 0
    for wave_line in sound.T:
        top = np.abs(wave_line).max()
        if top < 1e-6:
            continue
        steps = np.abs(np.diff(wave_line, prepend=0, append=0))
        flat = (np.abs(wave_line[1:]) > 0.9 * top) & (steps[1:-1] < 0.0006 * top)
        edges = np.flatnonzero(np.diff(np.concatenate([[0], flat.astype(np.int8), [0]])))
        begins, ends = edges[::2], edges[1::2]
        count += int(((ends - begins >= 3) & (np.maximum(steps[begins], steps[ends + 1]) > 0.012 * top)).sum())
    return count


def _clipped_layers(recipe: dict, take: int, ffmpeg: Path) -> list[int]:
    """Layers (from 1) whose recording was cut off flat already."""
    out = []
    for number, piece in enumerate(pieces(recipe, take), 1):
        _cut(piece, ffmpeg)
        with np.load(piece.kept()) as file:
            if file["flat"] > 12:
                out.append(number)
    return out


def _around(values: np.ndarray, reach: int) -> np.ndarray:
    """For every line of a spectrum the lines around it."""
    padded = np.pad(values, ((0, 0), (reach, reach)), mode="edge")
    return np.lib.stride_tricks.sliding_window_view(padded, 2 * reach + 1, axis=1)


def _tones(sound: np.ndarray) -> list[dict]:
    """Steady lines: tones that stay at one pitch and stand out of everything around them."""
    mono, size = sound.mean(axis=1), 8192
    mono = np.pad(mono, (0, max(0, size - len(mono))))
    frames = np.lib.stride_tricks.sliding_window_view(mono, size)[::max(2048, len(mono) // 80)] * np.hanning(size)
    power = np.abs(np.fft.rfft(frames.astype("f4"), axis=1)).astype("f8") ** 2
    whole = power.sum(axis=1)
    power, whole = power[whole > whole.max() * 1e-4], whole[whole > whole.max() * 1e-4]
    hertz = np.fft.rfftfreq(size, 1 / RATE)
    first, last = np.searchsorted(hertz, (90, 9000))
    power = power[:, first:last]
    stands = 10 * np.log10(power / np.maximum(np.median(_around(power, 17), axis=2), 1e-20) + 1e-20)
    share = _around(power, 2).sum(axis=2) / np.maximum(whole[:, None], 1e-20)
    strong = (stands > 18) & (share > 0.10)
    often, found = strong.mean(axis=0), []
    for line in np.argsort(-often)[:40]:
        pitch = float(hertz[first + line])
        if often[line] >= 0.45 and all(abs(pitch - other["hertz"]) > 25 for other in found):
            found.append({"hertz": round(pitch), "part_of_the_time": round(float(often[line]), 2),
                          "share": round(float(share[strong[:, line], line].mean()), 2)})
    return found[:4]


def measured(sound: np.ndarray) -> dict:
    """Everything that can be said about a sound without hearing it."""
    looks, step = _looks(sound), RATE // 50
    lines, hertz = looks.sum(axis=0), np.fft.rfftfreq(2 * HOP, 1 / RATE)
    parts = [float(lines[(hertz >= low) & (hertz < high)].sum()) for low, high in BANDS]
    power = np.pad((sound.astype("f8") ** 2).mean(axis=1), (0, -len(sound) % step)).reshape(-1, step).mean(axis=1)
    level = 10 * np.log10(power + 1e-12)
    top = int(np.argmax(level))

    def left_after(seconds: float) -> float | None:
        at = top + round(seconds * 50)
        return round(float(level[at - 1:at + 2].max() - level[top]), 1) if at < len(level) else None

    return {
        "seconds": round(len(sound) / RATE, 2), "channels": sound.shape[1],
        "loudest": round(_loudness_of(looks, len(sound), MOMENT), 1),
        "whole": round(_loudness_of(looks, len(sound), None), 1),
        "without_deep": round(_loudness_of(looks * (hertz >= DEEP), len(sound), MOMENT), 1),
        "stands_out": round(20 * float(np.log10(max(float(np.abs(sound).max()), 1e-9) / max(_usual_peak(sound), 1e-9))), 1),
        "peak": round(20 * float(np.log10(max(np.abs(sound).max(), 1e-9))), 1),
        "bands": [round(part / max(sum(parts), 1e-20), 3) for part in parts], "loudest_at": round(top / 50, 2),
        "fall": {str(seconds): left_after(seconds) for seconds in (0.2, 0.5, 1.0, 2.0)},
        "width": round(_width(sound), 2), "tones": _tones(sound), "flat_tops": _flat_tops(sound),
    }


def measure(path: Path, ffmpeg: Path | None = None) -> dict:
    """The same for a file: seconds, loudest 0.4 s and whole (LUFS), peak (dB), shares of the five
    BANDS, dB left 0.2/0.5/1/2 s after the loudest moment, width, steady tones, flat tops."""
    data = Path(path).read_bytes()
    return measured(_decode(data, 0.0, None, 1 if _has_one_channel(data) else 2, _ffmpeg(ffmpeg), Path(path).name))


def faults(measures: dict, recipe: dict) -> list[str]:
    """What is wrong with this sound, in plain sentences. Empty = nothing that can be measured."""
    rules, kind, out = class_of(recipe), str(recipe.get("kind") or "effect"), []
    distance = measures.get("distance") or "near"
    near, goes_on = distance == "near", kind in GOES_ON
    seconds, bands, fall, width = (measures[name] for name in ("seconds", "bands", "fall", "width"))
    if seconds < rules.least:
        out.append(f"Too short: {seconds:g} seconds, it needs at least {rules.least:g}.")
    left = fall.get("0.5")
    if near and rules.echo and (left is None or left < rules.echo):
        out.append("No echo: half a second after the bang " + ("the sound is over." if left is None else
                   f"it has fallen by {-left:g} dB, {-rules.echo:g} is the most."))
    if sum(bands[:2]) < rules.bass:
        out.append(f"Thin: only {sum(bands[:2]):.0%} of it is bass, at least {rules.bass:.0%} belongs there.")
    if near and sum(bands[3:]) < rules.treble:
        out.append(f"Dull: only {sum(bands[3:]):.1%} of it is treble, at least {rules.treble:.1%} belongs there.")
    if width < rules.width and (near or rules.big or kind == "ambience"):
        out.append("Narrow: both ears hear the same." if width < 0.01 else
                   f"Narrow: the ears hear nearly the same (width {width:g}, at least {rules.width:g}).")
    if width > MOST_WIDTH + 0.12:
        out.append(f"Too wide ({width:g}): heard from one speaker much of it is gone.")
    if near and str(recipe.get("class")) in ("cannon", "explosion") and not recipe.get("deep"):
        lost = measures["loudest"] - measures.get("without_deep", measures["loudest"])
        if lost > MOST_DEEP + 0.2:
            out.append(f"Only a deep rumble: small speakers lose {lost:.1f} dB of it, {MOST_DEEP:g} is the most.")
    if _is_even(recipe) and measures.get("stands_out", 0) > MOST_IN_BEDS + 1.5:
        out.append(f"A sudden knock: one moment is {measures['stands_out']:.0f} dB above the usual ones.")
    for tone in measures.get("tones") or []:
        if tone["share"] >= (0.8 if rules.tones else 0.15) and kind != "music" and not recipe.get("sings"):
            out.append(f"It sings: a steady tone at {tone['hertz']} Hz carries {tone['share']:.0%} of it. "
                       "That can be heard as a beep.")
    if measures.get("flat_tops", 0) > 4:
        out.append(f"Clipped: the wave is cut off flat in {measures['flat_tops']} places.")
    out += [f"The recording of layer {number} was cut off flat already when it was made."
            for number in measures.get("source_clipped") or []]
    wanted = (float(recipe["loud"]) if recipe.get("loud") is not None else rules.loud) + QUIETER[distance]
    short = wanted - measures["whole" if goes_on else "loudest"]
    if short > 1.5:
        out.append(f"{short:.0f} dB quieter than asked for: louder would crush its peaks.")
    if near and str(recipe.get("class")) in ("cannon", "explosion", "gun", "impact", "hit") and measures["loudest_at"] > 0.5:
        out.append(f"Late: the loudest moment comes after {measures['loudest_at']:g} seconds.")
    return out


# ---------------------------------------------------------------------------
# Sounds without a recipe, and writing files
# ---------------------------------------------------------------------------

def finished(sound: np.ndarray, kind: str) -> np.ndarray:
    """A single raw piece as the game gets it."""
    sound = _shaped(sound, lambda hertz: 1 / np.sqrt(1 + (24 / np.maximum(hertz, 0.1)) ** 8))
    if kind in GOES_ON:
        if len(sound) < RATE:
            raise SoundError("too short for a loop")
        return levelled(_seamless(sound, JOINT[kind]), WHOLE_PIECE, None, MOST_IN_LOOPS)
    return levelled(_faded(_without_silence(sound), 0.002, 0.05), LOUDEST_MOMENT, MOMENT, MOST_LIMITING)


def write(sound: np.ndarray, target: Path, ffmpeg: Path) -> float:
    """Write an OGG Vorbis file and return its length in seconds."""
    part = _part(target)
    done = subprocess.run(
        [str(ffmpeg), "-v", "error", "-y", "-f", "f32le", "-ar", str(RATE), "-ac", str(sound.shape[1]),
         "-i", "pipe:0", "-map_metadata", "-1", "-c:a", "libvorbis", "-q:a", "6", str(part)],
        input=sound.astype("<f4").tobytes(), capture_output=True, timeout=300, creationflags=_QUIETLY)
    if done.returncode or not part.is_file():
        part.unlink(missing_ok=True)
        raise SoundError("cannot be written: " + done.stderr.decode("utf-8", "replace")[-200:].strip())
    _put(part, target)
    return len(sound) / RATE


def _ffmpeg(given: Path | str | None) -> Path:
    found = given or cinematic.find_ffmpeg()
    if not found:
        raise SoundError("FFmpeg is not there")
    return Path(found)


def source_of(asset: dict) -> tuple[Path, str]:
    """Where the recording of a blueprint entry lies: the archive (or the file) and the name in it."""
    place = asset.get("dex") or {}
    source = Path(config.USB_ROOT) / str(place.get("pack_id") or "")
    if not place.get("pack_id") or not source.is_file():
        raise SoundError(f"{asset.get('id')}: the pack {place.get('pack_id') or '?'} is not there")
    return source, str(place.get("member_path") or "")


def length(path: Path) -> float:
    """Seconds of an OGG or WAV file; 5 when nothing here can tell (the host only needs to know
    when the place of a voice is free again)."""
    try:
        data = Path(path).read_bytes()
        if data[:4] == b"OggS":
            page, head = data.rindex(b"OggS"), data.index(b"\x01vorbis")
            return (int.from_bytes(data[page + 6:page + 14], "little")
                    / int.from_bytes(data[head + 12:head + 16], "little"))
        with wave.open(io.BytesIO(data)) as sound:
            return sound.getnframes() / sound.getframerate()
    except (OSError, EOFError, ValueError, ZeroDivisionError, wave.Error):
        return 5.0


def is_whole(path: Path) -> bool:
    """Can a game play this file? A damaged one would end the game at the first sound: its player
    of sounds takes no broken file."""
    try:
        data = Path(path).read_bytes()
        if data[:4] == b"OggS":
            pages, at = 0, 0
            while data[at:at + 4] == b"OggS" and at + 27 <= len(data):
                lengths = data[at + 27:at + 27 + data[at + 26]]
                last, at, pages = data[at + 5] & 4, at + 27 + len(lengths) + sum(lengths), pages + 1
            return pages > 1 and at == len(data) and bool(last) and b"\x01vorbis" in data[:200]
        if data[:4] == b"RIFF":
            with wave.open(io.BytesIO(data)) as sound:
                return sound.getnframes() > 0
        return data[:3] == b"ID3" or (len(data) > 1000 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0)
    except (OSError, EOFError, ValueError, IndexError, wave.Error):
        return False


def make(source: Path, member: str, target: Path, *, kind: str, start: float = 0.0,
         seconds: float | None = None, below: float = 0.0, ffmpeg: Path | None = None) -> float:
    """Cut, level and write one single sound; returns its length in seconds. `below`: the tones above
    this many hertz go, as the air takes them away over a long distance."""
    ffmpeg = _ffmpeg(ffmpeg)
    more = JOINT[kind] if kind in GOES_ON and seconds else 0.0
    raw = read(source, member, start, seconds + more if seconds else None, 2, ffmpeg)
    if below:
        raw = _shaped(raw, lambda hertz: 1 / np.sqrt(1 + (hertz / below) ** 4))
    if _width(raw) < 0.01:                     # one microphone: one channel is all there is
        raw = raw[:, :1]
    return write(finished(raw, kind), target, ffmpeg)
