"""Small sounds of the hand, built from real recordings: a tap, a knock, a click of wood, a pop, a creak, a beep.

The sister of sound_bank_life, with its rules and its way to write a take. Board games, card games and quiet games live from
these, and a plan says exactly what it wants: "a wooden click when a mark is laid down", "two knocks on wood". So each of them
exists in the material it is made of, and the ones that are counted exist as one, two and three. sound_traits says of every sound
of all banks what it is made of; sound_finder takes the one that fits the words of the wish.

NOBODY HAS LISTENED. The recordings were chosen by what they are; the moments were found in the waves and in pictures of the
sound, and the results measured (tests/prove_sounds.py).
"""

from __future__ import annotations

import sound_bank_life as life

_RPG = "RPG Sound Pack/inventory/"
FILES: dict[str, tuple[str, str]] = {
    **life.FILES,
    "wood-move": ("sonniss-2", "InMotionAudio - Wood/WOODMvmt_FoleyMovement01_InMotionAudio_Wood.wav"),
    "wood-scrape": ("sonniss-2", "InMotionAudio - Wood/WOODFric_Scrapes09_InMotionAudio_Wood.wav"),
    "metal-impact": ("sonniss-2", "Mechanical Wave - Torturing Metal/METLImpt_Metal Impact-03_MWSFX_TM.wav"),
    "syringe-pop": ("sonniss-6", "Rogue Waves - Kawaii UI/TOONPop_Syringe Pop 4_RogueWaves_KawaiiUI.wav"),
    "microwave": ("sonniss-9", "UberDuo - The Mountain Townhouse Audio Playset/BEEPAppl_Microwave, Beeps_UberDuo_TOWN.wav"),
    "cup": ("sonniss-9", "UberDuo - The Kitchen Sink Audio Playset/FOODKware_Kitchen, Sink, Cup, Wash, Glass Brush_UberDuo_SINK.wav"),
    "gears-spin": ("sonniss-1", "BluezoneCorp - Tiny Gears - Small Mechanism/Bluezone_BC0301_tiny_gears_small_mechanism_sequence_spinning_008.wav"),
    "gears-run": ("sonniss-1", "BluezoneCorp - Tiny Gears - Small Mechanism/Bluezone_BC0301_tiny_gears_small_mechanism_sequence_045.wav"),
    "quake": ("sonniss-1", "BluezoneCorp - Alien Tripod/Bluezone_BC0292_alien_tripod_debris_rock_collapse_earthquake_rumble_large_005.wav"),
    "key-low": ("sonniss-9", "Used Bin Loops - Lo-Tech Premium Degraded Tape FX/UBL_Lo-Tech_70_one_shot_key_Amin.wav"),
    **{f"ken-{name}": ("kenney-rpg", f"OGG/{name}.ogg") for name in ("creak1", "creak2", "creak3")},
    **{f"rpg-{name}": ("rpg-sounds", f"{_RPG}{name}.wav")
       for name in ("metal-small1", "metal-small2", "metal-small3", "metal-ringing", "beads", "bubble", "bubble2", "bubble3")},
}

RECIPES: dict[str, dict] = {}
_KNOCKED = "Nobody was recorded knocking on wood."


def _sound(name: str, group: str, loud: float, words: str, source: str, why: str, *takes: str, sings: bool = False) -> None:
    """`sings`: it is one tone, and that is what it is asked for: a beep."""
    RECIPES[name] = {
        "role": name.split("/")[0], "kind": "effect", "class": group, "when": "", "words": words, "source": source, "why": why, "loud": loud,
        "takes": [{"layers": [life._layer(layer, FILES) for layer in take.split(" | ")]} for take in takes], "distances": True,
        **({"sings": True} if sings else {})}


_HAND = ((0, 1.0), (-1.2, 0.985), (0, 1.012))              # not every stroke of a hand is as hard and as high as the one before


def _counted(name: str, apart: float, one: dict | None = None, hand: tuple = _HAND) -> None:
    """The same sound twice and three times, `apart` seconds between them. `hand`: how loud and how high each stroke is."""
    one = one or RECIPES[name]
    for word, times in (("two", 2), ("three", 3)):
        takes = [{"layers": [{**layer, "delay": round(layer.get("delay", 0) + number * apart, 3), "db": round(layer.get("db", 0) + db, 1),
                              "pitch": round(layer.get("pitch", 1.0) * pitch, 3)}
                             for number, (db, pitch) in enumerate(hand[:times]) for layer in take["layers"]]} for take in one["takes"][:2]]
        RECIPES[f"{name}/{word}"] = {**one, "role": name, "words": f"{word} {one['words']}", "takes": takes,
                                     "source": one["source"] + (", twice" if times == 2 else ", three times")}


def _wood() -> None:
    _sound("click-wood", "body", -27,
           "click wood wooden piece mark token disc counter tile set down lay place board table",
           "one piece of wood set on another", "Real wood that was moved and dropped by hand: one short, dry stroke.",
           "wood-box 1.585+0.14 fade=0.06", "wood-move 1.775+0.13 pitch=1.12 fade=0.06", "wood-drop 0.04+0.145 pitch=1.18 fade=0.06",
           "wood-box 1.585+0.14 pitch=0.93 fade=0.06")
    _sound("tap-wood", "body", -31,
           "tap wood wooden small soft table push finger touch",
           "a small piece of wood that touches another", "Real wood, softly moved: the quiet strokes of the same recordings.",
           "wood-move 1.575+0.14 eq=2500:0/9000:-7 fade=0.08", "wood-drop 0.19+0.12 eq=2500:0/9000:-7 fade=0.06",
           "wood-move 1.575+0.14 pitch=0.9 eq=2500:0/9000:-7 fade=0.08")
    _sound("knock", "body", -23,
           "knock knocking wood wooden table door rap",
           f"a figure set hard on its board and a dropped piece of wood, both played lower",
           f"{_KNOCKED} One dull stroke on wood with a little body under it, as a knuckle on a table makes it.",
           "chess 0.895+0.24 pitch=0.88 | wood-drop 0.045+0.15 db=-7 pitch=0.72 eq=1200:0/5000:-10",
           "chess 0.074+0.2 pitch=0.84 | wood-box 1.592+0.13 db=-8 pitch=0.7 eq=1200:0/5000:-10")
    _counted("knock", 0.27)
    _sound("knock-door", "body", -20,
           "knock knocking bang pound wood wooden door heavy fist gate",
           "an old wooden door that falls to, cut short, and a figure set hard on its board",
           f"{_KNOCKED} The body of a real door without its long tail: a fist on a door.",
           "door-slam 2.262+0.3 pitch=1.25 eq=90:-8/200:0 fade=0.2 | chess 0.895+0.24 db=-3 pitch=0.72",
           "door-slam 6.07+0.3 pitch=1.2 eq=90:-8/200:0 fade=0.2 | chess 0.074+0.2 db=-3 pitch=0.7")
    _counted("knock-door", 0.42)
    _sound("drop-wood", "hit", -20,
           "thud wood wooden drop fall crate box plank log barrel put down heavy bounce land",
           "a piece of wood that falls and bounces", "Exactly that; the larger ones are the same recording played lower.",
           "wood-drop 0.035+0.55 pitch=0.8", "wood-drop 0.035+0.55 pitch=0.62 | wood-box 0.36+0.3 db=-6 pitch=0.5",
           "wood-drop 0.035+0.55 pitch=0.7 | wood-move 1.77+0.3 db=-5 pitch=0.6 delay=0.02")
    _sound("slide-wood", "body", -27,
           "slide scrape wood wooden push pull drawer plank lid move rub",
           "a piece of wood drawn over wood", "Exactly that.",
           "wood-scrape 0.1+0.43", "wood-scrape 0.1+0.43 pitch=0.88", "wood-scrape 0.14+0.38 pitch=1.12")
    _sound("creak-wood", "machine", -25,
           "creak wood wooden floor board plank floorboard stairs step hinge old house groan",
           "an old wooden door that creaks, and Kenney's creaks (the pack does not say what it is)", "Slow creaks without the door falling to.",
           "door-creak 0.74+0.72 pitch=0.9 rise=0.03 fade=0.15", "ken-creak1 0.14+0.4 pitch=0.8", "door-creak 3.1+1.15 pitch=0.85 rise=0.05 fade=0.3",
           "ken-creak2 0.29+0.38 pitch=0.75")
    _sound("rattle-wood", "body", -26,
           "rattle wood wooden box shake dice cup clatter small things",
           "a small wooden box that is shaken", "Exactly that.",
           "wood-box 0.36+0.75 fade=0.15", "wood-box 1.4+0.6 fade=0.15")


def _hard() -> None:
    """Metal, glass, stone and plastic."""
    _sound("click-metal", "body", -27,
           "click metal metallic latch catch lever snap mechanism lock",
           "a small metal lever and a metal catch", "Real metal, short and dry.",
           "lever-small 0.09+0.2 fade=0.1", "ken-metalClick 0.225+0.15", "ken-metalClick 0.06+0.12 fade=0.05")
    _counted("click-metal", 0.38)
    _sound("gears", "machine", -29,
           "gears reels wheel spin spinning whirr ratchet mechanism clockwork slot machine wind turn",
           "a small mechanism of gears that spins and slows down, and one that runs, made for games", "Small gears, their highest tones turned down.",
           "gears-spin 0+2.36 pitch=0.8 eq=3000:0/9000:-10", "gears-run 0.27+2.2 pitch=0.85 eq=3000:0/9000:-10 fade=0.2")
    _sound("tap-metal", "body", -29,
           "tap metal metallic tin steel iron small touch clink clank pin nail",
           "small pieces of metal that touch each other", "Real small pieces, from a role-play sound pack.",
           "rpg-metal-small2 0+0.16 eq=4500:0/7000:-14/9500:0", "rpg-metal-small3 0.2+0.1", "rpg-metal-small1 0+0.13")
    _sound("clang", "machine", -21,
           "clang bang metal metallic steel iron pipe plate hammer ring loud heavy strike",
           "a piece of steel that is struck and rings", "Exactly that.",
           "metal-impact 0.055+0.9 fade=0.3", "metal-impact 0.055+1.0 pitch=0.82 fade=0.35")
    _sound("ding", "machine", -29,
           "ding chime ring metal small bright tiny signal",
           "a thin piece of metal that rings", "One small, short ring; no melody.",
           "rpg-metal-ringing 0+0.45 eq=2300:0/3516:-8/5000:0 fade=0.2", "rpg-metal-ringing 0+0.45 pitch=0.89 eq=2100:0/3129:-8/4500:0 fade=0.2")
    _sound("chain", "body", -25,
           "chain chains metal rattle links iron anchor prison shackle",
           "chain mail moved by hand, played lower", "Many small iron rings. No thick chain was recorded.",
           "rpg-chainmail2 0+0.6 pitch=0.8", "rpg-chainmail1 0+0.5 pitch=0.75 | rpg-chainmail2 0+0.6 db=-3 pitch=0.7 delay=0.25")
    _sound("tap-glass", "body", -28,
           "tap glass clink cup crystal chime toast ice small",
           "a glass that is touched by a hard thing", "Real glass from a kitchen and a sound library.",
           "cup 2.262+0.16 fade=0.08", "glass-clink 0+0.14 fade=0.05", "cup 2.262+0.16 pitch=1.15 fade=0.08")
    _sound("tap-stone", "body", -30,
           "tap click stone rock marble pebble gravestone set down small",
           "a stone dropped on stone", "Exactly that, the first stroke alone.",
           "rock-drop 0+0.14 fade=0.06", "rock-drop 0+0.14 pitch=1.2 fade=0.05", "rock-drop 0+0.2 pitch=0.88 fade=0.06")
    _sound("chips", "body", -26,
           "chips chip casino bet stake poker plastic counters tokens stack clink",
           "plastic pieces of a board game that fall together, and beads", "Small hard pieces by the handful. No gambling chips were recorded.",
           "pawns 0.265+0.4 fade=0.1", "rpg-beads 0.09+0.16 | pawns 0.3+0.25 db=-7 fade=0.12", "pawns 0.5+0.42 pitch=0.92 fade=0.12")


def _soft() -> None:
    """A pop, a bubble, a dull thud, and what a device says."""
    _sound("thud", "hit", -22,
           "thud thump dull drop fall down heavy sack bag put down land soft",
           "a big cardboard box that is dropped, played lower", "One dull stroke; nothing in it says wood or stone.",
           "box-hit 0.01+0.27 pitch=0.8 eq=900:0/4000:-9 fade=0.1", "box-hit 0.01+0.27 pitch=0.68 eq=900:0/4000:-8 fade=0.2",
           "box-hit 0.01+0.27 pitch=0.92 eq=900:0/4000:-10 fade=0.2")
    _sound("rumble", "effect", -23,
           "rumble earth ground quake earthquake mountain avalanche slide tremble deep",
           "rock that comes down in an earthquake, its high tones turned down, made for games", "The deep half of a rock fall, coming and going slowly.",
           "quake 0.3+4.2 eq=220:0/900:-9/4000:-22 rise=0.5 fade=1.4", "quake 1.1+3.6 pitch=0.88 eq=220:0/900:-9/4000:-22 rise=0.5 fade=1.4")
    _sound("pop", "body", -28,
           "pop plop burst bubble cork open seed bud balloon soft",
           "a syringe pulled out with a pop", "A real pop, short and round, at three speeds.",
           "syringe-pop 0.03+0.3 fade=0.15", "syringe-pop 0.03+0.3 pitch=1.25 fade=0.15", "syringe-pop 0.03+0.3 pitch=0.85 fade=0.15")
    _sound("bubble", "body", -26,
           "bubble bubbles gurgle potion water blub",
           "bubbles in water, from a role-play sound pack", "Exactly that.",
           "rpg-bubble 0.05+0.35", "rpg-bubble3 0.04+0.6", "rpg-bubble2 0+0.43")
    _sound("beep", "machine", -29,
           "beep blip device button signal timer microwave machine electronic alert",
           "the beep of a microwave oven", "A real device. One short tone.",
           "microwave 5.03+0.24 eq=1100:0/1990:-4/3300:0/9000:-6 fade=0.08", "microwave 5.79+0.24 eq=1100:0/1990:-4/3300:0/9000:-6 fade=0.08", sings=True)
    _counted("beep", 0.3)
    _counted("bell", 0.42, {**life.RECIPES["bell"], "when": ""})
    _counted("whistle", 1.1, {**life.RECIPES["whistle"], "takes": life.RECIPES["whistle"]["takes"][4:5]})
    _sound("bell-deep", "machine", -24,
           "bell deep low toll tower clock hour solemn memory large",
           "one stroke of an antique clock, played lower", "The dark ring of a real old clock. No church bell was recorded.",
           "clock-strike 1.7+1.13 pitch=0.72 fade=0.8", "clock-strike 1.7+1.13 pitch=0.62 fade=0.9")
    _counted("bell-deep", 1.05)
    _sound("tone", "machine", -29,
           "tone note signal jingle bright high soft short sign open",
           "one key of a synthesiser, let go early and played higher", "One soft, clear tone.",
           "key-low 0.02+1.5 pitch=2 eq=3000:0/9000:-8 fade=1.2", "key-low 0.02+1.5 pitch=2.25 eq=3000:0/9000:-8 fade=1.2")
    _counted("tone", 0.24, hand=((-1, 1.0), (0, 1.26), (0, 1.5)))                 # two and three of them rise
    _sound("tone-low", "machine", -28,
           "tone note low deep dull soft lost sad down",
           "one low key of a synthesiser, let go early", "One soft, low tone. It says no without mocking anybody.",
           "key-low 0.02+1.1 rise=0.02 fade=0.9", "key-low 0.02+1.1 pitch=0.89 rise=0.02 fade=0.9")


for _part in (_wood, _hard, _soft):
    _part()

GAPS: tuple[tuple[str, str], ...] = (
    ("chips-real", "No gambling chips were recorded. Small plastic pieces of a board game stand for them."),
    ("drum", "No drum and no drum roll was recorded."),
    ("pouring", "Nobody was recorded pouring water. Things pushed into water are there."),
    ("roulette", "No roulette ball in its wheel was recorded. A small wooden box that is shaken stands for it."),
    ("racket", "No ball that is hit by a racket or a club was recorded."),
    ("pins", "No bowling pins and no row of falling pieces was recorded."),
    ("rolling", "No ball and no marble that rolls was recorded."),
    ("arrow-hit", "No arrow that hits a target was recorded."),
    ("gasp", "No crowd that gasps was recorded. There are people who cheer and clap."),
    ("trolley", "No trolley, cart or barrow that rolls was recorded."),
    ("flutter", "No small wings and no flutter was recorded; it stays silent."),
    ("paws", "No paws were recorded, neither running nor digging; they stay silent."),
    ("squeak", "No small animal that squeaks was recorded; it stays silent."),
    ("tyre-snow", "No tyres on snow were recorded. Skis on soft snow stand for them."),
)
