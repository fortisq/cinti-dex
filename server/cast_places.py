"""What a map, its horizon, its ground and its background life are made of. Only tables, no logic.

Written by looking at renders of the models and at the ground pictures. Things are words of
cast_data.NOUN_TABLE; to teach DEX a new kind of place, add a line to PLACES.
"""

from __future__ import annotations

from typing import NamedTuple

# ---------------------------------------------------------------------------
# How often a thing stands in a world. What stands there in numbers gets different looks,
# so that a street is not one house twenty times. Everything else is there once.
# ---------------------------------------------------------------------------

LOOKS = {
    4: "planet, tree, pine tree, palm tree, dead tree, snow tree, house, ruined house, townhouse, building, skyscraper, wrecked car, car",
    3: "rock, bush, crate, gravestone, cactus, rubble, market stall, container, grandstand, sign, flower, crystal, plant, dome, shop",
    # No fence, wall, barrier or street light: they stand in a row, and two kinds look wrong or leave gaps.
    2: "barrel, tent, boat, wagon, cart, pillar, hay bale, statue, log, stump, mushroom, fern, "
       "warehouse, van, truck, barricade, tank trap, bench, chest, banner, ship, bones, "
       "barn, flag, billboard, crop, pipe, torch, lantern, snow rock, grass, cherry tree, bamboo, tower",
}
# Whoever is one of many: a street is not one passer-by ten times, a herd not one sheep.
CROWD = {"civilian", "townsperson", "spectator", "kid"}
CROWD_LOOKS, HERD_LOOKS = 4, 2
MOST_CAST_LOOKS = 10             # further looks of the cast in one game
# How long the longest side of a thing may be, in metres (least, most), and for some the least height.
# Packs also hold a pebble
# called rock, a lamp head called street light and a landing pad on a sixty metre tower.
SIZES = {
    "rock": (0.8, 9, 0.5), "snow rock": (0.8, 9, 0.5), "lava rock": (0.8, 9, 0.5), "tree": (2.5, 24), "pine": (2.5, 26), "palm": (3, 20),
    "dead tree": (2.5, 20), "snow tree": (2.5, 24), "swamp tree": (3, 24), "cherry tree": (2, 20), "bush": (0.8, 5, 0.5), "fern": (0.4, 4, 0.25), "plant": (0.4, 6, 0.25),
    "grass": (0.3, 4), "flower": (0.25, 4), "log": (1, 12), "stump": (0.4, 4), "mushroom": (0.4, 9), "crystal": (0.5, 9), "shard": (0.15, 2.5), "seaweed": (0.4, 14), "coral": (0.6, 9),
    "cactus": (0.8, 9), "stalagmite": (1, 10), "ice": (0.8, 12), "crop": (1.2, 8, 0.6), "bamboo": (2, 15), "bones": (0.7, 6, 0.25),
    "building": (4, 60, 3.5), "skyscraper": (15, 130, 18), "house": (3.5, 30, 3.2), "ruined house": (4, 35, 3), "ruined building": (4, 60),
    "townhouse": (5, 45), "shop": (4, 35), "saloon": (6, 35), "church": (6, 45), "castle": (6, 80, 8), "castle wall": (3, 25, 2.5),
    "tower": (4, 40), "watchtower": (3, 25), "control tower": (6, 45), "barn": (6, 35), "silo": (5, 30), "windmill": (5, 30),
    "hangar": (8, 60), "factory": (7, 60), "barracks": (5, 50), "bunker": (2.5, 30), "temple": (3, 50), "lighthouse": (8, 60),
    "crane": (6, 95, 8), "landing pad": (5, 45), "gantry": (5, 45), "grandstand": (5, 60), "ferris wheel": (8, 50), "dome": (4, 60),
    "circus tent": (5, 50), "tent": (1.8, 18), "bridge": (4, 70), "dock": (4, 40), "gate": (2.5, 25), "water tower": (3, 30),
    "fuel tank": (2, 25), "shed": (2, 15), "mine entrance": (2.5, 20), "volcano": (15, 400), "gallows": (2, 9), "scaffold": (2, 25),
    "car": (2.8, 7), "van": (3.5, 9), "truck": (4, 16), "bus": (6, 20), "helicopter": (6, 30), "plane": (5, 50), "boat": (2, 25),
    "ship": (12, 70), "wrecked car": (2.5, 8), "shipwreck": (4, 60), "forklift": (1.8, 6), "tractor": (2, 8), "bulldozer": (3, 14),
    "cart": (1.2, 9), "wagon": (2, 9, 1.5), "stagecoach": (2, 9, 1.5), "scooter": (1, 3), "mine cart": (1, 5), "broken cart": (1.2, 8), "spaceship": (4, 60),
    "container": (3, 16), "crate": (0.5, 4, 0.4), "supply crate": (0.4, 4, 0.3), "barrel": (0.6, 3), "barrier": (1, 14), "barricade": (1, 14),
    "sandbag": (0.9, 12), "tank trap": (0.8, 5), "fence": (1, 12), "wall": (1.5, 20), "sign": (1, 9), "billboard": (2.5, 30),
    "street light": (2.5, 14, 2.5), "traffic light": (2.2, 9, 2.2), "bus stop": (2, 9, 2), "bench": (0.9, 4), "dumpster": (0.8, 6), "statue": (1.4, 16), "gravestone": (0.6, 4, 0.6), "pillar": (1.5, 18),
    "fountain": (1.2, 14), "market stall": (1.5, 9), "carnival stall": (1.8, 10), "banner": (1, 12), "flag": (1.2, 14),
    "torch": (0.35, 5, 0.3), "campfire": (0.5, 5), "generator": (0.8, 7), "radar": (1, 16), "chest": (0.5, 3, 0.3), "bell": (0.08, 4), "planet": (0.5, 100_000), "letter": (0.05, 1), "poster": (0.3, 5), "hot air balloon": (4, 60), "fighter ship": (2, 25),
    "carrier": (8, 100_000), "flagship": (8, 100_000), "space station": (8, 100_000), "cannon": (0.9, 6),
    "hay bale": (0.5, 6), "rubble": (1, 14), "pipe": (0.8, 14), "pallet": (0.7, 4), "plank": (0.8, 7), "candle": (0.15, 2.5),
    "coffin": (1.2, 5), "bed": (1.4, 5), "chair": (0.5, 4), "bookshelf": (0.9, 6), "umbrella": (1.4, 7, 1.8), "surfboard": (1, 5),
    "weapon rack": (0.8, 5), "catapult": (2, 14), "anchor": (0.6, 5), "trough": (0.7, 5), "tyre stack": (0.5, 6), "cone": (0.3, 2),
    "console": (0.6, 5), "computer": (0.6, 5), "server": (0.8, 5), "pot": (0.3, 3), "shield": (0.5, 3), "scarecrow": (1.2, 5),
    "driftwood": (0.6, 9), "reeds": (0.5, 6, 0.6), "vending machine": (1, 4), "mailbox": (0.5, 3), "hydrant": (0.4, 3), "sled": (0.6, 5),
    "forge": (0.8, 9), "anvil": (0.4, 3), "plough": (0.8, 5), "totem": (1, 12), "swing": (1, 8),
}
# A "big" one of these is made this high (metres) when DEX only has small ones: they have no scale of their own.
GROW = {"crystal": 2.4, "egg": 0.6, "dinosaur egg": 0.6, "mushroom": 1.6}
# Of these a longer or shorter piece is the same thing again; a further look must be another make.
IN_LENGTHS = {"barrier", "barricade", "fence", "wall", "castle wall", "sandbag", "container", "pipe"}
LENGTH_WORDS = {"long", "short", "small", "medium", "large", "half", "single", "double"}
# Crystals, bones and black rock look the same in every age, so any pack may lend them.
TIMELESS = {"palm", "crystal", "hot air balloon", "planet", "lava rock", "bones", "stalagmite", "ice", "coral", "seaweed", "reeds", "fern",
            "hospital bed", "wheelchair", "drip stand", "medical shelf"}
# What lies on the table of a card or board game. It comes out of the same packs whatever the place is, so that the
# words for the room never decide whether there are cards.
FOR_THE_TABLE = {"playing card", "deck of cards", "hand of cards", "dice", "poker chip", "stack of chips", "poker table", "blackjack table",
                 "roulette table", "craps table", "slot machine", "pool table", "fortune wheel", "chess set", "chess board",
                 "chess piece", "checkers board", "checkers piece", "dealer"}
TABLE_PACKS = ("Casino", "Horror Asylum")
# These come out of a grim pack too: a sickbed is a sickbed.
LENT = {"hospital bed", "wheelchair", "drip stand", "medical shelf", "patient"}
# Packs of a grim or broken world do not help out in a friendly one.
GRIM_PACKS = {"Apocalypse Pack", "Apocalypse Wasteland", "Boss Zombies", "City Zombies Pack", "Horror Mansion", "Horror Asylum",
              "Horror Carnival", "Horror Movie Set", "Dark Fantasy", "Dark Fortress", "Dark Fantasy Manor Map", "Gang Warfare Pack",
              "Woodland Apocalypse Map", "Goblin War Camp", "Werewolf", "Sci-Fi Horror"}
GRIM_THEMES = {"modern war", "world war", "zombie", "horror", "dark fantasy", "dungeon", "crime"}
# The most models one map or the whole world gets for one game (cast not counted).
MOST_THINGS, FEWEST_THINGS = 34, 26


class Place(NamedTuple):
    """One kind of place. The same place looks different in another time."""
    says: str                    # words in a map's name or description
    modern: str                  # what stands there, most telling first
    past: str
    future: str
    ground: str                  # a key of GROUNDS ...
    backdrop: str                # ... and of BACKDROPS; "" = what suits the theme
    past_ground: str = ""        # when it differs from `ground`
    future_ground: str = ""


PLACES = {
    "ruined town": Place(
        "", "ruined house, rubble, wrecked car, barricade, townhouse, street light, debris",
        "ruined house, rubble, broken cart, well, house, fence", "ruined building, rubble, wrecked car, barrier, container",
        "dirt", ""),
    "port": Place(
        "port, harbour, harbor, dock, docks, quay, shipyard, wharf, marina, pier, waterfront, naval",
        "container, crane, warehouse, boat, forklift, pallet, dock", "dock, boat, house, fishing net, anchor, crate, barrel",
        "container, crane, landing pad, generator, crate, pipe", "concrete", "industry", "cobbles", "metal floor"),
    "airport": Place(
        "airport, airfield, airbase, runway, airstrip, helipad, spaceport, launch",
        "hangar, control tower, plane, fuel tank, forklift, cone", "tent, tower, crate",
        "landing pad, control tower, container, generator, antenna", "concrete", "", "dirt", "metal floor"),
    "industry": Place(
        "factory, industrial, refinery, power plant, plant, warehouse, depot, mill, oil field, oil, scrapyard, junkyard, "
        "construction, building site, works, reactor, foundry",
        "warehouse, crane, container, pipe, generator, forklift, pallet, water tower",
        "forge, anvil, crate, barrel, cart, windmill", "generator, pipe, container, crane, antenna, dome",
        "concrete", "industry", "dirt", "metal floor"),
    "farm": Place(
        "farm, farmland, field, fields, barn, ranch, orchard, pasture, paddock, countryside, vineyard, crops, plantation",
        "barn, hay bale, fence, silo, tractor, crop, windmill, scarecrow", "barn, fence, crop, cart, hay bale, plough, windmill",
        "dome, crop, fence, generator, tractor", "grass", "hills"),
    "village": Place(
        "village, hamlet, settlement, homestead", "house, fence, well, shed, bench, mailbox",
        "house, well, market stall, cart, fence, hay bale", "habitat, container, antenna, generator", "grass", "",
        "village dirt", ""),
    "town": Place(
        "town, main street, square, suburb, neighbourhood, neighborhood, crossroads, high street, market, bazaar, plaza",
        "house, shop, car, street light, bench, dumpster, mailbox", "house, market stall, well, cart, banner, fountain, barrel",
        "building, vending machine, container, street light, billboard", "asphalt", "town", "cobbles", "metal floor"),
    "city": Place(
        "city, downtown, street, streets, boulevard, avenue, alley, rooftop, skyscraper, highway, metro, chinatown, "
        "district, mall, casino, strip",
        "skyscraper, car, street light, dumpster, billboard, hydrant, bench", "townhouse, market stall, fountain, statue, cart",
        "building, billboard, vending machine, street light, car, dumpster", "asphalt", "skyline", "cobbles", "metal floor"),
    "forest": Place(
        "forest, woods, woodland, treeline, grove, thicket, wood, pines, hunting", "tree, log, stump, bush, fern, mushroom, tent",
        "tree, log, stump, bush, mushroom, fern", "tree, mushroom, plant, log, crystal", "forest floor", "trees"),
    "jungle": Place(
        "jungle, rainforest, tropical", "palm tree, fern, plant, log, rock, ruin", "palm tree, fern, plant, statue, log, ruin",
        "plant, mushroom, tree, crystal", "jungle", "jungle"),
    "snow": Place(
        "snow, snowy, ice, icy, frozen, arctic, winter, glacier, tundra, frost, polar, ski",
        "snow tree, snow rock, log, cabin, sled, ice", "snow tree, snow rock, ice, log, campfire",
        "ice, snow rock, crystal, antenna, habitat", "snow", "snow"),
    "desert": Place(
        "desert, dune, dunes, canyon, oasis, sands, mesa, badlands, outback, gulch, wadi",
        "cactus, rock, bones, dead tree, tent, bush", "cactus, rock, bones, dead tree, tent, pillar",
        "rock, crystal, bones, antenna, dome", "desert", "desert"),
    "mine": Place(
        "mine, quarry, gold mine, pit, excavation", "mine cart, mine entrance, rubble, crane, bulldozer, shed",
        "mine cart, mine entrance, lantern, rubble, plank, crystal", "crystal, rock, crane, generator, container", "gravel", ""),
    "cave": Place(
        "cave, cavern, caves, grotto, lair, nest, burrow, den, hive",
        "stalagmite, rock, crystal, mushroom, bones, barrel", "stalagmite, crystal, mushroom, torch, bones, chest",
        "crystal, mushroom, stalagmite, rock, bones, plant", "cave floor", "none"),
    "tunnels": Place(
        "tunnel, tunnels, sewer, sewers, cellar, cellars, basement, underground, subway",
        "pipe, barrel, generator, crate, pallet, fence", "barrel, crate, pillar, torch, bones, chest",
        "pipe, generator, crate, console, barrel", "concrete", "none", "dungeon floor", "metal floor"),
    "dungeon": Place(
        "dungeon, crypt, catacomb, catacombs, tomb, vault, prison, cell, cells, labyrinth, maze",
        "pillar, fence, barrel, crate, coffin, candle", "pillar, torch, chest, coffin, statue, candle, bones",
        "pillar, crate, pipe, generator, console", "dungeon floor", "none"),
    "castle": Place(
        "castle, fortress, keep, citadel, palace, stronghold, throne, courtyard, fort, battlement, rampart",
        "castle wall, tower, banner, statue, cannon", "tower, castle wall, banner, statue, weapon rack, fountain, catapult",
        "tower, barrier, antenna, turret", "cobbles", ""),
    "graveyard": Place(
        "graveyard, cemetery, grave, graves, burial, churchyard", "gravestone, dead tree, coffin, statue, fence, church",
        "gravestone, dead tree, coffin, statue, candle, church", "gravestone, statue, dead tree", "dark grass", "dark hills"),
    "mansion": Place(
        "mansion, manor, asylum, hotel, corridor, corridors, haunted house, estate",
        "bed, chair, lamp, bookshelf, bathtub, wheelchair, table", "bed, chair, candle, bookshelf, table, statue",
        "console, bed, crate, pipe", "tiles", "none", "wooden floor", "metal floor"),
    "hospital": Place(
        "hospital, clinic, ward, infirmary, sickbay, operating room, operating theatre, emergency room, surgery, medical centre, medical center",
        "hospital bed, drip stand, wheelchair, medical shelf, chair, desk, plant", "bed, table, candle, shelf, bucket, chair",
        "hospital bed, console, drip stand, server, crate", "tiles", "none", "wooden floor", "metal floor"),
    "cafe": Place(
        "cafe, coffee shop, coffee house, diner, restaurant, bakery, canteen, bistro, pizzeria, ice cream parlour, tea house, tea room, bar, pub, "
        "tavern, inn, taproom",
        "table, chair, counter, menu board, plant, shelf", "table, bench, barrel, candle, chair, bookshelf",
        "table, chair, counter, vending machine", "tiles", "", "wooden floor", "metal floor"),
    "rooms": Place(
        "office, classroom, school, library, museum, apartment, flat, living room, bedroom, kitchen, bathroom, studio, workshop, "
        "theatre, theater, gym, supermarket, interior, indoors, hallway, hall",
        "table, chair, bookshelf, plant, lamp, desk, sofa", "table, chair, bookshelf, candle, chest, bed",
        "console, chair, server, crate, plant", "tiles", "", "wooden floor", "metal floor"),
    "carnival": Place(
        "carnival, fair, fairground, circus, amusement, theme park, festival",
        "circus tent, carnival stall, ferris wheel, popcorn cart, balloon, bench", "tent, market stall, banner, barrel, cart",
        "billboard, vending machine, crate", "dirt", "trees"),
    "beach": Place(
        "beach, island, coast, shore, lagoon, bay, cove, seaside, atoll, isle",
        "palm tree, boat, rock, shipwreck, umbrella, surfboard, driftwood", "palm tree, boat, rock, shipwreck, treasure chest, driftwood",
        "rock, plant, crystal, boat", "sand", "island"),
    "sea": Place(
        "sea, ocean, open water, waters, straits, armada", "boat, buoy, rock, shipwreck, dock", "ship, rock, shipwreck, boat, barrel, dock",
        "boat, crate, rock", "sand", "island"),
    "under water": Place(
        "underwater, under water, undersea, coral reef, reef, coral, sea floor, seabed, sea bed, ocean floor, sea bottom, deep sea, "
        "sunken, kelp forest, aquarium, diving, abyss",
        "coral, rock, seaweed, shipwreck, anchor, treasure chest", "coral, rock, seaweed, shipwreck, treasure chest, anchor",
        "coral, rock, seaweed, crystal, container", "sand", "none"),
    "river": Place(
        "river, lake, ford, waterfall, stream, valley, pond", "bridge, boat, reeds, log, rock, dock",
        "bridge, reeds, boat, log, rock", "bridge, plant, rock", "grass", "hills"),
    "swamp": Place(
        "swamp, marsh, bog, bayou, wetland, mire, marshland", "swamp tree, reeds, log, mushroom, shack, boat",
        "swamp tree, reeds, log, mushroom, dead tree, shack", "plant, mushroom, dead tree, log", "mud", "dark hills"),
    "volcano": Place(
        "volcano, volcanic, lava, magma, crater, ash, hell, inferno, underworld",
        "volcano, lava rock, dead tree, bones", "volcano, lava rock, dead tree, bones, pillar", "lava rock, crystal, crater, antenna",
        "lava rock", "dark hills"),
    "mountain": Place(
        "mountain, mountains, hill, hills, highland, highlands, cliff, cliffs, summit, peak, alpine, ridge, mountain pass",
        "pine tree, rock, log, tent, cabin, bush", "pine tree, rock, log, tower, campfire, bush", "rock, antenna, crystal, dome",
        "grass", "mountains"),
    "meadow": Place(
        "meadow, garden, gardens, park, grassland, plains, prairie, savanna, steppe",
        "flower, bush, bench, tree, fence, rock", "flower, bush, tree, rock, fence", "plant, flower, tree, rock", "grass", "hills"),
    "temple": Place(
        "temple, shrine, ruins, ancient, pyramid, sanctuary, monastery, altar, forgotten",
        "pillar, statue, ruin, rock, pot, fern", "pillar, statue, ruin, pot, torch, rock", "pillar, statue, crystal, rock",
        "cobbles", ""),
    "arena": Place(
        "arena, colosseum, stadium, ring, pit fight, boss", "barrier, grandstand, street light, flag",
        "pillar, banner, statue, weapon rack, torch", "barrier, turret, pillar, billboard", "dirt", "", "", "metal floor"),
    "racetrack": Place(
        "track, circuit, raceway, speedway, racetrack, grand prix, rally, drag strip, pit lane",
        "grandstand, tyre stack, barrier, gantry, billboard, cone, flag", "fence, flag, hay bale, banner",
        "billboard, barrier, light pole, building", "asphalt", ""),
    "space station": Place(
        "station, space station, ship, bridge deck, lab, laboratory, airlock, cargo bay, bunker, hangar bay, facility, deck",
        "bunker, sandbag wall, crate, generator, console", "crate, barrel, cannon, lantern",
        "console, crate, pipe, generator, barrel, server", "metal floor", "none", "wooden floor"),
    "planet": Place(
        "planet, moon, mars, asteroid, alien world, surface, colony, outpost, exoplanet, dunes of",
        "rock, antenna, dome, container", "rock, crystal, pillar", "rock, dome, antenna, crystal, plant, generator",
        "red sand", "mesas"),
    "camp": Place(
        "camp, encampment, base, military base, garrison, front line, frontline, trenches, trench, hideout",
        "tent, sandbag wall, guard tower, crate, barrel, barracks", "tent, campfire, weapon rack, crate, banner, wagon",
        "container, barrier, antenna, generator, turret", "", ""),
    "frontier": Place(
        "saloon, wild west, frontier, dusty town, boomtown, railway, railroad, ranch town",
        "house, water tower, wagon, barrel", "saloon, house, water tower, wagon, horse trough, gallows, church",
        "container, dome, antenna", "desert", "mesas"),
}

# Places with a roof. The host builds no walls and no ceiling; such a map lies in the dark, without sky,
# sun, hills and trees, and what stands there is lit by its own lamps and torches.
INDOORS = {"cave", "tunnels", "dungeon", "mansion", "hospital", "cafe", "rooms", "space station"}
# These always have one; the others only when a text says inside, corridor, cellar ...
ALWAYS_INDOORS = {"cave", "tunnels", "dungeon"}
INSIDE_WORDS = ("crypt, catacomb, catacombs, dungeon, cavern, grotto, tunnel, tunnels, sewer, sewers, cellar, cellars, basement, underground, subway, "
                "indoors, indoor, interior, inside, corridor, corridors, hallway, hallways, ceiling, burial chamber, throne room, "
                "great hall, engine room, living room, bedroom, kitchen, classroom, dining room, taproom, ward, operating room, "
                "airlock, on board, bridge deck, mine shaft, no windows, windowless, one room, single room, many rooms, ballroom, dance hall, "
                "museum, gallery, library, theatre, theater, cinema, supermarket, office, offices, tavern, bar room, casino, laboratory, lab, bunker, vault")
OUTSIDE_WORDS = ("outside, outdoors, outdoor, open air, open sky, courtyard, garden, gardens, rooftop, street, streets, sky, valley, hills, grounds, "
                 "terrace, forest, woods, field, fields, meadow, yard, square, sunny, sunshine, sunrise, sunset, sun, clouds, moonlight")

# "Snow" and "sand" in the text of a map are about its ground, whatever else stands there.
WEATHER_PLACES = (            # they count double
    "snow", "desert", "swamp", "volcano")

# ---------------------------------------------------------------------------
# Grounds: name -> (words in a setting, pack, picture). The first nine are cast_data's;
# LIGHT is how bright the picture is made (0..255), so that snow is white and mud is dark.
# ---------------------------------------------------------------------------

_MEADOW = "Synty/POLYGON - Meadow Forest - Nature Biome/POLYGON_NatureBiomes_MeadowForest_SourceFiles_v3.zip"
_KINGDOM = "Synty/POLYGON - Fantasy Kingdom Pack/POLYGON_Fantasy_Kingdom_SourceFiles_v6.zip"
_CASINO = "Synty/POLYGON - Casino/POLYGON_Casino_SourceFiles_v5.zip"
_NATURE = "Synty/POLYGON - Nature Pack/POLYGON_Nature_SourceFiles_v3.zip"
_WAR = "Synty/POLYGON - War Pack/POLYGON_War_SourceFiles_v4.zip"
_CYBER = "Synty/POLYGON - Sci-Fi Cyber City/POLYGON_CyberCity_SourceFiles_v4.zip"
_WASTELAND = "Synty/POLYGON - Apocalypse Wasteland/POLYGON_Apocalypse_Wasteland_SourceFiles_v4.zip"
_DARK = "Synty/POLYGON - Dark Fantasy/POLYGON_Dark_Fantasy_SourceFiles_v4.zip"
_MILITARY = "Synty/POLYGON - Military Pack/POLYGON_Military_SourceFiles_v5.zip"

# name -> (part of the pack's name, end of the picture's name); cast_world looks up the rest
GROUNDS = {
    "asphalt": ("Pro Racer", "Textures/ProRacer/Ground/Concrete_01.png"),
    "cobbles": ("Meadow Forest - Nature Biome", "Textures/Terrain/Cobblestone_Texture_01.png"),
    "gravel": ("Meadow Forest - Nature Biome", "Textures/Terrain/Gravel_Texture_01.png"),
    "forest floor": ("Meadow Forest - Nature Biome", "Textures/Terrain/Grass_Leaves_Texture_01.png"),
    "jungle": ("Tropical Jungle - Nature Biome", "Textures/Terrain/Grass_Texture_01.png"),
    "dark grass": ("Enchanted Forest - Nature Biome", "Textures/Grass_Enchanted_01.png"),
    "village dirt": ("Fantasy Village", "Textures/Terrain/Village_Dirt_01.png"),
    "cracked dirt": ("Meadow Forest - Nature Biome", "Textures/Terrain/Dirt_Cracked_Texture_01.png"),
    "red sand": ("Sci-Fi Frontier", "Textures/Ground/Sand_Orange_01.png"),
    "moon dust": ("Pirate Realm", "Textures/Terrain/Sand_01.png"),
    "alien grass": ("Sci-Fi Outpost Map", "Textures/Grass_Alien_01.png"),
    "lava rock": ("Arid Desert - Nature Biome", "Textures/Lavarock_Texture.png"),
    "ice": ("Alpine Mountain - Nature Biome", "Textures/IceSheet_Texture_01.png"),
    "metal floor": ("Sci-Fi Horror", "Textures/FloorTiles/Floor_Planel_01.png"),
    "dungeon floor": ("Dungeon Pack", "Textures/Dungeons_Texture_FloorTiles_01.png"),
    "cave floor": ("Swamp Marshland - Nature Biome", "Textures/Terrain/Mud_Rocks_Texture_01.png"),
    "wooden floor": ("Fantasy Village", "Textures/Buildings/FloorBoards_01.png"),
    "tiles": ("Horror Asylum", "Textures/Floors/Floor_Tiles_01.png"),
}
LIGHT = {
    "grass": 105, "dry grass": 110, "mud": 70, "dirt": 125, "sand": 165, "desert": 160, "snow": 215, "stone": 110,
    "concrete": 140, "asphalt": 80, "cobbles": 110, "gravel": 115, "forest floor": 95, "jungle": 90, "dark grass": 65,
    "village dirt": 125, "cracked dirt": 140, "red sand": 120, "moon dust": 140, "alien grass": 85, "lava rock": 45, "ice": 185,
    "metal floor": 105, "dungeon floor": 85, "cave floor": 60, "wooden floor": 105, "tiles": 120,
}
# Words in a map's name or weather that decide the ground before its place does.
GROUND_WORDS = (
    ("ice", "ice rink, frozen lake"), ("snow", "snow, snowy, winter, frozen, arctic, blizzard, glacier, tundra, frost, icy"),
    ("moon dust", "moon, lunar, asteroid"), ("red sand", "mars, martian, red planet"),
    ("lava rock", "volcano, volcanic, lava, magma, inferno, hell"), ("alien grass", "alien jungle, alien forest"),
    ("mud", "mud, muddy, swamp, marsh, bog, trench, trenches"), ("desert", "desert, dune, dunes, canyon, badlands"),
    ("sand", "beach, sandy"), ("cracked dirt", "wasteland, dried, drought"))

# ---------------------------------------------------------------------------
# Backdrops: what stands at the horizon. One piece is one model of (pack, file, picture, metres
# tall); several pieces of a line stand mixed in one ring. All were looked at from the ground.
# ---------------------------------------------------------------------------

_CITY = "Textures/Misc/Buildings_Background_{}.png"
_BLOCK = "FBX/Building/SM_Bld_Background_{}.fbx"


class Piece(NamedTuple):
    pack_id: str
    member: str
    texture: str
    height: float


def _pieces(pack: str, texture: str, *files: tuple[str, float]) -> tuple[Piece, ...]:
    return tuple(Piece(pack, member, texture, height) for member, height in files)


BACKDROPS = {
    "mountains": _pieces(_KINGDOM, "Textures/PolygonFantasyKingdom_Texture_01_A.png",
                         ("FBX/SM_Generic_Mountains_Grass_01.fbx", 45), ("FBX/SM_Generic_Mountains_Grass_02.fbx", 40)),
    "snow": _pieces(_KINGDOM, "Textures/PolygonFantasyKingdom_Texture_01_A.png",
                    ("FBX/SM_Generic_Mountains_Snow_01.fbx", 50), ("FBX/SM_Generic_Mountains_Snow_02.fbx", 45)),
    "hills": _pieces(_NATURE, "Textures/PolygonNature_01.png", ("FBX/SM_Terrain_Mountain_03.fbx", 18))
             + _pieces(_WAR, "Source Files/Textures/PolygonWar_Texture_01_A.png",
                       ("Source Files/FBX/SM_Env_Mountain_Background_01.fbx", 14)),
    "island": _pieces(_NATURE, "Textures/PolygonNature_01.png",
                      ("FBX/SM_Terrain_Mountain_01.fbx", 48), ("FBX/SM_Terrain_Mountain_02.fbx", 42)),
    "desert": _pieces(_MILITARY, "Textures/PolygonMilitary_Texture_01_A.png",
                      ("Fbx/SM_Env_Mountain_05.fbx", 34), ("Fbx/SM_Env_Mountain_06.fbx", 28)),
    "mesas": _pieces(_WASTELAND, "Textures/Alts/PolygonApocalypseWasteland_01_A.png",
                     ("FBX/Environment/SM_Env_Butte_Mountain_01.fbx", 45), ("FBX/Environment/SM_Env_Butte_Mountain_02.fbx", 28)),
    "dark hills": _pieces(_DARK, "Textures/Alts/PolygonDarkFantasy_Texture_01_A.png",
                          ("FBX/Environment/SM_Env_BackgroundHill_01.fbx", 42), ("FBX/Environment/SM_Env_BackgroundHill_02.fbx", 36)),
    "trees": _pieces(_WAR, "Source Files/Textures/PolygonWar_Texture_01_A.png",
                     ("Source Files/FBX/SM_Env_Tree_Background_Patch_02.fbx", 13),
                     ("Source Files/FBX/SM_Env_Tree_Background_Patch_03.fbx", 13)),
    "skyline": (Piece(_CASINO, _BLOCK.format("09"), _CITY.format("05"), 56), Piece(_CASINO, _BLOCK.format("01"), _CITY.format("03"), 70),
                Piece(_CASINO, _BLOCK.format("08"), _CITY.format("05"), 33)),
    "town": (Piece(_CASINO, _BLOCK.format("10"), _CITY.format("01"), 29), Piece(_CASINO, _BLOCK.format("11"), _CITY.format("02"), 18)),
    "industry": (Piece(_CASINO, _BLOCK.format("11"), _CITY.format("02"), 18), Piece(_CASINO, _BLOCK.format("04"), _CITY.format("06"), 49),
                 Piece(_CASINO, _BLOCK.format("10"), _CITY.format("01"), 29)),
    "future city": _pieces(_CYBER, "Textures/Alts/PolygonCyberCity_Texture_01_A.png",
                           ("FBX/Buildings/SM_Bld_Background_Building_01.fbx", 62), ("FBX/Buildings/SM_Bld_Background_Building_02.fbx", 55),
                           ("FBX/Buildings/SM_Bld_Background_Building_03.fbx", 70)),
    "none": (),
}
BACKDROPS["jungle"] = BACKDROPS["island"]
# In another time a horizon looks different: no glass towers behind a castle, no factory behind a farm.
COSY_THEMES = {"farm", "toys"}
BACKDROP_IN = {
    "past": {"skyline": "mountains", "town": "mountains", "industry": "hills", "future city": "mountains"},
    "cosy": {"skyline": "hills", "town": "hills", "industry": "hills"},
    "future": {"skyline": "future city", "town": "future city", "industry": "future city", "mountains": "mesas"},
}
# What stands behind a world of this theme when the place itself does not say.
THEME_BACKDROP = {
    "modern war": "trees", "world war": "trees", "space": "mesas", "cyberpunk": "future city", "mech": "mesas",
    "fantasy": "mountains", "dungeon": "none", "dark fantasy": "dark hills", "viking": "snow", "samurai": "mountains",
    "pirate": "island", "western": "mesas", "egypt": "desert", "ancient": "hills", "zombie": "town", "horror": "dark hills",
    "crime": "skyline", "racing": "hills", "farm": "hills", "toys": "hills", "city": "skyline", "wilderness": "mountains",
}

# ---------------------------------------------------------------------------
# Background life: who is about when nobody plays. Animals are names in cast_animals.
# ---------------------------------------------------------------------------

# More things for when a world of this theme has room left.
FILL = {
    "city": "shop, billboard, mailbox, hydrant, barrier, van, skyscraper, tree, flower, cone, pallet",
    "nature": "tree, rock, bush, log, stump, flower, grass, fence, crate, barrel, sign, fern, rubble",
    "future": "rock, crate, container, plant, pipe, console, crystal, sign, barrel, dome, flower, generator",
}
FILL |= dict.fromkeys(("cyberpunk", "space", "mech"), FILL["future"]) | dict.fromkeys(("crime", "racing"), FILL["city"])
THEME_LIFE = {
    "modern war": "refugee, stray dog, civilian, hawk", "world war": "civilian, stray dog, horse, hawk",
    "space": "robot dog, astronaut, engineer", "cyberpunk": "civilian, robot dog, robot, car", "mech": "robot dog, worker, car",
    "fantasy": "villager, chicken, merchant, horse", "dungeon": "rat, bat, spider", "dark fantasy": "villager, rat, bat, wolf",
    "viking": "villager, goat, husky, deer", "samurai": "villager, horse, chicken, cat", "pirate": "sailor, chicken, merchant, hawk",
    "western": "townsperson, horse, vulture, chicken", "egypt": "villager, goat, vulture, cat", "ancient": "civilian, goat, chicken, merchant",
    "zombie": "stray dog, rat, vulture, raccoon", "horror": "rat, bat, stray cat", "crime": "civilian, car, stray dog, cat",
    "racing": "spectator, mechanic, hawk, dog", "farm": "chicken, cow, sheepdog, farmer", "toys": "kid, dog, cat, rabbit",
    "city": "civilian, car, dog, cat", "wilderness": "deer, rabbit, fox, hawk",
}
# These decide before the theme does: no villagers on a dinosaur island.
PLACE_LIFE = {
    "dinosaur": "triceratops, parasaurolophus, apatosaurus, stegosaurus", "snow": "fox, rabbit, deer, wolf",
    "forest": "deer, rabbit, fox, hawk", "jungle": "frog, snake, boar", "farm": "chicken, cow, sheepdog, pig",
    "port": "worker, stray cat, rat, dog", "swamp": "frog, snake, rat", "cave": "bat, rat, spider", "dungeon": "rat, bat, spider",
    "desert": "vulture, coyote, snake", "sea": "dolphin, fish, shark", "graveyard": "rat, bat, cat",
    "hospital": "nurse, patient", "cafe": "civilian", "rooms": "civilian", "tunnels": "rat, bat, spider", "under water": "fish, shark, dolphin, whale",
}
# Alive, but nobody the size of a hand comes as big as a dog without a reason.
NOT_LIFE = {"wasp", "slime", "dragon", "hellhound", "butterfly", "bee"}
# Birds of the background circle thirteen metres up, where nobody sees an insect.
SMALL_FLYERS = {"butterfly", "bee"}
LIFE_COUNT = (3, 4)              # how many kinds a world gets: without and with own words in the template
LIFE_MODELS = 10                 # and how many models, further looks counted
PEOPLE_LOOKS = 4                 # so many of them for one kind of people
