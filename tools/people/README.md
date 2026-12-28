# Realistic people from a table

`people.json` has one line for each person. `build.py` makes the finished models from it:

    set BLENDER=C:\path\to\blender.exe
    python tools/people/build.py G:/GameReady/makehuman-people              (all)
    python tools/people/build.py G:/GameReady/makehuman-people farmer-man-01  (one)

It needs Blender 4.5 with the add-on MPFB2 and its asset packs, and `G:/FreeAssets/MakeHuman/CREDITS.md`
for the credits (other places: `MPFB_DATA`, `MAKEHUMAN_CREDITS`). It stops before the work when a
garment says AGPL in its own file. `preview.py` draws people without the graphics card.

## A line

| Key | Says |
|---|---|
| `sex`, `age`, `origin` | "male"/"female", years, parts of `caucasian`, `african`, `asian` |
| `build`, `face` | `muscle`, `weight`, `height` from 0 to 1 (0.5 is usual); names of MakeHuman's face and body shapes |
| `skin`, `eyes`, `brows`, `hair`, `beard` | names in MPFB's library; hair and beard also as a thing (below) |
| `clothes` | names, or things, from the inside to the outside |
| `holds` | a weapon as "set/file", mostly from `dex-weapons`; the import puts both hands on it |

A thing: `{"asset": name, ...}` with `dye` (colour), `paint` (list of steps: `box` with `dye`, `fill`, `clone`,
`cross`; `camo` with four colours), `triangles`, `on: "head"`, `out` (metres it stands off what is below),
`below` / `above` (metres: cut off what nobody sees), `rough`.

## Movements

The files have a skeleton with Unreal's bone names and no movements. DEX adds those of
`server/movements.py` when it imports a person into a game, and `server/weapon_hold.py` works out the
arms of everybody who holds a weapon.
