"""Animals and monsters DEX owns that are alive: which file, which body, how tall, how it moves.

Every line was looked at in pictures. A living thing that is not in this table is not found by
its name in the packs either: "cow" there is a cow skull, "chicken" a piece of meat, "bear" a rug.

Two drawing styles: Synty's (POLYGON and SIMPLE packs, painted by a picture) and Quaternius'
(plain colours, free licence CC0). Both are flat shaded and simple, so they stand side by side.
The movements are pieces of the artist's own take; the frames come from Synty's Unity packs.
"""

from __future__ import annotations

from typing import NamedTuple

from cast_words import phrase, phrases, words


class Source(NamedTuple):
    """One file with a skeleton and its movements."""
    pack: str
    member: str
    texture: str | None                  # None: painted with plain colours, DEX makes a picture
    clips: dict[str, dict]               # movement -> {"from", "to"} | {"take"} | {"pack", "member"}
    turn: float | None = None            # degrees to turn it so that it looks forward; None: by its bones
    flap: bool | str = False             # a bird without a skeleton: DEX gives it wings that beat; "loose": only
                                         # what sticks out of its body beats, for a body as fat as a bee's


class Animal(NamedTuple):
    says: str                            # what people call it, first word = its name
    source: str
    bodies: tuple[str, ...]              # different looks of it, first = the usual one; "Bat+Eyes" is one of two parts
    height: float                        # metres to the highest point while it stands
    moves: str = "walk"                  # walk, hop, fly, swim
    textures: tuple[str, ...] = ()       # one per body, when they are painted differently
    white: bool = False                  # DEX paints it white: a polar bear is a brown one in snow colours


def _frames(**pieces: tuple[int, int]) -> dict[str, dict]:
    return {name: {"from": first, "to": last} for name, (first, last) in pieces.items()}


def _takes(prefix: str, **takes: str) -> dict[str, dict]:
    return {name: {"take": prefix + take} for name, take in takes.items()}


_FARM = "Synty/SIMPLE - Farm Animals/SIMPLE_Farm_Animals_SourceFiles.zip"
_FOREST = "Synty/SIMPLE - Forest Animals/SIMPLE_Forest_Animals_SourceFiles_v2.zip"
_CATS = "Synty/SIMPLE - Cats/SIMPLE_Cats_SourceFiles_v2.zip"
_DOGS = "Synty/POLYGON - Dog Pack/POLYGON_Dogs_SourceFiles_v2.zip"
_FREE = "FreeAssets/Quaternius/"
_ZOO = _FREE + "LowPoly Animated Animals/Farm Animals Animated by Quaternius.zip"
_DINOS = _FREE + "Animated LowPoly Dinosaurs/Dinosaur Animated Pack - Dec 2018.zip"
_FISH = _FREE + "LowPoly Animated Fish/Fish Pack Animated by Quaternius.zip"
_MONSTERS = _FREE + "LowPoly Animated Monsters/Monster Pack Animated by Quaternius.zip"
_SMALL = _FREE + "LowPoly Animated Easy Enemies/Easy Animated Enemy Pack - Jan 2019.zip"

_PIRATE = "Synty/POLYGON - Pirate Pack/POLYGON_Pirate_Pack_SourceFiles_v5.zip"
_ALPINE = "Synty/POLYGON - Alpine Mountain - Nature Biome/POLYGON_NatureBiomes_AlpineMountain_SourceFiles_v3.zip"
_DESERT = "Synty/POLYGON - Arid Desert - Nature Biome/POLYGON_NatureBiomes_AridDesert_SourceFiles_v3.zip"
_KINGDOM = "Synty/POLYGON - Fantasy Kingdom Pack/POLYGON_Fantasy_Kingdom_SourceFiles_v6.zip"
_VILLAGE = "Synty/POLYGON - Fantasy Village/POLYGON_Fantasy_Village_SourceFiles_v3.zip"

_FARM_PICTURE = "SourceFiles/Textures/SimpleAnimalsFarm.png"
_FOREST_PICTURE = "SourceFiles/Textures/SimpleForestAnimalsTexture.png"


def _dog_clip(folder: str, name: str) -> dict:
    return {"pack": _DOGS, "member": f"FBX/Animations/{folder}/_POLYGON_Dog_{name}.fbx"}


def _dino(name: str, long: str = "", death: str = "") -> Source:
    long = long or name
    return Source(_DINOS, f"Dinosaur Animated Pack - Dec 2018/FBX/{name}.fbx", None, {
        **_takes(f"{long}_", idle="Idle", walk="Walk", run="Run", attack="Attack"),
        "death": {"take": death or f"{long}_Death"}})


SOURCES: dict[str, Source] = {
    "farm-birds": Source(_FARM, "SourceFiles/FBX/SA_Animal_Birds.fbx", _FARM_PICTURE,
                         _frames(idle=(1, 120), walk=(130, 160), run=(170, 187), eat=(200, 320))),
    "chick": Source(_FARM, "SourceFiles/FBX/SA_Animal_Chick.fbx", _FARM_PICTURE,
                    _frames(idle=(1, 120), walk=(130, 140), eat=(150, 270))),
    "cattle": Source(_FARM, "SourceFiles/FBX/SA_Animal_CowBull.fbx", _FARM_PICTURE,
                     _frames(idle=(1, 120), walk=(130, 170), run=(180, 204), eat=(210, 330))),
    "goats": Source(_FARM, "SourceFiles/FBX/SA_Animal_GoatSheep.fbx", _FARM_PICTURE,
                    _frames(idle=(1, 120), walk=(130, 165), run=(180, 195), eat=(210, 330))),
    "horses": Source(_FARM, "SourceFiles/FBX/SA_Animal_Horse.fbx", _FARM_PICTURE,
                     _frames(idle=(160, 280), walk=(30, 59), run=(1, 24), eat=(70, 160))),
    "pigs": Source(_FARM, "SourceFiles/FBX/SA_Animal_Pig.fbx", _FARM_PICTURE,
                   _frames(idle=(1, 120), walk=(130, 160), run=(170, 205), eat=(210, 330))),
    "bears": Source(_FOREST, "SourceFiles/FBX/Bear/Bear.fbx", _FOREST_PICTURE,
                    _frames(idle=(1, 120), walk=(130, 170), run=(180, 204), eat=(210, 330))),
    "boars": Source(_FOREST, "SourceFiles/FBX/Boar/Boar.fbx", _FOREST_PICTURE,
                    _frames(idle=(1, 120), walk=(130, 160), run=(170, 205), eat=(210, 330))),
    "deer": Source(_FOREST, "SourceFiles/FBX/Deer/Deer.fbx", _FOREST_PICTURE,
                   _frames(idle=(160, 280), walk=(30, 59), run=(1, 24), eat=(70, 160))),
    "foxes": Source(_FOREST, "SourceFiles/FBX/Fox/Fox.fbx", _FOREST_PICTURE,
                    _frames(idle=(1, 120), walk=(130, 165), run=(180, 195), eat=(210, 330))),
    "rabbits": Source(_FOREST, "SourceFiles/FBX/Rabbit/Rabbit.fbx", _FOREST_PICTURE,
                      _frames(idle=(70, 150), walk=(40, 61), run=(1, 28), eat=(170, 250))),
    "cats": Source(_CATS, "SourceFiles/FBX/SimpleCats.fbx", "SourceFiles/Textures/SimpleCats.png",
                   _frames(idle=(1, 120), walk=(130, 165), run=(180, 195), eat=(210, 330),
                           sit=(390, 440), attack=(620, 655))),
    "dogs": Source(_DOGS, "FBX/Unity_SK_Animals_Dog_01.fbx", "Textures/PolygonDog_Wolf_01.png", {
        "idle": _dog_clip("Locomotion", "Locomotion_Standing"),
        "walk": _dog_clip("Locomotion", "Locomotion_Walking"),
        "run": _dog_clip("Locomotion", "Locomotion_Running"),
        "attack": _dog_clip("Attack", "Attack_Bite"), "hit": _dog_clip("Attack", "Attack_Hit"),
        "death": _dog_clip("Death", "Death_Standing"),
        "eat": _dog_clip("Actions_Standing", "Action_Standing_Eat"),
        "look": _dog_clip("Actions_Standing", "Action_Standing_Sniff"),
        "sit": _dog_clip("Sit", "Sitting")}),
    "zebra": Source(_ZOO, "FBX/Zebra.fbx", None,
                    _takes("", idle="Idle", walk="Walk", run="Run", death="Death")),
    "llama": Source(_ZOO, "FBX/Llama.fbx", None, _takes("", idle="Idle", walk="Jump")),
    "apatosaurus": _dino("Apatosaurus", death="Stegosaurus_Death"),
    "parasaurolophus": _dino("Parasaurolophus"),
    "stegosaurus": _dino("Stegosaurus"),
    "trex": _dino("Trex", "TRex"),
    "triceratops": _dino("Triceratops"),
    "velociraptor": _dino("Velociraptor"),
    **{name: Source(_FISH, f"FBX/{file}.fbx", None, _takes("", idle="Swim", walk="Swim"))
       for name, file in (("dolphin", "Dolphin"), ("fish1", "Fish1"), ("fish2", "Fish2"), ("fish3", "Fish3"),
                          ("ray", "Manta ray"), ("whale", "Whale"))},
    "shark": Source(_PIRATE, "FBX/Characters/Shark.fbx", "Textures/PolygonPirates_01_A.png",
                    _takes("", idle="Take 001", walk="Take 001"), 0),
    "hawk": Source(_ALPINE, "FBX/FX/FX_Hawk_01.fbx", "Textures/FX/HawkWing_Tex_01.png",
                   _frames(idle=(0, 48), walk=(0, 48)), 0, True),
    "vulture": Source(_DESERT, "FBX/FX/FX_Vulture_01.fbx", "Textures/FX/Vulture_Wing_Tex_01.png",
                      _frames(idle=(0, 48), walk=(0, 48)), 0, True),
    # Whole insects that lie in the packs as things, wings spread to the sides and head forward like the hawk.
    "butterfly": Source(_KINGDOM, "FBX/SM_Item_Butterfly_01.fbx", "Textures/PolygonFantasyKingdom_Texture_01_A.png",
                        _frames(idle=(0, 48), walk=(0, 48)), 0, True),
    "bee": Source(_VILLAGE, "FBX/FX/FX_Bee_01.fbx", "Textures/Alts/PolygonFantasyVillage_01_A.png",
                  _frames(idle=(0, 48), walk=(0, 48)), 0, "loose"),
    "bat": Source(_MONSTERS, "FBX/Bat.fbx", None, _takes(
        "Bat_", idle="Flying", walk="Flying", attack="Attack2", hit="Hit", death="Death")),
    "dragon": Source(_MONSTERS, "FBX/Dragon.fbx", None, _takes(
        "Dragon_", idle="Flying", walk="Flying", attack="Attack2", hit="Hit", death="Death")),
    "slime": Source(_MONSTERS, "FBX/Slime.fbx", None, _takes(
        "Slime_", idle="Idle", walk="Walk", attack="Attack", death="Death"), 0),
    "frog": Source(_SMALL, "Easy Animated Enemy Pack - Jan 2019/FBX/Frog.fbx", None, _takes(
        "Frog_", idle="Idle", walk="Jump", attack="Attack", death="Death")),
    "rat": Source(_SMALL, "Easy Animated Enemy Pack - Jan 2019/FBX/Rat.fbx", None, _takes(
        "Rat_", idle="Idle", walk="Walk", run="Run", attack="Attack", death="Death")),
    "snake": Source(_SMALL, "Easy Animated Enemy Pack - Jan 2019/FBX/Snake.fbx", None, _takes(
        "Snake_", idle="Idle", walk="Walk", attack="Attack")),
    "spider": Source(_SMALL, "Easy Animated Enemy Pack - Jan 2019/FBX/Spider.fbx", None, _takes(
        "Spider_", idle="Idle", walk="Walk", attack="Attack", death="Death")),
    "wasp": Source(_SMALL, "Easy Animated Enemy Pack - Jan 2019/FBX/Wasp.fbx", None, _takes(
        "Wasp_", idle="Flying", walk="Flying", attack="Attack", death="Death")),
}


def _breeds(*names: str) -> dict:
    return {"bodies": tuple(f"SK_Animal_Dog_{name}_01" for name in names),
            "textures": tuple(f"Textures/PolygonDog_{name.replace('_Collar', '').replace('Scifi', 'Sci-fi')}_01.png"
                              for name in names)}


ANIMALS: tuple[Animal, ...] = (
    Animal("cow, cattle, calf, dairy cow", "cattle", ("SA_Animals_Cow_White", "SA_Animals_Cow_Brown"), 1.55),
    Animal("bull, ox, oxen, buffalo, bison", "cattle", ("SA_Animals_Bull_Brown", "SA_Animals_Bull_Black"), 1.65),
    Animal("chicken, hen, poultry", "farm-birds", ("SA_Animals_Chicken_White", "SA_Animals_Chicken_Brown"), 0.42),
    Animal("rooster, cock, cockerel", "farm-birds", ("SA_Animals_Rooster_Brown", "SA_Animals_Rooster_Black"), 0.52),
    Animal("chick, baby chicken, duckling", "chick", ("SA_Animal_Chick",), 0.14),
    Animal("duck, goose, geese, mallard", "farm-birds",
           ("SA_Animals_Duck_Green", "SA_Animals_Duck_White", "SA_Animals_Duck_Brown"), 0.42),
    Animal("sheep, lamb, ram, ewe", "goats", ("SA_Animals_Sheep_White", "SA_Animals_Sheep_Black"), 1.0),
    Animal("goat", "goats", ("SA_Animals_Goat_White",), 0.95),
    Animal("horse, pony, stallion, mare, foal, mustang, steed, donkey, mule", "horses",
           ("SA_Animal_Horse_Brown", "SA_Animal_Horse_Black", "SA_Animal_Horse_Palomino",
            "SA_Animal_Horse_Grey"), 2.0),
    Animal("pig, piglet, hog, swine, sow", "pigs", ("SA_Animal_Pig",), 0.85),
    Animal("polar bear, white bear, ice bear", "bears", ("SM_Bear_01",), 1.55, white=True),
    Animal("bear, grizzly, brown bear, black bear", "bears", ("SM_Bear_01", "SM_Bear_02", "SM_Bear_03"), 1.45),
    Animal("boar, wild boar, warthog", "boars", ("SM_Boar_01", "SM_Boar_02", "SM_Boar_03"), 0.95),
    Animal("deer, doe, fawn", "deer", ("SM_Doe_02", "SM_Stag_01", "SM_Doe_03"), 1.5),
    Animal("stag, buck, reindeer", "deer", ("SM_Stag_01", "SM_Stag_02", "SM_Stag_03"), 1.8),
    Animal("moose, elk", "deer", ("SM_Moose_Male_01", "SM_Moose_Female_02", "SM_Moose_Male_03"), 2.2),
    Animal("fox", "foxes", ("SM_Fox_01", "SM_Fox_03", "SM_Fox_02"), 0.6),
    Animal("raccoon, racoon, badger", "foxes", ("SM_Raccoon_01", "SM_Raccoon_02"), 0.5),
    Animal("skunk", "foxes", ("SM_Skunk_01", "SM_Skunk_02"), 0.5),
    Animal("rabbit, bunny, hare", "rabbits", ("SM_Rabbit_02", "SM_Rabbit_01", "SM_Rabbit_03"), 0.35),
    Animal("cat, kitten, stray cat", "cats", ("SM_Tabby_01", "SM_Siamese_01", "SM_RussianBlue_01"), 0.38),
    Animal("wolf, dire wolf, warg", "dogs", height=1.05, **_breeds("Wolf", "Coyote")),
    Animal("coyote, jackal, hyena, dingo", "dogs", height=0.85, **_breeds("Coyote", "Wolf")),
    Animal("dog, puppy, hound, stray dog, guard dog, farm dog, sheepdog", "dogs", height=0.8,
           **_breeds("GermanShepherd", "Labrador", "Husky")),
    Animal("husky, sled dog", "dogs", height=0.8, **_breeds("Husky")),
    Animal("hellhound, hell hound, demon dog, cerberus", "dogs", height=1.3, **_breeds("HellHound")),
    Animal("zombie dog, undead dog, infected dog", "dogs", height=0.85,
           **_breeds("Zombie_Doberman", "Zombie_GermanShepherd")),
    Animal("robot dog, cyber dog, robodog", "dogs", height=0.9, **_breeds("Robot", "Scifi")),
    Animal("zebra", "zebra", ("Zebra",), 1.7),
    Animal("llama, alpaca", "llama", ("Llama",), 1.7, "hop"),
    Animal("apatosaurus, brachiosaurus, brontosaurus, diplodocus, sauropod, long neck", "apatosaurus", ("Cylinder",), 6.0),
    Animal("parasaurolophus, hadrosaur, duckbill, iguanodon", "parasaurolophus", ("Parasaurolophus",), 4.0),
    Animal("stegosaurus, ankylosaurus", "stegosaurus", ("Stegosaurus",), 4.0),
    Animal("tyrannosaurus, t rex, trex, tyrannosaurus rex, rex, giganotosaurus, spinosaurus, allosaurus",
           "trex", ("Trex",), 4.5),
    Animal("triceratops, styracosaurus", "triceratops", ("Triceratops",), 3.0),
    Animal("velociraptor, raptor, deinonychus, utahraptor, dilophosaurus, dinosaur, dino",
           "velociraptor", ("Velociraptor",), 1.6),
    Animal("dolphin, porpoise", "dolphin", ("Dolphin",), 0.8, "swim"),
    Animal("fish, trout, salmon, cod, tuna, school of fish", "fish1", ("Fish",), 0.22, "swim"),
    Animal("tropical fish, reef fish", "fish2", ("Fish2",), 0.2, "swim"),
    Animal("clownfish, clown fish", "fish3", ("ClownFish",), 0.12, "swim"),
    Animal("manta, manta ray, ray, stingray", "ray", ("MantaRay",), 0.4, "swim"),
    Animal("shark, great white, megalodon", "shark", ("SK_Creature_Shark_01",), 1.6, "swim"),
    Animal("hawk, eagle, falcon, bird of prey, kite", "hawk", ("FX_Hawk",), 0.14, "fly"),
    Animal("vulture, buzzard, condor", "vulture", ("FX_Vulture",), 0.13, "fly"),
    Animal("whale, orca, humpback", "whale", ("Whale",), 5.0, "swim"),
    Animal("bat, vampire bat, giant bat", "bat", ("Bat+Eyes",), 0.7, "fly"),
    Animal("dragon, wyvern, drake", "dragon", ("Dragon+Eyes",), 3.5, "fly"),
    Animal("slime, blob, ooze", "slime", ("Slime",), 0.9),
    Animal("frog, toad", "frog", ("Frog",), 0.18, "hop"),
    Animal("rat, mouse, mice, rodent, sewer rat, giant rat", "rat", ("Rat",), 0.25),
    Animal("snake, serpent, cobra, viper, python", "snake", ("Snake",), 0.6),
    Animal("spider, giant spider, tarantula, arachnid", "spider", ("Cube",), 0.8),
    Animal("wasp, hornet, giant wasp", "wasp", ("Wasp",), 0.4, "fly"),
    Animal("butterfly, monarch butterfly", "butterfly", ("SM_Item_Butterfly_01",), 0.04, "fly"),
    Animal("bee, honeybee, honey bee, bumblebee, bumble bee, worker bee, queen bee", "bee", ("FX_Bee_01",), 0.2, "fly"),
)

# Animals people ask for of which DEX has no living model: said openly, never replaced.
NOT_OWNED = (
    "elephant, mammoth, lion, lioness, tiger, panther, leopard, jaguar, cheetah, lynx, cougar, puma, monkey, ape, "
    "gorilla, chimpanzee, baboon, orangutan, panda, koala, kangaroo, camel, giraffe, hippo, hippopotamus, rhino, "
    "rhinoceros, crocodile, alligator, caiman, lizard, gecko, chameleon, turtle, tortoise, crab, lobster, octopus, squid, "
    "kraken, jellyfish, starfish, eel, seal, walrus, otter, beaver, penguin, owl, crow, raven, pigeon, dove, seagull, gull, "
    "parrot, swan, sparrow, ostrich, flamingo, turkey, peacock, squirrel, hedgehog, hamster, guinea pig, weasel, ferret, "
    "mole, ant, scorpion, beetle, moth, dragonfly, firefly, worm, snail, slug, caterpillar, cockroach, centipede, "
    "mosquito, insect, ladybug, ladybird, grasshopper, hydra, griffin, gryphon, phoenix, unicorn, pegasus, centaur, chimera, manticore, "
    "basilisk, wyrm, pterodactyl, pteranodon, plesiosaur, mosasaur, sea monster, sandworm")

# Of these DEX has only a relative: it plays the part, and the owner hears it.
ONLY_LIKE = {"badger": "raccoon", "goose": "duck", "bison": "bull", "buffalo": "bull", "jackal": "coyote", "hyena": "coyote", "dingo": "coyote", "donkey": "horse", "mule": "horse",
             "alpaca": "llama", "reindeer": "stag", "elk": "moose", "warthog": "boar", "porpoise": "dolphin", "stingray": "manta ray", "ankylosaurus": "stegosaurus", "spinosaurus": "tyrannosaurus",
             "eagle": "hawk", "falcon": "hawk", "condor": "vulture", "orca": "whale", "toad": "frog"}

# "Wolf pack", "spider queen": still the animal. "Wolf rider", "horse cart": something else.
GROUP_WORDS = set(
    "pack herd flock swarm school group gang horde boss alpha beta leader queen king mother father matriarch cub kitten calf "
    "guardian companion friend mount pet enemy ally hunter stalker predator beast monster creature animal male female "
    "hatchling baby young adult elder ancient wild giant small unit fighter minion spawn".split())
# Not alive, whatever animal it shows.
LIFELESS = set(
    "skull meat raw rug scare lucky statue toy plush mummy costume mask figurine doll trophy fur hide head carcass roast "
    "sausage steak egg nest trap cage stuffed wooden paper rocking inflatable balloon carved onesie suit hat bone ribcage "
    "corpse leg wing pelt taxidermy piggy bank plushie teddy hologram butcher".split())


# Also the names of machines and people: "Tiger" may be a tank, "Viper" a sniper.
NICKNAMES = set("hawk tiger panther leopard cobra viper falcon eagle jaguar puma cougar mustang stingray raptor hornet wasp "
                "kite python beetle lynx fox wolf bear bull shark buffalo cat spider scorpion raven rat bat stag ram moose "
                "phoenix hydra dragon boar mole".split())


# What colour they are, where the file does not say so. Seen in a picture of each on 2026-12-25.
_COATS = {"SM_Fox_03": "brown", "SM_Raccoon_01": "brown", "SM_Raccoon_02": "grey black", "SM_Rabbit_01": "black", "SM_Rabbit_02": "brown", "SM_Rabbit_03": "white",
          "SM_Bear_01": "brown red", "SM_Bear_02": "black", "SM_Bear_03": "brown", "SM_Doe_02": "grey", "SM_Doe_03": "brown", "SM_Tabby_01": "brown", "SM_Siamese_01": "white",
          "SM_RussianBlue_01": "grey blue black", "SK_Animal_Dog_GermanShepherd_01": "black brown", "SK_Animal_Dog_Labrador_01": "golden yellow white floppy",
          "SK_Animal_Dog_Husky_01": "grey white", "SK_Animal_Dog_Wolf_01": "grey black", "SK_Animal_Dog_Coyote_01": "brown",
          "SA_Animal_Horse_Black": "dark", "SA_Animal_Horse_Palomino": "light", "SA_Animal_Horse_Grey": "light"}


def coat(body: str) -> set[str]:
    return set(words(body)) | {word for part in body.split("+") for word in _COATS.get(part, "").split()}


def looks_in(animal: Animal, paint: tuple[str, ...]) -> list[int]:
    """The looks of an animal in the colours that were asked for; all of them when none says so."""
    alike = {"golden": "palomino", "yellow": "palomino"}
    wanted = {alike.get(colour, colour) for colour in paint}
    fits = [len(wanted.intersection(coat(body))) + 2 * ("floppy" in wanted.intersection(coat(body))) for body in animal.bodies]
    fits = [look for look, count in enumerate(fits) if count and count == max(fits)]
    return fits or list(range(len(animal.bodies)))


def body_parts(animal: Animal, look: int) -> list[str]:
    return animal.bodies[look].split("+")


def texture(animal: Animal, look: int) -> str | None:
    return animal.textures[look] if animal.textures else SOURCES[animal.source].texture


def name(animal: Animal) -> str:
    return animal.says.split(",", 1)[0]


BY_NAME = {name(animal): animal for animal in ANIMALS}


_SAYS = sorted(((says, animal) for animal in ANIMALS for says in phrases(animal.says)), key=lambda pair: -len(pair[0]))
_ABSENT = sorted(phrases(NOT_OWNED), key=len, reverse=True)
_AFTER = {word for each in GROUP_WORDS for word in words(each)}
_LIFELESS = {word for each in LIFELESS for word in words(each)}


class Named(NamedTuple):
    """An animal word in a text."""
    word: str
    animal: Animal | None        # None: people know it, DEX does not have it


def in_name(text: str) -> Named | None:
    """The animal a name stands for: "Wolf pack" is one, "Wolf rider" and "Bear trap" are not."""
    said = phrase(text)
    if _LIFELESS.intersection(said.split()):
        return None
    best = None
    for says, animal in [*_SAYS, *((says, None) for says in _ABSENT)]:
        at = said.rfind(says)
        after = said[at + len(says):].split() if at >= 0 else ()
        if at >= 0 and all(word.isdigit() or len(word) == 1 or word in _AFTER for word in after):
            key = (at + len(says), len(says))
            if best is None or key > best[0]:
                best = (key, Named(says.strip(), animal))
    return best[1] if best else None


def in_text(text: str) -> list[Named]:
    """Every animal a sentence speaks of, in its order."""
    said, found = phrase(text), []
    for says, animal in [*_SAYS, *((says, None) for says in _ABSENT)]:
        at = said.find(says)
        if at >= 0 and not _LIFELESS.intersection(said[at + len(says):].split()[:1]):
            found.append((at, -len(says), Named(says.strip(), animal)))
            said = said.replace(says, " " + "." * (len(says) - 2) + " ")      # "dog" is not found again in "robot dog"
    return [named for _, _, named in sorted(found, key=lambda each: each[:2])]
