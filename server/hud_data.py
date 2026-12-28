"""Which art goes with which kind of game: the tables behind hud_art.

PACKS    the ten Synty INTERFACE packs of the owner, by a short name
FONTS    open letters (SIL Open Font License) that lie in those packs
THEMES   one look for a whole screen: frames, letters, colours, and what games it is for
ICONS    plain word -> pictures that show it, checked by eye on contact sheets of every pack
DRAWN    signs drawn here, in the packs' own flat, faceted style, for what no pack has

How a picture is written: "mil:Map_Tank_01" is a file of the pack "mil"; the pack's row says what stands around the
short name. A full file name works too. "own:sun" is a drawing from DRAWN, "own:cut" a plain plate drawn by hud_art.
"""

from __future__ import annotations

# short name: (folder below <usb>/Synty, title, words around a short icon name)
PACKS: dict[str, tuple[str, str, str]] = {
    "mil": ("INTERFACE - Military Combat HUD", "Military Combat HUD", "ICON_MilitaryCombat_{}_Clean"),
    "apo": ("INTERFACE - Apocalypse HUD", "Apocalypse HUD", "ICON_{}"),
    "fw": ("INTERFACE - Fantasy Warrior HUD", "Fantasy Warrior HUD", "ICON_FantasyWarrior_{}_Clean"),
    "df": ("INTERFACE - Dark Fantasy HUD", "Dark Fantasy HUD", "ICON_DarkFantasy_{}_Clean"),
    "sf": ("INTERFACE - Sci-Fi Soldier HUD", "Sci-Fi Soldier HUD", "ICON_SciFi_{}"),
    "sm": ("INTERFACE - Sci-Fi Menus", "Sci-Fi Menus", "ICON_SciFiMenus_{}_Clean"),
    "mm": ("INTERFACE - Modern Menus", "Modern Menus", "ICON_ModernMenus_{}_Clean"),
    "fm": ("INTERFACE - Fantasy Menus", "Fantasy Menus", "ICON_FantasyMenus_{}_Clean"),
    "fs": ("INTERFACE - Fantasy Screens Add-On", "Fantasy Screens Add-On", "ICON_FantasyScreens_{}_Clean"),
    "dm": ("INTERFACE - Dark Fantasy Menus", "Dark Fantasy Menus", "ICON_DarkFantasyMenus_{}_Clean"),
}

# name: (pack, file, licence file, title, copyright line where the text beside the font is not its own)
FONTS: dict[str, tuple[str, str, str, str, str]] = {
    "oxanium": ("mil", "Oxanium-Medium.ttf", "Oxanium/OFL.txt", "Oxanium", ""),
    "oxanium-bold": ("mil", "Oxanium-Bold.ttf", "Oxanium/OFL.txt", "Oxanium", ""),
    # The text beside Exo 2 names Orbitron. Who made Exo 2, and that it has the same licence, stands in the font itself.
    "exo": ("sm", "Exo2.0-Regular.otf", "exo-2-0/OFL.txt", "Exo 2.0",
            "Copyright (c) 2013, Natanael Gama (www.ndiscovered.com), with Reserved Font Name Exo."),
    "exo-bold": ("sm", "Exo2.0-SemiBold.otf", "exo-2-0/OFL.txt", "Exo 2.0",
                 "Copyright (c) 2013, Natanael Gama (www.ndiscovered.com), with Reserved Font Name Exo."),
    "quantico-bold": ("sm", "Quantico-Bold.ttf", "Quantico/OFL.txt", "Quantico", ""),
    "alegreya": ("fm", "AlegreyaSans-Medium.ttf", "Alegreya Sans/OFL.txt", "Alegreya Sans", ""),
    "museum-bold": ("fm", "LTMuseum-Bold.ttf", "LT Museum/OFL.txt", "LT Museum", ""),
}

# A part: "back" = what the panel colour fills ("" = made from the frame), "frame" = the rim (None = none),
#   scale = design pixels for one pixel of the pack's file, room = free space up and down, left and right,
#   smooth = how much two neighbouring lines may differ where the picture is stretched (painted art needs more),
#   opacity of the back. A part of one picture has only "art"; "box" = how big it is in its square of 48 design pixels.
_FLAT = {"smooth": 8}
_OLD_WORLD = ("fw", "df", "fs", "fm", "dm")
# "painted_items" = the packs whose coloured things fit the look; "instead" = plain words that mean something else here
_PAINTED = {"smooth": 60}
_MIL, _SF, _SM, _MM = "mil:SPR_HUD_MilitaryCombat_", "sf:SPR_HUD_SciFi_", "sm:SPR_SciFiMenus_", "mm:SPR_ModernMenus_"
_FW, _DF, _FM, _DM = "fw:SPR_FantasyWarrior_", "df:SPR_DarkFantasy_", "fm:SPR_FantasyMenus_", "dm:SPR_DarkFantasyMenus_"
_RING = {"art": _MIL + "Reticle_Ring_Medium_02", "box": 44}
_DOT = {"art": _MIL + "Reticle_Dot_Medium_01", "box": 7}
_CUT_KEY = {"art": "own:cut", "scale": .16}
_ROUND_KEY = {"art": "own:round", "scale": .11}

THEMES: dict[str, dict] = {
    "military-combat": {
        "name": "Military Combat", "about": "Steel plates with a cut corner, six-sided slots, flat signs. For armies and modern war.",
        "packs": ["mil", "sf", "sm", "apo", "mm"], "fonts": ("oxanium", "oxanium-bold"), "painted_items": (),
        "style": {"shape": "hex", "bar": "slant", "caps": True, "spacing": 1.5},
        "colors": {"panel": "#11171d", "line": "#5a6a7a", "text": "#d0d4d8", "muted": "#9aa5b0", "accent": "#5b93ee",
                   "good": "#58d68d", "warn": "#f0803c", "bad": "#f2685a"},
        "parts": {
            "panel": {"back": "", "frame": _MIL + "Frame_DogEar_03_Thin", "scale": .5, "room": (14, 20), "opacity": .86, **_FLAT},
            "ability": {"back": _MIL + "Circle_Medium_01_Clean", "frame": _MIL + "Dial_Medium_01_Clean", "opacity": .85},
            "slot": {"back": _MIL + "Background_Octagon_03", "frame": _MIL + "Frame_Octagon_01", "scale": .4, "opacity": .82, **_FLAT},
            "button": {"back": _MIL + "Background_Octagon_03", "frame": _MIL + "Frame_Octagon_01", "scale": .5, "opacity": .94, **_FLAT},
            "key": _CUT_KEY, "header": {"art": _MIL + "Header_Techy_03", "scale": .5, **_FLAT},
            "me": {"art": _MIL + "Map_Player_01_Clean"}, "pointer": {"art": _MIL + "Arrow_02_Clean"},
            "reticle_cross": {"art": _MM + "Cursor_Crosshair_02", "box": 40}, "reticle_dot": _DOT, "reticle_circle": _RING},
        "words": {4: r"military|army|armies|tanks?|infantry|warfare|world war|ww2|wwii|trench(es)?|special forces|battalion|warzone",
                  3: r"soldiers?|troops?|artillery|air ?strikes?|helicopters?|drones?|missiles?|navy|naval|submarines?|warships?|fighter jets?|snipers?|"
                     r"commandos?|modern combat|mercenar(y|ies)|battle royale|war",
                  2: r"commander|squads?|guns?|rifles?|bunkers?|tactical|convoy|platoon|swat|police|heist|spy|stealth|hostages?|terrorists?|rts|shooter",
                  1: r"battle|enemy units?|units?|strategy|battlefield"},
    },
    "sci-fi-soldier": {
        "name": "Sci-Fi Soldier", "about": "Sharp white lines on dark glass, six-sided slots. For space marines and laser guns.",
        "packs": ["sf", "sm", "mil", "mm", "apo"], "fonts": ("exo", "exo-bold"), "painted_items": (),
        "style": {"shape": "hex", "bar": "slant", "caps": True, "spacing": 1.0},
        "colors": {"panel": "#0b141c", "line": "#4d7186", "text": "#dcebf2", "muted": "#93abb8", "accent": "#3fc1e8",
                   "good": "#5fdc9a", "warn": "#f5a13d", "bad": "#ff6b62"},
        "parts": {
            "panel": {"back": _SF + "Box_Corners_A", "frame": _SF + "Frame_Corners_A", "scale": .28, "room": (14, 20), "opacity": .86, **_FLAT},
            "ability": {"back": "", "frame": _SF + "DialHex_Med_Clean", "opacity": .85},
            "slot": {"back": _SF + "Box_Octagon", "frame": _SF + "Frame_Octagon", "scale": .26, "opacity": .82, **_FLAT},
            "button": {"back": "", "frame": _SF + "Frame_Corners_B", "scale": .26, "opacity": .94, **_FLAT},
            "key": _CUT_KEY,
            "me": {"art": _MIL + "Map_Player_01_Clean"}, "pointer": {"art": _SF + "Arrow_NextPage"},
            "reticle_cross": {"art": _SM + "Cursor_Crosshair_01", "box": 38}, "reticle_dot": _DOT, "reticle_circle": {"art": _SF + "Reticle_Dial_Med", "box": 44}},
        "words": {4: r"space marines?|laser (guns?|rifles?)|plasma|mechs?|power armou?r|alien invasion|sci-?fi shooter|exosuit|cyborg soldiers?",
                  3: r"sci-?fi|science fiction|aliens?|lasers?|futuristic|cyber\w*|space ?ships?|spacecraft|androids?|space station",
                  2: r"space|robots?|planets?|shooter|future|galaxy|neon", 1: r"guns?|weapons?|fps|soldiers?"},
    },
    "sci-fi-menus": {
        "name": "Sci-Fi Command", "about": "Big cut corners and thin lines. For space strategy, ships, colonies and neon cities.",
        "packs": ["sm", "sf", "mil", "mm", "apo"], "fonts": ("exo", "exo-bold"), "painted_items": (),
        "style": {"shape": "round", "bar": "flat", "caps": True, "spacing": 1.2},
        "colors": {"panel": "#0f1222", "line": "#5a6294", "text": "#e2e4f5", "muted": "#9ea3c4", "accent": "#8b8cf7",
                   "good": "#4fd8b0", "warn": "#f7a64a", "bad": "#ff6f86"},
        "parts": {
            "panel": {"back": _SM + "Menu_Box_Small_01", "frame": _SM + "Menu_Box_Small_02", "scale": .28, "room": (14, 20), "opacity": .86, **_FLAT},
            "ability": {"back": "", "frame": _SM + "Ring_Small_10", "opacity": .85},
            "slot": {"back": "", "frame": _SM + "Menu_Item_Selected_20", "scale": .3, "opacity": .82, **_FLAT},
            "button": {"back": _SM + "Menu_Box_Small_01", "frame": _SM + "Menu_Box_Small_02", "scale": .2, "opacity": .94, **_FLAT},
            "key": _CUT_KEY,
            "me": {"art": _MIL + "Map_Player_01_Clean"}, "pointer": {"art": _SF + "Arrow_NextPage"},
            "reticle_cross": {"art": _SM + "Cursor_Crosshair_02", "box": 38}, "reticle_dot": _DOT, "reticle_circle": {"art": _SF + "Reticle_Dial_Med", "box": 44}},
        "words": {4: r"space (strategy|station|colony|trading|sim\w*|exploration)|star ?ships?|cyberpunk|galaxy|galactic|star systems?|terraform\w*|hack(er|ing)|interstellar",
                  3: r"space|planets?|space ?ships?|futuristic|androids?|robots?|colony|colonies|orbit\w*|neon|asteroids?|satellites?",
                  2: r"sci-?fi|science fiction|future|factor(y|ies)|automat\w+|reactors?|artificial intelligence|cyber\w*|computers?|laborator(y|ies)", 1: r"aliens?|technology|energy"},
    },
    "apocalypse": {
        "name": "Apocalypse", "about": "Worn, chipped lines and yellowed letters. For zombies, wastelands, hard survival and the wild west.",
        "packs": ["apo", "mil", "sf", "sm", "mm"], "fonts": ("oxanium", "quantico-bold"), "painted_items": ("apo", "mil", "fw"),
        "style": {"shape": "round", "bar": "flat", "caps": True, "spacing": 1.0},
        "colors": {"panel": "#17140f", "line": "#857355", "text": "#e2d8c4", "muted": "#ada28d", "accent": "#e3aa35",
                   "good": "#97c462", "warn": "#ec8b42", "bad": "#f26d57"},
        "parts": {
            "panel": {"back": "", "frame": "apo:SPR_HUD_Frame_Border_Grunge_Med", "scale": .3, "room": (13, 18), "opacity": .87, "smooth": 12},
            "ability": {"back": "", "frame": "apo:SPR_HUD_DialRing_Med", "opacity": .85},
            "slot": {"back": "", "frame": "apo:SPR_HUD_Frame_Border_Grunge_Med", "scale": .3, "opacity": .84, "smooth": 12},
            "button": {"back": "", "frame": "apo:SPR_HUD_Frame_Border_Grunge_Med_Simple", "scale": .26, "opacity": .94, **_FLAT},
            "key": _CUT_KEY,
            "me": {"art": "apo:ICON_Map_HUD_Player_Grunge"}, "pointer": {"art": "apo:SPR_HUD_Arrow_NextPage"},
            "reticle_dot": _DOT, "reticle_circle": {"art": "apo:SPR_HUD_Reticle_Circle_Med", "box": 44}},
        "words": {4: r"zombies?|apocalyp\w+|post-?apocalyp\w+|wasteland|undead outbreak|nuclear (war|winter)|fallout|end of the world|wild west|westerns?|cowboys?|outlaws?",
                  3: r"scaveng\w+|surviv(e|al|ors?|ing)|infected|mutants?|radiation|ruined (city|world)|pandemic|outbreak|raiders?",
                  2: r"surviv\w+|survival|bunker|rust\w*|hunger|thirst|shelter|abandoned|stranded|shipwreck\w*|frozen|freez\w+|starv\w+",
                  1: r"crafting|scarce|supplies|barricades?|wolves|scraps?"},
    },
    "fantasy-warrior": {
        "name": "Fantasy Warrior", "about": "Golden frames and warm letters. For heroes, castles and quests.",
        "packs": ["fw", "df", "fs", "fm", "mm", "mil"], "fonts": ("alegreya", "museum-bold"), "painted_items": _OLD_WORLD, "instead": {"target": "objective", "goal": "objective"},
        "style": {"shape": "round", "bar": "flat", "caps": False, "spacing": 0.4},
        "colors": {"panel": "#1d1410", "line": "#b48c4a", "text": "#f3e8d2", "muted": "#c2b295", "accent": "#ecbc52",
                   "good": "#92cc6b", "warn": "#f09440", "bad": "#f36f5a"},
        "parts": {
            "panel": {"back": "", "frame": _FW + "Frame_Box21_Variant01", "scale": .24, "room": (13, 18), "opacity": .88, **_PAINTED},
            "ability": {"back": "", "frame": _FW + "Ring_Small03_Variant01", "opacity": .9},
            "slot": {"back": "", "frame": _FW + "Frame_Box_Small02", "scale": .3, "opacity": .88, **_PAINTED},
            "button": {"back": "", "frame": _FW + "Frame_Box22_Variant01", "scale": .19, "opacity": .95, **_PAINTED},
            "key": _ROUND_KEY,
            "me": {"art": "fw:SPR_HUD_FantasyWarrior_Map_Player_Clean"}, "pointer": {"art": "fw:SPR_HUD_FantasyWarrior_Arrow02"},
            "reticle_cross": {"art": _DF + "Crosshair_02", "box": 42}, "reticle_dot": {"art": "fw:SPR_HUD_FantasyWarrior_Reticle_Dot01", "box": 7},
            "reticle_circle": {"art": "fw:SPR_HUD_FantasyWarrior_Reticle_Ring01_Med", "box": 44}},
        "words": {4: r"knights?|vikings?|barbarians?|medieval|sword and sorcery|gladiators?|pirates?|samurai|heroic fantasy",
                  3: r"fantasy|swords?|castles?|dragons?|orcs?|goblins?|dwar(f|ves)|kingdoms?|warriors?|bow and arrow|action rpg|rpg|role-?playing",
                  2: r"quests?|heroe?s?|adventurers?|treasure|dungeons?|legends?|ancient|arena|taverns?|villages?|gold", 1: r"adventure|magic|monsters?|temples?"},
    },
    "fantasy-menus": {
        "name": "Fantasy Court", "about": "Fine gold lines on deep blue. For magic, legends and elegant worlds.",
        "packs": ["fm", "fs", "fw", "df", "mm", "mil"], "fonts": ("alegreya", "museum-bold"), "painted_items": _OLD_WORLD, "instead": {"target": "objective", "goal": "objective"},
        "style": {"shape": "round", "bar": "round", "caps": False, "spacing": 0.6},
        "colors": {"panel": "#12182a", "line": "#c4a25a", "text": "#f2ecdd", "muted": "#b4b3b4", "accent": "#7fb6f5",
                   "good": "#7fd394", "warn": "#f2a650", "bad": "#f47872"},
        "parts": {
            "panel": {"back": "", "frame": _FM + "Frame_Box_Medium_03", "scale": .26, "room": (14, 18), "opacity": .88, **_PAINTED},
            "ability": {"back": "", "frame": _FM + "Frame_Circle_01", "opacity": .9},
            "slot": {"back": "", "frame": _FM + "Menu_Button_15_Frame", "scale": .3, "opacity": .88, **_PAINTED},
            "button": {"back": "", "frame": _FM + "Frame_Box_Medium_04", "scale": .14, "opacity": .95, **_PAINTED},
            "key": _ROUND_KEY,
            "me": {"art": "fw:SPR_HUD_FantasyWarrior_Map_Player_Clean"}, "pointer": {"art": "fw:SPR_HUD_FantasyWarrior_Arrow02"},
            "reticle_cross": {"art": _DF + "Crosshair_01", "box": 40}, "reticle_dot": {"art": "fw:SPR_HUD_FantasyWarrior_Reticle_Dot01", "box": 7},
            "reticle_circle": {"art": "fw:SPR_HUD_FantasyWarrior_Reticle_Ring01_Med", "box": 44}},
        "words": {4: r"fair(y|ies)( ?tales?)?|wizards?|witch(es)?|sorcer\w+|mages?|enchanted|spell ?book|princess(es)?|mytholog\w+|greek gods?|elves|chess",
                  3: r"magic(al)?|spells?|royal|palace|court|unicorns?|crystals?|card game|board game|potions?|alchem\w+",
                  2: r"fantasy|kingdoms?|elegant|mystic\w*|legends?|ancient|stars|ballet|opera", 1: r"dream\w*|story|puzzles?|adventure"},
    },
    "fantasy-screens": {
        "name": "Cosy Village", "about": "Soft round plates in cream and brown. For farms, villages, cooking and animals.",
        "packs": ["fs", "fw", "mm", "df", "mil", "apo"], "fonts": ("alegreya", "museum-bold"), "painted_items": _OLD_WORLD, "instead": {"target": "todo", "goal": "todo", "axe": "wood_axe"},
        "style": {"shape": "round", "bar": "round", "caps": False, "spacing": 0.2},
        "colors": {"panel": "#f6ead0", "line": "#a67c4e", "text": "#46301d", "muted": "#6f563b", "accent": "#a8501c",
                   "good": "#39702b", "warn": "#9c5208", "bad": "#b2332a"},
        "parts": {
            "panel": {"back": "fs:SPR_FantasyScreens_Box_Rounded_Large_01", "frame": "outline", "line": 9, "scale": .16, "room": (13, 20), "opacity": .96, **_FLAT},
            "ability": {"back": "own:circle", "frame": "outline", "line": 11, "opacity": .96},
            "slot": {"back": "fs:SPR_FantasyScreens_Box_Rounded_Large_01", "frame": "outline", "line": 11, "scale": .12, "opacity": .96, **_FLAT},
            "button": {"back": "fs:SPR_FantasyScreens_Box_Rounded_Large_01", "frame": "outline", "line": 10, "scale": .15, "opacity": .98, **_FLAT},
            "key": _ROUND_KEY,
            "me": {"art": _MIL + "Map_Player_01_Clean"}, "pointer": {"art": _MM + "Menu_Arrow_05_Clean"},
            "reticle_dot": _DOT, "reticle_circle": _RING},
        "words": {4: r"farm(s|ing|er|ers)?|cos(y|ier)|coz(y|ier)|garden(s|ing)?|baker(y|ies)|cook(ing)?|stardew|harvest\w*|crops?|village life|pets?",
                  3: r"relax\w*|cute|wholesome|gentle|calm|animals?|fishing|orchards?|flowers?|caf[eé]|restaurant|cows?|chickens?|sheep|homestead",
                  2: r"villages?|seasons?|neighbou?rs?|friendly|peaceful|market|decorat\w+|children|picnic", 1: r"shops?|craft\w*|collect\w*|story|forest|warm|island"},
    },
    "dark-fantasy": {
        "name": "Dark Fantasy", "about": "Thin dark metal with thorns in the corners, pale letters. For dungeons, demons and hard fights.",
        "packs": ["df", "fw", "dm", "fs", "mil", "mm"], "fonts": ("alegreya", "museum-bold"), "painted_items": _OLD_WORLD, "instead": {"target": "objective", "goal": "objective"},
        "style": {"shape": "round", "bar": "flat", "caps": False, "spacing": 0.6},
        "colors": {"panel": "#131016", "line": "#7a6f7e", "text": "#e2dad4", "muted": "#a99fa6", "accent": "#d3aa66",
                   "good": "#8dbd72", "warn": "#e88f48", "bad": "#f0675d"},
        "parts": {
            "panel": {"back": "", "frame": _DF + "Frame_Box_Medium_19", "scale": .3, "room": (14, 19), "opacity": .88, **_PAINTED},
            "ability": {"back": "", "frame": _DF + "Ring_Small_12_Variant_01", "opacity": .9},
            "slot": {"back": "", "frame": _DF + "Frame_Box_Small_02", "scale": .27, "opacity": .88, **_PAINTED},
            "button": {"back": "", "frame": _DF + "Frame_Box_Medium_23_Variant_01", "scale": .19, "opacity": .95, **_PAINTED},
            "key": _ROUND_KEY,
            "me": {"art": "fw:SPR_HUD_FantasyWarrior_Map_Player_Clean"}, "pointer": {"art": "df:SPR_HUD_DarkFantasy_Arrow_Small_01_Clean"},
            "reticle_cross": {"art": _DF + "Crosshair_02", "box": 42}, "reticle_dot": {"art": "fw:SPR_HUD_FantasyWarrior_Reticle_Dot01", "box": 7},
            "reticle_circle": {"art": "fw:SPR_HUD_FantasyWarrior_Reticle_Ring01_Med", "box": 44}},
        "words": {4: r"dark fantasy|souls-?like|dark souls|grim\w*|demons?|necromanc\w+|skeletons?|crypts?|undead|cursed|hell",
                  3: r"dungeons?|gothic|bloody?|dark (castle|kingdom|forest|world)|doom|evil|bosse?s|corrupt\w+|inquisition|plague",
                  2: r"swords?|fantasy|rpg|role-?playing|hack and slash|roguelike|roguelite|ruins|monsters?|knights?", 1: r"dark|magic|caves?|danger\w*"},
    },
    "dark-fantasy-menus": {
        "name": "Gothic Horror", "about": "Spiked iron frames, cold pale letters. For haunted houses, vampires and nightmares.",
        "packs": ["dm", "df", "fw", "fs", "mil", "mm"], "fonts": ("alegreya", "museum-bold"), "painted_items": _OLD_WORLD, "instead": {"target": "objective", "goal": "objective"},
        "style": {"shape": "round", "bar": "flat", "caps": False, "spacing": 0.8},
        "colors": {"panel": "#100d11", "line": "#6a5f68", "text": "#ddd5d6", "muted": "#a0969d", "accent": "#c39bd9",
                   "good": "#8fb57a", "warn": "#dc9250", "bad": "#ec6660"},
        "parts": {
            "panel": {"back": "", "frame": _DM + "Frame_Box_Large_01", "scale": .15, "room": (14, 18), "opacity": .88, **_PAINTED},
            "ability": {"back": "", "frame": _DM + "Frame_Ring_01", "opacity": .9},
            "slot": {"back": "", "frame": _DF + "Frame_Box_Small_02", "scale": .27, "opacity": .88, **_PAINTED},
            "button": {"back": "", "frame": _DF + "Frame_Box_Medium_19", "scale": .2, "opacity": .95, **_PAINTED},
            "key": _ROUND_KEY,
            "me": {"art": "fw:SPR_HUD_FantasyWarrior_Map_Player_Clean"}, "pointer": {"art": "df:SPR_HUD_DarkFantasy_Arrow_Small_01_Clean"},
            "reticle_dot": {"art": "fw:SPR_HUD_FantasyWarrior_Reticle_Dot01", "box": 6},
            "reticle_circle": {"art": "fw:SPR_HUD_FantasyWarrior_Reticle_Ring01_Med", "box": 44}},
        "words": {4: r"horror|haunt\w*|vampires?|nightmares?|asylum|lovecraft\w*|ghosts?|paranormal|exorcis\w+|creepy|seance",
                  3: r"scary|fear|frighten\w*|terror|terrifying|sanity|mansion|graveyard|cemetery|werewol(f|ves)|occult|witch hunt",
                  2: r"flashlight|dread|gothic|darkness|hide|hiding|night|tense|eerie", 1: r"dark|monsters?|old house|escape"},
    },
    "modern-menus": {
        "name": "Modern Play", "about": "Clean soft corners, bright and friendly. For races, sport, puzzles, cities and party games.",
        "packs": ["mm", "mil", "sm", "sf", "fs", "apo"], "fonts": ("exo", "exo-bold"), "painted_items": (),
        "style": {"shape": "round", "bar": "round", "caps": True, "spacing": 0.8},
        "colors": {"panel": "#141a2b", "line": "#64719a", "text": "#f1f4fb", "muted": "#a9b3cb", "accent": "#ffc53d",
                   "good": "#5ddb8b", "warn": "#ff9a4a", "bad": "#ff7170"},
        "parts": {
            "panel": {"back": _MM + "Menu_Box_Small_02", "frame": _MM + "Menu_Frame_Box_Small_01", "scale": .22, "room": (13, 20), "opacity": .88, **_FLAT},
            "ability": {"back": "", "frame": _MM + "Menu_Ring_Small_01", "opacity": .88},
            "slot": {"back": "", "frame": _MM + "Menu_Frame_Box_Small_03", "scale": .24, "opacity": .85, **_FLAT},
            "button": {"back": _MM + "Menu_Box_Small_02", "frame": _MM + "Menu_Frame_Box_Small_01", "scale": .2, "opacity": .96, **_FLAT},
            "key": _ROUND_KEY,
            "me": {"art": _MIL + "Map_Player_01_Clean"}, "pointer": {"art": _MM + "Menu_Arrow_01_Clean"},
            "reticle_cross": {"art": _MM + "Cursor_Crosshair_01", "box": 28}, "reticle_dot": _DOT, "reticle_circle": _RING},
        "words": {4: r"rac(e|es|ing|ers?)|cars?|driv(e|ing|ers?)|football|soccer|golf|tennis|basketball|platformer|match-?(3|three)|party game|arcade|skat(e|ing|eboard\w*)|kart\w*|tycoon",
                  3: r"puzzles?|sports?|city builder|cit(y|ies)|casual|kids|laps?|blocks?|jump(ing)?|levels?|taxi|motorbikes?|bikes?|balls?|parkour|music|dance",
                  2: r"funny?|colou?rful|cartoon\w*|friends|score|time trial|delivery|trains?|airport|hotel|hospital|theme park|minigames?|toys?", 1: r"moves|modern|bright|build\w*"},
    },
    "neutral": {
        "name": "Clean", "about": "Plain dark plates and simple signs, drawn by DEX itself. Fits everything.",
        "packs": ["mil", "mm", "sm", "sf", "fw", "df"], "fonts": ("exo", "exo-bold"), "painted_items": (),
        "style": {"shape": "round", "bar": "round", "caps": False, "spacing": 0.3},
        "colors": {"panel": "#14181d", "line": "#5c6874", "text": "#e6eaee", "muted": "#a4afb9", "accent": "#62a8f2",
                   "good": "#62d38f", "warn": "#f2963f", "bad": "#f4736a"},
        "parts": {
            "panel": {"back": "own:round", "frame": "outline", "line": 5, "scale": .3, "room": (14, 20), "opacity": .84, **_FLAT},
            "ability": {"back": "own:circle", "frame": "outline", "line": 9, "opacity": .88},
            "slot": {"back": "own:round", "frame": "outline", "line": 7, "scale": .24, "opacity": .85, **_FLAT},
            "button": {"back": "own:round", "frame": "outline", "line": 6, "scale": .26, "opacity": .95, **_FLAT},
            "key": _ROUND_KEY, "me": {"art": "own:me"}, "pointer": {"art": "own:play"}},
        "words": {},
    },
}

# plain name | white signs, best first | painted pictures (for things in a bag) | other words for the same
ICONS = """
heart | mil:Status_Health_01 fw:Status_Health01 df:Status_Health_01 mm:Health_01 own:heart | | health, hp, life, lives, vitality, love, affection, friendship, happiness, vital, hit point, health point, wellbeing
healing | mil:Map_Healing_01 fw:Map_Healing01 df:Map_Healing_01 own:healing | | heal, medic, medical, first aid, hospital, regeneration, regen, cure, doctor, infirmary, revive, health station, nurse
medkit | mil:Inventory_Healing_02 sf:Inventory_Healing apo:Inventory_Healing own:healing | mil:ICON_SM_Prop_MedicalBox_01_BattleRoyale apo:ICON_SM_Item_HealthKit_01 | medikit, med kit, health kit, health pack, medpack, first aid kit
syringe | mil:Inventory_Healing_01 own:healing | mil:ICON_SM_Prop_Needle_01_BattleRoyale | stim, stimpack, injection, adrenaline, medicine, antidote, vaccine, serum
pills | own:pills | mil:ICON_SM_Prop_Pills_01_BattleRoyale apo:ICON_SM_Item_Pills_01 | pill, vitamin, painkiller
bandage | own:bandage | mil:ICON_SM_Prop_Bandage_01_BattleRoyale | gauze, bandages
pulse | mil:Stat_Health_02 own:pulse | | heartbeat, heart rate, ecg, vital sign, stress
shield | mil:Status_Defense_01 fw:Status_Defense01 df:Status_Defense_01 own:shield | | defense, defence, protection, block, guard, barrier, protect, ward, force field, forcefield, defend, hull, hull integrity, shield wall, shield generator
shield_up | mil:Status_DefenseUp_01 fw:Status_DefenseUp01 df:Status_DefenseUp_01 own:shield | | reinforce, fortify, armor up
shield_broken | mil:Status_DefenseBroken_01 fw:Status_DefenseBroken01 df:Status_DefenseBroken_01 own:shield | | broken shield, vulnerable, armor break
armor | mil:Inventory_Armor_01 df:Inventory_Armor_01 fw:Inventory_Armor01 own:armor | apo:ICON_SM_PickUp_Armor_01 | armour, vest, body armor, chestplate, kevlar, armor plate, cuirass
helmet | mil:Inventory_Helmets_01 df:Inventory_Helmets_01 fw:Inventory_Helmets01 sf:Inventory_Helmets own:helmet | | helm, headgear
gloves | df:Inventory_Gauntlets_01 own:hand | | gauntlet, gauntlets, glove
belt | df:Inventory_Belt_01 | |
necklace | df:Inventory_Necklaces_01 fw:Inventory_Necklaces01 | fw:ICON_SM_Item_Necklace_Flat_01 | amulet, pendant, talisman
ring | df:Inventory_Rings_01 fw:Inventory_Rings01 | fw:ICON_SM_Item_Ring_01 | jewelry
lightning | mil:Map_Lightning_01 fw:Map_Lightning01 df:Map_Lightning_01 sm:Menu_LightningBolt_01 mm:Lightning_01 own:lightning | | bolt, energy, power, electricity, electric, thunder, shock, lightning bolt, emp, jam, jammer, voltage, charge, overcharge, thunderbolt, zap, storm
battery | own:battery | sf:ICON_SM_Prop_Battery_01_SciFiSpace apo:ICON_SM_Item_Battery_01 | power cell, batteries, accumulator, energy cell, fuel cell, cell
run | mil:Stat_Speed_01 fw:Stat_Speed01 df:Stat_Speed_01 own:run | | stamina, sprint, running, endurance, dash, dodge, walk, movement, evade, jog, runner, agility, escape, flee, dodge roll, barrel roll, combat roll
boot | mil:Stat_Speed_02 df:Inventory_Boot_01 fw:Stat_Speed02 own:boot | apo:ICON_SM_Prop_Shoes_01 | boots, shoe, shoes, footwear, jump
footsteps | own:footsteps | | step, steps, footprint, footprints, footstep, tracks, foot, feet
boost | mil:Status_SpeedUp_01 fw:Status_SpeedUp01 df:Status_SpeedUp_01 own:boost | | speed, speed up, haste, nitro, turbo, afterburner, thrust, accelerate, fast, faster, rush, thruster, booster, swift, overdrive, warp drive, hyperdrive, warp speed, thrusters
up | mil:Status_Up_01 fw:Status_Up01 df:Status_Up_01 own:up | | upgrade, promote, promotion, buff, improve, increase, rank up
down | mil:Status_Down_01 fw:Status_Down01 df:Status_Down_01 own:down | | downgrade, debuff, decrease, slow, weaken
strength | mil:Stat_Strength_03 fw:Stat_Strength03 df:Stat_Strength_03 | | muscle, arm, strong, might, brawn
fist | mil:Stat_Strength_02 fw:Stat_Strength02 df:Stat_Strength_02 | | punch, unarmed, melee attack, smash
weight | mil:Status_Encumbered_01 fw:Status_Encumbered01 df:Status_Encumbered_01 | | heavy, load weight, burden, cargo weight, encumbered
brain | mil:Stat_Mind_01 fw:Stat_Mind01 df:Stat_Mind_01 own:brain | | mind, sanity, intelligence, focus, psyche, morale, mental, think, knowledge, concentration, research, wit
luck | mil:Stat_Luck_01 fw:Stat_Luck01 df:Stat_Luck_01 | | clover, lucky, fortune
dice | mil:Stat_Luck_02 fs:Character_Randomize_01 | | die, random, chance, roll, gamble, randomize
bullseye | mil:Stat_Accuracy_01 fw:Stat_Accuracy01 df:Stat_Accuracy_01 own:target | | accuracy, precision, aim training, archery
percent | mil:Stat_Percentage_01 fw:Stat_Percentage01 df:Stat_Percentage_01 | | percentage, ratio, discount, completion
experience | mil:Status_XP_01 fw:Status_XP01 df:Status_XP_01 own:star | | xp, exp, experience point, level, skill point
critical | mil:Status_Critical_01 df:Status_Critical_02 own:explosion | | burst, impact, combo, critical hit, crit, hit, multiplier, blast, stun, stunned, daze, dazed, knockout
drop | mil:Status_Bleeding_01 fw:Status_Bleeding01 df:Status_Bleeding_01 own:drop | | water, blood, bleeding, bleed, water drop, hydration, moisture, liquid, oil, droplet
wet | mil:Status_Wet_01 fw:Status_Wet01 df:Status_Wet_01 own:drop | | splash, humidity, wetness, soaked, irrigation, swim, drops
fire | mil:Status_Burning_01 fw:Element_Fire01 df:Element_Fire_01 own:fire | | flame, flames, burn, burning, fireball, heat, hot, campfire, incendiary, ignite, inferno, napalm, flamethrower, wildfire, bonfire
cold | mil:Status_Cold_01 fw:Status_Cold01 df:Status_Cold_01 own:snow | | snow, ice, snowflake, freeze, frost, winter, frozen, frostbite, blizzard, freezing, chill, cooling
poison | mil:Status_Poisoned_01 fw:Status_Poisoned01 df:Status_Poisoned_01 own:skull | | toxic, venom, poisoned, toxin, acid, plague, poison gas
skull | mil:Map_Skull_01 fw:Map_Skull01 df:Map_Skull_01 own:skull | df:ICON_SM_Prop_Skull_01_DarkFantasy | death, dead, enemy, kill, hostile, foe, enemies, killed, deadly, game over, casualty, defeated, defeat, threat, lethal, fatality, body count
radiation | apo:Map_Radiation sf:Map_Radiation own:danger | | radioactive, nuclear, nuke, rads, fallout, reactor, power core
biohazard | apo:Map_Biohazard sf:Map_Biohazard own:danger | | infection, virus, contamination, disease, infected, hazard, sickness, mutation, corruption
oxygen | sf:Map_Oxygen own:oxygen | sf:ICON_SM_Prop_Oxygen_Tank_SciFiSpace | air, o2, oxygen tank, air tank, air supply, breathing
lungs | own:lungs | | breath, breathe, lung
food | mil:Status_Hunger_01 fw:Status_Hunger01 df:Status_Hunger_01 own:food | mil:ICON_SM_Item_Meal_Pack_01_Military | hunger, eat, meal, hungry, ration, rations, restaurant, dinner, lunch, cook, cooking, provisions, satiety, dish, recipe, kitchen
meat | fw:Inventory_Food01 df:Inventory_Food_01 own:meat | df:ICON_SM_Prop_Goblin_Meat_01_Dungeon | drumstick, steak, ham, raw meat, cooked meat
drink | mil:Status_Thirst_01 fw:Status_Thirst01 df:Status_Thirst_01 own:drink | apo:ICON_SM_Item_Canteen_01 | thirst, thirsty, beverage, cup, glass, canteen, water bottle, bottle, juice, soda
rum | own:bottle | | rum bottle, wine, wine bottle, grog, whiskey, booze
window | own:window | | windows, window pane, shop window
boards | own:boards | | board, boarded window, wooden boards, nailed boards
angry | own:angry | | anger, angry face, angry guest, angry guests, furious, mad, upset, rage, unhappy, annoyed
beer | fw:Map_Tavern01 df:Map_Tavern_01 own:drink | df:ICON_SM_Prop_Mug_Beer_01_DarkFantasy fw:ICON_SM_Item_Mug_Tankard_01 | tavern, ale, mug, inn, tankard, pub, mead
timer | mil:Status_Time02 mm:Timer_01 own:clock | | time, stopwatch, countdown, time left, lap time, duration, remaining time
clock | own:clock | | hour, hours, day time, daytime, watch, minute, schedule, alarm clock
hourglass | mil:Status_Time_01 fw:Status_Time01 df:Status_Time_01 own:hourglass | | wait, waiting, cooldown, sand timer, slow time
calendar | own:calendar | | day, days, date, season, week, month, year, today
sun | own:sun | | day light, daylight, sunlight, sunny, summer, morning, noon, solar, brightness, weather, light
moon | own:moon | | night, nighttime, moonlight, midnight, evening, lunar
cloud | own:cloud | | clouds, overcast, fog, mist, cloudy
rain | own:rain | | rainy, rainfall, shower
wind | own:wind fw:Element_Air01 df:Element_Air_01 |  | breeze, gust, tornado, whirlwind, hurricane, airflow, element air
thermometer | own:thermometer | | temperature, degrees, body heat, warmth, climate, celsius, fever, overheat, overheating, engine temperature, engine heat, coolant
eye | df:Status_Cursed_02 fw:Status_Cursed02 dm:Eye_01 own:eye | fw:ICON_SM_Item_Eye_01 | vision, view, see, visibility, look, sight, detection, reveal, watch over, visible, awareness, observe, inspect, spot, detected, perception, night vision, seen
hidden | df:Status_Blinded_01 own:eye | | hide, invisible, blind, unseen, cloak, camouflage, blinded, invisibility, undetected
hood | df:Status_Stealthy_01 own:person | | stealth, thief, sneak, assassin, rogue, crouch, sneaking, disguise, shadow
sound | own:sound mm:Sound_01_On |  | noise, volume, loud, audio, speaker, horn, siren, scream, loudness, sfx, effects volume, honk, noise level
mute | mm:Sound_01_Off sm:Menu_Sound_Off_01 | | silent, silence, quiet, sound off
music | mm:Music_On_01 sm:Menu_Music_On_01 own:music | | song, melody, rhythm, tune, music volume, beat
ear | own:ear | | hearing, listen, hear
person | mil:Map_Player_01 sm:Menu_Solo_01 own:person | | player, human, character, survivor, villager, citizen, worker, npc, civilian, farmer, driver, me, hostage, man, woman, user, profile, hero, passenger, visitor, guest, customer, pilot, crew member, solo, avatar, neighbor, neighbour, population, colonist, spy, prisoner
people | sm:Menu_Multiplayer_01 own:people | | crew, team, squad, group, party, crowd, villagers, survivors, allies, ally, workers, civilians, citizens, multiplayer, passengers, colonists, players, friends, friend, army, troop, troops, hostages, customers, companion, faction, guild, reinforcements, escort, platoon, humans, colony, society
soldier | own:soldier | | infantry, infantryman, trooper, marine, guardsman, rifleman, commando, fighter, sniper unit, warrior, infantry squad, riflemen, soldiers, sentry, squad leader, recruit, paratrooper, militia
robot | own:robot sm:Factions_Robots_01 | sf:ICON_SM_Prop_Robot_Part_01_SciFiCyberCity | mech, android, bot, cyborg, automaton, machine, droid, golem, walker
alien | sm:Factions_Aliens_01 own:monster | | aliens, extraterrestrial, martian, xeno
monster | df:Map_Monster_01 fw:Map_Monster01 own:monster | | boss, demon, creature, beast, devil, zombie, orc, goblin, horde, mutant, undead, troll, minotaur, ogre, zombies, monsters, wave, waves, enemy wave, elite, wraith, werewolf, imp
ghost | own:ghost | | spirit, phantom, haunting, spectre, specter, haunt, poltergeist, soul, souls, apparition
dragon | df:Map_Dragon_01 fw:Map_Dragon01 own:monster | | wyvern, drake
bug | own:bug | fw:ICON_SM_Item_Beetle_01 | insect, beetle, insects, pest, swarm
butterfly | own:butterfly | fw:ICON_SM_Item_Butterfly_01 |
horse | df:Map_Horse_01 fw:Map_Horse01 own:paw | | mount, ride, stable, cavalry, pony, saddle
cow | own:cow | | cattle, bull, livestock, barn animal, ox
sheep | own:sheep | | lamb, wool
pig | own:pig | | boar, hog, piglet
chicken | own:chicken | | hen, rooster, poultry, coop
paw | own:paw | | animal, animals, pet, dog, cat, wolf, bear, fox, wildlife, hunt, tame, taming, rabbit, deer, companion animal, puppy, kitten
bird | own:bird | | eagle, crow, raven, fly, flying, birds, seagull, pigeon
fish | fw:Map_Fishing01 df:Map_Fishing_01 own:fish | fw:ICON_SM_Item_Meat_Fish_01 apo:ICON_SM_Item_Meat_Fish_03 | fishing, fishing rod, fishing spot, trout, salmon, fishes, catch, fisherman
egg | own:egg | | eggs, nest, easter egg
milk | own:milk | | dairy, milk bottle
wheat | own:wheat | | grain, crop, crops, harvest, farm, hay, field, rice, barley, farming, flour, straw, farmland
carrot | own:carrot | apo:ICON_SM_Prop_SeedPacket_02 | vegetable, vegetables, veggie, turnip, radish, parsnip, beet, vegetable garden
seeds | own:seeds | apo:ICON_SM_Prop_SeedPacket_01 | seed, seed packet, sow, sowing, seed bag, planting
sprout | mil:Map_Plants_01 df:Inventory_Plants_01 fw:Inventory_Plants01 own:sprout | fw:ICON_SM_Item_Plant_01 | plant, plants, herb, herbs, leaf, garden, growth, grow, nature, leaves, seedling, weed, green, bush, sapling, cotton, ecology, fertilizer, compost
flower | own:flower | fw:ICON_SM_Item_FloatingFlower_01 | flowers, blossom, rose, bouquet, tulip, spring
berry | fw:Map_Forage01 df:Map_Forage_01 own:apple | | berries, forage, foraging, strawberry, grapes, cherry, gather, blueberry, grape, gathering
apple | own:apple | | fruit, orchard, fruits, pear, orange, peach, lemon
mushroom | own:mushroom | fw:ICON_SM_Item_Mushroom_01 df:ICON_SM_Item_Shrooms_01_Dungeon | mushrooms, fungus, toadstool, spore
pumpkin | own:pumpkin | | pumpkins, squash, gourd
tomato | own:tomato | | tomatoes
corn | own:corn | | maize, corn cob, sweetcorn
potato | own:potato | fw:ICON_SM_Item_Potato_01 | potatoes
bread | own:bread | fw:ICON_SM_Item_Bread_01 | loaf, bakery, baker, toast, bun, baguette
cheese | own:cheese | fw:ICON_SM_Item_Cheese_Wheel_02 |
pie | own:pie | fw:ICON_SM_Item_Pie_01 | cake, tart, pastry
honey | own:honey | fw:ICON_SM_Item_HoneyJar_01 | honey jar, syrup
beehive | own:beehive | fw:ICON_SM_Item_Beehive_01 | bee, bees, hive, bee house
tree | own:tree | | trees, forest, lumber tree, pine, woods, jungle, woodland, oak
watering_can | own:watering_can | | watering, sprinkler, irrigate, water crops, water plants
scythe | own:scythe | | sickle, reap, mow
hoe | own:hoe | | till, tilling, plow, plough, tillage
rake | own:rake | |
shovel | own:shovel | fw:ICON_SM_Item_Shovel_01 | dig, spade, digging, bury, excavate, trench
pickaxe | own:pickaxe | fw:ICON_SM_Item_Pickaxe_01 | mining, pick, miner, mine ore, quarry, pick axe, mining tool
bucket | own:bucket | fw:ICON_SM_Item_Bucket_01 | pail, bucket of water
basket | own:basket | | picnic, harvest basket, wicker basket
flag | mil:Map_Flag_01 fw:Map_Flag01 df:Map_Flag_01 mm:Flag_01 own:flag | | zone, control point, capture point, capture, outpost, territory, checkpoint, sector, district, occupied, rally point, area, claim, domination, hold position, captured, conquer, spawn point, region, milestone
banner | sm:Menu_Flag_01 own:flag | | standard, kingdom, clan
objective | sf:Map_Objective_Sml_Clean own:objective | | diamond marker, main objective, waypoint, destination, marker, mission marker, objective marker, next stop
pin | mil:Map_Pin_01 own:pin | | location, place, map pin, position, gps, address, landmark, spot marker, point of interest, poi, site, here
target | mil:Map_Target_01 fw:Map_Target01 df:Map_Target_01 own:target | | scan, crosshair, aim, scope, lock on, focus fire, attack target, designator, attack order, laser, mark target, goal, reticle, targeting, laser designator, bounty, recon, reconnaissance, surveillance, hunt target
sniper_target | mil:Status_Targeted_01 fw:Status_Targeted01 df:Status_Targeted_01 own:target | | targeted, being watched
home | mil:Map_Home_01 mm:Home_02 own:home | | house, cabin, hut, farmhouse, shelter, building, village, town, cottage, safe house, residence, housing, residential, bungalow, neighborhood, city, shack, barn
base | mil:Map_Home_02 own:base | | headquarters, hq, barracks, bunker, garrison, command post, command center, command centre, main base, hangar, depot, military base, base camp
castle | fw:Map_Home01 df:Map_Home_01 own:castle | | fortress, fort, keep, palace, citadel, stronghold, ruins, temple
tower | own:tower | | watchtower, defense tower, guard tower, towers, lighthouse, arrow tower, archer tower, spire
wall | own:wall | | walls, fence, barricade, brick, bricks, blockade, sandbag, sandbags, masonry, rampart, cover
bridge | own:bridge | | crossing, overpass, viaduct
factory | own:factory | | industry, industrial, refinery, production, manufacturing, power plant, workshop, warehouse, foundry, mill
door | own:door mm:Home_01 | | exit, entrance, gate, gateway, way out, doorway, extraction point, evacuation, leave, open door, room, airlock
stairs | own:stairs | | staircase, floor, floors, upstairs, basement, storey
ladder | own:ladder | | climb, climbing
tent | own:tent | | camp, camping, campsite, encampment
mountain | own:mountain | | hill, peak, summit, mountains, cave, cliff, volcano, terrain, altitude, elevation
bed | own:bed | | sleep, rest, sleeping, tired, fatigue, hotel, bedroom, tiredness, nap
danger | mil:Map_Danger_01 sm:Menu_Warning_02 fs:Menu_Warning_01 own:danger | | warning, alert, caution, alarm, attention, emergency, risk, incoming, under attack, danger zone, wanted, alert level, hazard sign, trap, suspicion
todo | own:todo | | to do, empty box, open task, checkbox
quest | mil:Map_Quest_01 fw:Map_Quest01 df:Map_Quest_01 mm:ExclamationMark_01 own:exclamation | | exclamation, important, mission, task, exclamation mark, event, urgent, new quest, job
unknown | mil:Map_Unknown_01 fw:Map_Unknown01 df:Map_Unknown_01 own:question | | question, mystery, help, question mark, random event, riddle, secret, unidentified
info | mm:Info_01 own:info | | information, about, tutorial, tip, instructions
lock | mil:Map_Lock_01 fw:Map_Lock01 df:Map_Lock_01 sm:Menu_Lock_Closed_01 own:lock | | locked, padlock, secure, security, closed, safe, restricted, code, door code, pin code, passcode, password
unlock | sm:Menu_Lock_Open_01 own:unlock | | unlocked, open lock, lockpick, hack, hacking, breach, lockpicking, bypass
key | mil:Map_Key_01 fw:Map_Key01 df:Map_Key_01 own:key | mil:ICON_SM_Prop_Key_01_BattleRoyale fw:ICON_SM_Item_Key_01 | keys, golden key, door key, master key, keyring
keycard | own:keycard | sf:ICON_SM_Prop_Keycard_01_SciFiSpace | access card, key card, id card, swipe card, security card
chest | mm:Chest_01 dm:Chest_01 own:chest | df:ICON_SM_Prop_Chest_01_Dungeon mm:SPR_ModernMenus_Icon_Chest_01_Ortho | treasure, loot, treasure chest, reward, loot chest, rewards, loot box, stash
crate | mil:Map_Treasure_01 mm:Crate_01 own:crate | df:ICON_SM_Prop_Crate_Wood_01_Dungeon sf:ICON_SM_Prop_Crate_Wide_01_SciFiSpace | supplies, supply, box, resources, cargo, supply crate, resource, supply drop, container, package, parcel, goods, storage, freight, stock, delivery, crates, materials, material, shipment, air drop, airdrop, care package, equipment, packages, boxes, deliveries, luggage
barrel | own:barrel | sf:ICON_SM_Prop_Barrel_01_SciFiSpace | barrels, keg, explosive barrel, oil barrel
gem | fw:Map_Treasure01 df:Map_Treasure_01 mm:Currency_Gem_01 own:gem | mm:SPR_ModernMenus_Icon_Currency_Gem_01_Ortho | gems, diamond, jewel, ruby, emerald, sapphire, jewels, diamonds, premium currency, amethyst
crystal | own:crystal | fw:ICON_SM_Item_Crystal_01 df:ICON_SM_Env_Gem_Large_01_Dungeon | crystals, shard, mana crystal, quartz, power crystal, energy crystal, shards
shop | sm:Menu_Shop_01 mm:Shop_01 own:cart | | store, buy, cart, shopping cart, purchase, trade, sell, vendor, trading, supermarket
market | fs:Menu_Shop_01 own:cart | | stall, market stall, marketplace, bazaar
merchant | df:Map_Merchant_01 own:bag | df:ICON_SM_Item_Bag_Large_Dungeon | trader, money bag, moneybag, salesman, bank, sack of gold
blacksmith | df:Map_Blacksmith_01 own:hammer | | anvil, smith, forge, smithy, metalwork
pentagram | fw:Map_Magic01 df:Map_Magic_01 own:sparkle | | ritual, summon, summoning, occult, altar, rune, arcane circle, runes, sacrifice, dark magic
tank | mil:Map_Tank_01 own:tank | | tanks, main battle tank, armored vehicle, heavy tank, light tank, panzer, armored unit, apc, armoured vehicle, tank destroyer
jeep | mil:Map_Vehicle_01 apo:Map_Vehicle own:truck | | vehicle, buggy, humvee, scout car, transport, off road vehicle, vehicles, armored car, patrol car, light vehicle
car | own:car | | cars, race car, taxi, sports car, automobile, garage, drive, driving, traffic, sedan, police car, parking, drift, rival car, opponent car
truck | own:truck | | van, lorry, fire truck, pickup truck, ambulance, supply truck, convoy, trailer truck, delivery truck, delivery van
tractor | own:tractor | | harvester, farm machine, combine harvester
train | own:train | | railway, tram, metro, subway, locomotive, railroad, rail, train station
motor | own:gear | apo:ICON_SM_Veh_Attach_Engine_01 | engine, motor part, car engine, engine part
wheel | own:wheel | | tire, tyre, tires, tyres, wheels, grip, pit stop
steering | own:steering | | steering wheel, steer, handling, control wheel
helicopter | mil:Map_Helicopter_01 own:helicopter | | chopper, gunship, heli, attack helicopter, evac, evac helicopter, medevac, helicopters
jet | mil:Special_AirStrike_01 own:plane | | airstrike, air strike, jet fighter, air support, air force, jet plane, bomber, bombing run, strafe, strafing run, interceptor
plane | own:plane | | airplane, aircraft, aeroplane, flight, airport, airfield, runway, biplane, glider, planes, landing
drone | mil:Special_Drone_02 own:drone | sf:ICON_SM_Prop_Drone_01_SciFiWorlds | uav, quadcopter, scout drone, recon drone, drones, command drone, quadrocopter, spy drone
drone_side | mil:Special_Drone_01 own:drone | | spare drone, backup drone
drone_bomb | mil:Special_DroneBomb_01 own:drone | | attack drone, bomber drone, kamikaze drone, drone strike, combat drone
drone_heal | mil:Special_DroneHeal_01 own:drone | | repair drone, medic drone
drone_supply | mil:Special_DroneAmmo_01 own:drone | | supply drone, cargo drone, ammo drone
starship | sf:Map_Ship own:rocketship | | spaceship, starfighter, space ship, fighter ship, spacecraft, shuttle, space frigate, fleet, space fighter
rocketship | own:rocketship | | launch, space rocket, rocket ship, liftoff, lift off, rocket launch
planet | sm:Menu_Planet_01 own:compass | | world, earth, globe, galaxy, space, orbit, planets, universe, solar system
boat | own:boat | | sailboat, sail, sailing, raft, canoe, fishing boat, yacht, dinghy
sailing_ship | own:sailing_ship | | pirate ship, sailing vessel, tall ship, galleon, merchant ship, schooner, brig, square rigger
ship | own:ship | | warship, vessel, battleship, destroyer, cruiser, frigate, ferry, naval, navy, cargo ship, aircraft carrier, patrol boat, gunboat
submarine | own:submarine | | sub, u boat, dive, diving, depth, underwater
anchor | own:anchor | | mooring, marina, anchorage, harbor, harbour, port, dock, docks, pier, enter the harbour
parachute | own:parachute | mil:ICON_SM_Prop_Parachute_01_BattleRoyale | paradrop, skydive, parachute drop
checkered | own:checkered | | lap, laps, finish, finish line, race, checkered flag, racing, race finish, chequered flag, circuit, race track, racetrack
speedometer | own:speedometer | | speed gauge, gauge, rpm, tachometer, kmh, km h, mph, top speed, velocity, meter, throttle, dashboard, odometer
fuel | mil:Map_Petrol_01 apo:Map_Petrol sf:Map_Fuel own:fuel | | petrol, gas, gasoline, gas station, refuel, petrol pump, fuel pump, diesel, fuel tank, petrol station
gas_can | own:gas_can | apo:ICON_SM_Prop_GasCan_01 | jerry can, jerrycan, petrol can, fuel can, canister, oil can
pistol | mil:Inventory_Handguns_01 own:pistol | | gun, handgun, revolver, sidearm, weapon, shoot, shooting, firearm, weapons, primary weapon, blaster, draw weapon, secondary weapon, fire weapon, laser pistol
gun_shop | mil:Map_ShopWeapons_01 fw:Map_ShopWeapons01 df:Map_ShopWeapons_01 own:pistol | | armory, armoury, weapon shop, weapon store, arsenal
rifle | mil:Inventory_Rifles_01 own:rifle | | assault rifle, carbine, ak47, m4, battle rifle, plasma rifle, laser rifle, hunting rifle
smg | mil:Inventory_SMG_01 own:rifle | | submachine gun, uzi, machine pistol
shotgun | mil:Inventory_Shotguns_01 own:rifle | | scattergun, pump shotgun, double barrel shotgun
sniper | mil:Inventory_SniperRifles_01 own:rifle | | sniper rifle, marksman, long range, sharpshooter, railgun
launcher | mil:Inventory_HeavyWeapons_01 own:missile | | bazooka, rocket launcher, heavy weapon, grenade launcher, rpg launcher, anti tank
musket | fw:Inventory_Guns01 df:Inventory_Guns_01 own:rifle | | blunderbuss, flintlock
ammo | mil:Inventory_Ammo_Bullets_01 sf:Map_Ammo apo:Map_Ammo own:ammo | mil:ICON_SM_Prop_AmmoBox_01_Military | ammunition, bullets, magazine, bullet, rounds, clip, mag, reload ammo, resupply, rearm, cartridge, cartridges
shells | mil:Inventory_Ammo_Shells_01 own:ammo | mil:ICON_SM_Item_Bullet_Shotgun_01_Military | shotgun shell, shell, shotgun shells, artillery shell, tank shell
grenade | mil:Inventory_Grenade_01 own:bomb | | frag, frag grenade, hand grenade, grenades
smoke | mil:Inventory_GrenadeSmoke_01 own:cloud | | smoke grenade, smoke screen, smokescreen, tear gas
flashbang | mil:Inventory_GrenadeFlashbang_01 own:explosion | | stun grenade, flash grenade
flare | own:flare | | signal flare, flare gun, flares, illuminate, countermeasure, countermeasures, decoy
mine | mil:Inventory_Ammo_Mines_01 own:mine | mil:ICON_SM_Prop_Mine_01_Military | landmine, land mine, mines, minefield, proximity mine, naval mine
claymore | mil:Inventory_Ammo_Claymore_01 own:mine | | trip mine, tripwire
explosive | mil:Inventory_Explosive_01 sf:Inventory_Explosives apo:Inventory_Explosives own:bomb | mil:ICON_SM_Prop_C4_01_BattleRoyale | c4, dynamite, tnt, explosives, demolition, detonate, detonator, sabotage, demolitions, satchel charge
bomb | mil:Special_BombStrike_01 own:bomb | | bombs, bomb strike, bombard, bombardment, plant bomb, defuse, air bomb, carpet bomb, bombing, defuse bomb
missile | own:missile mil:Inventory_Ammo_RPG_01 | sf:ICON_SM_Prop_Missile_01_SciFiSpace | rocket, rockets, missiles, rocket strike, missile strike, warhead, orbital strike, homing missile, guided missile, cruise missile, rocket barrage, torpedo, torpedoes
explosion | own:explosion | | explode, detonation, artillery strike, artillery barrage, mortar, artillery, shockwave, area damage, bang, destruction, barrage, demolish, self destruct, airburst
turret | own:turret | | gun turret, sentry gun, auto turret, machine gun nest, mounted gun, turrets, anti air, anti aircraft, sentry turret, flak, aa gun, defense turret, machine gun, minigun
cannon | own:cannon | | cannons, field gun, siege weapon, siege
sword | df:Status_Attack_01 fw:Status_Attack01 own:sword | | blade, attack, melee, slash, katana, longsword, damage, strike, saber, melee weapon, attack power
swords | df:Status_Attack_02 mm:Combat_01 own:swords | | battle, combat, fight, versus, vs, duel, crossed swords, war, fighting, pvp, arena, clash, skirmish, challenge, assault, attack move
attack_up | mil:Status_AttackUp_01 fw:Status_AttackUp01 df:Status_AttackUp_01 own:sword | | damage up, damage boost, stronger attack
dagger | df:Inventory_Daggers_01 fw:Inventory_Daggers01 mil:Inventory_Melee_01 own:sword | | backstab, dirk, stab
knife | mil:Inventory_Melee_01 fw:Inventory_Daggers01 own:sword | | combat knife, machete, bayonet, takedown
axe | df:Inventory_Axes_01 fw:Inventory_Axes01 own:axe | apo:ICON_SM_Prop_Tool_Axe_01 | battle axe, lumber
wood_axe | own:axe | | hatchet, chop, chopping, lumberjack, woodcutting, cut wood, woodcutter, felling axe
bow | df:Inventory_Bows_01 fw:Inventory_Bows01 own:bow | fw:ICON_SM_Prop_Bow_01 | archer, longbow, archers, crossbow, ranged attack, bow and arrow
quiver | df:Inventory_Arrows_01 fw:Inventory_Arrows01 own:bow | fw:ICON_SM_Prop_Quiver_01 | arrows, arrow ammo, arrow bundle
spear | df:Inventory_Spears_01 fw:Inventory_Spears01 own:sword | | lance, javelin, pike, halberd, harpoon, trident
mace | df:Inventory_Maces_01 fw:Inventory_Maces01 own:hammer | | club, morningstar, flail
war_hammer | df:Inventory_Hammers_01 fw:Inventory_Hammers01 own:hammer | | warhammer, maul, hammer smash
staff | df:Inventory_Staves_01 fw:Inventory_Staves01 own:sparkle | | magic staff, wizard staff, druid staff
wand | df:Stat_Magic_03 fw:Stat_Magic03 own:sparkle | | magic wand, scepter, sceptre
wizard | df:Stat_Magic_02 fw:Stat_Magic02 own:sparkle | | mage, witch, wizard hat, warlock, sorcerer, sorceress, magician
magic | df:Status_Charmed_01 fw:Status_Charmed01 own:sparkle | | mana, spell, magic point, mp, charm, enchant, enchantment, sparkle, arcane, magical, magicka, special ability, ultimate, skill, skills, blink, teleport
spellbook | df:Inventory_Spellbooks_01 fw:Inventory_Spellbooks01 own:book | df:ICON_SM_Prop_Book_01_DarkFantasy | grimoire, tome, spell book, spells, bestiary
curse | df:Status_Cursed_01 fw:Status_Cursed01 | | cursed, hex, hypnosis, spiral, vortex, confusion, dizzy, madness
portal | dm:Spell_01 own:door | | warp, wormhole, rift, teleporter, fast travel, warp gate
thorns | df:Status_Entangled_01 fw:Status_Entangled01 own:sprout | | vines, entangle, root, roots, snare, entangled
fangs | df:Status_Vampiric_01 | | vampire, lifesteal, life steal, bite, vampirism, blood lust, drain life
claws | df:Status_Wounded_01 own:paw | | claw, wound, scratch, wounded, injury, injured, rend
bone | own:bone | | bones, fracture, broken bone, skeleton
masks | df:Stat_Charisma_01 | | charisma, theater, theatre, mask, drama, acting, performance
owl | df:Stat_Wisdom_02 own:bird | | wisdom, wise
backpack | mil:Inventory_Backpack_01 df:Inventory_Backpack_01 fw:Inventory_Backpack01 own:backpack | fw:ICON_SM_Prop_Bag_Explorer_01 | inventory, rucksack, gear bag, bag, carry, satchel, loadout, kit, items, item, capacity, carrying, stuff
pouch | own:bag | mil:ICON_SM_Item_Pouch_01_Military fw:ICON_SM_Item_Pouch_01 | purse, coin purse, small bag, sack
radio | mil:Inventory_Comms_01 own:radio | mil:ICON_SM_Item_WalkieTalkie_01_Military | communication, walkie talkie, comms, transmission, call, radio call, transmitter, contact, communications, call in
antenna | own:antenna | sf:ICON_SM_Prop_BackbackSatellite_01_SciFiWorlds | signal, signal strength, broadcast, reception, signal tower, transmit, beacon, radio tower, satellite, satellite dish, relay, uplink
wifi | mm:Connection_01 own:antenna | | connection, network, wireless, internet, online, bandwidth
radar | own:radar | | sonar, minimap radar, ping, tracker, motion tracker, radar scan, scanner, sweep, motion sensor, detector, sensor
flashlight | own:flashlight | | torch light, flash light, lamp, headlight, head lamp, headlamp, headlights, spotlight
torch | own:torch | | torches, brazier, light source
lantern | own:lantern | df:ICON_SM_Prop_Lantern_01_Dungeon | lanterns, oil lamp, lamp light
candle | own:candle | df:ICON_SM_Prop_Candle_01_DarkFantasy | candles, candlelight
lightbulb | own:lightbulb | | idea, hint, hints, bulb, light bulb, insight, invention, solution
magnifier | own:magnifier | fw:ICON_SM_Item_Magnifying_Glass_01 | search, magnifying glass, investigate, evidence, investigation, detective, examine, find, clue, clues, explore, exploration, analyze, analyse, zoom
binoculars | own:binoculars | mil:ICON_SM_Item_Binoculars_01_Military | spotter, lookout, scout, scouting, spyglass, telescope, field glasses, scouts
map | own:map | fw:ICON_SM_Item_Parchment_01 | world map, atlas, route, minimap, navigation, treasure map, journey, trail, road map
compass | own:compass | | direction, heading, north, travel, bearing, adventure, wayfinding
gears | sm:Menu_Settings_01 own:gear | df:ICON_SM_Prop_Tech_Cog_01_Dungeon | settings, options, cog, mechanism, gear wheel, machinery, automation, engineering, configuration, cogwheel, setting, mechanic, gear
sliders | sm:Menu_Settings_03 own:gear | | adjustment, tuning, equalizer, customize
wrench | mil:Inventory_Repair_01 fs:Inventory_Repair_01 own:wrench | sf:ICON_SM_Prop_Spanner_01_SciFiCity | repair, spanner, fix, maintenance, engineer, repairs, service, mechanical, fixing, repair kit, technician
crafting | mil:Inventory_Crafting_01 fw:Inventory_Crafting01 df:Inventory_Crafting_01 sf:Inventory_Crafting apo:Inventory_Crafting own:hammer | | craft, tools, tool, toolbox, workbench, crafting table, toolkit, build menu
hammer | apo:Inventory_Crafting own:hammer | fw:ICON_SM_Item_Hammer_01 | build, construction, construct, building tool, builder, carpenter, carpentry, building site
saw | sf:Inventory_Crafting | fw:ICON_SM_Item_Saw_01 | hand saw, sawmill
chip | mil:Special_Microchip_01 | | microchip, computer chip, processor, circuit board, technology, tech, data, electronics, cpu, module, firmware, ai core, cybernetics, implant
computer | sm:Menu_Display_01 mm:Display_01 own:display | mil:ICON_SM_Item_Laptop_01_Military | monitor, screen, terminal, display, laptop, console, workstation, server, mainframe
dna | sm:Menu_DNA_01 own:flask | | genetics, gene, genome, genes, evolution, biology
flask | mil:Inventory_Chemistry_01 sf:Inventory_Chemistry own:flask | sf:ICON_SM_Prop_TestTubes_01_SciFiSpace | science, chemistry, experiment, laboratory, lab, chemical, chemicals, sample, chemist, test tube, reagent
atom | sf:Inventory_Science own:flask | | physics, plasma, fusion, quantum, nuclear energy, antimatter, element, particle
potion | fw:Inventory_Potions01 df:Inventory_Potions_01 own:potion | fw:ICON_SM_Item_Bottle_01 df:ICON_SM_Item_Potion_02_Dungeon | elixir, potions, alchemy, mana potion, brew, vial, tonic, alchemist, poison bottle, mixture
health_potion | fw:Inventory_Healing01 df:Inventory_Healing_01 own:potion | fw:ICON_SM_Item_Bottle_02 df:ICON_SM_Item_Potion_01_Dungeon | healing potion, red potion, health elixir
cauldron | own:pot | fw:ICON_SM_Item_Cauldron_01 | witch pot, cooking pot, pot, stew, saucepan
soup | own:soup | | bowl, noodles, noodle, noodle soup, ramen, broth, soup bowl, rice bowl, noodle bowl
document | mil:Map_Message_01 own:document | | note, notes, report, file, intel, papers, contract, page, journal, blueprint, orders, documents, briefing, list, checklist, log, plans, newspaper, permit, receipt
scroll | fw:Inventory_Notes01 df:Inventory_Notes_01 own:scroll | df:ICON_SM_Prop_Scroll_01_DarkFantasy fw:ICON_SM_Item_Parchment_02 | parchment, spell scroll, quest log, scrolls, quest scroll, decree
book | mm:Book_01 fw:Inventory_Spellbooks01 own:book | fw:ICON_SM_Item_Book_01 | books, library, lore, read, codex, diary, encyclopedia, reading, manual, study, school, learn, education, story, lesson, guide
mail | mm:Message_01 apo:Map_Message sf:Map_Message own:mail | fw:ICON_SM_Item_Envelope_01 | message, letter, envelope, post, email, messages, inbox, invitation, post office
chat | mm:Chat_01 fs:Menu_Message_01 own:chat | | dialog, dialogue, talk, speech, conversation, speak, speech bubble, negotiate, persuade, subtitles, language, gossip
phone | own:phone | sf:ICON_SM_Prop_Cellphone_01_SciFiCyberCity | cellphone, smartphone, telephone, mobile, mobile phone, cell phone
camera | mm:Camera_01 sm:Settings_Camera_01 own:camera | | photo, photograph, picture, security camera, screenshot, cctv, photography, film, video, selfie, camera view
bell | mm:Notification_01_On own:bell | | notification, reminder, ring bell, news, school bell
gamepad | mm:Controller_01 sm:Settings_Controls_01 own:gamepad | | controls, controller, joystick, game, arcade
headphones | mm:Headphones_01 sm:Settings_Headphones_01 own:ear | | headset, earphones
star | mil:Map_Star_01 fw:Map_Star01 df:Map_Star_01 sm:Menu_Star_01 mm:Star_01 own:star | mm:SPR_ModernMenus_Icon_Star_01_Ortho | stars, favorite, favourite, score, rating, points, rank, reputation, fame, veteran, bonus, point, quality, high score, prestige, special, best, tier, grade, record, style points
trophy | mil:Inventory_Trophy_01 mm:Trophy_01 sm:Menu_Trophy_01 own:trophy | mm:SPR_ModernMenus_Icon_Trophy_01_Ortho | win, victory, winner, champion, championship, first place, leaderboard, placement, race position, tournament, triumph, ranking, podium, prize
medal | mm:Medal_01 fs:Menu_Achievements_01 own:medal | mm:SPR_ModernMenus_Icon_Medal_01_Ortho | award, achievement, honor, honour, honors, medals, decoration, achievements, gold medal, commendation
laurel | mm:Achievement_01 own:medal | | wreath, glory
crown | mm:Crown_01 own:crown | mm:SPR_ModernMenus_Icon_Crown_01_Ortho | king, queen, royal, leader, commander, royalty, prince, princess, vip, throne, lord, emperor, ruler, general, warlord, noble
gift | mm:Gift_01 own:gift | mm:SPR_ModernMenus_Icon_Gift_01_Ortho | present, presents, daily reward, birthday, christmas, donation, surprise
coin | own:coin mm:Currency_Coin_01 | mm:SPR_ModernMenus_Icon_Currency_Coin_01_Ortho | coins, gold coin, token, penny, silver, copper coin, credits, credit, gold, tokens, currency, cents
coin_pile | df:Inventory_Currency_03 own:coins | df:ICON_SM_Item_Coins_01_Dungeon | pile of gold, riches, hoard, wealth, taxes, tax
money | mil:Inventory_Currency_01 mm:Currency_Notes_01 own:money | mm:SPR_ModernMenus_Icon_Currency_Notes_01_Ortho | cash, bill, funds, income, dollars, banknote, budget, salary, wage, banknotes, profit, earnings, payment, rent, revenue, wages, paycheck, economy, bucks, cost, price
dollar | mil:Inventory_Currency_02 own:coin | | dollar sign, usd
ingot | mm:Currency_Gold_01 own:ingot | fw:ICON_SM_Item_Ingot_Gold_01 mm:SPR_ModernMenus_Icon_Currency_Gold_01_Ortho | gold bar, bullion, gold ingot
iron | own:ingot | fw:ICON_SM_Item_Ingot_Iron_01 | metal, steel, iron bar, iron ingot, metal bar, scrap metal, scrap, aluminium, aluminum, copper, tin, metal scrap, titanium, alloy
wood | own:wood | fw:ICON_SM_Item_Wood_01 apo:ICON_SM_Prop_Wood_Stack_01 | log wood, timber, logs, planks, plank, firewood, stick, branch, sticks, wood log, wood plank
stone | mil:Inventory_Minerals_01 fw:Inventory_Minerals01 df:Inventory_Minerals_01 own:stone | fw:ICON_SM_Item_Rock_01 | rock, ore, stones, mineral, minerals, coal, rocks, boulder, iron ore, clay, pebble, granite, marble, gold ore, asteroid, meteor, gravel, copper ore
feather | own:feather | fw:ICON_SM_Item_Feather_01 | feathers, quill, wing, wings
rope | own:rope | df:ICON_SM_Prop_Rope_Hanging_01_DarkFantasy |
pelt | own:pelt | apo:ICON_SM_Prop_Animal_Pelt_01 | leather, fur, animal hide
ground | own:ground fw:Element_Earth01 df:Element_Earth_01 |  | earthquake, element earth, ground slam, land mass, soil, dirt, quake
ball | own:ball | | football, soccer, soccer ball, kick, throw, sport, sports, volleyball, balls
puzzle | own:puzzle | | puzzle piece, jigsaw, piece, puzzles, brain teaser, pieces
chart | own:chart | | statistics, stats, graph, growth chart, analytics, progress, bar chart, demand, summary, results
handcuffs | own:handcuffs | | arrest, police, cuffs, jail, criminal, prison, crime, law, sheriff, cop
move | own:move | | moves, swap, drag, slide, move order, relocate, pan, reposition
height | own:height | | altimeter, tall, height meter, jump height
arrow | mm:Arrow_01 own:arrow | | arrow right, next, forward, right, advance, continue, proceed
arrow_up | sm:Menu_ArrowUp_01 own:arrow_up | | up arrow, jump up, rise, ascend, take off, takeoff, leap, double jump
arrow_down | sm:Menu_ArrowDown_01 own:arrow_down | | down arrow, land, descend, fall, drop down
play | own:play mm:Play_01 |  | start, resume, go, begin, new game
pause | own:pause |  | hold fire, paused, break, halt
stop | own:stop |  | cease, end turn, stop sign
fast_forward | mm:FastForward_01 fs:Playback_FastForward_01 own:boost | | skip, game speed, speed up time, skip turn
reload | mm:Reload_01 sm:Menu_Refresh_01 own:reload | | refresh, restart, undo, retry, rotate, reset, repeat, respawn, recycle, turn, turns, again, replay, spin, cycle, rewind
save | mm:Save_01 sm:Menu_Save_01 | | disk, floppy, save game
check | mm:Confirm_01 sm:Menu_Tick_01 fs:Menu_Done_01 own:check | | done, complete, confirm, ok, yes, tick, completed, accept, success, finished, ready, secured, approve, correct
cross | mm:Cancel_01 sm:Menu_Cancel_01 fs:Menu_Cancel_01 own:cross | | cancel, close, no, delete, fail, failed, remove, x, wrong, mistake, mistakes, reject, abort, missed, miss, error, errors
plus | mm:Plus_01 own:plus | | add, more, extra, additional, create, deploy
minus | own:minus | | subtract, less, minus sign
trash | sm:Menu_Delete_01 | | bin, garbage, waste, rubbish, discard, junk, litter, trash can, recycling
quit | sm:Menu_Quit_01 | | power button, turn off, on off, shut down, switch, power off, shutdown, toggle power
link | sm:Menu_Link_01 | | chain, connect, chain link, chains, link up
hand | own:hand |  | grab, interact, use, pick up, pickup, touch, take, open hand, push, hold, high five, surrender, pull
"""

# What stands on the buttons of the pages that the host makes itself (hud_settings.rs, flow.rs): every game has these.
HOST_SIGNS = ("play", "restart", "settings", "home", "exit", "sound", "eye", "gamepad", "flag", "question")

# A drawing on a square of 100 x 100: steps after each other, "-" in front cuts away.
# P corners... | C middle,radius[,radius up] | L width corners... | A middle,radius,width,from,to (degrees, right = 0, clockwise)
# S star middle,points,inner,outer | Y teeth or rays middle,count,from,to,width
DRAWN = """
arrow = P 14,38 50,38 50,16 90,50 50,84 50,62 14,62
arrow_up = P 38,88 38,50 14,50 50,10 86,50 62,50 62,88
arrow_down = P 38,12 38,50 14,50 50,90 86,50 62,50 62,12
move = P 50,6 66,24 56,24 56,44 76,44 76,34 94,50 76,66 76,56 56,56 56,76 66,76 50,94 34,76 44,76 44,56 24,56 24,66 6,50 24,34 24,44 44,44 44,24 34,24
height = P 50,6 72,32 57,32 57,68 72,68 50,94 28,68 43,68 43,32 28,32
sun = C 50,50,20 | Y 50,50,8,28,46,10
moon = C 45,50,40 | -C 62,40,33
cloud = C 34,56,20 | C 55,44,24 | C 74,58,17 | P 32,56 76,56 76,75 32,75 | C 32,60,15
rain = C 34,38,17 | C 54,30,21 | C 72,42,15 | P 32,38 74,38 74,56 32,56 | L 7 34,66 28,84 | L 7 53,66 47,90 | L 7 72,66 66,84
thermometer = P 40,14 45,8 55,8 60,14 60,58 40,58 | C 50,74,19 | -P 46,16 54,16 54,60 46,60 | -C 50,74,12 | P 47.5,34 52.5,34 52.5,72 47.5,72 | C 50,74,8.5 | L 5 68,20 78,20 | L 5 68,34 78,34 | L 5 68,48 78,48
calendar = P 10,18 90,18 90,90 10,90 | -P 18,40 82,40 82,82 18,82 | P 26,48 38,48 38,58 26,58 | P 44,48 56,48 56,58 44,58 | P 62,48 74,48 74,58 62,58 | P 26,64 38,64 38,74 26,74 | P 44,64 56,64 56,74 44,74 | -P 25,8 39,8 39,30 25,30 | -P 61,8 75,8 75,30 61,30 | P 28,8 36,8 36,27 28,27 | P 64,8 72,8 72,27 64,27
clock = C 50,50,43 | -C 50,50,34 | L 8 50,26 50,52 66,62
hourglass = P 20,8 80,8 80,20 20,20 | P 20,80 80,80 80,92 20,92 | P 27,24 73,24 73,32 56,50 73,68 73,76 27,76 27,68 44,50 27,32 | -P 34,28 66,28 66,34 34,34 | -P 50,58 62,70 38,70
tree = P 50,4 72,32 62,32 80,56 68,56 88,80 56,80 56,96 44,96 44,80 12,80 32,56 20,56 38,32 28,32
wheat = L 5 50,96 50,30 | P 50,4 59,18 50,32 41,18 | P 54,40 72,24 74,40 58,52 | P 46,40 28,24 26,40 42,52 | P 54,60 72,44 74,60 58,72 | P 46,60 28,44 26,60 42,72 | P 54,80 72,64 74,80 58,92 | P 46,80 28,64 26,80 42,92
carrot = P 56,34 72,50 30,88 12,94 18,76 | -L 4 44,50 54,60 | -L 4 34,64 42,72 | P 60,32 56,10 68,20 | P 64,34 72,8 80,18 78,28 | P 70,42 92,28 88,42
watering_can = P 24,40 66,40 70,88 20,88 | P 66,58 84,30 92,34 70,76 | P 76,22 96,32 92,40 74,30 | A 40,38,22,7,180,360 | -P 24,46 26,46 26,50 24,50
hoe = L 9 22,92 70,20 | P 58,8 92,26 88,46 78,34 64,28
shovel = L 8 78,12 48,52 | L 9 68,8 88,20 | P 34,44 58,64 40,86 16,94 14,70
rake = L 8 50,96 50,34 | P 16,24 84,24 84,34 16,34 | P 16,8 23,8 23,26 16,26 | P 36,8 43,8 43,26 36,26 | P 57,8 64,8 64,26 57,26 | P 77,8 84,8 84,26 77,26
egg = P 50,8 66,20 79,44 82,62 74,82 58,92 42,92 26,82 18,62 21,44 34,20
milk = P 38,6 62,6 62,14 38,14 | P 40,18 60,18 60,30 74,46 74,94 26,94 26,46 40,30 | -P 33,56 67,56 67,64 33,64
seeds = P 26,10 74,10 80,20 80,92 20,92 20,20 | -P 50,38 60,50 50,62 40,50 | -P 34,58 44,70 34,82 26,70 | -P 66,58 74,70 66,82 56,70 | -L 4 22,24 78,24
apple = P 50,30 64,24 82,32 86,54 76,80 62,92 50,88 38,92 24,80 14,54 18,32 36,24 | P 52,22 56,8 74,6 66,20 | -L 4 50,30 50,38
mushroom = P 8,52 16,28 36,12 64,12 84,28 92,52 | P 38,58 62,58 68,92 32,92 | -C 34,34,7 | -C 60,28,8 | -C 74,44,5
flower = C 50,18,14 | C 74,34,14 | C 66,60,14 | C 34,60,14 | C 26,34,14 | -C 50,40,14 | C 50,40,10 | P 46,70 54,70 54,96 46,96 | P 56,90 80,74 76,92
sprout = P 46,52 54,52 54,94 46,94 | P 46,54 14,46 6,18 34,22 | P 54,46 62,18 94,10 88,40
bread = P 10,40 24,24 76,24 90,40 84,54 84,82 16,82 16,54 | -L 5 34,30 40,46 | -L 5 50,30 56,46 | -L 5 66,30 72,46
cheese = P 6,56 74,18 94,34 94,48 6,60 | P 6,64 94,54 94,84 6,84 | -C 30,74,6 | -C 62,70,8 | -C 80,40,4
fish = P 4,50 22,30 48,24 70,40 94,24 88,50 94,76 70,60 48,76 22,70 | -C 24,44,5 | -L 4 40,32 46,50 40,68
chicken = P 30,34 42,22 58,24 64,40 64,56 78,48 94,44 90,70 72,88 46,90 30,76 26,54 | P 28,38 12,46 26,50 | -C 44,38,4.5 | P 40,20 38,8 48,14 54,6 58,20 | P 26,54 20,66 30,64
cow = P 28,26 72,26 74,52 66,64 66,82 58,92 42,92 34,82 34,64 26,52 | P 24,26 8,30 6,42 24,40 | P 76,26 92,30 94,42 76,40 | P 30,22 22,16 24,4 40,20 | P 70,22 78,16 76,4 60,20 | -C 40,44,5 | -C 60,44,5 | -C 44,78,3.5 | -C 56,78,3.5
sheep = C 50,24,18 | C 28,34,16 | C 72,34,16 | C 22,56,14 | C 78,56,14 | C 34,72,13 | C 66,72,13 | C 50,50,26 | -P 31,38 69,38 65,76 56,92 44,92 35,76 | P 37,44 63,44 60,74 54,86 46,86 40,74 | -C 43,57,4 | -C 57,57,4
pig = P 18,34 34,22 66,22 82,34 84,64 66,86 34,86 16,64 | P 16,30 14,8 36,18 | P 84,30 86,8 64,18 | -C 34,46,5 | -C 66,46,5 | -C 50,66,17,12 | C 50,66,14,9 | -C 44,66,3.5 | -C 56,66,3.5
paw = C 28,30,10,13 | C 50,20,10,14 | C 72,30,10,13 | C 12,52,8,11 | C 88,52,8,11 | P 50,42 72,58 78,78 66,90 50,84 34,90 22,78 28,58
bird = P 4,36 24,26 38,30 50,44 72,14 96,8 82,30 78,54 60,70 64,90 46,74 28,64 22,44 | -C 26,36,4
bug = C 50,60,20,28 | C 50,26,13 | -L 4 50,40 50,88 | L 5 30,46 12,36 | L 5 28,60 8,60 | L 5 30,74 12,86 | L 5 70,46 88,36 | L 5 72,60 92,60 | L 5 70,74 88,86 | L 4 42,16 32,4 | L 4 58,16 68,4
car = P 4,50 20,44 34,26 68,26 84,44 96,50 96,70 4,70 | -P 38,32 49,32 49,44 30,44 | -P 54,32 65,32 74,44 54,44 | -C 26,70,14 | -C 74,70,14 | C 26,70,10 | C 74,70,10
truck = P 4,24 58,24 58,68 4,68 | P 62,36 80,36 96,54 96,68 62,68 | -P 68,42 78,42 86,53 68,53 | -C 24,70,13 | -C 78,70,13 | C 24,70,9.5 | C 78,70,9.5
tractor = P 30,18 62,18 62,44 90,44 90,64 30,64 | -P 37,25 55,25 55,42 37,42 | P 78,26 85,26 85,44 78,44 | -C 28,66,27 | C 28,66,23 | -C 28,66,9 | -C 80,76,17 | C 80,76,13 | -C 80,76,4
train = P 20,8 80,8 86,20 86,74 74,84 26,84 14,74 14,20 | -P 23,22 77,22 77,44 23,44 | -C 30,62,6 | -C 70,62,6 | L 7 30,84 18,97 | L 7 70,84 82,97
wheel = C 50,50,44 | -C 50,50,30 | C 50,50,26 | -Y 50,50,5,10,22,9 | -C 50,50,4
steering = C 50,50,44 | -C 50,50,33 | P 14,44 86,44 86,54 62,60 56,88 44,88 38,60 14,54 | -C 50,52,5
checkered = P 14,6 22,6 22,96 14,96 | P 22,10 90,10 90,62 22,62 | -P 39,10 56,10 56,27 39,27 | -P 73,10 90,10 90,27 73,27 | -P 22,27 39,27 39,45 22,45 | -P 56,27 73,27 73,45 56,45 | -P 39,45 56,45 56,62 39,62 | -P 73,45 90,45 90,62 73,62 | L 3 24,11.5 88.5,11.5 88.5,60.5 24,60.5
speedometer = A 50,58,42,10,160,380 | P 46,62 76,28 56,66 | C 50,62,9 | L 5 22,58 28,58 | L 5 50,28 50,34
plane = P 50,4 58,18 58,38 96,60 96,70 58,60 56,80 68,90 68,96 50,91 32,96 32,90 44,80 42,60 4,70 4,60 42,38 42,18
rocketship = P 50,4 64,22 68,46 64,72 36,72 32,46 36,22 | -C 50,38,8 | P 30,50 14,72 14,86 32,74 | P 70,50 86,72 86,86 68,74 | P 42,78 58,78 50,97
boat = P 6,62 94,62 80,86 20,86 | P 46,8 46,56 12,56 | P 54,18 82,56 54,56 | L 4 4,94 96,94
sailing_ship = P 6,64 22,68 80,68 96,58 84,90 20,90 | P 46,6 52,6 52,68 46,68 | P 12,18 44,12 44,36 10,38 | P 10,42 44,40 44,60 12,62 | P 55,12 84,20 88,38 55,36 | P 55,40 88,42 84,60 55,60 | -C 32,79,4 | -C 50,79,4 | -C 68,79,4
pot = P 14,40 86,40 82,84 72,92 28,92 18,84 | P 8,30 92,30 92,37 8,37 | A 50,30,13,6,180,360 | L 7 14,50 4,50 | L 7 86,50 96,50
soup = P 6,50 94,50 84,74 68,88 32,88 16,74 | P 34,88 66,88 66,94 34,94 | L 5 60,46 82,6 | L 5 70,46 94,12 | A 26,34,7,5,90,270 | A 26,20,7,5,270,450 | A 44,34,7,5,90,270 | A 44,20,7,5,270,450 | -L 4 20,60 80,60
window = P 12,8 88,8 88,84 12,84 | -P 20,16 46,16 46,42 20,42 | -P 54,16 80,16 80,42 54,42 | -P 20,50 46,50 46,76 20,76 | -P 54,50 80,50 80,76 54,76 | P 6,86 94,86 94,94 6,94
boards = P 6,14 92,8 94,28 8,34 | P 8,42 94,40 92,60 6,62 | P 6,72 94,68 94,88 8,92 | -C 16,24,4 | -C 84,18,4 | -C 16,52,4 | -C 84,50,4 | -C 16,82,4 | -C 84,78,4
angry = C 50,50,44 | -P 18,30 44,42 42,50 16,38 | -P 82,30 56,42 58,50 84,38 | -C 35,54,6 | -C 65,54,6 | -A 50,84,18,8,205,335
bottle = P 42,4 58,4 58,12 42,12 | P 43,15 57,15 57,34 72,48 72,96 28,96 28,48 43,34 | -P 35,56 65,56 65,80 35,80 | -P 42,62 58,62 58,74 42,74 | P 42,62 58,62 58,74 42,74
flare = P 22,96 34,96 56,56 46,50 14,90 | P 48,46 62,54 58,60 44,52 | S 66,32,9,13,31 | L 4 40,30 28,24 | L 4 46,14 38,4
ship = P 4,56 96,56 84,84 14,84 | P 26,36 72,36 72,52 26,52 | P 38,18 56,18 56,32 38,32 | L 5 47,18 47,4 | L 4 8,93 92,93
submarine = P 6,56 20,42 72,42 90,50 94,60 90,70 72,78 20,78 6,66 | P 40,24 58,24 60,38 38,38 | L 6 50,24 50,8 64,8 | -C 28,60,5 | -C 46,60,5 | -C 64,60,5
anchor = C 50,16,12 | -C 50,16,5 | P 45,28 55,28 55,90 45,90 | P 28,36 72,36 72,45 28,45 | A 50,52,36,10,20,160 | P 6,66 14,46 28,66 | P 94,66 86,46 72,66
tower = P 24,8 36,8 36,18 44,18 44,8 56,8 56,18 64,18 64,8 76,8 76,34 68,42 72,92 28,92 32,42 24,34 | -P 45,66 50,58 55,66 55,92 45,92 | -P 46,44 54,44 54,52 46,52
wall = P 6,18 44,18 44,38 6,38 | P 50,18 94,18 94,38 50,38 | P 6,44 24,44 24,64 6,64 | P 30,44 70,44 70,64 30,64 | P 76,44 94,44 94,64 76,64 | P 6,70 44,70 44,90 6,90 | P 50,70 94,70 94,90 50,90
bridge = P 4,38 96,38 96,50 4,50 | P 8,50 92,50 92,84 80,84 | -A 50,92,33,40,180,360 | P 8,50 20,50 20,84 8,84 | P 80,50 92,50 92,84 80,84 | L 5 8,40 50,14 92,40
ladder = P 24,6 34,6 34,94 24,94 | P 66,6 76,6 76,94 66,94 | P 30,18 70,18 70,26 30,26 | P 30,38 70,38 70,46 30,46 | P 30,58 70,58 70,66 30,66 | P 30,78 70,78 70,86 30,86
stairs = P 8,92 8,74 28,74 28,54 48,54 48,34 68,34 68,14 92,14 92,92
door = P 20,6 80,6 80,94 20,94 | -P 28,14 72,14 72,94 28,94 | P 32,18 68,18 68,94 32,94 | -C 60,58,4.5
bed = P 4,24 13,24 13,58 96,58 96,84 87,84 87,74 13,74 13,84 4,84 | P 17,40 38,40 38,54 17,54 | P 42,36 88,40 94,54 42,54
map = P 6,20 32,10 32,80 6,90 | P 36,10 64,20 64,90 36,80 | P 68,20 94,10 94,80 68,90 | -L 5 14,64 24,50 | -L 5 44,42 54,56 | -L 5 74,34 88,50 | -L 5 88,34 74,50
compass = C 50,50,45 | -C 50,50,37 | P 50,18 59,50 50,82 41,50 | -P 50,50 59,50 50,82 41,50 | L 3 50,80 42,50 58,50 50,80
footsteps = P 18,12 34,8 42,24 38,46 24,48 16,32 | P 22,52 38,50 38,64 30,70 22,64 | P 62,32 78,36 86,52 80,68 66,66 58,48 | P 64,70 80,72 78,86 70,92 62,84
lungs = P 46,6 54,6 54,40 46,40 | P 42,30 42,82 26,92 8,84 10,58 24,34 34,24 | P 58,30 58,82 74,92 92,84 90,58 76,34 66,24 | -L 4 42,46 26,60 | -L 4 58,46 74,60
ear = A 48,38,27,11,150,390 | L 11 73,48 58,64 56,82 40,90 28,80 | A 48,40,11,8,170,400 | L 8 56,46 46,58
flashlight = P 8,62 46,40 58,60 20,82 | P 50,34 62,24 78,54 62,64 | L 5 74,18 82,8 | L 5 82,30 95,24 | L 5 86,44 98,46
torch = P 40,46 60,46 56,96 44,96 | P 34,36 66,36 62,44 38,44 | P 50,2 60,14 64,24 58,32 42,32 36,24 44,18
lantern = A 50,24,18,6,180,360 | P 30,24 70,24 74,34 26,34 | P 28,38 72,38 72,78 28,78 | -P 36,44 64,44 64,72 36,72 | P 50,46 58,58 54,70 46,70 42,58 | P 24,82 76,82 78,92 22,92
candle = P 36,44 64,44 64,92 36,92 | P 50,4 60,20 56,36 44,36 40,20 | P 24,88 76,88 76,96 24,96
lightbulb = P 34,10 66,10 82,28 80,50 64,68 36,68 20,50 18,28 | P 37,73 63,73 63,80 37,80 | P 41,84 59,84 56,92 44,92 | -L 4 50,68 50,44 40,34 | -L 4 50,44 60,34
magnifier = C 40,40,33 | -C 40,40,23 | P 60,70 70,60 95,85 85,95
binoculars = P 14,30 26,12 42,12 46,30 46,76 38,88 12,88 6,72 | P 86,30 74,12 58,12 54,30 54,76 62,88 88,88 94,72 | -C 25,70,10 | -C 75,70,10
radar = C 50,50,45 | -C 50,50,38 | A 50,50,23,5,0,360 | P 50,50 60,10 78,18 88,34 | C 34,62,5 | C 50,50,4
antenna = P 46,40 54,40 66,96 56,96 50,64 44,96 34,96 | C 50,30,8 | A 50,30,24,7,-50,50 | A 50,30,24,7,130,230 | A 50,30,40,7,-50,50 | A 50,30,40,7,130,230
turret = P 28,34 62,34 72,44 72,58 20,58 20,44 | P 62,38 98,30 98,40 68,50 | P 34,20 54,20 58,30 30,30 | P 40,62 56,62 78,92 62,92 48,76 34,92 18,92
cannon = P 6,38 14,28 66,14 90,8 94,24 72,36 22,58 | C 34,68,22 | -C 34,68,15 | Y 34,68,6,0,17,6 | C 34,68,6 | P 52,74 84,88 80,96 48,86
tank = P 28,30 60,30 68,48 22,48 | P 62,33 98,28 98,36 65,41 | P 10,52 86,52 96,66 86,84 14,84 4,66 | -C 20,68,6 | -C 36,68,6 | -C 52,68,6 | -C 68,68,6 | -C 82,68,4
helicopter = P 10,12 86,12 86,19 10,19 | P 44,19 52,19 52,30 44,30 | P 26,30 58,30 64,42 96,36 96,48 64,58 58,70 24,70 10,54 | -P 24,37 38,37 38,54 17,54 | L 5 20,82 66,82 | L 4 32,70 30,82 | L 4 52,70 54,82
drone = P 34,42 66,42 66,58 34,58 | L 7 36,44 20,26 | L 7 64,44 80,26 | L 7 36,56 20,74 | L 7 64,56 80,74 | A 20,24,15,6,0,360 | A 80,24,15,6,0,360 | A 20,76,15,6,0,360 | A 80,76,15,6,0,360 | -C 50,50,5
missile = P 82,6 94,18 92,34 40,86 14,60 66,8 | P 12,56 24,44 10,46 2,62 | P 44,88 56,76 54,90 38,98 | P 8,68 32,92 6,94 | -C 76,24,6
bomb = C 42,60,33 | P 58,26 70,20 80,34 70,42 | L 5 74,26 84,12 92,16 | S 92,18,8,3,8
explosion = S 50,50,9,24,46 | -C 50,50,11
mine = P 14,56 28,42 72,42 86,56 86,74 14,74 | P 38,30 62,30 62,38 38,38 | L 6 26,38 18,26 | L 6 74,38 82,26 | P 6,80 94,80 94,88 6,88
ammo = P 14,40 14,24 22,8 30,24 30,40 | P 14,44 30,44 30,90 14,90 | P 42,40 42,24 50,8 58,24 58,40 | P 42,44 58,44 58,90 42,90 | P 70,40 70,24 78,8 86,24 86,40 | P 70,44 86,44 86,90 70,90
pistol = P 6,24 92,24 92,44 56,44 50,56 40,56 34,88 10,88 18,48 6,42 | -P 84,29 88,29 88,34 84,34
rifle = P 4,40 28,40 32,34 62,34 62,40 96,40 96,47 62,47 58,54 50,54 54,72 44,72 40,54 32,54 26,66 4,60
sword = P 88,6 94,12 90,30 44,74 26,56 70,10 | P 18,52 24,46 54,76 48,82 | P 24,64 36,76 16,94 6,84
swords = P 6,6 24,10 74,60 60,74 10,24 | P 94,6 76,10 26,60 40,74 90,24 | -L 4 40,54 54,40 | P 78,54 84,60 60,84 54,78 | P 22,54 16,60 40,84 46,78 | P 74,78 80,72 94,86 86,94 | P 26,78 20,72 6,86 14,94
bow = A 34,50,42,8,-70,70 | L 3 49,10 49,90 | L 5 8,50 88,50 | P 96,50 80,42 80,58 | P 4,42 16,42 22,50 16,58 4,58 10,50
axe = L 9 30,94 58,14 | P 46,14 66,20 90,14 92,34 80,52 56,46 38,38
hammer = P 16,16 70,16 84,30 70,42 16,42 | P 40,46 54,46 54,96 40,96
pickaxe = L 9 24,94 58,24 | P 10,26 34,10 62,10 84,26 95,54 76,36 58,26 36,24
wrench = P 8,26 22,40 36,36 40,22 26,8 44,4 58,18 56,36 92,72 92,86 86,92 72,92 36,56 18,58 4,44
shield = P 50,6 86,18 84,54 70,78 50,94 30,78 16,54 14,18 | -P 50,18 50,80 38,70 27,51 25,26
armor = P 22,8 38,12 50,20 62,12 78,8 94,28 80,42 78,92 22,92 20,42 6,28 | -L 4 50,24 50,88 | -L 4 24,56 76,56
helmet = P 12,54 16,30 34,12 66,12 84,30 90,54 90,66 62,66 56,56 12,62 | P 62,72 86,72 82,84 68,84
heart = P 50,90 10,48 6,28 18,12 36,10 50,24 64,10 82,12 94,28 90,48
healing = P 36,8 64,8 64,36 92,36 92,64 64,64 64,92 36,92 36,64 8,64 8,36 36,36
pulse = L 8 4,54 26,54 38,22 54,82 66,42 72,54 96,54
lightning = P 60,4 18,56 46,56 36,96 82,38 54,38
drop = P 50,4 74,42 80,62 70,84 50,94 30,84 20,62 26,42 | -L 5 34,62 40,76 50,82
fire = P 54,4 50,22 70,38 68,28 82,50 82,70 70,88 50,96 30,88 18,70 20,48 32,30 36,44 42,20 | -P 50,56 62,72 58,86 50,90 40,86 38,72
snow = L 7 50,6 50,94 | L 7 12,28 88,72 | L 7 12,72 88,28 | L 5 38,14 50,24 62,14 | L 5 38,86 50,76 62,86 | L 5 14,44 28,38 24,22 | L 5 86,56 72,62 76,78 | L 5 14,56 28,62 24,78 | L 5 86,44 72,38 76,22
skull = P 24,14 38,6 62,6 76,14 86,34 84,58 70,66 70,84 60,92 40,92 30,84 30,66 16,58 14,34 | -P 26,40 42,40 42,54 32,58 24,52 | -P 74,40 58,40 58,54 68,58 76,52 | -P 50,56 56,68 44,68 | -L 4 44,78 44,94 | -L 4 56,78 56,94
ghost = P 18,92 18,38 30,16 50,8 70,16 82,38 82,92 70,82 60,92 50,82 40,92 30,82 | -C 38,42,7,9 | -C 62,42,7,9
eye = P 4,50 24,28 50,18 76,28 96,50 76,72 50,82 24,72 | -C 50,50,22 | C 50,50,14 | -C 56,44,4
person = P 38,12 50,6 62,12 66,28 60,42 40,42 34,28 | P 14,94 16,68 34,52 66,52 84,68 86,94
people = P 42,20 50,14 58,20 60,34 56,44 44,44 40,34 | P 26,90 28,66 40,52 60,52 72,66 74,90 | P 14,32 22,26 30,32 30,44 26,50 18,50 14,44 | P 4,82 4,66 14,56 28,56 20,70 20,82 | P 86,32 78,26 70,32 70,44 74,50 82,50 86,44 | P 96,82 96,66 86,56 72,56 80,70 80,82
soldier = P 26,26 36,10 64,10 74,26 80,32 20,32 | P 32,36 68,36 66,50 56,58 44,58 34,50 | P 12,94 14,74 34,62 66,62 86,74 88,94 | -L 4 38,64 50,80 62,64
robot = P 46,4 54,4 54,18 46,18 | P 20,20 80,20 80,64 20,64 | -P 30,32 44,32 44,44 30,44 | -P 56,32 70,32 70,44 56,44 | -P 34,52 66,52 66,57 34,57 | P 8,32 16,32 16,52 8,52 | P 84,32 92,32 92,52 84,52 | P 28,70 72,70 80,94 20,94
monster = P 30,30 14,24 6,6 28,14 40,22 60,22 72,14 94,6 86,24 70,30 80,48 74,70 62,92 38,92 26,70 20,48 | -P 30,46 46,54 44,62 34,60 | -P 70,46 54,54 56,62 66,60 | -P 40,74 60,74 50,86
star = S 50,53,5,19,49
flag = P 16,6 25,6 25,96 16,96 | P 29,10 88,10 74,33 88,56 29,56
target = C 50,50,37 | -C 50,50,28 | P 46,4 54,4 54,30 46,30 | P 46,70 54,70 54,96 46,96 | P 4,46 30,46 30,54 4,54 | P 70,46 96,46 96,54 70,54 | C 50,50,6
objective = P 50,6 94,50 50,94 6,50 | -P 50,20 80,50 50,80 20,50 | P 50,34 66,50 50,66 34,50
pin = P 50,96 20,50 16,32 26,14 50,4 74,14 84,32 80,50 | -C 50,34,14
home = P 50,8 96,48 84,48 84,92 60,92 60,64 40,64 40,92 16,92 16,48 4,48
base = P 6,46 50,24 94,46 94,92 6,92 | -P 24,62 76,62 76,92 24,92 | P 30,68 70,68 70,74 30,74 | P 30,80 70,80 70,86 30,86 | P 47,4 53,4 53,24 47,24 | P 53,4 74,10 53,16
factory = P 6,92 6,44 30,58 30,44 54,58 54,44 74,56 74,12 88,12 94,92 | -P 18,70 30,70 30,80 18,80 | -P 40,70 52,70 52,80 40,80 | -P 62,70 74,70 74,80 62,80
castle = P 8,92 8,26 16,26 16,34 24,34 24,26 32,26 32,48 38,48 38,18 46,18 46,26 54,26 54,18 62,18 62,48 68,48 68,26 76,26 76,34 84,34 84,26 92,26 92,92 60,92 60,72 50,62 40,72 40,92
tent = P 50,8 96,90 62,90 50,62 38,90 4,90
mountain = P 4,88 36,24 52,52 64,34 96,88 | -P 36,38 45,52 39,57 34,50 27,57
danger = P 50,8 95,88 5,88 | -P 45,34 55,34 53,64 47,64 | -C 50,74,5.5
question = L 12 28,32 34,16 50,11 66,16 72,30 66,43 51,54 50,68 | C 50,86,8
exclamation = P 40,6 60,6 56,64 44,64 | C 50,84,10
info = C 50,16,10 | P 34,34 60,34 60,82 68,82 68,92 32,92 32,82 40,82 40,44 34,44
lock = P 16,44 84,44 84,92 16,92 | A 50,40,26,10,180,360 | P 24,38 34,38 34,48 24,48 | P 66,38 76,38 76,48 66,48 | -C 50,64,7 | -P 47,66 53,66 55,80 45,80
unlock = P 16,48 84,48 84,94 16,94 | A 50,34,26,10,180,360 | P 24,32 34,32 34,50 24,50 | -C 50,67,7 | -P 47,69 53,69 55,83 45,83
key = C 28,50,23 | -C 28,50,11 | P 48,44 96,44 96,72 85,72 85,56 76,56 76,66 66,66 66,56 48,56
chest = P 10,42 14,22 26,14 74,14 86,22 90,42 | P 10,48 40,48 40,60 60,60 60,48 90,48 90,88 10,88 | P 44,40 56,40 56,56 44,56
crate = P 8,8 92,8 92,92 8,92 | -P 18,18 82,18 82,82 18,82 | L 10 18,82 82,18 | P 22,22 66,22 22,66 | P 78,78 34,78 78,34 | -P 28,28 52,28 28,52 | -P 72,72 48,72 72,48
barrel = P 26,8 74,8 82,30 84,50 82,70 74,92 26,92 18,70 16,50 18,30 | -L 5 18,30 82,30 | -L 5 18,70 82,70 | -P 47,36 53,36 53,64 47,64
gem = P 26,12 74,12 96,40 50,92 4,40 | -L 4 8,40 92,40 | -L 4 34,40 50,86 | -L 4 66,40 50,86 | -L 4 34,40 42,14 | -L 4 66,40 58,14
crystal = P 42,4 60,18 60,80 48,96 32,82 32,20 | P 66,36 80,30 90,44 84,82 66,92 | P 28,48 16,42 8,54 14,82 28,88 | -L 4 45,8 45,90
coin = C 50,50,44 | -C 50,50,35 | C 50,50,30 | -P 45,34 55,34 55,66 45,66
coins = C 36,30,28,14 | -C 36,30,18,6 | P 8,36 14,44 36,49 58,44 64,36 64,46 56,54 36,58 16,54 8,46 | P 8,52 14,60 36,65 42,64 42,73 36,74 16,70 8,62 | C 66,66,28,14 | -C 66,66,18,6 | P 38,72 44,80 66,85 88,80 94,72 94,82 86,90 66,94 46,90 38,82
money = P 4,24 96,24 96,76 4,76 | -P 11,31 89,31 89,69 11,69 | C 50,50,14 | C 22,50,5 | C 78,50,5
ingot = P 28,30 72,30 92,76 8,76 | -L 4 20,50 80,50
stone = P 32,18 56,12 76,32 80,64 72,86 14,86 6,60 14,34 | -L 4 32,18 44,46 38,86 | -L 4 44,46 80,62 | P 84,66 94,68 98,86 78,86
wood = C 50,27,21 | -A 50,27,12,4,0,360 | C 27,70,21 | -A 27,70,12,4,0,360 | C 73,70,21 | -A 73,70,12,4,0,360
fuel = P 12,8 56,8 56,92 12,92 | -P 20,16 48,16 48,36 20,36 | L 7 58,56 70,56 70,82 82,82 82,34 68,18
gas_can = P 16,26 60,26 86,46 86,94 16,94 | P 20,8 48,8 48,20 40,20 40,15 28,15 28,20 20,20 | P 68,22 78,12 88,22 76,34 | -L 6 30,46 72,82 | -L 6 72,46 30,82
battery = P 10,28 82,28 82,72 10,72 | P 86,42 94,42 94,58 86,58 | -P 18,36 74,36 74,64 18,64 | P 22,40 36,40 36,60 22,60 | P 40,40 54,40 54,60 40,60
gear = Y 50,50,8,30,46,17 | C 50,50,35 | -C 50,50,14
backpack = A 50,20,14,7,180,360 | P 24,24 34,16 66,16 76,24 78,92 22,92 | P 8,50 18,46 18,88 8,86 | P 92,50 82,46 82,88 92,86 | -L 4 24,44 76,44 | -P 34,60 66,60 66,82 34,82 | P 39,65 61,65 61,77 39,77
bag = P 34,10 66,10 60,24 40,24 | P 38,29 62,29 84,54 88,78 74,92 26,92 12,78 16,54
basket = A 50,46,34,8,180,360 | P 6,46 94,46 94,56 6,56 | P 12,60 88,60 80,92 20,92 | -L 4 34,60 38,92 | -L 4 50,60 50,92 | -L 4 66,60 62,92 | -L 4 14,76 86,76
bucket = A 50,34,36,6,180,360 | P 12,34 88,34 78,92 22,92 | -L 5 16,46 84,46
cart = L 8 4,14 20,14 34,64 84,64 | P 26,24 94,24 84,56 34,56 | C 40,82,9 | C 76,82,9
potion = P 38,6 62,6 62,14 38,14 | P 41,18 59,18 59,38 84,76 76,94 24,94 16,76 41,38 | -P 34,60 66,60 72,70 28,70
flask = P 34,6 66,6 66,14 34,14 | P 40,18 60,18 60,40 88,86 82,94 18,94 12,86 40,40 | -C 44,74,5 | -C 58,82,4 | -C 56,62,3.5
food = P 18,6 24,6 24,30 28,30 28,6 34,6 34,30 38,30 38,6 44,6 44,38 36,48 36,94 26,94 26,48 18,38 | P 66,6 78,12 82,34 82,54 74,58 74,94 64,94
meat = P 40,14 62,6 84,14 94,36 86,58 64,68 46,62 34,74 36,84 28,92 20,88 18,82 10,80 8,72 16,64 26,66 38,54 32,36
drink = P 22,8 78,8 70,92 30,92 | -P 31,16 69,16 67,34 33,34
book = P 8,18 34,14 47,22 47,88 34,80 8,84 | P 92,18 66,14 53,22 53,88 66,80 92,84 | -L 4 18,34 38,32 | -L 4 18,48 38,46 | -L 4 82,34 62,32 | -L 4 82,48 62,46
scroll = P 22,14 78,14 78,86 22,86 | P 14,6 86,6 86,20 14,20 | P 14,80 86,80 86,94 14,94 | -L 5 34,34 66,34 | -L 5 34,48 66,48 | -L 5 34,62 56,62
document = P 18,6 62,6 84,28 84,94 18,94 | -L 6 32,42 70,42 | -L 6 32,58 70,58 | -L 6 32,74 56,74 | -L 4 60,8 60,30 82,30
mail = P 6,20 94,20 50,56 | P 6,30 50,66 94,30 94,82 6,82
radio = P 62,4 70,4 70,30 62,30 | P 24,30 76,30 76,94 24,94 | -P 32,38 68,38 68,54 32,54 | -L 5 34,66 66,66 | -L 5 34,78 66,78
phone = P 28,4 72,4 72,96 28,96 | -P 35,14 65,14 65,78 35,78 | -C 50,87,4.5
gamepad = P 24,28 76,28 92,48 96,78 84,84 68,66 32,66 16,84 4,78 8,48 | -P 24,42 30,42 30,48 36,48 36,54 30,54 30,60 24,60 24,54 18,54 18,48 24,48 | -C 66,54,4.5 | -C 76,45,4.5
camera = P 6,28 28,28 36,14 64,14 72,28 94,28 94,86 6,86 | -C 50,56,21 | C 50,56,14
display = P 6,12 94,12 94,72 6,72 | -P 14,20 86,20 86,64 14,64 | P 44,72 56,72 60,86 74,86 74,93 26,93 26,86 40,86
crown = P 6,26 28,46 50,12 72,46 94,26 84,72 16,72 | P 16,78 84,78 84,90 16,90
trophy = P 28,8 72,8 70,42 58,58 54,60 54,76 70,82 70,92 30,92 30,82 46,76 46,60 42,58 30,42 | L 6 28,16 10,16 14,38 32,46 | L 6 72,16 90,16 86,38 68,46
medal = P 26,4 44,4 54,30 40,36 | P 74,4 56,4 50,22 60,36 | C 50,64,30 | -S 50,65,5,8,19
gift = P 8,34 46,34 46,52 8,52 | P 54,34 92,34 92,52 54,52 | P 14,58 46,58 46,92 14,92 | P 54,58 86,58 86,92 54,92 | P 48,28 28,28 18,16 30,6 | P 52,28 72,28 82,16 70,6
boost = P 4,18 22,18 40,50 22,82 4,82 22,50 | P 32,18 50,18 68,50 50,82 32,82 50,50 | P 60,18 78,18 96,50 78,82 60,82 78,50
up = P 50,8 90,46 72,46 50,26 28,46 10,46 | P 50,44 90,82 72,82 50,62 28,82 10,82
down = P 50,92 90,54 72,54 50,74 28,54 10,54 | P 50,56 90,18 72,18 50,38 28,18 10,18
run = C 62,13,10 | L 11 56,30 46,56 | L 9 56,32 74,44 88,36 | L 9 54,32 34,34 24,50 | L 11 46,56 64,68 60,92 | L 11 45,58 34,74 12,74
boot = P 30,6 64,6 62,52 92,66 94,80 28,80 32,50 | P 28,85 94,85 94,94 28,94
check = P 6,54 20,40 40,60 80,14 94,28 40,88
cross = P 22,8 50,36 78,8 92,22 64,50 92,78 78,92 50,64 22,92 8,78 36,50 8,22
plus = P 41,10 59,10 59,41 90,41 90,59 59,59 59,90 41,90 41,59 10,59 10,41 41,41
minus = P 10,41 90,41 90,59 10,59
play = P 20,8 90,50 20,92
pause = P 20,10 42,10 42,90 20,90 | P 58,10 80,10 80,90 58,90
reload = A 50,50,40,11,-30,250 | P 98,42 70,40 86,18
sound = P 6,36 26,36 50,14 50,86 26,64 6,64 | A 50,50,24,8,-45,45 | A 50,50,42,8,-45,45
music = P 34,12 88,4 88,68 80,68 80,26 42,32 42,80 34,80 | C 28,80,14,11 | C 74,70,14,11
chat = P 8,10 92,10 92,70 48,70 28,92 28,70 8,70 | -C 30,40,6 | -C 50,40,6 | -C 70,40,6
bell = P 44,4 56,4 56,12 70,20 78,40 80,64 92,76 8,76 20,64 22,40 30,20 44,12 | P 40,82 60,82 56,94 44,94
hand = P 30,96 26,72 8,48 18,42 32,54 32,14 42,12 44,42 46,6 56,6 57,42 62,10 71,12 69,46 76,24 85,28 80,66 72,82 70,96
ball = C 50,50,44 | -P 50,32 67,45 61,65 39,65 33,45 | -L 4 50,32 50,8 | -L 4 67,45 90,36 | -L 4 61,65 76,84 | -L 4 39,65 24,84 | -L 4 33,45 10,36
puzzle = P 8,30 36,30 36,30 64,30 64,92 8,92 | C 36,22,13 | C 72,61,13 | P 30,22 42,22 42,34 30,34 | -C 8,61,11
sparkle = P 44,10 54,42 86,52 54,62 44,94 34,62 2,52 34,42 | P 80,4 85,19 98,24 85,29 80,44 75,29 62,24 75,19
brain = P 47,10 47,90 34,92 20,82 12,68 14,58 8,46 14,30 28,16 36,8 | P 53,10 53,90 66,92 80,82 88,68 86,58 92,46 86,30 72,16 64,8 | -L 4 47,36 32,34 26,46 | -L 4 47,64 34,66 | -L 4 53,36 68,34 74,46 | -L 4 53,64 66,66
oxygen = P 40,4 60,4 60,14 40,14 | P 30,30 40,18 60,18 70,30 70,94 30,94 | -L 5 32,46 68,46 | -L 5 32,78 68,78
chart = P 10,58 28,58 28,92 10,92 | P 41,36 59,36 59,92 41,92 | P 72,12 90,12 90,92 72,92
handcuffs = A 22,66,17,9,0,360 | A 78,66,17,9,0,360 | P 11,34 33,34 33,48 11,48 | P 67,34 89,34 89,48 67,48 | A 40,36,7,4,0,360 | A 50,30,7,4,0,360 | A 60,36,7,4,0,360
pills = L 34 30,70 70,30 | C 30,70,17 | C 70,30,17 | -L 5 36,36 64,64 | -L 17 58,42 70,30 | -C 70,30,8.5
bandage = L 32 26,74 74,26 | C 26,74,16 | C 74,26,16 | -L 4 32,44 56,68 | -L 4 44,32 68,56 | -C 43,50,2.8 | -C 50,43,2.8 | -C 57,50,2.8 | -C 50,57,2.8
potato = P 22,30 48,16 74,22 90,46 84,72 58,86 28,78 12,54 | -C 36,40,4 | -C 62,36,4.5 | -C 50,60,4 | -C 72,58,3.5 | -C 30,60,3
pie = P 10,50 22,34 42,26 58,26 78,34 90,50 | P 14,57 86,57 76,82 24,82 | -L 4 37,33 33,46 | -L 4 50,31 50,46 | -L 4 63,33 67,46
butterfly = P 47,46 32,14 10,12 6,36 20,50 47,52 | P 47,55 24,56 16,74 30,90 47,66 | P 53,46 68,14 90,12 94,36 80,50 53,52 | P 53,55 76,56 84,74 70,90 53,66 | L 5 50,30 50,82 | L 3 50,32 41,14 | L 3 50,32 59,14 | -C 23,30,6 | -C 77,30,6
beehive = P 40,6 60,6 70,21 30,21 | P 26,26 74,26 82,42 18,42 | P 14,47 86,47 88,63 12,63 | P 12,68 88,68 80,86 20,86 | -C 50,66,10
feather = P 90,8 90,34 74,58 52,74 34,78 24,92 14,94 12,86 26,70 30,48 46,26 68,12 | -L 4 24,80 74,26 | -L 4 48,56 64,62 | -L 4 58,45 78,50
keycard = P 6,20 94,20 94,80 6,80 | -P 6,31 94,31 94,43 6,43 | -P 16,54 38,54 38,70 16,70 | -L 4 50,58 84,58 | -L 4 50,68 72,68
wind = L 8 8,38 60,38 | A 60,26,12,8,180,450 | L 8 8,54 80,54 | A 80,42,12,8,200,450 | L 8 20,70 52,70 | A 52,82,12,8,270,540
parachute = P 6,46 12,26 30,12 50,7 70,12 88,26 94,46 | -C 20,48,13,8 | -C 50,48,14,8 | -C 80,48,13,8 | L 3 8,45 47,80 | L 3 35,45 49,80 | L 3 65,45 51,80 | L 3 92,45 53,80 | P 41,76 59,76 59,95 41,95
honey = P 26,8 74,8 74,20 26,20 | P 30,25 70,25 84,39 84,84 76,92 24,92 16,84 16,39 | -P 50,40 63,60 63,72 50,81 37,72 37,60
rope = L 9 20,34 80,26 | L 9 20,49 80,41 | L 9 20,64 80,56 | L 9 20,79 80,71 | C 20,34,4.5 | C 80,26,4.5 | C 20,49,4.5 | C 80,41,4.5 | C 20,64,4.5 | C 80,56,4.5 | C 20,79,4.5 | C 80,71,4.5 | A 50,28,16,8,190,340 | L 8 80,71 92,94
pelt = P 40,6 60,6 63,20 84,13 93,30 76,39 78,60 93,74 82,89 64,79 56,95 44,95 36,79 18,89 7,74 22,60 24,39 7,30 16,13 37,20
ground = P 4,42 24,30 40,37 58,26 78,35 96,29 96,86 4,86 | -C 24,56,5.5 | -C 47,50,4 | -C 70,58,6.5 | -C 38,72,4.5 | -C 86,74,4 | -C 58,75,3.5
stop = P 16,16 84,16 84,84 16,84
bone = L 15 32,68 68,32 | C 23,64,12 | C 36,77,12 | C 64,23,12 | C 77,36,12
scythe = L 8 24,94 64,12 | L 8 40,58 54,64 | P 66,8 60,22 38,26 20,36 6,54 12,28 30,12 48,6
pumpkin = C 24,60,18,27 | C 76,60,18,27 | -C 38,60,18,33 | -C 62,60,18,33 | C 38,60,15,30 | C 62,60,15,30 | -C 50,60,14,34 | C 50,60,11,32 | P 45,27 43,12 54,5 61,11 54,16 55,27
tomato = C 50,58,37,33 | -S 50,32,5,9,25 | S 50,30,5,6,19 | L 6 50,30 55,9
corn = C 50,42,17,38 | -L 3 44,2 44,82 | -L 3 56,2 56,82 | -L 3 30,20 70,20 | -L 3 30,34 70,34 | -L 3 30,48 70,48 | -L 3 30,62 70,62 | -P 50,98 20,80 14,42 40,62 50,80 60,62 86,42 80,80 | P 48,96 24,80 18,48 38,66 | P 52,96 76,80 82,48 62,66
todo = P 24,12 76,12 88,24 88,76 76,88 24,88 12,76 12,24 | -P 29,24 71,24 76,29 76,71 71,76 29,76 24,71 24,29
me = P 50,6 84,90 50,72 16,90
"""
