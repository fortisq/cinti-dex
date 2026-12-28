"""The face of a finished game: its icon, its name, its number, and that it starts on any Windows PC.

    card(project)               what stands on the file: name, version, what it is, language, maker (only one the owner gave)
    prepare(bevy_dir, project)  before the compiler runs: build.rs and face/game.res, written only when something changed, and with
                                them the name and the picture of its first minute (game_title)
    look_at(program, assets)    after it: what the program needs from a PC, and whether anything of this one is left in it
    file_name(..), folder_name(..), program_name(..)    names for the file that is passed on

The number of the build is the version, everywhere: `card` reads it, build.rs hands it to the program (`program::VERSION`) and to
Windows, and the packing reads it back out of the finished program. The icon is drawn from the sign of the game's main thing
(hud_art) in the colours of the game; with a picture the player liked, the large sizes show that behind the sign.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import struct
from pathlib import Path
from typing import Any, Iterable

import cast_languages
import safe_write
import windows_program

FOLDER = "face"
RESOURCE, ICON, SHEET = f"{FOLDER}/game.res", f"{FOLDER}/icon.ico", f"{FOLDER}/face.json"
SIDES = (16, 20, 24, 32, 40, 48, 64, 128, 256)     # what Windows asks for at 100 to 200 percent, and the large view of a folder
WITH_PICTURE = 64                                   # smaller than this nobody recognises a picture
RECIPE = 1                                          # raise it when the drawing changes: every game then gets a new icon
BUILD_SCRIPT = Path(__file__).resolve().parent / "bevy_templates" / "build.rs.tmpl"
# Names that DEX writes into a plan when nobody gave one. They have no place on somebody's game.
_HOUSE_NAMES = {"dex studio", "cinti labs", "studio owner", "cinti dex"}
_RESERVED = re.compile(r"(?i)(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)")


def _json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _part(value: Any, key: str) -> dict:
    found = value.get(key) if isinstance(value, dict) else None
    return found if isinstance(found, dict) else {}


# ---------------------------------------------------------------------------
# Names and numbers
# ---------------------------------------------------------------------------

def number_of(project: dict) -> int:
    """The number of the build. A project that was not built in the chat counts the versions of its plan."""
    built = _json(Path(project["directory"]) / "autobuild" / "run.json").get("build")
    for number in (built, project.get("revision"), _part(project, "blueprint").get("revision")):
        if isinstance(number, int) and not isinstance(number, bool) and number > 0:
            return number
    return 1


def card(project: dict) -> dict:
    document = _part(project, "blueprint")
    identity, template = _part(document, "identity"), _part(document, "x-game-template")
    idea = _part(template, "idea")
    name = _line(identity.get("name") or project.get("name")) or "My game"
    about = _line(idea.get("one_line") or identity.get("logline"))
    maker = _line(identity.get("studio"))
    language = cast_languages.language_of(f"{about} {idea.get('pitch') or identity.get('pitch') or ''}") or "en"
    return {"name": name, "version": number_of(project), "about": about, "language": language,
            "maker": "" if maker.lower() in _HOUSE_NAMES else maker}


def _line(value: Any, most: int = 200) -> str:
    text = " ".join("".join(letter if letter.isprintable() else " " for letter in str(value or "")).split())
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0]


def plain_name(name: str) -> str:
    """The name of the game as a name for files: Windows forbids some letters, and no name may end in a dot."""
    text = re.sub(r"\s*:\s*", " - ", _line(name))
    text = " ".join(re.sub(r'[<>"/\\|?*%]', " ", text).split())[:60].strip(" .")
    return f"{text} game" if _RESERVED.match(text) else text or "My game"


def program_name(name: str) -> str:
    return plain_name(name) + ".exe"


def folder_name(name: str, version: int | str) -> str:
    return f"{plain_name(name)} {version}".strip()


def file_name(name: str, version: int | str) -> str:
    return folder_name(name, version) + ".zip"


# ---------------------------------------------------------------------------
# The icon
# ---------------------------------------------------------------------------

def _sign(theme: str, project: dict) -> str:
    """What stands for this game: its main thing, else what its name says, else the next thing in it that has a sign."""
    import hud_art

    facts, template = card(project), _part(_part(project, "blueprint"), "x-game-template")
    cast = [item for item in _part(template, "cast").get("items") or [] if isinstance(item, dict)]
    names = [str(_part(template, "idea").get("name") or ""), facts["name"]]
    asked = [str(item.get(key) or "") for item in cast[:1] for key in ("role", "name", "english")] + names
    asked += [str(item.get(key) or "") for item in cast[1:] for key in ("role", "name", "english")]
    asked += [str(item.get("name") or "") for item in template.get("features") or [] if isinstance(item, dict)]
    asked += [word for name in names for word in name.split()]
    signs = []
    for words in filter(None, asked):       # the signs know English words only
        english = "" if facts["language"] == "en" else cast_languages.translated(words, facts["language"])
        signs += filter(None, [hud_art.icon(theme, words), english and hud_art.icon(theme, english)])
    anybody = {hud_art.icon(theme, word) for word in ("player", "person", "people")}      # a head says nothing about the game
    return next((sign for sign in signs if sign not in anybody), signs[0] if signs else hud_art.icon(theme, "star") or "")


def _colours(project: dict, screen: dict, look: dict) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Two colours of the plate, top and bottom: that of the menus, else the strongest one of the game, dark enough for a white sign."""
    import colorsys

    rows = _part(_part(_part(project, "blueprint"), "x-game-template"), "look").get("palette") or []
    own = [str(row.get("hex") if isinstance(row, dict) else row) for row in rows]
    menu = [str(_part(place, "colors").get("accent") or "") for place in (screen, look)]

    def known(texts: list[str]) -> list[tuple[float, float, float]]:
        return [colorsys.rgb_to_hls(*(int(text[at:at + 2], 16) / 255 for at in (1, 3, 5))) for text in texts if re.fullmatch(r"#[0-9a-fA-F]{6}", text)]

    def strength(one: tuple[float, float, float]) -> float:
        return one[2] * (1 - abs(2 * one[1] - 1))
    # Who has seen the menu knows the icon again. A grey menu says nothing: then the strongest colour of the game does.
    colour = next((one for one in known(menu) if strength(one) >= 0.25), None)
    hue, bright, strong = colour or max(known([*own, *menu, "#2a5caa"])[:8], key=strength)

    def shade(level: float) -> tuple[int, int, int]:
        return tuple(round(255 * part) for part in colorsys.hls_to_rgb(hue, level, min(0.75, max(0.25, strong))))
    level = min(0.42, max(0.30, bright))
    return shade(level), shade(level * 0.45)


def _drawn(side: int, sign: Any, colours: tuple, picture: Any) -> Any:
    """One size of the icon. The smaller it is, the larger is the sign in it."""
    from PIL import Image, ImageChops, ImageFilter

    import hud_art

    top, bottom = colours
    big = max(side, 64)
    fade = Image.linear_gradient("L").resize((big, big))
    ground = Image.composite(Image.new("RGB", (big, big), bottom), Image.new("RGB", (big, big), top), fade)
    if picture is not None and side >= WITH_PICTURE:
        short = min(picture.size)
        left, high = (picture.width - short) // 2, (picture.height - short) // 2
        scene = picture.crop((left, high, left + short, high + short)).resize((big, big), Image.Resampling.LANCZOS)
        # soft and in the colour of the plate: no letter of a screen in it can be read, and all sizes look like one program
        scene = Image.blend(ground, scene.filter(ImageFilter.GaussianBlur(big / 32)), 0.45)
        dark = Image.radial_gradient("L").resize((big, big)).point(lambda value: 110 - value * 2 // 5)      # darkest behind the sign
        ground = Image.composite(Image.new("RGB", (big, big), bottom), scene, dark)
    ground = ground.convert("RGBA")
    part = 0.86 if side <= 24 else 0.78 if side <= 48 else 0.66
    room = round(big * part)
    scale = room / max(sign.size)
    size = (max(1, round(sign.width * scale)), max(1, round(sign.height * scale)))
    figure = hud_art._resize(sign, size)
    place = ((big - size[0]) // 2, (big - size[1]) // 2)
    if side >= 32:
        shade = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        shade.paste((0, 0, 0, 170), (place[0], place[1] + max(1, big // 48)), figure.getchannel("A"))
        ground.alpha_composite(shade.filter(ImageFilter.GaussianBlur(big / 40)))
    ground.alpha_composite(figure, place)
    plate = hud_art._draw("round", big).getchannel("A")
    if side >= 48:
        inner = Image.new("L", (big, big), 0)
        line = max(1, big // 64)
        inner.paste(plate.resize((big - 2 * line, big - 2 * line), Image.Resampling.BOX), (line, line))
        rim = ImageChops.subtract(plate, inner).point(lambda value: value // 3)
        ground.paste((255, 255, 255, 255), (0, 0), rim)
    ground.putalpha(plate)
    if side < big:
        ground = hud_art._resize(ground, (side, side))
        colour = ground.convert("RGB").filter(ImageFilter.UnsharpMask(0.6, 90, 0))
        colour.putalpha(ground.getchannel("A"))
        ground = colour
    return ground


def _kept(picture: Any) -> bytes:
    """A picture as an .ico file and a program keep it: large ones as PNG, small ones as plain points, from the bottom up."""
    side = picture.width
    if side >= 256:
        out = io.BytesIO()
        picture.save(out, "PNG", optimize=True)
        return out.getvalue()
    pixels = picture.convert("RGBA")
    red, green, blue, alpha = pixels.split()
    from PIL import Image

    turned = Image.merge("RGBA", (blue, green, red, alpha)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    wide = (side + 31) // 32 * 4
    holes = alpha.transpose(Image.Transpose.FLIP_TOP_BOTTOM).point(lambda value: 0 if value else 255).convert("1").tobytes()
    row = (side + 7) // 8
    mask = b"".join(holes[at:at + row].ljust(wide, b"\0") for at in range(0, row * side, row))
    return struct.pack("<IiiHHIIiiII", 40, side, 2 * side, 1, 32, 0, len(turned.tobytes()) + len(mask), 0, 0, 0, 0) + turned.tobytes() + mask


def ico_file(icons: dict[int, bytes]) -> bytes:
    at, head, body = 6 + 16 * len(icons), struct.pack("<HHH", 0, 1, len(icons)), b""
    for side, data in sorted(icons.items()):
        head += struct.pack("<BBBBHHII", side % 256, side % 256, 0, 0, 1, 32, len(data), at + len(body))
        body += data
    return head + body


def _liked(project: dict) -> Path | None:
    """The picture the player liked best, copied into the project by the build."""
    directory = Path(project["directory"])
    for target in _part(_part(project, "blueprint"), "art").get("targets") or []:
        path = directory / str((target or {}).get("path") or "") if isinstance(target, dict) else None
        if path and path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and path.is_file():
            return path
    return None


def icons(project: dict, bevy_dir: Path) -> tuple[dict[int, bytes], str]:
    """({side: picture}, what it was made of)."""
    from PIL import Image

    import hud_art

    screen = _json(bevy_dir / "assets" / "hud" / "hud.json")
    theme = str(screen.get("theme") or "") or hud_art.pick(_part(_part(project, "blueprint"), "x-game-template"))
    source = _sign(theme, project)
    with hud_art._LOCK, hud_art._Shelf() as shelf:
        sign = hud_art._white(shelf.picture(source))
    sign = sign.crop(hud_art._box([sign]))
    liked, picture = _liked(project), None
    if liked:
        try:
            with Image.open(liked) as image:
                picture = image.convert("RGB")
                picture.thumbnail((1024, 1024))
        except (OSError, ValueError):
            liked = None
    colours = _colours(project, screen, hud_art._theme(theme))
    return {side: _kept(_drawn(side, sign, colours, picture)) for side in SIDES}, source + (f" on {liked.name}" if liked else "")


# ---------------------------------------------------------------------------
# Before and after the compiler
# ---------------------------------------------------------------------------

def _put(path: Path, data: bytes) -> bool:
    """Only when it is new: a newer date alone would make the compiler begin again."""
    try:
        if path.read_bytes() == data:
            return False
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    loose = path.with_name(path.name + ".part")
    loose.write_bytes(data)
    safe_write.copy(loose, path)
    loose.unlink(missing_ok=True)
    return True


def _made_of(project: dict, bevy_dir: Path) -> str:
    """Changes when the icon has to be drawn again."""
    document, liked = _part(project, "blueprint"), _liked(project)
    template = _part(document, "x-game-template")
    cast = [[item.get("role"), item.get("name")] for item in _part(template, "cast").get("items") or [] if isinstance(item, dict)]
    screen = _json(bevy_dir / "assets" / "hud" / "hud.json")
    parts = [RECIPE, card(project)["name"], cast, _part(template, "look").get("palette"), screen.get("theme"), screen.get("colors"),
             hashlib.sha256(liked.read_bytes()).hexdigest() if liked else ""]
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def prepare(bevy_dir: str | Path, project: dict) -> dict:
    """Writes what the compiler puts into the program besides the code. A game never fails over its icon: without one it is
    built all the same, and "problem" says why."""
    bevy_dir, facts = Path(bevy_dir), card(project)
    sheet, mark, problem = _json(bevy_dir / SHEET), _made_of(project, bevy_dir), ""
    drawn: dict[int, bytes] = {}
    if sheet.get("made_of") == mark and safe_write.whole(bevy_dir / ICON):
        drawn, source = _from_ico((bevy_dir / ICON).read_bytes()), str(sheet.get("sign") or "")
    if not drawn:
        try:
            drawn, source = icons(project, bevy_dir)
            _put(bevy_dir / ICON, ico_file(drawn))
        except Exception as exc:  # noqa: BLE001 - see above
            source, problem = "", f"{type(exc).__name__}: {exc}"
    program = program_name(facts["name"])
    words = {"ProductName": facts["name"], "FileDescription": facts["name"], "ProductVersion": str(facts["version"]),
             "FileVersion": str(facts["version"]), "Comments": facts["about"], "CompanyName": facts["maker"],
             "OriginalFilename": program, "InternalName": plain_name(facts["name"])}
    language = windows_program.GERMAN if facts["language"] == "de" else windows_program.ENGLISH
    _put(bevy_dir / RESOURCE, windows_program.resource_file(drawn, facts["version"], words, language))
    import closed_files

    script = BUILD_SCRIPT.read_text(encoding="utf-8")
    # the id never changes, so a game that gets another name still finds what its player has kept (remember.rs)
    known = re.sub(r"[^a-z0-9_-]", "", str(project.get("id") or "").lower())[:60]
    for key, value in {"version": facts["version"], "language": facts["language"], "resource": RESOURCE, "game_id": known,
                       "key": closed_files.key_of(bevy_dir).hex()}.items():
        script = script.replace("{{" + key + "}}", str(value))
    _put(bevy_dir / "build.rs", script.encode("utf-8"))
    done = {**facts, "sign": source, "made_of": "" if problem else mark, **({"problem": problem} if problem else {})}
    _put(bevy_dir / SHEET, (json.dumps(done, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    import game_title

    title = game_title.prepare(bevy_dir, project)
    return done if not title.get("problem") else {**done, "title_problem": title["problem"]}


def _from_ico(data: bytes) -> dict[int, bytes]:
    out = {}
    try:
        for number in range(struct.unpack_from("<H", data, 4)[0]):
            side, size, place = data[6 + 16 * number] or 256, *struct.unpack_from("<II", data, 14 + 16 * number)
            out[side] = data[place:place + size]
    except (struct.error, IndexError):
        return {}
    return out if sorted(out) == sorted(SIDES) else {}


def look_at(program: str | Path, assets: str | Path | None = None, here: Iterable[str | Path] = ()) -> dict:
    """What a finished program needs from the PC it runs on, read from the program itself.

    "needs": files of Windows it asks for; "foreign": files that do not belong to Windows; "places": folders of this computer
    that the program or its texts name; "says": what Windows shows of it; "icon": the sizes of its icon.
    """
    try:
        needs = windows_program.needs(program)
        out = {"needs": needs, "foreign": windows_program.foreign(needs), "places": windows_program.own_places(program, here),
               "says": windows_program.said(program), "icon": windows_program.pictures(program)}
    except (OSError, windows_program.ProgramError) as exc:
        return {"problem": f"the finished program could not be read: {exc}"}
    for path in sorted(Path(assets).rglob("*")) if assets else []:
        if path.suffix.lower() in (".json", ".txt", ".ron", ".toml", ".csv") and path.is_file():
            out["places"] += [f"{path.name}: {place}" for place in windows_program.own_places(path, here)] if path.stat().st_size else []
    out["places"] = out["places"][:20]
    return out


def trouble(looked: dict) -> list[str]:
    """What may stop the game on another PC, in plain sentences; [] when nothing does."""
    out = []
    if names := looked.get("foreign"):
        out.append(f"On another PC the game may not start: it asks for {_listed(names)}, and that is no part of Windows.")
    if places := looked.get("places"):
        out.append(f"On another PC something may be missing: the game looks at {len(places)} place{'s' if len(places) > 1 else ''} "
                   "that only this computer has.")
    return out


def _listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
