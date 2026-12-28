"""Whose free code is compiled into a Bevy game, and what its licences ask of a finished program.

    of(bevy_dir, target)  -> (pieces, unknown)

Cargo.lock names every library of every system a game could run on. Here only those are followed
that are compiled into the program for `target`: no code for other systems, none that only helps to
compile. Of "MIT OR Apache-2.0" the licence that asks for less is taken. A piece whose licence asks
nothing of a program (CC0, Zlib...) is left out; one whose licence cannot be read is in `unknown`.
"""

from __future__ import annotations

import os
import re
import tomllib
from pathlib import Path
from typing import Iterator, NamedTuple

NOTHING, ITS_TEXT, ITS_NAMES, ITS_SOURCE, UNKNOWN = 0, 1, 2, 3, 9
ASKS = {
    **dict.fromkeys(("0BSD", "MIT-0", "CC0-1.0", "Unlicense", "Zlib", "BSL-1.0", "Apache-2.0 WITH LLVM-exception"), NOTHING),
    "Apache-2.0": ITS_TEXT,
    **dict.fromkeys(("MIT", "ISC", "BSD-2-Clause", "BSD-3-Clause", "Unicode-3.0"), ITS_NAMES),
    "MPL-2.0": ITS_SOURCE,
}
# Words that only stand in the full text of a licence, not in a file that merely mentions it.
MARKS = {
    "MIT": "permission is hereby granted, free of charge, to any person obtaining a copy of this software", "ISC": "permission to use, copy, modify, and",
    "BSD-2-Clause": "redistribution and use in source and binary forms", "BSD-3-Clause": "redistribution and use in source and binary forms",
    "Unicode-3.0": "unicode license v3", "Apache-2.0": "end of terms and conditions",
}
_SYSTEMS = {
    "windows": ("x86_64-pc-windows-msvc", {"windows", 'target_os="windows"', 'target_family="windows"', 'target_env="msvc"', 'target_vendor="pc"'}),
    "linux": ("x86_64-unknown-linux-gnu", {"unix", 'target_os="linux"', 'target_family="unix"', 'target_env="gnu"', 'target_vendor="unknown"'}),
}
_BOTH = {'target_arch="x86_64"', 'target_pointer_width="64"', 'target_endian="little"', 'target_feature="sse2"', "panic=\"unwind\"",
         *(f'target_has_atomic="{size}"' for size in ("8", "16", "32", "64", "ptr"))}


class Piece(NamedTuple):
    name: str
    version: str
    by: str
    licence: str         # "MIT", or "MIT and Unicode-3.0" when both hold
    link: str
    papers: tuple[tuple[str, str], ...]      # (licence, its text as it lies beside the code)


def less(expression: str) -> tuple[str, ...]:
    """The licences to keep: of "A OR B" the one that asks for less, of "A AND B" both."""
    words = re.findall(r"[()]|[\w.+-]+(?: WITH [\w.-]+)?", expression.replace("/", " OR "))

    def either() -> tuple[str, ...]:
        found = [both()]
        while words and words[0].upper() == "OR":
            words.pop(0)
            found.append(both())
        return min(found, key=lambda names: max(map(_asks, names), default=UNKNOWN))

    def both() -> tuple[str, ...]:
        found = one()
        while words and words[0].upper() == "AND":
            words.pop(0)
            found += one()
        return tuple(dict.fromkeys(found))

    def one() -> tuple[str, ...]:
        word = words.pop(0) if words else ""
        if word != "(":
            return (word,) if word not in ("", ")") else ()
        inside = either()
        if words:
            words.pop(0)
        return inside

    return either()


def _asks(name: str) -> int:
    return ASKS.get(name, UNKNOWN)


def runs_on(condition: str, target: str) -> bool:
    """Is code under this condition of a Cargo.toml, such as cfg(all(unix, not(...))), compiled for the target?"""
    triple, facts = _SYSTEMS[target]
    if not condition.startswith("cfg("):
        return condition == triple
    words = re.findall(r'[(),]|\w+(?:\s*=\s*"[^"]*")?', condition[4:-1])

    def true() -> bool:
        word = re.sub(r"\s*=\s*", "=", words.pop(0)) if words else ""
        if word not in ("all", "any", "not") or not words or words[0] != "(":
            return word == "true" or word in facts or word in _BOTH
        words.pop(0)
        inside = []
        while words and words[0] != ")":
            if words[0] == ",":
                words.pop(0)
                continue
            inside.append(true())
        if words:
            words.pop(0)
        return all(inside) if word == "all" else any(inside) if word == "any" else not any(inside)

    return true()


def _toml(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _registries() -> list[Path]:
    """Where Cargo keeps the source of the libraries it compiles."""
    root = Path(os.environ.get("CARGO_HOME") or Path.home() / ".cargo") / "registry" / "src"
    return sorted(root.iterdir()) if root.is_dir() else []


def _needs(about: dict, target: str) -> set[str]:
    """The libraries this one is compiled with on the target, not those of its tests or of its own building."""
    tables = [about.get("dependencies") or {}]
    tables += [table.get("dependencies") or {} for where, table in (about.get("target") or {}).items() if runs_on(where, target)]
    return {str(row.get("package") or name) if isinstance(row, dict) else name for table in tables for name, row in table.items()}


def _compiled_in(bevy_dir: Path, target: str) -> Iterator[tuple[dict, Path | None, dict]]:
    """(its lines in Cargo.lock, the folder with its source, its Cargo.toml) of everything in the program that comes from outside."""
    packages = _toml(bevy_dir / "Cargo.lock").get("package") or []
    named: dict[str, list[dict]] = {}
    for package in packages:
        named.setdefault(package["name"], []).append(package)
    game = str((_toml(bevy_dir / "Cargo.toml").get("package") or {}).get("name") or "")
    places, waiting, seen = _registries(), list(named.get(game) or []), set()
    while waiting:
        package = waiting.pop()
        key = (package["name"], package.get("version"))
        if key in seen:
            continue
        seen.add(key)
        needs = None
        if "source" in package:             # without one it is the game itself, or a part that lies in its own folder
            folder = next((place / "{}-{}".format(*key) for place in places if (place / "{}-{}".format(*key)).is_dir()), None)
            about = _toml(folder / "Cargo.toml") if folder else {}
            if (about.get("lib") or {}).get("proc-macro") or (about.get("lib") or {}).get("proc_macro"):
                continue                    # it helps the compiler and is not in the program, nor is what it needs
            yield package, folder, about
            needs = _needs(about, target) if about else None
        for line in package.get("dependencies") or []:
            name, _, version = line.partition(" ")
            if needs is None or name in needs:
                waiting += [other for other in named.get(name) or [] if not version or other.get("version") == version.split(" ")[0]]


def _paper(folder: Path, licence: str) -> str:
    """The text of this licence as it lies beside the code, "" when there is none."""
    found = []
    for path in sorted(folder.iterdir()):
        if path.is_file() and re.match(r"(?i)(licen[cs]e|copying|copyright|unlicense)", path.name) and path.stat().st_size < 200_000:
            text = path.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")
            if MARKS.get(licence, "\0") in " ".join(text.lower().split()):
                found.append(text)
    return min(found, key=len, default="")


def _notice(folder: Path) -> str:
    """What the Apache licence wants to travel along beside its own text."""
    return "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in sorted(folder.iterdir())
                     if path.is_file() and re.match(r"(?i)notice", path.name) and path.stat().st_size < 50_000)


def of(bevy_dir: str | Path, target: str = "windows") -> tuple[list[Piece], list[str]]:
    """(the pieces whose licence asks for something, the names of those whose licence is not known)."""
    pieces, unknown = [], []
    for package, folder, about in _compiled_in(Path(bevy_dir), target):
        name, version, row = package["name"], str(package.get("version") or ""), about.get("package") or {}
        licences = less(str(row.get("license") or ""))
        if not folder or not licences or max(map(_asks, licences)) == UNKNOWN:
            unknown.append(name + (f" ({' and '.join(licences)})" if licences else ""))
            continue
        wanted = [licence for licence in licences if _asks(licence)]
        if not wanted:
            continue
        papers = [(licence, _paper(folder, licence)) for licence in wanted if _asks(licence) != ITS_SOURCE]
        if "Apache-2.0" in wanted and (notice := _notice(folder)):
            papers.append((f"Notice of {name}", notice))
        link = str(row.get("repository") or row.get("homepage") or f"https://crates.io/crates/{name}")
        authors = [re.sub(r"\s*<[^>]*>|\S+@\S+", "", str(author)).strip() for author in row.get("authors") or []]
        pieces.append(Piece(name, version, ", ".join(filter(None, authors)), " and ".join(wanted),
                            re.sub(r"(\.git)?/*$", "", re.sub(r"/(tree|blob)/.*", "", link)), tuple(papers)))
    return sorted(pieces), sorted(set(unknown))
