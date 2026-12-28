"""The sound packs DEX may use in a game, and those it may not, with the reason.

The licence files on the asset drive were read on 2026-12-22. An ALLOWED pack says that a game may
use it, or only the README of the drive does (`proof` says which). UNCONFIRMED names the packs whose
page somebody still has to open; their credits say so. Everything UNCLEAR or FORBIDDEN is listed with
the reason and is never used. Which recording is used for which sound stands in sound_bank_war and
sound_bank_life; their layers name a pack by its key here.

The Sonniss licence also says: not to be sold as they are, and not for training an AI.
"""

from __future__ import annotations

from typing import NamedTuple


class Pack(NamedTuple):
    path: str            # on the asset drive, as in the catalogue
    title: str           # for the credits
    by: str
    licence: str
    proof: str           # where the licence was read


_LANE = ("only G:/FreeAssets/README.md (all packs CC0 unless noted in their folder); "
         "the pack brings no licence text, its page on opengameart.org was not read")
_LANE_CC0 = "CC0 1.0 (public domain) according to the list on the asset drive"
# Nobody may call these free of any duty before their page was opened: other lists contradict the drive or name no licence.
UNCONFIRMED: dict[str, str] = {
    "music-ehlers": "the README of the drive says CC0; elsewhere only \"free to use\" was found, no licence by name",
    "music-cave": "the README of the drive says CC0; elsewhere both CC0 and CC-BY 3.0 (the author must be named) were found",
}

ALLOWED: dict[str, Pack] = {
    **{f"sonniss-{number}": Pack(
        f"FreeAssets/Sonniss/GDC2024/Sonniss.com-GDC2024-GameAudioBundle{number}of9.zip",
        f"GDC 2024 Game Audio Bundle {number} of 9",
        "Sonniss.com and the recordists named in the file names",
        "Royalty-free, for commercial games; not to be sold as they are, not for AI training",
        "the licence PDF that comes with the bundle") for number in range(1, 10)},
    "kenney-rpg": Pack(
        "FreeAssets/OpenGameArt/50 RPG sound effects/RPGsounds_Kenney.zip",
        "50 RPG Sound Effects",
        "Kenney (kenney.nl)",
        "CC0 1.0 (public domain)",
        "license.txt in the zip"),
    "rpg-sounds": Pack(
        "FreeAssets/OpenGameArt/RPG Sound Pack/rpg_sound_pack.zip",
        "RPG Sound Pack",
        "OpenGameArt (the pack does not name its author)",
        _LANE_CC0,
        _LANE),
    "retro-512": Pack(
        "FreeAssets/OpenGameArt/512 Sound Effects (8-bit style)/The%20Essential%20Retro%20Video%20Game%20Sound%20Effects%20Collection%20%5B512%20sounds%5D.zip",
        "The Essential Retro Video Game Sound Effects Collection",
        "Juhani Junkala",
        "CC0 1.0 (public domain)",
        "INFO.txt in the zip"),
    "khron": Pack(
        "Humble/The Complete RPG Creator Bundle - 2D, GUI & Audio Assets/monsterandmagicbundle.zip",
        "Monster and Magic Bundle",
        "Khron Studio",
        "Royalty-free, made for video games",
        "Information.pdf in the zip"),
    "music-ehlers": Pack(
        "FreeAssets/OpenGameArt/Free Music Pack/Alexander%20Ehlers%20-%20Free%20Music%20Pack.zip",
        "Free Music Pack",
        "Alexander Ehlers",
        "Not confirmed: " + UNCONFIRMED["music-ehlers"],
        _LANE),
    "music-junkala": Pack(
        "FreeAssets/OpenGameArt/5 Chiptunes (Action)/5%20Action%20Chiptunes%20By%20Juhani%20Junkala.zip",
        "5 Action Chiptunes",
        "Juhani Junkala",
        "CC0 1.0 (public domain)",
        "INFO.txt in the zip"),
    "music-battle": Pack(
        "FreeAssets/OpenGameArt/Battle Theme A/battleThemeA.mp3",
        "Battle Theme A",
        "The Cynic Project (cynicmusic.com)",
        _LANE_CC0,
        _LANE),
    "music-town": Pack(
        "FreeAssets/OpenGameArt/Town Theme RPG/TownTheme.mp3",
        "Town Theme RPG",
        "OpenGameArt (the file does not name its author)",
        _LANE_CC0,
        _LANE),
    "music-cave": Pack(
        "FreeAssets/OpenGameArt/Crystal Cave (song18)/song18_0.mp3",
        "Crystal Cave (song18)",
        "OpenGameArt (the file does not name its author)",
        "Not confirmed: " + UNCONFIRMED["music-cave"],
        _LANE),
    "music-dream": Pack(
        "FreeAssets/OpenGameArt/The Field Of Dreams/the_field_of_dreams.mp3",
        "The Field Of Dreams",
        "Paulius Jurgelevicius",
        _LANE_CC0,
        _LANE),
    "music-cyber": Pack(
        "FreeAssets/OpenGameArt/Cyberpunk Moonlight Sonata/Cyberpunk%20Moonlight%20Sonata%20v2.mp3",
        "Cyberpunk Moonlight Sonata",
        "OpenGameArt (the file does not name its author)",
        _LANE_CC0,
        _LANE),
}

# Packs of your own that no game may use: (folder or file, reason). Fill these in for your own library.
UNCLEAR: tuple[tuple[str, str], ...] = ()
FORBIDDEN: tuple[tuple[str, str], ...] = ()
