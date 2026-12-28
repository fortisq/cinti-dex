"""What the cast finder knows: themes, words, colours, grounds and animation clips.

Only tables, no logic. They were written by looking at the real file names and at renders
of the models in the Synty POLYGON packs, the one large family in DEX that shares one
drawing style. To teach DEX a new word, add it to NOUN_TABLE; a new pack goes in THEMES.
"""

from __future__ import annotations

import re
from typing import NamedTuple

# ---------------------------------------------------------------------------
# Themes: which packs belong together, and what a world of that theme contains.
# The first pack is the heart of the theme; later ones fill gaps in the same style.
# ---------------------------------------------------------------------------


class Theme(NamedTuple):
    era: str                 # packs of another era are never mixed in
    says: str                # words that point at this theme
    packs: str               # pack folder names, best first
    scenery: str             # what a map needs, most useful first
    ground: str              # the usual ground, a key of GROUNDS


THEMES: dict[str, Theme] = {
    "modern war": Theme(
        "modern",
        "modern war, warfare, military, army, tank, soldier, troop, drone, helicopter, "
        "missile, battlefield, special forces, commando, artillery, insurgent, sniper, "
        "airstrike, anti air, infantry, marine, uav, jet, mercenary, battle royale",
        "Military Pack, Battle Royale Pack, Military Warehouse Map, Police Station, Spy Kit, "
        "War Pack, Gang Warfare Pack, City Pack, Town Pack, Construction Pack, Heist Pack",
        "barrier, tree, ruined house, sandbag wall, crate, rock, guard tower, tent, "
        "wrecked car, barracks, bush, barrel, hangar, tank trap, control tower, fence",
        "dry grass"),
    "world war": Theme(
        "modern",
        "world war, ww1, ww2, wwi, wwii, trench, d day, normandy, panzer, nazi, 1914, "
        "1916, 1940, 1941, 1942, 1943, 1944, 1945, resistance fighter",
        "War Pack, War Map - WWI, Military Pack, Town Pack, Farm Pack",
        "sandbag wall, tree, bunker, tank trap, townhouse, crate, trench, tent, barn, "
        "guard tower, barrel, rock, dead tree",
        "dry grass"),
    "space": Theme(
        "future",
        "space, spaceship, starship, alien, planet, galaxy, astronaut, sci fi, scifi, "
        "science fiction, laser, moon, mars, colony, orbital, hover, robot, android",
        "Sci-Fi Worlds Pack, Sci-Fi Space Pack, Sci-Fi Frontier, Sci-Fi Outpost Map, "
        "Sci-Fi Horror, Sci-Fi City Pack, Mech Pack, Sci-Fi Cyber City",
        "rock, building, crate, barrier, antenna, tower, container, crystal, generator, "
        "barrel, plant, dome",
        "desert"),
    "cyberpunk": Theme(
        "future",
        "cyberpunk, neon, cyborg, hacker, megacity, dystopia, dystopian, implants, synthwave",
        "Sci-Fi Cyber City, Sci-Fi City Pack, Mech Pack, Sci-Fi Space Pack, Sci-Fi Worlds Pack",
        "building, sign, barrier, crate, vending machine, street light, dumpster, "
        "container, car, bench",
        "concrete"),
    "mech": Theme(
        "future", "mech, mecha, giant robot, battle robot",
        "Mech Pack, Sci-Fi Worlds Pack, Sci-Fi Space Pack, Sci-Fi City Pack",
        "rock, building, crate, barrier, container, tower, tree", "dirt"),
    "fantasy": Theme(
        "past",
        "fantasy, medieval, kingdom, castle, knight, wizard, mage, magic, sword, dragon, "
        "king, queen, goblin, orc, elf, dwarf, quest, tavern, archer, rpg, sorcerer, "
        "spell, village, peasant, paladin, troll",
        "Fantasy Kingdom Pack, Fantasy Rivals Pack, Dungeon Realms, Fantasy Village, "
        "Knights Pack, Adventure Pack, Fantasy Characters Pack, Dungeon Pack, "
        "Elven Realm, Goblin War Camp, Dark Fantasy, Dark Fortress",
        "tree, house, rock, crate, fence, barrel, tower, cart, bush, well, market stall, "
        "banner, wall",
        "grass"),
    "dungeon": Theme(
        "past", "dungeon, crypt, catacomb, skeleton, roguelike, underground, cavern",
        "Dungeon Realms, Dungeon Pack, Fantasy Dungeon Map, Dwarven Dungeon Map, "
        "Fantasy Rivals Pack, Dark Fortress, Fantasy Kingdom Pack, Dark Fantasy",
        "pillar, wall, chest, crate, barrel, statue, rock, torch, bones, crystal",
        "stone"),
    "dark fantasy": Theme(
        "past", "dark fantasy, demon, cursed, witch, gothic, necromancer, vampire, undead",
        "Dark Fantasy, Dark Fortress, Dungeon Realms, Fantasy Rivals Pack, "
        "Dark Fantasy Manor Map, Fantasy Kingdom Pack, Horror Mansion",
        "dead tree, gravestone, rock, fence, statue, house, cart, barrel, wall, pillar",
        "mud"),
    "viking": Theme(
        "past", "viking, norse, longship, fjord, jarl, valhalla, odin",
        "Viking Realm, Vikings Pack, Fantasy Kingdom Pack, Adventure Pack, "
        "Alpine Mountain - Nature Biome",
        "pine tree, house, rock, boat, barrel, fence, crate, campfire, totem, log, cart",
        "grass"),
    "samurai": Theme(
        "past", "samurai, ninja, japan, japanese, shogun, katana, ronin, dojo, geisha",
        "Samurai Empire, Samurai Pack, Fantasy Kingdom Pack",
        "cherry tree, house, bamboo, rock, lantern, gate, fence, shrine, barrel, bridge",
        "grass"),
    "pirate": Theme(
        "past", "pirate, treasure island, galleon, caribbean, buccaneer, cannon, pirate ship",
        "Pirate Realm, Pirate Pack, Pirate Isles Map, Tropical Jungle - Nature Biome, "
        "Adventure Pack",
        "palm tree, ship, rock, barrel, crate, house, cannon, dock, chest, boat",
        "sand"),
    "western": Theme(
        "past", "western, cowboy, sheriff, outlaw, saloon, wild west, bandit, frontier town",
        "Western Pack, Western Frontier Pack, Arid Desert - Nature Biome",
        "cactus, house, rock, barrel, wagon, crate, fence, water tower, saloon, bush",
        "desert"),
    "egypt": Theme(
        "past", "egypt, egyptian, pharaoh, pyramid, mummy, nile, sphinx",
        "Ancient Egypt, Arid Desert - Nature Biome, Ancient Empire",
        "palm tree, pillar, statue, house, pyramid, rock, pot, wall, obelisk, boat",
        "sand"),
    "ancient": Theme(
        "past", "rome, roman, greek, greece, gladiator, legion, colosseum, sparta, empire",
        "Ancient Empire, Ancient Egypt, Fantasy Kingdom Pack",
        "pillar, statue, house, tree, temple, rock, wall, pot, fountain, market stall",
        "grass"),
    "zombie": Theme(
        "modern",
        "zombie, apocalypse, post apocalyptic, survivor, infected, outbreak, wasteland, "
        "undead horde, scavenger",
        "Apocalypse Pack, City Zombies Pack, Boss Zombies, Apocalypse Wasteland, "
        "Woodland Apocalypse Map, Military Pack, City Pack, Town Pack",
        "wrecked car, barrier, ruined house, crate, dead tree, barrel, fence, rock, "
        "tent, tank trap, dumpster, container",
        "dry grass"),
    "horror": Theme(
        "modern", "horror, haunted, asylum, abandoned hospital, old hospital, creepy, eerie, spooky, only a torch, nightmare, ghost, scary, mansion, killer, werewolf, clown",
        "Horror Mansion, Horror Asylum, Horror Movie Set, Horror Carnival, Werewolf, "
        "Town Pack, Dark Fantasy Manor Map",
        "dead tree, gravestone, house, fence, statue, bench, rock, barrel, street light",
        "mud"),
    "crime": Theme(
        "modern", "heist, crime, gangster, police, robbery, bank job, mafia, prison, "
        "detective, cop, thief, cartel, spy, secret agent",
        "Gang Warfare Pack, Heist Pack, Police Station, City Pack, Spy Kit, Prison Map, "
        "Palm City, Casino, City Characters Pack, Town Pack",
        "building, car, barrier, dumpster, street light, crate, tree, bench, fence, van",
        "concrete"),
    "racing": Theme(
        "modern", "racing, race car, racer, drift, rally, kart, motorsport, speedway, lap",
        "Street Racer, Pro Racer, Palm City, City Pack, Quad Bike",
        "barrier, tree, building, tyre stack, sign, street light, grandstand, cone, flag, crate",
        "grass"),
    "farm": Theme(
        "modern", "farm, farming, harvest, crop, tractor, barn, ranch, livestock, cosy, cozy",
        "Farm Pack, Town Pack, Meadow Forest - Nature Biome, Nature Pack",
        "tree, barn, fence, hay bale, silo, bush, crate, windmill, rock, tractor",
        "grass"),
    "toys": Theme(
        "childhood", "kids, children, toy, playground, cartoon, birthday, bedroom",
        "Kids Pack, Town Pack, Holidays 2025, Xmax Pack",
        "tree, house, toy, bench, fence, crate, bush, slide, ball, balloon",
        "grass"),
    "city": Theme(
        "modern", "city, town, modern day, suburb, street, shop, office, school, neighbourhood, "
        "neighborhood, restaurant, cafe, coffee, hospital, clinic, doctor, nurse, delivery, taxi, everyday life, simulator",
        "City Pack, Town Pack, Palm City, Shops Pack, City Characters Pack, Office Pack, "
        "Construction Pack, Shopping Plaza Map, Nightclubs, Casino, Farm Pack",
        "building, tree, car, street light, bench, bush, fence, dumpster, sign, house",
        "concrete"),
    "wilderness": Theme(
        "any", "forest, nature, wilderness, survival, jungle, mountain, camping, hiking, "
        "island, desert, swamp, explorer, hunting, wildlife",
        "Nature Pack, Meadow Forest - Nature Biome, Alpine Mountain - Nature Biome, "
        "Tropical Jungle - Nature Biome, Arid Desert - Nature Biome, "
        "Swamp Marshland - Nature Biome, Explorer Kit, Snow Kit, Adventure Pack",
        "tree, rock, bush, log, stump, tent, campfire, fern, flower, mushroom",
        "grass"),
}

# Company: what else says in which rooms people live. It moves no scenery and no ground, it only says whose clothes and
# furniture fit: a card game in a kitchen names no world at all, and its guests came as peasants.
COMPANY: dict[str, tuple[str, str]] = {
    "casino": ("casino, roulette, blackjack, slot machine, croupier, gambling, gambler, poker chip, poker, betting, grand hotel, hotel",
               "Casino, Nightclubs, City Characters Pack, Office Pack, Palm City, Town Pack, Shops Pack"),
    "home": ("kitchen, living room, dining room, family home, at home, grandma, grandfather, grandmother, family, apartment, flat share, card game, board game",
             "Town Pack, Kids Pack, City Characters Pack, Shops Pack, Coffee Shop, Office Pack"),
    "road": ("tow truck, car, truck, motorway, highway, headlight, petrol, garage, traffic, policeman, police officer, ambulance, paramedic, medic, bus, motorbike",
             "City Pack, Town Pack, City Characters Pack, Snow Kit, Palm City, Police Station, Street Racer, Shops Pack"),
}
# Words that alone make no Middle Ages when a policeman, a car or a telephone is in the same game.
WEAK_PAST = "village, quest, castle, king, queen, magic, treasure, empire, bandit, temple, island"
MODERN_SIGNS = ("policeman, policewoman, police officer, police, paramedic, medic, ambulance, car, truck, bus, motorbike, phone, telephone, television, tv, computer, "
                "jean, hoodie, jumper, t shirt, headlight, traffic light, electric, electricity, casino, slot machine, sunglass, scooter, camera, supermarket, school bus")

# Packs whose parts are not whole models (loose body parts, icons, grey boxes).
SKIP_PACKS = ("Modular Fantasy Hero Characters", "Icons Pack", "Prototype Pack", "Starter Pack",
              "Particle FX Pack", "Adult Face Plates", "Halloween Horror Masks", "Pride Flags",
              "Pride Plushies", "Pride Crystal Weapons")

# ---------------------------------------------------------------------------
# Words: what people call a thing | what the model files call it, best first.
# A file word group with several words needs all of them. After ";" come stand-ins:
# something else that can do the job when no pack of the theme has the real thing.
# ---------------------------------------------------------------------------

NOUN_TABLE = """
character: soldier, troop, infantry, marine, rifleman, trooper, private, squad, gunner, paratrooper, foot soldier, unit | soldier, military, mercenary, contractor, commando; warrior, grunt
character: insurgent, rebel, militia, terrorist, guerrilla, raider, hostile | insurgent, resistance; mercenary, scavenger, bandit, gang member, gangster, thug
character: survivor, wanderer, scavenger, drifter | survivor, wanderer, explorer, hunter, scout, mechanic, punk, biker, hobo; scavenger, soldier
character: sniper, scout, spotter, recon | ghillie, sniper; soldier, hunter, ranger, military
character: special forces, commando, operator, contractor, bodyguard, mercenary | contractor, commando, mercenary, swat; soldier
character: officer, admiral, commander, general, captain, leader, sergeant, corporal, lieutenant, boss, colonel, warlord | leader, officer, captain, commander, boss, chief; soldier
character: engineer, mechanic, technician, builder, worker, repairman | mechanic, worker, builder, roadworker, crew; contractor
character: nurse | nurse; paramedic, medic, medical
character: doctor, surgeon, physician | doctor; paramedic, medic, medical, scientist, priest
character: medic, healer, paramedic | medic, paramedic, doctor, nurse, medical; priest
character: dealer, card dealer, croupier, blackjack dealer, poker dealer | dealer; staff male, staff female, suit male
character: drug dealer, arms dealer, gun dealer, weapon dealer | gangster, hoodie; civilian, male jacket
character: horse dealer, car dealer, art dealer, antique dealer, scrap dealer | merchant, salesman, shopkeeper; business man, civilian, peasant
character: pilot, astronaut, crew member, crewman | pilot, astronaut, crew, spacesuit, eva
character: civilian, villager, citizen, bystander, woman, man, lady, person, neighbour, neighbor, passer by, passerby, commuter, refugee, npc, peasant, resident, passenger, pedestrian, customer, visitor, tourist, shopper | civilian, peasant, villager, commoner, village male, village female, tourist, shopper, visitor, male jacket, female jacket, male hoodie, father, mother; worker, human
character: townsperson, townsfolk, townspeople, settler, traveller, traveler | woman, cowgirl, business man, traveller, salesman, gentleman, wench, mexican, civilian, peasant, villager, commoner; cowboy
character: courier, delivery driver, postman, mail carrier, letter carrier, mailman, messenger, delivery boy, delivery girl | courier, delivery, postman; male hoodie, male jacket, female jacket, father, civilian
character: police officer, cop, policeman, police, guard, security guard, sheriff | police, cop, sheriff, security, swat, guard; soldier
character: punk, punk rocker, rocker | punk
character: gangster, thug, criminal, robber, thief, smuggler, bandit, outlaw | gang member, gangster, criminal, bandit, badguy, thug, robber, rogue
character: spy, agent, secret agent | spy, agent, fbi
character: zombie, walker, infected, undead | zombie, undead, ghoul
character: knight, paladin, crusader | knight; soldier, warrior
character: warrior, fighter, barbarian, berserker, hero, adventurer, swordsman | warrior, knight, hero, barbarian; soldier, explorer
character: king, queen, lord, prince, princess | king, queen, lord, prince, princess; leader
character: wizard, mage, sorcerer, witch, warlock, druid | wizard, mage, sorcerer, witch, druid, mystic
character: archer, hunter, ranger, huntress | ranger, hunter, archer; elf
character: park ranger, forest ranger, game warden, explorer, archaeologist, hiker | explorer, hunter; adventurer
character: goblin, imp, kobold | goblin
character: orc, ork, ogre, troll, brute | ork, orc, troll, brute; barbarian giant, golem
character: skeleton, bone warrior | skeleton
character: medusa, gorgon | medusa
character: demon, devil, monster, beast, creature | demon, monster, mutant; troll, golem, alien
character: golem, giant, elemental | golem, giant, troll
character: ghost, spirit, phantom | ghost, tormented soul, spirit, yokai; hologram, ghoul
character: killer, murderer, slasher, psycho, maniac, butcher | butcher, gimp, slim; ghoul, zombie
character: priest, nun, monk, preacher, bishop, churchman, clergyman, cleric, pope, cardinal, vicar, friar, abbot | priest, nun, monk
character: elf | elf, elven
character: dwarf, miner | dwarf, miner
character: viking, norseman, jarl, viking chief | viking; warrior
character: samurai, ronin | samurai; warrior
character: ninja, assassin | ninja; rogue
character: pirate, sailor, buccaneer, seaman | pirate, deckhand, seaman, first mate, blackbeard
character: cowboy, gunslinger, gunman | cowboy, gunman; sheriff, bandit
character: blacksmith, smith, armourer, armorer, weaponsmith | blacksmith; worker, peasant, mechanic
character: cook, chef, baker, kitchen hand | cook; attendant, clerk, bartender, peasant
character: waitress, waiter, barmaid, serving girl, innkeeper's wife | waitress, wench, attendant; bartender, clerk, staff, civilian, peasant
character: undertaker, gravedigger, grave digger, mortician, coffin maker | gravedigger; gentleman, business man, priest
character: fisherman, angler, fisher | fisherman; deckhand, sailor, farmer, peasant
character: carpenter, lumberjack, woodcutter, mason, stonemason, tailor, weaver, potter, miller | builder, worker, peasant; farmer
character: cleaner, janitor, caretaker, housekeeper, maid | cleaner; worker
character: firefighter, fireman, fire fighter | fire fighter
character: patient | patient
character: musician, bard, singer, minstrel | musician, baird, performer
character: teacher, librarian, professor, lawyer, judge, clerk, secretary, receptionist, banker, mayor, politician | politician, clerk, business, boss, scholar; gentleman, merchant
character: athlete, footballer, runner, jogger, dancer | sporty, jock, gym, party; male hoodie, female jacket
character: diver, scuba diver, frogman | diver
character: mermaid, merman | mermaid
character: merchant, shopkeeper, trader, vendor, seller, stall keeper, salesman, grocer | merchant, shopkeeper, shop keeper, bartender, clerk; salesman, business man
character: bartender, barkeeper, bar keeper, innkeeper, inn keeper, tavern keeper, saloon keeper, barman | bartender, barkeeper, innkeeper, merchant, shopkeeper, shop keeper; salesman, business man
character: farmer, farmhand, farm hand, shepherd, gardener, farmer's wife, peasant woman | farmer; peasant
character: robot, android, droid, cyborg, bot | robot, android, cyborg, war robot, helper bot
character: service robot, cleaning robot, helper robot, household robot, robot helper, small robot, repair robot | helper bot; robot
character: alien, extraterrestrial, invader | alien
character: scientist, researcher, hacker | scientist, hacker, developer; doctor, hazmat
character: kid, child, boy, girl, student | kid, school boy, school girl, boy, girl, son, daughter
character: driver, racer, cyclist, biker | race suit, racer, biker, male jacket, male hoodie, female jacket
character: businessman, office worker, ceo | business, businessman, boss
character: werewolf | werewolf
character: spectator, fan, crowd, audience | male jacket, female jacket, male hoodie, father, mother, tourist, shopper, civilian
character: clown | clown
vehicle: tank, battle tank, panzer, main battle tank, mbt | tank
vehicle: light tank, scout tank | light tank; tank
vehicle: apc, armoured carrier, armored carrier, personnel carrier, infantry carrier, infantry fighting vehicle, ifv, troop carrier | apc, halftrack; light armored car, armored car
vehicle: gun car, gun truck, gun jeep, technical, armed car, armed jeep, armed pickup | pickup technical, jeep; car
vehicle: jeep, humvee, armoured car, armored car, scout car, patrol car | jeep, light armored car, armored car; pickup technical, car
vehicle: anti air, anti aircraft, flak, sam site, sam launcher, aa gun, aa, air defence, air defense | radar tank, aa cannon; rocket truck, turret, artillery
vehicle: artillery, howitzer, rocket launcher truck, missile launcher, mlrs, artillery gun | rocket truck, artillery; cannon, turret, bunker gun
vehicle: helicopter, chopper, gunship, attack helicopter | helicopter attack, helicopter, heli
vehicle: transport helicopter, cargo helicopter | helicopter transport, helicopter
vehicle: drone, uav, quadcopter, quadrotor, recon drone, fpv drone | drone
vehicle: jet, fighter jet, fighter, warplane | jet; plane american, plane, stunt plane
vehicle: bomber, bomber plane, heavy bomber | plane bomber; transport plane, plane american, plane, jet
vehicle: plane, aircraft, airplane, aeroplane, transport plane | transport plane, plane; jet
vehicle: pickup, pickup truck, ute | pickup; truck
vehicle: technical, gun truck, raider truck | pickup technical; armored car, buggy, pickup
vehicle: fuel truck, tanker, tanker truck, petrol truck, gas truck, oil truck | truck tanker, tanker; truck
vehicle: tow truck, recovery truck, breakdown truck, wrecker | tow truck, truck tow, truck crane; truck, pickup
vehicle: truck, lorry, supply truck, cargo truck, transport truck, convoy | truck
vehicle: sports car, race car, racing car, racer car, supercar, drift car | sport car, exotic, supercar, car muscle, rally, open wheeler; car
vehicle: kart, go kart | kart
vehicle: car, sedan | car, sedan, sport car, suv
vehicle: van | van
vehicle: ambulance | ambulance; van
vehicle: bus | bus, school bus
vehicle: taxi, cab | taxi
vehicle: police car | police car, police
vehicle: motorbike, motorcycle, bike | motorbike, bike, dirtbike
vehicle: boat, speedboat, dinghy, patrol boat, landing craft | boat, landing craft, dinghy, rowboat
vehicle: ship, warship, galleon, frigate | ship, warship, boat large, boat
vehicle: longship, drakkar, viking ship | longship, boat large, boat medium, boat; ship
vehicle: submarine | submarine
vehicle: fighter ship, space fighter, starfighter, star fighter | ship fighter, ship stealth; ship bomber, ship
vehicle: carrier, carrier ship, capital ship, space carrier, star destroyer | ship galactic carrier, ship colossal, ship cruiser, ship massive transport; ship, boat large
vehicle: flagship, battleship, battle ship | ship colossal, ship cruiser, warship, boat large; ship
vehicle: space station, orbital station, star station | ship station
vehicle: hot air balloon, air balloon | hot air balloon
vehicle: spaceship, starship, spacecraft, shuttle, dropship | ship, shuttle, craft, spaceship, pod
vehicle: mech, mecha, walker mech | mech
vehicle: train, locomotive | train, steam train
vehicle: tractor, harvester | tractor, harvester
vehicle: cart, handcart | cart, wagon, carriage
vehicle: wagon, covered wagon | wagon travel, wagon shop, wagon; cart, carriage
vehicle: stagecoach, carriage, coach | stagecoach, carriage, wagon travel, wagon; cart
vehicle: scooter, moped, delivery scooter | moped, scooter; motorbike
vehicle: buggy, quad bike, atv, rover | buggy, quad bike, rover, trike
vehicle: bulldozer, digger, excavator | bulldozer, excavator, loader
vehicle: forklift, fork lift | forklift
vehicle: mine cart, minecart | mine cart, minecart
vehicle: broken cart, broken wagon | cart broken, wagon broken, cart damaged, wagon damaged, cart destroyed; cart, wagon
building: command post, command center, command centre, headquarters, hq, main base, base | tent sandbag, bunker, barracks, camonetting tent, control tower; station, state building, castle, fort
building: barracks, quarters | barracks; tent, cabin
building: bunker, pillbox, fortification | bunker, bunker gun; tent sandbag
building: hangar, airfield, airbase | hangar
building: factory, warehouse, depot, war factory, vehicle bay | warehouse, factory, hangar, refinery, garage
building: watchtower, guard tower, lookout, guard post | guard tower, watch tower, tower; guard booth
building: control tower, air control | control tower, tower
building: radio mast, radio tower, transmission mast, transmitter mast, transmitter, antenna mast, cell tower, phone mast | radio tower; control tower, antenna
building: tent, field hospital, medical tent, camp | tent, camonetting tent
building: ruined house, ruin, ruined building, damaged building, destroyed house | village house destroyed, shop destroyed, house destroyed, house damaged, townhouse rubble, ruin, ruins
building: house, home, cottage, hut, cabin, farmhouse, longhouse | house preset, shanty preset, house, village house, townhouse, cabin, farmhouse, hut, rickety house, village; shack, tent, shanty
building: townhouse, apartment, apartment block, tenement | townhouse, apartment, city preset, building
building: building, office building, school, town hall, harbour office | building, small building, state building, city preset, building preset, apartment stack, office, house, shop
building: skyscraper, tower block, high rise, office tower | office round, office square, office old, office octagon, skyscraper, apartment stack; building, apartment
building: saloon | saloon
building: tavern, inn, pub, ale house | tavern; saloon, house preset, house
building: shop, store, market | shop, store, market; saloon, tavern
building: castle, keep, fortress, fort, citadel | castle, fort, keep; ruin tower, preset tower, castle tower, fort tower, tower
building: rook, chess tower, castle tower | castle tower; tower
building: tower, wizard tower, stone tower, round tower | tower
building: temple, shrine | temple, shrine
building: church, cathedral, chapel | church, cathedral, chapel
building: gas station, fuel station | gas station
building: oil tower, oil rig, oil well, refinery | oil tower, refinery, gas tower
building: water tower, water tank | water tank, water tower
building: barn, stable | barn
building: silo | silo
building: windmill | windmill
building: gate, archway | gate, archway, wall gate
building: bridge | bridge
building: walkway, catwalk, gangway, footbridge, metal walkway | industrial walkway, walkway; bridge small, bridge, plank
building: dock, pier, jetty | dock
building: shed, shack, outhouse | shed, shack
building: dome, habitat | dome, habitat
building: pyramid | pyramid
building: trench | trench straight, trench
building: mine entrance, mine tunnel, mine shaft | mine tunnel, mine entrance, mine
building: ruined building, ruined skyscraper | building destroyed, building damaged, building ruin, ruin, building broken
building: castle wall, city wall, rampart, battlement | castle wall, wall castle, wall straight, wall stone; wall
building: crane, harbour crane, tower crane, cargo crane | crane
building: landing pad, helipad, launch pad | landing pad, landing platform, heli pad, helicopter pad
building: fuel tank, gas tank, storage tank | fuel tank, gas tank, water tank, tank
building: lighthouse | lighthouse
building: gantry, start line, finish line | gantry
building: grandstand, stands, bleachers | grandstand, bleacher
building: ferris wheel | ferris wheel
building: circus tent, big top | circus tent, tent circus, tent large, tent
building: scaffold, scaffolding | scaffold
building: gallows | gallow, gallows
prop: turret, gun turret, machine gun nest, sentry gun, gun emplacement, mounted gun | turret, machine gun, bunker gun
prop: sandbag, sandbag wall, sandbags | sandbag wall, sandbag; barricade, barrier
prop: barricade, cover | barricade, barrier base row, barrier; sandbag
prop: barrier, blast wall, roadblock, hesco | barrier base row, barrier, barricade, road block
prop: tank trap, hedgehog, anti tank obstacle | tank trap
prop: small box, wooden box, jewellery box, jewelry box, music box, keepsake box, treasure box, casket | jewellery box, chest wood, chest; crate
prop: crate, box | crate cube, crate stack, crate, crate wood
prop: supply crate, supplies, supply drop, ammo crate, ammo | crate ammo, crate military, ammo box, crate; cardboard box
prop: barrel, oil drum, fuel barrel | barrel
prop: container, shipping container | container, shipping container
prop: chest, treasure, treasure chest, loot | treasure chest, chest
prop: flag, banner, objective flag, capture point | flag, banner
prop: radar, radar dish, satellite dish, antenna, jammer, communications | satellite dish, radar, antenna
prop: radio, transistor radio, walkie talkie | radio
prop: generator, power generator | generator
prop: oxygen tank, oxygen bottle, air tank, gas bottle | oxygen tank, gas bottle, gas cylinder, propane
prop: mine, landmine, bomb, explosive | mine, bomb, explosive, dynamite
prop: missile, rocket, warhead | missile, rocket, bomb
prop: shipwreck, ship wreck, wrecked ship | ship wreck, crashed ship, ship skeleton
prop: wrecked car, wreck, burnt car, car wreck | car medium destroyed, car destroyed, car damaged, car small destroyed, wreck
prop: fence, barbed wire, razor wire | fence, barbed wire, razor wire
prop: wall | wall
prop: torch, lantern, lamp | torch, lantern, lamp
prop: street light, lamp post, light pole, street lamp | street lamp, street light, light pole, lamp post
prop: campfire, fire, bonfire, great fire, fire pit, big fire | campfire, camp fire, bonfire, camp fireplace, firepit
prop: fireplace, hearth | fireplace
prop: lift, elevator, lift door, elevator door, hotel lift | elevator, lift; door
prop: sign, road sign, signpost | sign
prop: bench, park bench, seat | bench
prop: workbench, work bench | work bench, workbench
prop: bus stop, bus shelter | bus stop
prop: traffic light, traffic signal, stoplight | traffic light; street light, streetlight
prop: dumpster, bin, trash | dumpster, skip bin, trash can, bin; trash
prop: statue, monument | statue, monument
prop: gravestone, tombstone, grave | gravestone, grave, tombstone
prop: pillar, column | pillar, column
prop: fountain | fountain; well
prop: well, water well | well; fountain
prop: market stall, stall | stall, market stall
prop: cannon | cannon
prop: bell, hand bell, little bell | bell small, bell
prop: poster, wanted poster, placard | poster
prop: letter, love letter, envelope | letter, envelope
prop: sword, blade | sword
prop: shield | shield
prop: rifle, gun, assault rifle | preset a rifle, rifle, gun
prop: coin, gold, money, cash | coin, gold, money, cash
nature: shard, crystal shard | crystal, gem
nature: crystal, gem | crystal cluster, crystal rock, crystal, gem
prop: crystal ball | crystal ball
prop: dinosaur egg, dragon egg, alien egg, giant egg | egg whole, dragon egg, egg
prop: egg | egg whole, egg
prop: medkit, health pack, first aid | medkit, first aid, medical box, medical bag, crate medical; medical
prop: key, keycard, key card, access card, id card, credit card | key, keycard
prop: playing card, card, joker card, tarot card | playing card
prop: deck of cards, card deck, pack of cards, stack of cards, pile of cards, card pile, draw pile, discard pile | card deck; playing card
prop: hand of cards | playing card hand; playing card
prop: dice, pair of dice | dice
prop: poker chip, casino chip, betting chip, gambling chip | casino chip, poker chip
prop: stack of chips, pile of chips, stack of poker chips | casino chip pile, casino chip
prop: poker table, card table, casino table, gaming table | poker table, blackjack table
prop: blackjack table | blackjack table, poker table
prop: roulette table, roulette, roulette wheel | roulette table
prop: craps table, dice table | craps table
prop: slot machine, fruit machine, one armed bandit | slot machine
prop: pool table, billiard table, snooker table | pool table
prop: fortune wheel, wheel of fortune, lucky wheel | fortune wheel
prop: chess set, chess, chess game | chess; checkers set
prop: chess board, chessboard | checkers board
prop: chess piece, chessman, chessmen, chess man | ; checkers piece
prop: checkers board, checkers, checkerboard, draughts, draughts board, game board, board game | checkers board
prop: checkers piece, draughts piece, game piece, playing piece | checkers piece
prop: computer, terminal, console | computer, console, terminal
prop: hay bale, hay | hay bale, hay
prop: tyre stack, tires, tyres | tyre stack, tyre, tire
prop: cone, traffic cone | cone
prop: vending machine | vending machine
prop: clay pot, earthen pot, clay jar, clay jug, amphora | pot clay, vase, urn, amphora; pot
prop: pot, vase, urn | pot, vase, urn
prop: tyre, tire | tyre, tire
prop: rubble, debris, wreckage | rubble pile, rubble, debris pile, debris
prop: pallet, pallets | pallet stack, pallet
prop: plank, planks | plank pile, plank
prop: pipe, pipes, pipeline | pipe large, pipe, pipe straight
prop: anvil | anvil
prop: forge, furnace | forge, furnace
prop: plough, plow | plough
prop: scarecrow | scarecrow
prop: mailbox, letter box | mailbox
prop: hydrant, fire hydrant | hydrant
prop: billboard | billboard
prop: bones, bone pile, ribcage | bone pile, bones, rib cage, bone
prop: coffin, casket, sarcophagus | coffin, sarcophagus
prop: candle, candles | candle
prop: weapon rack | weapon rack, rack weapon
prop: catapult, trebuchet, ballista | catapult, trebuchet, ballista
prop: fishing net | fish net, fishing net, net
prop: anchor | anchor
prop: trough, horse trough, water trough | water trough, trough
prop: buoy | buoy
prop: umbrella, beach umbrella, parasol | umbrella
prop: surfboard | surfboard
prop: driftwood | driftwood
prop: hospital bed, sickbed | bed hospital, gurney; bed
prop: bed | bed
prop: chair, armchair, sofa | armchair, chair, sofa
prop: table | table
prop: bookshelf, bookcase | bookshelf, bookcase, book shelf, shelf book
prop: wheelchair | wheelchair, wheel chair
prop: drip stand, iv stand, drip | medical iv stand, iv stand, stand iv
prop: medical shelf, medicine cabinet, medicine shelf | medical shelf; shelf
prop: counter, shop counter, bar counter | kitchen counter, counter bar, counter
prop: menu board | menu board
prop: desk | desk; table
prop: shelf, shelves | shelf; bookshelf
prop: lamp, table lamp, floor lamp | lamp
prop: till, cash register, checkout | cash register
prop: bathtub, bath | bathtub, bath tub, bath
prop: server, server rack | server
prop: carnival stall, food stall | stall carnival, stall game, stall
prop: popcorn cart, food cart, hot dog stand | popcorn cart, cart popcorn, popcorn, food cart
prop: balloon, balloons | balloon
prop: sled, sledge, sleigh | sled, sleigh
prop: snowman | snowman
prop: bucket | bucket
prop: apple | apple
prop: sausage, sausages, hot dog | sausage, hot dog, hotdog
prop: cheese | cheese
prop: bread, loaf, loaf of bread | bread, loaf
prop: pizza, pizza slice, slice of pizza | pizza slice, pizza
prop: cake, pie | cake, pie
prop: honeycomb, honey | honey comb, honey
prop: scarf, neckerchief | scarf
prop: bandage, bandages, armband | bandage
prop: helmet | helmet
prop: blanket | blanket
prop: mug, cup, tin cup | mug, cup
prop: bag, backpack, rucksack | backpack, bag
nature: tree, treeline, forest, woods, trees, oak, oak tree, beech, maple, birch, chestnut tree, linden, lime tree, apple tree, fruit tree, olive tree | tree, tree large, tree round
nature: pine, pine tree, fir, fir tree, spruce, spruce tree, conifer | tree pine, pine, tree fir; tree
nature: palm, palm tree | palm tree, palm
nature: dead tree, burnt tree, bare tree | tree dead, tree bare; tree
nature: cherry tree, cherry blossom | tree cherry, cherry; tree
nature: bamboo | bamboo
nature: cactus | cactus
nature: snow slide, avalanche, heap of snow, pile of snow, snow heap, snow pile, snowdrift, snow drift, snow bank | snow pile, rock snow, snow mound; rock
nature: rock, boulder, stone, rocks, cliff | rock, rocks, boulder, stone
nature: bush, shrub, hedge | bush, shrub, hedge
nature: grass, tall grass | grass tall, grass
nature: reeds, reed, cattail | reeds, reed, cattail, grass tall; grass
nature: flower, flowers | flower, flowers
nature: fern | fern
nature: plant, plants | plant, fern
nature: log, fallen tree, logs | tree log, log, log pile; stump
nature: stump, tree stump | tree stump, stump
nature: mushroom | mushroom
nature: crater | crater
nature: planet, gas giant | planet
nature: snow tree, snowy tree, snowy pine | tree pine snow, tree snow, pine snow, snow tree, tree round snow; tree pine, pine
nature: snow rock, snowy rock | rock snow, rock ice, snow rock; rock
nature: ice, iceberg, icicle | ice sheet, iceberg, ice chunk, ice
nature: swamp tree, mangrove, willow | tree swamp, mangrove, tree willow, willow; tree dead
nature: lava rock, obsidian | rock lava, lava rock, lavarock, volcanic rock, basalt rock
nature: stalagmite, stalactite | stalagmite, stalactite, stalag
nature: vegetable bed, vegetable patch, vegetable field, vegetable garden, garden bed, carrot bed | plant cabbage, plant carrot, plant lettuce, cabbage, carrot group, crop row, crop
nature: crop, crops, corn, wheat | crop row, crop, plant corn, plant wheat, wheat, corn
nature: volcano | volcano
nature: coral, coral reef | coral
nature: seaweed, kelp | seaweed, kelp
nature: mountain, hill | mountain, hill
"""

# A building word can be a prop file and the other way round (SM_Prop_Drone, SM_Env_Sandbag).
KIND_ALSO = {
    "vehicle": {"vehicle", "prop"},
    "building": {"building", "prop", "nature"},
    "prop": {"prop", "vehicle", "nature", "building"},
    "nature": {"nature", "prop"},
    "character": {"character"},
}
# Vehicles that only ever exist as SM_Veh_ files; "tank" as a prop is a water tank.
STRICT_WORDS = {"tank", "truck", "car", "ship", "boat", "bus", "van", "jet", "plane", "train"}

# Made larger than people can use them, in metres: the lever of a slot machine of 3.8 metres is out of reach.
AT_MOST = {"slot machine": 2.3}

# What file names do not tell. Looked at in renders; keys are "pack|file stem".
MODEL_NOTES = {
    "Police Station|SM_Prop_Drone_01": "quadcopter camera",
    "Horror Asylum|SM_Prop_Checkers_Board_01": "set",       # with its men on it; Board_02 is the empty one, to play on
    "Spy Kit|SK_Prop_Drone_01": "quadcopter small",
    "Military Pack|SM_Veh_Drone_01": "fixed wing plane large predator reaper",
    # Every one of these is a palm; only the ones called Round and Generic are leafy.
    **{f"{pack}|SM_Env_Tree_{size}0{number}": "palm" for pack in ("Military Pack", "Casino")
       for size in ("", "Small_", "Big_", "Large_", "Bush_") for number in range(1, 5)},
    **{f"Ancient Empire|SM_Env_Tree_Bush_0{number}": "palm" for number in range(1, 4)},
    "Shops Pack|SM_Env_Tree_04": "palm",
    "War Pack|SM_Veh_American_Car_01": "jeep",
    "Palm City|SM_Veh_E_Scooter_01": "toy",         # to stand on
    "Shops Pack|SM_Prop_Sport_Scooter_01": "toy",
    # Whole houses under another name; the ones called Single, Double and Large are open shells.
    **{f"Western Frontier Pack|SM_Bld_Mexican_{number}": "house" for number in ("01", "02", "04")},
    **{f"Western Frontier Pack|SM_Bld_Quarry_{number}": "house" for number in ("01", "02", "04")},
    # The full ships are called hull too.
    "Pirate Pack|SM_Veh_Veh_Boat_Large_01_Hull": "ship pirate galleon large boat",
    "Pirate Pack|SM_Veh_Boat_Warship_01_Hull": "ship warship galleon large",
    **{f"Sci-Fi Worlds Pack|SM_Env_Rock_0{number}": "basalt" for number in range(4, 9)},
}
# Single models of packs outside the family: (pack, member) -> (words of its name, metres high in a game).
SINGLE_MODELS = {
    # A board with eight men on it, drawn a hundred times too small; as high as this it is half a metre wide.
    ("Synty/SIMPLE - Apocalypse Interiors/SIMPLE_Apocalypse_Interiors_SourceFiles.zip", "FBX/AI_Prop_Chess.fbx"): ("chess", 0.12),
}
# Somebody who rolls or slides and needs no legs that move.
ON_WHEELS = {"SK_Chr_Helper_Bot_01", "SM_Chr_Helper_Bot_01"}
# What people read instead of the file's own name.
SHOWN_AS = {f"Western Frontier Pack|SM_Bld_{kind}_{number}": f"{name}_{number}"
            for kind, name in (("Mexican", "House"), ("Quarry", "Wooden_House")) for number in ("01", "02", "04")}
# Models that look unfinished on their own.
SKIP_MODELS = {
    "Military Pack|SK_Veh_Drone_01",            # wings on edge; SM_Veh_Drone_01 is the good one
    "Dungeon Realms|Chr_Undead_Knight_01", "Dungeon Realms|SK_Chr_Undead_Knight_01",   # his head is a file of its own
    "Casino|SM_Prop_Slot_Machine_Screen_01",    # the picture for the machine
    "Military Pack|SM_Veh_Truck_01",            # a bare chassis; the load bed is a separate file
    "Construction Pack|SM_Bld_Crane_01",        # the mast without its arm
    "Construction Pack|SM_Prop_TrafficLight_Directional_01",    # an arrow board on a trailer
    "Battle Royale Pack|SM_Env_Bridge_01",      # the pack's picture does not fit them
    "Battle Royale Pack|SM_Env_Bridge_02",
    "Fantasy Kingdom Pack|SM_Prop_Hay_Bale_01",     # its material is called glass, and becomes glass
    "Fantasy Kingdom Pack|SM_Prop_Hay_Cart_01",
    "Fantasy Kingdom Pack|SM_Env_Big_Tree_01",      # one giant red tree on a rock, not a wood
    "Meadow Forest - Nature Biome|SM_Veh_Steam_Car_01",     # a toy train engine
    "Meadow Forest - Nature Biome|SM_Prop_Mushroom_01",     # a thin blue stalk
    "Nature Pack|SM_Plant_Mushrooms_01", "Nature Pack|SM_Plant_Mushrooms_06",       # shelves for a trunk
    "Sci-Fi Worlds Pack|SM_Env_Floating_Crystal_01",        # black splinters in the air
    "Sci-Fi Worlds Pack|SM_Env_Floating_Crystal_02",
    *(f"Sci-Fi Worlds Pack|SM_Env_Rock_0{number}" for number in (5, 6, 7)),     # the column of Rock_04 again
    "Pirate Pack|SM_Veh_Boat_Warship_01_Hull_Upsized",      # the warship again, only bigger
    "Pirate Pack|SM_Veh_Boat_Warship_01_Hull_Pirate",       # these ships have no masts
    *(f"Pirate Realm|SM_Veh_Ship_{size}_Hull_{number:02d}" for size in "SML" for number in range(1, 10)),
    "Sci-Fi Space Pack|SM_Env_PlanetRings_01",  # only the ring, without its planet
    "City Pack|SM_Prop_Billboard_01", "Shopping Plaza Map|SM_Prop_Billboard_01",    # frames without a picture
    "Shopping Plaza Map|SM_Prop_Billboard_02", "Police Station|SM_Prop_Billboard_01", "Gang Warfare Pack|SM_Prop_Billboard_01",
    "City Pack|SM_Prop_Umbrella_01",     # one to carry
    "Palm City|SM_Veh_Scooter_01",              # for people who cannot walk
    "Town Pack|SM_Bld_House_Preset_02",         # a garden shed
    "Horror Asylum|SM_Wep_Pipe_01",             # a club with spikes
    "Horror Mansion|SM_Env_SteppingStone_01", "Horror Mansion|SM_Env_SteppingStone_02",
    "Horror Asylum|SM_Prop_Grave_01",           # only the earth of it
    "Horror Carnival|SM_Prop_Light_Pole_01",    # a lamp of a film crew
    "Horror Mansion|SM_Prop_Torch_01", "Horror Mansion|SM_Prop_Torch_02",       # a flashlight
    "Military Pack|SM_Prop_Cart_Stall_01",      # its canopy floats in the air
    "Nature Pack|SM_Plant_03",                  # the same red flower as SM_Plant_02
    "City Pack|SM_Prop_Sign_Arrow_01",          # hangs from a ceiling
    "Military Pack|SM_Bld_Village_ArchwayBridge_01", "Military Pack|SM_Bld_Village_ArchwayBridge_02",
    # Letters for the front of a shop, and one that is not for children.
    *(f"City Pack|SM_Prop_Sign_{name}_01" for name in ("Bar", "Pub", "XXX", "Cafe", "Pizza", "Barber", "Hotel", "Police")),
    # Planks without posts.
    *(f"Farm Pack|SM_Prop_Fence_{name}" for name in (
        "Wood_01", "Wood_02", "Wood_03", "Wood_Round_01", "Wood_Round_02", "Wood_Round_03", "Wood_Round_Inset_01", "Wood_Round_Inset_02",
        "Wood_Round_Inset_03", "Painted_01", "Painted_02", "Fancy_01", "Fancy_02", "Fancy_03", "Wire_03", "Wire_04")),
}

# One word that means something else beside others: (word in the name or role, word in what is told of it, the thing).
MEANS = (("captain|skipper", r"pirates?|ship wheel|wheel of (?:your|the|her|his) (?:sailing |wooden )?ship|sailing ship|galleon", "pirate"), ("board", r"squares?|chess|figures?|draughts", "chess board"), ("station", r"space|orbit|planets?|suns?|spaceships?", "space station"),
         ("shop|store|stand", r"(?:market )?stall", "market stall"))

# Words that decide between look-alikes when the template says them.
TELLING = {
    "quadcopter": ("quadcopter", "quadrotor", "quad copter", "four rotor", "4 rotor", "fpv",
                   "spinning rotors", "rotors"),
    "small": ("small", "mini", "tiny", "little"),
    "large": ("large", "big", "huge", "heavy", "giant"),
    "destroyed": ("destroyed", "ruined", "wrecked", "burnt", "burned", "shelled", "wreck"),
    "transport": ("transport", "cargo", "carrier"),
    "attack": ("attack", "gunship"),
}

PART_WORDS = set(
    "door window glass lid trigger mag magazine wheel blade end corner half base top bottom "
    "frame support section edge handle roof floor stair stairs ladder railing rail pole hook bracket "
    "rope chain insert trim cap beam ramp seat bumper exhaust panel piece shard branch barrel "
    "patch background interior stand pile slope curve angle topper gutter pipe sign post "
    "cover cloth canopy tray armour armor module mod attachment sight slide charge hand arm "
    "leg head hair wing tail lights light bolt shell case cases handlebars skirt sail mast "
    "rigging rudder oar oars plinth step steps path clock figurehead control room tanker "
    "duffel duffle framed dirt spawner destructible patch hat nose mask "
    "scarf face neck torso cloud armchair wall drawbridge addon hoarding battlement gate deck "
    "facade insert overgrowth greeble strut ornament entrance chimney shutter awning trellis "
    "walkway hitch rocking shelf stand dolly baton cable foundation socket hinge cape pillar "
    "bonnet fender undercarriage engine toilet spoiler lidar rollcage grate plug ladder ram capstan root "
    "clump beard front back middle rear sticker windscreen bowsprit hatch floor helm desk "
    "drain bars corbels arrowslit closed connector grate ratlines cutout bush balcony battlements gable gutter hatch shard shards press work gym".split())
# Says where a model belongs, not what it is: "Village_01" is a house, "Village_Archway_01" is not.
ONLY_ALONE = {"village"}
# Whole buildings and vehicles put together from parts by the artist.
WHOLE_WORDS = {"preset", "complete"}
# A word that makes it another thing: a rocket truck is not a truck, a palm not any tree.
OTHER_WORDS = set(
    "ambo taxi hearse police rocket radar fire palm stump cluster parachute garbage food ice toy candy "
    "christmas icon hover mini hot patrol coffee pirate alien zombie skeleton water oil gas "
    "bank flag throne icecream pumpkin snow treasure tent hull "
    "trailer village crate tank kid baby bare old firework dock steam table chair cabin spike "
    "easter chef cook corn wheat gnome number toilet doll cone jeep mobility booth cardboard floating".split())
NEUTRAL_WORDS = set(
    "male female man woman preset combined generic wood wooden metal concrete stone brick "
    "usa american russian russia german germany british england scifi worlds sci fi alt "
    "medium polygon city warrior unreal optimized".split())
# Somebody nobody means who asks for a person: only when the template says such a word itself.
MONSTER_WORDS = frozenset("undead zombie skeleton ghoul demon mutant alien goblin troll orc ork golem werewolf ghost robot android cyborg "
                          "dwarf dwarven elf elven gnome giant kid baby animatronic scarecrow gimp bare underwear topless murder pleasure pig infected cryo dead".split())
# Who is a woman and who a man, in a template and in a file name.
WOMAN_WORDS = frozenset("she her woman female girl lady queen princess mother mom daughter sister grandmother granny aunt wife "
                        "cowgirl huntress heroine witch waitress policewoman businesswoman".split())
MAN_WORDS = frozenset("he his him man male boy king prince father dad son brother grandfather grandpa uncle husband cowboy "
                      "policeman businessman gentleman".split())
# What a thing is made of: a "wooden fence" is no wire fence.
MADE_OF = {"wood", "metal", "wire", "stone", "brick", "concrete", "bamboo"}
BROKEN_WORDS = {"destroyed", "damaged", "broken", "burnt", "wreck", "wrecked", "rubble",
                 "ruin", "ruins", "dead", "rotten"}
SPELLING = {"solider": "soldier", "hanger": "hangar", "missle": "missile", "satelite": "satellite",
             "rouge": "rogue", "outhose": "outhouse", "camo": "camonetting", "tires": "tire",
             "armoured": "armored", "gernman": "german", "stair": "stairs"}
ENEMY = re.compile(r"\b(enemy|enemies|hostile|opposing|rival|evil|invader|raider|insurgent|"
                    r"rebel|bandit|attacker)s?\b")
SKIP_STEM = re.compile(
    r"attach|collision|collider|_lod\d|skydome|skybox|_hair|eyebrow|_eyes|_fx_|^fx|lightray|"
    r"background|(?<!playing)(?<!item)_card_|_br(_|$)|gib_|_blocker|primitive|_icon|_note_|_ui_|_decal|_pawn|playing_card_low", re.IGNORECASE)

# ---------------------------------------------------------------------------
# Colours: packs that ship the same model painted for several armies.
# default texture -> {colour: texture}. Same layout, checked on renders.
# ---------------------------------------------------------------------------

_LAND = "Textures/PolygonMilitary_Land_Vehicles_{}.png"
_BODY = "Textures/PolygonMilitary_Texture_{}_A.png"
FINISHES = {
    "Military Pack": {
        _LAND.format("03"): {"green": "Textures/Land_Vehicle_Master_01.png",
                             "sand": _LAND.format("05"), "grey": _LAND.format("04"),
                             "black": _LAND.format("08")},
        _BODY.format("01"): {"green": _BODY.format("04"), "sand": _BODY.format("01"),
                             "grey": _BODY.format("03"), "black": _BODY.format("02")},
        "Textures/Veh_Heli_01_A.png": {"green": "Textures/Veh_Heli_01_C.png",
                                       "grey": "Textures/Veh_Heli_01_A.png",
                                       "black": "Textures/Veh_Heli_01_B.png"},
    },
}
COLOUR_WORDS = {
    "green": ("green", "olive", "woodland", "forest camouflage", "jungle"),
    "sand": ("sand", "tan", "desert", "beige", "brown", "khaki", "mud"),
    "grey": ("grey", "gray", "winter", "white", "snow", "silver"),
    "black": ("black", "dark", "night"),
}

# Seamless ground textures: name -> (words in a setting, pack, texture).
_NATURE = "Synty/POLYGON - Nature Pack/POLYGON_Nature_SourceFiles_v3.zip"
_MEADOW = ("Synty/POLYGON - Meadow Forest - Nature Biome/"
           "POLYGON_NatureBiomes_MeadowForest_SourceFiles_v3.zip")
_WAREHOUSE = ("Synty/POLYGON - Military Warehouse Map/"
              "POLYGON_Military_Warehouse_SourceFiles_v1.zip")
# A clean slab; the concrete of the meadow pack looks like camouflage.
_RACER = "Synty/POLYGON - Pro Racer/POLYGON_Pro_Racer_SourceFiles_v3.zip"
GROUNDS = {
    "grass": ("grass field farmland meadow forest woodland park countryside farm jungle plain",
              _NATURE, "Textures/Ground_Textures/Grass.png"),
    "dry grass": ("steppe savanna prairie", _WAREHOUSE, "SourceFiles/Textures/Grass_Dry_01.png"),
    "mud": ("mud muddy swamp marsh trench bog", _NATURE, "Textures/Ground_Textures/Mud.png"),
    "dirt": ("dirt dusty wasteland quarry", _WAREHOUSE, "SourceFiles/Textures/Dirt_Dry_01.png"),
    "sand": ("beach island coast tropical", _NATURE, "Textures/Ground_Textures/Sand.png"),
    "desert": ("desert sand dune mars canyon", _NATURE, "Textures/Ground_Textures/Sand_Desert.png"),
    "snow": ("snow snowy arctic frozen ice", _NATURE, "Textures/Ground_Textures/Snow.png"),
    "stone": ("dungeon cave crypt castle courtyard", _MEADOW,
              "Textures/Terrain/Cobblestone_Texture_01.png"),
    "concrete": ("city street airport hangar warehouse factory", _RACER,
                 "SourceFiles/Textures/ProRacer/Ground/Concrete_01.png"),
}

# ---------------------------------------------------------------------------
# Animation clips that retarget onto the POLYGON skeleton.
# ---------------------------------------------------------------------------

_LOCOMOTION = "Synty/ANIMATION - Base Locomotion/ANIMATION_Base_Locomotion_SourceFiles_v3.zip"
_CLIP_ROOT = "SourceFiles/Animations/Polygon/"
CLIPS = {
    "male": {
        "idle": (_LOCOMOTION, _CLIP_ROOT + "Masculine/Idle/A_Idle_Standing_Masc.fbx"),
        "walk": (_LOCOMOTION, _CLIP_ROOT + "Masculine/Locomotion/Walk/A_Walk_F_Masc.fbx"),
        "run": (_LOCOMOTION, _CLIP_ROOT + "Masculine/Locomotion/Run/A_Run_F_Masc.fbx"),
    },
    "female": {
        "idle": (_LOCOMOTION, _CLIP_ROOT + "Feminine/Idle/A_Idle_Standing_Femn.fbx"),
        "walk": (_LOCOMOTION, _CLIP_ROOT + "Feminine/Locomotion/Walk/A_Walk_F_Femn.fbx"),
        "run": (_LOCOMOTION, _CLIP_ROOT + "Feminine/Locomotion/Run/A_Run_F_Femn.fbx"),
    },
}
