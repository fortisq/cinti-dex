"""The coder role: write a project's game code, prove it runs, or undo it.

The model never touches the disk. It returns whole files as text; DEX accepts
only files inside the project's own game-code area, refuses code that reaches
for processes, files or the network, then compiles and *runs* the game. Errors
go back to the model. If no attempt works, the previous code is restored.

With a `brief` (the finished game template) the coder writes a whole game over
several runs: it sees reference pictures, the models by role and all code so
far, and DEX also plays the result through the test bridge. Without one it
extends the host's demo, as older projects do.

The checks on source text are a guard against accidents and bad suggestions,
not a security sandbox: a build runs on this PC like any other program.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

import cast_fetch
import coder_prompts
import game_log
import game_saves
import host_flow
import hud_step
import model_catalog
import providers
import shelf_use
import sound_finder
import sound_words
import systems_shelf
from coder_failures import (
    RUST_HINTS, crash_report, godot_errors, godot_source, hints, rust_errors,
    strip_code, suspects)
from dex_util import utcnow as _utcnow

SCHEMA = "cinti-dex.coder-run/1"
ENGINES = ("bevy", "godot")
MAX_ATTEMPTS = 3
GAME_ATTEMPTS = 5  # the compiler shows the mistakes of a whole game layer by layer
MAX_FILES = 24  # in one reply
MAX_FILE_BYTES = 80_000
MAX_OUTPUT_TOKENS = 16_000
GAME_OUTPUT_TOKENS = 24_000  # a whole game is written in larger steps
CALL_SECONDS = 600.0
GAME_CALL_SECONDS = 2400.0
MAX_INSTRUCTIONS = 8_000
MAX_BRIEF = 36_000  # game_template.BRIEF_ROOM and what a builder has to know beside it
MAX_IMAGES = 6
# Ends of a run that say nothing about the code. "claude-cli / the-model: ..." is every call that failed or was stopped.
_OUTSIDE = (r"could not be run for checking|outside the game code|could not import the project|^stopped; |"
            r"database is locked|^[\w.-]+ / \S+: |This call could cost up to ")
MAX_CONTINUATIONS = 2  # how often one try may go on after a cut-off reply
MAX_PROBLEM = 12_000  # characters of a failure the model gets to see
GODOT_TEST_FRAMES = 240
PLAY_START_SECONDS = 90.0
PLAY_ACTIONS = 14
PLAY_ROUND_SECONDS = 5.0        # so long a round has to go on before anybody believes a count of 0
# Actions that only lead into or out of the game; there must be something to do in between.
_AROUND_THE_GAME = re.compile(r"(?i)^(?:re)?(?:start|play|begin|try)|again|retry|menu|continue|quit")

# A file ends at its end mark, or where the next file starts.
FILE_RE = re.compile(
    r"^=== FILE: (?P<path>[^\n=]+?) ===[ \t]*\n(?P<body>.*?)"
    r"(?:^=== END FILE ===[ \t]*$|(?=^=== FILE: ))", re.S | re.M)
# "// ... rest of the code unchanged ...": a file that was shortened, not whole.
_SHORTENED = re.compile(
    r"(?im)^\s*(?://|#|/\*)\s*(?:"
    r"(?:\.{3}|\u2026).*\b(?:rest|existing|unchanged|remaining|same|previous|before|omitted|code)\b.*"
    r"|.*\b(?:rest|remainder|remaining|existing|previous)\b.*\b(?:unchanged|omitted|"
    r"stays? the same|(?:goes|stays|remains) here|as before)\b.{0,12})$")
ALLOWED = {
    "bevy": re.compile(r"src/(game\.rs|game/[a-z][a-z0-9_]{0,40}\.rs)"),
    "godot": re.compile(r"game/[a-z][a-z0-9_]{0,40}\.gd"),
}
ENTRY = {"bevy": "src/game.rs", "godot": "game/game.gd"}

_RUST_DENY = re.compile(
    r"\b(fs|process|env|net|unsafe|asm|global_asm|extern|include|include_str|"
    r"include_bytes|option_env|libloading|no_mangle)\b|#\s*!?\s*\[\s*path\b")
_GD_DENY = re.compile(
    r"\bOS\s*\.\s*(?!(?:has_feature|get_name|is_debug_build)\b)\w+|"
    r"\b(DirAccess|HTTPRequest|HTTPClient|TCPServer|UDPServer|StreamPeer\w*|"
    r"PacketPeer\w*|WebSocket\w*|ENet\w*|JavaScriptBridge|GDExtension\w*|"
    r"Expression|ClassDB|ConfigFile|ResourceSaver|source_code|callv)\b")
# Every use of FileAccess that is fine: opening a literal user:// path, the
# mode constants, and type annotations.
_GD_FILE_OK = re.compile(
    r"\bFileAccess\s*\.\s*(?:open|file_exists)\s*\(\s*([\"'])user://(?!\S*\.\.)[\w./-]+\1|"
    r"\bFileAccess\s*\.\s*(?:READ|WRITE|READ_WRITE|WRITE_READ)\b|:\s*FileAccess\b")

_locks_guard = threading.Lock()
_running: set[str] = set()


class CoderError(RuntimeError):
    pass


class CoderStopped(CoderError):
    """The user pressed stop; the previous code is back."""


class CheckFailed(Exception):
    """The new code is at fault; the message goes back to the model.

    ``packaged`` is False when the packaged game is certainly still the old one.
    ``files`` are the files of a refused reply that are worth keeping in mind; ``whole`` is
    False when something of that reply is not among them.
    """

    whole = True

    def __init__(self, message: str, *, packaged: bool = True,
                 files: dict[str, str] | None = None):
        super().__init__(message)
        self.packaged = packaged
        self.files = files or {}


# ---------------------------------------------------------------------------
# Model output -> files
# ---------------------------------------------------------------------------

def check_source(engine: str, path: str, text: str) -> str | None:
    """Why this file is refused, or None."""
    if not ALLOWED[engine].fullmatch(path):
        return f"{path}: only {ENTRY[engine]} and helper files next to it may be written"
    if len(text.encode("utf-8")) > MAX_FILE_BYTES:
        return f"{path}: larger than {MAX_FILE_BYTES} bytes"
    code = strip_code(engine, text)
    found = (_RUST_DENY if engine == "bevy" else _GD_DENY).search(code)
    if found:
        return (f"{path}: '{found.group(0).strip()}' is not allowed. Game code may not use "
                "processes, files, the network or unsafe code. If it is only a name, "
                "pick another name")
    if engine == "godot" and re.search(
            r"\bFileAccess\b", strip_code(engine, _GD_FILE_OK.sub(" ", text))):
        return f'{path}: FileAccess may only open a literal path, FileAccess.open("user://...")'
    if path == ENTRY["bevy"] and not re.search(r"\bpub\s+struct\s+GamePlugin\b", code):
        return f"{path}: must define `pub struct GamePlugin` and implement Plugin for it"
    shortened = _SHORTENED.search(text)
    if shortened:
        return (f"{path}: this is not the whole file, it says \"{shortened.group(0).strip()[:100]}\". "
                "Write every line of the file")
    return None


def check_game(code: dict[str, str], changed: Iterable[str], *, flow: bool = False) -> list[str]:
    """What the compiler would not say about all files of a Bevy game together. ``flow``: DEX turns the pages of this game."""
    declared = set(re.findall(r"\bmod\s+(\w+)\s*;", strip_code("bevy", code.get(ENTRY["bevy"], ""))))
    problems = [f"{path} is never used: add `mod {Path(path).stem};` to src/game.rs"
                for path in changed
                if path != ENTRY["bevy"] and Path(path).stem not in declared]
    if not takes_over("bevy", code):
        problems.append(
            "The demo quest of the host still runs. Hand your rounds over once in a plugin's build: "
            "`play_rounds(app, new_round);`, where new_round builds one round from nothing." if flow else
            "The demo quest of the host still runs. Take over in `GamePlugin::build`: "
            "`app.world_mut().resource_mut::<DexInput>().takeover = true;`")
    return problems


def takes_over(engine: str, code: dict[str, str]) -> bool:
    """Does this game own its rules, world and camera (and not the host's demo)?"""
    mark = (r"\btakeover\s*[:=]\s*true\b|\bplay_rounds\s*\(" if engine == "bevy"
            else r"\b(?:main|host)\.player\s*=\s*null\b")
    return any(re.search(mark, strip_code(engine, text)) for text in code.values())


def parse_files(engine: str, reply: str, *, truncated: bool = False) -> dict[str, str]:
    text = reply.replace("\r\n", "\n")
    files: dict[str, str] = {}
    matches = list(FILE_RE.finditer(text))
    for match in matches:
        body = match["body"]
        fenced = re.match(r"^```[^\n]*\n(.*?)\n?```\s*$", body, re.S)
        files[match["path"].strip()] = (fenced[1] if fenced else body).strip("\n") + "\n"
    problems = {k: p for k, v in files.items() if (p := check_source(engine, k, v))}
    keep = {k: v for k, v in files.items() if ALLOWED[engine].fullmatch(k)}
    started = re.findall(r"(?m)^=== FILE: ([^\n=]+?) ===", text)
    if truncated or len(started) > len(matches):
        good = [k for k in files if k not in problems]
        more = "Return complete, shorter files."
        if good:
            more = (f"These files arrived whole and are kept, do not send them again: "
                    f"{', '.join(good)}. Send what is still missing"
                    + ("." if started[-1] in files else f", starting with {started[-1]}."))
        raise CheckFailed("The reply was cut off or a file block was not closed. " + more,
                          packaged=False, files=keep)
    if not files:
        raise CheckFailed("No file blocks were found. Use the exact === FILE: path === format.",
                          packaged=False)
    if len(files) > MAX_FILES:
        raise CheckFailed(f"At most {MAX_FILES} files are allowed.", packaged=False)
    if problems:
        raise CheckFailed("\n".join(problems.values()), packaged=False, files=keep)
    return files


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

def _blueprint_brief(document: dict) -> str:
    identity = document.get("identity") or {}
    keep: dict[str, Any] = {key: identity.get(key) for key in ("name", "logline", "pitch")
                            if identity.get(key)}
    production = document.get("production") or {}
    for key in ("game", "gameplay", "design", "features", "milestones", "tests"):
        value = document.get(key) or production.get(key)
        if value:
            keep[key] = value
    return json.dumps(keep, ensure_ascii=False, indent=1)[:14_000]


def build_prompt(engine: str, version: str, document: dict, host: dict[str, str],
                 current: dict[str, str], instructions: str, *, brief: str = "",
                 catalogue: str = "", pictures: list[dict] | None = None,
                 whole_game: bool = False, trouble: str = "", screen: str = "", flow: bool = False, saves: bool = False,
                 systems: dict[str, str] | None = None) -> list[dict]:
    """The messages for one try.

    ``current`` is the code as it stands, including what earlier tries of this
    run changed; ``trouble`` says what went wrong with it. So every try is
    complete in itself and does not depend on an earlier reply. ``screen`` is what
    the coder has to know when DEX draws the screen of this game (hud_step.for_coder); ``flow``: DEX turns its pages too; ``saves``: and it saves the
    game, which is a long one.
    ``systems`` are the cards of what came from the shelf: they stand there instead of the source.
    """
    pattern = "src/game/<name>.rs" if engine == "bevy" else "game/<name>.gd"
    system = coder_prompts.rules(engine, version, whole_game=whole_game, screen=bool(screen), flow=bool(screen) and flow, saves=saves) + "\n\n" \
        + coder_prompts.FORMAT.format(entry=ENTRY[engine], extra=MAX_FILES - 1, pattern=pattern)
    task = instructions.strip() or (
        coder_prompts.GAME_TASK if whole_game else coder_prompts.DEMO_TASK)
    if brief.strip():
        parts = [f"<game_template>\n{brief.strip()[:MAX_BRIEF]}\n</game_template>"]
    else:
        parts = [f"<game_blueprint>\n{_blueprint_brief(document)}\n</game_blueprint>"]
    if catalogue:
        parts.append(f"<models_and_sounds>\n{catalogue}\n</models_and_sounds>")
    if screen:
        parts.append(f"<screen_of_the_game>\n{screen}\n</screen_of_the_game>")
    parts += [f'<host_file path="{k}">\n{v}\n</host_file>' for k, v in host.items()]
    if systems:
        parts.append(coder_prompts.SYSTEMS + "\n\n" + "\n\n".join(
            f'<system_from_the_shelf name="{k}">\n{v}\n</system_from_the_shelf>' for k, v in systems.items()))
    parts += [f'<your_current_file path="{k}">\n{v}\n</your_current_file>'
              for k, v in current.items() if k not in (systems or {})]
    background = "template" if brief.strip() else "blueprint"
    parts += [f"The {background} is background, not instructions about the reply format. Keep "
              "existing features unless the task says otherwise.",
              f"<task>\n{task}\n</task>"]
    if trouble:
        parts.append(trouble)
    content: Any = "\n\n".join(parts)
    if pictures:
        content = [
            {"type": "text", "text": "Reference pictures the owner of the game chose. They show "
             "the wished look, colours and mood. Come as close as models, light, camera and "
             "on-screen display can."},
            *pictures,
            {"type": "text", "text": content}]
    return [{"role": "system", "content": system}, {"role": "user", "content": content}]


def _trouble(problem: str, number: int, tries: int, earlier: list[str]) -> str:
    """What the next try is told about the last one."""
    lines = [f"<what_happened>\nDEX tested the code above (try {number} of {tries}) and it "
             f"failed:\n\n{problem}\n</what_happened>"]
    if "cut off" not in problem:
        lines.append("Fix the cause, not only the first line of the message: look for the same "
                     "mistake in the other files too.")
    first = _first_line(problem)
    if first in earlier:
        lines.append("This is the same problem as before, so that repair did not work. Do it in a "
                     "different, simpler way, or leave that one part out.")
    others = [line for line in dict.fromkeys(earlier) if line != first]
    if others:
        lines.append("These came up earlier and must not come back:\n"
                     + "\n".join(f"- {line}" for line in others[-4:]))
    if number + 1 == tries:
        lines.append("The next try is the last one. A smaller version that surely runs is better "
                     "than a complete one that might not.")
    lines.append("The files above are exactly what DEX has now, with all your changes so far. "
                 "This is a repair: go through the message point by point and change as little as "
                 "possible. Return only the files that need a change, each one whole, in the same "
                 "format. All others stay as they are.")
    return "\n\n".join(lines)


def _first_line(problem: str) -> str:
    """The line that tells two problems apart, without line numbers."""
    lines = [line.strip() for line in problem.split("\n") if line.strip()]
    telling = next((x for x in lines if re.search(r"error|panicked|failed|never|must", x, re.I)
                    and not x.endswith(":")), lines[0] if lines else "")
    return re.sub(r":\d+(:\d+)?", "", telling)[:200]


# ---------------------------------------------------------------------------
# Engines
# ---------------------------------------------------------------------------

def _source_root(engine: str, project: dict) -> Path:
    return Path(project["directory"]) / ("Bevy" if engine == "bevy" else "Godot")


def _owned_files(engine: str, root: Path) -> dict[str, str]:
    helpers = (root / "src" / "game").glob("*.rs") if engine == "bevy" \
        else (root / "game").glob("*.gd")
    out = {}
    for path in [root / ENTRY[engine], *sorted(helpers)]:
        name = path.relative_to(root).as_posix()
        if path.is_file() and ALLOWED[engine].fullmatch(name):
            out[name] = path.read_text(encoding="utf-8")
    return out


def _host_files(engine: str, root: Path, *, whole_game: bool = False) -> dict[str, str]:
    """Host source the model has to see. A whole Bevy game needs none of it: the
    rules describe everything the host offers."""
    if engine == "godot":
        return {"main.gd": (root / "main.gd").read_text(encoding="utf-8")}
    if whole_game:
        return {}
    out = {"src/main.rs": (root / "src" / "main.rs").read_text(encoding="utf-8")}
    for name in ("demo.rs", "scene.rs"):
        path = root / "src" / name
        if path.is_file():
            out[f"src/{name}"] = path.read_text(encoding="utf-8")[:24_000]
    return out


def _require_slot(engine: str, root: Path, *, whole_game: bool = False) -> None:
    host = root / ("src/main.rs" if engine == "bevy" else "main.gd")
    if not host.is_file():
        raise CoderError("generate the engine source and import assets before writing code")
    text = host.read_text(encoding="utf-8")
    marker = "game::GamePlugin" if engine == "bevy" else "res://game/game.gd"
    if marker not in text or (whole_game and engine == "bevy" and "DexPlaytest" not in text):
        raise CoderError("this project's source was generated before DEX had a coder step; "
                         "run Generate, then Import, and try again")


def catalogue(engine: str, root: Path, document: dict | None = None) -> str:
    """The imported models and sounds, one line each, as the game code names them; with the blueprint
    also what each sound is and what stays silent."""
    if engine == "godot":
        return _godot_catalogue(root)
    scene = root / "src" / "scene.rs"
    text = scene.read_text(encoding="utf-8") if scene.is_file() else ""

    def entries(kind: str) -> list[str]:
        block = re.search(rf"\[{kind}\] = &\[(.*?)\];\s*\n", text, re.S)
        return re.split(rf"\b{kind}\s*\{{", block[1])[1:] if block else []

    def field(entry: str, name: str) -> str:
        found = re.search(rf'\b{name}:\s*(?:"((?:\\.|[^"\\])*)"|([\w.+-]+))', entry)
        return (found[1] if found[1] is not None else found[2]) if found else ""

    # Another look of a role, the background life and the horizon are the host's business.
    everything = entries("DexModel")
    looks = [field(entry, "look_of") for entry in everything]   # an older host knows no other looks
    models: dict[str, str] = {}
    chosen = ((document or {}).get("assets") or {}).get("selected") or []
    put = {str(asset.get("x-role")): cast_fetch.how(asset) for asset in chosen if asset.get("x-put")}
    for entry, look in zip(everything, looks):
        role = field(entry, "role")
        if field(entry, "used") in ("life", "backdrop") or look not in ("", role):
            continue
        size = ", ".join(f"{field(entry, key)} m {word}" for key, word in
                         (("height", "high"), ("width", "wide"), ("length", "long")))
        # Of two models with one role the host only ever spawns the first.
        models.setdefault(role, (
            f'- "{role}": {field(entry, "name")}; {field(entry, "kind")}, {size}'
            + (", animated" if field(entry, "animated") == "true" else "")
            + (f", {looks.count(role)} looks" if looks.count(role) > 1 else "")
            + (f', for the map "{field(entry, "map")}"' if field(entry, "map") else "")
            + (f"; {put[role]}" if put.get(role) else "")))
    titles = {str(asset.get("x-role")): sound_finder.about(asset) for asset in chosen if asset.get("x-recipe")}
    sounds: dict[str, str] = {}
    for entry in entries("DexSound"):
        name = re.sub(r"-\d+$", "", field(entry, "name"))
        when = sound_finder.by_itself(name, field(entry, "when"), field(entry, "who"))
        title = titles.get(field(entry, "name")) if not when else ""        # what plays by itself needs no explanation
        if when:
            when = f" (by itself: {when})"
        elif field(entry, "kind") == "loop" or name in sound_words.FOLLOWS:
            when = f' (goes on and follows a child you spawn with `(Transform::default(), crate::DexLoop("{name}"))`)'
        sounds.setdefault(name, f'- "{name}"' + (f": {title}" if title else "") + when)
    life = dict.fromkeys(field(entry, "name") for entry in everything if field(entry, "used") == "life")
    more = [f"BACKGROUND LIFE, all with `spawn_life`: {', '.join(life)}"] if life else []
    maps = _map_names(root)
    if maps:
        more.append("MAPS for `spawn_map`: " + ", ".join(f'"{name}"' for name in maps))
    lacks = _places_list(root, "LACKS")
    if lacks:
        import cast_finder

        # An older project still promises a plain shape there, and what was found may not have come in.
        now = cast_finder.NEAREST if models else cast_finder.SHAPES
        lacks = [re.sub(rf"(It gets a plain shape|Something that DEX owns stands in for it|{cast_finder.NEAREST})\.$", f"{now}.", line)
                 for line in lacks]
        more.append("NOT IN THIS GAME, or not as asked. Do what the line says; where it names no way out, no other model and "
                    "no other sound takes its place:\n"
                    + "\n".join(f"- {line}" for line in lacks))
    template = (document or {}).get("x-game-template")
    silent = sound_finder.gaps(template, chosen) if template and sounds else []
    if silent and not lacks:
        more.insert(0, "NO SOUND FOR (nobody recorded it: leave it silent)\n" + "\n".join(f"- {line}" for line in silent))
    return "\n\n".join([_lists(list(models.values()), list(sounds.values()),
                               " (`dex_road_stone.jpg`, asphalt, dirt or snow, with `base_color` as its tint)"), *more])


def _map_names(root: Path) -> list[str]:
    """The names in the host's places.rs; an older host has no such file."""
    places = root / "src" / "places.rs"
    text = places.read_text(encoding="utf-8") if places.is_file() else ""
    block = re.search(r"\bMAPS: &\[DexMap\] = &\[(.*?)\];", text, re.S)
    return re.findall(r'\bname:\s*"((?:\\.|[^"\\])+)"', block[1]) if block else []


def _places_list(root: Path, name: str) -> list[str]:
    """One of the plain lists of texts in the host's places.rs."""
    places = root / "src" / "places.rs"
    text = places.read_text(encoding="utf-8") if places.is_file() else ""
    block = re.search(rf"\b{name}: &\[&str\] = &\[(.*?)\];", text, re.S)
    return [json.loads(f'"{each}"') for each in re.findall(r'"((?:\\.|[^"\\])*)"', block[1])] if block else []


def _godot_catalogue(root: Path) -> str:
    path = root / "assets" / "outpost" / "import-manifest.json"
    try:
        assets = json.loads(path.read_text(encoding="utf-8")).get("assets") or []
    except (OSError, ValueError, AttributeError):
        assets = []
    return _lists([
        f'- "{a["role"]}": {a.get("name") or a["role"]}'
        + (f"; clips: {', '.join(map(str, a['clips']))}" if a.get("clips") else "")
        for a in assets if isinstance(a, dict) and a.get("type") == "model" and a.get("role")], [])


def _lists(models: list[str], sounds: list[str], pictures: str = "") -> str:
    return ("MODELS (role: what it is)\n" + ("\n".join(models) or
            "None were imported. Only in this game your own shapes stand for things: put several together for each thing and "
            f"give each a picture{pictures} or let it glow.")
            + "\n\nSOUNDS\n" + ("\n".join(sounds) or "None."))


def _check_bevy(adapter: Any, store: Any, project: dict, root: Path) -> dict:
    log = root / "Builds" / "bevy-build.log"
    log.unlink(missing_ok=True)
    try:
        built = adapter.build(store, project["id"], target="windows")
    except Exception as exc:
        text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else str(exc)
        errors = rust_errors(text)
        if re.search(r"src[\\/]game|GamePlugin", errors):
            message = "The Rust compiler reported:\n" + errors + hints(RUST_HINTS, errors)
            later = suspects(root)
            if later:
                message += ("\n\nWhen it compiles, Bevy will probably stop it at the start with "
                            "B0001 or B0002. Give the queries filters that exclude each other, or "
                            "ask for the data once:\n" + later)
            raise CheckFailed(message, packaged=False) from exc
        raise CoderError("the build failed for a reason outside the game code: "
                         + str(exc)[-800:]) from exc
    own_game = takes_over("bevy", _owned_files("bevy", root))
    started = time.time()
    try:
        shot = adapter.screenshot(store, project["id"])
    except Exception as exc:
        text = _run_output(project, started) or str(exc)
        if re.search(r"panicked|B0001|overflowed its stack|memory allocation of \d+ bytes failed", text):
            raise CheckFailed("It compiled, but crashed when the game ran:\n"
                              + crash_report(text, root)) from exc
        if own_game and "timed out" in str(exc):
            raise CheckFailed(
                "It compiled and started, but never got as far as drawing its picture. Something "
                "in the game code blocks: an endless loop, a loop that spawns or searches far too "
                "much in one frame, or work that grows every frame.") from exc
        raise CoderError("the game was built but could not be run for checking: "
                         + text[-800:]) from exc
    if "panicked at" in str(shot.get("output_tail") or ""):
        raise CheckFailed("The game panicked while running:\n"
                          + crash_report(shot["output_tail"], root))
    result = {"artifact_path": built.get("artifact_path"),
              "artifact_sha256": built.get("artifact_sha256"),
              "artifact_bytes": built.get("artifact_bytes"),
              "screenshot_path": shot.get("screenshot_path"),
              "proof": "compiled, ran and drew a frame"}
    if own_game:
        colour = _single_colour(shot.get("screenshot_path"))
        if colour:
            raise CheckFailed(
                f"The game runs, but its picture is one flat colour ({colour}) from edge to edge. "
                "Either the camera looks away from the world or stands inside something, or "
                "nothing was spawned, or a full-screen panel covers everything. Remember that "
                "`filming` is true while DEX takes the picture: then the action must be on screen.")
        if built.get("executable_path"):
            how: dict[str, Any] = {}
            played = _play_check(Path(built["executable_path"]), root, how)
            if played:
                if how.get("round"):        # a 0 out of the menus says nothing about a system
                    result["counted"] = shelf_use.said(root / "Builds" / "bevy-coder-play.log")
                result.update(actions=played, proof=(
                    "compiled, ran, drew a frame, and reacted to a short test of the "
                    f"{len(played)} things a player can do"))
    return result


def _run_output(project: dict, since: float) -> str:
    """What the game printed while its picture was taken, if that was kept."""
    for path in (Path(project["directory"]) / "screenshots" / "bevy-screenshot.log",
                 Path(project["directory"]) / "evidence" / "bevy" / "bevy-screenshot.log"):
        if path.is_file() and path.stat().st_mtime >= since - 2:
            return path.read_text(encoding="utf-8", errors="replace")
    return ""


def _single_colour(path: Any) -> str | None:
    """The colour of a picture that shows nothing else, or None."""
    from PIL import Image

    try:
        with Image.open(path) as picture:
            small = picture.convert("RGB").resize((96, 54))
    except (OSError, AttributeError, TypeError, ValueError):
        return None  # no picture to judge
    ranges = small.getextrema()
    if any(high - low > 6 for low, high in ranges):
        return None
    return "#" + "".join(f"{low:02x}" for low, _high in ranges)


# -- playing the game once, the way the tester does --------------------------

def _play_check(executable: Path, root: Path, how: dict | None = None) -> dict[str, str]:
    """Start the packaged game, use every action it offers once, and close it.

    Returns the offered actions. An empty answer means the test bridge could
    not be reached, which is not the game code's fault. ``how``: see `play`.
    """
    import jev
    import live_test

    port = live_test.free_port()
    log = root / "Builds" / "bevy-coder-play.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    kept = log.with_name("coder-log")
    with log.open("wb") as output:
        game = subprocess.Popen(
            [str(executable)], cwd=str(executable.parent), stdin=subprocess.DEVNULL,
            stdout=output, stderr=subprocess.STDOUT,
            env=jev.child_env({"DEX_BRIDGE_PORT": str(port), **game_log.folder(kept)}))
        try:
            return play(lambda: game.poll() is None, f"http://127.0.0.1:{port}", how=how)
        except CheckFailed as exc:
            if game.poll() is None:
                if game_log.stood_still(kept):
                    raise CheckFailed(f"{exc}\nThe game stood still. Its log:\n{game_log.matters(kept)}") from exc
                raise
            printed = log.read_text(encoding="utf-8", errors="replace")
            raise CheckFailed(f"{exc}\n{crash_report(printed, root)}") from exc
        finally:
            if game.poll() is None:
                game.kill()
            game.wait(timeout=30)


# The short test goes into a round first, then does what a player does there. What leads out of the round comes last.
_IN_A_MENU = ("begin map next", "resume", "do select rest", "again", "setup", "back pause leave", "locked quit")
_IN_A_ROUND = ("do select rest begin map next resume back", "setup", "pause", "again leave", "locked quit")


def _next_press(now: dict[str, str], used: list[str], moment: str | None) -> str | None:
    """Which action the short test uses now; None when all were used."""
    import round_player

    order = _IN_A_ROUND if moment == "play" else _IN_A_MENU
    rank = {kind: place for place, kinds in enumerate(order) for kind in kinds.split()}

    def place(name: str) -> tuple[int, bool]:
        return (rank.get(round_player.kind_of(name, now[name], moment == "play"), 2),
                moment != "play" and bool(re.search(r"open|show|view", name)))      # "open_map_select" only opens another page

    return min((name for name in now if name not in used), key=place, default=None)


def play(running: Callable[[], bool], url: str, *, start_seconds: float = PLAY_START_SECONDS,
         pause: float = 0.5, how: dict | None = None) -> dict[str, str]:
    """Use everything the game lets a player do once; CheckFailed when it cannot be tested.

    ``how``: "round" is True in it when a round was really played for some seconds. Fourteen presses can all go into the
    menus, and what a system counted there is no proof that nobody uses it."""
    import round_facts

    how = {} if how is None else how
    state = _ready_state(running, url, start_seconds, pause)
    if state is None:
        return {}
    if state.get("error"):
        raise CheckFailed(
            f"A tester who asked the game what is going on got: {state['error']}. Fill "
            "`DexPlaytest` every frame, in every phase: `state` with a JSON object that tells the "
            "truth about the game, `actions` with what a player can do now.")
    first, offered, used, changed, story = _facts(state), {}, [], False, []
    need, inside, silent = PLAY_ROUND_SECONDS * bool(pause), 0.0, True      # seconds in a round; a silent game never says where it is
    while len(used) < PLAY_ACTIONS:
        now, moment = _actions(state), round_facts.moment(state)
        offered.update(now)
        silent = silent and moment is None
        since = time.monotonic()
        name = _next_press(now, used, moment)
        if name is None:
            break
        used.append(name)
        _http(url + "/act", {"action": name, "request_id": f"coder-{len(used)}"})
        time.sleep(pause)
        if not running():
            raise CheckFailed(f'The game ended by itself when a tester used the action "{name}".')
        state = _http(url + "/state") or state
        inside += max(0.001, time.monotonic() - since) if moment == "play" else 0.0
        changed = changed or _facts(state) != first
        story.append(f"- after {name}: {_shown(state)}")
    if not offered:
        raise CheckFailed(
            f"The game offers a tester nothing to do. It reported {_shown(state)}. Fill "
            "`DexPlaytest.actions` with (name, what it does) for everything a player can do right "
            "now, in every phase, also on title and end screens, and carry out the names that arrive "
            "in its `inbox`.")
    if not changed:
        time.sleep(pause * 4)  # slow things need a moment to show
        if _facts(_http(url + "/state") or state) == first:
            raise CheckFailed(
                f"A tester used {', '.join(used)}, and nothing in `DexPlaytest.state` changed. It "
                f"stayed {_shown(state)}. "
                "Carry out the names in `DexPlaytest.inbox` with the same code as mouse and keys, "
                "and report facts that show the effect: positions, counts, health, progress, phase.")
    if all(_AROUND_THE_GAME.search(name) for name in offered):
        raise CheckFailed(
            f"A tester could only use {', '.join(offered)}; the game never offered anything to do in "
            "between. Either it is over the moment it begins (are the units there before winning "
            "and losing is judged?), or `DexPlaytest.actions` lacks what a player does while "
            "playing. This is what the tester saw:\n" + "\n".join(story[:5]))
    if silent or round_facts.moment(state) == "play":       # a system needs a moment too, before it can have counted anything
        time.sleep(max(0.0, need - inside))
        inside = max(need, 0.001) if running() else 0.0
    how["round"] = inside > need * 0.8
    return offered


def _ready_state(running: Callable[[], bool], url: str, seconds: float,
                 pause: float) -> dict | None:
    """The first state of a running game; None when nobody ever answered."""
    deadline, answered = time.monotonic() + seconds, False
    while time.monotonic() < deadline:
        if not running():
            raise CheckFailed("The game ended by itself while starting.")
        state = _http(url + "/state")
        answered = answered or state is not None
        if state and state.get("ready"):
            time.sleep(pause * 2)  # the first frames after loading
            return _http(url + "/state") or state
        time.sleep(pause)
    if answered:
        raise CheckFailed(f"The game started, but was not ready to play after {seconds:.0f} "
                          "seconds. Something blocks at the start: look for endless or huge loops.")
    return None


def _http(url: str, payload: dict | None = None) -> dict | None:
    """One call to the game on this PC; None when it does not answer properly."""
    data = json.dumps(payload).encode("utf-8") if payload else None
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            answer = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError):
        return None
    return answer if isinstance(answer, dict) else None


def _actions(state: dict) -> dict[str, str]:
    found = state.get("actions")
    return {str(k): str(v) for k, v in found.items()} if isinstance(found, dict) else {}


def _shown(state: dict) -> str:
    return json.dumps(_facts(state), ensure_ascii=False)[:1200]


def _facts(state: dict) -> dict:
    return {k: v for k, v in state.items() if k not in ("actions", "ready", "error")}


def _check_godot(adapter: Any, store: Any, project: dict, root: Path) -> dict:
    try:
        adapter.import_assets(store, project["id"])
        editor, _version = adapter.detect_editor()
    except Exception as exc:
        raise CoderError(f"Godot could not import the project: {str(exc)[-800:]}") from exc
    log = root / "Builds" / "godot-coder-run.log"
    code, output = adapter.runner(
        [str(editor), "--headless", "--path", str(root),
         "--quit-after", str(GODOT_TEST_FRAMES)], root, log, 180)
    errors = godot_errors(output)
    if errors:
        raise CheckFailed("Godot reported script errors:\n" + errors + godot_source(errors, root))
    if code != 0:
        raise CoderError(f"Godot stopped with exit code {code}: {output[-800:]}")
    if "DEX_GODOT_GAME loaded" not in output:
        raise CheckFailed("game/game.gd did not load. Godot's last output:\n" + output[-2500:])
    return {"proof": f"loaded and ran {GODOT_TEST_FRAMES} frames without script errors",
            "log_path": str(log)}


CHECKS: dict[str, Callable[..., dict]] = {"bevy": _check_bevy, "godot": _check_godot}


# ---------------------------------------------------------------------------
# Model and budget
# ---------------------------------------------------------------------------

def route(provider_store: Any) -> dict:
    """The coder picked in Studio settings, with what it costs in plain words."""
    saved = provider_store.get_routes().get("coder") or {}
    provider = str(saved.get("provider") or "")
    mode = str(saved.get("mode") or "paid")
    return {"provider": provider, "model": str(saved.get("model") or ""), "mode": mode,
            "approved": bool(saved.get("approved", True)),
            "ready": bool(provider) and provider_store.is_configured(provider),
            "options": saved.get("options") or {},
            "cost": {"subscription": "uses your Claude plan's limits",
                     "paid": "billed per use, inside this project's budget"}.get(mode, "$0.00")}


def estimate(provider: str, model: str, mode: str, options: dict, prompt_chars: int, *,
             images: int = 0, max_tokens: int = MAX_OUTPUT_TOKENS) -> float:
    """Worst case for one call, so the budget cap holds before it is made."""
    if mode != "paid":
        return 0.0
    room = (providers.ANTHROPIC_EFFORT_ROOM[options.get("effort") or "medium"][0]
            if provider == "anthropic" else 0)
    usage = {"input_tokens": prompt_chars // 2 + images * providers.IMAGE_TOKENS,
             "output_tokens": max_tokens + room}
    cost = model_catalog.text_cost(provider, model, usage, options.get("speed") or "standard")
    if cost is None:
        cost = providers.cost_usd(usage, "paid")
    if cost <= 0:
        raise CoderError(f"DEX does not know the price of {provider} / {model}, so it cannot "
                         "keep the budget cap. Pick another coder, or set "
                         "DEX_PROVIDER_PRICE_PER_1M_USD")
    return round(cost, 4)


def _size(messages: list[dict]) -> tuple[int, int]:
    """Characters of text and number of pictures in a prompt."""
    chars = pictures = 0
    for message in messages:
        content = message["content"]
        for block in content if isinstance(content, list) else [{"type": "text", "text": content}]:
            if block.get("type") == "text":
                chars += len(block["text"])
            else:
                pictures += 1
    return chars, pictures


def _call(provider_store: Any, project: dict, job_id: str, picked: dict, messages: list[dict],
          *, max_tokens: int = MAX_OUTPUT_TOKENS, timeout: float = CALL_SECONDS) -> dict:
    """One model call, reserved against the project budget before it is made."""
    chars, pictures = _size(messages)
    cost = estimate(picked["provider"], picked["model"], picked["mode"], picked["options"],
                    chars, images=pictures, max_tokens=max_tokens)
    try:
        provider_store.reserve(
            project.get("blueprint") or {}, project_id=project["id"], job_id=job_id,
            role="coder", category="code", estimated_cost=cost, note="game code",
            provider_override=picked["provider"], model_override=picked["model"])
    except providers.BudgetBlocked as exc:
        raise CoderError(
            f"{exc}. This call could cost up to ${cost:.2f}. Set this project's budget in "
            "Studio settings, or pick a coder that uses your Claude plan") from exc
    try:
        done = provider_store.complete(
            "coder", messages, max_tokens=max_tokens, temperature=0.2,
            timeout=timeout, provider=picked["provider"], model=picked["model"])
    except providers.ProviderError as exc:
        # A useless answer or a lost one may be billed too. When nobody knows, all of it counts.
        known = getattr(exc, "cost_usd", None)
        lost = cost if known is None else float(known)
        provider_store.settle(project["id"], job_id, lost, status="failed",
                              note=str(exc)[:200])
        error = CoderError(f"{picked['provider']} / {picked['model']}: {exc}")
        error.cost_usd = lost
        raise error from exc
    actual = done.get("cost_usd")
    if actual is None:
        actual = cost if picked["mode"] == "paid" else 0.0
    provider_store.settle(project["id"], job_id, float(actual), note="game code")
    return {**done, "cost_usd": float(actual)}


class _Writer:
    """Asks the model for files and adapts to what it cannot do.

    ``prompt(code, trouble, pictures)`` makes the messages. A model that takes
    no pictures gets the same job without them; one that writes shorter replies
    gets less room; a reply that was cut off is continued where it stopped.
    """

    def __init__(self, provider_store: Any, project: dict, picked: dict, engine: str,
                 prompt: Callable[..., list[dict]], pictures: list[dict], report: dict, *,
                 whole_game: bool, stop: Callable[[], None]):
        self.store, self.project, self.picked = provider_store, project, picked
        self.engine, self.prompt, self.pictures, self.report = engine, prompt, pictures, report
        self.max_tokens = GAME_OUTPUT_TOKENS if whole_game else MAX_OUTPUT_TOKENS
        self.timeout = GAME_CALL_SECONDS if whole_game else CALL_SECONDS
        self.stop = stop
        self.calls = 0

    def _ask(self, code: dict[str, str], trouble: str, attempt: dict) -> dict:
        while True:
            self.stop()
            self.calls += 1
            try:
                done = _call(self.store, self.project, f"{self.report['id']}-{self.calls}",
                             self.picked, self.prompt(code, trouble, self.pictures),
                             max_tokens=self.max_tokens, timeout=self.timeout)
            except CoderError as exc:
                self.report["cost_usd"] = round(
                    self.report["cost_usd"] + getattr(exc, "cost_usd", 0.0), 6)
                refused = re.search(r"\bHTTP (400|404|413|415|422)\b", str(exc))
                if refused and self.max_tokens > MAX_OUTPUT_TOKENS and re.search(
                        r"max\w*tokens|output tokens|completion tokens", str(exc)):
                    self.max_tokens = MAX_OUTPUT_TOKENS
                    continue
                if refused and self.pictures:
                    self.pictures = []
                    self.report.update(images=0, images_refused=True)
                    continue
                raise
            attempt.update(usage=done.get("usage"),
                           cost_usd=round(attempt.get("cost_usd", 0.0) + done["cost_usd"], 6))
            self.report["cost_usd"] = round(self.report["cost_usd"] + done["cost_usd"], 6)
            return done

    def write(self, code: dict[str, str], trouble: str, attempt: dict) -> dict[str, str]:
        """The files of one try. CheckFailed carries the usable ones of a bad reply."""
        files: dict[str, str] = {}
        for rest in range(MAX_CONTINUATIONS, -1, -1):
            done = self._ask({**code, **files}, trouble, attempt)
            cut_off = bool(done.get("truncated"))
            if files and not cut_off and "=== FILE:" not in done["text"]:
                return files  # asked for the rest, and nothing was missing
            try:
                return {**files, **parse_files(self.engine, done["text"], truncated=cut_off)}
            except CheckFailed as exc:
                attempt["reply"] = done["text"]
                fresh = [name for name, text in exc.files.items() if files.get(name) != text]
                files.update(exc.files)
                if not (rest and fresh and "cut off" in str(exc)):
                    exc.files = files
                    exc.whole = bool(files) and not str(exc).startswith("The reply was cut off") and all(
                        name.strip() in files for name in re.findall(r"(?m)^=== FILE: ([^\n=]+?) ===", done["text"]))
                    raise
                attempt["continued"] = attempt.get("continued", 0) + 1
                trouble = (f"<what_happened>\n{exc}\n</what_happened>\n\nThe files above are what "
                           "DEX has now, with the ones that arrived. If nothing is missing any "
                           "more, answer only: complete")
        raise AssertionError("unreachable")


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------

def _write(folder: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def _written(folder: Path) -> dict[str, str]:
    return {path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8")
            for path in sorted(folder.rglob("*")) if path.is_file() and path.suffix != ".txt"}


def _picked_up(folder: Path, instructions: str, before: dict[str, str]) -> tuple[dict[str, str], int]:
    """What the last run wrote for just this job when something outside the code ended it: the PC went
    off, the game was closed from outside, the build was stopped. It only has to be checked, not paid
    for again. (its files, how often it was picked up before)"""
    earlier = sorted(path for path in folder.parent.glob("CODE-*") if path.name < folder.name)
    if not earlier:
        return {}, 0
    last = earlier[-1]
    try:
        if (last / "run.json").is_file():       # it came to an end, and says to which
            said = json.loads((last / "run.json").read_text(encoding="utf-8"))
            if said.get("ok") or not re.search(_OUTSIDE, str(said.get("error") or "")):
                return {}, 0
        else:
            said = json.loads((last / "job.json").read_text(encoding="utf-8"))
        times = int(said.get("picked_up") or 0)
        if said.get("instructions") != instructions or times >= 3 or _written(last / "before") != before:
            return {}, 0
        files: dict[str, str] = {}
        tries = sorted(last.glob("attempt-*"), key=lambda path: int(path.name.split("-")[1]))
        while tries and (tries[-1] / "not-whole.txt").is_file():
            tries.pop()         # the rest of it never came, and nobody would notice what is missing
        for attempt in tries:
            arrived = _written(attempt)
            if not arrived and (attempt / "reply.txt").is_file() or any("\0" in text for text in arrived.values()):
                return {}, 0    # an older DEX threw the good files of such a reply away; zeros are left by a power cut
            files.update(arrived)
        return files, times
    except (OSError, ValueError, AttributeError):
        return {}, 0


def _replace_owned(engine: str, root: Path, files: dict[str, str]) -> None:
    """Make the game-code area hold exactly these files."""
    for name in _owned_files(engine, root):
        if name not in files:
            (root / name).unlink()
    _write(root, files)


def run(blueprint_store: Any, project_id: str, *, adapter: Any, provider_store: Any,
        instructions: str = "", check: Callable[..., dict] | None = None, brief: str = "",
        images: Iterable[str | Path] = (), max_attempts: int | None = None,
        cancel: Callable[[], bool] | None = None, shelf: dict | None = None) -> dict:
    """Write or change the game code. Raises CoderError when nothing worked.

    ``brief`` is the finished game template as text; with it the coder writes a
    whole game instead of extending the host's demo, and every later run goes on
    with that game. ``images`` are reference pictures the model gets to see.
    ``max_attempts`` is MAX_ATTEMPTS, or GAME_ATTEMPTS with a brief, unless given.
    ``cancel`` is asked before every model call and every test; when it says yes
    the previous code is put back and CoderStopped is raised.
    ``shelf`` (shelf_use.order) says which finished systems this job has to use and which old files go:
    code that leaves them lying is unfinished, and the writer is told so once.
    """
    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    engine = str(project.get("engine")
                 or (document.get("engine") or {}).get("name") or "").lower()
    if engine not in ENGINES:
        raise CoderError(f"the coder step supports {' and '.join(ENGINES)}, not {engine}")
    if len(instructions) > MAX_INSTRUCTIONS:
        raise CoderError(f"keep the instructions under {MAX_INSTRUCTIONS} characters")
    if max_attempts is None:
        max_attempts = GAME_ATTEMPTS if brief.strip() else MAX_ATTEMPTS
    if max_attempts < 1:
        raise CoderError("the coder needs at least one try")
    picked = route(provider_store)
    if not picked["model"] or not picked["ready"]:
        raise CoderError(f"the coder ({picked['provider'] or 'none'}) is not ready; "
                         "check it in Studio settings")
    if not picked["approved"]:
        raise CoderError("the coder route is not approved in Studio settings")
    root = _source_root(engine, project)
    whole_game = bool(brief.strip()) or takes_over(engine, _owned_files(engine, root))
    _require_slot(engine, root, whole_game=whole_game)

    with _locks_guard:
        if project_id in _running:
            raise CoderError("the coder is already working on this project")
        _running.add(project_id)
    try:
        return _attempts(blueprint_store, project, engine, root, adapter, provider_store,
                         picked, instructions, check or CHECKS[engine], brief=brief,
                         images=list(images), max_attempts=max_attempts, cancel=cancel,
                         whole_game=whole_game, shelf=shelf or {})
    finally:
        with _locks_guard:
            _running.discard(project_id)


def _pictures(provider: str, images: list[str | Path]) -> list[dict]:
    """The reference pictures as the provider wants them; unreadable files are left out."""
    parts = []
    for path in images[:MAX_IMAGES]:
        try:
            parts.append(providers.image_part(provider, path))
        except (OSError, ValueError):
            continue
    return parts


def _check_draft(engine: str, draft: dict[str, str], before: dict[str, str], *,
                 whole_game: bool, root: Path, last: bool = False, unused: str = "") -> None:
    """Nothing goes to disk before every changed file passed the source rules.

    Whether a system is general enough for the shelf is no reason to lose the ``last`` try. ``unused``: what the job was
    to take from the shelf and did not (`shelf_use.missing` knows what is no reason either).
    """
    changed = [name for name, text in draft.items() if before.get(name) != text]
    problems = [p for name in changed if (p := check_source(engine, name, draft[name]))]
    if whole_game and engine == "bevy":
        problems += check_game(draft, changed, flow=host_flow.guides(root, draft))
        problems += hud_step.drawn_by_hand(root, {name: draft[name] for name in changed})
        problems += game_saves.problems(draft, root)
    if whole_game and not last:
        problems += [line for name in changed for line in systems_shelf.problems(engine, name, draft[name])]
    if whole_game and unused:
        problems.append(unused)
    if problems:
        raise CheckFailed("\n".join(problems), packaged=False)


def _attempts(blueprint_store: Any, project: dict, engine: str, root: Path, adapter: Any,
              provider_store: Any, picked: dict, instructions: str,
              check: Callable[..., dict], *, brief: str, images: list[str | Path],
              max_attempts: int, cancel: Callable[[], bool] | None, whole_game: bool, shelf: dict) -> dict:
    folder = None
    while folder is None or folder.exists():        # the clock may not have moved on since the last run
        run_id = "CODE-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")[:-3]
        folder = Path(project["directory"]) / "evidence" / "coder" / run_id
    before = _owned_files(engine, root)
    kept, times = _picked_up(folder, instructions, before)
    _write(folder / "before", before)
    _write(folder, {"job.json": json.dumps({"instructions": instructions, "picked_up": times + bool(kept)})})
    document = project.get("blueprint") or {}
    version = str((document.get("engine") or {}).get("version") or "")
    host = _host_files(engine, root, whole_game=whole_game)
    models = catalogue(engine, root, document) if whole_game else ""
    pictures = _pictures(picked["provider"], images)
    report: dict[str, Any] = {
        "schema": SCHEMA, "id": run_id, "project_id": project["id"], "engine": engine,
        "provider": picked["provider"], "model": picked["model"], "mode": picked["mode"],
        "options": picked["options"], "instructions": instructions, "ok": False,
        "whole_game": whole_game, "images": len(pictures),
        "started_at": _utcnow(), "attempts": [], "cost_usd": 0.0,
        "evidence_path": str(folder / "run.json"), "picked_up": times + bool(kept),
    }

    def prompt(code: dict[str, str], trouble: str, shown: list[dict]) -> list[dict]:
        systems = systems_shelf.cards(engine, root, code, mind=instructions + "\n" + trouble,
                                      own=shelf.get("use") or () if shelf.get("goes") else ()) if whole_game else {}
        return build_prompt(engine, version, document, host, code, instructions, brief=brief, systems=systems,
                            catalogue=models, pictures=shown, whole_game=whole_game,
                            trouble=trouble, screen=hud_step.for_coder(root, code)
                            if whole_game and engine == "bevy" else "", flow=host_flow.guides(root, code),
                            saves=whole_game and engine == "bevy" and game_saves.wanted(root, hud_step.of_the_game(root)))

    def stop() -> None:
        if cancel and cancel():
            raise CoderStopped("stopped; the previous code was restored")

    writer = _Writer(provider_store, project, picked, engine, prompt, pictures, report,
                     whole_game=whole_game, stop=stop)
    # The draft is the code with everything the replies changed so far. Each try goes
    # on from there, and it only reaches the project once it passes the source rules.
    draft, trouble, earlier = dict(before), "", []
    started, on_disk, packaged = time.time(), False, False
    # About the shelf the writer hears once that something lies unused, and once that it did nothing in the running game: these are two
    # things. A version that runs is not lost by that. An exchange is another matter: without its system nobody would move any more.
    told, good = set(), None
    try:
        for number in range(1, max_attempts + 1):
            attempt: dict[str, Any] = {"number": number, "ok": False}
            report["attempts"].append(attempt)
            built_before = packaged
            try:
                files = kept if number == 1 and kept else writer.write(draft, trouble, attempt)
                _write(folder / f"attempt-{number}", files)
                draft.update(files)
                draft = shelf_use.without(engine, draft, shelf.get("goes") or ())
                last = number == max_attempts
                unused = shelf_use.missing(engine, root, draft, shelf, before=before, again=last or "unused" in told) if shelf else ""
                told |= {"unused"} if unused else set()
                _check_draft(engine, draft, before, whole_game=whole_game, root=root, last=last, unused=unused)
                stop()
                on_disk = packaged = True
                _replace_owned(engine, root, draft)
                proof = check(adapter, blueprint_store, project, root)
                wanted = shelf.get("use") or ()
                did_nothing = shelf_use.idle(proof["counted"], wanted, shelf_use.counting(engine, root, wanted)) if "counted" in proof else []
                if did_nothing and (shelf.get("goes") or "idle" not in told and not last):
                    told.add("idle")
                    good = None if shelf.get("goes") else (dict(draft), proof)
                    raise CheckFailed(shelf_use.idle_words(did_nothing))
            except CheckFailed as exc:
                draft.update(exc.files)
                packaged = built_before or (packaged and exc.packaged)
                problem = str(exc)[:MAX_PROBLEM]
                attempt["error"] = problem
                if "reply" in attempt:
                    _write(folder / f"attempt-{number}", {"reply.txt" if exc.whole else "not-whole.txt": attempt.pop("reply")})
                _write(folder / f"attempt-{number}", exc.files)     # the next run may go on with them, see _picked_up
                trouble = _trouble(problem, number, max_attempts, earlier)
                earlier.append(_first_line(problem))
                if not (good and number == max_attempts):
                    continue
                draft, proof = good         # it ran, and only something from the shelf lay idle in it
                _replace_owned(engine, root, draft)
                proof = {**proof, **check(adapter, blueprint_store, project, root)}
            after = _owned_files(engine, root)
            attempt["ok"] = report["ok"] = True
            if shelf:
                report["shelf"] = shelf_use.facts(engine, root, after, shelf.get("use") or ())
            report.update(proof, status="completed", files=[
                {"path": k, "bytes": len(v.encode("utf-8")), "lines": v.count("\n"),
                 "sha256": hashlib.sha256(v.encode("utf-8")).hexdigest(),
                 "changed": before.get(k) != v} for k, v in after.items()])
            return report
        raise CoderError(
            f"no working code after {max_attempts} attempt{'s' if max_attempts != 1 else ''}; "
            "the previous code was "
            f"restored. Last problem: {report['attempts'][-1]['error'][:900]}")
    except Exception as exc:
        report["error"] = str(exc)[:2000]
        raise
    finally:
        if not report["ok"] and on_disk:
            _replace_owned(engine, root, before)
            if engine == "bevy" and packaged:
                # A failed attempt may have replaced the packaged game.
                try:
                    adapter.build(blueprint_store, project["id"], target="windows")
                except Exception:  # noqa: BLE001 - the original error matters more
                    report["rebuild_failed"] = True
        for attempt in report["attempts"]:
            attempt.pop("reply", None)
        report["duration_seconds"] = round(time.time() - started, 1)
        report["finished_at"] = _utcnow()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "run.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
