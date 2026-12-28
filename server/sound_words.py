"""What the words of a game template mean for its sounds.

Every row says: these words mean this thing, and this thing has these recipes ("cannon") in
sound_bank_war or sound_bank_life, or it has none ("!radio", a name of their GAPS; "?bow-real" is
said only when no recipe before it fits this kind of game; "~roulette" says that the sound before
it plays, and what it stands for). Rows are read from the top, the special
ones first. Nothing is guessed: words that stand in no row find no
sound, and `sound_finder.gaps` says so. A row whose recipes are made for another kind of game
(a studio bow outside of fantasy) finds nothing either.

To teach DEX a new wish, add a row here. To give it a new recording, add a recipe to a bank.
"@engine", "@steps" and the like stand for what the cast and the ground of this game decide.
"""

from __future__ import annotations

import re

Row = tuple[str, str]           # (pattern of the words, recipes and gaps separated by spaces)

# ---------------------------------------------------------------------------
# Kinds of games
# ---------------------------------------------------------------------------

STYLES: tuple[Row, ...] = (
    (r"\b(8.?bit|16.?bit|retro|chip ?tunes?|pixel ?art|pixels|pixelated|arcade cabinet)\b", "retro"),
    (r"\b(sci.?fi|science fiction|outer space|in space|space ?(?:ships?|stations?|games?|shooters?|opera|travel\w*|combat|battles?|colon\w+|explor\w+|"
     r"wars?|fighters?|pirates?|marines?|crafts?)|futur\w+|laser\w*|plasma|cyber\w*|aliens?|android\w*|mechs?|"
     r"starships?|planets?|galax\w+|robots?|droids?)\b", "scifi"),
    (r"\b(fantasy|medieval|magic\w*|wizards?|witch\w*|sorcer\w+|knights?|swords?|castles?|dragons?|elf|elves|dwar\w+|"
     r"orcs?|goblins?|kingdoms?|dungeons?|vikings?|potions?|pirates?|spells?)\b", "fantasy"),
)
FIGHT = (r"\b(enem(?:y|ies)|shoot\w*|fight\w*|kill\w*|battle\w*|wars?|warfare|combat|weapons?|attack\w*|zombies?|bandits?|"
         r"raiders?|swords?)\b")
GUNS = (r"\b(guns?|rifles?|pistols?|shotguns?|snipers?|machine ?guns?|tanks?|soldiers?|infantry|troops|artillery|missiles?|"
        r"cannons?|military|army|grenades?|marines?|shooter|gangsters?|torpedo\w*|war ?ships?|battle ?ships?|depth charges?)\b")
WAR = r"\b(war|warfare|battlefields?|military|army|armies|soldiers?|infantry|troops|artillery|tanks?|front ?line|platoon|squad)\b"
# Before there were motors. Not "ancient": that is said of ruins in games of every time.
OLD = (r"\b(wild west|old west|cowboys?|sheriffs?|outlaws?|gold rush|romans?|pharaohs?|victorian|colonial|stone age|prehistoric|samurai|"
       r"feudal|napoleon\w*|1\dth century|antiquity|muskets?|flintlocks?|redcoats?|buccaneers?|privateers?)\b|"
       r"\b(?:in|of|from|around|year|circa|anno|until|since) (?:the )?(?:year )?1[0-8]\d\ds?\b(?! ?(?:\w*met\w+|k?m\b|coins?|points?|gold|men\b|"
       r"soldiers?|units?|enem\w+|players?|credits?|dollars?))")
# Of the whole game only, not of a ruin in it. A fantasy world is old too, unless one of MODERN_TIMES is in it.
OLD_KIND = r"\b(medieval|middle ages|(?<!space )(?<!air )pirates?|corsairs?|sailing ships?)\b"
MODERN_TIMES = (r"\b(modern|today|nowadays|futur\w+|20\d\d|cars?|trucks?|motor ?\w*|rifles?|machine ?guns?|shot ?guns?|police\w*|helicopters?|computers?|"
                r"phones?|robots?|cyber\w*|subway|airports?|lasers?|tanks?)\b")
# Nobody is left who drives, shops or goes to work.
EMPTY_WORLD = (r"\b(zombies?|undead|infected|outbreak|pandemic|post-?apocal\w+|apocal\w+|after the (?:end|war|fall|collapse|bombs?)|"
               r"last (?:man|woman|human|people|survivors?)|the (?:walking )?dead)\b")
EMPTY = r"\b(empty|abandoned|deserted|lonely|forgotten|dead|ghost town)\b"
IN_SPACE = (r"\b(space ?stations?|space ?ships?|star ?ships?|space ?crafts?|space ?colon\w+|moon ?base|orbital|in orbit|outer space|in space|"
            r"through space|galax\w+|mother ?ships?)\b")
WEST = r"\b(wild west|old west|cowboys?|sheriffs?|outlaws?|gunslingers?)\b"
RACE = r"\b(rac(?:e|es|ing|er|ers)|karts?|rally|formula|grand prix|laps?|time trial)\b"
SPORT = (r"\b(sports?|football|soccer|basketball|handball|volleyball|hockey|tennis|golf|baseball|olympic\w*|championship|"
         r"tournament|league|goalkeeper|referee)\b")

# ---------------------------------------------------------------------------
# Who and what is in the game
# ---------------------------------------------------------------------------

# What drives, flies or swims -> its engine. "" = it has none and needs none.
ENGINES: tuple[Row, ...] = (
    (r"\b(wreck\w*|destroyed|ruined|burn(?:t|ed)[ -]?out|broken|abandoned)\b", ""),
    (r"\b(drones?|quadcopters?|quad-?rotors?|uavs?)\b", "!drone-rotor"),
    (r"\b(helicopters?|choppers?|gunships?|attack heli\w*)\b", "helicopter"),
    (r"\b(submarines?|u-?boats?)\b", "!submarine"),
    (r"\b(hover\w*|speeders?|anti-?grav\w*|floating (?:car|bike)s?)\b", "hover"),
    (r"\b(space ?ships?|star ?ships?|ufos?|saucers?|shuttles?|star ?fighters?|space ?fighters?|mother ?ships?)\b", "spaceship"),
    (r"\b(fighter jets?|jet fighters?|stealth (?:fighter|bomber)s?)\b", "jet !jet-fighter"),
    (r"\b(jets?|airliners?|passenger planes?)\b", "jet"),
    (r"\b(gliders?|balloons?|zeppelins?|airships?)\b", ""),
    (r"\b((?:air|aero)?planes?|bi-?planes?|propellers?|war ?planes?|bombers?|spitfires?|crop ?dusters?)\b", "propeller"),
    (r"\b(apcs?|ifvs?|half-?tracks?|light tanks?|armou?red (?:personnel )?carriers?|tankettes?)\b", "tank-engine/light"),
    (r"\b(tanks?|panzers?|tracked|self-?propelled|bulldozers?|excavators?|diggers?)\b", "tank-engine"),
    (r"\b(howitzers?|mortars?|catapults?|ballistas?|trebuchets?|cannons?|turrets?)\b", ""),
    (r"\b(horse|ox|donkey|hand|wooden|market)[ -]?(?:drawn )?(?:carts?|wagons?|carriages?)\b|\b(carriages?|stage ?coach\w*|"
     r"sle(?:dge|igh|d)s?|bicycles?|push ?carts?|wheel ?barrows?|trolleys?|chariots?)\b", ""),
    (r"\b(go-?karts?|karts?|buggy|buggies|quads?|atvs?|four-?wheelers?|golf carts?)\b", "buggy-engine"),
    (r"\b(motor ?bikes?|motor ?cycles?|scooters?|mopeds?|dirt ?bikes?|bikers?)\b", "motorbike"),
    (r"\b(rac(?:ing|e) ?cars?|racers?|sports ?cars?|rally ?cars?|super ?cars?|muscle ?cars?|formula|stock ?cars?)\b", "race-engine"),
    (r"\b(jeeps?|humvees?|pick-?ups?|off-?road\w*|4x4|suvs?|armou?red cars?|patrol cars?|technicals?)\b", "truck-engine/jeep"),
    (r"\b(tractors?|combines?|harvesters?|trucks?|lorr(?:y|ies)|bus|buses|coach|fire engines?|ambulances?|launchers?|"
     r"anti-?air\w*|aa|sam|supply vehicles?|vans?|camper\w*)\b", "truck-engine"),
    (r"\b(old|vintage|classic|antique|1920s|1930s|1940s|old-?timer)\b.*\bcars?\b", "car-engine/old"),
    (r"\b(cars?|taxis?|cabs?|sedans?|police cars?|automobiles?)\b", "car-engine"),
    (r"\b(steam (?:trains?|locomotives?|engines?)|locomotives?)\b", "steam-engine"),
    (r"\b(trains?|trams?|subway|metro|monorail)\b", "train"),
    (r"\b(sail\w*|galleons?|pirate ships?|schooners?|caravels?|long ?ships?|viking ships?|sloops?|frigates?|yachts?|wooden ships?)\b", "sail !sails"),
    (r"\b(rafts?|canoes?|kayaks?|row(?:ing)? ?boats?|gondolas?|dingh(?:y|ies))\b", "hull"),
    (r"\b(motor ?boats?|speed ?boats?|patrol boats?|fishing boats?|boats?|landing crafts?|jet ?skis?)\b", "boat-engine"),
    (r"\b(ships?|ferr(?:y|ies)|cruisers?|destroyers?|battle ?ships?|aircraft carriers?|tankers?|freighters?|war ?ships?)\b", "!big-ship"),
    (r"\b(lawn ?mowers?)\b", "mower"), (r"\b(ski ?lifts?|cable ?cars?|chair ?lifts?)\b", "ski-lift"),
    (r"\b(carts?|wagons?)\b", ""),
)

# Things that stand somewhere and are heard there all the time.
THINGS: tuple[Row, ...] = (
    (r"\b(camp ?fires?|bonfires?|torch(?:es)?|fire ?places?|hearths?|furnaces?|braziers?|fire pits?)\b", "fire"),
    (r"\b(water ?falls?)\b", "water !waterfall"), (r"\b(fountains?|streams?|brooks?|springs?)\b", "water"),
    (r"\b(generators?)\b", "machine"), (r"\b(reactors?|power cores?|power plants?)\b", "!reactor"),
    (r"\b(sirens?|alarms?)\b", "!alarm"),
)

# Vehicles and guns of a fight -> what their shots sound like.
VEHICLE_SHOTS: tuple[Row, ...] = (
    (r"\b(missiles?|rockets?|anti-?air\w*|sam|launchers?|torpedo\w*|katyusha)\b", "missile"),
    (r"\b(auto ?cannons?|flak|chain ?guns?|ifvs?|gunships?|20 ?mm|30 ?mm)\b", "autocannon"),
    (r"\b(howitzers?|artillery|mortars?)\b", "artillery"),
    (r"\b(galleons?|pirate|sail\w*|medieval|fort|castle|black powder|broadsides?)\b", "old-cannon"),
    (r"\b(lasers?|plasma|blasters?|star ?fighters?|space ?ships?|space ?fighters?)\b", "laser/cannon"),
    (r"\b(tanks?|panzers?|tank destroyers?|battle ?ships?|destroyers?|cannons?|bunkers?)\b", "cannon"),
    (r"\b(machine ?guns?|mg|gatling|fighters?|war ?planes?|jeeps?|humvees?|technicals?|turrets?|apcs?|helicopters?)\b", "burst/heavy"),
)

# What people carry or can do -> what their attack sounds like.
WEAPONS: tuple[Row, ...] = (
    (r"\b(silenced|silencers?|suppressed|suppressors?)\b", "!silenced"),
    (r"\b(snipers?|marksm[ae]n|sharp ?shooters?)\b", "sniper"),
    (r"\b(shot ?guns?|buckshot|pump[ -]?action)\b", "shotgun"),
    (r"\b(flame ?throwers?)\b", "!flamethrower"),
    (r"\b(mini ?guns?|gatling)\b", "!minigun"),
    (r"\b(lasers?|blasters?|plasma|phasers?|energy (?:rifle|gun|weapon)s?)\b", "laser"),
    (r"\b(rocket ?launchers?|rpgs?|bazookas?|grenadiers?|missile troops?)\b", "missile"),
    (r"\b(bows?|archers?|cross ?bows?|bowm[ae]n)\b", "bow ?bow-real"),
    (r"\b(muskets?|musketeers?|flintlocks?|blunderbuss\w*|arquebus\w*|redcoats?|black ?powder)\b", "old-gun !old-gun"),
    (r"\b(revolvers?|cow ?boys?|sheriffs?|outlaws?|gunslingers?)\b", "pistol/revolver"),
    (r"\b(submachine|smg|uzi|mobsters?|gangsters?)\b", "burst/smg"),
    (r"\b(machine ?gun\w*|mg|gunners?|automatic|assault rifles?|squads?|platoons?|commandos?)\b", "burst"),
    (r"\b(pistols?|hand ?guns?|police\w*|detectives?|cops?)\b", "pistol"),
    (r"\b(fire (?:mages?|wizards?|witch\w*)|pyromancers?|fire ?balls?)\b", "fire-magic"),
    (r"\b(ice (?:mages?|wizards?|witch\w*)|frost (?:mages?|spells?))\b", "ice-magic"),
    (r"\b(necromancers?|dark (?:mages?|wizards?|lords?)|warlocks?|cultists?)\b", "dark-magic"),
    (r"\b(wizards?|mages?|witch\w*|sorcer\w+|magicians?|shamans?|druids?|enchant\w+|spell\w*)\b", "magic"),
    (r"\b(swords?|knights?|blades?|axes?|daggers?|spears?|katanas?|vikings?|pirates?|warriors?|ninjas?|samurai|swordsm[ae]n|"
     r"barbarians?|gladiators?|bandits?|thie(?:f|ves)|raiders?|cutlass(?:es)?|sab(?:re|er)s?|rapiers?|machetes?|kni(?:fe|ves))\b", "sword"),
    (r"\b(bats?|clubs?|crow ?bars?|batons?|truncheons?|maces?|cudgels?|staffs?|sticks?|pipes?|wrench(?:es)?|sledge ?hammers?|war ?hammers?)\b", "swing"),
    (r"\b(rifles?|soldiers?|infantry|guns?|shoots?|troopers?|marines?|hunters?|guerrillas?|mercenar\w+)\b", "rifle"),
    (r"\b(fists?|punch\w*|box(?:er|ers|ing)|kick\w*|brawl\w*|wrestl\w+|karate|martial)\b", "punch"),
)
# These only suggest a weapon; what is told of them counts more ("Outlaw: shoots with a rifle").
PERHAPS = (r"\b(cow ?boys?|sheriffs?|outlaws?|gunslingers?|mobsters?|gangsters?|squads?|platoons?|commandos?|police\w*|detectives?|cops?|"
           r"vikings?|pirates?|warriors?|bandits?|thie(?:f|ves)|raiders?|soldiers?|infantry|troopers?|marines?|hunters?|guerrillas?|"
           r"mercenar\w+)\b")
# What the player pushes into the weapon he carries. Every weapon that is named counts.
RELOADS: tuple[Row, ...] = (
    (r"\b(muskets?|flintlocks?|blunderbuss\w*|arquebus\w*)\b", "!old-reload"),
    (r"\b(shot ?guns?|pump[ -]?action)\b", "reload/shotgun"), (r"\b(revolvers?|six-?shooters?)\b", "reload/revolver"),
    (r"\b(pistols?|hand ?guns?|sidearms?)\b", "reload/pistol"),
    (r"\b(lasers?|blasters?|plasma|phasers?|energy (?:rifle|gun|weapon|cell)s?)\b", "energy-reload"),
    (r"\b(rifles?|carbines?|machine ?guns?|submachine|smg|snipers?|magazines?|uzi)\b", "reload"),
)
# Work that is done with a swing.
WORKERS: tuple[Row, ...] = (
    (r"\b(lumber ?jacks?|wood ?cutters?|loggers?)\b", "chop"), (r"\b(miners?|quarrym[ae]n)\b", "mine-stone"),
    (r"\b(black ?smiths?|smiths?|armou?rers?)\b", "anvil"), (r"\b(carpenters?|builders?)\b", "hammer"),
)

# Made-up creatures: pattern -> (now and then, attack, hurt, death, its steps; "ground" = like people).
ZOMBIE = ("zombie", "bite", "beast-hurt", "beast-death", "ground")
BUG = ("bug-monster", "bite", "bug-monster", "beast-death", "")
MECH = ("robot", "laser/cannon", "robot-hurt", "robot-death", "step-mech")
# Names that say nothing by themselves: a walker is a zombie among zombies, a machine among machines, or somebody with a dog.
ZOMBIE_NAMES = (r"\b(walkers?|runners?|crawlers?|spitters?|screamers?|shamblers?|stalkers?|boomers?|bloaters?|lurkers?|biters?|roamers?|hordes?|"
                r"brutes?|chargers?|swarm)\b")
CRAWLER_NAMES = r"\b(crawlers?|swarm\w*|scuttlers?|hatchlings?|larvae?|parasites?|face ?huggers?|spiderlings?)\b"
WALKING_MACHINE = r"\b(machines?|robots?|mechs?|mechanical|legged|armou?red|steel)\b"
MONSTERS: tuple[tuple[str, tuple[str, str, str, str, str]], ...] = (
    (r"\b(dragons?|wyverns?|drakes?)\b", ("giant-growl", "dragon", "giant-hurt", "giant-death", "step-big")),
    (r"\b(giants?(?! \w)|ogres?|trolls?|golems?|titans?|cyclops|dinosaurs?|t-?rex|triceratops|kraken)\b",
     ("giant-growl", "giant-attack", "giant-hurt", "giant-death", "step-big")),
    (r"\b(zombies?|undead|ghouls?|mutants?|infected|(?:walking|living) dead|mummy|mummies)\b", ZOMBIE),
    (r"\b(ghosts?|spirits?|wraiths?|phantoms?|banshees?|spect(?:er|re)s?|shades?)\b", ("ghost", "ghost", "ghost", "ghost", "")),
    (r"\b(skeletons?)\b", ("", "sword", "bone-break", "bone-break", "ground")),
    (r"\b(goblins?|orcs?|imps?|kobolds?)\b", ("goblin", "sword", "beast-hurt", "beast-death", "ground")),
    (r"\b(slimes?|blobs?|jell(?:y|ies)|oozes?)\b", ("", "slime", "slime", "slime", "slime")),
    (r"\b(giant (?:spiders?|insects?|bugs?|ants?|scorpions?|wasps?))\b", BUG),
    (r"\b(mechs?|battle ?robots?|(?:war|battle) (?:machines?|walkers?))\b", MECH),
    (r"\b(robots?|androids?|droids?|cyborgs?|bots?)\b", ("robot", "laser", "robot-hurt", "robot-death", "")),
    (r"\b(aliens?|xenomorphs?)\b", ("screech", "beast-attack", "beast-hurt", "beast-death", "ground")),
    (r"\b(were ?wol(?:f|ves)|demons?|devils?|monsters?|beasts?|creatures?|gargoyles?|minotaurs?|hell ?hounds?|vampires?)\b",
     ("growl", "roar", "beast-hurt", "beast-death", "ground")),
)

# Living animals: only a recording of that animal or a near relative; every other one stays silent.
ANIMALS: tuple[Row, ...] = (
    (r"\b(roosters?|cockerels?|cocks?)\b", "rooster"), (r"\b(chicks?)\b", "chick"),
    (r"\b(chickens?|hens?)\b", "!chicken"), (r"\b(horses?|pon(?:y|ies)|mares?|stallions?|foals?)\b", "horse"),
    (r"\b(pigs?|piglets?|boars?|sows?|hogs?)\b", "pig"), (r"\b(goose|geese|ganders?)\b", "goose"),
    (r"\b(cats?|kittens?)\b", "cat"), (r"\b(owls?)\b", "owl"), (r"\b(woodpeckers?)\b", "woodpecker"),
    (r"\b(hawks?|eagles?|falcons?|kites?|buzzards?)\b", "hawk"),
    (r"\b(birds?|songbirds?|sparrows?|finch(?:es)?|robins?)\b", "bird"),
    (r"\b(cows?|bulls?|oxen|ox|cal(?:f|ves)|cattle)\b", "!cow"), (r"\b(sheep|lambs?|rams?)\b", "!sheep"), (r"\b(goats?)\b", "!goat"),
    (r"\b(dogs?|pupp(?:y|ies)|hounds?|husk(?:y|ies))\b", "!dog"), (r"\b(wol(?:f|ves))\b", "!wolf"), (r"\b(bears?)\b", "!bear"),
    (r"\b(lions?|tigers?|panthers?|leopards?)\b", "!lion"), (r"\b(elephants?)\b", "!elephant"),
    (r"\b(monkeys?|apes?|gorillas?)\b", "!monkey"), (r"\b(deer|elks?|stags?|moose)\b", "!deer"), (r"\b(ducks?|ducklings?)\b", "!duck"),
    (r"\b(sea ?gulls?|gulls?)\b", "!gull"), (r"\b(crows?|ravens?)\b", "!crow"), (r"\b(frogs?|toads?)\b", "!frog"),
    (r"\b(snakes?|cobras?)\b", "!snake"), (r"\b(mouse|mice|rats?)\b", "!mouse"), (r"\b(whales?|orcas?)\b", "!whale"),
    (r"\b(dolphins?)\b", "!dolphin"), (r"\b(sharks?)\b", "!shark"),
    (r"\b(bees?|fl(?:y|ies)|crickets?|insects?|bugs?|beetles?)\b", "!insects"),
)
# Animals that hardly make a sound: nobody misses it, so nothing is said.
QUIET_ANIMALS = (r"\b(fish|fishes|rabbits?|hares?|bunn(?:y|ies)|turtles?|tortoises?|snails?|butterfl(?:y|ies)|lizards?|squirrels?|"
                 r"fox(?:es)?|giraffes?|spiders?|ants?|scorpions?|bats?)\b")
OTHER_ANIMALS = (r"\b(donkeys?|mules?|camels?|zebras?|penguins?|seals?|turkeys?|pigeons?|doves?|parrots?|vultures?|swans?|peacocks?|"
                 r"hippos?|rhinos?|crocodiles?|alligators?|kangaroos?|llamas?|alpacas?)\b")
HOOFS = r"\b(horses?|pon(?:y|ies)|mares?|stallions?|cavalry|donkeys?|mules?)\b"

# What an animal does that is heard: then the wish is about the animal and nothing else ("parrot squawk" is no parry).
ANIMAL_VOICE = (r"(?:squawk|cr(?:y|ie)|call|chirp|screech|scream|sing|song|howl|roar|growl|snort|grunt|hiss|bray|bellow|trumpet|croak|squeal|squeak|"
                r"chatter|noise|sound|voice|whinn|neigh|bark|bleat|moo|cluck|honk|hoot|purr|meow)\w*")
PEOPLE = (r"\b(man|men|woman|women|person|people|villagers?|farmers?|traders?|merchants?|sellers?|shop ?keepers?|soldiers?|infantry|"
          r"guards?|hero(?:es)?|heroine|player|knights?|wizards?|witch\w*|archers?|kings?|queens?|princes?s?|bandits?|thie(?:f|ves)|"
          r"pirates?|child|children|kids?|boys?|girls?|workers?|drivers?|police\w*|nurses?|doctors?|snipers?|warriors?|mages?|"
          r"neighbou?rs?|customers?|visitors?|passers?-?by|squads?|crew|team|black ?smiths?|smiths?|miners?|lumber ?jacks?|"
          r"inn ?keepers?|enem(?:y|ies)|raiders?|survivors?|elders?|mayors?|monks?|priests?|troopers?|cowboys?|sheriffs?|"
          r"(?:football|soccer|basketball|handball|hockey|tennis) players?|strikers?|goal ?keepers?|referees?|agents?|sp(?:y|ies)|"
          r"detectives?|explorers?|adventurers?|passengers?|citizens?|civilians?|station masters?|conductors?|waiters?|waitress\w*|"
          r"chefs?|cooks?|guests?|hunters?|rangers?|astronauts?|scientists?|engineers?|captains?|commanders?|medics?|tourists?|"
          r"students?|teachers?|hikers?|samurai|ninjas?|healers?|peasants?|servants?|scouts?|rebels?|assassins?|rogues?|outlaws?|"
          r"gunslingers?|sailors?|fisherm[ae]n|vikings?|druids?|el(?:f|ves)|dwar(?:f|ves))\b")
WOMEN = (r"\b(woman|women|girls?|queens?|princess\w*|witch\w*|heroine|female|mother|grand ?mothers?|lady|ladies|nurses?|sisters?|daughters?|wife|"
         r"bar ?maids?|waitress\w*)\b")
WOMEN_AND_CHILDREN = WOMEN[:-3] + r"|child|children|kids?|boys?|baby|babies)\b"

# ---------------------------------------------------------------------------
# Places
# ---------------------------------------------------------------------------

# (words, surroundings by day, at night). Read on the name of a map first, then on what is told of it.
PLACES: tuple[tuple[str, str, str], ...] = (
    (r"\b(under ?water|deep sea|sea ?bed|ocean floor)\b", "underwater", ""),
    (IN_SPACE, "space", ""), (r"\b(air ?locks?)\b", "space", ""),
    (r"\b(caves?|caverns?|mine shafts?|old mines?|gold mines?|grotto|catacombs?|tunnels?)\b", "cave", ""),
    (r"\b(haunted|ghosts?|asylum|grave ?yards?|cemeter(?:y|ies)|nightmares?|cursed)\b", "haunted", ""),
    (r"\b(castles?|dungeons?|fortress|castle keep|throne|cathedral|temples?|crypts?|tombs?|palace)\b", "castle", ""),
    (r"\b(taverns?|inns?|pubs?|saloon)\b", "tavern", ""),
    (r"\b(subway|metro)\b", "subway-station", ""), (r"\b(train station|railway station)\b", "train-station", ""),
    (r"\b(steam ?punk|boiler rooms?)\b", "steam-factory", ""),
    (r"\b(factor(?:y|ies)|steelworks|power plant|refiner(?:y|ies)|assembly line)\b", "factory", ""),
    (r"\b(construction site|building site)\b", "building-site", ""),
    (r"\b(offices?|control rooms?|command (?:centre|center|post)s?|laborator(?:y|ies)|bunkers?)\b", "office", ""),
    (r"\b(super ?markets?|shopping (?:mall|cent(?:er|re))|department store)\b", "supermarket", ""),
    (r"\b(night ?clubs?|disco|dance ?floor)\b", "club", ""),
    (r"\b(stadiums?|sports? halls?|gymnasium|basketball court|sports? arena)\b", "stadium", ""),
    (r"\b(ruin\w*|destroyed|bombed|shattered|abandoned|post-?apocal\w+|wrecked)\b", "ruins", ""),
    (r"\b(snow\w*|froz\w+|ic(?:e|y)|arctic|glaciers?|winter|alpine|alps|tundra|blizzards?|mountain ?tops?|summit)\b", "wind-snow", ""),
    (r"\b(deserts?|dunes?|canyons?|mars|moon|wastelands?|badlands|outback|sahara|wild west)\b", "desert", ""),
    (r"\b(harbou?rs?|ports?|docks?|marina)\b", "harbour", ""),
    (r"\b(beach\w*|coasts?|sea|ocean|islands?|shores?|lagoon|cove|reef|cliffs?|caribbean|atlantic|pacific|sailing ships?|"
     r"(?:sandy|palm|pirate|hidden|rocky|smuggler\W?s?\W?) bay)\b", "sea", ""),
    (r"\b(corn ?fields?|maize|corn maze)\b", "cornfield", ""),
    (r"\b(jungles?|rain ?forests?|tropic\w*)\b", "wind !jungle", ""),
    (r"\b(birch\w*)\b", "birch-forest", "night-forest"),
    (r"\b(markets?|squares?|plazas?|bazaar|town cent(?:er|re)|fair ?grounds?)\b", "town-square", ""),
    (r"\b(farms?|barns?|ranch|orchards?|homesteads?|villages?|hamlets?|pastures?|vineyards?)\b", "farm", "field"),
    (r"\b(forests?|woods|woodlands?|groves?|trees)\b", "forest", "night-forest"),
    (r"\b(rivers?|streams?|creeks?|water ?falls?)\b", "river", ""),
    (r"\b(lakes?|ponds?|marsh\w*|swamps?|bog)\b", "lake", ""),
    (r"\b(motor ?ways?|high ?ways?)\b", "motorway", ""),
    (r"\b(suburbs?|neighbou?rhoods?|gardens?|back ?yards?|parks?|playgrounds?|schools?)\b", "suburb", ""),
    (r"\b(cit(?:y|ies)|towns?|streets?|down ?town|urban|metropolis|districts?|sky ?line|neon)\b", "city", "night-city"),
    (r"\b(savannas?|savannahs?|africa\w*|mediterranean|cicadas?)\b", "meadow-heat", ""),
    (r"\b(fields?|meadows?|plains?|steppes?|prairies?|grass\w*|hills?|valleys?|battlefields?|trench\w*|country ?side|air ?fields?|"
     r"tracks?|circuits?|roads?|race ?tracks?|mountains?)\b", "field", ""),
)
# Beds of open air. Nobody hears them in a spaceship, and behind walls only when the map itself says so.
OPEN_AIR = frozenset("sea field farm forest birch-forest night-forest desert wind-snow meadow-heat cornfield river lake motorway city night-city suburb "
                     "town-square harbour wind building-site".split())
INDOORS = (r"\b(indoors?|inside|corridors?|rooms?|halls?|lab|labs|laborator\w+|medical|hospitals?|hangars?|cargo|warehouses?|garages?|workshops?|"
           r"basements?|cellars?|attics?|kitchens?|vaults?|bunkers?|quarters|cabins?|loading|vents?|storage|museum|library|prison|cells?)\b")
ON_A_PLANET = r"\b(planets?|surface|outside|craters?|jungles?|forests?|deserts?|valleys?|colony on|moons?(?! ?base)|mars|canyons?|landing (?:zone|site))\b"
# Where nobody is left there is no traffic and no crowd. No empty road was recorded: it is wind over open land.
IN_EMPTY = {"motorway": "field", "city": "ruins", "night-city": "ruins", "town-square": "ruins", "suburb": "field", "supermarket": "ruins",
            "train-station": "ruins", "subway-station": "ruins", "tavern": "ruins", "club": "ruins", "stadium": "ruins", "harbour": "sea",
            "building-site": "ruins", "factory": "ruins", "farm": "field"}
# In a battle nobody drives to work and no rooster crows; in an old time there are no cars and no ferries.
IN_WAR = {"city": "ruins", "night-city": "ruins", "town-square": "ruins", "suburb": "ruins", "supermarket": "ruins", "motorway": "field",
          "train-station": "ruins", "subway-station": "ruins", "farm": "field", "harbour": "sea", "tavern": "ruins", "club": "ruins",
          "stadium": "ruins", "factory": "ruins", "building-site": "ruins"}
IN_FANTASY = {"city": "town-square", "night-city": "castle", "suburb": "farm", "motorway": "field", "harbour": "sea", "factory": "castle",
              "office": "castle", "stadium": "field", "supermarket": "town-square", "train-station": "town-square",
              "subway-station": "cave", "building-site": "town-square", "club": "tavern"}
# The Wild West has neither traffic nor a covered market.
IN_WEST = {name: "desert" for name in ("city", "night-city", "town-square", "suburb", "motorway", "train-station", "harbour")}
# In a time before motors: another recipe with the same job, or none (MODERN). The Wild West had revolvers and rifles.
IN_OLD_TIMES = {"repair": "repair/old", "explosion": "explosion/old", "explosion/car": "explosion/old", "explosion-big": "explosion-big/old",
                "debris": "debris/old", "whoosh": "whoosh/plain", "armour-hit": "wood-break"}
OLD_GUNS = {name: "old-gun" for name in ("rifle", "burst", "sniper", "pistol", "pistol/revolver", "shotgun")}
MODERN = frozenset("drill saw-metal welding chainsaw mower fan machine siren alarm-plane horn horn/truck city night-city suburb motorway train-station "
                   "subway-station supermarket club factory building-site office stadium canteen playground escalator door-slide stapler "
                   "reload reload/pistol reload/shotgun battle-far bump ricochet rocket-hit missile mine buzzer whistle race-start zap sparks "
                   "ski-lift tank-engine truck-engine car-engine car-engine/old race-engine buggy-engine motorbike boat-engine".split())
NIGHT = r"\b(night|midnight|moonlit|nocturnal)\b"

# Beds with summer in them: birds, insects, animals on the pasture. Where snow lies they are the wind of winter.
SUMMER = frozenset("farm field forest birch-forest night-forest cornfield meadow-heat suburb".split())

# The ground a map really has (cast_places.GROUNDS, cast_data.GROUNDS) -> the step on it.
GROUND_STEPS = {
    "grass": "grass", "dry grass": "grass", "dark grass": "grass", "alien grass": "grass", "forest floor": "grass", "jungle": "grass",
    "mud": "dirt", "dirt": "dirt", "village dirt": "dirt", "cracked dirt": "dirt", "gravel": "gravel",
    "sand": "sand", "desert": "sand", "red sand": "sand", "moon dust": "sand", "snow": "snow", "ice": "snow",
    "stone": "hard", "concrete": "hard", "asphalt": "hard", "cobbles": "hard", "tiles": "hard", "dungeon floor": "hard",
    "cave floor": "hard", "lava rock": "hard", "metal floor": "metal", "wooden floor": "wood",
}
# What a wish says a step is on (sound_traits) -> the step.
STEP_OF = {"wood": "wood", "metal": "metal", "stone": "hard", "snow": "snow", "ice": "snow", "sand": "sand", "earth": "dirt", "leaves": "grass", "water": "water"}
RUNS = r"\b(?:run(?:s|ning)?|sprint\w*|hurry\w*|rush\w*|quick|fast)\b"
PLAYED_ON_GRASS = r"\b(football|soccer|rugby|golf|baseball|cricket)\b"
# Without a picture of the ground the words of the map decide.
GROUND_WORDS: tuple[Row, ...] = (
    (r"\b(snow\w*|froz\w+|ice|icy|winter|arctic|glacier|tundra|blizzard|alpine)\b", "snow"),
    (r"\b(deserts?|sand\w*|beach\w*|dunes?|mars|moon)\b", "sand"),
    (r"\b(space ?stations?|space ?ships?|star ?ships?|bunkers?|factor(?:y|ies)|metal|steel)\b", "metal"),
    (r"\b(decks?|wooden|cabins?|taverns?|inn|saloon|manors?|mansions?|attics?|haunted house|open sea|high seas?|ocean)\b", "wood"),
    (r"\b(cit(?:y|ies)|streets?|concrete|asphalt|air ?fields?|runways?|plazas?|towns?|castles?|dungeons?|caves?|temples?|halls?|offices?|"
     r"station|tunnels?|mall|school|hospital|kitchens?|restaurants?|super ?markets?|hotels?|museums?|gyms?)\b", "hard"),
    (r"\b(swamps?|marsh\w*|shallow water)\b", "water"), (r"\b(gravel|rail ?ways?|quarr(?:y|ies))\b", "gravel"),
    (r"\b(forests?|grass\w*|meadows?|fields?|farms?|parks?|jungles?|gardens?|valleys?|woods|hills?)\b", "grass"),
)

# ---------------------------------------------------------------------------
# Wishes: what the template asks for in words
# ---------------------------------------------------------------------------

# Words that say something only together, wherever in the wish they stand: "crackling that grows louder for the queen's magic".
TOGETHER: tuple[Row, ...] = (
    (r"\b(?:crackl\w*|hum\w*|bursts?|whirr\w*|glow\w*|buzz\w*)\b.*\b(?:magic\w*|spells?|wands?|staffs?|sorcer\w+)\b", "magic"),
    (r"\bknock\w*\b.*\b(?:doors?|gates?)\b|\b(?:doors?|gates?)\b.*\bknock\w*\b|\b(?:pound|bang|hammer)(?:s|ing)? (?:on|at|against) (?:the |a )?(?:\w+ )?(?:doors?|gates?)\b",
     "knock-door"),
    (r"\b(?:blades?|kni(?:fe|ves)|axes?|swords?)\b.*\b(?:hit\w*|in|into|str\w+|stuck|lands?)\b.*\bwood\w*\b", "chop"),
    (r"\b(?:ty(?:re|res)|tires?|wheels?)\b.*\bsnow\b", "ski ~tyre-snow"), (r"\bcrunch\w*\b.*\b(?:snow|ice)\b|\bsnow\b.*\bcrunch\w*", "step-snow"),
    (r"\bcrunch\w*\b.*\bgravel\b|\bgravel\b.*\bcrunch\w*", "step-gravel"), (r"\bnight\b.*\bcity\b|\bcity\b.*\bnight\b", "night-city"),
    (r"\bball\b.*\b(?:wheel|pockets?)\b|\broulette\b", "rattle-wood ~roulette"), (r"\b(?:mill|water) ?wheels?\b", "water"),
    (r"^(?!.*\b(?:rain\w*|snow\w*|leaves|drops?|drips?)\b).*\b(?:jump\w*|div(?:es?|ing)|leap\w*|fall\w*|lands?|landing|dropp\w*|thrown?)\b (?:in|into|on|onto) (?:\w+ ){0,2}"
     r"(?:water|ponds?|lake|river|pool|sea|well|stream)\b", "splash"),
)
# Words of a wish that name no sound: then the moment says which one is meant ("a little signal when a door opens").
SAYS_NOTHING = (r"\b(?:an?|the|some|one|its|own|of|and|or|very|short|long|small|little|tiny|big|soft|softly|quiet|loud|light|heavy|clear|nice|warm|gentle|friendly|"
                r"sounds?|noises?|effects?|cues?|sfx|audio|something|different|matching|fitting|satisfying|typical)\b")
# In an 8-bit game these are all the same short beep.
GIANTS = r"\b(?:giants?|ogres?|trolls?|golems?|dinosaurs?|colossus)\b"
BLIPS = frozenset(("click-wood", "click-metal", "tap-wood", "tap-metal", "tap-glass", "tap-stone", "knock", "knock-door", "pop", "beep", "tone", "ding", "switch"))

# Only for the list of wished sounds. The same words elsewhere mean something else ("a radio tower").
WISHES: tuple[Row, ...] = (
    (r"\b(?:waves?|surf)\b(?! of\b)(?!.*\b(?:hulls?|boats?|ships?)\b).*\b(?:break\w*|crash\w*|roll\w*|wash\w*|cliffs?|shores?|beach\w*)\b", "sea"),
    (r"\b(?:ski|chair|cable)[ -]?(?:lifts?|cars?)\b|\bgondolas?\b", "ski-lift"), (r"\b(?:shears|scissors(?!.*\b(?:laid|put|dropp\w*)\b)|hedge (?:clippers?|cutters?))\b", "shears"),
    (r"\b(?:horses?|pon(?:y|ies)|mules?|donkeys?)\b.*\b(?:walk\w*|run\w*|cross\w*)\b", "hoof"), (r"\b(?:bundles? of notes|bank ?notes?)\b", "paper"),
    (r"\b(?:pieces?|pawns?|figures?)\b.*\b(?:taken|captured)\b", "piece"),
    (r"\b(?:swords?|cutlass|sabre|saber|rapier|blades?)\b.*\b(?:drawn|draws?|drawing|pull\w*|sheath\w*|scabbard)\b|\bunsheath\w*\b", "draw-sword"),
    (r"\b(?:kni(?:fe|ves)|daggers?)\b.*\b(?:drawn|draws?|drawing|pull\w*|sheath\w*)\b", "draw-knife"),
    (r"\b(?:taps?|tapp\w+|knock\w*|raps?|rapping)\b.*\b(?:windows?|glass|panes?)\b", "tap-glass"),
    (r"^(?!.*\bdrip).*(?:\btaps?\b.*\b(?:turned|turns|running|runs|open\w*|sink|bath\w*)\b|\b(?:water|kitchen|bath(?:room)?) taps?\b)", "tap"),
    (r"\btaps?\b.*\b(?:beer|barrel|keg)\b|\b(?:beer|barrel) taps?\b", "!pouring"),
    (r"\b(?:(?:a|an|the|his|her|one|two|three|wine|beer|water|drinking) glass|glasses|goblets?|jars?|vases?|crystal|cups?|ice cubes?)\b(?!.*\b(?:break\w*|broke\w*|shatter\w*|smash\w*|crash\w*|burst\w*|crack\w*|splinter\w*|"
     r"fall\w*|scratch\w*)\b).*\b(?:set|put|placed?|laid|stood|lands?|landing|touch\w*|meet\w*|clink\w*|clank\w*|knock\w*|tapp\w*|lift\w*|taken|dropp?\w*|soft\w*|gent\w*|quiet\w*|against)\b|"
     r"\bglass\w* (?:is |being )?(?:set|put|placed|laid)\b|\bglass(?:es)? on (?:an? |the )?(?:glass|stone|wood|metal|marble|table|counter|shelf|bar|tray)\b|"
     r"\b(?:set|put|placed?|laid|touch\w*|clink\w*|clank\w*|lift\w*)\b.*\b(?:glass|glasses|goblets?|ice cubes?)\b|\b(?:spoons?|forks?|kni(?:fe|ves)|sticks?|rings?)\b.*\b(?:on|against)\b.*\bglass\w*\b", "tap-glass"),
    (r"\bwindows?\b(?!.*\b(?:break\w*|broke\w*|shatter\w*|smash\w*)\b).*\b(?:open\w*|clos\w*|shut\w*|slid\w*)\b", "slide-wood ~window"),
    (r"\b(?:wind|winds|winding|wound)[ -]?up\b|\bbeing wound\b", "gears"), (r"\bbuilding (?:blocks?|bricks)\b", "rattle-wood"),
    (r"\b(?:pins|skittles|dominoes)\b", "!pins"), (r"\bball\b.*\brolls?\b|\bball\b.*\brolling\b(?!.*\b(?:wheel|pockets?|place)\b)|\bmarbles?\b.*\broll\w*", "!rolling"),
    (r"\b(?:revolvers?|pistols?|guns?|rifles?|hammer)\b.*\b(?:cock(?:s|ed|ing)?)\b", "@reload"),
    (r"\barrows?\b.*\b(?:hit\w*|str(?:ik\w*|uck)|target|stick\w*|stuck)\b", "!arrow-hit"), (r"\b(?:crowds?|people|audience|fans)\b.*\bgasp\w*", "!gasp"),
    (r"\b(?:dough|meat|steak)\b.*\b(?:slap\w*|thrown?|drop\w*|hit\w*)\b", "punch"),
    (r"\b(?:steam (?:engine|train)|locomotive)\b(?!.*\bwhistl)", "steam-engine"),
    (r"\b(?:water|waves?)\b.*\blapp?(?:s|ing)\b|\blapping\b", "hull"),
    (r"\bdrawers?\b", "slide-wood"), (r"\b(?:trolleys?|carts?|wheel ?barrows?|prams?)\b.*\b(?:rattl\w*|roll\w*|squeak\w*)\b", "!trolley"),
    (r"\b(?:screws?|nuts?|bolts?|pins?|needles?|washers?|nails?)\b.*\b(?:drop\w*|fall\w*|tray)\b", "tap-metal"),
    (r"\b(?:an?|one|single)(?: [a-z]+)? (?:stone|rock|pebble|brick)\b.*\b(?:fall\w*|drop\w*)\b", "tap-stone"),
    (r"\bball\b.*\b(?:posts?|cross ?bar|goal ?posts?|poles?)\b", "clang"),
    (r"\b(?:boots|shoes|heels|studs|feet|sandals|slippers)\b.*\b(?:on|in|through|across|over)\b.*"
     r"\b(?:grass|gravel|snow|sand|mud|tiles?|wood\w*|floor\w*|stones?|metal|leaves|water|puddles?)\b", "@steps"),
    (r"\b(?:small|little|animals?|kitten|paws?|claws?)\b.*\b(?:foot ?steps|steps|paws?)\b|\bpaws?\b", "!paws"),
    (r"\b(?:giants?|ogres?|trolls?|golems?|dinosaurs?|colossus)\b.*\b(?:foot ?steps?|steps|stomp\w*)\b", "step-big"),
    (r"\bsqueak\w*\b.*\b(?:animals?|mouse|mice|rats?|raccoons?)\b|\banimals?\b.*\bsqueak\w*\b", "!squeak"),
    (r"\b(?:dragon|giant|big|large|huge|beating)\b.*\bwings\b|\bwings\b.*\bdragons?\b", "wings"),
    (r"\b(?:wings?|flutter(?:s|ing)?)\b(?!.*\b(?:flags?|parachutes?|cloth|sails?|banners?)\b)(?<!parachute flutter)", "!flutter"),
    (r"\block(?:ed|s|ing)?[ -]?on\b|\bmissile lock\b|\block\w*\b.*\btone|\b(radar|incoming warning|warning tone)\b", "!lock-on"),
    (r"\b(?:aliens?|xenomorphs?|monsters?|creatures?|beasts?|zombies?|infected|undead|harp(?:y|ies))\b.*\b(?:screech\w*|scream\w*|shriek\w*)\b|"
     r"\b(?:screech\w*|scream\w*|shriek\w*) (?:of|from) (?:an? |the )?(?:\w+ )?(?:aliens?|monsters?|creatures?|beasts?|zombies?|infected)\b", "screech"),
    (r"\b(?:monsters?|creatures?|beasts?|aliens?)\b.*\bbreath\w*\b", "beast-breath"), (r"\b(?:breath\w*|panting)\b", "@breath"),
    (r"\bheart ?beats?\b", "!heartbeat"),
    (r"\b(?:ship|computer|mother ?ship|station)\b.*\bvoices?\b|\bvoices?\b.*\b(?:computer|station)\b",
     "voice-ship-alert voice-ship-access-denied voice-ship-awaiting-response !ship-lines"),
    (r"\b(?:robot|android|droid)\w*\b.*\bvoices?\b", "voice-yes voice-contact !robot-lines"),
    (r"\b(radio\w*|walkie|comms?|headset|transmissions?|static|white noise)\b", "!radio"),
    (r"\b(?:man|men|woman|cook|chef|neighbou?r|people|crowds?)(?:'s)?\b.*\b(?:roar\w*|bellow\w*)\b(?<!crowd roar)", "!battle-cry"),
    (r"\b(battle ?cr(?:y|ies)|war ?cr(?:y|ies)|shouted orders?|yell\w*)\b|^(?!.*\b(?:crowds?|fans|audience|protest\w*)\b).*\bshout\w*", "!battle-cry"),
    (r"\b(screams?|screaming|shrieks?)\b", "!scream"), (r"\b(grunts?|grunting|effort)\b", "!effort"),
    (r"\b(?:murmur\w*|chatter\w*|whisper\w*|babble)\b.*\b(?:people|guests|crowds?|visitors|hall|audience)\b|\b(?:people|guests|crowds?|visitors)\b.*\b(?:murmur\w*|chatter\w*)\b",
     "crowd"),
    (r"\b(market chatter|market murmur|town ?square|busy market|market day|market crowd)\b", "town-square !old-market"),
    (r"\b(?:motion|life|bio|heat)[ -]?(?:scanners?|trackers?|detectors?|sensors?)\b|\bscann?(?:s|ers?|ning)?\b", "!scan"),
    (r"\b(announcer|commentator|narrat\w+|voice ?overs?|dialogue|speech|spoken|talking|voices?|voice lines?|greetings?|laugh\w*|chatter)\b",
     "!speech"),
    (r"\b(air[ -]?raid)\b", "!air-raid-siren"), (r"\b(?:stall warnings?|cockpit alarms?)\b", "alarm-plane"),
    (r"\balarm clocks?\b|\b(?:fire|smoke|car|burglar) alarms?\b|\balarms?\b|\bklaxons?\b", "@siren"), (r"\b(sonar|torpedo\w*|submarines?)\b", "!submarine"),
    (r"\b(ricochet\w*)\b", "ricochet"),
    (r"\bwhistl\w*\b.*\b(?:bombs?|shells?)\b", "!shell-flight"),
    (r"\b(?:planes?|aeroplanes?|airplanes?|aircraft|bombers?)\b.*\b(?:engines?|roar\w*|drone|dron\w*|hum\w*|fly\w*|pass\w*)\b|\b(?:roar\w*|drone|hum\w*|engines?) of (?:an? |the )?"
     r"(?:\w+ )?(?:planes?|aeroplanes?|airplanes?|aircraft|bombers?)\b", "propeller propeller-pass"),
    (r"\b(?:bullets?|shots?|shells?)\b.*\b(?:whizz\w*|whistl\w*|fly|flying|past|overhead)\b", "!shell-flight"),
    (r"\b(?:missiles?|rockets?)\b.*\b(?:whoosh\w*|fly\w*|flight|trail|rush\w*|passing)\b", "missile !missile-flight"),
    (r"\b(?:turret|gun)\b.*\b(?:turn\w*|rotat\w*|servo|motor|whirr\w*)\b", "!turret-turn"),
    (r"\b(shell casings?|brass(?! (?:bells?|doors?|keys?|lamps?|handles?|knobs?|bands?|plates?|locks?|buttons?|pipes?|horns?|music))|cartridges?)\b", "shell-casing"),
    (r"\b(?:cannon|tank|(?<!shot )(?<!hand )(?<!machine )gun|breech)\b.*\b(?:reload\w*|loading|loader)\b", "cannon-reload"),
    (r"\b(reload\w*|magazine clicks?|pump(?:ed|ing)? (?:the )?shot ?gun|shot ?gun pump\w*)\b", "@reload"),
    (r"\b(muskets?|flintlocks?|blunderbuss\w*|arquebus\w*|black ?powder)\b", "old-gun !old-gun"),
    (r"\b(?:far|distant|faraway|horizon|away)\b.*\b(?:artillery|battles?|guns?|gun ?fire|explosions?|war|cannons?|shelling|bombs?|front)\b",
     "battle-far"),
    (r"\b(?:artillery|battles?|guns?|gun ?fire|explosions?|cannons?)\b.*\b(?:far|distance|distant|horizon)\b", "battle-far"),
    (r"\b(parachutes?)\b", "parachute"), (r"\b(flares?|smoke grenades?|smoke canisters?)\b", "!flare"),
    (r"\b(propell?ers?)\b", "propeller"), (r"\b(rotors?|drone (?:hum|buzz|whine))\b", "@rotor"),
    (r"\b(?:tank|panzer)\b.*\b(?:cannons?|shots?|guns?|fir(?:e|es|ing)|main)\b|\bcannons?\b|\bmain guns?\b", "@cannon"),
    (r"\b(artillery|howitzers?|mortars?)\b", "artillery"),
    (r"\b(?:tank|caterpillar|tracks?)\b.*\b(?:tracks?|engines?|rumbl\w*|clank\w*|squeak\w*|roll\w*|treads?)\b", "tank-engine"),
    (r"\b(machine ?guns?|burst fire|automatic fire|gun ?fire|automatic weapons?)\b", "burst"), (r"\b(snipers?)\b", "sniper"),
    (r"\b(shot ?guns?)\b", "shotgun"), (r"\b(pistols?|revolvers?|hand ?guns?)\b", "pistol"),
    (r"\b(lasers?|blasters?)\b", "laser"), (r"\b(plasma)\b", "plasma"), (r"\b(energy beams?|death rays?)\b", "beam"),
    (r"\b(rifles?|gun ?shots?|muskets?|small arms|guns?)\b", "rifle"), (r"\b(missiles?|rockets?)\b", "missile"),
    (r"\b(grenades?)\b", "grenade"), (r"\b(land ?mines?|anti-?tank mines?)\b", "mine"),
    (r"\b(?:rumbl\w*|trembl\w*|quak\w*)\b.*\b(?:snow|earth|ground|slides?|avalanches?|mountains?|deep)\b|\b(?:deep|low|earth|ground|mountains?)\b.*\brumbl\w*|\bearth ?quakes?\b", "rumble"),
    (r"\b(?:earth|dirt|stones?|rocks?|pebbles|debris|gravel|splinters)\b.*\b(?:rain\w*|fall\w*|patter\w*|hail\w*|trickl\w*|clatter\w*)\b(?<!rockfall)|"
     r"\bfalling (?:earth|dirt|stones|rocks|pebbles|debris|gravel|splinters)\b", "debris"),
    (r"\bcrash\w* of (?:stones?|rocks?)\b", "stone-hit"),
    (r"\b(?:stones?|rocks?|boulders?|walls?|bricks?|marble)\b.*\b(?:break\w*|crack\w*|shatter\w*|split\w*|hit\w*|str(?:ik\w*|uck))\b|\b(?:crack\w*|break\w*|split\w*) (?:stones?|rocks?)\b",
     "stone-hit"),
    (r"\b(collaps\w*|crumbl\w*|rubble|rock ?fall|avalanches?|landslides?|fall\w* apart|cav(?:es?|ing) in)\b", "collapse"),
    (r"\b(?:huge|big|massive|building|ammo depot|fuel tank)\b.*\b(?:explo\w+|blasts?|booms?)\b", "explosion-big"),
    (r"\b(explo(?:sions?|d\w*)|blasts?|booms?|detonat\w+|bombs?)\b", "explosion"),
    (r"\b(electric\w*(?! (?:\w+ )?(?:drills?|saws?|cars?|motors?|engines?|fans?|trains?|bells?|doors?|guitars?|organs?))|zaps?|shocks?|sparks?|short circuit)\b",
     "zap sparks"),
    (r"\b(?:ty(?:re|res)|tires?)\b.*\b(?:squeal\w*|screech\w*|skid\w*)\b|\b(?:skid\w*|drift(?:s|ing)?|burn ?outs?)\b", "!tyre-squeal"),
    (r"\b(starting gun|start(?:ing)? signals?|count ?down)\b", "race-start !countdown"),
    (r"\b(crash\w*|collisions?|bump\w*|smash into)\b", "bump"),
    (r"\b(horns?|honk\w*|fog ?horns?)\b", "@horn"), (r"\b(sirens?)\b", "@siren"),
    (r"\b(?:neon|lights?|lamps?|bulbs?|electric\w*)\b.*\b(?:buzz\w*|hum\w*|flicker\w*)\b", "!light-buzz"),
    (r"\b(reactors?|power cores?|power plants?)\b", "!reactor"),
    (r"\b(church bells?|bell towers?|tolling)\b", "!church-bell"), (r"\b(gongs?)\b", "gong"),
    (r"\b(?:clocks?)\b.*\b(?:strik\w*|struck|chim\w*)\b", "clock-strike"), (r"\b(?:wind ?chimes?|tinkl\w*|dings?|clinks?)\b(?!.*\b(?:coins?|chips?|glass\w*|bottles?)\b)", "ding"),
    (r"\b(bells?|chimes?)\b", "bell"),
    (r"\b(?:swords?|blades?|steel)\b.*\b(?:clash\w*|clang\w*|on (?:swords?|steel|shields?)|meet\w*|parr\w+)\b", "sword shield !sword-clash"),
    (r"\b(?:hits?|hitting|str(?:ik\w*|uck)|smash\w*|beat\w*|cut\w*|stab\w*)\b(?: \w+){0,3} (?:zombies?|bod(?:y|ies)|flesh|enem(?:y|ies)|monsters?|soldiers?|"
     r"men|man|people|players?|orcs?|goblins?|bandits?)\b", "@body"),
    (r"\b(sword|blade|dagger|knife|cutlass|sabre|saber|rapier|machete)(?:e?s)?\b|\bknives\b", "sword"), (r"\baxes?\b", "@axe"),
    (r"\b(shields?|parry|parries|parried|parrying)\b", "shield"),
    (r"\b(?:bats?|clubs?|crow ?bars?|sticks?|pipes?|staffs?|arms?|air)\b.*\bswing\w*\b|\bswing\w*\b.*\b(?:bats?|clubs?|crow ?bars?|sticks?|pipes?|staffs?|air)\b",
     "swing"),
    (r"\bcannon ?balls?\b.*\b(?:water|sea|splash\w*)\b", "splash"),
    (r"\b(?:hits?|hitting|strik\w*|impacts?|in|into)\b.*\b(?:wood\w*|planks?|masts?)\b|\bcannon ?balls?\b.*\b(?:hits?|hitting|strik\w*|impacts?)\b",
     "@hull"),
    (r"\b(?:waves?|water|lapping)\b.*\b(?:hull|boat|ship)\b|\bhull\b.*\b(?:waves?|water)\b", "hull"),
    (r"\bmolotov\w*\b|\b(?:petrol|fire) ?bombs?\b", "glass fire !molotov"),
    (r"\b(bows?|arrows?|bow ?strings?)\b", "bow arrow-by ?bow-real"),
    (r"\bhull\b.*\b(?:hits?|impacts?)\b", "@hull"),
    (r"\b(?:armou?r|plate|metal)\b.*\b(?:hits?|clang\w*|impacts?|clank\w*|ping\w*)\b", "@armour"),
    (r"\bropes?\b(?!.*\bbow\b)", "rope"), (r"\b(?:chains?|shackles?)\b", "chain"),
    (r"\b(?:metal|steel|iron)\b.*\b(?:creak\w*|groan\w*|bend\w*|stress)\b|\b(?:creak\w*|groan\w*)\b.*\b(?:metal|steel|iron)\b", "metal-creak"),
    (r"\b(punch\w*|fists?|slaps?)\b", "punch"), (r"\bbones?\b.*\b(?:crack\w*|break\w*|snap\w*|fall\w*|rattl\w*|clatter\w*|shatter\w*)\b", "bone-break"),
    (r"\b(fire ?balls?|fire spells?)\b", "fire-magic fire-hit"), (r"\b(ice spells?|frost)\b", "ice-magic ice-hit"),
    (r"\b(lightning (?:bolts?|spells?))\b", "lightning-magic lightning-hit"), (r"\b(portals?|teleport\w*|warp)\b", "portal"),
    (r"\b(magic\w*|spells?|enchant\w*|sparkles?|shimmer\w*)\b", "magic"), (r"\b(heal\w*|bless\w*)\b", "heal"),
    (r"\b(dragons?)\b", "dragon"), (r"\b(zombies?|undead)\b", "zombie"), (r"\b(ghosts?|spirits?|wraiths?)\b", "ghost"),
    (r"\b(goblins?|orcs?)\b", "goblin"),
    (r"\b(?:kraken|giants?|trolls?|ogres?|golems?|titans?|cyclops|dinosaurs?|t-?rex)\b", "giant-attack giant-growl"),
    (r"^(?!.*\b(?:engines?|motors?|cars?|crowds?|fans|fires?|flames?|winds?|water\w*|lions?|tigers?|bears?|furnace)\b).*\broar\w*", "@roar"),
    (r"\b(?:monsters?|beasts?|creatures?)\b.*\b(?:roar\w*|attack\w*)\b", "roar"),
    (r"\b(monsters?|beasts?|creatures?|growl\w*)\b", "growl"),
    (r"\bbod(?:y|ies)\b.*\bfall\w*|\bfall\w* bod(?:y|ies)\b", "body-fall"),
    (r"\b(neigh(?!bo)\w*|whinn\w+)\b", "horse !horse-neigh"), (r"\b(gallop\w*)\b", "hoof !horse-gallop"), (r"\b(hoof\w*|hooves|trot\w*)\b", "hoof"),
    (r"\b(moo\w*)\b", "!cow"), (r"\b(bark\w*|woof)\b", "!dog"), (r"\b(?:howl\w*)\b.*\bwol(?:f|ves)\b|\bwol(?:f|ves)\b", "!wolf"),
    (r"\b(baa\w*|bleat\w*)\b", "!sheep"), (r"\b(cluck\w*)\b", "!chicken"), (r"\b(quack\w*)\b", "!duck"), (r"\b(caw\w*)\b", "!crow"),
    (r"\b(meow\w*|miaow\w*|purr\w*)\b", "cat"), (r"\b(oink\w*)\b", "pig"),
    (r"\bbuzz\w*\b.*\b(?:bees?|fl(?:y|ies)|insects?)\b|\b(?:bees?|fl(?:y|ies)|insects?|wasps?|mosquito\w*)\b.*\bbuzz\w*|\b(?:crickets?|bees)\b", "!insects"),
    (r"\b(bird ?songs?|birds?|chirp\w*|tweet\w*)\b", "bird"), (r"\b(barn animals?|farm animals?|animals?)\b", "@animals"),
    (r"\b(?:children|kids?)\b.*\bplay(?:ing|ground)?\b|\b(?:play ?ground|school ?yard)\b", "playground"), (r"\b(children|kids?)\b", "!children"), (r"\b(crowds?|applause|cheer(?!ful|y\b|ily)\w*|audience|fans|clapping|spectators?)\b", "cheer"),
    (r"\bwhistles?\b.*\b(?:trains?|steam|locomotive)\b|\b(?:trains?|steam)\b.*\bwhistles?\b", "train-whistle"),
    (r"\b(referee|whistl\w*)\b", "whistle"), (r"\b(buzzers?)\b", "buzzer"),
    (r"\b(?:papers?|letters?|notes?|maps?)\b.*\b(?:rustl\w*|crumpl\w*|crinkl\w*|fold\w*)\b|"
     r"\b(?:rustl\w*|crumpl\w*|crinkl\w*|fold\w*) (?:[a-z]+ ){0,4}(?:papers?|letters?|notes?|maps?)\b", "paper"),
    (r"\bkick\w*\b.*\bball\b|\bball\b.*\bkick\w*", "!ball-kick"),
    (r"\b(?:rackets?|tennis|golf|baseball|bat)\b.*\b(?:ball|hit\w*|str\w+)\b|\bball\b.*\b(?:racket|club|bat)\b", "!racket"), (r"\b(ball|dribbl\w*)\b", "ball-bounce"),
    (r"\b(thunder\w*|lightning)\b", "thunder"), (r"\b(rain\w*|drizzle|downpour)\b", "rain"),
    (r"\b(blizzard|sand ?storm|snow ?storm)\b", "wind-howl !storm-real"), (r"\b(howling wind)\b", "wind-howl"),
    (r"\b(wind|winds|windy|breeze|gusts?)\b", "wind"), (r"\b(water ?falls?)\b", "water !waterfall"), (r"\b(surf|ocean|sea|sea waves?)\b", "sea"),
    (r"\bwater\w*\b.*\b(?:plants?|crops?|can|flowers?|garden)\b|\bwatering\b", "!watering"),
    (r"\b(?:water|streams?|rivers?|fountains?|brook)\b.*\b(?:flow\w*|run\w*|trickl\w*|babbl\w*|murmur\w*|gurgl\w*)\b|\bfountains?\b", "water"),
    (r"\b(splash\w*)\b", "splash"), (r"\bbubbl\w*\b", "bubble"), (r"\bpour\w*\b", "splash !pouring"),
    (r"\b(?:drips?|dripping|(?:water )?drops? of water|water drops?)\b", "drip"),
    (r"\b(camp ?fire|bonfire|fire ?place|torch\w*|crackl\w*|flames?|burning|fires?)\b", "fire"),
    (r"\b(fry\w*|sizzl\w*|boil\w*|simmer\w*)\b", "!frying"), (r"\b(pots?|pans?|dishes|plates?|cooking|kitchen|chopping vegetables)\b", "pots"),
    (r"\bsnow\b.*\b(?:burst\w*|spray\w*|flies|flying|puffs?|slid\w*)\b", "ski-pass"),
    (r"\b(?:heavy|metal\w*|car|armou?r|steel)\b.*\bcrunch\w*\b", "wreck"),
    (r"\b(eat\w*(?! (?:through|into|away)\b)|chew\w*|munch\w*|crunch\w*|gulp\w*)\b", "!eat"), (r"\b(drink\w*|bottles?|cork)\b", "bottle drink"),
    (r"\b(dig\w*|shovel\w*|spade)\b", "!digging"), (r"\b(plou?gh\w*|plow\w*|hoe\w*|scythe\w*|milking|tilling)\b", "!farm-tools"),
    (r"\bflash ?lights?\b|\blight switch\w*\b|\btorch clicks?\b", "click-metal"),
    (r"\b(harvest\w*|crops?|wheat|pluck\w*)\b|\b(?:pick\w*|pull\w*|cut\w*)\b.*\b(?:corn|vegetables?|pumpkins?|carrots?|turnips?|potato(?:es)?)\b|\b(?:corn|vegetables?|pumpkins?|carrots?)\b.*\b(?:pick\w*|pull\w*|cut\w*)\b", "harvest"),
    (r"\b(chain ?saws?)\b", "chainsaw"), (r"\b(saws?|sawing)\b", "!hand-saw"),
    (r"\b(?:trees?|timber)\b.*\b(?:fall\w*|crash\w*)\b", "tree-fall"), (r"\b(?:mast|masts)\b.*\b(?:fall\w*|crash\w*|break\w*|crack\w*)\b", "wood-break"),
    (r"\b(chop\w*|wood ?cutting)\b", "chop"), (r"\b(anvil|forge|black ?smith\w*)\b", "anvil !anvil-ring"), (r"\b(hammer\w*|mallets?|nail\w*)\b", "hammer"),
    (r"\b(pick ?axes?|mining|ore)\b", "mine-stone"), (r"\b(build\w*|construct\w*|crafting)\b", "build"),
    (r"\bchips?\b(?!.*\b(?:wood|potato|computer)\b)", "chips ~chips-real"),
    (r"\b(coins?|cash|gold|money|kaching|purchase|selling)\b", "coin"), (r"\b(?:glass|windows?(?! (?:xp|vista|\d+)))\b(?!.*\b(?:open\w*|clos\w*|shut|slid\w*|clean\w*|wip\w*|polish\w*|fill\w*|goes)\b)", "glass"),
    (r"\b(?:crates?|barrels?|wood\w*|fences?|planks?|twigs?|branch(?:es)?)\b.*\b(?:break\w*|broken|smash\w*|crack\w*|splinter\w*|snap\w*)\b", "wood-break"),
    (r"\b(chests?|treasure)\b", "chest"), (r"\b(gates?|portcullis)\b", "gate"), (r"\bair ?locks?\b", "door-slide !airlock"),
    (r"\bdoors?\b.*\b(?:slid\w*|automatic)\b|\b(?:sliding|automatic|lift|elevator) doors?\b", "door-slide"),
    (r"\b(?:metal|iron|steel|cell|vault) doors?\b|\blockers?\b|\bhatch(?:es)?\b|\b(?:bin|metal|iron|steel|tin)\b.*\blids?\b", "door-metal"),
    (r"\bdoors?\b.*\b(?:clos\w*|shut\w*)\b", "door-close"), (r"\bdoors?\b.*\bslam\w*\b", "door-slam"), (r"\b(doors?|hinges?)\b", "door"),
    (r"\b(?:ships?|masts?|decks?|rigging|sails?|hull)\b.*\bcreak\w*\b|\bcreak\w*\b.*\b(?:ships?|masts?|decks?|rigging|hull)\b", "@creak"),
    (r"\b(?:creak\w*|groan\w*|squeak\w*)\b", "creak-wood"),
    (r"\b(skis?|skiing|snow ?board\w*)\b", "ski"), (r"\b(traffic|(?:passing|distant|far) cars|cars (?:far|in the distance)|city (?:ambience|noise|sounds))\b", "city"),
    (r"\b(keys?|locks?|padlock)\b", "lock"), (r"\b(levers?|switch\w*)\b", "switch"),
    (r"\b(pages?|books?|scrolls?)\b", "book"), (r"\b(cards?|shuffl\w*)\b", "card"),
    (r"\b(?:reels?|cog ?wheels?|cogs?|gears|clock ?work|wind(?:s|ing)? up)\b", "gears"), (r"\b(dice)\b", "dice"),
    (r"\b(?:pieces?|tiles?|pawns?|chess)\b.*\b(?:plac\w*|mov\w*|click\w*|slid\w*|set)\b", "piece"),
    (r"\b(clocks?|ticking)\b", "clock"), (r"\b(drills?|drilling)\b", "drill"), (r"\b(repair\w*|wrench|ratchet)\b", "repair"),
    (r"\b(engines?|motors?)\b", "@engine"), (r"(?<!slot )\b(machines?|generators?|machinery)\b", "machine"),
    (r"\b(helicopters?)\b", "helicopter"), (r"\b(trains?)\b", "train"), (r"\b(steam\w*)\b", "steam"),
    (r"\b(foot ?steps?|steps|walking|running|stomp\w*|stamp\w* (?:of )?(?:the |a |his |her )?(?:foot|feet))\b", "@steps"), (r"\b(jump\w*|hop\w*|leap\w*)\b", "jump"), (r"\b(landing)\b", "land"),
    (r"\b(?:thuds?|thump\w*|bangs?|banging|plonk\w*|slump\w*|tumbl\w*|falls? over|topples?|drops? down)\b", "thud"), (r"\bclang\w*|\bclank\w*", "clang"),
    (r"\b(boost\w*|nitro|turbo)\b", "@boost"), (r"\b(dash\w*|dodg\w*|whoosh\w*|swoosh\w*|swish\w*)\b", "whoosh"),
    (r"\b(?:sails?|rigging)\b", "!sails"), (r"\b(cloth\w*|flags?|banner|curtains?|canvas)\b", "cloth"), (r"\b(armou?r|chain ?mail)\b", "armour-move"),
    (r"\b(hurt|pain|ouch|gasp\w*)\b", "hurt !pain"), (r"\b(pick\w* up|pick-?ups?|collect\w*|items?|loot\w*)\b", "pickup"),
    (r"\b(leaves|rustl\w*|bush\w*)\b", "leaves"), (r"\b(swing\w*)\b", "swing"),
    (r"\b(?:drums?|drumm\w+|drum ?rolls?)\b", "!drum"),
    (r"\b(?:hero\w*|players?|enem(?:y|ies)|man|woman|guards?|soldiers?|fighters?|boxer|somebody|someone)\b.*\bknock\w* (?:down|out|over)\b", "body-fall"),
    (r"\b(?:pieces?|pawns?|kings?|figures?|tokens?)\b.*\bknock\w* (?:down|off|over)\b", "piece"), (r"\bknock\w* (?:down|off|out|over|back)\b", "thud"),
    (r"\b(?:knock\w*|raps?(?! (?:songs?|music|beats?|battles?))|rapping)\b", "knock"), (r"\b(?:pops?(?! (?:songs?|music|stars?|art))|popping|plops?)\b", "pop"),
    (r"\b(?:beep\w*|bleep\w*|blips?)\b", "beep"), (r"\b(?:hooks?|latch\w*|clasps?|buckles?|carabiners?|(?:door ?)?handles?)\b", "click-metal"),
    (r"\b(?:taps?(?!(?:ping)?[ -]?danc)|tapped|tapping(?! (?:danc\w*|(?:on )?the brakes?))|pats?|patting|touch\w*)\b", "tap-wood"), (r"\b(?:rattl\w*|clatter\w*|clack\w*)\b", "rattle-wood"),
    (r"\b(?:grind\w*|scrap(?:e|es|ing)|slid(?:e|es|ing)|drag\w*|push\w*|shov(?:e|es|ing))\b", "drag"), (r"\brumbl\w*", "rumble"),
    (r"\b(?:grab\w*|snatch\w*|take|taken)\b", "pickup"),
    (r"\bsad\b", "tone-low"), (r"\b(?:tones?|notes?|jingles?|signals?|pings?)\b", "tone"),
    (r"\b(?:set|put|laid|dropp?(?:ed|ing|s)?|fall(?:s|en|ing)?|lands?)\b.*\b(?:down|on|onto)\b", "thud"),
    (r"\b(buttons?|clicks?|clicking|crisp snap|snap\w* (?:into place|together|shut)|menus?|ui|interface|select\w*)\b", "click"),
    (r"\b(errors?|denied|wrong|invalid|not enough)\b", "error"),
    (r"\b(waves?|rounds?|boss)\b.*\b(?:starts?|begins?|horn|warning|coming)\b", "@wave"),
    (r"\b(success\w*|happy|joyful|cheerful|achievements?|complet\w+|level ?up|unlock\w*|objectives?|captur\w*|check ?points?|laps?)\b", "success"),
    (r"\b(wins?|winning|victor\w*|fanfare|triumph\w*)\b", "win"), (r"\b(los(?:e|es|ing)|defeat\w*|game over|fail\w*)\b", "lose"),
)

# What is done in the game (loop, controls, features): only words that leave no doubt.
DEEDS: tuple[Row, ...] = (
    (r"\b(?:chop|cut|fell)(?:s|ping|ting|ing)?\b(?: \w+){0,2} (?:trees?|wood|logs?)\b", "chop tree-fall"),
    (r"\bmin(?:e|es|ing)\b(?: \w+){0,2} (?:ore|stones?|rocks?|coal|gold|crystals?|iron|gems?)\b", "mine-stone"),
    (r"\b(?:harvest|reap)\w*\b|\bpick(?:s|ing)?\b(?: \w+){0,2} (?:crops?|corn|vegetables|pumpkins|apples|fruits?|carrots|berries)\b", "harvest"),
    (r"\bwater(?:s|ing)?\b(?: \w+){0,2} (?:plants?|crops?|fields?|flowers?|gardens?|seeds?)\b", "!watering"),
    (r"\b(?:dig|digs|digging|shovel\w*)\b", "!digging"), (r"\b(?:plou?gh|plow|hoe|scythe|milk(?:s|ing)?)\b", "!farm-tools"),
    (r"\b(?:sell|sells|selling|buy|buys|buying|coins?|market stall|trader)\b", "coin"),
    (r"\b(?:build|builds|construct\w*)\b(?: \w+){0,3} (?:house|tower|wall|building|barn|fence|base|bridge|coop|stable|shed)s?\b", "build"),
    (r"\b(?:forge|forges|forging|blacksmith|anvil)\b", "anvil !anvil-ring"), (r"\b(?:repair\w*)\b(?! kit)", "repair"),
    (r"\b(?:cook|cooks|cooking|bake|bakes|baking)\b", "pots !frying"), (r"\bfishing\b|\bcatch(?:es)? fish\b", "splash"),
    (r"\bchests?\b", "chest"), (r"\b(?:opens?|closes?|opening) (?:the |a )?doors?\b|\blocked doors?\b", "door door-close"),
    (r"\bopens? (?:the |a )?(?:\w+ )?gates?\b", "gate"), (r"\blevers?\b", "switch"),
    (r"\b(?:potions?|flasks?)\b", "bottle"), (r"\b(?:quest (?:log|book)|reads? (?:a |the )?(?:book|scroll|letter)s?|spell ?book)\b", "book"),
    (r"\b(?:playing cards?|deck of cards|deals? cards?|draw cards?)\b", "card"), (r"\bdice\b", "dice"),
    (r"\b(?:chess|checkers|board game)\b", "piece"),
    (r"\b(?:jump|jumps|jumping|double-?jump)\b", "jump land"), (r"\b(?:swim|swims|swimming|snorkel\w*)\b|\bdives? (?:into|under|in) ", "splash swim"),
    (r"\b(?:reload|reloads|reloading)\b", "@reload"), (r"\bgrenades?\b", "grenade"),
    (r"\bmolotov\w*\b|\b(?:petrol|fire) ?bombs?\b", "glass fire !molotov"), (r"\bsirens?\b|\balarms?\b", "@siren"),
    (r"\b(?:swings?|swinging|hits?|hitting|str(?:ikes?|iking)|beats?|smash\w*)\b(?: \w+){0,4} (?:bats?|clubs?|crow ?bars?|batons?|sticks?|pipes?|staffs?|maces?|"
     r"wrench|sledge ?hammers?)\b", "swing"),
    (r"\b(?:swings?|fights?|slash\w*|cuts?|attacks?) with\b(?: \w+){0,3} (?:swords?|cutlass(?:es)?|sab(?:re|er)s?|kni(?:fe|ves)|machetes?|blades?)\b", "sword"),
    (r"\bheart ?beats?\b", "!heartbeat"), (r"\bland ?mines?\b", "mine"),
    (r"\b(?:air ?strikes?|bombing run|carpet bomb\w*)\b", "explosion-big !shell-flight"),
    (r"\b(?:parachut\w+|air ?drops?|supply drops?)\b", "parachute"),
    (r"\b(?:missiles?|rockets?|rpgs?)\b(?=.*\b(?:track|launch|fire|hit|fly|flies|home|shoot|evade|dodge)\w*\b)", "missile rocket-hit !missile-flight"),
    (r"\bflares?\b", "!flare"), (r"\b(?:honks?|honking|sound the horn)\b", "@horn"),
    (r"\b(?:dodge|dodges|dodging|dodge ?roll|dash|dashes)\b", "whoosh"), (r"\b(?:nitro|turbo|boosts?|boosters?)\b", "@boost"),
    (r"\bscan(?:s|ning)?\b", "!scan"), (r"\b(?:drift|drifts|drifting|skid\w*)\b", "!tyre-squeal"), (r"\b(?:crash|crashes|ram|rams|bump|bumps|bumping)\b", "bump"),
    (r"\b(?:shield|shields|parry|parries)\b", "shield"), (r"\bdraws? (?:his |her |your |the )?sword\b", "draw-sword"),
    (r"\b(?:portals?|teleport\w*)\b", "portal"), (r"\b(?:heal|heals|healing)\b", "heal"),
    (r"\bfire ?balls?\b", "fire-magic fire-hit"), (r"\b(?:camp ?fires?|torch(?:es)?|bonfires?|hearth|fire ?places?)\b", "fire"),
    (r"\b(?:race starts?|starting grid|start line|count ?down|start of the race)\b", "race-start"),
    (r"\b(?:crowds?|spectators?|fans cheer)\b", "cheer"),
    (r"\b(?:objectives?|captur\w+|secures?|secured|quests?|level ?up|check ?points?|laps?)\b", "success"),
    (r"\b(?:enemy waves?|waves? of (?!water|the sea)|(?:next|new|every|each) wave|boss)\b", "@wave"), (r"\bkick\w*\b(?: \w+){0,2} ball\b", "!ball-kick"),
    (r"\b(?:dribbl\w*|bounc\w+ ball)\b", "ball-bounce"), (r"\b(?:goals?|kick-?off)\b(?=.*\b(?:ball|team|referee)\b)", "whistle"),
    (r"\b(?:ski|skis|skiing|snowboard\w*)\b", "ski ski-pass"), (r"\bcollaps\w+\b", "collapse"),
    (r"\b(?:inventory|backpack|loadout|shop menu|map screen|opens? the map)\b", "open close"),
    (r"\bturrets? turn\w*|\bturns? the turret\b", "!turret-turn"),
)
# These recipes belong to one kind of game only, unless the template asks for them by name.
ONLY_IN = {"cheer": "sport", "race-start": "race", "whistle": "sport", "ball-bounce": "sport", "shield": "fantasy", "heal": "fantasy",
           "bump": "race", "coin": "not war", "build": "not war", "repair": "not war"}

# ---------------------------------------------------------------------------
# Music
# ---------------------------------------------------------------------------

# (words, while playing, in the menu). Read on the wish for music first, then on the kind of game.
MUSIC: tuple[tuple[str, str, str], ...] = (
    (r"\b(western|cowboys?|banjo|sea shant\w+|pirates?|japanese|chinese|oriental|samurai|ninjas?|taiko)\b", "!music-western", ""),
    (r"\b(cyber ?punk|neon|noir|hackers?|detective)\b", "music-cyber", "music-space"),
    (r"\b(space|sci-?fi|galax\w+|star ?ships?|planets?|aliens?|orbit)\b", "music-space", "music-cyber"),
    (r"\b(horror|haunted|ghosts?|stealth|spy|thriller|heist|creepy|scary|sneak\w*)\b", "music-tension", "music-cave"),
    (r"\b(zombies?|demons?|hell|heavy metal|doom|arena shooter)\b", "music-heavy", "music-tension"),
    (r"\b(race|racing|racers?|karts?|rally|drift\w*|driving)\b", "music-warped", "music-puzzle"),
    (r"\b(farm\w*|cos(?:y|ies)|cozy|villages?|relax\w*|peaceful|gentle|garden\w*|taverns?|folk|lute|fishing)\b", "music-calm", "music-dream"),
    (r"\b(caves?|dungeons?|crystals?|underground)\b", "music-cave", "music-dream"),
    (r"\b(knights?|dragons?|orcs?|goblins?|swords?|fantasy|siege|boss battles?|role-?play\w*|rpg)\b", "music-battle", "music-calm"),
    (r"\b(history|historical|empires?|civili[sz]ations?|kingdoms?|diploma\w+)\b", "music-flags", "music-mission"),
    (r"\b(puzzles?|match-?3|board|cards?|platform\w*|quirky|logic|casual)\b", "music-puzzle", "music-dream"),
    (r"\b(sports?|football|soccer|basketball|tennis|golf|hockey)\b", "!music-sport", ""),
    (r"\b(cook\w*|party|kids|children|cheerful|happy|merry|circus|cute)\b", "!music-happy", ""),
    (r"\b(build\w*|strategy|tycoon|manage\w*|colony|explor\w+|adventure|expedition|sandbox|survival|walk\w*|hik\w+)\b", "music-mission", "music-dream"),
    (r"\b(calm|soft|ambient|sad|dream\w*|sleep\w*|quiet|piano)\b", "music-dream", "music-calm"),
)

# ---------------------------------------------------------------------------
# Plain names
# ---------------------------------------------------------------------------

# Sentences for things the banks do not name as a gap.
MORE_GAPS = {
    "window": "No window that is opened or closed was recorded. Wood that slides stands for it.",
    "nothing": "Nothing on the shelf was recorded for this.",
    "countdown": "No countdown and no start signal was recorded. A race begins with the engines only.",
    "silenced": "No gun with a silencer was recorded; its shots stay silent.",
    "watering": "No watering can was recorded; watering plants stays silent.",
    "alarm": "No alarm was recorded: no siren of a station, a ship or a building, no fire alarm and no alarm clock. There is one police car.",
    "horn": "Only the horns of cars and of a coach were recorded. No horn of a ship, a train, a war or a hunt.",
    "wave-signal": "No signal for a new wave of enemies was recorded, no siren and no horn. The horn on the shelf comes from film trailers.",
    "heartbeat": "No heartbeat was recorded.",
    "breath-man": "Two women were recorded out of breath, no man; he breathes without a sound.",
    "light-buzz": "No lamp and no neon tube that hums or flickers was recorded.",
    "reactor": "No reactor and no power plant was recorded. The only machine that runs evenly is a small generator with a fan.",
    "airlock": "No airlock was recorded. The door of a train that slides and short bursts of steam are there.",
    "sails": "No sail in the wind was recorded. A sailing ship is the inside of a yacht: ropes, wood and water.",
    "old-gun": "No musket and no flintlock was recorded. A shotgun played lower and duller stands for them; whether that will do is for the ear to decide.",
    "old-reload": "Nobody was recorded loading a musket or a flintlock.",
    "molotov": "No Molotov cocktail was recorded. Glass that breaks and a small fire are there; the burst of flame between them is missing.",
    "anvil-ring": "No anvil that rings was recorded. A hammer on thick iron is there; it is short and dull.",
    "empty-road": "No empty road was recorded. One hears wind over open land there.",
    "ship-lines": 'The voice of the ship\'s computer says three things: "All crew members, be on high alert", "Access denied" and "Awaiting response". '
                  "Every other line has to come from a voice maker.",
    "robot-lines": 'The robot voices say "Carrying out orders" and "Hostile presence detected". Every other line has to come from a voice maker.',
    "music-none": "DEX has no music that clearly belongs to this kind of game, so it plays without.",
}
# No loop, but nobody wants to hear it once and from one spot: it goes on and follows who has it.
FOLLOWS = frozenset(("siren",))
# What the host plays by itself besides the moments of an entry (sound.rs, EVENTS): name -> when.
BY_ITSELF = {
    "click": "every button", "music-play": "from the start", "music-menu": "on the title", "battle-far": "all the time", "explosion": 'with the effect "explosion"',
    "explosion-big": 'with a big "explosion"', "debris": 'with the effect "debris"', "collapse": 'with big "debris"',
    "ricochet": 'with the effect "sparks"', "splash": 'with the effect "splash"', "magic": 'with the effect "magic"',
    "heal": 'with the effect "heal"', "pickup": 'with the effect "pickup"', "leaves": 'with the effect "leaves"',
    "wood-break": 'with the effect "wood"',
}
TITLES = {
    "cannon": "Tank gun", "artillery": "Artillery gun", "old-cannon": "Old cannon", "burst": "Machine gun", "autocannon": "Autocannon",
    "missile": "Rocket launch", "rocket-hit": "Rocket hits", "grenade": "Small explosion", "mine": "Land mine",
    "explosion-big": "Big explosion", "explosion-far": "Explosion far away", "armour-hit": "Shell hits armour",
    "ricochet": "Bullet hits armour", "debris": "Falling pieces", "collapse": "Building collapses", "wreck": "Metal wreck falls",
    "tank-engine": "Tank driving", "truck-engine": "Truck engine", "car-engine": "Car engine", "race-engine": "Racing car engine",
    "buggy-engine": "Kart and buggy engine", "boat-engine": "Motor boat", "propeller": "Propeller plane", "battle-far": "Battle far away",
    "bump": "Cars bump into each other", "body-hit": "Hit on a body", "body-fall": "Somebody falls", "hurt": "Somebody is hurt",
    "death": "Last breath", "blade-hit": "Blade hits", "hoof": "Hoof", "chick": "Chicks", "coin": "Coins", "whoosh": "Whoosh",
    "step-hard": "Steps on a hard floor", "step-dirt": "Steps on earth", "step-grass": "Steps in grass", "step-snow": "Steps in snow",
    "step-sand": "Steps in sand", "step-gravel": "Steps on gravel", "step-wood": "Steps on wood", "step-metal": "Steps on metal",
    "step-water": "Steps in water", "step-big": "Steps of a giant", "step-mech": "Steps of a machine", "wind-snow": "Cold wind",
    "click-wood": "Click of wood", "tap-wood": "Small tap on wood", "tap-metal": "Small tap on metal", "tap-glass": "Glass is touched", "tap-stone": "Small stone set down",
    "knock": "Knock on wood", "knock-door": "Knock on a door", "drop-wood": "Wood falls", "slide-wood": "Wood slides", "creak-wood": "Wood creaks", "rattle-wood": "Wooden box is shaken",
    "click-metal": "Click of metal", "clang": "Steel is struck", "ding": "Small ring of metal", "chain": "Chain", "chips": "Gambling chips", "thud": "Dull thud", "rumble": "Earth rumbles",
    "tone": "Soft tone", "tone-low": "Soft low tone", "bell-deep": "Deep bell", "gears": "Small gears spin",
    "sail": "Sailing ship", "hull": "Water at a hull", "success": "Something done", "click": "Button", "confirm": "Yes",
    "error": "Not possible", "win": "You win", "lose": "You lose", "wave": "Something big comes", "cheer": "People cheer", "breath": "Out of breath",
    "build": "Something is built", "pots": "Pots and plates", "mine-stone": "Stone is struck", "chop": "Axe in wood",
    "anvil": "Hammer on thick iron", "swing": "Something swung through the air", "old-gun": "Shotgun for a musket", "metal-creak": "Metal bends",
    "voice-ship-alert": 'Ship says "All crew members, be on high alert"', "voice-ship-strike-teams": 'Ship says "Initiating strike teams"',
    "voice-ship-access-denied": 'Ship says "Access denied"', "voice-ship-awaiting-response": 'Ship says "Awaiting response"',
    "voice-yes": 'Android says "Carrying out orders"', "voice-uploading": 'Android says "Uploading information"',
    "voice-maintenance-complete": 'Android says "Maintenance complete"', "voice-contact": 'Android says "Hostile presence detected"',
    "voice-target": 'Robot says "Target acquired"', "voice-androids": 'Robot says "Androids detected"',
}


def title(name: str) -> str:
    """"tank-engine/light" -> "Tank driving, light"."""
    role, _, letter = name.partition("/")
    if role.startswith("run-"):
        plain = "Running" + TITLES.get("step-" + role[4:], " " + role[4:]).removeprefix("Steps")
    else:
        plain = TITLES.get(role) or role.replace("-", " ").capitalize()
    return f"{plain}, {letter.replace('-', ' ')}" if letter else plain


def first(rows: tuple[Row, ...], text: str) -> str | None:
    """What the first row that fits this text says; None when no row does."""
    return next((names for pattern, names in rows if re.search(pattern, text)), None)
