"""The realistic look of a Bevy game: photographed ground, roads and skies, simulated explosions,
and tracks that stay.

A template that says `look.detail` "realistic" or "mixed" gets all of it, every other game stays
exactly as bevy_world.py makes it. Three things come together here:

* `chosen` cuts the marked parts of a host template (`//[real]`, `//[plain]`, `//[end]`) to the
  look of the game. Without the realistic look the text is the one without any marks.
* `prepare` writes the additional sources (`EXTRA`), src/surfaces.rs and the pictures.
* The pictures come from the owned photographs (ambientCG and Poly Haven, both CC0). Making them
  takes a while, so the finished ones wait in GameReady/real-look for the next game. Where the
  library is missing, drawn ones take their place.
"""
from __future__ import annotations

import functools
import io
import os
import re
import tempfile
import zipfile
from pathlib import Path

import bevy_fx_sheets
import config

DETAILS = ("realistic", "mixed")
TEMPLATES = Path(__file__).resolve().parent / "bevy_templates"
# Raise this when the pictures change: every realistic game then gets new ones.
VERSION = 1
SIDE = 1024
SKY = (2048, 512)
PREFIX = "dex_real_"
# Sources only a realistic game has: template -> file under src.
EXTRA = {"land_real": "land/real.rs", "fx_real": "fx/real.rs", "look_real": "look/real.rs", "tracks": "tracks.rs",
         "smoke_real": "fx/smoke.rs", "steady_real": "look/steady.rs", "pace": "pace.rs", "houses": "houses.rs",
         "card_real": "look/card.rs", "press_real": "look/press.rs"}
# The widths among which the game chooses when it knows how much room the graphics card has.
MODEL_WIDTHS = (4096, 2048, 1024, 512, 256)
# Bytes on the card that the pictures inside the models of a simple game may take together.
SIMPLE_ROOM = 768 << 20


def detail(blueprint: dict | None) -> str:
    template = (blueprint or {}).get("x-game-template")
    look = template.get("look") if isinstance(template, dict) else None
    return str((look.get("detail") if isinstance(look, dict) else "") or "")


def is_real(blueprint: dict | None) -> bool:
    return detail(blueprint) in DETAILS


# -- host templates ------------------------------------------------------------
_MARK = re.compile(r"^[ \t]*//\[(real|plain|end)\][ \t]*\n", re.M)


def chosen(text: str, real: bool) -> str:
    """A host template with the parts of one look. `//[real]` begins what only a realistic game
    has, `//[plain]` what all others have instead, `//[end]` ends both."""
    out, at, keeps = [], 0, True
    for mark in _MARK.finditer(text):
        if keeps:
            out.append(text[at:mark.start()])
        keeps = {"real": real, "plain": not real, "end": True}[mark.group(1)]
        at = mark.end()
    if keeps:
        out.append(text[at:])
    return "".join(out)


# -- photographed ground -------------------------------------------------------
class Soil:
    """One photographed surface: how many metres its picture is wide in a game, its colour
    against the photograph, how rough it is and how deep a wheel sinks into it."""

    def __init__(self, name: str, metres: float, tint=(1.0, 1.0, 1.0), rough: float = 0.92, soft: float = 0.8):
        self.name, self.metres, self.tint, self.rough, self.soft = name, metres, tint, rough, soft


_MUD = Soil("Ground110", 2.8, (0.62, 0.53, 0.45), 0.88, 1.0)
_DIRT = Soil("Ground103", 3.2, (0.72, 0.69, 0.66), 0.94, 1.0)
_RUBBLE = Soil("Ground112", 3.0, (1.02, 0.99, 0.94), 0.93, 0.8)

# What lies there, what lies there in patches, the earth underneath (also in ruts, craters and
# on bald spots), and the rock of steep slopes.
SETS: dict[str, tuple[Soil, Soil, Soil, Soil]] = {
    "grass": (Soil("Grass004", 2.4, (0.95, 0.92, 0.88), 0.95, 0.85), Soil("Ground037", 3.4, (0.86, 0.86, 0.80), 0.95, 0.9),
              Soil("Ground103", 3.2, (0.66, 0.60, 0.53), 0.93, 1.0), Soil("Rock051", 6.0, (0.8, 0.8, 0.8), 0.9, 0.1)),
    "forest": (Soil("ScatteredLeaves009", 2.2, (0.74, 0.72, 0.70), 0.95, 0.8), Soil("Ground037", 3.4, (0.72, 0.76, 0.68), 0.95, 0.9),
               Soil("Ground048", 3.0, (0.80, 0.80, 0.80), 0.93, 1.0), Soil("Rock063", 6.0, (0.8, 0.8, 0.8), 0.9, 0.1)),
    "dirt": (_DIRT, Soil("Ground037", 3.4, (0.47, 0.41, 0.50), 0.95, 0.9), _MUD, Soil("Rock060", 6.0, (0.95, 0.90, 0.85), 0.9, 0.1)),
    "gravel": (_RUBBLE, Soil("Ground108", 3.0, (0.86, 0.86, 0.86), 0.93, 0.6), _MUD, Soil("Rock030", 6.0, (0.9, 0.9, 0.9), 0.9, 0.1)),
    "sand": (Soil("Ground093C", 5.0, (0.74, 0.65, 0.54), 0.93, 0.62), Soil("Ground080", 6.0, (0.92, 0.80, 0.64), 0.93, 0.62),
             Soil("Ground104", 3.4, (1.50, 1.48, 1.80), 0.93, 0.7), Soil("Rock051", 6.0, (1.0, 0.86, 0.68), 0.9, 0.1)),
    "snow": (Soil("Snow014", 3.6, (0.86, 0.87, 0.89), 0.78, 0.95), Soil("Snow015", 3.4, (0.80, 0.80, 0.80), 0.85, 0.95),
             Soil("Ground110", 2.8, (0.55, 0.48, 0.42), 0.85, 1.0), Soil("Rock030", 6.0, (0.9, 0.9, 0.95), 0.9, 0.1)),
    "ash": (Soil("Ground110", 2.8, (0.62, 0.60, 0.58), 0.94, 0.9), Soil("Gravel043", 2.6, (0.6, 0.6, 0.6), 0.94, 0.8),
            Soil("Ground110", 2.8, (0.32, 0.30, 0.28), 0.94, 1.0), Soil("Rock035", 6.0, (0.8, 0.8, 0.8), 0.9, 0.1)),
    "asphalt": (Soil("Road012A", 4.0, (0.95, 0.95, 0.95), 0.86, 0.12), Soil("Road012B", 4.0, (0.90, 0.90, 0.90), 0.86, 0.12),
                _RUBBLE, Soil("Rock030", 6.0, (0.9, 0.9, 0.9), 0.9, 0.1)),
    "concrete": (Soil("Concrete031", 4.0, (0.95, 0.94, 0.91), 0.86, 0.10), Soil("Asphalt031", 3.0, (0.80, 0.79, 0.77), 0.9, 0.12),
                 _RUBBLE, Soil("Rock030", 6.0, (0.9, 0.9, 0.9), 0.9, 0.1)),
    "stone": (Soil("PavingStones150", 2.6, (0.86, 0.85, 0.83), 0.84, 0.08), Soil("PavingStones138", 3.0, (0.72, 0.72, 0.70), 0.88, 0.1),
              _RUBBLE, Soil("Rock064", 6.0, (0.8, 0.8, 0.8), 0.9, 0.1)),
    "tile": (Soil("PavingStones128", 3.0, (0.9, 0.9, 0.9), 0.6, 0.0),) * 3 + (Soil("Concrete031", 4.0, rough=0.9, soft=0.0),),
    "wood": (Soil("WoodFloor051", 2.4, rough=0.6, soft=0.0),) * 3 + (Soil("Concrete031", 4.0, rough=0.9, soft=0.0),),
    "marble": (Soil("Marble012", 3.0, rough=0.25, soft=0.0),) * 3 + (Soil("Concrete031", 4.0, rough=0.9, soft=0.0),),
    "carpet": (Soil("Carpet016", 1.6, rough=0.98, soft=0.0),) * 3 + (Soil("Concrete031", 4.0, rough=0.9, soft=0.0),),
}
# Laid by people: its joints may not be cut by turned or moved copies.
BUILT = frozenset({"concrete", "stone", "tile", "wood", "marble", "carpet"})
_KINDS = (
    ("snow", ("snow", "ice", "frost", "arctic", "winter")), ("sand", ("sand", "desert", "dune", "beach")),
    ("forest", ("forest", "wood land", "woodland", "jungle", "leaves")),
    ("grass", ("grass", "meadow", "field", "moss", "clover", "lawn", "park", "farm")),
    ("wood", ("wood", "parquet", "plank")), ("marble", ("marble",)), ("carpet", ("carpet",)),
    ("asphalt", ("asphalt", "road", "street", "tarmac", "runway")),
    ("tile", ("tile", "floor", "metal")), ("concrete", ("concrete", "cement")),
    ("stone", ("cobble", "stone", "pav", "plaza", "brick")), ("ash", ("ash", "burnt", "lava", "volcan")),
    ("gravel", ("gravel", "rubble", "ruin", "rock", "cave")), ("dirt", ("dirt", "mud", "soil", "earth")),
)
# Asphalt, broken asphalt, trodden earth, rubble at the edges, paving stones, driven snow.
ROAD = (Soil("Road012A", 4.0, (0.95, 0.95, 0.96), 0.86, 0.10), Soil("Road012B", 4.0, (0.88, 0.88, 0.88), 0.88, 0.12),
        Soil("Ground103", 3.2, (0.80, 0.74, 0.67), 0.94, 1.0), Soil("Ground112", 3.0, (0.78, 0.74, 0.69), 0.94, 0.9),
        Soil("PavingStones150", 2.6, (0.86, 0.85, 0.83), 0.84, 0.08), Soil("Snow014", 3.6, (0.72, 0.73, 0.75), 0.72, 0.95))


def set_of(kind: str, name: str = "") -> str:
    """The photographed ground for a kind of ground ("desert"), or for its name."""
    for words in (str(kind or "").lower(), str(name or "").lower()):
        for found, parts in _KINDS:
            if any(part in words for part in parts):
                return found
    return "dirt"


def _photo(library: Path, soil: Soil):
    """Colour and shape (which way it leans, how high it is) of a surface as two pictures."""
    import numpy as np
    from PIL import Image

    parts = {}
    try:
        for pack in sorted((library / "FreeAssets" / "ambientCG" / soil.name).glob("*.zip")):
            with zipfile.ZipFile(pack) as archive:
                for name in archive.namelist():
                    found = re.search(r"_(Color|NormalGL|Displacement|AmbientOcclusion)\.(jpg|png)$", name)
                    if found and found.group(1) not in parts:
                        with Image.open(io.BytesIO(archive.read(name))) as picture:
                            whole = picture.convert("RGB" if found.group(1) in ("Color", "NormalGL") else "L")
                            side = (SIDE, SIDE)
                            parts[found.group(1)] = np.asarray(whole.resize(side, Image.LANCZOS), np.float32) / 255
            if "Color" in parts and "NormalGL" in parts:
                break
    except (OSError, ValueError, zipfile.BadZipFile):
        parts = {}
    if "Color" not in parts or "NormalGL" not in parts:
        return _drawn(soil)
    color = parts["Color"] ** 2.2 * np.array(soil.tint, np.float32)
    if "AmbientOcclusion" in parts:
        color *= (0.45 + 0.55 * parts["AmbientOcclusion"])[..., None]
    height = parts.get("Displacement", color.mean(-1))
    low, high = np.percentile(height, (1, 99))
    height = np.clip((height - low) / max(float(high - low), 1e-3), 0, 1)
    shape = np.dstack([parts["NormalGL"][..., :2], height])
    return np.clip(color, 0, 1) ** (1 / 2.2), shape


def _drawn(soil: Soil):
    """The same without a photograph: grain and clods in the colour of its name."""
    import numpy as np

    import bevy_world

    name = soil.name.lower()
    base = next((color for word, color in (
        ("grass", (0.10, 0.14, 0.05)), ("snow", (0.72, 0.75, 0.80)), ("ground093", (0.60, 0.52, 0.40)),
        ("ground080", (0.58, 0.50, 0.38)), ("leaves", (0.20, 0.13, 0.05)), ("rock", (0.16, 0.15, 0.14)),
        ("road", (0.07, 0.07, 0.07)), ("asphalt", (0.09, 0.09, 0.09)), ("concrete", (0.32, 0.32, 0.30)),
        ("marble", (0.55, 0.54, 0.52)), ("stones", (0.26, 0.25, 0.23)), ("wood", (0.22, 0.13, 0.07)),
    ) if word in name), (0.22, 0.17, 0.12))
    seed = sum(map(ord, soil.name))
    clods, grain = bevy_world._noise(SIDE, 14, seed, 5), bevy_world._noise(SIDE, 90, seed + 1, 3)
    height = np.clip(clods * 0.65 + grain * 0.35, 0, 1)
    lean = [(np.roll(height, 1, axis) - np.roll(height, -1, axis)) * way for axis, way in ((1, 6.0), (0, -6.0))]
    # The tints turn the hue of a photograph; here only their light counts.
    light = min(sum(soil.tint) / 3, 1.0)
    color = np.array(base) * light * (0.55 + 0.9 * height)[..., None]
    shape = np.dstack([*(np.clip(part * 0.5 + 0.5, 0, 1) for part in lean), height])
    return np.clip(color, 0, 1) ** (1 / 2.2), shape


def _jpeg(layers) -> bytes:
    import numpy as np
    from PIL import Image

    out = io.BytesIO()
    whole = np.clip(np.concatenate(layers, 0) * 255 + 0.5, 0, 255).astype(np.uint8)
    Image.fromarray(whole).save(out, "JPEG", quality=91, subsampling=0)
    return out.getvalue()


def _soils(library: Path, soils) -> tuple[bytes, bytes]:
    known: dict[str, tuple] = {}
    made = []
    for soil in soils:
        key = f"{soil.name}{soil.tint}"
        if key not in known:
            known[key] = _photo(library, soil)
        made.append(known[key])
    return _jpeg([color for color, _ in made]), _jpeg([shape for _, shape in made])


# -- photographed skies --------------------------------------------------------
# Clear, some clouds, evening, grey, night: the order is known to look/real.rs.
SKIES = ("autumn_field_puresky", "kloofendal_48d_partly_cloudy_puresky", "kloppenheim_06_puresky",
         "overcast_soil_puresky", "rogland_clear_night")
# The picture goes from the zenith to this many degrees below the horizon.
SKY_BELOW = 2.0
# A pixel of 255 is this many times as bright as the middle of the sky.
SKY_RANGE = 6.0


def _radiance(path: Path, rows: int):
    """The upper rows of a .hdr picture, linear."""
    import numpy as np

    data = path.read_bytes()
    at = data.index(b"\n\n") + 2
    end = data.index(b"\n", at)
    _, height, _, width = data[at:end].split()
    height, width, at = int(height), int(width), end + 1
    out = np.zeros((min(rows, height), 4, width), np.uint8)
    for row in out:
        if data[at] != 2 or data[at + 1] != 2:
            raise ValueError("old way of packing")
        at += 4
        for channel in row:
            x = 0
            while x < width:
                count = data[at]
                if count > 128:
                    channel[x:x + count - 128] = data[at + 1]
                    x, at = x + count - 128, at + 2
                else:
                    channel[x:x + count] = np.frombuffer(data, np.uint8, count, at + 1)
                    x, at = x + count, at + 1 + count
    power = np.ldexp(1.0, out[:, 3].astype(np.int32) - 136).astype(np.float32)
    return out[:, :3].transpose(0, 2, 1).astype(np.float32) * power[..., None], height


def _sky(library: Path, number: int):
    """One sky, the sun turned to the middle of the picture and taken out: the game has its own."""
    import numpy as np
    from PIL import Image

    width, height = SKY
    try:
        photo, whole = _radiance(library / "FreeAssets" / "PolyHaven" / "hdris" / f"{SKIES[number]}_2k.hdr", 1040)
    except (OSError, ValueError, IndexError):
        return _drawn_sky(number)
    rows = round(whole * (90 + SKY_BELOW) / 180)
    light = photo[:rows].sum(-1)
    column = int(np.unravel_index(light.argmax(), light.shape)[1])
    photo = np.roll(photo, width // 2 - column, 1)
    if number == 4:
        # Hills stand before the lower stars: above them the sky goes on as haze.
        line = round(whole * 0.36)
        haze = np.median(photo[line - 60:line], (0, 1))
        for row in range(line - 90, rows):
            part = min(1.0, (row - line + 90) / 90)
            photo[row] = photo[row] * (1 - part) + haze * part
    photo = photo[:rows] / float(np.median(photo[:rows].max(-1)))
    # The brightest parts are softened, so that white clouds keep their shape.
    peak = photo.max(-1, keepdims=True)
    photo = photo / np.maximum(peak, 1e-6) * (SKY_RANGE * (1 - np.exp(-peak / SKY_RANGE)))
    small = [np.asarray(Image.fromarray(photo[..., c]).resize((width, height), Image.BICUBIC)) for c in range(3)]
    return np.clip(np.dstack(small), 0, SKY_RANGE)


def _drawn_sky(number: int):
    import numpy as np

    import bevy_world

    width, height = SKY
    up = 1 - (np.arange(height) + 0.5) / height
    much = (0.0, 0.45, 0.5, 0.95, 0.0)[number]
    low, high = (((1.0, 1.05, 1.1), (0.45, 0.65, 1.0)), ((1.0, 1.05, 1.1), (0.4, 0.6, 0.95)),
                 ((1.5, 1.0, 0.6), (0.6, 0.7, 0.95)), ((1.0, 1.0, 1.0), (0.9, 0.92, 0.95)),
                 ((1.0, 1.05, 1.15), (0.7, 0.8, 1.0)))[number]
    base = np.array(low) + (np.array(high) - np.array(low)) * (up ** 0.6)[:, None]
    cover = np.tile(bevy_world._noise(height, 5, 60 + number, 5), (1, width // height))
    cloud = np.clip((cover - (0.85 - much * 0.6)) / 0.25, 0, 1)[..., None]
    out = base[:, None] * (1 - cloud * 0.8) + cloud * 0.8 * (1.0 + 0.9 * (cover[..., None] - 0.5))
    if number == 4:
        stars = np.random.default_rng(4).random((height, width)) > 0.9985
        out = out + stars[..., None] * 3.0
    return out


@functools.lru_cache(maxsize=1)
def _skies(library: str) -> tuple[bytes, tuple]:
    """All skies in one picture, and how much light comes from where, 16 by 8 for each."""
    import numpy as np

    layers, tables = [], []
    for number in range(len(SKIES)):
        sky = _sky(Path(library), number)
        layers.append((sky / SKY_RANGE) ** (1 / 2.2))
        height, width = sky.shape[0] // 8, sky.shape[1] // 16
        table = sky.reshape(8, height, 16, width, 3).mean((1, 3))
        tables.append(np.round(np.sqrt(np.clip(table / SKY_RANGE, 0, 1)) * 255).astype(int).tolist())
    return _jpeg(layers), tuple(tables)


# -- what waits for the next game ------------------------------------------------
def _kept(name: str) -> Path:
    return Path(config.GAME_READY_ROOT) / "real-look" / f"v{VERSION}-{name}"


def _keep(name: str, data: bytes) -> None:
    """For the next game. A drive that is full or read-only is no reason to stop."""
    target = _kept(name)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        handle, draft = tempfile.mkstemp(dir=target.parent)
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        os.replace(draft, target)
    except OSError:
        pass


def _pictures(name: str, library: Path, soils) -> tuple[bytes, bytes]:
    names = [f"{name}_{part}.jpg" for part in ("c", "d")]
    owned = all((library / "FreeAssets" / "ambientCG" / soil.name).is_dir() for soil in soils)
    if owned:
        try:
            return tuple(_kept(one).read_bytes() for one in names)
        except OSError:
            pass
    made = _soils(library, soils)
    if owned:
        for one, data in zip(names, made):
            _keep(one, data)
    return made


def _sky_pictures(library: Path) -> tuple[bytes, tuple]:
    import json

    owned = (library / "FreeAssets" / "PolyHaven" / "hdris" / f"{SKIES[1]}_2k.hdr").is_file()
    if owned:
        try:
            return _kept("sky.jpg").read_bytes(), json.loads(_kept("sky.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    picture, tables = _skies(str(library))
    if owned:
        _keep("sky.json", json.dumps(tables).encode())
        _keep("sky.jpg", picture)
    return picture, tables


# -- into a game ---------------------------------------------------------------
_HEAD = """//! The photographed surfaces and skies of this game. Generated by Cinti DEX with its pictures;
//! do not edit.

/// One ground of the game: four surfaces in one picture. What lies there, what lies there in
/// patches, the earth underneath, the rock of steep slopes.
pub struct DexSurface {
    /// Name of the ground in GROUNDS.
    pub ground: &'static str,
    pub color: &'static str,
    /// Which way the surface leans (x, y) and how high it is.
    pub shape: &'static str,
    /// Colour against the photograph, so that it comes nearer to the picture the game chose.
    pub tint: [f32; 3],
    /// Its colour as a whole (sRGB), for dust.
    pub tone: [f32; 3],
    pub metres: [f32; 4],
    pub rough: [f32; 4],
    /// How deep wheels and shells go in, 0 to 1.
    pub soft: [f32; 4],
    /// Laid by people, with joints.
    pub built: bool,
    pub snow: bool,
    pub sand: bool,
}
"""


def _four(values) -> str:
    return "[" + ", ".join(f"{value:.3f}" for value in values) + "]"


def _mean(color: bytes, layers: int):
    import numpy as np
    from PIL import Image

    with Image.open(io.BytesIO(color)) as picture:
        first = picture.crop((0, 0, picture.width, picture.height // layers)).resize((16, 16), Image.BOX)
        return (np.asarray(first, np.float32) / 255).mean((0, 1))


def surfaces(grounds: list[dict], library: Path) -> tuple[str, dict[str, bytes]]:
    """src/surfaces.rs and the pictures it names. `grounds`: name, kind and tone of each."""
    import numpy as np

    files: dict[str, bytes] = {}
    rows = []
    for ground in grounds or [{"name": "ground", "kind": "", "tone": None}]:
        name = set_of(ground.get("kind"), "" if ground.get("kind") else ground.get("name"))
        soils = SETS[name]
        color, shape = f"{PREFIX}{name}_c.jpg", f"{PREFIX}{name}_d.jpg"
        if color not in files:
            files[color], files[shape] = _pictures(name, library, soils)
        mean = _mean(files[color], len(soils))
        tint = np.ones(3)
        if ground.get("tone") and ground.get("kind"):
            wanted = np.array(ground["tone"], np.float32) ** 2.2
            tint = np.clip(wanted / np.maximum(mean ** 2.2, 0.004), 0.55, 1.8) ** 0.22
        tone = np.clip(mean ** 2.2 * tint, 0, 1) ** (1 / 2.2)
        rows.append(
            f'    DexSurface {{ ground: "{ground["name"]}", color: "{color}", shape: "{shape}",\n'
            f"        tint: {_four(tint)}, tone: {_four(tone)},\n"
            f"        metres: {_four(soil.metres for soil in soils)}, rough: {_four(soil.rough for soil in soils)},\n"
            f"        soft: {_four(soil.soft for soil in soils)}, built: {str(name in BUILT).lower()}, "
            f"snow: {str(name == 'snow').lower()}, sand: {str(name == 'sand').lower()} }},\n")
    files[f"{PREFIX}road_c.jpg"], files[f"{PREFIX}road_d.jpg"] = _pictures("road", library, ROAD)
    files[f"{PREFIX}sky.jpg"], tables = _sky_pictures(library)
    flat = ",\n".join("    [" + ", ".join(str(value) for row in table for cell in row for value in cell) + "]"
                      for table in tables)
    source = (f"{_HEAD}\npub const SURFACES: &[DexSurface] = &[\n{''.join(rows)}];\n\n"
              f"/// Metres one picture of each surface of a road is wide.\n"
              f"pub const ROAD_METRES: [f32; {len(ROAD)}] = {_four(soil.metres for soil in ROAD)};\n"
              f"pub const ROAD_ROUGH: [f32; {len(ROAD)}] = {_four(soil.rough for soil in ROAD)};\n"
              f"pub const ROAD_SOFT: [f32; {len(ROAD)}] = {_four(soil.soft for soil in ROAD)};\n\n"
              f"/// Clear, some clouds, evening, grey, night: 8 rows from the zenith down, 16 columns with the\n"
              f"/// sun in the middle, red green blue as roots.\n"
              f"pub const SKY_LIGHT: [[u8; 384]; {len(tables)}] = [\n{flat},\n];\n")
    films, more = _films(any(set_of(ground.get("kind"), ground.get("name")) == "sand" for ground in grounds))
    files.update(more)
    return source + films, files


def _pictures_inside(model: Path) -> list[tuple[bytes, tuple[int, int]]]:
    """A key and the size of every picture in a .glb file. Reads only the beginning of each: a
    game may lie on a slow disk and have many models."""
    import hashlib
    import json
    import struct

    from PIL import Image

    found = []
    try:
        with model.open("rb") as file:
            length = struct.unpack_from("<I", file.read(20), 12)[0]
            head, start = json.loads(file.read(length)), 28 + length
            for picture in head.get("images") or []:
                view = head["bufferViews"][picture["bufferView"]]
                file.seek(start + view.get("byteOffset", 0))
                raw = file.read(min(view["byteLength"], 1 << 17))
                with Image.open(io.BytesIO(raw)) as opened:
                    found.append((hashlib.md5(raw).digest() + str(view["byteLength"]).encode(), opened.size))
    except (KeyError, IndexError, ValueError, OSError, struct.error):
        pass  # what cannot be read here is not counted
    return found


def model_bytes(assets: Path) -> list[tuple[int, int]]:
    """How many bytes on the graphics card the pictures inside all models need when none is wider
    than that, pressed to one byte for each point (press.rs), with all smaller copies. The same
    picture in two models counts once."""
    known = {key: size for model in sorted((assets / "models").glob("*.glb")) for key, size in _pictures_inside(model)}
    table = []
    for most in MODEL_WIDTHS:
        whole = 0
        for width, height in known.values():
            part = min(1.0, most / max(width, height))
            whole += int(width * part) * int(height * part) * 4 // 3
        table.append((most, whole))
    return table


def widest(assets: Path) -> int:
    """How wide the pictures inside the models of a simple game may be. They lie on the graphics
    card as they are, and a game takes no more room there than `SIMPLE_ROOM` for all of them. Simple
    models have few and small ones: then it is no limit at all."""
    sizes = [size for model in sorted((assets / "models").glob("*.glb")) for _, size in _pictures_inside(model)]
    for most in MODEL_WIDTHS:
        parts = [min(1.0, most / max(size)) for size in sizes]
        if sum(width * height * part * part for (width, height), part in zip(sizes, parts)) * 4 * 4 / 3 <= SIMPLE_ROOM:
            return most
    return MODEL_WIDTHS[-1]


def widest_line(blueprint: dict, assets: Path) -> str:
    """The same as the last line of src/places.rs. A realistic game asks the card itself."""
    if is_real(blueprint):
        return ""
    return ("\n/// No picture inside a model is wider on the graphics card, so that there is room for all of them.\n"
            f"pub const WIDEST: u32 = {widest(assets)};\n")


def _films(sand: bool) -> tuple[str, dict[str, bytes]]:
    """The films of the effects (bevy_fx_sheets.py) for src/surfaces.rs, and their files."""
    import json

    root = Path(config.GAME_READY_ROOT)
    files: dict[str, bytes] = {}
    known = {"layers": [0] * 8, "cuts": []}
    if bevy_fx_sheets.ready(root):
        found = {}
        for sheet in (*bevy_fx_sheets.FILMS, bevy_fx_sheets.PUFFS):
            if sheet == bevy_fx_sheets.SANDY and (not sand or sheet not in bevy_fx_sheets.owned(root)):
                continue
            stem = sheet.removesuffix(".png")
            names = (f"fx-{stem}-a.jpg", f"fx-{stem}-b.jpg", f"fx-{stem}.json")
            try:
                a, b, cuts = (_kept(name).read_bytes() for name in names)
                found[sheet] = (a, b, json.loads(cuts))
            except (OSError, ValueError):
                a, b, cuts = found[sheet] = bevy_fx_sheets.page_of(root, sheet)
                for name, data in zip(names, (a, b, json.dumps(cuts).encode())):
                    _keep(name, data)
        a, b, known = bevy_fx_sheets.strips(found, sand)
        files = {f"{PREFIX}fx_a.jpg": a, f"{PREFIX}fx_b.jpg": b,
                 f"{PREFIX}CREDITS.txt": bevy_fx_sheets.credits(root).encode("utf-8")}
    cuts = "".join(f"    {_cut(cut)},\n" for cut in known["cuts"])
    return (f"\n/// False: this computer had no films of explosions, the drawn effects stay.\n"
            f"pub const FILMS: bool = {str(bool(files)).lower()};\n"
            f"/// Which page of the strip each film of fx/real.rs is.\n"
            f"pub const FX_LAYERS: [usize; {len(known['layers'])}] = {known['layers']};\n"
            f"/// What part of its frame each picture shows: left, top, width, height.\n"
            f"pub const FX_CUTS: &[[f32; 4]] = &[\n{cuts}];\n"), files


def _cut(cut) -> str:
    return "[" + ", ".join(f"{value:.4f}" for value in cut) + "]"


def _write(target: Path, data: bytes) -> None:
    if not target.exists() or target.stat().st_size != len(data) or target.read_bytes() != data:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def is_other(bevy_dir: Path, blueprint: dict) -> bool:
    """True when the host in this folder was written for another look than the game has now."""
    return (bevy_dir / "src" / "surfaces.rs").exists() != is_real(blueprint)


def _grounds(places: str) -> list[dict]:
    """The grounds of a game as src/places.rs lists them."""
    return [{"name": name, "kind": kind, "tone": [float(part) for part in tone.split(",")]}
            for name, kind, tone in re.findall(
                r'DexGroundPicture \{ name: "([^"]*)", kind: "([^"]*)", texture: "[^"]*", tone: \[([^\]]*)\]', places)]


def prepare(bevy_dir: Path, blueprint: dict, places: str) -> None:
    """Everything only a realistic game has; for all others whatever an earlier look left goes.
    `places` is src/places.rs."""
    source_dir, assets = bevy_dir / "src", bevy_dir / "assets"
    if not is_real(blueprint):
        for name in (*EXTRA.values(), "surfaces.rs"):
            (source_dir / name).unlink(missing_ok=True)
        for folder in {(source_dir / name).parent for name in EXTRA.values()} - {source_dir}:
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
        for old in assets.glob(f"{PREFIX}*"):
            old.unlink()
        return
    for template, name in EXTRA.items():
        _write(source_dir / name, (TEMPLATES / f"{template}.rs.tmpl").read_bytes().replace(b"\r\n", b"\n"))
    source, files = surfaces(_grounds(places), Path(config.USB_ROOT))
    sizes = ", ".join(f"({most}, {whole:_})" for most, whole in model_bytes(assets))
    source += ("\n/// The bytes that the pictures inside all models need when none is wider than so many points\n"
               "/// (look/card.rs chooses).\n"
               f"pub const MODEL_BYTES: [(u32, u64); {len(MODEL_WIDTHS)}] = [{sizes}];\n")
    _write(source_dir / "surfaces.rs", source.encode("utf-8"))
    for name, data in files.items():
        _write(assets / name, data)
    for old in assets.glob(f"{PREFIX}*"):
        if old.name not in files:
            old.unlink()
