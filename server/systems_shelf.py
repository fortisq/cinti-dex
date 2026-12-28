"""The shelf of systems: what a build had to write by hand, kept for the next game.

A general system (finding a way round houses, squads and orders, capture points, homing missiles)
is written in a file of its own, `src/game/kit_<name>.rs`, that knows nothing about the game it is
in. When that game has been built and tested, DEX puts these files on its shelf. The plan of the
next game looks there first; what it takes is copied in, and the AI that writes the code gets a
short card of each (what it does, how to use it, what it offers) instead of its whole source. So a
system is paid for once.

A system can also be a whole package, made with care outside of a game: an ocean, a sky, a forest.
Then it is a Rust library with a plugin, its own shaders and pictures; see docs/SYSTEMS_SHELF.md.

    offer(engine, version)          -> what is on the shelf for a new game
    take(names, engine, version, root) -> puts systems into a game, with what they need
    settle(root)                    -> the game builds with the packages it took, so they stay
    give_back(taken, root)          -> takes packages out again that do not build in this game
    drop(names, engine, root)       -> takes out again what the game does not use (shelf_use counts that)
    cards(engine, root, code)       -> the cards of the unchanged ones, for the coder's prompt
    problems(engine, path, text)    -> why a file is no system another game could use
    keep(...)                       -> after a finished build: its systems go onto the shelf
    add(folder)                     -> puts a whole package onto the shelf (also: python systems_shelf.py add <folder>)
    wish(...), wishes()             -> what a game wrote that belongs here and could not be moved yet, and where it lies

On disk: <DEX>/systems/<engine>/<name>/system.json, the source or package/ beside it, older versions
in old/. Nothing is ever deleted here, and a system only replaces another when it is a better
version of it.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import sys
import threading
import tomllib
from pathlib import Path
from typing import Any, Iterable

import config
import safe_write
from coder_failures import strip_code
from dex_util import utcnow

_log = logging.getLogger("dex.systems_shelf")
SCHEMA = "cinti-dex.system/1"
TAKEN = "systems.json"          # in the project: what came from the shelf, and which version
MAX_OFFERED = 40
MAX_CARD = 3_500                # characters of one card
MAX_PACKAGE_CARD = 9_000        # a package has no source the coder could look into
OWN = "## A game that already has its own"      # the last part of USE.md; only a game that has it sees it
MAX_OWN_CARD = 5_000
WISHES = "wishes.json"          # beside the systems of each engine
MAX_PACKAGE_BYTES = 400 * 1024 * 1024
PACKAGES = "systems"            # in the project: Bevy/systems/<name>, and its pictures in Bevy/assets/systems/<name>
_CARGO = ("# >>> systems from the DEX shelf (systems_shelf.py)", "# <<< systems from the DEX shelf")
_LEFT_BEHIND = {".git", "target", ".github", "node_modules", ".idea", ".vscode", "assets"}
KIT = {"bevy": re.compile(r"src/game/kit_([a-z][a-z0-9_]{1,36})\.rs"),
       "godot": re.compile(r"game/kit_([a-z][a-z0-9_]{1,36})\.gd")}
_PATH = {"bevy": "src/game/kit_{}.rs", "godot": "game/kit_{}.gd"}
_COMMENT = {"bevy": "//!", "godot": "##"}
_lock = threading.RLock()


# ---------------------------------------------------------------------------
# One file
# ---------------------------------------------------------------------------

def name_of(engine: str, path: str) -> str | None:
    found = KIT[engine].fullmatch(path) if engine in KIT else None
    return found[1] if found else None


def path_of(engine: str, name: str) -> str:
    return _PATH[engine].format(name)


def _sha(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def head(engine: str, text: str) -> list[str]:
    """The lines at the top that say what the system does and how it is used."""
    mark, lines = _COMMENT[engine], []
    for line in text.replace("\r\n", "\n").split("\n"):
        line = line.strip()
        if line.startswith(mark):
            lines.append(line[len(mark):].strip())
        elif lines or line and not (engine == "godot" and re.match(r"extends|class_name|@tool", line)):
            break
    return lines


def _beside(code: str, start: str = "super") -> list[str]:
    """What a Rust file takes from the files beside it: `use super::{a, kit_b::{C, D}}` counts as well as `super::a::b`."""
    out = []
    for part in re.findall(rf"\b{start}\s*::\s*(\{{[^;]*\}}|\*|\w+)", code):
        if part.startswith("{"):
            part = part[1:-1]
            while (flat := re.sub(r"\{[^{}]*\}", "", part)) != part:
                part = flat
            out += re.findall(r"(?:^|,)\s*(\w+|\*)", part)
        else:
            out.append(part)
    return out


def needs(engine: str, text: str) -> list[str]:
    """The other systems this one is built on."""
    found = _beside(strip_code(engine, text)) if engine == "bevy" else \
        re.findall(r"\bkit_\w+(?=\.gd\b)", re.sub(r"(?m)^\s*#.*", "", text))
    return list(dict.fromkeys(name[4:] for name in found if name.startswith("kit_")))


# Host calls that want the name of a model, a map or a sound, and every game has other ones.
_NAMED = re.compile(r"\b(spawn_model|spawn_map|play_sound|play_at|play_music|play_ambience|DexLoop)\s*\(")


def problems(engine: str, path: str, text: str) -> list[str]:
    """Why another game could not use this file as it is, in words the coder can act on."""
    name = name_of(engine, path)
    if not name:
        return []
    out, code = [], strip_code(engine, text)
    lines = head(engine, text)
    mark = _COMMENT[engine]
    if not lines or len(lines[0]) < 15 or not any(re.match(r"use\b", line, re.I) for line in lines[1:]):
        out.append(f"{path}: a kit_ file begins with `{mark} what it does` in one line and then `{mark} Use: ...`, a few "
                   "lines that say how a game uses it")
    if engine == "bevy":
        tied = sorted({part for part in _beside(code)
                       if not part.startswith("kit_") and not (part == "*" and "mod tests" in code)}
                      | {"game"} & set(_beside(code, "crate")))
        if tied:
            out.append(f"{path}: a kit_ file knows nothing about this game, but it uses `{tied[0]}`. Give it what it needs "
                       "through its own components, resources, messages or parameters, or make it an ordinary file of the game "
                       "without kit_ in its name")
        blank = _blank(text)
        for call in _NAMED.finditer(blank):
            said = re.search(r'"[^"\n]*"', text[call.end():_first(blank, ")", call.end(), len(blank))])
            if said:
                out.append(f"{path}: another game has no {said[0]}, but this kit_ file gives that name to `{call[1]}`. "
                           "Take the name as a parameter or a field")
                break
        if not re.search(r"\bpub\s+(?:fn|struct|enum|trait)\b", code):
            out.append(f"{path}: nothing in it is `pub`, so no game could use it")
    elif (tied := re.search(r"game/(?!kit_)\w+\.gd", text)):
        out.append(f"{path}: a kit_ file knows nothing about this game, but it loads {tied[0]}")
    return out


# ---------------------------------------------------------------------------
# The card
# ---------------------------------------------------------------------------

def _blank(text: str) -> str:
    """The Rust source with comments and texts blanked out at the same length, to count brackets in."""
    pattern = (r'//[^\n]*|/\*.*?\*/|\bb?r(#*)".*?"\1|"(?:\\.|[^"\\])*"|' + r"'(?:\\.|[^'\\\n])'")
    return re.sub(pattern, lambda found: re.sub(r"[^\n]", " ", found[0]), text, flags=re.S)


def _first(code: str, marks: str, start: int, end: int) -> int:
    """The place of the first of `marks` that stands in no ( or [ opened since `start`: not the `;` of `[f32; 3]`."""
    depth = 0
    for at in range(start, end):
        if not depth and code[at] in marks:
            return at
        depth += {"(": 1, "[": 1, ")": -1, "]": -1}.get(code[at], 0)
    return end


def _closing(code: str, start: int) -> int:
    """The place after the bracket that closes the one at `start`."""
    depth = 0
    for at in range(start, len(code)):
        depth += {"{": 1, "}": -1}.get(code[at], 0)
        if not depth:
            return at + 1
    return len(code)


_ITEM = re.compile(r"(?m)^[ \t]*(?:pub\s+(?:async\s+|const\s+)*(?:fn|struct|enum|trait|type|const|static)\b|impl\b)")


def _before(text: str, at: int) -> list[str]:
    """The `///` lines and the derives directly above an item."""
    out = []
    for line in reversed(text[:at].split("\n")[:-1]):
        line = line.strip()
        if line.startswith("///"):
            out.append(line)
        elif line.startswith("#["):
            if line.startswith("#[derive") or line.startswith("#[default"):
                out.append(line)
        else:
            break
    return out[::-1]


def _rust_items(text: str, code: str, start: int, end: int, indent: str = "") -> list[str]:
    out, at = [], start
    while found := _ITEM.search(code, at, end):
        begin = found.start() + len(found[0]) - len(found[0].lstrip())
        stop = _first(code, "{;", begin, end)
        kind = found[0].split()[-1]
        body = _closing(code, stop) if stop < end and code[stop] == "{" else stop + 1
        said = " ".join(text[begin:stop].split())
        if kind == "impl":
            inner = _rust_items(text, code, stop + 1, body - 1, "    ")
            if inner and " for " not in f" {said} ":
                out += [f"{said} {{", *inner, "}"]
        else:
            lines = _before(text, found.start())
            if kind in ("struct", "enum", "trait") and code[stop:stop + 1] == "{":
                block = text[stop + 1:body - 1]
                if kind == "struct":
                    fields = re.findall(r"(?:^|[,{\n])\s*((?:///[^\n]*\n\s*)*pub\s+\w+\s*:\s*(?:[^,\n(<]|\([^)]*\)|<[^>]*>+)+)", "\n" + block)
                    said += " { " + ", ".join(" ".join(re.sub(r"///[^\n]*\n", "", field).split()) for field in fields) + " }"
                else:
                    said += " { " + " ".join(re.sub(r"//[^\n]*", "", block).split()) + " }"
            elif kind in ("const", "static", "type", "struct"):
                if kind in ("const", "static") and len(said) > 200:
                    said = said.partition(" = ")[0]     # a long table: its name and type are enough
                said += ";" if not said.endswith(";") else ""
            out += [indent + line for line in (*lines, said)]
        at = max(body, found.end())
    return out


def _offers(engine: str, text: str) -> list[str]:
    """Everything a game can use of it, each with its form."""
    if engine == "bevy":
        code = _blank(text)
        cut = re.search(r"#\[cfg\(test\)\]", code)
        return _rust_items(text, code, 0, cut.start() if cut else len(code))
    return [line.rstrip() for line in text.split("\n")
            if re.match(r"(?:static )?func [a-z]|signal |class_name |const [A-Z]|@export|enum ", line)]


def _forms(engine: str, text: str) -> set[str]:
    """The same without words and values: what another file that calls it relies on."""
    return {re.sub(r"^(\s*(?:pub )?(?:const|static) .*?) :?= .*", r"\1", line).rstrip(";")
            for line in _offers(engine, text.replace("\r\n", "\n")) if not re.match(r"\s*(?:///|#\[)", line)}


def card(engine: str, text: str) -> str:
    """What a game has to know to use the system: its own words, and everything it offers."""
    text = text.replace("\r\n", "\n")
    out = "\n".join([*head(engine, text), "It offers:", *_offers(engine, text)])
    return out if len(out) <= MAX_CARD else out[:MAX_CARD].rsplit("\n", 1)[0] + "\n(and more)"


def _names(engine: str, text: str) -> set[str]:
    """The names a game may already be using."""
    pattern = (r"\bpub\s+(?:const\s+|async\s+)*(?:fn|struct|enum|trait|type|const|static)\s+(\w+)" if engine == "bevy"
               else r"(?m)^(?:static )?(?:func|signal|const|enum)\s+(?!_)(\w+)")
    return set(re.findall(pattern, strip_code(engine, text)))


# ---------------------------------------------------------------------------
# The shelf
# ---------------------------------------------------------------------------

def _folder(engine: str, name: str) -> Path:
    return config.SYSTEMS_ROOT / engine / name


def _minor(version: str) -> str:
    """"0.20.1" -> "0.20": a system fits every game of the same engine generation."""
    return ".".join(str(version or "").split(".")[:2])


def _older(one: str, other: str) -> bool:
    """Is `one` an older engine generation than `other`? 0.9 comes before 0.20; nobody knows with an empty one."""
    first, second = ([int(number) for number in re.findall(r"\d+", _minor(version))] for version in (one, other))
    return bool(first and second) and first < second


def _read(engine: str, name: str) -> tuple[dict, str] | None:
    """What the shelf says about a system, and its source. None when it is not whole."""
    folder = _folder(engine, name)
    try:
        about = json.loads((folder / "system.json").read_text(encoding="utf-8"))
        text = (folder / ("USE.md" if about.get("form") == "package" else Path(path_of(engine, name)).name)
                ).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None
    if about.get("schema") != SCHEMA or about.get("sha256") != _sha(text):
        _log.warning("system %s/%s on the shelf is damaged and stays out of new games", engine, name)
        return None
    return about, text


def offer(engine: str, version: str = "") -> list[dict]:
    """The systems a new game can take, whole packages first, then the most used ones. One that is built on
    something that is not among them stays out."""
    root, out = config.SYSTEMS_ROOT / engine, []
    if engine not in KIT or not root.is_dir():
        return out
    for folder in sorted(root.iterdir()):
        found = _read(engine, folder.name) if (folder / "system.json").is_file() else None
        if found and (not version or _minor(found[0]["engine_version"]) == _minor(version)):
            out.append(found[0])
    while lame := [item for item in out if set(item.get("needs") or []) - {other["name"] for other in out}]:
        out = [item for item in out if item not in lame]
    return sorted(out, key=lambda item: (not is_package(item), -len(item["games"]), item["name"]))


def is_package(item: dict) -> bool:
    return item.get("form") == "package"


def planner_lines(systems: Iterable[dict]) -> list[str]:
    """One line each, the way the plan of a new game sees them."""
    out = []
    for item in list(systems)[:MAX_OFFERED]:
        games = item["games"]
        proof = f"; works in {', '.join(games[:2])}" + (f" and {len(games) - 2} more" if len(games) > 2 else "") if games else ""
        out.append(f"- {item['name']}: {item['what']}" + (
            f" (a large finished package{proof})" if is_package(item) else f" ({item['lines']} lines{proof})"))
    return out


def _taken(root: Path) -> dict[str, dict]:
    try:
        value = json.loads((root / TAKEN).read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _note(root: Path, known: dict[str, dict]) -> None:
    safe_write.text(root / TAKEN, json.dumps(known, indent=2) + "\n")


def _remove(engine: str, name: str, root: Path) -> None:
    for folder in (root / PACKAGES / name, root / "assets" / PACKAGES / name):
        shutil.rmtree(folder, ignore_errors=True)
    (root / path_of(engine, name)).unlink(missing_ok=True)


def take(names: Iterable[str], engine: str, version: str, root: Path, *, unused: Iterable[str] = ()) -> list[dict]:
    """Copy systems into a game, with everything they are built on. A file the game already has stays, and what
    is built on another version of it is not taken: it could call what this one does not have.

    ``root`` is the source folder of the engine, the one with `src` or `game` in it. A package and what came
    with it is "untried" until `settle` or `give_back`: when the process ends before that, nobody knows
    whether the game builds with it, so the next call begins with it anew.

    ``unused``: systems that lie in the game and that no line of it names. Of these it gets what stands on the shelf today: a
    copy from last month has no part for games that did it by hand, and nothing hangs on it.
    """
    names = list(dict.fromkeys(names))
    there = {item["name"]: item for item in offer(engine, version)}
    known, got = _taken(root), []
    stale = [name for name in unused if name in names and name in there and name in known and any(known[name].get(key) != there[name][key] for key in ("version", "sha256"))]
    if stale and (gone := drop(stale, engine, root)):
        _log.info("an older copy that nothing used is replaced: %s", ", ".join(gone))
        known = _taken(root)
    untried = [name for name, item in known.items() if item.get("untried")]
    for name in untried:
        _remove(engine, name, root)
        del known[name]

    def place(name: str) -> tuple[Path, Path]:
        return root / path_of(engine, name), root / PACKAGES / name

    def another(name: str) -> bool:
        path, package = place(name)
        if is_package(there[name]):
            return path.exists() or package.exists() and (known.get(name) or {}).get("version") != there[name]["version"]
        return package.exists() or path.exists() and _sha(path.read_text(encoding="utf-8", errors="replace")) != there[name]["sha256"]

    for name in names:
        if name not in there or any(path.exists() for path in place(name)):
            continue
        whole = [name]
        for each in whole:      # grows while it runs: what it is built on, and what that is built on
            whole += [need for need in there[each].get("needs") or [] if need not in whole]
        other = [need for need in whole if another(need)]
        if other:
            _log.warning("%s stays on the shelf: it is built on %s, and %s has another version of that",
                         name, other[0], root)
            continue
        fresh = {each: _read(engine, each) for each in whole if not any(path.exists() for path in place(each))}
        if None in fresh.values():      # another build is just putting a better version there
            continue
        trial = {"untried": True} if any(is_package(about) for about, _text in fresh.values()) else {}
        for each, (about, text) in reversed(fresh.items()):
            path = place(each)[0]
            known[each] = {"sha256": about["sha256"], "version": about["version"], **trial}
            if is_package(about):
                _note(root, known)      # before the long copying, which may break off
                _copy_package(_folder(engine, each) / "package", root, each)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8", newline="\n")
        got += [about for about, _text in fresh.values()]
    if got or untried:
        _note(root, known)
        if untried or any(is_package(item) for item in got):
            link(root)
    return got


def settle(root: Path) -> None:
    """The game builds with everything it took."""
    _note(root, {name: {key: value for key, value in item.items() if key != "untried"} for name, item in _taken(root).items()})


def blamed(taken: list[dict], root: Path, words: str) -> list[str]:
    """Which of the packages just taken a failed build speaks of, by their crates and folders; [] when it names none of them. A
    crate that is used by another one of them stands in its lines too, so the one whose own code has the error comes first."""
    crates = {name: crate for crate, name in _crates(root).items()}
    named = [item["name"] for item in taken if is_package(item)]
    for pattern in (r"could not compile `{0}`", r"systems[\\/]{1}[\\/]", r"\b{0}\b"):
        found = [name for name in named if any(re.search(pattern.format(re.escape(crate), re.escape(name)), words) for crate in {crates.get(name, name), *_inner_crates(root, name)})]
        if found:
            return found
    return []


def _inner_crates(root: Path, name: str) -> set[str]:
    """The names of all crates in a package: the one the game uses is often built on a second one."""
    found = set()
    for sheet in sorted((root / PACKAGES / name).rglob("Cargo.toml")):
        found |= {crate.replace("-", "_") for crate in re.findall(r'(?m)^name\s*=\s*"([^"]+)"', sheet.read_text(encoding="utf-8", errors="replace"))[:1]}
        found |= {crate.replace("_", "-") for crate in found}
    return found


def give_back(taken: list[dict], root: Path, only: Iterable[str] = ()) -> list[str]:
    """The game does not build with the packages among ``taken``, or with ``only`` these of them: they go out of it again, and
    so does what is built on them. Returns the names of all that went. The others stay on trial."""
    named = set(only)
    gone = {item["name"] for item in taken if is_package(item) and (not named or item["name"] in named)}
    while more := {item["name"] for item in taken if gone & set(item.get("needs") or [])} - gone:
        gone |= more
    for item in taken:
        if item["name"] in gone:
            _remove(item["engine"], item["name"], root)
    _note(root, {name: item for name, item in _taken(root).items() if name not in gone})
    if not named:
        settle(root)
    link(root)
    return sorted(gone)


def drop(names: Iterable[str], engine: str, root: Path) -> list[str]:
    """Take systems out of a game that does not use them. What another one that stays is built on stays too. Returns what went."""
    known = _taken(root)
    gone = {name for name in names if name in known}
    while kept := {need for name in known if name not in gone for need in (_read(engine, name) or ({}, ""))[0].get("needs") or []} & gone:
        gone -= kept
    for name in gone:
        _remove(engine, name, root)
    if gone:
        _note(root, {name: item for name, item in known.items() if name not in gone})
        if engine == "bevy" and (root / "Cargo.toml").is_file():
            link(root)
    return sorted(gone)


def _copy_package(source: Path, root: Path, name: str) -> None:
    """Its crates beside the game, its pictures and sounds among those of the game."""
    target, beside = root / PACKAGES / name, root / PACKAGES / f".{name}.new"
    shutil.rmtree(beside, ignore_errors=True)
    shutil.copytree(source, beside, ignore=lambda folder, names: {
        item for item in names if Path(folder) == source and item == "assets"})
    if (source / "assets").is_dir():
        shutil.copytree(source / "assets", root / "assets" / PACKAGES / name, dirs_exist_ok=True)
    os.replace(beside, target)


def cargo_lines(root: Path, *, untried: bool = False) -> str:
    """What the game's Cargo.toml needs for the packages it took; "" without any. ``untried``: also for those on trial."""
    lines, known = [], _taken(root)
    for folder in sorted((root / PACKAGES).glob("[a-z]*")) if (root / PACKAGES).is_dir() else []:
        if (known.get(folder.name) or {}).get("untried") and not untried:
            continue
        try:
            about = json.loads((folder / "dex-system.json").read_text(encoding="utf-8"))
            place = "/".join(part for part in (PACKAGES, folder.name, about.get("crate_path") or ".") if part != ".")
            lines.append(f'{about["crate"]} = {{ path = "{place}" }}')
        except (OSError, ValueError, KeyError):
            _log.warning("the package %s in %s is not whole and is not linked", folder.name, root)
    return "\n".join([_CARGO[0], *lines, _CARGO[1]]) + "\n" if lines else ""


def link(root: Path) -> None:
    """Name the packages of a game in its Cargo.toml. The dependencies are the last part of that file."""
    path = root / "Cargo.toml"
    text = path.read_text(encoding="utf-8")
    kept = re.sub(re.escape(_CARGO[0]) + r".*?" + re.escape(_CARGO[1]) + r"\n?", "", text, flags=re.S).rstrip("\n") + "\n"
    new = kept + ("\n" + block if (block := cargo_lines(root, untried=True)) else "")
    if new != text:
        safe_write.text(path, new)


def split_own(use: str) -> tuple[str, str]:
    """USE.md as every game sees it, and the part for a game that did the same by hand before."""
    use, mark, own = use.replace("\r\n", "\n").partition("\n" + OWN)
    return use.strip(), (mark + own).strip()


def cards(engine: str, root: Path, code: dict[str, str], *, mind: str = "", own: Iterable[str] = ()) -> dict[str, str]:
    """{path or package: card} for what a game took from the shelf and has not changed since.

    ``mind`` is the text of the job and of what went wrong with it. A file that is to be changed or
    that a message of the compiler points at is no card: the coder has to see it whole. The same goes for every
    file when a test found a fault or nobody planned the job, because then nobody can say in which file it is.
    ``own``: the systems that take over now from code of the game; only then their card says how that goes.
    """
    if engine not in KIT:
        return {}
    known, out = _taken(root), {}
    for name in known:
        try:
            sheet = root / PACKAGES / name
            crate = json.loads((sheet / "dex-system.json").read_text(encoding="utf-8"))["crate"]
            use, instead = split_own((sheet / "USE.md").read_text(encoding="utf-8"))
            out[crate] = use[:MAX_PACKAGE_CARD] + ("\n\n" + instead[:MAX_OWN_CARD] if instead and name in own else "")
        except (OSError, ValueError, KeyError):
            pass
    if re.match(r"JOB(?:, SMALLER VERSION)?: (?:Repair the game|Your change)\n", mind):
        return out
    to_change = " ".join(re.findall(r"(?i)\bchange\b(?:[^.;\n]|\.(?=\w))*", mind))     # to the end of that sentence
    open_ones = set(re.findall(r"\bkit_([a-z][a-z0-9_]*)", to_change)) | set(
        re.findall(r"\bkit_([a-z][a-z0-9_]*)\.(?:rs|gd)(?=:\d)", mind))
    for path, text in code.items():
        name = name_of(engine, path)
        if name and name not in open_ones and (known.get(name) or {}).get("sha256") == _sha(text):
            out[path] = card(engine, text)
    return out


def wired(engine: str, code: dict[str, str]) -> set[str]:
    """The systems the game really uses, not only has."""
    whole = "\n".join(strip_code(engine, text) if engine == "bevy" else text for text in code.values())
    pattern = r"\bmod\s+kit_(\w+)\s*;" if engine == "bevy" else r"game/kit_(\w+)\.gd"
    return set(re.findall(pattern, whole))


def _crates(root: Path) -> dict[str, str]:
    """{name of the crate in the code: package} for the packages a game took."""
    out = {}
    for sheet in sorted((root / PACKAGES).glob("[a-z]*/dex-system.json")):
        try:
            out[json.loads(sheet.read_text(encoding="utf-8"))["crate"].replace("-", "_")] = sheet.parent.name
        except (OSError, ValueError, KeyError, AttributeError):
            pass
    return out


def keep(engine: str, version: str, root: Path, code: dict[str, str], game: str, *,
         used: Iterable[str] | None = None) -> dict[str, list[dict]]:
    """A game is finished and was tested: its systems go onto the shelf, each one only with all it is built on.

    Returns {"new": [...], "better": [...], "again": [...], "not": [{"name", "why"}]}.
    ``used``: only these names, when it is known that the rest of them did not work.
    """
    out: dict[str, list[dict]] = {"new": [], "better": [], "again": [], "not": []}
    if engine not in KIT:
        return out
    known, crates = _taken(root), _crates(root)
    ready: dict[str, tuple[str, dict, str, tuple[dict, str] | None]] = {}   # {name: (kind, about, text, the old one)}

    def refuse(name: str, why: str) -> None:
        out["not"].append({"name": name, "why": why})

    def as_here(name: str) -> bool:
        """The shelf has it the way this game uses it."""
        found, own = _read(engine, name), code.get(path_of(engine, name))
        if found and own is None:
            return is_package(found[0]) and (known.get(name) or {}).get("version") == found[0]["version"]
        return bool(found) and found[0]["sha256"] == _sha(own)

    def in_the_way(name: str) -> str:
        """Why the next game could not run with it, or with what is on the shelf already."""
        kind, about, text, old = ready[name]
        for need in about.get("needs") or []:
            if need not in ready and not as_here(need):
                return f"is built on {need}, which is not on the shelf"
        if kind == "better" and _forms(engine, old[1]) - _forms(engine, text):
            for item in offer(engine, version):     # nobody has tried these with the new form
                if name in (item.get("needs") or []) and item["name"] not in ready:
                    return f"it has another form now, and {item['name']} on the shelf is built on the one from before"
        return ""

    with _lock:
        for path, text in sorted(code.items()):
            name = name_of(engine, path)
            if not name or used is not None and name not in used:
                continue
            why = problems(engine, path, text)
            if why:
                refuse(name, why[0])
                continue
            old = _read(engine, name)
            same = bool(old) and old[0]["sha256"] == _sha(text)
            # What was made for an older engine generation makes room; the other way round it never does.
            outdated = bool(old) and not is_package(old[0]) and _older(old[0]["engine_version"], version)
            if same and not outdated:
                ready[name] = ("again", old[0], text, None)
                continue
            number, grown = 1, False
            if old:
                came_from = {} if is_package(old[0]) else known.get(name) or {}
                grown = same or came_from.get("sha256") == old[0]["sha256"]
                lost = sorted(_names(engine, old[1]) - _names(engine, text))
                if not grown and not outdated:
                    refuse(name, "another system with this name is already on the shelf")
                    continue
                if _older(version, old[0]["engine_version"]):
                    refuse(name, "the one on the shelf is for a newer version of the engine")
                    continue
                if lost and _minor(old[0]["engine_version"]) == _minor(version):
                    refuse(name, f"this version no longer has {', '.join(lost[:3])}")
                    continue
                number = int(old[0]["version"]) + 1
            elif (_folder(engine, name) / "system.json").exists():
                refuse(name, "the one on the shelf with this name is damaged")
                continue
            lines, bare = head(engine, text), strip_code(engine, text)
            built_on = [need for need in needs(engine, text) if need != name] + [
                package for crate, package in crates.items() if re.search(rf"\b{re.escape(crate)}\s*(?:::|\bas\b)", bare)]
            about = {"schema": SCHEMA, "name": name, "engine": engine, "engine_version": str(version),
                     "version": number, "what": re.sub(r"\s+", " ", lines[0])[:200], "file": Path(path).name,
                     "lines": text.count("\n"), "sha256": _sha(text), "needs": built_on,
                     "games": [*old[0]["games"]] if grown else [],
                     "written_for": old[0]["written_for"] if grown else game,
                     "licence": "Written by DEX for its owner", "at": utcnow()}
            ready[name] = ("better" if old else "new", about, text, old)
        # Without what it is built on it would break the next game. So that goes first, and then what is built on it in turn.
        while lame := {name: why for name in ready if (why := in_the_way(name))}:
            for name, why in lame.items():
                del ready[name]
                refuse(name, why)
        for name, (kind, about, text, old) in ready.items():
            if old:
                before = _folder(engine, name) / "old" / f"{old[0]['version']}{Path(about['file']).suffix}"
                before.parent.mkdir(exist_ok=True)
                before.write_text(old[1], encoding="utf-8", newline="\n")
            if kind != "again" or game not in about["games"]:
                about["games"] += [game] if game not in about["games"] else []
                _store(engine, name, about, text)
            out[kind].append(about)
            known[name] = {"sha256": about["sha256"], "version": about["version"]}
    if ready and root.is_dir():     # so the game can bring a better version of its own systems later
        _note(root, known)
    return out


def add(folder: Path) -> dict:
    """Put a whole package onto the shelf. Raises ValueError with what is missing.

    ``folder`` holds `dex-system.json` {"name", "what", "crate", "crate_path"?, "licence", "look"?},
    `USE.md` (how a game uses it, the only thing the coder will see), the crates, and the pictures
    and sounds in `assets/`. "called" {"en", "de"} is its short name for people. USE.md ends with the part `OWN`:
    without it the package goes onto the shelf all the same, and "lacks" says there that it is missing.
    """
    folder, engine = Path(folder), "bevy"
    wrong: list[str] = []
    try:
        sheet = json.loads((folder / "dex-system.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{folder} has no readable dex-system.json ({exc})") from None
    name = str(sheet.get("name") or "")
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,36}", name):
        wrong.append('"name" must be small letters, digits and _')
    if len(str(sheet.get("what") or "")) < 20:
        wrong.append('"what" must say in one sentence what the system does')
    if not sheet.get("licence"):
        wrong.append('"licence" is missing')
    try:
        use = (folder / "USE.md").read_text(encoding="utf-8")
    except OSError:
        use = ""
    # A package may also come into a game with one macro of its own: `ocean::sail!(app, ..)`.
    if len(use) < 300 or not re.search(r"add_plugins|::\w+!\(\s*app\b", use):
        wrong.append("USE.md must show how a game adds the plugin (add_plugins, or a macro that takes the app) and uses it, with every name it may call")
    common, own = split_own(use)
    if len(common) > MAX_PACKAGE_CARD:
        wrong.append(f"USE.md has {len(common)} characters, at most {MAX_PACKAGE_CARD} reach the coder")
    if len(own) > MAX_OWN_CARD:
        wrong.append(f'the part "{OWN[3:]}" of USE.md has {len(own)} characters, at most {MAX_OWN_CARD} reach the coder')
    called = {key: str(value).strip() for key, value in (sheet.get("called") or {}).items() if str(value).strip()} if isinstance(sheet.get("called"), dict) else {}
    lacks = ([f'USE.md has no part "{OWN[3:]}": what to keep, what to delete, how names map'] if len(own) < 300 else []) + (
        [] if {"en", "de"} <= set(called) else ['"called" {"en": .., "de": ..} is missing: a short name for people, in both languages'])
    crate_dir = (folder / (sheet.get("crate_path") or ".")).resolve()
    version = ""
    if not crate_dir.is_relative_to(folder.resolve()):
        wrong.append('"crate_path" leads out of the folder')
    else:
        try:
            cargo = tomllib.loads((crate_dir / "Cargo.toml").read_text(encoding="utf-8"))
            if (cargo.get("package") or {}).get("name") != sheet.get("crate"):
                wrong.append('"crate" is not the name in its Cargo.toml')
            if not (crate_dir / ((cargo.get("lib") or {}).get("path") or "src/lib.rs")).is_file():
                wrong.append("the crate is a program and no library: it needs src/lib.rs with a plugin")
            wants = (cargo.get("dependencies") or {}).get("bevy")
            version = str(wants.get("version") if isinstance(wants, dict) else wants or "").lstrip("^=~ ")
            if not re.match(r"\d+\.\d+", version):
                wrong.append("its Cargo.toml must name the Bevy version it is made for")
        except (OSError, tomllib.TOMLDecodeError) as exc:
            wrong.append(f"its Cargo.toml cannot be read ({exc})")
    files = [path for path in folder.rglob("*") if path.is_file()
             and not _LEFT_BEHIND - {"assets"} & set(path.relative_to(folder).parts)]
    size = sum(path.stat().st_size for path in files)
    if size > MAX_PACKAGE_BYTES:
        wrong.append(f"it is {size // 1024 ** 2} MB large, at most {MAX_PACKAGE_BYTES // 1024 ** 2} MB fit")
    secret = [path.name for path in files if re.search(r"(?i)^\.env|\.pem$|\.key$|credentials", path.name)]
    if secret:
        wrong.append(f"it holds files that may be secret: {', '.join(secret[:3])}")
    if name and (same := _same_version(folder, _folder(engine, name) / "package")):
        wrong.append(f"{', '.join(same)}: its code is another one than on the shelf and its version is the same. Raise the version in its Cargo.toml: all games "
                     "share what is compiled, and a game would get the old code under the new name")
    if wrong:
        raise ValueError(f"{folder.name} cannot go onto the shelf yet:\n" + "\n".join(f"- {line}" for line in wrong))
    with _lock:
        shelf = _folder(engine, name)
        old = _read(engine, name)
        if (shelf / "system.json").exists() and not (old and is_package(old[0])):
            raise ValueError(f"something else named {name} is already on the shelf")
        number = int(old[0]["version"]) + 1 if old else 1
        beside = shelf / "package.new"
        shutil.rmtree(beside, ignore_errors=True)
        for path in files:
            target = beside / path.relative_to(folder)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        if old:
            before = shelf / "old" / str(old[0]["version"])
            before.parent.mkdir(exist_ok=True)
            os.replace(shelf / "package", before)
        os.replace(beside, shelf / "package")
        about = {"schema": SCHEMA, "name": name, "form": "package", "engine": engine, "engine_version": version, "version": number,
                 "what": re.sub(r"\s+", " ", str(sheet["what"]))[:300], "crate": sheet["crate"],
                 "crate_path": sheet.get("crate_path") or ".", "look": sheet.get("look") or "any", "file": "USE.md",
                 "lines": sum(path.read_text(encoding="utf-8", errors="replace").count("\n") for path in files if path.suffix == ".rs"),
                 "bytes": size, "sha256": _sha(use), "needs": [], "games": old[0]["games"] if old else [], "written_for": "",
                 "licence": str(sheet["licence"]), "at": utcnow(), **({"called": called} if called else {}), **({"lacks": lacks} if lacks else {})}
        _store(engine, name, about, use)
    return about


def _same_version(new: Path, old: Path) -> list[str]:
    """The crates of a package whose code has changed since it went onto the shelf, but not their version."""
    def crate(sheet: Path) -> tuple[str, dict[str, bytes]]:
        about = tomllib.loads(sheet.read_text(encoding="utf-8")).get("package") or {}
        return str(about.get("version")), {path.relative_to(sheet.parent).as_posix(): path.read_bytes().replace(b"\r\n", b"\n")
                                           for path in (sheet.parent / "src").rglob("*.rs")}
    out = []
    for sheet in sorted(new.rglob("Cargo.toml")):
        there = old / sheet.relative_to(new)
        if {"target", "vendor"} & set(sheet.relative_to(new).parts) or not there.is_file():
            continue
        try:
            (version, code), (before, other) = crate(sheet), crate(there)
        except (OSError, ValueError):
            continue
        if version == before and code != other:
            out.append(sheet.parent.name)
    return out


def used(engine: str, root: Path, game: str, names: Iterable[str] | None = None) -> None:
    """A tested game runs with these packages: that is worth knowing for the next one. ``names``: those it really uses."""
    for name in _taken(root) if names is None else [name for name in _taken(root) if name in set(names)]:
        with _lock:
            found = _read(engine, name)
            if found and is_package(found[0]) and game not in found[0]["games"]:
                found[0]["games"].append(game)
                _store(engine, name, *found)


def _store(engine: str, name: str, about: dict, text: str) -> None:
    folder = _folder(engine, name)
    folder.mkdir(parents=True, exist_ok=True)
    source, sheet = folder / ("USE.md" if is_package(about) else Path(path_of(engine, name)).name), folder / "system.json"
    # The source first: after a crash in between, the check sum tells that they do not belong together.
    for target, value in ((source, text), (sheet, json.dumps(about, indent=2, ensure_ascii=False) + "\n")):
        beside = target.with_name(target.name + ".new")
        safe_write.text(beside, value)
        os.replace(beside, target)


def wishes(engine: str = "bevy") -> list[dict]:
    """What games wrote by hand, another one could use, and nobody has moved onto the shelf yet; the newest first."""
    try:
        found = json.loads((config.SYSTEMS_ROOT / engine / WISHES).read_text(encoding="utf-8"))
        return [item for item in found if isinstance(item, dict)] if isinstance(found, list) else []
    except (OSError, ValueError):
        return []


def wish(engine: str, game: str, folder: Path, found: list[dict]) -> list[dict]:
    """Write down files (shelf_use.general) that belong onto the shelf: which game has them and where. Returns what is new."""
    with _lock:
        known = wishes(engine)
        names = {(item.get("game"), item.get("path")) for item in known}
        new = [{"game": game, "folder": str(folder), "at": utcnow(), **{key: item[key] for key in ("path", "lines", "what", "work", "free")}}
               for item in found if (game, item["path"]) not in names]
        if new:
            (config.SYSTEMS_ROOT / engine).mkdir(parents=True, exist_ok=True)
            safe_write.text(config.SYSTEMS_ROOT / engine / WISHES, json.dumps([*new, *known][:200], indent=1, ensure_ascii=False) + "\n")
    return new


def as_modules() -> list[dict[str, Any]]:
    """The same systems for the page that lists everything on DEX's shelf (kits.KitRegistry)."""
    out = []
    for engine, label in (("bevy", "Bevy"), ("godot", "Godot")):
        for item in offer(engine):
            folder = _folder(engine, item["name"])
            out.append({
                "id": f"SYS-{engine}-{item['name'].replace('_', '-')}", "kind": "module", "name": item["name"].replace("_", " "),
                "capability": item["name"].replace("_", "-"), "engine": label, "licence": item["licence"], "stars": 0,
                "source_url": "", "description": item["what"], "use_as": "A finished system for a new game",
                "fetched": item["at"][:10], "root": str(folder), "licence_path": "", "capability_path": str(folder / "system.json"),
                "status": "available", "linked_kit_id": "", "notes": f"Works in {', '.join(item['games'])}"})
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["wishes"]:
        for item in wishes():
            print(f"{item['game']}: {item['folder']} {item['path']} ({item['lines']} lines): {item['what']}")
        raise SystemExit(0)
    if len(sys.argv) != 3 or sys.argv[1] != "add":
        raise SystemExit("python systems_shelf.py add <folder with dex-system.json, USE.md and the crates>\npython systems_shelf.py wishes")
    try:
        done = add(Path(sys.argv[2]))
    except ValueError as problem:
        raise SystemExit(str(problem)) from None
    print(f"{done['name']} is on the shelf now (version {done['version']}, for Bevy {done['engine_version']}).")
    for line in done.get("lacks") or []:
        print(f"Still missing: {line}.")
