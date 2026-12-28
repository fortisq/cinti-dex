"""Explosions, fire and smoke of a realistic game: films of 64 pictures, made ready for the host.

The host lights smoke with the sun of the map and colours fire by its heat, so what it wants of
every picture is not its colour but: which way the smoke faces, how dark its folds are, how solid
it is and how hot. That goes into two pages of 2048 x 2048 per film (JPG, so three channels each):

    a: faces right, faces up, folds      b: solid, heat, 0

Every picture is cut to what is in it and fills its cell of 256 x 256; the list of the cuts goes
into src/surfaces.rs. So the small fire of the first moment is as sharp as the big smoke later.

The explosions and the balls of smoke come from the owned films in GameReady/fab-explosions; the
fire that goes round and the flash of a gun were simulated for DEX with Blender and lie ready in
bevy_films/ (make_films.py there). On a computer without the owned films a game keeps the drawn
effects of fx.rs.
"""
from __future__ import annotations

import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CELL = 256
PAGE = 2048
FRAMES = 64
OWN = Path(__file__).resolve().parent / "bevy_films"
SET = "fab-explosions"
# The films the host asks for, in the order of its numbers (fx/real.rs).
FILMS = ("explosion-ground-big.png", "explosion-ground-mushroom.png", "explosion-ground-column.png",
         "explosion-air.png", "explosion-fuel-mushroom.png", "explosion-ground-sand.png")
SANDY = "explosion-ground-sand.png"  # only for games with sand
SMOKE = "smoke-column.png"
PUFFS = "puffs"  # two balls of smoke, 32 pictures each, cut out of the films
FLAMES = "flames"  # a fire that goes round, 48 pictures, then the flash of a gun, 16


def _soft(values, reach: int):
    """The mean over 2 * reach + 1 pixels, twice. Wide ones are made small first."""
    import numpy as np

    values = values.astype(np.float32)
    height, width = values.shape
    if reach >= 8 and height % 4 == 0 and width % 4 == 0:
        small = _soft(values.reshape(height // 4, 4, width // 4, 4).mean((1, 3)), max(1, round(reach / 4)))
        wide = np.repeat(np.repeat(small, 4, 0), 4, 1)
        return _soft(wide, 2)
    size = 2 * reach + 1
    for _ in range(2):
        for axis in (0, 1):
            room = [(reach + 1, reach), (0, 0)] if axis == 0 else [(0, 0), (reach + 1, reach)]
            total = np.cumsum(np.pad(values, room, mode="edge"), axis, dtype=np.float32)
            values = ((total[size:] - total[:-size]) if axis == 0 else (total[:, size:] - total[:, :-size])) / size
    return values.astype(np.float32)


def shape_of(picture, usual: float):
    """One coloured picture (float RGBA, 0 to 1) as faces right, faces up, folds, solid, heat.
    `usual` is how bright its well lit smoke is."""
    import numpy as np

    linear = picture[..., :3] ** 2.2
    solid = picture[..., 3]
    red, light = linear[..., 0], linear @ np.array([0.25, 0.65, 0.10], np.float32)
    soft = lambda values, low, high: np.clip((values - low) / (high - low), 0, 1)  # noqa: E731
    burns = np.maximum(soft(red - 3.1 * linear[..., 2], 0.02, 0.10), soft(red, 0.62, 0.85)) * (solid > 0.02)
    # White hot inside, orange towards its edge and in its folds.
    core = np.clip(_soft(burns * solid, 11) * 1.25, 0, 1) ** 1.6
    folded = np.clip(1 + (light - _soft(light, 6)) * 1.6, 0.6, 1.25)
    heat = burns * np.clip((0.16 + 0.86 * light ** 0.7) * (0.34 + 0.66 * core) * folded, 0, 1)
    # The edge of a cut out picture is dark; it takes the colour from inside.
    inside = np.clip((_soft(solid, 1) - 0.90) * 10, 0, 1) * solid + 1e-5
    grey = np.sqrt(np.maximum(light, 0)) / usual
    near = _soft(grey * inside, 5) / np.maximum(_soft(inside, 5), 1e-5)
    trust = np.clip(inside * 1.2, 0, 1)
    grey = grey * trust + near * (1 - trust)
    hot = _soft(heat * inside, 3) / np.maximum(_soft(inside, 3), 1e-5)
    heat = heat * trust + np.maximum(heat, hot * 0.9) * (1 - trust)
    cold = 1 - np.clip(burns * 1.4, 0, 1)
    mean = _soft(grey * inside * cold, 14) / np.maximum(_soft(inside * cold, 14), 1e-4)
    folds = np.clip(grey, 0.0, 1.5) * cold + np.clip(mean, 0.35, 1.0) * (1 - cold)
    # Round from its outline, uneven from its light, which fell from above.
    high = sum(_soft(solid, reach) * reach for reach in (4, 11, 26)) * 0.9
    lean = lambda values, axis, way: (np.roll(values, 1, axis) - np.roll(values, -1, axis)) * 0.5 * way  # noqa: E731
    bumps = _soft(np.clip(grey, 0, 1.6), 1) * cold
    right = lean(high, 1, 1.0) + lean(bumps, 1, -7.0)
    up = lean(high, 0, -1.0) + (bumps - _soft(bumps, 12)) * 1.6 * cold
    long = np.sqrt(right * right + up * up + 0.55)
    edge = np.clip((_soft(solid, 1) - 0.12) / 0.88, 0, 1)
    solid = np.where(solid > 0.97, np.minimum(solid, edge ** 0.8 + 0.0), solid * edge)
    return np.dstack([right / long * 0.5 + 0.5, up / long * 0.5 + 0.5, np.clip(folds / 1.25, 0, 1), solid, heat])


def film_of(sheet: bytes) -> list:
    """The 64 pictures of a sheet of 8 by 8."""
    import numpy as np
    from PIL import Image

    with Image.open(io.BytesIO(sheet)) as picture:
        whole = picture.convert("RGBA")
    side = whole.width // 8
    if side != 384:
        side = 384
        whole = whole.resize((side * 8, side * 8), Image.BOX if whole.width > side * 8 else Image.BILINEAR)
    frames = [np.asarray(whole.crop((n % 8 * side, n // 8 * side, n % 8 * side + side, n // 8 * side + side)),
                         np.float32) / 255 for n in range(FRAMES)]
    grey = np.concatenate([frame[..., :3][frame[..., 3] > 0.9][::37] for frame in frames[24:56:4]])
    usual = float(np.percentile(np.sqrt(np.maximum((grey ** 2.2) @ np.array([0.25, 0.65, 0.10]), 0)), 85)) if len(grey) else 0.3
    with ThreadPoolExecutor(4) as workers:
        made = list(workers.map(lambda frame: shape_of(frame, max(usual, 0.05)), frames))
    # The last pictures only get thinner. The host lets its smoke go by itself.
    whole_until = max((n for n in range(FRAMES) if made[n][..., 3].max() > 0.9), default=FRAMES - 1)
    for n in range(whole_until + 1, FRAMES):
        made[n] = made[whole_until]
    return made


def pages(frames: list) -> tuple:
    """64 pictures as the two pages and their cuts: left, top, width, height, 0 to 1."""
    import numpy as np
    from PIL import Image

    a, b = (np.zeros((PAGE, PAGE, 3), np.uint8) for _ in range(2))
    a[..., :2] = 128
    cuts = []
    for number, frame in enumerate(frames[:FRAMES]):
        side = frame.shape[0]
        rows, columns = (np.flatnonzero(frame[..., 3].max(axis) > 0.012) for axis in (1, 0))
        if len(rows) == 0:
            cuts.append((0.0, 0.0, 1.0, 1.0))
            continue
        room = max(2, side // 64)
        top, bottom = max(0, rows[0] - room), min(side, rows[-1] + 1 + room)
        left, right = max(0, columns[0] - room), min(side, columns[-1] + 1 + room)
        cuts.append((left / side, top / side, (right - left) / side, (bottom - top) / side))
        # Two pixels at the edge stay empty, so that no cell shows something of the next one.
        inner = CELL - 4
        solid = frame[top:bottom, left:right, 3:4]
        weighted = np.concatenate([frame[top:bottom, left:right, :3] * (solid + 0.002), solid,
                                   frame[top:bottom, left:right, 4:5] * (solid + 0.002), solid + 0.002], -1)
        small = np.dstack([np.asarray(Image.fromarray(weighted[..., c].astype(np.float32)).resize((inner, inner), Image.BOX if (right - left) > inner * 2 else Image.BILINEAR))
                           for c in range(6)])
        small[..., :3] /= small[..., 5:6]
        small[..., 4] /= small[..., 5]
        x, y = number % 8 * CELL + 2, number // 8 * CELL + 2
        out = np.clip(small * 255 + 0.5, 0, 255).astype(np.uint8)
        a[y:y + inner, x:x + inner] = out[..., :3]
        b[y:y + inner, x:x + inner, 0], b[y:y + inner, x:x + inner, 1] = out[..., 3], out[..., 4]
    return a, b, cuts


def _jpeg(layers: list, quality: int = 90) -> bytes:
    import numpy as np
    from PIL import Image

    out = io.BytesIO()
    Image.fromarray(np.concatenate(layers, 0)).save(out, "JPEG", quality=quality, subsampling=0)
    return out.getvalue()


def owned(root: Path) -> dict[str, Path]:
    """The owned sheets on this computer: name of the file -> place."""
    try:
        index = json.loads((root / SET / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    names = {str(sheet.get("file")) for sheet in index.get("sheets") or [] if isinstance(sheet, dict)
             and sheet.get("columns") == 8 and sheet.get("rows") == 8}
    return {name: root / SET / name for name in names if (root / SET / name).is_file()}


def credits(root: Path) -> str:
    """Where the films of a game come from, for its CREDITS file."""
    lines = ["Effects of this game", "", "Fire, smoke and flashes: simulated for Cinti DEX."]
    try:
        index = json.loads((root / SET / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        index = {}
    if owned(root):
        licence = index.get("licence") or {}
        lines.append(f"{index.get('title') or SET}: {licence.get('name') or licence.get('id') or 'licensed'}. "
                     "Part of this game only; not to be passed on by itself.")
        lines += [str(line) for line in index.get("credits") or []]
    lines += ["Ground and sky: ambientCG and Poly Haven, CC0."]
    return "\n".join(lines) + "\n"


def _simulated(name: str):
    """One film of DEX's own, as it lies in bevy_films/."""
    import numpy as np
    from PIL import Image

    parts = []
    for part in ("a", "b"):
        with Image.open(OWN / f"fx_{name}_{part}.jpg") as picture:
            parts.append(np.asarray(picture.convert("RGB")))
    return (*parts, json.loads((OWN / "fx_cuts.json").read_text(encoding="utf-8"))[name])


def ready(root: Path) -> bool:
    """True when this computer has every film of a realistic game."""
    here = owned(root)
    return all(name in here for name in (*FILMS, SMOKE) if name != SANDY) and all(
        (OWN / f"fx_{FLAMES}_{part}.jpg").is_file() for part in ("a", "b"))


def ball(frames: list, middle: tuple[float, float], reach: float) -> list:
    """A round piece of smoke out of a film. `middle` and `reach` are parts of the picture."""
    import numpy as np

    side = frames[0].shape[0]
    x, y, half = round(middle[0] * side), round(middle[1] * side), round(reach * side)
    down, right = np.mgrid[-half:half, -half:half].astype(np.float32) / half
    away = np.hypot(down, right)
    made = []
    for frame in frames:
        room = np.pad(frame, ((half, half), (half, half), (0, 0)))
        cut = room[y:y + 2 * half, x:x + 2 * half].copy()
        # Its folds decide where it ends, so the edge is no circle.
        edge = 0.80 + (_soft(cut[..., 2], 4) - 0.5) * 0.45
        cut[..., 3] *= np.clip((edge - away) / 0.16 + 0.5, 0, 1) * np.clip((0.99 - away) / 0.06, 0, 1)
        cut[..., 4] = 0
        made.append(cut)
    return made


def page_of(root: Path, sheet: str) -> tuple:
    """One owned sheet, or the two balls of smoke, as its two pages (JPG) and its cuts."""
    if sheet == PUFFS:
        air, column = (film_of((root / SET / name).read_bytes()) for name in ("explosion-air.png", SMOKE))
        frames = ball(air[30:62], (0.50, 0.50), 0.45) + ball(column[14:46], (0.52, 0.42), 0.40)
    else:
        frames = film_of((root / SET / sheet).read_bytes())
    a, b, cuts = pages(frames)
    return _jpeg([a], 93), _jpeg([b], 93), [[round(float(value), 4) for value in one] for one in cuts]


def strips(found: dict[str, tuple], sand: bool) -> tuple[bytes, bytes, dict]:
    """All films of a game as two strips of pages, and what src/surfaces.rs says about them:
    {"layers": page of each film, "cuts": 64 for each page}. `found`: sheet -> page_of(...)."""
    import numpy as np
    from PIL import Image

    def opened(data: bytes):
        with Image.open(io.BytesIO(data)) as picture:
            return np.asarray(picture.convert("RGB"))

    pages_a, pages_b, cuts, layers = [], [], [], []
    for name in FILMS:
        if name == SANDY and (not sand or name not in found):
            layers.append(0)
            continue
        a, b, cut = found[name]
        layers.append(len(pages_a))
        pages_a.append(opened(a))
        pages_b.append(opened(b))
        cuts += cut
    a, b, cut = found[PUFFS]
    for page_a, page_b, more in ((opened(a), opened(b), cut), _simulated(FLAMES)):
        layers.append(len(pages_a))
        pages_a.append(page_a)
        pages_b.append(page_b)
        cuts += more
    return _jpeg(pages_a), _jpeg(pages_b), {"layers": layers, "cuts": cuts}
