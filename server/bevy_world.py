"""What every Bevy game needs to look alive, made by code from the owned packs.

`write_effects` puts the pictures of src/fx.rs into a game: one strip of square pictures,
puffs with their own light and shadow, flames, sparks, leaves, scorch marks. Artists' pictures
come from the library; where a pack is missing, a drawn one takes its place, so every game
always has all of them. `places_source` is src/places.rs: the maps of the game with their
grounds, backdrops, light and weather.
"""
from __future__ import annotations

import functools
import io
import json
import re
import zipfile
from pathlib import Path

import bevy_look
import cast_lacks
import cast_languages
import cast_people
import config
import endings
import first_steps
import game_levels
import hud_plan

# Raise this when the pictures change: every game then gets new ones with its next build.
VERSION = 2
SIDE = 256
EFFECTS = "dex_fx.png"
ROADS = {name: f"dex_road_{name}.jpg" for name in ("asphalt", "dirt", "stone", "snow")}

_FX = ("Synty/POLYGON - Particle FX Pack/POLYGON_Particle_FX_SourceFiles_v2.zip",
       "Source Files/Textures/PolygonParticles_")
_FLAMES = ("Synty/POLYGON - Dark Fortress/POLYGON_Dark_Fortress_SourceFiles_v4.zip",
           "Texture/FX/Fire/FireFlame_Large_01.png")
_SAMURAI = ("Synty/POLYGON - Samurai Empire/POLYGON_Samurai_Empire_SourceFiles_v1.zip",
            "SourceFiles/Textures/SamuraiEmpire/FX/")
_FLASH = ("Synty/POLYGON - Sci-Fi Space Pack/POLYGON_Scifi_Space_SourceFiles_v2.zip",
          "SourceFiles/Textures/FX_Textures/Explosion.png")
_CRACK = ("Synty/POLYGON - Horror Mansion/POLYGON_Horror_Mansion_SourceFiles_v6.zip",
          "Textures/Decals/Decals_Crack_Large_01.png")
_SCORCH = ("Synty/POLYGON - Military Warehouse Map/POLYGON_Military_Warehouse_SourceFiles_v1.zip",
           "SourceFiles/Textures/Decals/Decal_Grunge_01.png")
_POOL = ("Synty/POLYGON - Horror Carnival/POLYGON_Horror_Carnival_SourceFiles_v4.zip",
         "Textures/Decals/Decal_Stain_06.png")
_ROAD_TILES = {"asphalt": "Asphalt031", "dirt": "Ground054", "snow": "Snow01"}

FLAME_FRAMES = 16
# The order is known to src/fx.rs (constants of the same names there).
LAYERS = ("puff", "puff", "puff", "puff", *("flame",) * FLAME_FRAMES,
          "flash", "soft", "sparkle", "ring", "rune", "streak", "leaf", "leaf", "leaf", "leaf",
          "scorch", "crack", "pool", "flake", "drop", "crown", "shard", "bank")


# -- drawing -----------------------------------------------------------------
def _grid(side: int):
    import numpy as np

    line = (np.arange(side, dtype=np.float32) + 0.5) / side * 2 - 1
    return np.meshgrid(line, line)


def _step(low: float, high: float, value):
    import numpy as np

    part = np.clip((value - low) / (high - low), 0, 1)
    return part * part * (3 - 2 * part)


def _noise(side: int, cells: int, seed: int, layers: int = 4):
    """Soft spots that repeat without a seam, 0 to 1."""
    import numpy as np

    spots = np.random.default_rng(seed)
    total, weight, whole = np.zeros((side, side), np.float32), 1.0, 0.0
    for _ in range(layers):
        lattice = spots.random((cells, cells), dtype=np.float32)
        at = (np.arange(side) + 0.5) / side * cells
        low = np.floor(at).astype(int)
        part = at - low
        part = (part * part * (3 - 2 * part)).astype(np.float32)
        a, b = low % cells, (low + 1) % cells
        rows = lattice[a] * (1 - part)[:, None] + lattice[b] * part[:, None]
        total += weight * (rows[:, a] * (1 - part)[None] + rows[:, b] * part[None])
        whole, weight, cells = whole + weight, weight / 2, cells * 2
    total /= whole
    return (total - total.min()) / max(1e-6, float(total.max() - total.min()))


def _pack(red, green, blue, alpha):
    import numpy as np

    return np.clip(np.stack([red, green, blue, alpha], -1) * 255 + 0.5, 0, 255).astype(np.uint8)


def _white(alpha):
    import numpy as np

    one = np.ones_like(alpha)
    return _pack(one, one, one, alpha)


def _puff(seed: int):
    """A ball of smoke: red and green are its shape (which way it faces), blue is how thick
    it is, so light falls on it and it can come apart from the edge."""
    import numpy as np

    spots = np.random.default_rng(seed)
    side = SIDE * 2
    x, y = _grid(side)
    height = np.full((side, side), -9.0, np.float32)
    face = np.zeros((side, side, 2), np.float32)
    balls = [(0.0, 0.0, 0.0, 0.56)]
    for ring, many in ((0.42, 8), (0.60, 13), (0.24, 5)):
        turn = spots.random() * 6.28
        for number in range(many):
            angle = turn + number * 6.283 / many + spots.normal(0, 0.16)
            far = ring * spots.uniform(0.88, 1.08)
            size = spots.uniform(0.24, 0.36) * (1.2 - ring * 0.45)
            balls.append((np.cos(angle) * far, np.sin(angle) * far,
                          0.50 * np.sqrt(max(0.0, 1 - (far / 0.85) ** 2)), size))
    for cx, cy, cz, size in balls:
        dx, dy = (x - cx) / size, (y - cy) / size
        inside = 1 - dx * dx - dy * dy
        top = cz + size * np.sqrt(np.maximum(inside, 0))
        nearer = (inside > 0) & (top > height)
        height[nearer] = top[nearer]
        face[..., 0][nearer] = (dx * 0.72 + x * 0.42)[nearer]
        face[..., 1][nearer] = (dy * 0.72 + y * 0.42)[nearer]
    solid = height > -1
    height = np.where(solid, height, 0)

    def soften(picture, reach):
        line = np.arange(-2 * reach, 2 * reach + 1)
        weights = np.exp(-(line / reach) ** 2)
        for axis in (0, 1):
            picture = sum(np.roll(picture, step, axis) * weight
                          for step, weight in zip(line, weights / weights.sum()))
        return picture

    alpha = _step(0.05, 0.95, soften(solid.astype(np.float32), 5))
    face = np.stack([soften(face[..., 0], 2), soften(face[..., 1], 2)], -1)
    thick = np.clip(soften(height, 2) / 0.86, 0, 1) * (0.72 + 0.28 * _noise(side, 6, seed + 9))
    whole = _pack(face[..., 0] * 0.5 + 0.5, -face[..., 1] * 0.5 + 0.5, thick, alpha)
    return whole.reshape(SIDE, 2, SIDE, 2, 4).mean((1, 3)).astype(np.uint8)


def _drawn_flame(frame: int):
    import numpy as np

    x, y = _grid(SIDE)
    up = (1 - y) / 2
    time = frame / FLAME_FRAMES
    grain = np.roll(_noise(SIDE, 5, 31), int(time * SIDE), 0)
    sway = (grain - 0.5) * 0.9 * up
    wide = 0.52 * (1 - up) ** 0.75 * _step(0.0, 0.14, up)
    body = 1 - np.abs(x + sway) / np.maximum(wide, 1e-3)
    shape = np.clip(body, 0, 1) ** 0.8 * _step(0.02, 0.3, 1 - up + (grain - 0.6) * 0.5)
    hot = np.clip(0.25 + body * 0.75 - up * 0.2, 0, 1)
    return _pack(hot, hot, hot, _step(0.0, 0.5, shape))


def _drawn(name: str, number: int):
    """Every picture as code alone can draw it."""
    import numpy as np

    x, y = _grid(SIDE)
    far, angle = np.hypot(x, y), np.arctan2(y, x)
    grain = _noise(SIDE, 6, 40 + number)
    if name == "puff":
        return _puff(number + 3)
    if name == "flame":
        return _drawn_flame(number)
    if name == "flash":
        rays = 0.5 + 0.5 * np.cos(angle * 7 + grain * 5)
        return _white(np.clip(1.15 - far / (0.35 + 0.6 * rays ** 3), 0, 1))
    if name in ("soft", "flake"):
        return _white(_step(1.0, 0.0 if name == "soft" else 0.55, far))
    if name == "sparkle":
        cross = np.exp(-np.abs(x) * 26) * np.exp(-np.abs(y) * 4) + np.exp(-np.abs(y) * 26) * np.exp(-np.abs(x) * 4)
        return _white(np.clip(cross * 1.3 + np.exp(-far * 14), 0, 1) * _step(1.0, 0.7, far))
    if name == "ring":
        return _white(np.exp(-((far - 0.80) / 0.075) ** 2) + 0.18 * _step(0.2, 0.8, far) * (far < 0.8))
    if name == "rune":
        lines = [np.exp(-((far - at) / 0.014) ** 2) for at in (0.93, 0.80, 0.52)]
        star = np.min([np.abs(x * np.cos(t) + y * np.sin(t) - 0.40)
                       for t in np.arange(6) * np.pi / 3 + 0.3], 0)
        ticks = (np.cos(angle * 24) > 0.72) * (far > 0.835) * (far < 0.895)
        return _white(np.clip(sum(lines) + np.exp(-(star / 0.012) ** 2) * (far < 0.80) + ticks, 0, 1))
    if name == "streak":
        return _white(np.exp(-(x / 0.22) ** 2 * 3) * _step(1.0, 0.45, np.abs(y)))
    if name == "leaf":
        long, wide = y * 1.12, x / (0.42 + 0.10 * (number % 2))
        shape = _step(1.0, 0.94, np.abs(wide) + long * long)
        vein = 1 - 0.35 * np.exp(-(x / 0.025) ** 2)
        return _pack(vein, vein, vein, shape)
    if name == "scorch":
        edge = 0.62 + 0.30 * _noise(SIDE, 5, 71)[(np.round((angle / 6.2832 + 0.5) * 255)).astype(int) % SIDE, 40]
        return _white(_step(1.02, 0.35, far / edge) * (0.72 + 0.28 * grain))
    if name == "crack":
        lines = np.zeros_like(x)
        for arm in range(9):
            wave = (_noise(SIDE, 6, 90 + arm)[int(arm * 20)][np.clip((far * 255).astype(int), 0, 255)] - 0.5)
            off = np.abs(np.angle(np.exp(1j * (angle - arm * 0.698 - wave * 1.1)))) * far
            lines = np.maximum(lines, _step(0.05 * (1 - far) + 0.008, 0.0, off) * (far < 0.55 + 0.05 * arm))
        return _white(np.maximum(lines, _step(0.10, 0.02, far)))
    if name == "pool":
        edge = 0.55 + 0.42 * _noise(SIDE, 4, 55)[(np.round((angle / 6.2832 + 0.5) * 255)).astype(int) % SIDE, 10]
        return _white(_step(1.0, 0.93, far / edge))
    if name == "drop":
        return _white(np.exp(-(x / 0.16) ** 2 * 3) * _step(-1.0, 0.7, y) * _step(1.0, 0.86, y))
    if name == "crown":
        up = 1 - (y + 1) / 2
        spikes = 0.42 + 0.30 * np.abs(np.sin((x + 1.07) * 7.5)) + 0.16 * (1 - np.abs(x))
        bowl = np.abs(x) < 0.30 + 0.62 * up
        rim = np.exp(-((np.abs(x) - (0.24 + 0.62 * up)) / 0.09) ** 2)
        return _white(bowl * _step(spikes, spikes - 0.16, up) * (0.30 + 0.70 * rim) * _step(0.0, 0.05, up))
    if name == "shard":
        shape = np.max([x * np.cos(t) + y * np.sin(t) - r for t, r in
                        ((0.2, 0.62), (1.3, 0.70), (2.6, 0.55), (3.7, 0.72), (4.9, 0.60))], 0)
        light = 0.72 + 0.28 * (x * 0.6 - y * 0.8 > 0.05)
        return _pack(light, light, light, _step(0.03, 0.0, shape))
    # "bank": a wide soft cloud of mist
    wide = np.clip(1 - np.hypot(x * 1.0, y * 1.15), 0, 1)
    return _white(_step(0.0, 0.75, wide) * (0.35 + 0.65 * _noise(SIDE, 4, 7)))


# -- pictures from the packs ---------------------------------------------------
class _Library:
    """Pictures inside the packs; None for everything that is not there."""

    def __init__(self, root: Path):
        self.root, self.open_packs = Path(root), {}

    def picture(self, pack: str, member: str):
        from PIL import Image

        try:
            if pack not in self.open_packs:
                self.open_packs[pack] = zipfile.ZipFile(self.root / pack)
            picture = Image.open(io.BytesIO(self.open_packs[pack].read(member)))
            picture.load()
            return picture.convert("RGBA")
        except (OSError, KeyError, ValueError, zipfile.BadZipFile):
            return None

    def close(self) -> None:
        for pack in self.open_packs.values():
            pack.close()


def _mask(picture, *, turn: float = 0.0, room: float = 1.0):
    """A white picture with only its shape: from the alpha channel, or from its brightness
    when it was painted on black."""
    import numpy as np
    from PIL import Image

    data = np.asarray(picture, np.float32) / 255
    shape = data[..., 3] if data[..., 3].min() < 0.05 else data[..., :3].max(-1)
    small = Image.fromarray((shape * 255).astype(np.uint8)).rotate(turn, Image.BICUBIC, fillcolor=0)
    inner = max(8, round(SIDE * room))
    small = small.resize((inner, inner), Image.LANCZOS)
    whole = Image.new("L", (SIDE, SIDE))
    whole.paste(small, ((SIDE - inner) // 2, (SIDE - inner) // 2))
    return _white(np.asarray(whole, np.float32) / 255)


def _edge_free(data):
    """The outermost pixels are clear: nothing gets a hard edge from the frame."""
    data[:2, :, 3] = data[-2:, :, 3] = data[:, :2, 3] = data[:, -2:, 3] = 0
    return data


def _from_packs(library: _Library) -> dict[tuple[str, int], object]:
    import numpy as np
    from PIL import Image

    found: dict[tuple[str, int], object] = {}
    sheet = library.picture(*_FLAMES)
    if sheet is not None:
        cell = sheet.width // 8
        for frame in range(FLAME_FRAMES):
            at = frame * 64 // FLAME_FRAMES
            column, row = at % 8, at // 8
            part = sheet.crop((column * cell, row * cell, (column + 1) * cell, (row + 1) * cell))
            data = np.asarray(part.resize((SIDE, SIDE), Image.LANCZOS), np.float32) / 255
            shape = np.clip(data[..., :3].max(-1) * 1.1 - 0.06, 0, 1)
            hot = np.clip(data[..., 1] / np.maximum(data[..., 0], 0.05), 0, 1)  # red to yellow
            x, y = _grid(SIDE)
            found["flame", frame] = _pack(hot, hot, hot, shape * _step(1.0, 0.82, np.abs(x))
                                          * _step(1.0, 0.88, np.abs(y)))

    def mask(name: str, number: int, source: tuple[str, str], **how) -> None:
        picture = library.picture(*source)
        if picture is not None:
            found[name, number] = _mask(picture, **how)

    fx = lambda name: (_FX[0], f"{_FX[1]}{name}.png")  # noqa: E731
    mask("flash", 0, _FLASH)
    mask("sparkle", 0, fx("Sparkle"))
    mask("ring", 0, fx("Ring_02"))
    mask("rune", 0, fx("RitualCircle_01"), room=0.98)
    mask("crack", 0, fx("GroundBreak"), room=0.98)
    for number, name in enumerate(("Maple_Leaf_01", "Blossom_Leaf_01")):
        picture = library.picture(_SAMURAI[0], f"{_SAMURAI[1]}{name}.png")
        if picture is not None:
            data = np.asarray(picture.resize((SIDE, SIDE), Image.LANCZOS), np.float32) / 255
            grey = data[..., :3].mean(-1)
            solid = data[..., 3] > 0.5
            if solid.sum() > 200:
                grey = np.clip(grey / max(0.05, float(grey[solid].mean())) * 0.85, 0, 1)
                found["leaf", number * 2] = _pack(grey, grey, grey, data[..., 3])
    return found


@functools.lru_cache(maxsize=2)
def effects_picture(library: str) -> bytes:
    """The strip with all LAYERS, top to bottom, as a PNG file."""
    import numpy as np
    from PIL import Image, PngImagePlugin

    packs = _Library(Path(library or "no library"))
    try:
        found = _from_packs(packs)
    finally:
        packs.close()
    seen: dict[str, int] = {}
    parts = []
    for name in LAYERS:
        number = seen.get(name, 0)
        seen[name] = number + 1
        picture = found.get((name, number))
        parts.append(_edge_free(np.array(_drawn(name, number) if picture is None else picture)))
    out = io.BytesIO()
    about = PngImagePlugin.PngInfo()
    about.add_text("dex-fx", f"{VERSION}:{len(found)}")
    Image.fromarray(np.concatenate(parts, 0), "RGBA").save(out, "PNG", pnginfo=about, compress_level=6)
    return out.getvalue()


@functools.lru_cache(maxsize=8)
def road_picture(library: str, kind: str) -> bytes:
    """One piece of road, its whole width across; it repeats along the road (twice as long
    as wide). Lines and edges are painted, the grain comes from a CC0 photo when there is one."""
    import numpy as np
    from PIL import Image

    side = 512
    x, y = _grid(side)
    base = {"asphalt": (0.265, 0.27, 0.285), "dirt": (0.43, 0.375, 0.30),
            "stone": (0.50, 0.485, 0.455), "snow": (0.80, 0.83, 0.88)}[kind]
    rough = _noise(side, 8, 3, 5)
    fine = np.random.default_rng(5).random((side, side), dtype=np.float32)
    grain = 0.90 + 0.13 * (rough - 0.5) + 0.07 * (fine - 0.5)
    tile = _road_tile(Path(library or "no library"), kind, side)
    if tile is not None:
        grain = grain * (0.55 + 0.45 * np.clip(tile / max(0.05, float(tile.mean())), 0.8, 1.25))
    if kind == "stone":
        rows = 16
        line = (y + 1) / 2 * rows
        across = (x + 1) / 2 * 8 + 0.5 * (np.floor(line) % 2)
        gap = np.minimum(np.minimum(line % 1, 1 - line % 1) * 2, np.minimum(across % 1, 1 - across % 1) * 2)
        stone = np.random.default_rng(8).random((rows, 9))[np.floor(line).astype(int) % rows,
                                                           np.floor(across).astype(int) % 9]
        grain = grain * (0.82 + 0.26 * stone) * (0.58 + 0.42 * _step(0.02, 0.16, gap))
    color = np.stack([grain * part for part in base], -1)
    if kind in ("dirt", "snow"):  # two ruts
        rut = np.exp(-((np.abs(x) - 0.42) / 0.15) ** 2) * (0.75 + 0.5 * rough)
        color *= (1 - (0.20 if kind == "dirt" else 0.14) * rut)[..., None]
    if kind == "asphalt":
        worn = 0.72 + 0.45 * (_noise(side, 12, 21) - 0.5)
        lines = _step(0.018, 0.010, np.abs(np.abs(x) - 0.90))
        lines = np.maximum(lines, _step(0.020, 0.012, np.abs(x)) * _step(0.52, 0.49, np.abs(y)))
        color = color + (np.array((0.80, 0.80, 0.76)) - color) * (np.clip(lines * worn, 0, 1) * 0.85)[..., None]
        color *= (1 - 0.10 * np.exp(-((np.abs(x) - 0.45) / 0.14) ** 2))[..., None]
    out = io.BytesIO()
    Image.fromarray(np.clip(color * 255, 0, 255).astype(np.uint8)).save(out, "JPEG", quality=88)
    return out.getvalue()


def _road_tile(library: Path, kind: str, side: int):
    """The light and dark of a photographed surface (ambientCG, CC0), or None."""
    import numpy as np
    from PIL import Image

    if kind not in _ROAD_TILES:
        return None
    folder = library / "FreeAssets" / "ambientCG"
    try:
        packs = sorted(folder.glob(f"{_ROAD_TILES[kind]}*/*.zip"))
        for pack in packs:
            with zipfile.ZipFile(pack) as archive:
                name = next((name for name in archive.namelist()
                             if re.search(r"_Color\.(jpg|png)$", name)), None)
                if name:
                    with Image.open(io.BytesIO(archive.read(name))) as picture:
                        small = picture.convert("L").resize((side // 2, side // 2), Image.LANCZOS)
                    return np.tile(np.asarray(small, np.float32) / 255, (2, 2))
    except (OSError, ValueError, zipfile.BadZipFile):
        pass
    return None


def write_effects(assets_root: Path, library: str | Path | None = None) -> None:
    """Puts the pictures for effects and roads into a game, unless it has these already."""
    library = Path(library or config.USB_ROOT)
    target = assets_root / EFFECTS
    if not _is_current(target):
        # Without a library all is drawn, wherever that library would have been.
        library = str(library) if any((library / name).is_dir() for name in ("Synty", "FreeAssets")) else ""
        target.write_bytes(effects_picture(library))
        for kind, name in ROADS.items():
            (assets_root / name).write_bytes(road_picture(library, kind))


def _is_current(target: Path) -> bool:
    try:
        with target.open("rb") as file:
            head = file.read(4096)
    except OSError:
        return False
    return f"dex-fx\0{VERSION}:".encode() in head


# -- src/places.rs ---------------------------------------------------------------
def _text(value) -> str:
    """A Rust string literal."""
    return json.dumps(str(value or ""), ensure_ascii=False)


def _texts(values) -> str:
    return "&[" + ", ".join(_text(value) for value in values) + "]"


def _plain(text) -> str:
    return re.sub(r"[\W_]+", "", str(text).lower())


def _maps_of(asset: dict) -> set[str]:
    """The maps an entry of the cast was found for; none = it fits everywhere."""
    names = asset.get("x-maps") or [asset.get("x-map")]
    return {_plain(name) for name in names if name}


@functools.lru_cache(maxsize=32)
def _tone_of(path: str, _changed: int) -> tuple[float, float, float]:
    from PIL import Image

    with Image.open(path) as picture:
        color = picture.convert("RGB").resize((8, 8), Image.BOX).resize((1, 1), Image.BOX).getpixel((0, 0))
    return tuple(round(part / 255, 3) for part in color)


def _tone(path: Path) -> tuple[float, float, float]:
    """The colour of a ground picture as a whole: what the dust on it looks like."""
    try:
        return _tone_of(str(path), path.stat().st_mtime_ns)
    except (OSError, ValueError, ImportError):
        return (0.42, 0.40, 0.34)


TREE_HEIGHT = 2.5     # metres; from a kilometre away anything lower does not read as a wood
_WOOD = re.compile(r"tree|pine|palm|rock|bush|cactus|bamboo|mushroom")


def _surrounds(template: dict) -> dict[str, str]:
    """Which maps lie inside, under the earth or under water; none when the tables cannot tell."""
    import cast_world

    try:
        return cast_world.surrounds(template) if template else {}
    except Exception:                    # noqa: BLE001 - an odd old template still gets its open maps
        return {}


def places_source(blueprint: dict, manifest: dict, assets_root: Path) -> str:
    """src/places.rs: every map of the game with its ground, horizon, trees, light and weather.

    `manifest` is what the import made of the cast; the `x-` keys come from the blueprint.
    """
    template = cast_lacks.template_of(blueprint)
    # The light and the weather are read in English, the names stay as the person wrote them.
    maps = (cast_languages.in_english(template).get("world") or {}).get("maps") or []
    if not maps:
        levels = ((blueprint.get("game") or {}).get("world") or {}).get("levels") or []
        maps = [{"name": level.get("name")} for level in levels if isinstance(level, dict)]
    entries = {asset.get("id"): asset for asset in (blueprint.get("assets") or {}).get("selected") or []}

    def made(part: str) -> list[tuple[dict, dict]]:
        return [(item, entries.get(item.get("asset_id")) or {}) for item in manifest.get(part) or []]

    grounds = [(item, asset) for item, asset in made("textures")
               if str(item.get("role") or "").startswith("ground")]
    models = made("models")
    behind = [(item, asset) for item, asset in models if asset.get("x-use") == "backdrop"
              or str(item.get("role") or "").startswith("backdrop")]
    # Whoever has a job in the game never stands on the hills as scenery, however much it is a stone.
    cast = {str(item.get("role")) for item in (template.get("cast") or {}).get("items") or [] if isinstance(item, dict)}
    green = [(item, asset) for item, asset in models if item.get("kind") == "nature"
             and not asset.get("x-use") and 1.0 <= float(item.get("height") or 0) <= 40.0]
    trees = [(item, asset) for item, asset in green if not {str(item.get("role")), str(asset.get("x-looks-of") or "")} & cast]
    trees = trees or [(item, asset) for item, asset in green if _WOOD.search(str(item.get("role") or ""))]
    alive = [(item, asset) for item, asset in models if asset.get("x-use") == "life"]
    closed = _surrounds(template)

    def roles(items: list[tuple[dict, dict]], name: str = "") -> list[str]:
        """What was found for this map, otherwise what fits everywhere."""
        own = [item["role"] for item, asset in items if name and _plain(name) in _maps_of(asset)]
        return own or [item["role"] for item, asset in items if not _maps_of(asset)]

    def on_hills(name: str = "") -> list[str]:
        """Trees before bushes: a map with a bush of its own still gets the trees that fit everywhere."""
        tall = [(item, asset) for item, asset in trees if float(item.get("height") or 0) >= TREE_HEIGHT]
        return roles(tall, name) or roles(trees, name)

    lines = []
    for number, entry in enumerate(maps):
        entry = entry if isinstance(entry, dict) else {"name": entry}
        name = str(entry.get("name") or f"map {number + 1}")
        own = next((item["role"] for item, asset in grounds if _plain(name) in _maps_of(asset)), "ground")
        # Older plans have no line for the weather, but often speak of it.
        weather = entry.get("weather") or entry.get("about") or ""
        weather = weather if isinstance(weather, str) else ", ".join(map(str, weather))
        around = closed.get(name, "")
        here = [item["role"] for item, asset in alive if not _maps_of(asset) or _plain(name) in _maps_of(asset)]
        lines.append(f"    DexMap {{ name: {_text(name)}, ground: {_text(own)}, around: {_text(around)},\n"
                     f"        backdrop: {_texts([] if around else roles(behind, name))}, "
                     f"trees: {_texts([] if around else on_hills(name))},\n"
                     f"        life: {_texts(here)},\n"
                     f"        weather: {_text(' '.join(weather.split()))} }},\n")
    pictures = [
        f"    DexGroundPicture {{ name: {_text(item['role'])}, kind: {_text(_plain(asset.get('x-ground')))}, "
        f"texture: {_text(item['asset_path'])}, tone: {list(_tone(assets_root / item['asset_path']))} }},\n"
        for item, asset in grounds if item.get("asset_path")]
    # Only who walks: nobody runs from a police car that is far down the road.
    walks = {str(name) for item, _ in models if item.get("kind") == "character"
             for name in (item.get("role"), item.get("look_of")) if name}
    english = (cast_languages.in_english(template).get("cast") or {}).get("items") or []
    hunters = [role for role in cast_people.hunters(english) if role in walks]
    listed = lambda rows: "\n" + "".join(rows) if rows else ""  # noqa: E731
    missing = [f"    {_text(line)},\n" for line in cast_lacks.of(blueprint)]
    lights = game_levels.light_of(template)
    levels = [f"    DexLevel {{ name: {_text(row['name'])}, map: {_text(row['map'])}, strength: {row['strength']}, data: \"\",\n"
              f"        about: {_text(row['about'])}, goal: {_text(row['goal'])},\n"
              f"        light: {_text(hud_plan.level_words(row)['light'])}, weather: {_text(light)}, news: {_text(row['new'])} }},\n"
              for row, light in zip(game_levels.of(template), lights)]
    return _PLACES % (listed(lines), listed(pictures), _texts(roles(behind)), _texts(on_hills()),
                      _texts(hunters), listed(missing), listed(levels), str(game_levels.free(template)).lower(), _text(game_levels.does(template)),
                      listed(_first_steps(template, assets_root)), _ending(template, walks))


def _ending(template: dict, walks: set[str]) -> str:
    end = endings.of(template, walks)
    return (f"DexEnding {{ sign: {_text(end['sign'])}, won: {end['won']:.1f}, lost: {end['lost']:.1f}, friends: {_texts(end['friends'])},\n"
            f"    comes: {_text(end['comes'])}, several: {str(end['several']).lower()}, lines: {_texts(end['lines'])} }}")


def _first_steps(template: dict, assets_root: Path) -> list[str]:
    """Which slot of the play screen a step is about says the drawn screen, so this file is written again after it."""
    return [f"    DexStep {{ name: {_text(step['name'])}, text: {_text(step['text'])}, keys: {_texts(step['keys'])}, seen: {_text(step['seen'])}, "
            f"slot: {_text(step['slot'])} }},\n" for step in first_steps.of(template, first_steps.screen(assets_root))]


def steps_anew(bevy_dir: Path, template: dict) -> None:
    """The drawn screen has come or changed: which of its slots a first step is about is looked up again."""
    target = Path(bevy_dir) / "src" / "places.rs"
    try:
        old = target.read_text(encoding="utf-8")
    except OSError:
        return
    steps = _first_steps(template, Path(bevy_dir) / "assets")
    rows = "\n" + "".join(steps) if steps else ""
    new = re.sub(r"(?m)^(pub const STEPS: &\[DexStep\] = &\[).*?(\];)$", lambda found: found[1] + rows + found[2], old, count=1, flags=re.S)
    if new != old:
        target.write_text(new, encoding="utf-8")


_PLACES = """//! The maps of this game and what they stand on. Generated by Cinti DEX whenever assets are
//! imported; do not edit. `crate::spawn_map(commands, name, size)` puts one into the world.

pub const MAPS: &[DexMap] = &[%s];

pub const GROUNDS: &[DexGroundPicture] = &[%s];

/// Roles of the models at the horizon and on the hills of every map without its own.
pub const BACKDROPS: &[&str] = %s;
pub const TREES: &[&str] = %s;
/// Roles of the cast that passers-by and animals of the background run from.
pub const DANGERS: &[&str] = %s;

/// What the template asks for and this game does not have, or not as asked. The coder reads it.
#[allow(dead_code)]
pub const LACKS: &[&str] = &[%s];

/// What one goes through in this game, one after the other; empty when it has no levels. The host keeps which ones are
/// open and what was reached in them (levels.rs), game code asks `flow.level()`.
#[allow(dead_code)]
pub const LEVELS: &[DexLevel] = &[%s];
/// All of them are open from the start.
#[allow(dead_code)]
pub const LEVELS_FREE: bool = %s;
/// What one does with a level before the next one opens: "win", "solve" or "finish".
#[allow(dead_code)]
pub const LEVELS_DO: &str = %s;

/// What a new player tries first, one after the other. The host shows them (first_steps.rs) and counts what it can see; the
/// ones with `seen: "game"` the game says: `did("send")`.
#[allow(dead_code)]
pub const STEPS: &[DexStep] = &[%s];

/// How a round and the whole game end. The host shows it (moment.rs, ending.rs).
#[allow(dead_code)]
pub const ENDING: DexEnding = %s;

#[allow(dead_code)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct DexEnding {
    /// What flies when somebody has won: "confetti", "sparks", or "quiet" for nothing at all.
    pub sign: &'static str,
    /// Seconds between the last stroke and the page of the result.
    pub won: f32,
    pub lost: f32,
    /// Roles of the cast that are glad with the player.
    pub friends: &'static [&'static str],
    /// The ending of the whole game: "won" after the last level or the one round that is won, "said" when the game says it with
    /// `flow.the_end("...")`, "never" when it goes on for ever.
    pub comes: &'static str,
    /// There are several, and what the game says when it is won tells which one it was.
    pub several: bool,
    /// What became of everyone.
    pub lines: &'static [&'static str],
}

/// One of the first steps of a new player.
#[allow(dead_code)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct DexStep {
    pub name: &'static str,
    pub text: &'static str,
    /// The signs of its keys: "WASD", "Left", "Space".
    pub keys: &'static [&'static str],
    /// Who sees that it is done: "move", "look", "zoom", "strike", "key", "button", or "game" says it.
    pub seen: &'static str,
    /// The slot of the play screen it is about.
    pub slot: &'static str,
}

/// One level: a place, a goal, a light, something new, and how strong the other side is. Several can be on one map.
#[allow(dead_code)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct DexLevel {
    pub name: &'static str,
    /// The name of its map in MAPS.
    pub map: &'static str,
    /// How strong the other side is, or how hard it is: 1 to 5; 0 in a story, where nobody is against you.
    pub strength: u8,
    /// The line the game itself has for it: `play_rounds(..).levels(&[("name", "line"), ..])`.
    pub data: &'static str,
    /// What happens in it.
    pub about: &'static str,
    /// What has to be done; "" = what one always does in this game.
    pub goal: &'static str,
    /// Its light and weather as the page says them; "" = those of its map.
    pub light: &'static str,
    /// The same in the words the sky understands (land.rs).
    pub weather: &'static str,
    /// What is new in it.
    pub news: &'static str,
}

/// One map of the game.
pub struct DexMap {
    pub name: &'static str,
    /// Name of its ground in GROUNDS.
    pub ground: &'static str,
    /// "" lies under the open sky; "indoors" is dark with walls around it; "under water" is blue.
    pub around: &'static str,
    /// Roles of the models that stand at its horizon.
    pub backdrop: &'static [&'static str],
    /// Roles of the models that stand on the hills around it.
    pub trees: &'static [&'static str],
    /// Roles of the people and animals of the background that belong here.
    pub life: &'static [&'static str],
    /// Its light and weather in words, for example "Pale winter sun, light snow".
    pub weather: &'static str,
}

/// One picture of a ground.
pub struct DexGroundPicture {
    /// "ground" is the main one, others are called "ground-snow", "ground-sand"...
    pub name: &'static str,
    /// What it is: snow, sand, grass, concrete... or empty.
    pub kind: &'static str,
    pub texture: &'static str,
    /// Its colour as a whole (sRGB).
    pub tone: [f32; 3],
}
"""


def prepare(bevy_dir: Path, blueprint: dict) -> None:
    """The pictures for effects and roads, and src/places.rs. Called whenever the host files
    are written and whenever assets were imported."""
    assets_root = bevy_dir / "assets"
    assets_root.mkdir(parents=True, exist_ok=True)
    write_effects(assets_root)
    try:
        manifest = json.loads((bevy_dir / "ImportSources" / "import-manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        manifest = {}
    source = places_source(blueprint, manifest if isinstance(manifest, dict) else {}, assets_root)
    source += bevy_look.widest_line(blueprint, assets_root)
    target = bevy_dir / "src" / "places.rs"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists() or target.read_text(encoding="utf-8") != source:
        target.write_text(source, encoding="utf-8")
    bevy_look.prepare(bevy_dir, blueprint, source)
