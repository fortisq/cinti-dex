"""A real picture of a game's HUD, drawn by the game engine before the game exists.

One small program is built from the host's own HUD code (bevy_templates/hud*.rs.tmpl)
and kept in the compiler cache. It serves every game: spec, theme and icons are read
when it runs. It is built again only when that code changes, which takes a minute or
two the first time; afterwards a picture takes seconds and a measured layout less.

    render(spec, "…/assets/hud", "out.png", screen="pause", backdrop="arena.png")
    layout(spec, "…/assets/hud", size=(1280, 720))

Safe to call from several threads and programs at once.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import bevy_adapter

NAME = "dex_hud_preview"
MODULES = ("hud", "hud_spec", "hud_skin", "hud_paint", "hud_menu", "hud_settings", "hud_draw", "hud_preview",
           "hud_title", "words")
SIZES = ((1280, 720), (1920, 1080), (2560, 1080), (3840, 2160))
SECONDS_PER_PICTURE = 20
SECONDS_TO_BUILD = 1800
MODULES += ("program",)        # it knows the number that stands in the corner of the menu
MODULES += ("hud_levels", "carry_on", "hud_steps", "hud_moment", "hud_ending", "hud_saved")
MODULES += ("closed",)         # here it only reads the open folders it is given

_MAIN = """//! Draws the HUD of any game into a picture. Made by Cinti DEX from the host's own HUD code.
#![allow(dead_code, unused_imports)]

%s

const PRODUCT: &str = "";

/// The word when a game falls over (guard.rs) is nothing for this program: whoever started it reads what it printed.
mod guard {
    pub fn hear(_: &std::panic::PanicHookInfo<'_>) {}
    pub fn files_are_damaged() {}
}

fn main() -> bevy::prelude::AppExit {
    let args: Vec<String> = std::env::args().collect();
    match hud_preview::plan(&args) {
        Some(plan) => hud_preview::run(plan),
        None => {
            println!("DEX_HUD_PREVIEW failed: say --hud-preview OUT.png or --hud-jobs FILE");
            bevy::prelude::AppExit::error()
        }
    }
}
"""
_QUIETLY = (getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
_BUILDING = threading.Lock()


class PreviewError(RuntimeError):
    """The picture could not be made; the text says why in plain words."""


# ---------------------------------------------------------------------------
# The program
# ---------------------------------------------------------------------------

def _files() -> dict[str, str]:
    """The whole small project, from the same templates that every game gets."""
    folder = bevy_adapter.TEMPLATES_DIR
    cargo = bevy_adapter._read(folder / "Cargo.toml.tmpl")
    for key, value in {"package_name": NAME, "crate_name": NAME,
                       "bevy_version": bevy_adapter.DEFAULT_BEVY_VERSION}.items():
        cargo = cargo.replace("{{%s}}" % key, value)
    files = {"Cargo.toml": cargo, "src/main.rs": _MAIN % "\n".join(f"mod {m};" for m in MODULES)}
    for module in MODULES:
        files[f"src/{module}.rs"] = bevy_adapter._read(folder / f"{module}.rs.tmpl")
    return files


def _home() -> Path:
    cache = bevy_adapter.BevyAdapter._build_cache()
    return (cache or Path(tempfile.gettempdir()) / "cinti-dex-bevy") / "hud-preview"


def _program(files: dict[str, str]) -> Path:
    text = json.dumps(files, sort_keys=True).encode("utf-8")
    suffix = ".exe" if os.name == "nt" else ""
    return _home() / f"{NAME}-{hashlib.sha256(text).hexdigest()[:16]}{suffix}"


def ready() -> bool:
    """True when the next picture needs no building first."""
    return _program(_files()).exists()


@contextlib.contextmanager
def _only_one_program(path: Path, seconds: float):
    """Waits until no other program holds this file; a crash lets go of it by itself."""
    path.parent.mkdir(parents=True, exist_ok=True)
    end = time.monotonic() + seconds
    with path.open("a+b") as handle:
        while True:
            try:
                handle.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > end:
                    raise PreviewError("another program has been building the HUD preview "
                                       "for too long") from None
                time.sleep(0.5)
        try:
            yield
        finally:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_UN)


def _run_quietly(command: list[str], cwd: Path, log_path: Path, timeout: int,
                 env: dict | None = None) -> tuple[int, str]:
    """Like BevyAdapter._run, below normal priority."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    problem, code = "", -1
    with log_path.open("w", encoding="utf-8", errors="replace") as log:
        try:
            code = subprocess.run(command, cwd=str(cwd), stdout=log, stderr=subprocess.STDOUT,
                                  timeout=timeout, creationflags=_QUIETLY,
                                  env={**os.environ, **(env or {})}).returncode
        except subprocess.TimeoutExpired:
            problem = f"\nstopped after {timeout} s\n"
    return code, log_path.read_text(encoding="utf-8", errors="replace") + problem


def prepare(*, runner=None) -> Path:
    """The ready program, built now when it does not exist yet."""
    files = _files()
    program = _program(files)
    if program.exists():
        return program
    with _BUILDING, _only_one_program(_home() / "building.lock", SECONDS_TO_BUILD):
        if program.exists():  # somebody else was faster
            return program
        project = _home() / "project"
        for name, text in files.items():
            path = project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            # An unchanged file keeps its date: cargo compiles less.
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                path.write_text(text, encoding="utf-8", newline="\n")
        for path in (project / "src").glob("*.rs"):
            if f"src/{path.name}" not in files:
                path.unlink()
        adapter = bevy_adapter.BevyAdapter()
        if runner is None and not adapter.cargo_path:
            raise PreviewError("the Rust compiler (cargo) was not found")
        adapter._run = _run_quietly
        code, output = (runner or adapter._run_cargo)(
            [str(adapter.cargo_path or "cargo"), "build", "--release"], project,
            _home() / "build.log", SECONDS_TO_BUILD)
        built = project / "target" / "release" / f"{NAME}{program.suffix}"
        if code != 0 or not built.exists():
            raise PreviewError("the HUD preview could not be built: " + output[-1600:])
        # In one step, so that nobody starts half a program.
        beside = program.with_name(f"{program.name}.{os.getpid()}.new")
        shutil.copyfile(built, beside)
        beside.chmod(0o755)
        os.replace(beside, program)
        for old in _home().glob(f"{NAME}-*"):
            if old != program and time.time() - old.stat().st_mtime > 3600:
                with contextlib.suppress(OSError):  # still running somewhere
                    old.unlink()
    return program


# ---------------------------------------------------------------------------
# Pictures
# ---------------------------------------------------------------------------

def _what_happened(output: str) -> str:
    """The lines of a long engine log that say why it stopped."""
    lines = output.splitlines()
    told = [line for line in lines if " ERROR " in line or "panicked" in line or "stopped after" in line]
    return "\n".join(told[:6] or lines[-6:])[:1200]


def render_many(spec: dict, hud_dir: str | Path, jobs: list[dict], *,
                timeout: float | None = None) -> list[dict]:
    """Several pictures of one HUD with one start of the engine; every failure is a PreviewError.

    A job is {"screen": "play", "size": (1920, 1080), "backdrop": path, "png": path,
    "everything": True, "words": spec}; all of it can be left out. Without "png" only the
    layout is measured. "everything" also shows what is hidden at first: a boss bar, a dialog.
    "step" is one of the first steps of a new player, as first_steps.of gives it. "the_end/words", "/names" and "/thanks" are the ending
    of the whole game with its "lines", "moment/victory" the seconds before that page with its "sign" (endings.of has both). "words" is another hud.json of the same look for this job, as hud_plan.longest makes it. The
    answer has {"layout", "png"} for every job, in the same order.
    """
    try:
        return _render_many(spec, hud_dir, jobs, timeout)
    except PreviewError:
        raise
    except (OSError, ValueError, TypeError) as exc:      # a full disk, a number without an end
        raise PreviewError(f"the HUD preview could not be drawn: {exc}") from exc


def _render_many(spec: dict, hud_dir: str | Path, jobs: list[dict],
                 timeout: float | None) -> list[dict]:
    if not jobs:
        return []
    program = prepare()
    with tempfile.TemporaryDirectory(prefix="dex-hud-") as folder:
        work = Path(folder)
        (work / "hud.json").write_text(json.dumps(spec, ensure_ascii=False, allow_nan=False),
                                       encoding="utf-8")
        asked = []
        for number, job in enumerate(jobs):
            png = Path(job["png"]).resolve() if job.get("png") else None
            if png:
                png.parent.mkdir(parents=True, exist_ok=True)
                png.unlink(missing_ok=True)
            words = work / f"words-{number}.json" if job.get("words") else None
            if words:
                words.write_text(json.dumps(job["words"], ensure_ascii=False, allow_nan=False), encoding="utf-8")
            asked.append({
                "screen": job.get("screen") or "play",
                "size": [int(side) for side in job.get("size") or (1920, 1080)],
                "backdrop": str(Path(job["backdrop"]).resolve()) if job.get("backdrop") else None,
                "png": str(png) if png else None,
                "layout": str(work / f"layout-{number}.json"),
                "everything": bool(job.get("everything")),
                "step": job.get("step"),
                "sign": job.get("sign") or "",
                "lines": job.get("lines") or [],
                "words": str(words) if words else None,
            })
        plan = {"dir": str(Path(hud_dir).resolve()), "file": str(work / "hud.json"), "jobs": asked}
        (work / "jobs.json").write_text(json.dumps(plan), encoding="utf-8")
        pictures = sum(1 for job in asked if job["png"])
        for last_try in (False, True):
            code, output = _run_quietly(
                [str(program), "--hud-jobs", str(work / "jobs.json")], work, work / "log.txt",
                int(timeout or 40 + SECONDS_PER_PICTURE * pictures),
                {"BEVY_ASSET_ROOT": str(work), "RUST_BACKTRACE": "0", "NO_COLOR": "1"})
            if code == 0 and "DEX_HUD_PREVIEW ok" in output:
                break
            words = [line for line in output.splitlines() if "DEX_HUD_PREVIEW failed" in line]
            if words:
                raise PreviewError(words[-1].split("failed:", 1)[1].strip())
            # It stopped without a word. Seen once, the cause was not found, and the same
            # pictures came out at the next start: so it gets one more start, not more.
            if last_try or "stopped after" in output:
                raise PreviewError(f"the HUD preview stopped (code {code}): {_what_happened(output)}")
        # The engine draws on without the plates and bars when it cannot read our shader.
        broken = output.find("failed to process shader")
        if broken >= 0:
            raise PreviewError("the drawing program of the HUD has a mistake: " + output[broken:broken + 800])
        results = []
        for job in asked:
            if job["png"] and not Path(job["png"]).exists():
                raise PreviewError(f"the picture {job['png']} was not written")
            results.append({"png": job["png"], "layout": json.loads(
                Path(job["layout"]).read_text(encoding="utf-8"))})
        return results


def render(spec: dict, hud_dir: str | Path, out_png: str | Path, *, screen: str = "play",
           backdrop: str | Path | None = None, size: tuple[int, int] = (1920, 1080)) -> dict:
    """One picture of one screen with its sample values: {"layout", "png", "seconds"}."""
    started = time.monotonic()
    result = render_many(spec, hud_dir, [
        {"screen": screen, "size": size, "backdrop": backdrop, "png": out_png}])[0]
    return {**result, "seconds": round(time.monotonic() - started, 2)}


def layout(spec: dict, hud_dir: str | Path, *, screen: str = "play",
           size: tuple[int, int] = (1920, 1080)) -> dict:
    """Where everything stands and what is cut, without a picture."""
    return render_many(spec, hud_dir, [{"screen": screen, "size": size}])[0]["layout"]
