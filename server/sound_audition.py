"""The owner chooses the sounds of a game by ear.

    make(project_or_template, out, ffmpeg)  -> {"film": ..., "letters": {"cannon": {"A": "cannon", ...}}, ...}
    choose(project, {"tank-shot": "B"})     -> {"cannon": "cannon/raw"}, kept with the project
    apply(project, assets)                  -> the sounds of the game with the owner's choices

The film plays every sound of one game one after the other. Where the shelf has several versions of
a sound they have letters; a letter always means the same version. The choice lies in the folder of
the project (sound-choice.json) and holds for every later build of it.

    python sound_audition.py <project folder> film.mp4
    python sound_audition.py <project folder> cannon=B burst=A
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path
from typing import Iterable

import numpy as np

import sound_files
import sound_finder as finder
import sound_words as words

CHOICE = "sound-choice.json"
SIZE, FPS, RATE = (1280, 720), 30, sound_files.RATE
BEFORE = 0.6                  # seconds in which one can read the card before it sounds
MOST_SECONDS = 270.0          # nobody listens longer; the last sounds get shorter turns
LONGEST = {"loop": 5.0, "ambience": 6.0, "music": 9.0}
QUIET = -20.0                 # LUFS: quieter sounds are raised half way up to here, or nobody hears them after a cannon
# These are other situations, no other versions of the same sound: an engine that stands, a gun in a hall.
OTHER_SITUATION = {"idle", "inside", "hall", "indoors", "single", "sport", "old", "plain"}
# A game of another time gets these and nothing else: the other versions hold cars, glass or electronics.
OWN_TIME = {"old", "plain"}
# What matters most in a fight or a race comes first.
ORDER = ("attack", "death", "hit", "engine", "call", "hurt", "fall", "", "weather", "step")
_FONTS = {"bold": ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"), "plain": ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf")}
BACK, TEXT, SOFT, DARK, ON = (14, 18, 24), (235, 240, 245), (170, 184, 198), (32, 40, 50), (255, 170, 40)


class AuditionError(ValueError):
    """The text says what is wrong, in plain words."""


# ---------------------------------------------------------------------------
# Versions and letters
# ---------------------------------------------------------------------------

def _folder(project) -> Path | None:
    if isinstance(project, dict):
        project = project.get("directory")
    return Path(project) if project else None


def _game(project) -> tuple[dict, list[dict]]:
    """(template, everything chosen for it) of a project folder, a project, a blueprint or a template."""
    folder = _folder(project)
    if folder and (folder / "blueprint.json").is_file():
        project = json.loads((folder / "blueprint.json").read_text(encoding="utf-8"))
    if isinstance(project, dict) and "x-game-template" in project:
        return project["x-game-template"], list((project.get("assets") or {}).get("selected") or [])
    if isinstance(project, dict) and not folder:
        return project, []
    raise AuditionError(f"There is no game in {folder}.")


def _sounds(project) -> tuple[dict, list[dict], list[dict]]:
    template, assets = _game(project)
    sounds = [asset for asset in assets if asset.get("type") == "audio" and isinstance(asset.get("x-recipe"), str)]
    if not sounds:
        sounds = finder.sounds_for(template, "bevy", assets=assets)
    return template, assets, apply(project, sounds)


def names_of(sounds: Iterable[dict]) -> dict[str, dict]:
    """The sounds of a game by their name, without the numbers of their takes: name -> its first entry."""
    out: dict[str, dict] = {}
    for sound in sounds:
        out.setdefault(re.sub(r"-\d+$", "", str(sound.get("x-role"))), sound)
    return out


def letters(recipe: str, styles: Iterable[str] = ()) -> dict[str, str]:
    """A, B, C -> recipe: every version of this sound that fits the kind of game, always in the order of the bank."""
    role, _, own = recipe.partition("/")
    allowed = {"", *styles, finder.RECIPES[recipe].get("style", "")}
    found = [name for name, row in finder.RECIPES.items() if name.partition("/")[0] == role and row.get("style", "") in allowed
             and (name == recipe or own not in OWN_TIME and name.partition("/")[2] not in OTHER_SITUATION)]
    return {chr(ord("A") + number): name for number, name in enumerate(found)}


# ---------------------------------------------------------------------------
# The owner's choice
# ---------------------------------------------------------------------------

def chosen(project) -> dict[str, str]:
    """What the owner chose for this project: name in the game -> recipe."""
    folder = _folder(project)
    try:
        kept = json.loads((folder / CHOICE).read_text(encoding="utf-8"))["sounds"] if folder else {}
        return {str(name): recipe for name, recipe in kept.items() if recipe in finder.RECIPES}
    except (OSError, ValueError, KeyError, AttributeError):
        return {}


def choose(project, wishes: dict[str, str]) -> dict[str, str]:
    """Remember letters of the film. The next build of this project uses them; returns all choices."""
    folder = _folder(project)
    if not folder or not folder.is_dir():
        raise AuditionError("A choice needs a project to be kept in.")
    template, assets = _game(project)
    known = names_of([asset for asset in assets if asset.get("type") == "audio" and isinstance(asset.get("x-recipe"), str)]
                     or finder.sounds_for(template, "bevy", assets=assets))
    kept, styles = chosen(project), finder.styles_of(template)
    for asked, letter in wishes.items():
        name = finder.find(known.values(), asked)
        if not name:
            raise AuditionError(f'This game has no sound "{asked}". It has: {", ".join(sorted(known))}.')
        versions = letters(known[name]["x-recipe"], styles)
        if str(letter).strip().upper() not in versions:
            raise AuditionError(f'"{name}" has the letters {", ".join(versions)}, not {letter}.')
        kept[name] = versions[str(letter).strip().upper()]
    part = folder / (CHOICE + ".part")
    part.write_text(json.dumps({"schema": "cinti-dex.sound-choice/1", "sounds": kept}, indent=1), encoding="utf-8")
    part.replace(folder / CHOICE)
    return kept


def apply(project, assets: list[dict]) -> list[dict]:
    """The same assets with the versions the owner chose. Without a choice nothing changes."""
    wanted = chosen(project)
    if not wanted:
        return assets
    out, done = [], set()
    for asset in assets:
        name = re.sub(r"-\d+$", "", str(asset.get("x-role")))
        recipe = wanted.get(name) if asset.get("type") == "audio" and asset.get("x-recipe") else None
        if recipe is None or asset["x-recipe"] == recipe:
            out.append(asset)
        elif name not in done:
            done.add(name)
            part = lambda key: str(asset.get(key) or "").split()                            # noqa: E731
            preset = str((asset.get("engine_import") or {}).get("import_preset") or "bevy").removesuffix("-default")
            out += finder.entries(recipe, name, preset, when=part("x-when"), who=part("x-who"), maps=part("x-map"),
                                  sound=str(asset.get("x-sound") or ""), also=str(asset.get("x-also") or ""))
    return out


# ---------------------------------------------------------------------------
# The film
# ---------------------------------------------------------------------------

def _font(kind: str, size: int):
    from PIL import ImageFont
    for name in _FONTS[kind]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _card(path: Path, title: str, lines: list[str], *, shown: Iterable[str] = (), now: str = "", corner: str = "", used: bool = False,
          small: int = 32) -> Path:
    from PIL import Image, ImageDraw
    image = Image.new("RGB", SIZE, BACK)
    draw, shown, middle = ImageDraw.Draw(image), list(shown), SIZE[0] / 2
    big = 64
    while big > 30 and _font("bold", big).getlength(title) > SIZE[0] - 120:
        big -= 4
    draw.text((middle, 130), title, font=_font("bold", big), fill=TEXT, anchor="mm")
    step = min(210, (SIZE[0] - 100) / max(len(shown), 1))
    for index, letter in enumerate(shown):
        x, half = middle + (index - (len(shown) - 1) / 2) * step, step * 0.4
        draw.rounded_rectangle((x - half, 225, x + half, 385), 24, fill=ON if letter == now else DARK)
        draw.text((x, 303), letter, font=_font("bold", int(half * 1.25)), fill=BACK if letter == now else (90, 102, 116), anchor="mm")
    y = 440 if shown else 230
    if used:
        draw.text((middle, y), "in the game now", font=_font("bold", 26), fill=ON, anchor="mm")
    y += 50
    for line in lines:
        for row in textwrap.wrap(line, int(1900 / small)) or [""]:
            draw.text((middle, y), row, font=_font("plain", small), fill=SOFT, anchor="mm")
            y += small * 1.35
        y += small * 0.3
    if corner:
        draw.text((SIZE[0] - 40, SIZE[1] - 36), corner, font=_font("plain", 24), fill=(90, 102, 116), anchor="rm")
    image.save(path)
    return path


def _heard(name: str, ffmpeg: Path, folder: Path, longest: float) -> np.ndarray:
    """What the film plays of a recipe: one take; of steps and other short ones up to four in a row."""
    recipe = finder.RECIPES[name]
    out: list[np.ndarray] = []
    goes_on = recipe["kind"] in sound_files.GOES_ON
    for take in range(1 if goes_on else min(4, len(recipe["takes"]))):
        file = folder / "sound.ogg"
        measures = sound_files.render(recipe, take, "near", file, ffmpeg)
        sound = sound_files.heard(file, ffmpeg)[:int(longest * RATE)]
        loud = measures["whole" if goes_on else "loudest"]
        lift = min(max(0.0, (QUIET - loud) / 2), -20 * np.log10(max(float(np.abs(sound).max()), 1e-6)) - 1)
        sound = sound * 10 ** (max(lift, 0.0) / 20)
        end = min(len(sound), int((0.6 if goes_on or len(sound) >= int(longest * RATE) else 0.01) * RATE))
        sound[len(sound) - end:] *= np.linspace(1, 0, end)[:, None]
        out.append(sound)
        if sum(map(len, out)) > 1.2 * RATE:
            break
        out.append(np.zeros((int(0.18 * RATE), 2)))
    return np.vstack(out)


def _rows(project) -> tuple[dict, list[dict], list[dict], set[str]]:
    template, assets, sounds = _sounds(project)
    styles, rows = finder.styles_of(template), []
    for name, entry in names_of(sounds).items():
        when = str(entry.get("x-when") or "").split()
        kind = entry.get("x-sound")
        rows.append({"name": name, "entry": entry, "letters": letters(entry["x-recipe"], styles),
                     "place": 20 if kind == "music" else 19 if kind == "ambience" else 30 if kind == "menu" else
                     min((ORDER.index(moment) for moment in when if moment in ORDER), default=ORDER.index(""))})
    rows.sort(key=lambda row: row["place"])
    # Who walks and who runs on one ground is heard once.
    rows = [row for row in rows if not row["name"].startswith("run-") or len(row["letters"]) > 1]
    return template, assets, rows, styles


def make(project, out: str | Path, ffmpeg: str | Path | None = None) -> dict:
    """The listening film of one game, H.264 with sound. Says at the end what nobody recorded."""
    template, assets, rows, _ = _rows(project)
    if not rows:
        raise AuditionError("This game has no sounds to listen to.")
    out, ffmpeg = Path(out), sound_files._ffmpeg(ffmpeg)
    out.parent.mkdir(parents=True, exist_ok=True)
    turns = [(row, letter, name) for row in rows for letter, name in row["letters"].items()]
    sound_files.prepare([piece for _, _, name in turns for take in range(min(4, len(finder.RECIPES[name]["takes"])))
                         for piece in sound_files.pieces(finder.RECIPES[name], take)], ffmpeg)
    title = str((template.get("idea") or {}).get("name") or "This game")
    missing = finder.gaps(template, assets)
    with tempfile.TemporaryDirectory(prefix="dex-audition-") as made:
        folder = Path(made)
        cards, track = [], []

        def show(card: Path, sound: np.ndarray, least: float = 1.6) -> None:
            seconds = round(max(BEFORE + len(sound) / RATE + 0.25, least) * FPS) / FPS
            line = np.zeros((round(seconds * RATE), 2))
            start = int(BEFORE * RATE)
            sound = sound[:len(line) - start]
            line[start:start + len(sound)] = sound
            cards.append((card, seconds))
            track.append(line)

        nothing = np.zeros((0, 2))
        show(_card(folder / "first.png", f"The sounds of {title}",
                   [f"{len(rows)} sounds. Where there are letters, tell DEX which one you like best.",
                    "Each card says what was recorded. Quiet sounds are a little louder here than in the game.",
                    "Nobody has chosen by ear yet: that is your part.",
                    *[finder.GAPS["explosion-few"] for row in rows if row["name"] == "explosion"]]), nothing, 6.0)
        spent, budget = 6.0, MOST_SECONDS - 6.0 - (10.0 if missing else 0.0)
        for number, (row, letter, name) in enumerate(turns):
            recipe = finder.RECIPES[name]
            fair = max(1.4, (budget - spent) / (len(turns) - number) * 1.8 - BEFORE)     # some are short, some are long
            longest = min(fair, LONGEST.get(recipe["kind"], 4.5))
            several = len(row["letters"]) > 1
            role = words.title(row["entry"]["x-recipe"].partition("/")[0])
            shown = _card(folder / f"{number:03d}.png", role, [_sentence(recipe["source"])], shown=row["letters"] if several else (),
                          now=letter, used=several and name == row["entry"]["x-recipe"],
                          corner=f"{rows.index(row) + 1} of {len(rows)}   {row['name']}{' = ' + letter if several else ''}")
            show(shown, _heard(name, ffmpeg, folder, longest))
            spent += cards[-1][1]
        if missing:
            show(_card(folder / "last.png", "Silent, because nobody recorded it",
                       [re.split(r"(?<=\.) ", line)[0] for line in missing][:10], small=24), nothing, 10.0)
        sound = np.vstack(track)
        sound *= min(1.0, 10 ** (-2 / 20) / max(float(np.abs(sound).max()), 1e-6))       # the film's codec adds a little
        (folder / "list.txt").write_text("".join(f"file '{card.name}'\nduration {seconds:.6f}\n" for card, seconds in cards)
                                         + f"file '{cards[-1][0].name}'\n", encoding="utf-8")
        done = subprocess.run(
            [str(ffmpeg), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(folder / "list.txt"), "-f", "f32le", "-ar", str(RATE),
             "-ac", "2", "-i", "pipe:0", "-map", "0:v", "-map", "1:a", "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-crf", "23",
             "-preset", "veryfast", "-tune", "stillimage", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart",
             "-t", f"{len(sound) / RATE:.3f}", str(out)],
            input=sound.astype("<f4").tobytes(), capture_output=True, timeout=900, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if done.returncode:
            raise AuditionError("The film could not be made: " + done.stderr.decode("utf-8", "replace")[-300:].strip())
    return {"film": str(out), "seconds": round(len(sound) / RATE, 1), "letters": {row["name"]: row["letters"] for row in rows},
            "now": {row["name"]: row["entry"]["x-recipe"] for row in rows}, "missing": missing}


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


def main(arguments: list[str]) -> int:
    if len(arguments) < 2:
        print(__doc__)
        return 2
    try:
        if "=" in arguments[1]:
            kept = choose(arguments[0], dict(item.split("=", 1) for item in arguments[1:]))
            print("Kept for every later build:", ", ".join(f"{name} = {recipe}" for name, recipe in kept.items()))
        else:
            made = make(arguments[0], arguments[1])
            print(f"{made['film']} ({made['seconds']:.0f} seconds)")
            for name, versions in made["letters"].items():
                print(f"  {name}: " + ", ".join(f"{letter} {recipe}{' (now)' if recipe == made['now'][name] else ''}"
                                                for letter, recipe in versions.items()))
    except (AuditionError, sound_files.SoundError) as exc:
        print(exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
