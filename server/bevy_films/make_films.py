"""The film of DEX's own for a realistic game: a fire that goes round, and the flash of a gun.

    blender -b --factory-startup -P simulate.py -- fire 88 256 43 16 FOLDER
    blender -b --factory-startup -P simulate.py -- jet 80 256 16 24 FOLDER
    python make_films.py FOLDER

simulate.py saves every picture lit from six sides. Here that becomes which way the smoke faces,
how dark its folds are, how solid and how hot it is: the pages bevy_fx_sheets.py describes.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import bevy_fx_sheets as sheets  # noqa: E402

RIGHT, LEFT, TOP, ALPHA, BOTTOM, FRONT, BACK, HEAT = range(8)


def frames(film, heat_at: float, root: float = 0.6) -> list:
    """Pictures of simulate.py as faces right, faces up, folds, solid, heat."""
    film = np.maximum(film.astype(np.float32), 0)
    usual = max(float(np.percentile(film[..., [RIGHT, LEFT, TOP]].max(-1)[film[..., ALPHA] > 0.9], 90)), 1e-3) if (
        film[..., ALPHA] > 0.9).any() else 0.5
    made = []
    for one in film:
        solid = np.clip(one[..., ALPHA], 0, 1)
        whole = np.maximum(solid, 0.02)
        right = (one[..., RIGHT] - one[..., LEFT]) / whole / usual
        up = (one[..., TOP] - one[..., BOTTOM]) / whole / usual
        long = np.sqrt(right ** 2 + up ** 2 + 0.30)
        folds = np.clip((one[..., FRONT] * 0.5 + np.maximum(one[..., [RIGHT, LEFT, TOP]].max(-1), one[..., FRONT]) * 0.5) / whole / usual, 0, 1.25)
        heat = np.clip(one[..., HEAT] / heat_at, 0, 1) ** root
        # Fire can be seen where no smoke is.
        solid = np.maximum(solid, np.clip(heat * 1.6, 0, 1))
        made.append(np.dstack([right / long * 0.5 + 0.5, up / long * 0.5 + 0.5, folds / 1.25, solid, heat]))
    return made


def round_and_round(film: list, over: int, count: int) -> list:
    """`count` pictures. The last ones go over into the first ones, so the end does not show."""
    length = len(film) - over
    ring = [film[n] if n >= over else film[n] * ((n + 0.5) / over) + film[length + n] * (1 - (n + 0.5) / over)
            for n in range(length)]
    made = []
    for number in range(count):
        at = number * length / count
        part = at - int(at)
        made.append(ring[int(at)] * (1 - part) + ring[(int(at) + 1) % length] * part)
    return made


def main(folder: Path) -> None:
    def read(name: str):
        return np.load(sorted(folder.glob(f"{name}-*-256.npy"))[-1])

    fire, jet = read("fire"), read("jet")
    burns = frames(fire, float(np.percentile(fire[..., HEAT][fire[..., HEAT] > 0.05], 97)) * 1.35, 0.72)
    burns = round_and_round(burns, 7, 48)
    shot = frames(jet, float(np.percentile(jet[..., HEAT][jet[..., HEAT] > 0.05], 90)))[:16]
    cuts = {}
    for name, film in (("flames", burns + shot),):
        a, b, cut = sheets.pages(film)
        (HERE / f"fx_{name}_a.jpg").write_bytes(sheets._jpeg([a], 88))
        (HERE / f"fx_{name}_b.jpg").write_bytes(sheets._jpeg([b], 88))
        cuts[name] = [[round(float(value), 4) for value in one] for one in cut]
    (HERE / "fx_cuts.json").write_text(json.dumps(cuts), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
