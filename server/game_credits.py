"""Who made what is in a game: CREDITS.txt beside its program, the lines behind "Credits" in its menu,
and what has to be cleared up before the game is sold.

    write(project, engine, folder, target)  -> {"file": CREDITS.txt, "swap": {file: file with the names in it},
                                                "before_selling": {what is unclear or forbidden: [whose work]}}
    sentence(before_selling)                -> what the owner is told in the chat, "" when nothing stands in the way

Only what the last import really put into the game is named: the finished models with their clothes and
weapons (GameReady/<set>/index.json), the packs of the other models and of the movements, the recordings
behind the sounds, letters and signs of the screen, and the free code in the program (code_credits).

Bought packs need no credit, and the licence files beside them hold private data of the owner: they are
never opened, only the maker is named. What nobody wrote down is called "not known" and never guessed.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable, NamedTuple

import bevy_world
import code_credits
import config
import hud_data
import movements
import safe_write
import sound_audition
import sound_data
import sound_finder

MODELS, SOUNDS, LETTERS, PROGRAM, BOUGHT = (
    "People, models and movements", "Sounds and music", "Letters", "The program", "Bought for this game")
FILE = "CREDITS.txt"
NOT_KNOWN = "not known"
OFL = "SIL Open Font License 1.1"
CC0 = "CC0 1.0 (public domain)"
_IMPORTS = {"bevy": "Bevy/ImportSources/import-manifest.json", "godot": "Godot/assets/outpost/import-manifest.json",
            "unity": "Assets/Resources/Outpost/import-manifest.json", "unreal": "Unreal/RawAssets/import-manifest.json"}
_LICENCES_BESIDE = {"godot": "Godot/addons/*/LICENSE*", "unity": "Assets/*/LICENSE*"}

# Where a pack lies on the drive: (maker, licence, link). Bought ones have no licence here: the maker is enough.
_PACKS: dict[str, tuple[str, str, str]] = {
    "Synty": ("Synty Studios", "", ""), "Leartes": ("Leartes Studios", "", ""),
    "FreeAssets/Quaternius": ("Quaternius", CC0, "https://quaternius.itch.io"),
    "FreeAssets/KayKit": ("KayKit", CC0, "https://github.com/KayKit-Game-Assets"),
    "FreeAssets/PolyHaven": ("Poly Haven", CC0, "https://polyhaven.com"),
    "FreeAssets/ambientCG": ("ambientCG", CC0, "https://ambientcg.com"),
}
_HOMES = {"Daniel Greenheck": "https://github.com/dgreenheck/ez-tree", "ambientCG": "https://ambientcg.com",
          "MakeHuman": "http://www.makehumancommunity.org"}
_LINKS = {
    "CC0": "https://creativecommons.org/publicdomain/zero/1.0/", "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC BY 3.0": "https://creativecommons.org/licenses/by/3.0/", "CC BY": "https://creativecommons.org/licenses/ (its page names no version)",
    OFL: "https://openfontlicense.org", "Apache-2.0": "https://www.apache.org/licenses/LICENSE-2.0",
    "MPL-2.0": "https://www.mozilla.org/MPL/2.0/ (the source of these pieces lies at the links above)", "MIT": "https://opensource.org/license/mit",
}
# Things whose papers contradict each other: what it is, what it says in the list, what the owner is told.
_CONTRADICTED = {
    name: (thing, "CC BY according to its page, but an old line in the file itself says AGPL",
           "the page says CC BY, which allows selling, but an old line in the file itself says AGPL, which asks for much more")
    for name, thing in (("jaldmic_l1a1", "the rifle"), ("jaldmic_m1911a1", "the pistol"))}
_NOBODY_KNOWS = "nobody wrote down who made this and what its licence allows"
_FORBIDS = re.compile(r"\bNC\b|\bND\b|non-?commercial|no commercial|personal use only", re.I)
_OPEN_CODE = re.compile(r"\b[AL]?GPL", re.I)
_PRIVATE = re.compile(r"\border (?:no|number|id|#)|invoice|purchased by|licensed to\b|entitlement", re.I)
_MAIL = re.compile(r"\s*[<(]?[\w.+-]+@[\w-]+\.[\w.-]*\w[>)]?")
_STARTS = {**code_credits.MARKS, OFL: "sil open font license version 1.1", "Apache-2.0": "apache license version 2.0, january 2004"}
_OUR_COPY = {"MIT": "MIT.txt", OFL: "OFL-1.1.txt"}     # in licence_texts, for a piece that came without its text
_COPYRIGHT = re.compile(r"(?:[Cc]opyright|COPYRIGHT):?\s*(?:\([cC]\)|©)?\s*(?:\[?\d{4}|[A-Z])|(?:\([cC]\)|©)\s*\d{4}")


_NAMED = re.compile(r"(?i)\bby\b|\bvon\b|\bthank|\bdank|©|copyright")


class Work(NamedTuple):
    group: str
    name: str
    by: str = ""
    licence: str = ""
    link: str = ""
    note: str = ""
    papers: tuple[tuple[str, str], ...] = ()     # (licence, text that has to travel along)
    ask: tuple[str, str] = ()                    # (whose work, what the owner has to clear up before the game is sold)


def _json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _nobody_knows(group: str, name: str) -> Work:
    return Work(group, name, licence=NOT_KNOWN, ask=(f'"{name}"', _NOBODY_KNOWS))


# ---------------------------------------------------------------------------
# Finished models: GameReady/<set>/index.json
# ---------------------------------------------------------------------------

_A_LICENCE = re.compile(r"^(?:MIT|CC|Apache|BSD|ISC|OFL|SIL|[AL]?GPL|MPL|Zlib|Public|Royalty|Free (?:to|for)|Personal use|Non-?commercial)\b|licen[cs]e|^CC0", re.I)
_OWN_WORK = re.compile(r"^(?:made[- ]for[- ](?:this[- ])?dex|own work)\b", re.I)      # nobody else has to be named for it


def _said(line: str, licence: str) -> Work:
    """One line of an index: "hat by Mindfront, CC BY 4.0, http://... (changed: colours)" or "Bark: ambientCG (CC0)"."""
    line = " ".join(str(line).split())
    found = re.match(r"(?P<head>.+?)(?:,? (?P<link>https?://\S+))?(?: \((?P<note>[^()]*)\))?$", line)
    head, link, note = found.groups(default="") if found else (line, "", "")
    who, _, last = head.rpartition(", ")
    said = last if who and _A_LICENCE.search(last) else ""
    head = who if said else head
    if not said and _A_LICENCE.search(note):
        said, note = note, ""
    name, _, by = head.partition(" by ")
    if not by and said:
        name, _, by = head.rpartition(": ")
    if not by:
        return Work(MODELS, line, licence=licence)
    work = Work(MODELS, name or by, by, said or licence, link or _HOMES.get(by, ""), note)
    if name in _CONTRADICTED:
        thing, listed, told = _CONTRADICTED[name]
        work = work._replace(licence=listed, ask=(f"{thing} by {work.by}", told))
    return work


def _finished(folder: Path, files: set[str]) -> list[Work]:
    """The people behind these models of one set, and nobody else of it."""
    sheet = _json(folder / "index.json")
    paper = sheet.get("licence") if isinstance(sheet.get("licence"), dict) else {"name": sheet.get("licence")}
    title, key, licence = str(sheet.get("title") or folder.name), str(paper.get("id") or ""), str(paper.get("name") or paper.get("id") or "")
    if not sheet:
        return [Work(MODELS, title, licence=NOT_KNOWN, ask=(f'"{title}"', "I couldn't read who made this and what its licence allows"))]
    if not licence:
        return [_nobody_knows(MODELS, title)]
    if key.startswith("Fab"):
        return [Work(BOUGHT, f'"{title}" from the shop Fab', str(sheet.get("by") or NOT_KNOWN))]
    rows = [row for row in sheet.get("models") or [] if isinstance(row, dict)]
    if own := bool(_OWN_WORK.search(key) or _OWN_WORK.search(licence)):
        licence = NOT_KNOWN                             # its paper names the owner and holds for nobody else's work in it
    if any(row.get("credit") for row in rows):          # here every model says itself whose work is on it
        mine = [line for row in rows if row.get("file") in files for line in str(row.get("credit") or "").split("; ") if line.strip()]
        maker = next((name for name in _HOMES if str(sheet.get("made_with") or "").startswith(name)), "")
        out = [Work(MODELS, title, maker, re.split(r";| and ", licence)[0], _HOMES.get(maker, "")), *(_said(line, licence) for line in mine)]
        out += [_nobody_knows(MODELS, f"{title}, {name}") for name in sorted(files - {str(row.get("file")) for row in rows})]
    else:
        out = [_said(line, licence) for line in sheet.get("credits") or []] or [Work(MODELS, title, licence=licence)]
    if own:
        out = [work for work in out if work.name != title]
    if code_credits.ASKS.get(key) in (code_credits.ITS_TEXT, code_credits.ITS_NAMES):
        try:
            text = (folder / Path(str(paper.get("file") or "LICENSE.txt")).name).read_text(encoding="utf-8")
        except (OSError, ValueError):
            text = ""
        text = "" if _PRIVATE.search(text) else text
        out = [work._replace(papers=((key, text),)) if work.licence.startswith(key) else work for work in out]
    return out


def _held(folder: Path, file: str, kind: str) -> str:
    """The weapon that somebody of this set has in the hand; it is a model with an author of its own."""
    row = next((row for row in _json(folder / "index.json").get("models") or [] if isinstance(row, dict) and row.get("file") == file), {})
    return str(row.get("holds") or "") if kind in ("rifle", "pistol") else ""


# ---------------------------------------------------------------------------
# Packs, sounds, screen, program
# ---------------------------------------------------------------------------

def _inside(pack: str) -> str:
    """Where a pack lies on the drive, seen from the top of the drive."""
    path, root = str(pack).replace("\\", "/"), str(config.USB_ROOT).replace("\\", "/").rstrip("/") + "/"
    if path.lower().startswith(root.lower()):
        return path[len(root):]
    return re.sub(rf"(?i)^[a-z]:/(?=(?:GameReady|{'|'.join(config.ASSET_FOLDERS)})/)", "", path)      # the drive had another letter


def _outside(path: str) -> bool:
    """Is it from somewhere else on this computer, not from the drive with the library?"""
    return bool(re.match(r"(?i)[a-z]:/|/", path))


def _pack(pack: str, group: str = MODELS) -> Work:
    path = _inside(pack)
    if path.startswith("Fab/"):
        return Work(BOUGHT, f'"{path.split("/")[1]}" from the shop Fab', NOT_KNOWN)
    if path.startswith("AudioHero"):
        return Work(group, "AudioHero", licence=NOT_KNOWN, ask=("the sounds from AudioHero", "our notes say never to use them in a game"))
    if "syntystudios" in path.lower():          # their packs also came in bundles of other shops
        return Work(BOUGHT, "Synty Studios")
    home = next((home for home in _PACKS if path.startswith(home + "/") or path == home), "")
    if not home:
        parts = [part for part in path.split("/") if part]
        if _outside(path):                      # its folders are nobody's business
            return _nobody_knows(group, Path(path).stem)
        return _nobody_knows(group, "/".join(parts[-3:-1] or parts[-1:]))
    by, licence, link = _PACKS[home]
    return Work(group, path[len(home) + 1:].split("/")[0] or by, by, licence, link) if licence else Work(BOUGHT, by)


def _taken_from(source: str) -> tuple[str, str]:
    """(pack, file in it) as an import writes it down: "Synty/War.zip:Tank.fbx" or the path of a file. Nothing for "drawn by DEX"."""
    if found := re.match(r"(?i)(.+?\.zip)::?(.+)$", source):
        return found[1], found[2]
    return (source.split("::")[0], "") if re.match(r"(?i)[a-z]:[\\/]|[\\/]", source) else ("", "")


def _recorded(row: dict, asset: dict, packs: dict[str, str]) -> list[tuple[str, str]]:
    """(pack, file in it) of everything a sound of the game was made from. What the import wrote down
    counts more than the plan: the owner may have chosen another letter since."""
    parts = str(row.get("source") or "").split(" + ")
    if all(part in packs for part in parts):
        return [(packs[part], part) for part in parts]
    pack, member = _taken_from(str(row.get("source") or ""))
    own = str((asset.get("dex") or {}).get("pack_id") or "")
    if asset and (not pack or not own or _outside(_inside(pack))):
        return [(pack or own, member) for pack, member in sound_finder.recordings(asset)]
    return [(pack or str(row.get("name") or row.get("asset_id")), member)]


def _sounds(heard: list[tuple[dict, dict]]) -> list[Work]:
    """The sounds of the game, each as (its line in the import record, what the plan says about it)."""
    packs = {layer["member"]: layer["file"] for recipe in sound_finder.RECIPES.values() for take in recipe["takes"] for layer in take["layers"]}
    keys = {row.path: key for key, row in sound_data.ALLOWED.items()}
    used: dict[str, set[str]] = {}
    for row, asset in heard:
        for pack, member in _recorded(row, asset, packs):
            key = pack if pack in sound_data.ALLOWED else keys.get(_inside(pack), "")
            if key.startswith("sonniss"):
                used.setdefault("sonniss", set()).add(member.split("/")[0].split(" - ")[0])
            elif key or pack:
                used.setdefault(key, set()).add(pack)
    out = [_pack(pack, SOUNDS) for pack in sorted(used.pop("", ()))]
    if "sonniss" in used:
        row = sound_data.ALLOWED["sonniss-1"]
        out.append(Work(SOUNDS, "GDC 2024 Game Audio Bundle", "Sonniss.com, recorded by " + ", ".join(sorted(used.pop("sonniss"), key=str.lower)),
                        row.licence, "https://sonniss.com/gameaudiogdc"))
    for key in sorted(used):
        row = sound_data.ALLOWED[key]
        site = re.search(r"\((\w[\w.-]+\.\w{2,3})\)", row.by)
        link = f"https://{site[1]}" if site else "https://opengameart.org" if "OpenGameArt" in row.path else ""
        work = Work(SOUNDS, row.title, re.sub(r" \(\w[\w.-]+\.\w{2,3}\)", "", row.by), row.licence.replace("on the asset drive", "it came with"), link)
        if key in sound_data.UNCONFIRMED:
            work = work._replace(licence=f"{NOT_KNOWN} for sure", ask=(f'the music "{row.title}" by {row.by}', "one list says it is free of any duty, other places do not agree"))
        out.append(work)
    return out


def _owner(text: str) -> str:
    """Who stands in the first copyright line of a licence."""
    line = next(iter(_names_in(text)), "")
    return re.split(r",? with Reserved|\s*\(http|\s*\(www", re.sub(r"(?i)^copyright|\(c\)|©|\b(?:19|20)\d\d(?:\s*[-,]\s*(?:\d{4}|present))*", "", line))[0].strip(" ,.-")


def _screen(folder: Path) -> list[Work]:
    """The letters and the signs of the screen that hud_art put into the game."""
    out = []
    files = {str(name) for name in (_json(folder / "theme.json").get("fonts") or {}).values()}
    for _pack_, name, _licence, title, _owner_ in hud_data.FONTS.values():
        if f"fonts/{name}" in files and title not in [work.name for work in out]:
            try:
                text = (folder / "fonts" / f"OFL-{title.replace(' ', '-')}.txt").read_text(encoding="utf-8")
            except (OSError, ValueError):
                text = ""
            out.append(Work(LETTERS, title, _owner(text), OFL, _LINKS[OFL], papers=((OFL, text),)))
    try:
        if "Synty Studios" in (folder / FILE).read_text(encoding="utf-8"):
            out.append(Work(BOUGHT, "Synty Studios"))
    except (OSError, ValueError):
        pass
    return out


def _bevy(folder: Path, target: str) -> list[Work]:
    """What every Bevy game has: the engine with its libraries, its letters, the pictures of roads and effects, the ready systems."""
    pieces, unknown = code_credits.of(folder, target)
    engine, groups = Work(PROGRAM, "Bevy, the game engine", "", "MIT or Apache-2.0", "https://bevyengine.org"), {}
    for piece in pieces:
        groups.setdefault((piece.link, piece.licence), []).append(piece)
    out = []
    for (link, licence), row in groups.items():
        by = ", ".join(dict.fromkeys(name for piece in row for name in piece.by.split(", ") if name))
        work = Work(PROGRAM, ", ".join(dict.fromkeys(piece.name for piece in row)), by, licence, link,
                    papers=tuple(dict.fromkeys(paper for piece in row for paper in piece.papers)))
        if link.endswith("bevyengine/bevy"):
            out.insert(0, work._replace(name=engine.name))
        else:
            out.append(work)
    if not pieces:
        out = [engine._replace(note="the list of the libraries in it could not be read")]
    out.append(Work(PROGRAM, "Rust, the language of the program", "The Rust Project contributors", "Apache-2.0", "https://www.rust-lang.org", papers=(("Apache-2.0", ""),)))
    if unknown:
        out.append(Work(PROGRAM, ", ".join(unknown), licence=NOT_KNOWN,
                        ask=(f"some code in the program ({_listed(unknown)})", "its licence could not be read or asks for more than a name")))
    if not pieces or any(piece.name == "bevy_text" for piece in pieces):
        out.append(Work(LETTERS, "Fira Mono", "The Mozilla Foundation and Telefonica S.A.", OFL, "http://scripts.sil.org/OFL",
                        papers=((OFL, "Copyright (c) 2012-2015, The Mozilla Foundation and Telefonica S.A."),)))
    for sheet in [*folder.glob("systems/*/dex-system.json")]:
        row = _json(sheet)
        licence, name = str(row.get("licence") or ""), str(row.get("name") or sheet.parent.name).replace("_", " ")
        if not licence:
            out.append(_nobody_knows(PROGRAM, name))
        elif not re.search(r"(?i)^own work|written by dex", licence):
            out.append(Work(PROGRAM, name, licence=licence))
    for row in _json(folder / "vendor" / "manifest.json").get("modules") or []:
        if row.get("integration") in ("dependency", "reference"):
            licence = str(row.get("licence") or "")
            home = folder / "vendor" / str(row.get("dir") or "")
            text = "\n".join(_read(home / name) for name in row.get("licence_files") or [])
            known = licence and licence.lower() != "unknown" and "see upstream" not in licence.lower()
            work = Work(PROGRAM, str(row.get("name") or row.get("id")), _owner(text), licence, str(row.get("source_url") or ""),
                        "" if row["integration"] == "dependency" else "the code of the game may follow it", ((_kind_of(text), text),) if _kind_of(text) else ())
            out.append(work if known else _nobody_knows(PROGRAM, work.name))
    if (folder / "assets" / bevy_world.EFFECTS).is_file() and (Path(config.USB_ROOT) / "Synty").is_dir():
        out.append(Work(BOUGHT, "Synty Studios"))
    if any((folder / "assets" / name).is_file() for name in bevy_world.ROADS.values()) and (Path(config.USB_ROOT) / "FreeAssets/ambientCG").is_dir():
        out.append(_pack("FreeAssets/ambientCG")._replace(name="The surface of roads"))
    # The realistic look (bevy_look) brings photographs of ground and sky, and films of explosions with a note about them.
    for picture, pack, name in (("dex_real_*_c.jpg", "ambientCG", "The ground"), ("dex_real_sky.jpg", "PolyHaven", "The sky")):
        if any((folder / "assets").glob(picture)) and (Path(config.USB_ROOT) / "FreeAssets" / pack).is_dir():
            out.append(_pack(f"FreeAssets/{pack}")._replace(name=name))
    if "Fab Standard License" in _read(folder / "assets/dex_real_CREDITS.txt"):
        out += _finished(Path(config.GAME_READY_ROOT) / "fab-explosions", set())
    return out


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _kind_of(text: str) -> str:
    """Which licence a text is: "MIT"; "" when it is none of those whose text has to travel along."""
    plain = " ".join(text.lower().split())
    return next((name for name, mark in code_credits.MARKS.items() if mark in plain), "")


def _other_engine(engine: str, project_dir: Path) -> list[Work]:
    out = {
        "godot": [Work(PROGRAM, "Godot Engine", "Juan Linietsky, Ariel Manzur and the Godot Engine contributors", "MIT", "https://godotengine.org/license",
                       papers=(("MIT", "Copyright (c) 2014-present Godot Engine contributors (see AUTHORS.md).\n"
                                       "Copyright (c) 2007-2014 Juan Linietsky, Ariel Manzur.\n\n" + _our_copy("MIT")),))],
        "unity": [Work(PROGRAM, "Unity, the game engine", "Unity Technologies", "", "https://unity.com")],
        "unreal": [Work(PROGRAM, "Unreal Engine", "Epic Games, Inc.", "", "https://www.unrealengine.com", "Unreal is a trademark of Epic Games, Inc.")],
    }.get(engine, [])
    for path in sorted(project_dir.glob(_LICENCES_BESIDE[engine])) if engine in _LICENCES_BESIDE else []:
        text = _read(path)
        kind = _kind_of(text)
        out.append(Work(PROGRAM, path.parent.name, _owner(text), kind, papers=((kind, text),)) if kind else _nobody_knows(PROGRAM, path.parent.name))
    return out


# ---------------------------------------------------------------------------
# Everything in one game
# ---------------------------------------------------------------------------

def gather(project: dict, engine: str, target: str = "windows") -> list[Work]:
    """Everybody whose work is in this game, each once."""
    project_dir, document = Path(project["directory"]), project.get("blueprint") or {}
    given = document.get("assets") or {}
    known = {str(asset.get("id")): asset for asset in [*(document.get("generated_assets") or []), *(given.get("selected") or [])] if isinstance(asset, dict)}
    noises = {key: asset for key, asset in known.items() if asset.get("type") in ("audio", "sound", "music")}
    noises |= {str(asset.get("id")): asset for asset in sound_audition.apply(project_dir, list(noises.values()))}      # other letters, other numbers
    papers = {str(row.get("id")): row for row in given.get("licences") or [] if isinstance(row, dict)}
    imported = project_dir / _IMPORTS[engine]
    sheet = _json(imported)
    if not sheet and (imported.is_file() or engine == "bevy" and any((project_dir / "Bevy/assets/models").glob("*.glb"))):
        raise ValueError(f"{imported.name} cannot be read, so nobody knows what is in the game")
    rows = [row for part in ("models", "textures", "assets") for row in sheet.get(part) or [] if isinstance(row, dict)]
    heard = [(row, noises.get(str(row.get("asset_id"))) or {}) for row in sheet.get("sounds") or [] if isinstance(row, dict)]
    heard += [(row, noises[str(row.get("asset_id"))]) for row in rows if str(row.get("asset_id")) in noises]
    sets: dict[Path, set[str]] = {}
    packs: dict[str, None] = {}
    out: list[Work] = []
    people = False

    def take(pack: str, member: str) -> tuple[Path, str] | None:
        home = _set_of(pack, member)
        if home:
            sets.setdefault(home[0], set()).add(home[1])
        elif pack:
            packs[pack] = None
        return home

    for row in rows:
        if str(row.get("asset_id")) in noises:
            continue
        asset = known.get(str(row.get("asset_id"))) or {}
        pack, member = _taken_from(str(row.get("source") or ""))
        meant = _is_meant(asset, f"{pack}/{member}")
        if asset and (not (asset.get("dex") or {}).get("pack_id") or meant and _outside(_inside(pack))):
            pack = member = ""                                      # the owner's own, made by an AI or a copy in the project: the plan knows more
        elif pack and not meant:
            asset = {}                                              # the plan has another model by now, but this one is in the game
        dex, held = asset.get("dex") or {}, asset.get("x-holds")
        if not pack:
            pack, member = str(dex.get("pack_id") or row.get("pack_id") or ""), str(dex.get("member_path") or "")
        home = take(pack, member)
        if not home and asset:
            out += _terms(asset, papers.get(str(asset.get("licence_id"))) or {})
        done = row.get("normalisation") or {}
        weapon = str(done.get("weapon") or "")
        if home and (file := _held(*home, weapon)):
            sets[home[0]].add(file)
        elif isinstance(held, dict) and (weapon or done.get("gear")):       # what somebody of a pack holds may come from another one
            take(str(held.get("pack_id") or ""), str(held.get("member_path") or ""))
        packs.update({str(clip["pack"]): None for clip in (asset.get("x-clips") or {}).values() if isinstance(clip, dict) and clip.get("pack")})
        if engine == "bevy" and row.get("animations") and not asset.get("x-animal"):
            people = True
            packs.update({move.pack: None for move in movements.PEOPLE if move.name in row["animations"]})
    if people:
        packs.update({str(asset["dex"]["pack_id"]): None for asset in known.values() if asset.get("type") == "animation" and (asset.get("dex") or {}).get("pack_id")})
    for folder, files in sets.items():
        out += _finished(folder, files)
    out += [_pack(pack) for pack in packs]
    out += _sounds(heard)
    if engine == "bevy":
        out += _screen(project_dir / "Bevy/assets/hud") + _bevy(project_dir / "Bevy", target)
    else:
        out += _other_engine(engine, project_dir)
    once: dict[tuple, Work] = {}
    for work in map(_checked, map(_clean, out)):
        once.setdefault(work[:5], work)
    return list(once.values())


def _is_meant(asset: dict, taken: str) -> bool:
    """Does the plan still name the file that the import took?"""
    dex = asset.get("dex") or {}
    wanted = str(dex.get("member_path") or dex.get("pack_id") or asset.get("path") or "").replace("\\", "/")
    return taken.replace("\\", "/").rstrip("/").endswith(_inside(wanted))


def _set_of(pack: str, member: str) -> tuple[Path, str] | None:
    """(the folder of the finished set, the file in it), also when the drive is not there; None for everything else."""
    ready, file = Path(config.GAME_READY_ROOT), _inside(f"{pack}/{member}".rstrip("/"))
    if found := re.match(r"GameReady/([^/]+)/(.+)$", file):
        return ready / found[1], found[2]
    path = Path(config.USB_ROOT) / file
    for folder in path.parents[:3] if file.lower().endswith(".glb") or path.is_relative_to(ready) else []:
        if (folder / "index.json").is_file() or folder.parent == ready:
            return folder, path.relative_to(folder).as_posix()
    return None


def _terms(asset: dict, licence: dict) -> list[Work]:
    """What the plan of the game notes about a model or picture. The owner's own things and those an AI made need no name, but may not be free to sell."""
    name, notes = str(asset.get("name") or asset.get("id")), str(licence.get("notes") or "").lower()
    if "preview" in str(asset.get("licence_id") or "").lower():
        return [Work(MODELS, name, licence=NOT_KNOWN, ask=(f'"{name}"', "an AI made this in a free preview, and nobody has checked whether such things may be sold"))]
    if licence.get("commercial_use") is False:
        return [_nobody_knows(MODELS, name) if "not recorded" in notes else Work(
            MODELS, name, licence=str(licence.get("name") or NOT_KNOWN), ask=(f'"{name}"', "what is written down about the licence does not allow selling"))]
    return []


def _printable(text: str) -> str:
    """Without mail addresses, and without broken letters that no file can hold."""
    return _MAIL.sub("", str(text)).encode("utf-8", "replace").decode("utf-8")


def _clean(work: Work) -> Work:
    return Work(*map(_printable, work[:6]), work.papers, tuple(map(_printable, work.ask)))


def _checked(work: Work) -> Work:
    """A licence that forbids selling, wants the whole game to be open or a name nobody knows is something for the owner."""
    if work.ask or not work.licence:
        return work
    if work.licence == NOT_KNOWN:
        return work._replace(ask=(f'"{work.name}"', "nobody wrote down what its licence allows"))
    if not work.by and work.group != PROGRAM and re.match(r"CC[ -]BY", work.licence):
        return work._replace(by=NOT_KNOWN, ask=(f'"{work.name}"', "its licence wants the maker named, and nobody wrote down who that is"))
    if _FORBIDS.search(work.licence):
        return work._replace(ask=(f'"{work.name}"', f"the licence ({work.licence}) does not allow a game that is sold"))
    if _OPEN_CODE.search(work.licence):
        return work._replace(ask=(f'"{work.name}"', f"the licence ({work.licence}) may ask you to give away the source of the whole game"))
    return work


# ---------------------------------------------------------------------------
# What is written
# ---------------------------------------------------------------------------

def _names_in(text: str) -> list[str]:
    """The copyright lines of a licence text."""
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return [line for line in lines if _COPYRIGHT.match(line) and not re.search(r"(?i)holder|owner|notice|permission|licen[cs]e", line)]


def _our_copy(licence: str) -> str:
    return _read(Path(__file__).with_name("licence_texts") / _OUR_COPY[licence]) if licence in _OUR_COPY else ""


def _body(licence: str, text: str) -> str:
    """The licence itself, without what stands above it."""
    if licence not in _STARTS:
        return text.strip()
    found = re.search(r"\s+".join(map(re.escape, _STARTS[licence].split())), text, re.I)
    if not found:
        return ""
    end = re.search(r"END OF TERMS AND CONDITIONS", text) if licence == "Apache-2.0" else None
    return text[text.rfind("\n", 0, found.start()) + 1:end.end() if end else len(text)].strip("\n").rstrip()


def _papers(works: list[Work]) -> list[str]:
    """Every licence text once, with the names it belongs to."""
    texts: dict[str, dict[str, tuple[str, dict, dict]]] = {}
    without: dict[str, tuple[dict, dict]] = {}
    for work in works:
        for licence, text in work.papers:
            body, names = _body(licence, text), dict.fromkeys(_names_in(text) if licence != "Apache-2.0" else ())
            if not body:
                row = without.setdefault(licence, ({}, {}))
            else:
                key = "" if licence == "Apache-2.0" else re.sub(r"\W+", "", body.lower())
                row = texts.setdefault(licence, {}).setdefault(key, (body, {}, {}))[1:]
            row[0][work.name] = None
            row[1].update(names)
    for licence in without:
        if licence not in texts and (ours := _our_copy(licence)):
            texts[licence] = {"": (ours.rstrip(), {}, {})}
    out = []
    for licence, bodies in sorted(texts.items()):
        for number, (body, owners, names) in enumerate(bodies.values()):
            if number == 0 and licence in without:
                owners.update(without[licence][0])
                names.update(without[licence][1])
            out += ["", "-" * 78, licence, "" if licence == "Apache-2.0" or licence.startswith("Notice") else "For: " + ", ".join(owners), "", *names, *([""] if names else []), body]
    for licence, (owners, names) in sorted(without.items()):
        if licence not in texts:
            out += ["", "-" * 78, licence, "For: " + ", ".join(owners), *names, f"The text: {_LINKS.get(licence, NOT_KNOWN)}"]
    return out


def text(works: list[Work], name: str) -> str:
    """CREDITS.txt: who made what, licence by licence, and the texts that have to travel along."""
    lines = [name, "", "Who made what is in this game. Thank you!"]
    for group in (MODELS, SOUNDS, LETTERS, PROGRAM):
        rows = [work for work in works if work.group == group]
        if rows:
            lines += ["", "", group.upper(), ""]
        for work in rows:
            nobody = work.by == NOT_KNOWN or not work.by and work.licence == NOT_KNOWN
            by = f", by: {NOT_KNOWN}" if nobody else f", by {work.by}" if work.by and work.by != work.name else ""
            lines.append(f"- {work.name}{by}".rstrip(".") + "." + (f" Licence: {work.licence}." if work.licence else "") + (f" {work.link}" if work.link else "")
                         + (f" ({work.note})" if work.note else ""))
    bought = sorted({work.name + (", maker " if work.by == NOT_KNOWN else ", by " if work.by else "") + work.by for work in works if work.group == BOUGHT})
    if bought:
        lines += ["", "", BOUGHT.upper(), "", *(f"- {line}" for line in bought)]
    used = " ; ".join(work.licence for work in works)
    links = [(key, link) for key, link in _LINKS.items() if re.search(rf"(?<![\w-]){re.escape(key)}(?![\w-])" + (r"(?! \d)" if key == "CC BY" else ""), used)]
    if links:
        lines += ["", "", "THE LICENCES", "", *(f"- {key}: {link}" for key, link in links)]
    papers = _papers(works)
    if papers:
        lines += ["", "", "THEIR TEXTS", *papers]
    return _printable("\n".join(lines)) + "\n"


def _listed(names: list[str], most: int = 4) -> str:
    if len(names) > most:
        return ", ".join(names[:most]) + f" and {len(names) - most} more"
    return " and ".join(filter(None, [", ".join(names[:-1]), *names[-1:]]))


def before_selling(works: Iterable[Work]) -> dict[str, list[str]]:
    """What the owner has to clear up before the game is sold, and whose work it is about. {} when nothing stands in the way."""
    out: dict[str, list[str]] = {}
    for work in works:
        if work.ask and work.ask[0] not in out.setdefault(work.ask[1], []):
            out[work.ask[1]].append(work.ask[0])
    return out


def sentence(asks: dict[str, list[str]]) -> str:
    """The same as one sentence for the chat; the report has the whole list."""
    said = [f"{_listed(things)}: {why}" for why, things in list(asks.items())[:3]]
    said += ["the rest of the list in the report"] if len(asks) > 3 else []
    return f"Before you sell this game, please check {'; and '.join(said)}." if said else ""


def short(works: list[Work]) -> list[str]:
    """The same people in a few lines, for a menu that has room for about twenty lines."""
    def line(title: str, names: Iterable[str]) -> list[str]:
        names, out = list(dict.fromkeys(names)), f"{title}: "
        while names and (out.endswith(": ") or len(out) + len(names[0]) <= 190):        # five lines on the screen; the seventh would be cut off
            out += ("" if out.endswith(": ") else ", ") + names.pop(0)
        return [] if out.endswith(": ") else [out + (f" and {len(names)} more" if names else "")]

    known = [work for work in works if work.by or work.licence != NOT_KNOWN]
    out = []
    for group, title in ((MODELS, "Models"), (SOUNDS, "Sounds and music"), (LETTERS, "Letters")):
        out += line(title, (work.name if work.by in ("", NOT_KNOWN) else work.by.split(", recorded by ")[0] for work in known if work.group == group))
    engine = next((work.name.split(",")[0] for work in works if work.group == PROGRAM), "")
    out += [f"Made with {engine}"] if engine else []
    out += line("Also in it", sorted({work.by if work.by not in ("", NOT_KNOWN) else work.name for work in works if work.group == BOUGHT}))
    return [*out, f"Every name, licence and link: {FILE} beside the game"]


_HEADS = {"": {MODELS: MODELS, SOUNDS: SOUNDS, LETTERS: LETTERS, PROGRAM: PROGRAM, BOUGHT: BOUGHT},
          "de": {MODELS: "Figuren, Modelle und Bewegungen", SOUNDS: "Töne und Musik", LETTERS: "Schriften", PROGRAM: "Das Programm", BOUGHT: "Für dieses Spiel gekauft"}}
_BY = {"": "{name} by {by}", "de": "{name} von {by}"}
_FREE_CODE = {"": "{engine}, and {many} pieces of free code by many people", "de": "{engine}, und {many} Bausteine freier Software von vielen Leuten"}
_ALL_OF_IT = {"": f"Every name, licence and link: {FILE} beside the game", "de": f"Alle Namen, Lizenzen und Links: {FILE} neben dem Spiel"}
_GERMAN = {"zurück", "beenden", "einstellungen", "weiterspielen", "hauptmenü"}


def _speaks(screen: dict) -> str:
    """The language of the menus as words.rs.tmpl finds it: what hud.json says, or else the words on its buttons."""
    if said := str(screen.get("language") or "").lower():
        return "de" if said.startswith("de") else ""
    words = {str(item.get("text")).strip().lower() for page in screen["screens"].values() if isinstance(page, dict)
             for item in page.get("items") or [] if isinstance(item, dict)}
    return "de" if words & _GERMAN else ""


def whole(works: list[Work], language: str = "") -> list[dict]:
    """Everybody by name, group by group, for a page that rolls; of the free code in the program only how much it is."""
    rows: list[dict] = []
    for group in (MODELS, SOUNDS, LETTERS, BOUGHT, PROGRAM):
        mine = [work for work in works if work.group == group]
        if group == PROGRAM:
            texts = [_FREE_CODE[language].format(engine=mine[0].name, many=len(mine) - 1) if len(mine) > 1 else mine[0].name] if mine else []
        else:
            texts = []
            for work in mine:
                by = "" if work.by in ("", NOT_KNOWN, work.name) else work.by
                said = _BY[language].format(name=work.name, by=by) if by else work.name
                texts.append(f"{said.rstrip('.')}. {work.licence}" if work.licence and not work.licence.startswith(NOT_KNOWN) else said)
        texts = [_printable(text) for text in dict.fromkeys(texts)]
        rows += [{"type": "text", "text": _HEADS[language][group], "head": True}] * bool(texts) + [{"type": "text", "text": text} for text in texts]
    return [{"id": f"credits_line_{number}", **row} for number, row in enumerate([*rows, {"type": "text", "text": _ALL_OF_IT[language]}], 1)]


def for_menu(screen: dict, works: list[Work]) -> dict | None:
    """hud.json with the names behind "Credits". A game whose host makes the page of settings always has such a page, with everybody
    on it; one from before has a few lines on it, or None when it has no such menu."""
    if isinstance(screen.get("settings"), dict) and isinstance(screen.get("screens"), dict):
        language = _speaks(screen)
        menu = screen["screens"].get("credits")
        menu = menu if isinstance(menu, dict) else {}
        items = [item for item in menu.get("items") or [] if isinstance(item, dict)]
        kept = [item for item in items if item.get("type") == "text" and _NAMED.search(str(item.get("text")))][:1]
        others = [item for item in items if item.get("type") != "text"] or [
            {"id": "credits_back", "type": "button", "text": "Zurück" if language else "Back", "back": True}]
        page = {"title": "Mitwirkende" if language else "Credits", **menu, "layout": "roll", "items": [*kept, *whole(works, language), *others]}
        return {**screen, "screens": {**screen["screens"], "credits": page}}
    menu = (screen.get("screens") or {}).get("credits") if isinstance(screen.get("screens"), dict) else None
    if not isinstance(menu, dict):
        return None
    items = [item for item in menu.get("items") or [] if isinstance(item, dict)]
    words, others = [item for item in items if item.get("type") == "text"], [item for item in items if item.get("type") != "text"]
    kept = [item for item in words if _NAMED.search(str(item.get("text")))][:1]       # whom the owner names stays
    lines = [{"id": f"credits_line_{number}", "type": "text", "text": _printable(line)} for number, line in enumerate(short(works), 1)]
    # The code of the game may write into the line that stood here. That must cost nobody his name.
    was = next((item["id"] for item in words if item.get("id")), "")
    if was and was not in [item.get("id") for item in kept]:
        next((line for line in lines if line["text"].startswith("Made with")), lines[-1])["id"] = was
    return {**screen, "screens": {**screen["screens"], "credits": {**menu, "items": [*kept, *lines, *others]}}}


def noted(credits: dict) -> dict:
    """What a build keeps about them, for the chat and the report."""
    return {"credits_path": str(credits["file"]), "before_selling": credits["before_selling"], "bought": credits.get("bought") or [],
            **({"credits_problem": credits["problem"]} if credits.get("problem") else {})}


def write(project: dict, engine: str, folder: str | Path, target: str = "windows") -> dict:
    """Writes CREDITS.txt into `folder`. A game is never lost over its credits: what goes wrong here is said and the packing goes on."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    name = str(((project.get("blueprint") or {}).get("identity") or {}).get("name") or project.get("name") or "This game")
    out: dict = {"file": folder / FILE, "swap": {}, "before_selling": {}}
    try:
        works = gather(project, engine, target)
        said, out["before_selling"] = text(works, name), before_selling(works)
        out["bought"] = sorted({work.name for work in works if work.group == BOUGHT})
        source = Path(project["directory"]) / "Bevy/assets/hud/hud.json"
        if engine == "bevy" and (screen := for_menu(_json(source), works)):
            beside = folder / "assets/hud/hud.json"
            out["swap"][source] = beside if beside.is_file() else folder / "hud.json"
            safe_write.text(out["swap"][source], json.dumps(screen, indent=1))
    except Exception as exc:  # noqa: BLE001 - see above
        out["problem"] = f"{type(exc).__name__}: {exc}"
        said = f"{name}\n\nThe list of the people whose work is in this game could not be written.\n"
        out["before_selling"] = {f"I couldn't write it, so {FILE} beside the game is empty": ["the list of the people whose work is in it"]}
    out["file"].write_bytes(said.encode("utf-8", "replace"))
    return out
