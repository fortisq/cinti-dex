"""make_surfaces.py <folder with the zips of ambientCG> <folder for the pictures>: the woods, the cloth, the floor and the
wall of the realistic table, and the weave of the cards. All of ambientCG is CC0; the weave is drawn here."""
import io
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

# name for the package: (set of ambientCG, points wide, how much of the bumps, tone: gain for red, green, blue and a power)
LIST = {
    "light": ("Wood094", 1024, 0.7, (1.10, 1.03, 0.90), 0.92), "dark": ("Wood067", 1024, 0.7, (1.35, 1.24, 1.15), 0.95),
    "frame": ("Wood066", 1024, 0.7, (1.0, 0.95, 0.92), 1.05), "floor": ("WoodFloor051", 1024, 1.0, (0.96, 0.92, 0.90), 1.1), "wall": ("Wallpaper001A", 1024, 1.0, (1.0, 1.0, 1.0), 1.0),
}


def bumps(high, strong):
    """The slopes of a height as a picture. It repeats."""
    dx, dy = np.roll(high, -1, 1) - np.roll(high, 1, 1), np.roll(high, -1, 0) - np.roll(high, 1, 0)
    normal = np.dstack([-dx * strong, dy * strong, np.ones_like(dx)])
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    return Image.fromarray(((normal * 0.5 + 0.5) * 255).round().astype(np.uint8))


def felt(out, size=512):
    """Pressed wool: short threads that lie in every direction, in soft clouds. Grey, the colour comes from the game."""
    chance = np.random.default_rng(11)
    high = np.zeros((size, size))
    for _ in range(26000):
        x, y, turn, long = chance.random() * size, chance.random() * size, chance.random() * np.pi, 5 + chance.random() * 13
        along = np.arange(0, long, 0.7)
        bend = np.sin(along / long * np.pi) * (chance.random() - 0.5) * 4
        px, py = x + np.cos(turn) * along - np.sin(turn) * bend, y + np.sin(turn) * along + np.cos(turn) * bend
        np.add.at(high, (py.astype(int) % size, px.astype(int) % size), 0.4 + chance.random() * 0.6)
    wide = np.fft.fft2(chance.normal(size=(size, size)))
    fy, fx = np.meshgrid(np.fft.fftfreq(size) * size, np.fft.fftfreq(size) * size, indexing="ij")
    clouds = np.real(np.fft.ifft2(wide * np.exp(-(fx ** 2 + fy ** 2) / 60)))
    threads = np.real(np.fft.ifft2(np.fft.fft2(high) * np.exp(-(fx ** 2 + fy ** 2) / (2 * 120.0 ** 2))))
    threads = (threads - threads.mean()) / threads.std()
    grey = np.clip(0.82 + threads * 0.045 + clouds / clouds.std() * 0.018, 0, 1)
    Image.fromarray((np.repeat(grey[..., None], 3, 2) * 255).astype(np.uint8)).save(out / "felt.jpg", quality=88)
    bumps(threads, 0.16).save(out / "felt-bumps.jpg", quality=88)


def main():
    source, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    for name, (one, wide, relief, tone, power) in LIST.items():
        files = zipfile.ZipFile(source / one / f"{one}_2K-JPG.zip")
        picture = lambda kind: Image.open(io.BytesIO(files.read(f"{one}_2K-JPG_{kind}.jpg"))).convert("RGB")
        colour = np.asarray(picture("Color").resize((wide, wide), Image.LANCZOS), float) / 255
        colour = colour ** power * np.array(tone)
        Image.fromarray((np.clip(colour, 0, 1) * 255).astype(np.uint8)).save(out / f"{name}.jpg", quality=88)
        normal = np.asarray(picture("NormalGL").resize((wide, wide), Image.LANCZOS), float) / 127.5 - 1
        normal[..., :2] *= relief
        normal[..., 2] = np.sqrt(np.clip(1 - (normal[..., :2] ** 2).sum(axis=2), 0.05, 1))
        Image.fromarray(((normal * 0.5 + 0.5) * 255).round().astype(np.uint8)).save(out / f"{name}-bumps.jpg", quality=90)
    felt(out)
    # Linen: threads over and under each other, a little uneven. It repeats.
    size, threads = 256, 32
    chance = np.random.default_rng(4)
    y, x = np.mgrid[0:size, 0:size] / size * threads
    over = (np.floor(x) + np.floor(y)) % 2
    round_ = lambda at: np.sqrt(np.clip(1 - (2 * (at % 1) - 1) ** 2, 0, 1))
    thick = lambda count: 0.75 + 0.5 * chance.random(count)
    warp, weft = round_(x) * thick(threads)[np.floor(x).astype(int)], round_(y) * thick(threads)[np.floor(y).astype(int)]
    high = np.where(over > 0, warp * 0.75 + weft * 0.25, weft * 0.75 + warp * 0.25)
    high = np.asarray(Image.fromarray((np.clip(high, 0, 1.3) / 1.3 * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.1)), float) / 255
    bumps(high, 0.9).save(out / "linen-bumps.jpg", quality=92)


if __name__ == "__main__":
    main()
