"""Cinti DEX - Bevy adapter.

Turns a blueprint into a small Rust/Bevy project and runs it: imports every cast
model by role (real size, own texture, animation clips), builds with Cargo, runs a
deterministic smoke report, captures a window screenshot and a frame sequence, and
films the running game frame by frame (a cinematic fly-through or recorded play).

The generated host (bevy_templates/) gives the window, light, sky, models, animation,
test bridge and filming. The game itself is src/game.rs, which this adapter creates
once and never replaces.

Owned files:

    Bevy/Cargo.toml
    Bevy/src/*.rs                (generated, except src/game.rs)
    Bevy/assets/models, textures, audio, dex_ground.png
    Bevy/ImportSources/
    Bevy/Builds/
    bevy-adapter.json

All projects share one folder of compiled dependencies, so Bevy itself is compiled
once and not again for every game (see `_build_cache`).
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import itertools
import json
import os
import re
import shlex
import shutil
import struct
import subprocess
import threading
import time
import zipfile
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import animal_models
import assembly
import asset_import
import bevy_look
import bevy_world
import cast_dye
import cast_flat
import cast_hair
import cast_lacks
import character_gear
import closed_files
import composition as authored_composition
import engine_capture
import film_scenes
import flags
import game_credits
import game_face
import game_tests
import glb
import movements
import night_lights
import packaging
import posters
import postures
import ready_models
import safe_write
import shelf_vendor
import sound_audition
import sound_files
import sound_finder
import systems_shelf
import table_proof
import weapon_hold
import windows_program
import wsl_util
from blender_normalizer import TEMPLATE as NORMALISE_TEMPLATE
from blender_normalizer import BlenderNormalizer, NormalisationError
import smoke_contract

# One Cargo at a time in this process: they would only wait for each other's lock.
_CARGO_LOCK = threading.Lock()

BEVY_DIR = Path("Bevy")
TEMPLATES_DIR = Path(__file__).resolve().parent / "bevy_templates"
SUPPORTED_TARGETS = {"windows", "linux"}
DEFAULT_BEVY_VERSION = "0.20.0"
SCHEMA = "cinti-dex.bevy-adapter/1"
# Host files that are written from a template of the same name.
HOST_SOURCES = ("main", "program", "actors", "bodies", "bridge", "demo", "film", "look", "moves", "parts", "life",
                "sound", "dice", "fx", "fx_spells", "land", "growth", "remember", "weather", "wind", "census", "witness", "views", "photo",
                "hud", "hud_spec", "hud_skin", "hud_paint", "hud_menu", "hud_draw",
                "hud_ground", "hud_preview", "words", "flow", "hud_settings", "settings", "pointer", "guard",
                "levels", "hud_levels", "carry_on", "first_steps", "hud_steps",
                "moment", "hud_moment", "ending", "hud_ending",
                "hud_title", "title", "title_view", "closed", "journal", "session",
                "pack", "saves", "things", "long", "hud_saved")
MODEL_KINDS = ("character", "vehicle", "building", "prop", "nature")
IMPORT_THREADS = 4
MAX_TEXTURE_SIDE = 2048
NEUTRAL_GROUND = "dex_ground.png"
SHARED_CLIPS = "*shared"
DEFAULT_CLIP_SET = "*default"
AIM_CLIP_SET = "*aim"
# Raise this when what happens to a model after Blender changes: all are then made anew.
CORRECTIONS = b"corrections/2"
FILM_KINDS = ("fly", "play")
# Pictures whose see-through parts are holes. In others that channel means something else.
_CUTOUT_NAMES = re.compile(
    r"alpha|leaf|leaves|foliage|branch|grass|fern|plant|flower|bush|ivy|vine|hedge|net|fence"
    r"|cover|wire|vazado|feather|hair|wing[-_]tex|facial", re.IGNORECASE)
# What a character moves with when the cast names no clips of its own. Every Synty
# character shares this skeleton; the normaliser retargets the clips to others.
DEFAULT_CLIPS = movements.PEOPLE
SCENE_FORMAT = "pub const SCENE_FORMAT: u32 = 8;"  # in scene.rs.tmpl: raise both together
DEFAULT_WSL_DISTRO = "dexlinux"
WSL_PATH = "/root/.cargo/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ADAPTER_WARNING = (
    "Windows and WSL-backed Linux builds, gameplay bridge, filming, clean-build "
    "verification and release gates work; macOS targets, WSLg screenshots and Linux "
    "sequence or film capture remain."
)
GENERATED_STATUS_KEYS = frozenset({
    "schema", "engine", "project_id", "product", "version", "crate_name",
    "exe_name", "project_dir", "cargo_path", "cargo_version", "rustc_version",
    "pinned_version", "installed_version", "version_match", "build_available",
    "template_kind", "prototype", "generated_at", "files", "warnings",
    "vendor",
})


class BevyError(RuntimeError):
    pass


class UnfitModel(BevyError):
    """The model was read and is broken in itself: trying it again never helps."""


def _utcnow() -> str:
    return engine_capture.utcnow()


FILM_TRIES = 2          # so often a film is begun; the second time only with what the first one has not
FILM_LOGS = 10          # so many logs of films stay
SHORTEST_TRY_SECONDS = 60       # with less time than this left no film is begun again


def _new_film_log(folder: Path, kind: str) -> Path:
    """Every run writes a log of its own, and the last ones stay: a second try once wrote over the reason why the first one broke."""
    old = sorted(folder.glob("bevy-film-*.log"), key=lambda path: path.stat().st_mtime)
    for path in old[:max(0, len(old) - FILM_LOGS + 1)]:
        with contextlib.suppress(OSError):
            path.unlink()
    stamp = f"bevy-film-{kind}-{time.strftime('%Y%m%d-%H%M%S')}"
    return next(path for more in itertools.count(1) if not (path := folder / f"{stamp}{f'-{more}' if more > 1 else ''}.log").exists())


_ENDED = re.compile(r"panicked at|Caught \w+ error|Quitting the application|memory allocation of|out of memory|DeviceLost|\bERROR\b", re.I)
_COLOURS = re.compile(r"\x1b\[[0-9;]*m")


def why_it_ended(output: str) -> str:
    """The first lines of a log that say why a game ended. What comes after them only fell down with it."""
    lines = [_COLOURS.sub("", line).strip() for line in output.splitlines()]
    said = [line + (f" {after}" if "panicked at" in line else "") for line, after in zip(lines, [*lines[1:], ""]) if _ENDED.search(line)]
    return " | ".join(line[:240] for line in list(dict.fromkeys(said))[:4])


def _patience(shots: list[dict]) -> int:
    """So many seconds a game may take to film these: a slow computer needs about one for every picture, and has to play until then."""
    return 240 + sum(shot["frames"] for shot in shots) + int(shots[-1]["from"] * 4)


def _whole_takes(folder: Path, shots: list[dict], fps: float) -> list[Path]:
    """The pieces of a film that broke off which are there from the first picture to the last."""
    def whole(number: int, row: dict, shot: dict) -> bool:
        pictures = sorted((folder / f"take-{number:02d}").glob("frame-*.png"))
        return row.get("frames") == shot["frames"] == len(pictures) and all(
            path.read_bytes()[-12:-4] == b"\0\0\0\0IEND" for path in pictures[-30:])     # the last ones may be cut off

    rows = (_load_json(folder / "film.json") or {}).get("shots") or []
    good = itertools.takewhile(lambda one: whole(one[0], *one[1]), enumerate(zip(rows, shots), 1))
    return film_scenes.split(folder, [row for _, (row, _shot) in good], fps)


def _slug(text: str, limit: int = 40) -> str:
    return engine_capture.slug(text, limit, fallback="bevy-game")


def _crate_name(text: str) -> str:
    value = re.sub(r"[^A-Za-z0-9]+", "_", (text or "").strip()).strip("_").lower()
    if not value or value[0].isdigit():
        value = "dex_" + value
    return value[:48] or "dex_game"


def _unique(name: str, used) -> str:
    """`name`, or `name-2`, `name-3`... when it is taken; remembers it when it can."""
    free, number = name, 1
    while free in used:
        number += 1
        free = f"{name}-{number}"
    if isinstance(used, set):
        used.add(free)
    return free


def _locked_engine(lock: Path) -> str:
    """The version of Bevy a Cargo.lock names, "" without one. A project from before with another
    one would compile the whole engine again."""
    found = re.search(r'name = "bevy"\s+version = "([^"]+)"',
                      lock.read_text(encoding="utf-8", errors="replace")) if lock.exists() else None
    return found.group(1) if found else ""


def _hash_file(path: Path) -> str:
    return engine_capture.hash_file(path)


def _png_bytes(width: int = 64, height: int = 64) -> bytes:
    """A plain light grey picture: the texture of a model that has none."""
    row = b"\x00" + bytes((186, 186, 182, 255)) * width

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(row * height, 9)) + chunk(b"IEND", b""))


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _load_json(path: Path) -> dict:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return document if isinstance(document, dict) else {}


def _without_pattern(tile, brightness: float = 106):
    """Sixteen tiles of a ground picture as one that does not look tiled.

    Two copies, one turned a quarter, show through each other in soft patches, and slow
    light and dark spots lie over everything. The result still repeats without a seam.
    Its brightness is brought to what this ground has in daylight (0 to 255, a sunlit field
    when nobody says): packs differ a lot in this, and snow is not as dark as grass.
    """
    import random

    from PIL import Image, ImageChops, ImageEnhance, ImageStat

    def clouds(cells: int, seed: int) -> "Image.Image":
        spots = random.Random(seed)
        small = Image.new("L", (cells, cells))
        small.putdata([spots.randrange(256) for _ in range(cells * cells)])
        wide = Image.new("L", (cells * 3, cells * 3))
        for column in range(3):
            for row in range(3):
                wide.paste(small, (column * cells, row * cells))
        return wide.resize((side * 3, side * 3), Image.BICUBIC).crop(
            (side, side, side * 2, side * 2))

    side = MAX_TEXTURE_SIDE
    part = side // 4
    tile = tile.resize((part, part), Image.LANCZOS)
    layers = []
    for picture in (tile, tile.transpose(Image.Transpose.ROTATE_90)):
        layer = Image.new("RGB", (side, side))
        for column in range(4):
            for row in range(4):
                layer.paste(picture, (column * part, row * part))
        layers.append(layer)
    patches = clouds(7, 1).point(lambda value: max(0, min(255, (value - 128) * 16 + 128)))
    ground = Image.composite(layers[0], layers[1], patches)
    shade = Image.blend(clouds(5, 2), clouds(11, 3), 0.4).point(lambda value: 190 + value // 4)
    ground = ImageEnhance.Color(ImageChops.multiply(ground, Image.merge("RGB", (shade,) * 3)))
    ground = ground.enhance(0.8)
    middle = ImageStat.Stat(ground.convert("L")).mean[0]
    return ImageEnhance.Brightness(ground).enhance(min(2.6, max(0.5, brightness / max(1, middle))))


def _png_size(data: bytes) -> tuple[int | None, int | None]:
    return engine_capture.png_size(data)


class BevyAdapter:
    # Injected seams. Tests and alternate runners must match these shapes:
    #   runner(command, cwd, log_path, timeout) -> (code, output)
    #   smoke_runner(command, cwd, log_path, timeout, env) -> (code, output)
    #   screenshot_runner(executable, path, cwd, timeout) -> (code, output)
    #   sequence_runner(executable, out_dir, cwd, count, fps, timeout) -> ...
    #   film_runner(command, cwd, log_path, timeout) -> (code, output)
    #   wsl_runner(command, cwd, log_path, timeout) -> (code, output)
    def __init__(self, cargo_path: str | Path | None = None,
                 runner: Callable[[list[str], Path, Path, int], tuple[int, str]] | None = None,
                 smoke_runner: Callable[[list[str], Path, Path, int, dict], tuple[int, str]] | None = None,
                 screenshot_runner: Callable[[Path, Path, Path, int], tuple[int, str]] | None = None,
                 sequence_runner: Callable[[Path, Path, Path, int, float, int], tuple[int, str]] | None = None,
                 normaliser: BlenderNormalizer | None = None,
                 wsl_runner: Callable[[list[str], Path, Path, int], tuple[int, str]] | None = None,
                 wsl_distro: str | None = None,
                 timeout: int = 1800,
                 film_runner: Callable[[list[str], Path, Path, int], tuple[int, str]] | None = None):
        self.cargo_path = Path(cargo_path) if cargo_path else self._detect_cargo()
        self.runner = runner or self._run_cargo
        self.smoke_runner = smoke_runner or self._run_smoke
        self.screenshot_runner = screenshot_runner or self._capture_screenshot
        self.sequence_runner = sequence_runner or self._capture_sequence
        self.film_runner = film_runner or self._run
        self.wsl_runner = wsl_runner or self._run
        self.wsl_distro = wsl_distro or os.environ.get("DEX_WSL_DISTRO") or DEFAULT_WSL_DISTRO
        self.normaliser = normaliser or BlenderNormalizer()
        self.timeout = timeout

    @staticmethod
    def _detect_cargo() -> Path | None:
        value = os.environ.get("CARGO")
        if value and Path(value).exists():
            return Path(value)
        found = shutil.which("cargo")
        return Path(found) if found else None

    @staticmethod
    def _tool_version(path: Path | None) -> str | None:
        if not path:
            return None
        try:
            result = subprocess.run([str(path), "--version"], capture_output=True,
                                    text=True, timeout=8)
            return (result.stdout or result.stderr).strip().splitlines()[0] if result.returncode == 0 else None
        except Exception:  # noqa: BLE001
            return None

    def _run(self, command: list[str], cwd: Path, log_path: Path,
             timeout: int, env: dict | None = None) -> tuple[int, str]:
        """Run a command; its log can be read while it is still running."""
        log_path.parent.mkdir(parents=True, exist_ok=True)
        code, problem = -1, ""
        with log_path.open("w", encoding="utf-8", errors="replace") as log:
            try:
                code = subprocess.run(command, cwd=str(cwd), stdout=log,
                                      stderr=subprocess.STDOUT, timeout=timeout,
                                      env={**os.environ, **(env or {})}).returncode
            except subprocess.TimeoutExpired as exc:
                problem = f"\n{exc}\n"
        output = log_path.read_text(encoding="utf-8", errors="replace") + problem
        if problem:
            log_path.write_text(output, encoding="utf-8")
        return code, output

    # -- shared compiled dependencies ---------------------------------------
    @staticmethod
    def _build_cache() -> Path | None:
        """The folder where all Bevy projects keep their compiled dependencies.

        DEX_CARGO_CACHE (or CARGO_TARGET_DIR) chooses another folder; "off" gives every
        project its own again. Only intermediate files go there: the finished game stays
        in Bevy/target/release.
        """
        chosen = (os.environ.get("DEX_CARGO_CACHE") or os.environ.get("CARGO_TARGET_DIR")
                  or "").strip()
        if chosen.lower() in ("off", "none", "0"):
            return None
        if chosen:
            return Path(chosen)
        base = os.environ.get("LOCALAPPDATA")
        return (Path(base) if base else Path.home() / ".cache") / "cinti-dex" / "bevy-build"

    def _run_cargo(self, command: list[str], cwd: Path, log_path: Path,
                   timeout: int) -> tuple[int, str]:
        env = {"CARGO_TARGET_DIR": str(cwd / "target")}
        cache = self._build_cache()
        if not cache:
            return self._run(command, cwd, log_path, timeout, env)
        cache.mkdir(parents=True, exist_ok=True)
        env["CARGO_BUILD_BUILD_DIR"] = str(cache)
        lock = cwd / "Cargo.lock"
        version = re.search(r'bevy = \{ version = "(\d+\.\d+)', (
            cwd / "Cargo.toml").read_text(encoding="utf-8"))
        known_lock = cache / f"Cargo-{version.group(1) if version else 'any'}.lock"
        for kept in (lock, known_lock):  # a crash of the PC can leave a list full of zeros
            if kept.exists() and not safe_write.whole(kept):
                kept.unlink()
        own = _locked_engine(lock)
        if known_lock.exists() and (not lock.exists() or own != _locked_engine(known_lock)):
            # The same dependency versions as the last game: nothing to compile again.
            if own:
                shutil.copyfile(lock, lock.with_name("Cargo.lock.before"))
            shutil.copyfile(known_lock, lock)
        with _CARGO_LOCK:
            self._refresh_vendored(cwd, cache)
            code, output = self._run(command, cwd, log_path, timeout, env)
            if code == 0 and lock.exists():
                safe_write.copy(lock, known_lock)
        return code, output

    @staticmethod
    def _refresh_vendored(cwd: Path, cache: Path) -> None:
        """Cargo knows vendored crates only by their place inside the project, so two
        projects look the same to it. After another project's build, mark them as new."""
        marker = cache / "last-project.txt"
        project = str(cwd.resolve())
        last = marker.read_text(encoding="utf-8") if marker.exists() else ""
        if last != project:
            for place in (cwd / "vendor", cwd / systems_shelf.PACKAGES):
                for path in place.rglob("*") if place.exists() else []:
                    if path.is_file():
                        path.touch()
            marker.write_text(project, encoding="utf-8")

    def _run_smoke(self, command: list[str], cwd: Path, log_path: Path,
                   timeout: int, env: dict) -> tuple[int, str]:
        return self._run(command, cwd, log_path, timeout, env)

    def _capture_screenshot(self, executable: Path, path: Path, cwd: Path,
                            timeout: int) -> tuple[int, str]:
        log_path = path.parent / "bevy-screenshot.log"
        try:
            result = subprocess.run(
                [str(executable), "--screenshot-out", str(path),
                 "--animation-state", "walk"],
                cwd=str(cwd), capture_output=True, text=True,
                timeout=min(timeout, 240),
            )
            output = (result.stdout or "") + (result.stderr or "")
            log_path.write_text(output, encoding="utf-8", errors="replace")
            if result.returncode != 0 or not path.exists():
                return -1, output or "Bevy did not write the screenshot"
            return 0, output
        except subprocess.TimeoutExpired as exc:
            return -1, str(exc)

    def _capture_sequence(self, executable: Path, out_dir: Path, cwd: Path,
                          count: int, fps: float,
                          timeout: int) -> tuple[int, str]:
        log_path = out_dir / "bevy-sequence.log"
        try:
            result = subprocess.run(
                [str(executable), "--sequence-out", str(out_dir),
                 "--sequence-count", str(count), "--sequence-fps", str(fps),
                 "--animation-state", "walk"],
                cwd=str(cwd), capture_output=True, text=True,
                timeout=min(timeout, 240),
            )
            output = (result.stdout or "") + (result.stderr or "")
            log_path.write_text(output, encoding="utf-8", errors="replace")
            frames = sorted(out_dir.glob("frame-*.png"))
            if result.returncode != 0 or len(frames) < 2:
                return -1, output or "Bevy did not write sequence frames"
            return 0, output
        except subprocess.TimeoutExpired as exc:
            return -1, str(exc)

    # -- WSL / Linux helpers ----------------------------------------------
    @staticmethod
    def _wsl_path(path: Path | str) -> str:
        return wsl_util.wsl_path(path)

    def _run_wsl(self, script: str, cwd: Path, log_path: Path,
                 timeout: int) -> tuple[int, str]:
        command = [
            "wsl.exe", "-d", self.wsl_distro, "--", "bash", "-lc",
            f"export HOME=/root; export PATH={WSL_PATH}; " + script,
        ]
        return self.wsl_runner(command, cwd, log_path, timeout)

    def _linux_build(self, project: dict, project_id: str, paths: dict,
                     timeout: int) -> dict:
        status = self._status_doc(paths)
        crate = status.get("crate_name") or "dex_game"
        bevy = paths["bevy_dir"]
        source = self._wsl_path(bevy)
        build_dir = f"/root/.dex/bevy/{_slug(project_id)}"
        linux_dir = bevy / "Builds" / "Linux"
        linux_dir.mkdir(parents=True, exist_ok=True)
        executable = linux_dir / crate
        target = self._wsl_path(executable)
        if closed_files.closes(bevy):
            game_face.prepare(bevy, project)        # the key of the closed file goes into the program there too
        credits, files, closed = self._files_beside(project, bevy, linux_dir, "linux")
        steps = [
            f"rm -rf {shlex.quote(build_dir)}",
            f"mkdir -p {shlex.quote(build_dir)}",
            f"cp {shlex.quote(source + '/Cargo.toml')} {shlex.quote(build_dir)}/",
            f"if [ -f {shlex.quote(source + '/Cargo.lock')} ]; then "
            f"cp {shlex.quote(source + '/Cargo.lock')} {shlex.quote(build_dir)}/; fi",
            f"if [ -f {shlex.quote(source + '/build.rs')} ]; then cp {shlex.quote(source + '/build.rs')} {shlex.quote(build_dir)}/; fi",
            f"cp -r {shlex.quote(source + '/src')} {shlex.quote(build_dir)}/src",
            f"if [ -d {shlex.quote(source + '/assets')} ]; then "
            f"cp -r {shlex.quote(source + '/assets')} {shlex.quote(build_dir)}/assets; fi",
            f"if [ -d {shlex.quote(source + '/vendor')} ]; then "
            f"cp -r {shlex.quote(source + '/vendor')} {shlex.quote(build_dir)}/vendor; fi",
            f"if [ -d {shlex.quote(source + '/' + systems_shelf.PACKAGES)} ]; then "
            f"cp -r {shlex.quote(source + '/' + systems_shelf.PACKAGES)} {shlex.quote(build_dir)}/{systems_shelf.PACKAGES}; fi",
            f"cd {shlex.quote(build_dir)} && cargo build --release",
            f"mkdir -p {shlex.quote(build_dir + '/target/release')}",
            f"cp {shlex.quote(self._wsl_path(linux_dir))}/game*.data {shlex.quote(build_dir + '/target/release/')}" if closed else
            f"if [ -d {shlex.quote(build_dir + '/assets')} ]; then "
            f"cp -r {shlex.quote(build_dir + '/assets')} "
            f"{shlex.quote(build_dir + '/target/release/assets')}; fi",
            f"mkdir -p {shlex.quote(self._wsl_path(linux_dir))}",
            f"cp {shlex.quote(build_dir + '/target/release/' + crate)} {shlex.quote(target)}",
            f"chmod +x {shlex.quote(target)}",
        ]
        log_path = bevy / "Builds" / "bevy-build-linux.log"
        started = time.time()
        code, output = self._run_wsl("; ".join(steps), bevy, log_path,
                                     timeout or self.timeout)
        duration = time.time() - started
        if code != 0 or not executable.exists():
            raise BevyError(
                f"Bevy Linux build failed in WSL (exit {code}, {duration:.1f}s): "
                + (output[-1600:] or "ELF executable not produced"))
        artifact = bevy / "Builds" / "bevy-linux.zip"
        packaging.zip_members([(executable.name, executable, True), (game_credits.FILE, credits["file"], False), *files], artifact)
        built = {
            "engine": "bevy",
            "target": "linux",
            "ok": True,
            "exe_name": crate,
            "executable_path": str(executable),
            "artifact_path": str(artifact),
            "artifact_bytes": artifact.stat().st_size,
            "artifact_sha256": _hash_file(artifact),
            "duration_seconds": round(duration, 2),
            "log_path": str(log_path),
            "wsl_distro": self.wsl_distro,
            "wsl_build_dir": build_dir,
            "output_tail": output[-2000:],
            "finished_at": _utcnow(),
            "closed": closed,
            **game_credits.noted(credits),
        }
        status["last_build"] = built
        status["builds"] = {**(status.get("builds") or {}), "linux": built}
        self._save_status(paths, status)
        return built

    def _linux_smoke(self, paths: dict, target: str,
                     timeout: int) -> dict:
        status = self._status_doc(paths)
        build = (status.get("builds") or {}).get("linux")
        if not build:
            raise BevyError("no Bevy Linux build; run build first")
        executable = Path(build.get("executable_path") or "")
        if not executable.exists():
            raise BevyError(f"Bevy Linux executable missing: {executable}")
        evidence = paths["project_dir"] / "evidence" / "bevy"
        evidence.mkdir(parents=True, exist_ok=True)
        report_path = evidence / "bevy-smoke-linux.json"
        if report_path.exists():
            report_path.unlink()
        log_path = evidence / "bevy-smoke-linux.log"
        build_dir = build.get("wsl_build_dir")
        if not build_dir:
            raise BevyError("Bevy Linux build is missing its WSL build directory")
        script = (
            f"cd {shlex.quote(build_dir)} && ./target/release/"
            f"{shlex.quote(build.get('exe_name') or 'dex_game')} "
            f"--smoke-out {shlex.quote(self._wsl_path(report_path))}"
        )
        started = time.time()
        code, output = self._run_wsl(script, paths["bevy_dir"], log_path,
                                     timeout or self.timeout)
        duration = time.time() - started
        payload = None
        if report_path.exists():
            try:
                payload = json.loads(report_path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                payload = None
        ok = bool(
            code == 0
            and payload
            and payload.get("engine") == "bevy"
            and smoke_contract.core_ok(payload)
        )
        result = {
            "engine": "bevy",
            "target": "linux",
            "ok": ok,
            "exit_code": code,
            "executable_path": str(executable),
            "report_path": str(report_path),
            "report": payload,
            "duration_seconds": round(duration, 2),
            "output_tail": output[-2000:],
            "finished_at": _utcnow(),
        }
        status["last_smoke"] = result
        status["smokes"] = {**(status.get("smokes") or {}), "linux": result}
        self._save_status(paths, status)
        if not ok:
            raise BevyError(
                f"Bevy Linux smoke failed (exit {code}): "
                + (output[-1200:] or "no report"))
        return result

    # -- project helpers ---------------------------------------------------
    def project(self, blueprint_store, project_id: str) -> dict:
        project = blueprint_store.get_project(project_id)
        engine = str(((project.get("blueprint") or {}).get("engine") or {})
                     .get("name") or project.get("engine") or "").lower()
        if engine != "bevy":
            raise ValueError(f"project engine is {engine or 'unknown'}, not bevy")
        return project

    def _paths(self, project: dict) -> dict:
        project_dir = Path(project["directory"])
        bevy_dir = project_dir / BEVY_DIR
        return {
            "project_dir": project_dir,
            "bevy_dir": bevy_dir,
            "cargo": bevy_dir / "Cargo.toml",
            **{name: bevy_dir / "src" / f"{name}.rs" for name in HOST_SOURCES},
            "scene": bevy_dir / "src" / "scene.rs",
            "shelf": bevy_dir / "src" / "shelf.rs",
            "game": bevy_dir / "src" / "game.rs",
            "texture": bevy_dir / "assets" / "dex_ground.png",
            "status": project_dir / "bevy-adapter.json",
        }

    def _render(self, name: str, values: dict) -> str:
        text = (TEMPLATES_DIR / name).read_text(encoding="utf-8")
        for key, value in values.items():
            text = text.replace("{{" + key + "}}", str(value))
        return text

    @staticmethod
    def _target_height(role: str, asset: dict | None = None) -> float:
        """Height in metres; 0 keeps the size the artist gave the model."""
        try:
            height = float((asset or {}).get("x-height") or 0.0)
        except (TypeError, ValueError):
            height = 0.0
        if height > 0.0:
            return height
        return {
            "player": 1.8, "enemy": 1.8,
            "crate": 0.8, "tree": 6.0, "banner": 2.6, "rock": 1.0,
            "ground": 0.02,
        }.get(role, 0.0)

    @staticmethod
    def _kind(asset: dict, role: str) -> str:
        """character, vehicle, building, prop or nature."""
        kind = str(asset.get("x-kind") or "").strip().lower()
        if kind in MODEL_KINDS:
            return kind
        if role in ("player", "enemy") or asset.get("x-animated"):
            return "character"
        # Synty file names say what a model is: SM_Veh_Tank_01, SM_Bld_Barracks_01.
        file_name = Path(str((asset.get("dex") or {}).get("member_path")
                             or asset.get("path") or "")).name.lower()
        for token, kind in (("_chr_", "character"), ("_veh_", "vehicle"),
                            ("_bld_", "building"), ("_env_", "nature")):
            if token in file_name:
                return kind
        return "nature" if role in ("tree", "rock") else "prop"

    @staticmethod
    def _infer_role(asset: dict) -> str:
        explicit = (asset.get("x-role") or "").strip().lower()
        if explicit:
            return explicit
        dex = asset.get("dex") or {}
        text = " ".join(str(part) for part in (
            asset.get("id"), asset.get("name"), dex.get("member_path"),
            asset.get("path"),
        ) if part).lower()
        if "soldier" in text or "ranger" in text or "player" in text:
            return "player"
        if "headsman" in text or "wolf" in text or "enemy" in text or "guard" in text:
            return "enemy"
        if "crate" in text:
            return "crate"
        if "tree" in text or "pine" in text:
            return "tree"
        if "board" in text or "banner" in text:
            return "banner"
        if "rock" in text:
            return "rock"
        if "ground" in text:
            return "ground"
        return "prop"

    @staticmethod
    def _texture_role(asset: dict) -> str:
        explicit = (asset.get("x-role") or "").strip().lower()
        if explicit == "atlas" or explicit.startswith("ground"):  # ground, ground-snow...
            return explicit
        dex = asset.get("dex") or {}
        text = " ".join(str(part) for part in (
            asset.get("id"), asset.get("name"), dex.get("member_path"),
            asset.get("path"),
        ) if part).lower()
        return "ground" if "ground" in text or "grass" in text else "atlas"

    def _asset_bytes(self, project_dir: Path, asset: dict) -> tuple[bytes, str, str]:
        return asset_import.resolve_asset_bytes(project_dir, asset, error=BevyError)

    def _materialize(self, paths: dict, asset: dict, folder: str,
                     name: str) -> tuple[Path, str]:
        """Copy an asset's source file into the project; returns the copy and its origin."""
        data, source, suffix = self._asset_bytes(paths["project_dir"], asset)
        target = paths["bevy_dir"] / "ImportSources" / folder / (name + (suffix or ".bin"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target, source

    @staticmethod
    def _rust_string(value: str) -> str:
        """A Rust string literal; JSON's own \\u escapes would not compile."""
        return json.dumps("".join(char for char in str(value) if char.isprintable()),
                          ensure_ascii=False)

    def _scene_source(self, models: list[dict], anchors: list[dict],
                      ground_texture: str, sounds: list[dict] | None = None,
                      cutouts: list[str] | None = None,
                      glows: dict[str, str] | None = None) -> str:
        """scene.rs: the cast as data. Only the first model of a role is on an anchor."""
        text = self._rust_string
        model_lines, anchor_lines = [], []
        for model in models:
            materials = ", ".join(
                f"DexMaterial {{ name: {text(part['name'])}, texture: {text(part['texture'])}, "
                f"glass: {str(part['glass']).lower()} }}" for part in model.get("materials") or ())
            clips = "None"
            if model["animations"]:
                idle, walk, run, attack = self._clip_roles(model["animations"])
                seconds = model["animation_seconds"].get(model["animations"][attack]) or 1.0
                strides = model.get("strides") or {}
                every = ", ".join(
                    f"({text(name)}, {index}, {model['animation_seconds'].get(name) or 1.0:.3f}, "
                    f"{strides.get(name) or 0.0:.2f})"
                    for index, name in enumerate(model["animations"]))
                stands = model.get("stands") or {}
                poses = ", ".join("({:.2f}, {:.2f})".format(pose.get("low") or 0.0, pose.get("hands") or 0.0)
                                  for pose in ((stands.get("clips") or {}).get(name) or {} for name in model["animations"]))
                clips = (f"Some(DexClips {{ count: {len(model['animations'])}, idle: {idle}, "
                         f"walk: {walk}, run: {run}, attack: {attack}, "
                         f"attack_seconds: {seconds:.3f},\n"
                         f"                   every: &[{every}],\n"
                         f"                   head: {stands.get('head') or 0.0:.3f}, poses: &[{poses if stands else ''}] }})")
            model_lines.append(
                f"    DexModel {{ role: {text(model['role'])}, name: {text(model['name'])}, "
                f"kind: {text(model['kind'])},\n"
                f"               height: {model['height']:.2f}, width: {model['width']:.2f}, "
                f"length: {model['length']:.2f}, animated: {str(model['animated']).lower()},\n"
                f"               path: {text(model['asset_path'])},\n"
                f"               texture: {text(model['texture'])}, far: {int(model.get('far') or 0)}, "
                f"far_points: {int(model.get('far_points') or 0)},\n"
                f"               materials: &[{materials}],\n"
                f"               look_of: {text(model.get('look_of') or model['role'])}, "
                f"used: {text(model.get('used') or '')}, map: {text(model.get('map') or '')}, "
                f"moves: {text(model.get('moves') or '')}, "
                f"armed: {str(bool(model.get('armed'))).lower()},\n"
                f"               clips: {clips} }},")
        roles = {model["role"] for model in models}
        for anchor in anchors:
            role = str(anchor.get("role") or "")
            model = role if role in roles else "prop"
            if model not in roles or role == "ground":
                continue
            x, y, z = ([float(value or 0.0) for value in anchor.get("position") or []]
                       + [0.0, 0.0, 0.0])[:3]
            anchor_lines.append(
                f"    DexAnchor {{ role: {text(role)}, name: {text(anchor.get('name') or role)}, "
                f"model: {text(model)}, position: [{x:.3f}, {y:.3f}, {z:.3f}], "
                f"yaw: {float(anchor.get('rotation_y') or 0.0):.2f}, "
                f"scale: {float(anchor.get('scale') or 1.0):.3f} }},")
        sound_lines = [
            f"    DexSound {{ name: {text(sound['name'])}, path: {text(sound['asset_path'])}, "
            f"kind: {text(sound.get('kind') or 'effect')}, level: {sound.get('level') or 1.0:.2f}, "
            f"seconds: {sound.get('seconds') or 0.0:.2f},\n"
            f"               when: {text(sound.get('when') or '')}, who: {text(sound.get('who') or '')}, "
            f"map: {text(sound.get('map') or '')}, also: {text(sound.get('also') or '')},\n"
            f"               class: {text(sound.get('class') or '')}, middle: {text(sound.get('middle') or '')}, "
            f"far: {text(sound.get('far') or '')} }},"
            for sound in sounds or []]
        surfaces = 1 + max(1, len(models))

        def block(lines: list[str]) -> str:
            return "\n" + "\n".join(lines) + "\n" if lines else ""

        return self._render("scene.rs.tmpl", {
            "models": block(model_lines),
            "sounds": block(sound_lines),
            "cutouts": ", ".join(text(path) for path in cutouts or []),
            "glows": ", ".join(f"({text(path)}, {text(glow)})" for path, glow in (glows or {}).items()),
            "anchors": block(anchor_lines),
            "ground_texture": text(ground_texture),
            # The host's own ground texture is grey: give it the colour of dry grass.
            "ground_tint": ("[0.56, 0.52, 0.36]" if ground_texture == NEUTRAL_GROUND
                            else "[1.0, 1.0, 1.0]"),
            "surfaces": surfaces,
            "textured_surfaces": surfaces,
            "animation_clips": sum(len(model["animations"]) for model in models),
            "animated_rigs": sum(1 for model in models if model["animated"]),
        })

    @staticmethod
    def _glows(textures: list[dict]) -> dict[str, str]:
        return {item["asset_path"]: item["glow"] for item in textures if item.get("glow")}

    def _scene_of_last_import(self, paths: dict) -> str:
        """scene.rs written again from what was imported, for a host that asks for more in it."""
        folder = paths["bevy_dir"]
        manifest = _load_json(folder / "ImportSources" / "import-manifest.json")
        textures = manifest.get("textures") or []
        placed = (manifest.get("composition") or {}).get("anchors")
        anchors = _load_json(folder / "assets" / "composition.json").get("anchors") if placed else []
        for model in manifest.get("models") or []:       # brought in before anybody measured how people stand
            if isinstance(model, dict) and model.get("animations") and "stands" not in model:
                model["stands"] = postures.of_file(folder / "assets" / str(model.get("asset_path") or ""))
        try:
            return self._scene_source(
                manifest.get("models") or [], anchors or [],
                next((item["asset_path"] for item in textures if item["role"] == "ground"),
                     NEUTRAL_GROUND),
                manifest.get("sounds") or [],
                [item["asset_path"] for item in textures if item.get("holes")],
                self._glows(textures))
        except (LookupError, TypeError, ValueError):
            return self._scene_source([], [], NEUTRAL_GROUND)

    @staticmethod
    def _clip_roles(names: list[str]) -> tuple[int, int, int, int]:
        """Clip numbers for idle, walk, run and attack; missing ones use the nearest."""
        def find(*tokens: str) -> int | None:
            for token in tokens:
                for index, name in enumerate(names):
                    if token in name.lower():
                        return index
            return None

        idle = find("idle")
        idle = 0 if idle is None else idle
        walk = find("walk", "run", "sprint")
        walk = idle if walk is None else walk
        run = find("run", "sprint")
        run = walk if run is None else run
        attack = find("attack", "swing", "hit")
        return idle, walk, run, idle if attack is None else attack

    @staticmethod
    def _glb_animation_seconds(path: Path) -> dict[str, float]:
        try:
            document, _ = glb.read(path)
            accessors = document.get("accessors") or []
            return {
                str(item.get("name") or f"Animation{index}"): max(
                    (float((accessors[sampler["input"]].get("max") or [0.0])[0])
                     for sampler in item.get("samplers") or []), default=0.0)
                for index, item in enumerate(document.get("animations") or [])}
        except Exception:  # noqa: BLE001
            return {}

    @staticmethod
    def _strides(path: Path, names: list[str]) -> dict[str, float | None]:
        """How fast the feet of the walk and the run go, so they do not slide in the game."""
        try:
            document, binary = glb.read(path) if names else ({}, b"")
            found = {name: movements.stride_speed(document, binary, name) or 0.0
                     for name in ("walk", "run", "sprint", "sneak") if name in names}
            if found.get("run", 0.0) < 1.2 * found.get("walk", 0.0):
                found.pop("run", None)  # nobody runs slower than he walks: measured wrongly
            return found
        except (OSError, glb.GlbError, LookupError, ValueError, struct.error):
            return {}

    @staticmethod
    def _family(asset: dict, role: str, roles: set[str]) -> str:
        """The role of which this model is another look; its own role when it is the first."""
        base = str(asset.get("x-looks-of") or "").strip().lower()
        return base if base in roles else role

    @staticmethod
    def _glb_animation_names(path: Path) -> list[str]:
        try:
            document, _ = glb.read(path)
            return [str(item.get("name") or f"Animation{index}")
                    for index, item in enumerate(document.get("animations") or [])]
        except Exception:  # noqa: BLE001
            return []

    # -- asset import / authored composition -------------------------------
    @staticmethod
    def _picture_members(pack: Path) -> dict[str, str]:
        """The pictures inside a pack, by lower-case file name without extension."""
        if pack.suffix.lower() != ".zip" or not pack.is_file():
            return {}
        try:
            with zipfile.ZipFile(pack) as archive:
                names = [name for name in archive.namelist()
                         if name.lower().endswith((".png", ".jpg", ".jpeg", ".tga"))]
        except (OSError, zipfile.BadZipFile):       # a damaged pack costs its own models, not all the others
            return {}
        found: dict[str, str] = {}
        for name in sorted(names, key=len):
            found.setdefault(Path(name).stem.lower(), name)
        return found

    @staticmethod
    def _painted_parts(pack: Path) -> dict[str, list[list[str]]]:
        """Per mesh name its surfaces as [material, texture], from the pack's MaterialList.

        A model file gives a whole tank one texture; this list knows that the tracks have
        their own.
        """
        if pack.suffix.lower() != ".zip" or not pack.is_file():
            return {}
        parts: dict[str, list[list[str]]] = {}
        try:
            with zipfile.ZipFile(pack) as archive:
                lists = [archive.read(name).decode("utf-8", "replace") for name in archive.namelist()
                         if re.search(r"materiallist[^/]*\.txt$", name, re.IGNORECASE)]
        except (OSError, zipfile.BadZipFile, zlib.error):
            return {}
        for text in lists:
            mesh = ""
            for line in text.splitlines():
                label, _, value = line.strip().partition(":")
                if label == "Mesh Name":
                    mesh = value.strip().lower()
                    parts[mesh] = []
                elif label == "Slot" and mesh:
                    slot = re.match(r"\s*(.*?)\s*(?:\(([^()]*)\))?\s*$", value)
                    parts[mesh].append([slot.group(1), slot.group(2) or ""])
        return parts

    @staticmethod
    def _save_texture(data: bytes, suffix: str, target: Path, *, ground: bool = False,
                      brightness: float = 106) -> dict:
        """Write a picture Bevy can read, at most MAX_TEXTURE_SIDE wide.

        Returns its file and whether it has holes (leaves, nets, fences).
        """
        holes = False
        try:
            from PIL import Image

            with Image.open(io.BytesIO(data)) as picture:
                alpha = picture.getchannel("A") if "A" in picture.getbands() else None
                if alpha and _CUTOUT_NAMES.search(target.name):
                    clear = sum(alpha.histogram()[:128]) / (picture.width * picture.height)
                    holes = 0.03 < clear < 0.97
                if ground:
                    picture = _without_pattern(picture.convert("RGB"), brightness)
                elif suffix not in (".png", ".jpg", ".jpeg") or max(picture.size) > MAX_TEXTURE_SIDE:
                    picture = picture.convert("RGBA" if alpha else "RGB")
                    picture.thumbnail((MAX_TEXTURE_SIDE, MAX_TEXTURE_SIDE), Image.LANCZOS)
                else:
                    picture = None
                if picture:
                    smaller = io.BytesIO()
                    picture.save(smaller, "PNG")
                    data, suffix = smaller.getvalue(), ".png"
        except (ImportError, OSError) as exc:
            if suffix not in (".png", ".jpg", ".jpeg"):
                raise BevyError(f"cannot read the texture {target.name}{suffix}: {exc}") from exc
        target = target.with_name(target.name + suffix)
        target.write_bytes(data)
        return {"asset_path": f"textures/{target.name}", "bytes": len(data), "holes": holes}

    def _import_textures(self, paths: dict, selected: list[dict],
                         errors: list[str], talk: flags.Talk | None = None) -> list[dict]:
        root = paths["bevy_dir"] / "assets" / "textures"
        textures, used = [], set()
        for asset in selected:
            if str(asset.get("type") or "").lower() != "texture":
                continue
            try:
                data, source, suffix = self._asset_bytes(paths["project_dir"], asset)
                known = asset.get("dex") or {}
                data, suffix = flags.clean(str(known.get("pack_id") or ""), str(known.get("member_path") or ""), data, suffix, talk)
                role = self._texture_role(asset)
                saved = self._save_texture(
                    data, suffix, root / _unique(_slug(asset.get("id") or "texture", 60), used),
                    ground=role.startswith("ground"),
                    brightness=float(asset.get("x-brightness") or 106))
            except BevyError as exc:
                errors.append(str(exc))
                continue
            dex = asset.get("dex") or {}
            textures.append({
                **saved,
                "asset_id": asset.get("id"),
                "role": role,
                "source": source,
                "pack_id": dex.get("pack_id"),
                "stem": Path(str(dex.get("member_path") or asset.get("path") or "")).stem.lower(),
            })
        return textures

    def sounds_away(self, assets: list[dict]) -> str:
        """Why these sounds cannot be made now, "" when they can. The drive with the recordings may be away: then a game keeps what it has.
        What can be made is made here, so the import finds it ready."""
        try:
            takes = [(*self._recipe_of(asset), asset) for asset in assets if asset.get("x-recipe")]
            sound_files.prepare([piece for recipe, take, _ in takes for piece in sound_files.pieces(recipe, take)])
            for recipe, take, asset in takes:
                for distance in str(asset.get("x-distance") or "").split() or (sound_files.DISTANCES if recipe.get("distances") else ("near",)):
                    sound_files.made(recipe, take, distance)
        except (BevyError, sound_files.SoundError, OSError, subprocess.SubprocessError) as exc:
            return str(exc) or type(exc).__name__
        return ""

    def _import_sounds(self, paths: dict, selected: list[dict],
                       warnings: list[str]) -> list[dict]:
        """Recipes are built from their recordings; other sounds the finder chose are cut and
        levelled; any other sound file is taken as it is."""
        root, used, jobs, sounds = paths["bevy_dir"] / "assets" / "audio", set(), [], []
        built: dict[str, tuple[str, dict]] = {}
        selected = sound_audition.apply(paths["project_dir"], selected)      # what the owner chose by ear
        for asset in selected:
            if str(asset.get("type") or "").lower() not in ("audio", "music", "sound"):
                continue
            own = _slug(asset.get("x-role") or asset.get("name") or "sound")
            distance = str(asset.get("x-distance") or "")
            if asset.get("x-recipe") and own in built:      # another distance of the same sound
                built[own][1]["x-distance"] += f" {distance}"
                continue
            job = (_unique(own, used), dict(asset))
            if asset.get("x-recipe"):
                job[1]["x-distance"] = distance
                built[own] = job
            jobs.append(job)
        # The drive with the recordings is slow: each one is read once, for all sounds of the game.
        pieces = []
        for _, asset in built.values():
            try:
                recipe, take = self._recipe_of(asset)
                pieces += sound_files.pieces(recipe, take)
            except BevyError:
                pass                                        # said below, with the name of the sound
        if pieces:
            sound_files.prepare(pieces)
        with ThreadPoolExecutor(max_workers=2 * IMPORT_THREADS) as pool:
            running = [pool.submit(self._import_sound, paths, asset, root, name) for name, asset in jobs]
        chosen, came = [], set()
        for (own, asset), future in zip(jobs, running):
            try:
                sounds.append(future.result())
            except (BevyError, sound_files.SoundError, OSError, subprocess.SubprocessError) as exc:
                warnings.append(f"sound left out: {exc}")
                continue
            chosen += [asset] * bool(asset.get("x-pack"))
            came |= {re.sub(r"-\d+$", "", own)} if asset.get("x-recipe") else set()
        # What goes: more takes of a version that was chosen before, and sounds of the last import that nobody wants any more. A sound
        # that could not be made now takes no file away.
        made = {Path(str(sound[key])).name for sound in sounds for key in ("asset_path", "middle", "far") if sound.get(key)}
        wanted, before = {re.sub(r"-\d+$", "", own) for own, _ in jobs}, {path.name for path in self._imported_files(paths) if path.parent == root}
        for old in root.glob("*.ogg") if came else ():
            name = re.sub(r"(-\d+)?(\.(middle|far))?$", "", old.stem)
            if old.name not in made and (name in came or name not in wanted and old.name in before):
                old.unlink(missing_ok=True)
        if chosen and sounds:
            (root / "CREDITS.txt").write_text(sound_finder.credits(chosen), encoding="utf-8")
        return sounds

    @staticmethod
    def _recipe_of(asset: dict) -> tuple[dict, int]:
        """The recipe of a sound and which of its takes this is."""
        recipe, number = asset.get("x-recipe"), asset.get("x-take")
        if not isinstance(recipe, dict):
            recipe = sound_files.recipe_named(str(recipe))
        if not recipe or not recipe.get("takes"):
            raise BevyError(f"{asset.get('id')}: there is no recipe {asset.get('x-recipe')!r}")
        if number is None:
            found = re.search(r"-(\d+)$", str(asset.get("x-role") or ""))
            number = int(found[1]) - 1 if found else 0
        if not 0 <= int(number) < len(recipe["takes"]):
            raise BevyError(f"{asset.get('id')}: the recipe has no take {number}")
        return recipe, int(number)

    def _import_sound(self, paths: dict, asset: dict, root: Path, name: str) -> dict:
        clip, seconds, more = asset.get("x-clip"), 0.0, {"class": str(asset.get("x-class") or "")}
        if asset.get("x-recipe"):
            recipe, take = self._recipe_of(asset)
            wanted = asset.get("x-distance", "").split() or (
                sound_files.DISTANCES if recipe.get("distances") else ("near",))
            files, measures = {}, {}
            for distance in wanted:
                file = f"{name}{'' if distance == 'near' else '.' + distance}.ogg"
                try:
                    measures[distance] = sound_files.render(recipe, take, distance, root / file)
                except sound_files.SoundError as exc:
                    raise sound_files.SoundError(f"{asset.get('id')}: {exc}") from exc
                files[distance] = f"audio/{file}"
            nearest = files.get("near") or next(iter(files.values()))
            source = " + ".join(member for _, member in sound_files.sources(recipe, take))
            suffix = nearest.removeprefix(f"audio/{name}")
            seconds = max(found["seconds"] for found in measures.values())
            more = {"class": str(recipe.get("class") or ""), "middle": files.get("middle", ""),
                    "far": files.get("far", ""), "measures": measures,
                    "faults": [f"{distance}: {text}" for distance, found in measures.items()
                               for text in sound_files.faults(found, recipe)]}
        elif isinstance(clip, dict):
            source, member = sound_files.source_of(asset)
            suffix, kind = ".ogg", str(asset.get("x-sound") or "effect")
            recipe = json.dumps([sound_files.VERSION, str(source), member, clip, kind], sort_keys=True)
            kept = (paths["bevy_dir"] / "ImportSources" / "audio"
                    / (hashlib.sha256(recipe.encode()).hexdigest()[:24] + suffix))
            if not kept.is_file():
                try:
                    sound_files.make(
                        source, member, kept, kind=kind, start=float(clip.get("start") or 0),
                        seconds=clip.get("seconds"), below=float(clip.get("below") or 0))
                except sound_files.SoundError as exc:
                    raise sound_files.SoundError(f"{asset.get('id')}: {exc}") from exc
            root.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(kept, root / (name + suffix))
            seconds = sound_files.length(kept)
            source = f"{source}::{member}"
        else:
            data, source, suffix = self._asset_bytes(paths["project_dir"], asset)
            if suffix not in (".wav", ".ogg", ".mp3"):
                raise BevyError(f"{asset.get('id')}: {suffix or 'this'} sound is not supported")
            root.mkdir(parents=True, exist_ok=True)
            (root / (name + suffix)).write_bytes(data)
            if not sound_files.is_whole(root / (name + suffix)):
                (root / (name + suffix)).unlink()
                raise BevyError(f"{asset.get('id')}: the sound file is damaged")
            seconds = sound_files.length(root / (name + suffix))
        return {"name": name, "asset_path": f"audio/{name}{suffix}", "asset_id": asset.get("id"),
                "source": source, "seconds": round(seconds, 3),
                **{key: str(asset.get(f"x-{key}") or "") for key in ("when", "who", "map", "also")},
                "kind": str(asset.get("x-sound") or "effect"),
                "level": float(asset.get("x-level") or 1.0), **more}

    @staticmethod
    def _clip_target(role: str, model_roles: list[str]) -> tuple[str, str]:
        """'heavy-tank_idle' belongs to the model 'heavy-tank' and is its clip 'idle'."""
        plain = role.replace("-", "_").replace(" ", "_")
        for target in sorted(model_roles, key=len, reverse=True):
            start = target.replace("-", "_").replace(" ", "_") + "_"
            if plain.startswith(start) and len(plain) > len(start):
                return target, plain[len(start):]
        if "_" not in plain:
            return "player", plain or "idle"
        # No model of that name: clips for every character that has none of its own.
        return SHARED_CLIPS, plain.rsplit("_", 1)[1]

    def _import_clips(self, paths: dict, selected: list[dict], model_roles: list[str],
                      with_defaults: bool, errors: list[str],
                      warnings: list[str]) -> dict[str, dict[str, Path]]:
        """Clip files per model role, each named after what it shows: idle, walk, run..."""
        clips: dict[str, dict[str, Path]] = {}
        for asset in selected:
            if str(asset.get("type") or "").lower() != "animation":
                continue
            target, clip = self._clip_target(str(asset.get("x-role") or "").lower(), model_roles)
            own = clips.setdefault(target, {})
            clip = _unique(_slug(clip), own)
            try:
                own[clip], _ = self._materialize(
                    paths, asset, f"animations/{_slug(target)}", clip)
            except BevyError as exc:
                errors.append(str(exc))
        for clip, pack, member, part, legs in DEFAULT_CLIPS if with_defaults else ():
            try:
                source, _ = self._materialize(
                    paths, {"dex": {"pack_id": pack, "member_path": member}, "id": clip},
                    "animations/default", clip)
                if part and legs:
                    movements.at_a_bench(source, part, legs, source)
                elif part:
                    movements.take(source, part, source)
                clips.setdefault(DEFAULT_CLIP_SET, {})[clip] = source
            except (BevyError, glb.GlbError, LookupError, struct.error) as exc:
                warnings.append(f"no default {clip} movement: {exc}")
        return clips

    def _normalise(self, source: Path, output: Path, report_path: Path, *, role: str,
                   height: float, clips: list[Path], painted: dict | None = None, flat: dict | None = None,
                   gear: dict[str, dict] | None = None, settle: bool = True,
                   as_made: bool = False, weapon: tuple[Path, str] | None = None,
                   flag: tuple[dict, flags.Banner] | None = None) -> dict:
        """Blender takes seconds per model, so an unchanged model is not done again."""
        parts = [NORMALISE_TEMPLATE.read_bytes(), CORRECTIONS, b"posters %d" % posters.VERSION, source.read_bytes(),
                 f"{role} {height} {json.dumps(painted)}{json.dumps(flat) if flat else ''}".encode()]
        for part, item in sorted((gear or {}).items()):
            parts += [f"{part} {item['texture']} {item.get('from') or ''}".encode(), item["model"].read_bytes(),
                      Path(character_gear.__file__).read_bytes()]
        if as_made:
            parts += [b"as made", Path(weapon_hold.__file__).read_bytes() if clips else b""]
        if weapon:
            parts += [weapon[1].encode(), weapon[0].read_bytes(), Path(weapon_hold.__file__).read_bytes()]
        if flag:
            parts.append(f"flag {flags.VERSION} {flag[0]} {flag[1].name}".encode())
        parts += [part for clip in clips for part in (clip.stem.encode(), clip.read_bytes())]
        key = hashlib.sha256(b"".join(hashlib.sha256(part).digest() for part in parts)).hexdigest()
        key_path = report_path.with_suffix(".key")
        if key_path.exists() and output.exists() and report_path.exists():
            known = key_path.read_text(encoding="utf-8").split()
            if known == [key, _hash_file(output)]:
                return json.loads(report_path.read_text(encoding="utf-8"))
        report = self.normaliser.normalize(source, output, role=role, target_height=height,
                                           report_path=report_path, animations=clips,
                                           **({"as_made": True} if as_made else {}), **(flat or {}))
        if settle and (report.get("base_centre") or painted):
            try:
                self._settle_model(output, report, painted or {})
            except glb.GlbError as exc:
                raise BevyError(f"Blender wrote an unreadable model: {exc}") from exc
        if gear:
            try:
                report["gear"] = character_gear.equip(
                    output, gear, height=float((report.get("dimensions") or [0, 0, height])[2]), scale=report.get("factor"))
                report.setdefault("surfaces", []).extend(
                    {"name": item["material"], "image": item["texture"], "faces": 0,
                     "pack_id": (gear.get(item["part"]) or {}).get("pack_id") or ""}
                    for item in report["gear"] if item["texture"])
            except (glb.GlbError, LookupError, struct.error) as exc:
                report.setdefault("warnings", []).append(f"no gear: {exc}")
        if as_made and clips:
            self._hang_arms(output, report)
        if weapon and clips:
            self._arm(output, weapon, report)
        if clips:
            self._add_upper_halves(output, report)
        elif flag:
            try:
                report["flag"] = flags.put_on(output, *flag)
            except (glb.GlbError, LookupError, TypeError, ValueError) as exc:
                report.setdefault("warnings", []).append(f"the flag keeps its picture: {exc}")
        elif settle and not as_made:
            report["posters"] = posters.find(output)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        key_path.write_text(f"{key} {_hash_file(output)}", encoding="utf-8")
        return report

    @staticmethod
    def _hang_arms(output: Path, report: dict) -> None:
        """Arms beside a body of real measures (see weapon_hold.hang)."""
        try:
            document, binary = glb.read(output)
            glb.write(output, document, weapon_hold.hang(document, binary))
        except weapon_hold.HoldError:                     # an animal has no arms
            pass
        except (glb.GlbError, LookupError, TypeError, ValueError, struct.error) as exc:
            report.setdefault("warnings", []).append(f"the arms stay as they were: {exc}")

    @staticmethod
    def _arm(output: Path, weapon: tuple[Path, str], report: dict) -> None:
        """Both hands on the rifle, whatever the person does (see weapon_hold)."""
        held, kind = weapon
        try:
            document, binary = glb.read(output)
            binary, place = weapon_hold.hold(document, binary, kind)
            hand = next(str(node["name"]) for node in document["nodes"]
                        if str(node.get("name") or "").lower() == "hand_r")
            # The host lets a "dex_rifle" fall when its owner does.
            binary = glb.attach(document, binary, hand, *glb.read(held), place, "dex_rifle", None)
            glb.write(output, document, binary)
            report["weapon"] = kind
        except (glb.GlbError, weapon_hold.HoldError, LookupError, StopIteration, struct.error) as exc:
            report.setdefault("warnings", []).append(f"no weapon in the hands: {exc}")

    @staticmethod
    def _add_upper_halves(output: Path, report: dict) -> None:
        """Strike and wince while walking: the legs go on (see movements.add_upper_halves)."""
        try:
            document, binary = glb.read(output)
            longer = movements.add_upper_halves(
                document, binary, {"attack": "attack-walking", "hit": "hit-walking"})
            if longer:
                glb.write(output, document, longer)
        except (glb.GlbError, LookupError, ValueError, struct.error) as exc:
            report.setdefault("warnings", []).append(f"no striking while walking: {exc}")

    @classmethod
    def _settle_model(cls, output: Path, report: dict, painted: dict) -> None:
        """Move the model onto its origin and give differently painted parts their own
        material, inside the finished GLB file."""
        document, binary = glb.read(output)
        moved = cls._centre_model(document, report)
        if cls._split_materials(document, report, painted) or moved:
            glb.write(output, document, binary)

    @staticmethod
    def _centre_model(document: dict, report: dict) -> bool:
        """Put the middle of the model's base on its origin.

        The artist's origin stays when it is a sensible one: on the ground and well inside
        the model (a tank turns around its hull, not around the middle of hull and barrel).
        Modular buildings have theirs in a corner; those are moved.
        """
        centre, size = report.get("base_centre"), report.get("dimensions")
        if not centre or not size or report.get("animation_clips"):
            return False
        shift = [0.0, 0.0, 0.0]  # glTF: x right, y up, z towards the viewer
        if abs(centre[0]) > 0.3 * size[0] or abs(centre[1]) > 0.3 * size[1]:
            shift[0], shift[2] = -centre[0], centre[1]
        if centre[2] > 0.05 or centre[2] < -0.3 * size[2]:
            shift[1] = -centre[2]
        nodes = document.get("nodes") or []
        for root in {index for scene in document.get("scenes") or []
                     for index in scene.get("nodes") or []}:
            old = nodes[root].get("translation") or [0.0, 0.0, 0.0]
            nodes[root]["translation"] = [a + b for a, b in zip(old, shift)]
        return any(shift)

    @staticmethod
    def _split_materials(document: dict, report: dict, painted: dict) -> bool:
        """Meshes the pack paints with another texture than most of the model."""
        parts = []  # (primitive, material name, texture name)
        for node in document.get("nodes") or []:
            slots = painted.get(str(node.get("name") or "").lower())
            if slots is None or "mesh" not in node:
                continue
            primitives = document["meshes"][node["mesh"]]["primitives"]
            if len(primitives) == len(slots):
                parts += [(primitive, *slot) for primitive, slot in zip(primitives, slots)]
        textures = Counter(texture for _, _, texture in parts if texture)
        if not textures:
            return False
        usual = textures.most_common(1)[0][0]
        materials = document.setdefault("materials", [])
        added: dict[str, int] = {}
        for primitive, material, texture in parts:
            glass = "glass" in material.lower()
            if not glass and texture in ("", usual):
                continue
            name = "dex:" + (f"glass {material}" if glass else texture)
            if name not in added:
                added[name] = len(materials)
                materials.append({"name": name})
                report.setdefault("surfaces", []).append(
                    {"name": name, "image": texture, "faces": 0})
            primitive["material"] = added[name]
        return bool(added)

    def _surfaces(self, paths: dict, asset: dict, report: dict, textures: list[dict],
                  pictures: dict[str, dict[str, str]],
                  talk: flags.Talk | None = None) -> tuple[str, list[dict], bool]:
        """Which texture a model wears: (main texture, other surfaces, found a real one).

        The cast's choice (x-atlas) comes first, then the picture the model file itself
        names when the pack has it, then an atlas of the same pack, then any atlas.
        """
        pack_id = str((asset.get("dex") or {}).get("pack_id") or "")
        pack = Path(pack_id) if Path(pack_id).is_absolute() else Path(asset_import.USB_ROOT) / pack_id
        def own(image: str, pack_id: str = pack_id, pack: Path = pack) -> str | None:
            """The picture a surface names, taken from the model's pack."""
            if pack_id not in pictures:
                pictures[pack_id] = self._picture_members(pack) if pack_id else {}
            stem = re.sub(r"\.\w{3,4}$", "", re.split(r"[\\\\/]", image)[-1]).lower()
            for texture in textures:
                if texture["pack_id"] == pack_id and texture["stem"] == stem:
                    return texture["asset_path"]
            member = pictures[pack_id].get(stem)
            if not stem or not member:
                return None
            data, source, suffix = self._asset_bytes(
                paths["project_dir"], {"dex": {"pack_id": pack_id, "member_path": member}})
            data, suffix = flags.clean(pack_id, member, data, suffix, talk)
            name = _slug(f"{hashlib.sha256(pack_id.encode()).hexdigest()[:6]}-{stem}", 60)
            saved = self._save_texture(
                data, suffix, paths["bevy_dir"] / "assets" / "textures" / name)
            textures.append({**saved, "asset_id": None, "role": "model", "stem": stem,
                             "source": source, "pack_id": pack_id})
            return textures[-1]["asset_path"]

        def glass(surface: dict) -> bool:
            return "glass" in str(surface.get("name") or "").lower()

        surfaces = sorted(report.get("surfaces") or [], key=lambda part: -part.get("faces", 0))
        # "dex:" parts were split off by the import: never the main surface.
        painted = [part for part in surfaces
                   if not glass(part) and not str(part.get("name")).startswith("dex:")]
        main_image = str(painted[0].get("image") or "") if painted else ""
        atlases = [texture for texture in textures if texture["role"] == "atlas"]
        chosen = next((texture["asset_path"] for texture in textures
                       if asset.get("x-atlas") and texture["asset_id"] == asset["x-atlas"]), None)
        main = (chosen or own(main_image)
                or next((texture["asset_path"] for texture in atlases
                         if texture["pack_id"] == pack_id), None)
                or next((texture["asset_path"] for texture in atlases), None))
        found = bool(main)
        if not main:
            main = "textures/dex_plain.png"
            (paths["bevy_dir"] / "assets" / main).write_bytes(_png_bytes())
        others = []
        for part in surfaces:
            image = str(part.get("image") or "")
            if glass(part):
                others.append({"name": part["name"], "texture": main, "glass": True})
            elif image and (image != main_image or part.get("pack_id")) and (texture := own(image, *(
                    (part["pack_id"], Path(asset_import.USB_ROOT) / part["pack_id"]) if part.get("pack_id") else ()))) and texture != main:
                others.append({"name": part["name"], "texture": texture, "glass": False})
        return main, others, found

    def import_assets(self, blueprint_store, project_id: str) -> dict:
        project = self.project(blueprint_store, project_id)
        paths = self._paths(project)
        document = project.get("blueprint") or {}
        if (not all(paths[name].exists() for name in ("cargo", *HOST_SOURCES))
                or bevy_look.is_other(paths["bevy_dir"], document)):
            self.generate(blueprint_store, project_id)
        selected = (document.get("assets") or {}).get("selected") or []
        assets_root = paths["bevy_dir"] / "assets"
        for folder in ("textures", "models"):
            (assets_root / folder).mkdir(parents=True, exist_ok=True)
        before = self._imported_files(paths)

        errors: list[str] = []
        warnings: list[str] = []
        used_names: set[str] = set()
        used_roles: set[str] = set()
        jobs = []
        for asset in selected:
            if str(asset.get("type") or "").lower() == "model":
                role = self._infer_role(asset)
                jobs.append({"asset": asset, "kind": self._kind(asset, role),
                             "height": self._target_height(role, asset),
                             "role": _unique(role, used_roles),
                             "name": _unique(_slug(asset.get("id") or role), used_names)})

        def moves(asset: dict) -> bool:
            return bool(asset.get("x-animated")) or asset.get("x-kind") == "character"

        talk = flags.Talk(document, [job["asset"] for job in jobs])
        textures = self._import_textures(paths, selected, errors, talk)
        sounds = self._import_sounds(paths, selected, warnings)
        clips = self._import_clips(paths, selected, [job["role"] for job in jobs],
                                   any(moves(job["asset"]) for job in jobs), errors, warnings)

        packs = {str((job["asset"].get("dex") or {}).get("pack_id") or "") for job in jobs}
        painted = {pack: self._painted_parts(Path(asset_import.USB_ROOT) / pack)
                   for pack in packs if pack}

        gear = self._import_gear(paths, jobs, clips, moves, painted, warnings)

        def normalise(job: dict) -> dict:
            asset, name = job["asset"], job["name"]
            wanted = dict(clips.get(job["role"]) or {})
            if moves(asset) and not animal_models.is_animal(asset):
                wanted = {**clips.get(DEFAULT_CLIP_SET, {}), **clips.get(SHARED_CLIPS, {}), **wanted}
                if "rifle" in gear.get(job["role"], {}):
                    wanted["attack"] = clips[AIM_CLIP_SET]["attack"]
            output = assets_root / "models" / f"{name}.glb"
            ready = ready_models.find(asset)
            source, label = (ready[0], str(ready[0])) if ready else self._materialize(paths, asset, "models", name)
            report_path = paths["bevy_dir"] / "ImportSources" / "normalisation" / f"{name}.json"
            animal = animal_models.is_animal(asset)
            if ready and not wanted:
                # It comes dressed and in its real size: nothing is done to it.
                output.write_bytes(source.read_bytes())
                report = ready_models.facts(ready[1])
            elif animal:
                report = dict(animal_models.prepare(source, asset, output, report_path,
                                                    normaliser=self.normaliser))
                picture = report.pop("picture", None)
                report["painted_by"] = f"models/{Path(picture).name}" if picture else ""
            else:
                report = self._normalise(
                    source, output, report_path,
                    role=job["role"], clips=list(wanted.values()),
                    height=0.0 if ready and not asset.get("x-height") else job["height"], flat=cast_flat.measures(asset),
                    painted={} if ready else self._own_parts(painted, asset), gear=gear.get(job["role"]),
                    as_made=bool(ready), weapon=ready_models.weapon(asset) if ready else None,
                    flag=(flags.flag_of(asset), banner) if (banner := talk.banners.get(str(asset.get("id") or job["role"]))) and not ready else None)
                if ready:
                    report["game_ready"] = True  # it keeps its own skin, hair and cloth
            names = self._glb_animation_names(output)
            size = [float(value) for value in report.get("dimensions") or [1.0, 1.0, 1.0]]
            if job["kind"] == "character" and not animal:
                size[0] = size[1] = 0.35 * size[2]  # it was measured with its arms spread
            stands = postures.of_file(output) if names else {}
            if stands and not 0.02 < stands["head"] / max(size[2], 0.01) < 8:
                # Its bones are in other units than its skin (seen: an old lady 155 metres high, a heap of splinters over the whole map).
                raise UnfitModel(f"its body does not fit its bones, moving it would be {stands['head'] / max(size[2], 0.01):.0f} times too large")
            return {
                "asset_id": asset.get("id"),
                "name": str(asset.get("name") or job["role"]),
                "role": job["role"],
                "kind": job["kind"],
                "asset_path": f"models/{name}.glb",
                "source": label,
                "bytes": output.stat().st_size,
                # Never 0: a card is thinner than that, and games divide by it.
                "width": max(round(size[0], 2), 0.01), "length": max(round(size[1], 2), 0.01),
                "height": max(round(size[2], 2), 0.01),
                "animated": bool(names),
                "animations": names,
                "animation_seconds": self._glb_animation_seconds(output),
                "strides": self._strides(output, names),
                "stands": stands,
                "look_of": self._family(asset, job["role"], used_roles),
                "used": str(asset.get("x-use") or ""),
                "map": str(asset.get("x-map") or ""),
                "moves": str(asset.get("x-moves") or "walk") if moves(asset) else "",
                "armed": "rifle" in gear.get(job["role"], {}) or report.get("weapon") == "rifle",
                "far": int(ready[1].get("far") or 0) if ready and not wanted else 0,
                "far_points": int(ready[1].get("far_points") or 0) if ready and not wanted and ready[1].get("far") else 0,
                "normalisation": report,
            }

        models: list[dict] = []
        unfit: list[str] = []
        pictures: dict[str, dict[str, str]] = {}
        with ThreadPoolExecutor(IMPORT_THREADS) as pool:
            running = [(job, pool.submit(normalise, job)) for job in jobs]
        for job, future in running:
            try:
                model = future.result()
                own = model["normalisation"].get("painted_by")
                dressed = model["normalisation"].get("game_ready")
                model["texture"], model["materials"], found = (
                    ("", [], True) if dressed else (own, [], True) if own else self._surfaces(
                        paths, job["asset"], model["normalisation"], textures, pictures, talk))
            except (BevyError, NormalisationError) as exc:
                if isinstance(exc, UnfitModel):
                    unfit.append(job["role"])
                errors.append(f"{job['asset'].get('id')}: {exc}")
                continue
            except Exception as exc:                      # noqa: BLE001 - one model never costs the others
                errors.append(f"{job['asset'].get('id')}: {type(exc).__name__}: {exc}")
                continue
            cast_dye.dress(model, job["asset"], assets_root, textures, talk)
            if not found:
                warnings.append(f"{model['role']}: no texture found, it stays plain grey")
            if moves(job["asset"]) and not model["animated"]:
                warnings.append(f"{model['role']}: no movement clips fit this model")
            posters.dress(model, assets_root, textures)
            flags.dress(model, talk.banners.get(str(job["asset"].get("id") or job["role"])), assets_root, textures)
            models.append(model)

        if jobs and errors and not models:                # the drive is gone, say: the game keeps the models it has
            raise BevyError("Bevy asset import reported issues: " + "; ".join(errors[:5]))

        composition_summary = None
        anchors: list[dict] = []
        try:
            composition_doc, source, override = authored_composition.resolve(
                paths["project_dir"])
            # The standard outpost needs its hero. Without one the host shows the whole
            # cast in rows; a scene someone arranged by hand is always used.
            if override or any(model["role"] == "player" for model in models):
                anchors = composition_doc.get("anchors") or []
            composition_path = assets_root / "composition.json"
            composition_path.write_text(json.dumps(composition_doc, indent=2) + "\n",
                                        encoding="utf-8")
            composition_summary = {
                "authored": composition_doc.get("authored"),
                "layout": composition_doc.get("layout"),
                "schema": composition_doc.get("schema"),
                "source": source,
                "override_path": str(override) if override else None,
                "anchors": len(anchors),
                "roles": sorted({a.get("role") for a in anchors if a.get("role")}),
                "path": str(composition_path),
            }
        except authored_composition.CompositionError as exc:
            errors.append(f"composition: {exc}")

        night_lights.add(textures, paths["bevy_dir"] / "assets")
        ground = next((item["asset_path"] for item in textures
                       if item["role"] == "ground"), NEUTRAL_GROUND)
        scene_source = self._scene_source(
            models, anchors, ground, sounds,
            [item["asset_path"] for item in textures if item["holes"]], self._glows(textures))
        paths["scene"].write_text(scene_source, encoding="utf-8")

        # What nobody has, or not as asked, is said here, to the planner and to the coder.
        lacks = cast_lacks.of(document) + [
            f"{job['role']}: its model could not be brought in. The nearest other one of the list plays it, or the game does without it."
            for job in jobs if job["role"] not in {model["role"] for model in models}]
        manifest_path = paths["bevy_dir"] / "ImportSources" / "import-manifest.json"
        result = {
            "lacks": lacks,
            "flags": flags.words(talk) if any(model["normalisation"].get("flag") for model in models) else "",
            "ok": not errors,
            "engine": "bevy",
            "models": models,
            "textures": textures,
            "sounds": sounds,
            "composition": composition_summary,
            "counts": {
                "models": len(models),
                "textures": len(textures),
                "sounds": len(sounds),
                "anchors": len(anchors),
                "spawned": 1 + scene_source.count("    DexAnchor {"),
            },
            "errors": errors,
            "unfit": unfit,
            "warnings": warnings,
            "scene_path": str(paths["scene"]),
            "manifest_path": str(manifest_path),
        }
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        bevy_world.prepare(paths["bevy_dir"], document)
        if not errors:
            for path in before - self._imported_files(paths):
                path.unlink(missing_ok=True)
        status = self._status_doc(paths)
        status["imported_models"] = len(models)
        status["imported_textures"] = len(textures)
        status["anchors"] = len(anchors)
        status["warnings"] = [ADAPTER_WARNING] + warnings + lacks
        status["composition"] = composition_summary
        status["last_import"] = result
        self._save_status(paths, status)
        if errors and not models:                         # what came in stays: a card without a height never costs the table
            raise BevyError("Bevy asset import reported issues: " + "; ".join(errors[:5]))
        return result

    def _import_gear(self, paths: dict, jobs: list[dict], clips: dict[str, dict[str, Path]],
                     moves: Callable[[dict], bool], painted: dict[str, dict],
                     warnings: list[str]) -> dict[str, dict]:
        """Per armed role the finished models of its helmet and rifle (see character_gear).

        A cast that brings its own attack movement keeps it, and stays without a rifle.
        """
        chosen: dict[str, dict[str, tuple[str, str]]] = {}
        painting: dict[tuple[str, str], str] = {}
        for job in jobs:
            asset = job["asset"]
            pack = str((asset.get("dex") or {}).get("pack_id") or "")
            archive = Path(asset_import.USB_ROOT) / pack
            held = asset.get("x-holds")
            if isinstance(asset.get("x-wears"), dict) and job["kind"] == "character":     # hair and face, see cast_hair
                chosen[job["role"]] = {part: (str(each["pack_id"]), str(each["member_path"])) for part, each in asset["x-wears"].items()}
                painting |= {(str(each["pack_id"]), str(each["member_path"])): str(each["texture"]) for each in asset["x-wears"].values()}
            if isinstance(held, dict) and held.get("member_path") and job["kind"] == "character" and moves(asset):
                chosen.setdefault(job["role"], {})["hand"] = (str(held.get("pack_id") or ""), str(held["member_path"]))
                painting[chosen[job["role"]]["hand"]] = str(held.get("texture") or "")
                continue
            if (job["kind"] != "character" or not moves(asset) or not pack.lower().endswith(".zip")
                    or not character_gear.is_armed(job["role"], asset) or not archive.is_file()
                    or any("attack" in clips.get(name, {}) for name in (job["role"], SHARED_CLIPS))):
                continue
            try:
                with zipfile.ZipFile(archive) as members:
                    found = character_gear.choose(job["role"], asset, members.namelist())
            except (OSError, zipfile.BadZipFile) as exc:
                warnings.append(f"{job['role']} carries nothing: {exc}")
                continue
            if found:
                chosen.setdefault(job["role"], {}).update({part: (pack, member) for part, member in found.items()})
        if not chosen:
            return {}
        folder = paths["bevy_dir"] / "ImportSources" / "gear"
        small = {item for parts in chosen.values() for part, item in parts.items() if part in cast_hair.WORN}
        worn = {job["role"]: job["asset"].get("x-wears") for job in jobs if isinstance(job["asset"].get("x-wears"), dict)}
        done: dict[tuple[str, str], dict] = {}
        gear: dict[str, dict] = {}
        try:
            if any("rifle" in parts for parts in chosen.values()):
                pack, member = character_gear.AIM_CLIP
                clips[AIM_CLIP_SET] = {"attack": self._materialize(
                    paths, {"dex": {"pack_id": pack, "member_path": member}, "id": "attack"},
                    "animations/aim", "attack")[0]}
        except (BevyError, NormalisationError) as exc:
            warnings.append(f"nobody gets helmets, rifles or swords into the hand: {exc}")
            chosen = {role: {part: item for part, item in parts.items() if part not in ("rifle", "helmet")} for role, parts in chosen.items()}
        for pack, member in sorted({item for parts in chosen.values() for item in parts.values()}):
            try:
                name = _slug(f"{hashlib.sha256(pack.encode()).hexdigest()[:6]}-{Path(member).stem}", 60)
                source, _ = self._materialize(
                    paths, {"dex": {"pack_id": pack, "member_path": member}, "id": name}, "gear", name)
                self._normalise(source, folder / f"{name}.glb", folder / f"{name}.json",
                                role="gear", height=0.0, clips=[], settle=False, flat=cast_hair.measures(pack, member) if (pack, member) in small else None)
                slots = painted.get(pack, {}).get(Path(member).stem.lower()) or [["", ""]]
                texture = Path(painting.get((pack, member), "")).stem or slots[0][1]
                done[(pack, member)] = {"model": folder / f"{name}.glb", "texture": texture, "pack_id": pack}
            except (BevyError, NormalisationError) as exc:
                warnings.append(f"nobody gets {Path(member).stem}: {exc}")
        for role, parts in chosen.items():
            gear[role] = {part: dict(done[item]) for part, item in parts.items() if item in done}
            for part, each in (worn.get(role) or {}).items():
                if part in gear[role]:                # one child smiles, the other does not: the same piece with another picture
                    gear[role][part] |= {"texture": Path(str(each.get("texture") or "")).stem or gear[role][part]["texture"], "from": each.get("from")}
            if "helmet" in gear[role]:
                gear[role]["helmet"]["texture"] = ""  # the colours of the uniform
        return gear

    @staticmethod
    def _own_parts(painted: dict[str, dict], asset: dict) -> dict:
        """The part of a pack's MaterialList that can concern this model: meshes that start
        with the same family name (SM_Veh_Tank_USA_01 -> sm_veh_tank_usa...)."""
        dex = asset.get("dex") or {}
        stem = Path(str(dex.get("member_path") or "")).stem.lower()
        family = "_".join(stem.split("_")[:3])
        return {mesh: slots for mesh, slots in (painted.get(dex.get("pack_id") or "") or {}).items()
                if mesh.startswith(family)}

    @staticmethod
    def _imported_files(paths: dict) -> set[Path]:
        """The files the last import made; the next one removes those it does not need."""
        try:
            manifest = json.loads((paths["bevy_dir"] / "ImportSources" / "import-manifest.json")
                                  .read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return set()
        # Only a sound has files for "middle" and "far"; the "far" of a model is the size from which its simple shape is good.
        return {paths["bevy_dir"] / "assets" / item[key]
                for part, keys in (("models", ("asset_path", "glow")), ("textures", ("asset_path", "glow")), ("sounds", ("asset_path", "middle", "far")))
                for item in manifest.get(part) or [] for key in keys if item.get(key)}

    # -- generation --------------------------------------------------------
    def generate(self, blueprint_store, project_id: str) -> dict:
        project = self.project(blueprint_store, project_id)
        paths = self._paths(project)
        document = project.get("blueprint") or {}
        identity = document.get("identity") or {}
        engine = document.get("engine") or {}
        product = str(identity.get("name") or project.get("name") or "DEX Game")
        crate_name = _crate_name(product)
        bevy_version = str(engine.get("version") or DEFAULT_BEVY_VERSION)
        if not re.match(r"^\d+\.\d+", bevy_version):
            bevy_version = DEFAULT_BEVY_VERSION

        for folder in (paths["main"].parent, paths["texture"].parent):
            folder.mkdir(parents=True, exist_ok=True)
        # Shelf modules chosen in Guided Create: copied into Bevy/vendor and,
        # when Bevy-compatible libraries, linked as path dependencies.
        vendor_warnings: list[str] = []
        try:
            vendored = shelf_vendor.vendor(paths["bevy_dir"], document.get("x-shelf"),
                                           bevy_version)
        except shelf_vendor.VendorError as exc:
            vendor_warnings.append(f"Shelf modules not vendored: {exc}")
            vendored = {"modules": [], "cargo_dependencies": [], "playbooks": []}
        # All projects share compiled files, and Cargo tells packages apart by name only:
        # two games called "tanks" need different package names. The exe keeps the plain one.
        place = hashlib.sha256(str(paths["bevy_dir"].resolve()).lower().encode()).hexdigest()
        cargo_text = self._render("Cargo.toml.tmpl", {
            "package_name": f"{crate_name}-{place[:8]}",
            "crate_name": crate_name,
            "bevy_version": bevy_version,
        }).rstrip("\n") + "\n"
        if vendored["cargo_dependencies"]:
            cargo_text += ("\n# Shelf modules vendored by Cinti DEX (see vendor/VENDOR.md)\n"
                           + "\n".join(vendored["cargo_dependencies"]) + "\n")
        packages = systems_shelf.cargo_lines(paths["bevy_dir"])
        paths["cargo"].write_text(cargo_text + ("\n" + packages if packages else ""), encoding="utf-8")
        real = bevy_look.is_real(document)
        for name in HOST_SOURCES:
            paths[name].write_text(bevy_look.chosen(self._render(f"{name}.rs.tmpl", {
                "product_literal": self._rust_string(product),
            }), real), encoding="utf-8")
        if SCENE_FORMAT not in _read(paths["scene"]):
            # An imported cast stays; import_assets writes this file again.
            paths["scene"].write_text(self._scene_of_last_import(paths), encoding="utf-8")
        paths["shelf"].write_text(shelf_vendor.shelf_module_source(vendored),
                                  encoding="utf-8")
        if not paths["game"].exists():
            # Owned by the coder step (or the user): created once, never replaced.
            paths["game"].write_text(self._render("game.rs.tmpl", {}), encoding="utf-8")
        shutil.copyfile(TEMPLATES_DIR / "ground.png", paths["texture"])
        game_face.prepare(paths["bevy_dir"], project)
        bevy_world.prepare(paths["bevy_dir"], document)
        (paths["bevy_dir"] / "README.md").write_text(
            f"# {product}\n\nGenerated by Cinti DEX. The game itself is src/game.rs.\n",
            encoding="utf-8")

        files = [paths[name] for name in ("cargo", *HOST_SOURCES, "scene", "shelf", "game",
                                          "texture")]
        cargo_version = self._tool_version(self.cargo_path)
        rustc_path = Path(self.cargo_path).with_name("rustc.exe") if self.cargo_path else None
        if not rustc_path or not rustc_path.exists():
            found = shutil.which("rustc")
            rustc_path = Path(found) if found else None
        rustc_version = self._tool_version(rustc_path)
        report = {
            "schema": SCHEMA,
            "engine": "bevy",
            "project_id": project_id,
            "product": product,
            "version": str(engine.get("version") or bevy_version),
            "crate_name": crate_name,
            "exe_name": f"{crate_name}.exe",
            "project_dir": str(paths["bevy_dir"]),
            "cargo_path": str(self.cargo_path) if self.cargo_path else None,
            "cargo_version": cargo_version,
            "rustc_version": rustc_version,
            "pinned_version": bevy_version,
            "installed_version": bevy_version if cargo_version else None,
            "version_match": bool(cargo_version),
            "build_available": bool(self.cargo_path),
            "template_kind": "scaffold",
            "prototype": True,
            "generated_at": _utcnow(),
            "files": [str(path) for path in files],
            "warnings": [ADAPTER_WARNING] + vendor_warnings,
            "vendor": {
                "modules": [{key: entry.get(key) for key in
                             ("id", "name", "integration", "crate", "licence", "reason",
                              "dir", "bytes", "wiring")}
                            for entry in vendored["modules"]],
                "cargo_dependencies": vendored["cargo_dependencies"],
                "playbooks": vendored["playbooks"],
            },
        }
        status_path = paths["status"]
        if status_path.exists():
            try:
                previous = json.loads(status_path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                previous = {}
            if not isinstance(previous, dict):
                previous = {}
            for key, value in previous.items():
                if key not in GENERATED_STATUS_KEYS:
                    report[key] = value
        status_path.write_text(json.dumps(report, indent=2) + "\n",
                               encoding="utf-8")
        return report

    # -- build -------------------------------------------------------------
    def _status_doc(self, paths: dict) -> dict:
        if paths["status"].exists():
            try:
                return json.loads(paths["status"].read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
        return {"schema": SCHEMA, "engine": "bevy"}

    def _save_status(self, paths: dict, status: dict) -> None:
        paths["status"].write_text(json.dumps(status, indent=2) + "\n",
                                   encoding="utf-8")

    def build(self, blueprint_store, project_id: str, target: str = "windows",
              timeout: int | None = None) -> dict:
        target = (target or "windows").lower()
        if target not in SUPPORTED_TARGETS:
            raise ValueError(f"unsupported Bevy build target: {target}")
        project = self.project(blueprint_store, project_id)
        assembly.assert_ready(project.get("blueprint"))
        paths = self._paths(project)
        if not paths["cargo"].exists():
            self.generate(blueprint_store, project_id)
        if target == "linux":
            return self._linux_build(project, project_id, paths, timeout or self.timeout)
        if not self.cargo_path:
            raise BevyError("cargo was not found; install the Rust toolchain or set CARGO")
        status = self._status_doc(paths)
        exe_name = status.get("exe_name") or f"{status.get('crate_name', 'dex_game')}.exe"
        log_path = paths["bevy_dir"] / "Builds" / "bevy-build.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        face = game_face.prepare(paths["bevy_dir"], project)
        command = [str(self.cargo_path), "build", "--release"]
        started = time.time()
        code, output = self.runner(command, paths["bevy_dir"], log_path,
                                   timeout or self.timeout)
        duration = time.time() - started
        executable = paths["bevy_dir"] / "target" / "release" / exe_name
        if code != 0 or not executable.exists():
            raise BevyError(
                f"Bevy build failed (exit {code}, {duration:.1f}s): "
                + (output[-1600:] or "executable not produced"))
        windows_program.forget_user(executable)
        assets = paths["bevy_dir"] / "assets"
        # The very file the player gets lies beside the program: every test, photo and film reads it too.
        credits, files, closed = self._files_beside(project, paths["bevy_dir"], executable.parent, target)
        artifact = paths["bevy_dir"] / "Builds" / f"bevy-{target}.zip"
        packaging.zip_members([(executable.name, executable, True), (game_credits.FILE, credits["file"], False), *files], artifact)
        built = {
            "engine": "bevy",
            "target": target,
            "ok": True,
            "exe_name": exe_name,
            "executable_path": str(executable),
            "artifact_path": str(artifact),
            "artifact_bytes": artifact.stat().st_size,
            "artifact_sha256": _hash_file(artifact),
            "duration_seconds": round(duration, 2),
            "log_path": str(log_path),
            "output_tail": output[-2000:],
            "finished_at": _utcnow(),
            "face": face,
            "needs": game_face.look_at(executable, assets, [paths["project_dir"]]),
            "closed": closed,
            **game_credits.noted(credits),
        }
        status["last_build"] = built
        status["builds"] = {**(status.get("builds") or {}), target: built}
        self._save_status(paths, status)
        return built

    def own_tests(self, folder: Path, code: dict[str, str], **more: Any) -> dict:
        """The tests the writer put into the game, without a window (game_tests)."""
        return game_tests.run(self, folder, code, **more)

    def table_proof(self, exe: Path, port: int, **more: Any) -> dict:
        """Quick rounds with the rules of a game at the table of the shelf. No window opens, but it counts as starting the game (table_proof)."""
        return table_proof.run(exe, port, **more)

    @staticmethod
    def _files_beside(project: dict, bevy_dir: Path, folder: Path, target: str) -> tuple[dict, list[tuple[str, Path, bool]], dict]:
        """Lays what the program reads beside it: (the credits, [(name in the zip, file, False)], what closed_files.write told or {}).

        A host from before (closed.rs is missing) knows only the open folder: it stays open until its host files are written anew.
        """
        assets = bevy_dir / "assets"
        shutil.rmtree(folder / "assets", ignore_errors=True)
        closes = closed_files.closes(bevy_dir) and assets.is_dir()
        if assets.is_dir() and not closes:
            shutil.copytree(assets, folder / "assets", dirs_exist_ok=True)
        credits = game_credits.write(project, "bevy", folder, target)
        if not closes:
            for path in closed_files.names(folder):
                path.unlink()
            return credits, [("assets/" + path.relative_to(assets).as_posix(), credits["swap"].get(path, path), False)
                             for path in sorted(assets.rglob("*")) if path.is_file()], {}
        told = closed_files.fresh(assets, folder, bevy_dir, credits["swap"])
        for path in credits["swap"].values():
            path.unlink(missing_ok=True)            # hud.json with the names in it: it is in the closed file now
        return credits, [*((path.name, path, False) for path in closed_files.names(folder)), *closed_files.papers(assets)], told

    def _windows_build(self, project: dict) -> tuple[dict, dict, Path]:
        paths = self._paths(project)
        status = self._status_doc(paths)
        build = (status.get("builds") or {}).get("windows") or status.get("last_build")
        if not build:
            raise BevyError("no Bevy Windows build; run build first")
        executable = Path(build.get("executable_path") or "")
        if not executable.exists():
            raise BevyError(f"Bevy executable missing: {executable}")
        return status, build, executable

    # -- smoke / screenshot ------------------------------------------------
    def smoke(self, blueprint_store, project_id: str, target: str = "windows",
              timeout: int | None = None) -> dict:
        target = (target or "windows").lower()
        if target not in SUPPORTED_TARGETS:
            raise ValueError(f"unsupported Bevy smoke target: {target}")
        project = self.project(blueprint_store, project_id)
        paths = self._paths(project)
        if target == "linux":
            return self._linux_smoke(paths, target, timeout or self.timeout)
        status, build, executable = self._windows_build(project)
        evidence = paths["project_dir"] / "evidence" / "bevy"
        evidence.mkdir(parents=True, exist_ok=True)
        report_path = evidence / "bevy-smoke.json"
        if report_path.exists():
            report_path.unlink()
        log_path = evidence / "bevy-smoke.log"
        command = [str(executable), "--smoke-out", str(report_path)]
        started = time.time()
        code, output = self.smoke_runner(command, paths["bevy_dir"], log_path,
                                         timeout or self.timeout,
                                         {"BEVY_ASSET_ROOT": str(paths["bevy_dir"] / "assets")})
        duration = time.time() - started
        payload = None
        if report_path.exists():
            try:
                payload = json.loads(report_path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                payload = None
        ok = bool(
            code == 0
            and payload
            and payload.get("engine") == "bevy"
            and smoke_contract.core_ok(payload)
        )
        result = {
            "engine": "bevy",
            "target": target,
            "ok": ok,
            "exit_code": code,
            "executable_path": str(executable),
            "report_path": str(report_path),
            "report": payload,
            "duration_seconds": round(duration, 2),
            "output_tail": output[-2000:],
            "finished_at": _utcnow(),
        }
        status["last_smoke"] = result
        status["smokes"] = {**(status.get("smokes") or {}), "windows": result}
        self._save_status(paths, status)
        if not ok:
            raise BevyError(
                f"Bevy smoke failed (exit {code}): " + (output[-1200:] or "no report"))
        return result

    def _linux_screenshot(self, paths: dict, timeout: int) -> dict:
        status = self._status_doc(paths)
        build = (status.get("builds") or {}).get("linux")
        if not build:
            raise BevyError("no Bevy Linux build; run build first")
        build_dir = build.get("wsl_build_dir")
        if not build_dir:
            raise BevyError("Bevy Linux build is missing its WSL build directory")
        screenshots = paths["project_dir"] / "screenshots"
        screenshots.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        path = screenshots / f"bevy-linux-{stamp}.png"
        log_path = paths["project_dir"] / "evidence" / "bevy" / "bevy-screenshot-linux.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        script = (
            f"cd {shlex.quote(build_dir)} && ./target/release/"
            f"{shlex.quote(build.get('exe_name') or 'dex_game')} "
            f"--screenshot-out {shlex.quote(self._wsl_path(path))} "
            "--animation-state walk --screenshot-delay 3"
        )
        started = time.time()
        code, output = self._run_wsl(script, paths["bevy_dir"], log_path,
                                     timeout or self.timeout)
        duration = time.time() - started
        data = path.read_bytes() if path.exists() else b""
        width, height = _png_size(data)
        result = {
            "engine": "bevy",
            "target": "linux",
            "ok": bool(code == 0 and data and width and height),
            "exit_code": code,
            "screenshot_path": str(path),
            "bytes": len(data),
            "width": width,
            "height": height,
            "duration_seconds": round(duration, 2),
            "output_tail": (output or "")[-2000:],
            "finished_at": _utcnow(),
        }
        status["last_screenshot"] = result
        status["screenshots"] = {**(status.get("screenshots") or {}),
                                 "linux": result}
        self._save_status(paths, status)
        if not result["ok"]:
            raise BevyError(
                f"Bevy Linux screenshot failed (exit {code}): "
                + ((output or "")[-1200:] or "no PNG written; WSLg may be unavailable"))
        return result

    def screenshot(self, blueprint_store, project_id: str,
                   timeout: int | None = None,
                   target: str = "windows") -> dict:
        target = (target or "windows").lower()
        if target not in SUPPORTED_TARGETS:
            raise ValueError(f"unsupported Bevy screenshot target: {target}")
        project = self.project(blueprint_store, project_id)
        paths = self._paths(project)
        if target == "linux":
            return self._linux_screenshot(paths, timeout or self.timeout)
        status, build, executable = self._windows_build(project)
        screenshots = paths["project_dir"] / "screenshots"
        screenshots.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        path = screenshots / f"bevy-{stamp}.png"
        log_path = paths["project_dir"] / "evidence" / "bevy" / "bevy-screenshot.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        started = time.time()
        code, output = self.screenshot_runner(executable, path, paths["bevy_dir"],
                                              timeout or self.timeout)
        duration = time.time() - started
        data = path.read_bytes() if path.exists() else b""
        width, height = _png_size(data)
        result = {
            "engine": "bevy",
            "ok": bool(code == 0 and data and width and height),
            "exit_code": code,
            "screenshot_path": str(path),
            "bytes": len(data),
            "width": width,
            "height": height,
            "duration_seconds": round(duration, 2),
            "output_tail": (output or "")[-2000:],
            "finished_at": _utcnow(),
        }
        status["last_screenshot"] = result
        status["screenshots"] = {**(status.get("screenshots") or {}),
                                 "windows": result}
        self._save_status(paths, status)
        if not result["ok"]:
            raise BevyError(
                f"Bevy screenshot failed (exit {code}): "
                + ((output or "")[-1200:] or "no PNG written"))
        return result

    def sequence(self, blueprint_store, project_id: str, *,
                 count: int = 6, fps: float = 4.0,
                 timeout: int | None = None,
                 target: str = "windows") -> dict:
        target = (target or "windows").lower()
        if target not in SUPPORTED_TARGETS:
            raise ValueError(f"unsupported Bevy sequence target: {target}")
        if target != "windows":
            raise BevyError(
                "Bevy sequence capture currently needs the Windows build")
        count, fps = engine_capture.clamp_sequence(count, fps)
        project = self.project(blueprint_store, project_id)
        paths = self._paths(project)
        status, build, executable = self._windows_build(project)
        output_dir = engine_capture.sequence_output_dir(paths["project_dir"])
        started = time.time()
        code, output = self.sequence_runner(
            executable, output_dir, paths["bevy_dir"], count, fps,
            timeout or 240)
        duration = time.time() - started
        metadata_path = output_dir / "sequence.json"
        metadata = {}
        if metadata_path.is_file():
            try:
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                metadata = {}
        frames = engine_capture.collect_frames(output_dir, fps)
        ok = bool(code == 0 and len(frames) >= 2)
        result = {
            "schema": engine_capture.SEQUENCE_SCHEMA,
            "engine": "bevy",
            "target": target,
            "ok": ok,
            "capture_mode": "final",
            "includes_ui": True,
            "deterministic": True,
            "frame_count": len(frames),
            "fps": fps,
            "width": frames[0]["width"] if frames else None,
            "height": frames[0]["height"] if frames else None,
            "sequence_path": str(metadata_path),
            "output_dir": str(output_dir),
            "frames": frames,
            "exit_code": code,
            "duration_seconds": round(duration, 2),
            "output_tail": (output or "")[-2000:],
            "warnings": [] if ok else [
                f"Bevy sequence player exited {code}"
            ],
            "metadata": metadata,
            "finished_at": _utcnow(),
        }
        engine_capture.write_sequence(output_dir, result)
        status["last_sequence"] = result
        status["sequences"] = {
            **(status.get("sequences") or {}), target: result}
        self._save_status(paths, status)
        if not ok:
            raise BevyError(
                f"Bevy sequence capture failed (exit {code}): "
                + ((output or "")[-1200:] or "fewer than two frames were written"))
        return result

    # -- film --------------------------------------------------------------
    @staticmethod
    def _name_the_sounds(log: Path, assets: Path) -> None:
        """The game knows its sound files by their place in its assets folder; film.py needs that too."""
        heard = _load_json(log)
        if heard:
            log.write_text(json.dumps({**heard, "assets": str(assets.resolve())}), encoding="utf-8")

    def film(self, blueprint_store, project_id: str, *, kind: str = "fly",
             frames: int = 300, fps: float = 30,
             actions: list[tuple[float, str]] | None = None,
             out_dir: str | Path | None = None,
             size: tuple[int, int] = (1920, 1080),
             timeout: int | None = None) -> dict:
        """Film the running game, frame by exact frame, as frame-00001.png and on.

        kind "fly" is a cinematic camera over the real game with the interface hidden;
        "play" is the game's own camera while `actions` ((seconds, action name) pairs)
        are given to the game as a player would do them. No window appears.
        """
        if kind not in FILM_KINDS:
            raise ValueError(f"unsupported film kind: {kind}")
        return self._film(blueprint_store, project_id, kind=kind, frames=max(1, int(frames)), fps=fps,
                          actions=actions, out_dir=out_dir, size=size, timeout=timeout)

    def rehearse(self, blueprint_store, project_id: str, *, actions: list[tuple[float, str]] | None = None,
                 seconds: float = 60, fps: float = 30, out_dir: str | Path) -> dict:
        """Play a round as a film would show it, but draw nothing: only story.json is written, what happens when.

        A film with the same actions and the same pictures a second is the same round again, so what happens at a second here
        happens at that second there. "settled": from when on everybody stands in his place.
        """
        done = self._film(blueprint_store, project_id, kind="play", frames=0, fps=fps, actions=actions, out_dir=out_dir,
                          timeout=180 + int(seconds * 4), more=["--film-until", f"{float(seconds):g}"])
        folder = Path(done["frames_dir"])
        story, film = _load_json(folder / "story.json"), _load_json(folder / "film.json") or {}
        if not story:
            raise BevyError("the game did not write down what happened")
        return {**done, "story": story, "settled": film.get("settled")}

    def film_shots(self, blueprint_store, project_id: str, *, shots: list[dict],
                   actions: list[tuple[float, str]] | None = None, fps: float = 30, out_dir: str | Path) -> dict:
        """Film several pieces of one round, each as film_scenes.choose names it; "takes" are their folders, in the same order.

        When the game ends in the middle of it, the pieces that are whole stay and only the others are filmed once more: the same
        actions are the same round. "broke" says why a run ended too early; "shots" are those that are there in the end. Both runs
        together have the time of one: a game that hangs is not waited for twice.
        """
        left = sorted(({**shot, "frames": max(1, round(float(shot["seconds"]) * fps))} for shot in shots),
                      key=lambda shot: shot["from"])
        broke, taken, flights = [], [], []
        began, patience = time.monotonic(), _patience(left)
        for number in range(1, FILM_TRIES + 1):
            rest = patience - (time.monotonic() - began)
            if number > 1 and rest < SHORTEST_TRY_SECONDS:
                break
            folder = Path(out_dir) if number == 1 else Path(out_dir) / f"again-{number}"
            try:
                done = self._film_part(blueprint_store, project_id, left, actions, fps, folder, int(min(rest, _patience(left))))
            except BevyError as error:
                broke.append(str(error))
                done = {"ok": True, "takes": _whole_takes(folder, left, fps)}
            for flight in (_load_json(folder / "film.json") or {}).get("flights") or []:
                if 0 < int(flight.get("shot") or 0) <= len(done["takes"]):
                    flights.append({**flight, "take": str(done["takes"][int(flight["shot"]) - 1])})
            taken += zip(left, done["takes"])
            left = left[len(done["takes"]):]
            if not left:
                break
        if not taken:
            raise BevyError(broke[-1])
        return {**done, "takes": [str(take) for _, take in taken], "shots": [shot for shot, _ in taken], "broke": broke,
                "flights": flights}

    def _film_part(self, blueprint_store, project_id: str, shots: list[dict], actions: list[tuple[float, str]] | None,
                   fps: float, folder: Path, timeout: int) -> dict:
        folder.mkdir(parents=True, exist_ok=True)
        plan = folder / "film-shots.json"
        plan.write_text(json.dumps(shots), encoding="utf-8")
        frames = sum(shot["frames"] for shot in shots)
        done = self._film(blueprint_store, project_id, kind="play", frames=frames, fps=fps, actions=actions, out_dir=folder,
                          timeout=timeout, more=["--film-shots", str(plan.resolve())])
        takes = film_scenes.split(folder, (_load_json(folder / "film.json") or {}).get("shots") or [], fps)
        if len(takes) != len(shots):
            raise BevyError(f"{len(takes)} of {len(shots)} scenes were filmed")
        return {**done, "takes": takes}

    def _film(self, blueprint_store, project_id: str, *, kind: str, frames: int, fps: float,
              actions: list[tuple[float, str]] | None, out_dir: str | Path | None,
              size: tuple[int, int] = (1920, 1080), timeout: int | None = None, more: list[str] = ()) -> dict:
        project = self.project(blueprint_store, project_id)
        paths = self._paths(project)
        status, _, executable = self._windows_build(project)
        folder = Path(out_dir) if out_dir else paths["project_dir"] / "films" / f"bevy-{kind}"
        folder.mkdir(parents=True, exist_ok=True)
        for old in [*folder.glob("frame-*.png"), folder / "film.json", folder / "sounds.json",
                    folder / "census.json", folder / "story.json"]:
            old.unlink(missing_ok=True)
        for old in folder.glob("take-*"):
            shutil.rmtree(old, ignore_errors=True)
        command = [str(executable), "--film-out", str(folder.resolve()), "--film-kind", kind,
                   "--film-frames", str(frames), "--film-fps", f"{float(fps):g}",
                   "--film-size", f"{int(size[0])}x{int(size[1])}", *more]
        if actions:
            script = folder / "film-actions.txt"
            script.write_text("".join(
                f"{float(at):.3f} {' '.join(str(action).split())}\n" for at, action in actions),
                encoding="utf-8")
            command += ["--film-actions", str(script.resolve())]
        log_path = _new_film_log(paths["project_dir"] / "evidence" / "bevy", kind if frames else "rehearsal")
        started = time.time()
        # A slow computer needs about a second per frame; loading comes on top.
        code, output = self.film_runner(command, executable.parent, log_path,
                                        timeout or 180 + frames)
        duration = time.time() - started
        self._name_the_sounds(folder / "sounds.json", paths["bevy_dir"] / "assets")
        written = sorted(folder.glob("frame-*.png")) or sorted(folder.glob("take-*/frame-*.png"))
        width, height = _png_size(written[0].read_bytes()) if written else (None, None)
        result = {
            "ok": bool(code == 0 and len(written) == frames and (width or not frames)),
            "engine": "bevy",
            "kind": kind,
            "frames_dir": str(folder),
            "frames": len(written),
            "fps": fps,
            "width": width,
            "height": height,
            "actions": len(actions or []),
            "exit_code": code,
            "duration_seconds": round(duration, 2),
            "log_path": str(log_path),
            "output_tail": (output or "")[-2000:],
            "finished_at": _utcnow(),
        }
        status["films"] = {**(status.get("films") or {}), kind: result}
        self._save_status(paths, status)
        if not result["ok"]:
            why = why_it_ended(output or "")
            raise BevyError(
                f"Bevy film failed (exit {code}, {len(written)} of {frames} frames): "
                + (f"{why}\n" if why else "") + (_COLOURS.sub("", output or "")[-1200:] or "the game wrote nothing") + f"\nall of it is in {log_path}")
        return result

    # -- status ------------------------------------------------------------
    def status(self, blueprint_store, project_id: str) -> dict:
        project = self.project(blueprint_store, project_id)
        paths = self._paths(project)
        if not paths["cargo"].exists() and not paths["status"].exists():
            return {"project_id": project_id, "engine": "bevy", "generated": False}
        status = self._status_doc(paths)
        status["generated"] = paths["cargo"].exists()
        status["warnings"] = [ADAPTER_WARNING]
        status["cargo_path"] = str(self.cargo_path) if self.cargo_path else None
        status["cargo_version"] = self._tool_version(self.cargo_path)
        status["build_available"] = bool(self.cargo_path)
        status["targets"] = sorted(SUPPORTED_TARGETS)
        status["wsl_available"] = bool(shutil.which("wsl.exe") or shutil.which("wsl"))
        status["wsl_distro"] = self.wsl_distro
        return status