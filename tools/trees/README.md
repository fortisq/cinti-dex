# Trees for every game

EZ-Tree (MIT, Daniel Greenheck, https://github.com/dgreenheck/ez-tree) grows the skeletons, this folder makes models of them:
textured, in metres, the foot at the origin, inside a budget of triangles, with a cheap shape for a distance, and swaying in the
wind of the Bevy host. No Blender, no browser.

    python tools/trees/trees.py make --out FOLDER [--ez-tree FOLDER] [--only oak,date-palm] [--look realistic,low_poly,any]
    python tools/trees/trees.py check FOLDER
    python tools/trees/seen.py FOLDER --work PICTURES [--only words]     (Blender: from which size on the far shape will do)

Needs Python with numpy and Pillow, and Node. `--ez-tree`: a folder with `build/`, `src-lib/` (EZ-Tree's `src/lib`), `textures/`,
`LICENSE` and `node_modules/three`; the shelf has one in `G:/GameReady/ez-trees/ez-tree`, the default. The whole set (24 kinds, 3 looks)
takes about three minutes. Make it on a fast disk and copy it to the shelf in one go. `make` with `--only` changes those lines of an
existing `index.json` and leaves the others.

`seen.py` writes `far_points` for bare and dead trees and palms. A crown of leaves gets none: its far shape has other leaves in other
places, so a comparison point by point always says no; the host changes those by their height.

## A new kind is one line in kinds.json

| word | what |
|---|---|
| `kind`, `name`, `words`, `themes` | its file name and group, what people read, and what the search finds it by |
| `base` | a preset of EZ-Tree: `oak_small/medium/large`, `ash_*`, `aspen_*`, `pine_*`, `bush_1` to `bush_3` |
| `options` | what is different from that preset, in EZ-Tree's own words (`branch`, `leaves`) |
| `seeds` | one tree each; no two are equally tall |
| `height`, `wide`, `thick` | metres; stretch of the crown; stretch of trunk and limbs |
| `leaf` | `oak`, `ash`, `aspen`, `pine`, `twigs` (fine twigs without leaves) or `frond` (palm: with `fronds` and `frond_metres`, `height` is the trunk) |
| `season` | a colour of `LEAVES` in pictures.py; a list gives each seed its own. With `twigs`: `bare` (thin shapes) or `frost` (pictures of a few thick twigs with rime: `FINEST` in pictures.py, whatever is finer is grey paper from far away; the rime is nearly white and the wood under it dark, or the tree is a grey cloud in the snow) |
| `leaves_left` | 0 to 1: how many leaves autumn left |
| `leaf_size`, `wood_share` | 1 = as EZ-Tree has it; the part of the triangles that goes into wood (0.3) |
| `bark` | a line of `BARKS` in pictures.py, or `birch`, `rimed`, `palm` |
| `snow` | 0 to 1: lies on the leaves |
| `dead` | true: limbs only |
| `crown` | `lumps`: a conifer whose low-poly shape is clouds instead of skirts |
| `roots` | 1: how much the foot spreads |
| `looks` | only these looks; without it all three |

## The three looks

`realistic` (about 7000 triangles, far 1700): photo bark, and on each card a whole branch of small twigs made from the photo leaf
(one twig on a card had leaves as big as a head). Far away the cards are not crossed: twice as many, and smaller. `low_poly` (about 1000): flat facets in plain colours.
`any` (files `-painted`, about 2600, far 700): brushed leaves and bark, for worlds between the two.

## What a file holds

Materials `wind_bark` and `wind_leaves`; scene 0 the tree, scene 1 (mesh 1) its far shape, when there is one. `COLOR_0` is NOT a colour but
what the wind does: red = flutter (0 bark, 0.3 stem of a twig, 1 its tip), green = the square of the height (0 foot, 1 top), blue = the beat
of the limb, alpha 1. The Bevy host reads it (`wind.rs`). Any other viewer multiplies it into the picture, as glTF says, and shows the
trees blue and black: take `COLOR_0` away there.

EZ-Tree has no palm. The trunk of ours is EZ-Tree's and so are the places of the fronds; fronds, rime and palm bark are drawn by
pictures.py, bare twigs are cones of shape.py.
