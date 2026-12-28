"""Is a line of the cast somebody or something? And how big does it have to be?

"Undertaker" beside "The undertaker who measures you" is a person, not a coffin. The finder asks here
before it takes a thing for somebody, and before it takes a balcony of three metres for a castle.
"""

from __future__ import annotations

import re

from cast_words import phrase, phrases

# Callings, relatives and other names for people that the finder's own table does not know. Somebody
# of whom nothing else is known is played by a passer-by of the same time, and the build says so.
_PEOPLE = phrases(
    "actor, actress, ambassador, apprentice, artist, assistant, aunt, uncle, beggar, bride, groom, bully, butler, captain, "
    "champion, coach, companion, customer, dealer, detective, duke, duchess, baron, count, countess, emperor, empress, "
    "envoy, family, father, mother, friend, gambler, grandfather, grandma, grandmother, grandpa, guest, guide, "
    "heir, herbalist, hermit, host, hostess, inspector, inventor, jailer, jeweller, journalist, reporter, lover, mentor, mistress, nanny, "
    "nobleman, noblewoman, noble, orphan, painter, partner, photographer, prisoner, hostage, prophet, recruit, sister, brother, "
    "son, daughter, stranger, student, tenant, tramp, tutor, twin, victim, volunteer, vagabond, wife, husband, widow, "
    "old man, old woman, young man, young woman, neighbour, neighbor, client, player, hero, heroine")
_NEVER = phrases("statue, portrait, picture, painting, doll, toy, costume, mask, grave, tomb, house, home, hut, shop, room, chair, bed, cart, wagon, "
                 "car, truck, ship, boat, desk, table, key, sword, hat, door, gate, tower, cave, shrine, tent, camp, lamp, tool, bag, chest, "
                 "place, spot, zone, base, flag, safe, vault, strongbox, box, crate, barrel, machine, counter, engine, generator, clock, bell, well, wall, fence, rock, hideout")
_YOU = re.compile(r"^\W*(?:that is|this is|that'?s|it is)? ?you\b|^\W*you (?:are|play|steer)\b|\bthe player'?s? (?:character|hero)\b", re.I)
# "You need it", "You carry dung in it": a thing. But "You must save them" is somebody with a task.
_USED = re.compile(r"^\W*you (?:can |must |may )?(?:need|use|carry|drive|sail|fly|ride|steer|row|mine|sell|buy|open|climb|throw|eat|drink|wear|push|pull|fill|"
                   r"plant|harvest|sleep|hide|cook|dig|cut|light|store|keep|collect|read|change) (?:\w+ ){0,3}?(?:it|them)\b", re.I)
_HE = re.compile(r"(?:^|[.;,:!] ?|\band )(?:he|she)\b|\b(?:himself|herself)\b", re.I)
_WHO = re.compile(r"^\W*(?!(?:for|from|with|to|of|by|against) )(?:(?:the|a|an|your|my|our|his|her|one|two|three|\d+)\s+)?(?:[\w-]+\s+){0,3}?[\w-]+,? who\b", re.I)


# "It holds 60,000 dollars. The guard is near, and he watches": the he is somebody else.
_IT = re.compile(r"^\W*it (?:\w+ly )?(?:holds?|stands?|lies|hangs|opens?|closes|contains|gives|makes|blocks|shines|burns|turns|keeps|carries|stores|can be (?:opened|used|moved|broken))\b", re.I)


def in_name(text: str) -> bool:
    """Whether a name is that of a person: "Old hermit", but not "Hermit's hut"."""
    said = phrase(text)
    ends = [(said.rfind(says) + len(says), True) for says in _PEOPLE if says in said]
    ends += [(said.rfind(says) + len(says), False) for says in _NEVER if says in said]
    return bool(ends) and max(ends)[1]


def is_somebody(item: dict, *, thing: bool = False) -> bool:
    """Whether the template speaks of a person here. `thing`: its name is a thing ("Coffin maker",
    "Robot"), then only who, he and she count, not a "you" that may be a car."""
    name, about = str(item.get("name") or ""), str(item.get("about") or "")
    text = f"{about}. {item.get('behaviour') or ''}"
    if in_name(name) or in_name(str(item.get("role") or "")):
        return True
    if any(says in phrase(name)[-len(says):] for says in _NEVER):
        return False
    if _WHO.search(about) or _HE.search(text) and not _IT.search(about):
        return True
    return not thing and bool(_YOU.search(about)) and not _USED.search(about)


# What somebody does whom passers-by and sheep run from.
_HUNTS = re.compile(r"\b(attacks?|attacking|bites?|hunts?|hunting|robs?|steals?|kills?|devours?|eats? (?:sheep|lambs?|hens?|chickens?|"
                    r"people|villagers|you)|chases? (?:the |your |a )?(?:sheep|flock|hens?|chickens?|villagers|people|animals|you|player)|"
                    r"enemy|enemies|hostile|raiders?|bandits?|robbers?|marauders?|predators?|undead|zombies?|monsters?)\b", re.I)
_TAME = re.compile(r"\b(friend\w*|ally|allies|helps?|protects?|guards? (?:you|the (?:village|flock|sheep|town))|follows? you|your own|harmless|"
                   r"shy|tame|flees?|runs? away from you)\b", re.I)


def is_dangerous(item: dict) -> bool:
    """Whether people and animals of the background run from it: the wolf, the robber, the zombie."""
    name, about = f"{item.get('role') or ''} {item.get('name') or ''}", str(item.get("about") or "")
    if _YOU.search(about) or re.search(r"\bplayer\b", name, re.I):
        return False
    does = " ".join(str(item.get(key) or "") for key in ("behaviour", "does"))
    if _HUNTS.search(name.replace("-", " ")):
        return True
    return bool(_HUNTS.search(f"{about} {does}")) and not _TAME.search(about)


_PREDATOR = re.compile(r"\b(wolf|wolves|bear|lion|tiger|panther|leopard|puma|crocodile|alligator|dragon|dinosaur|raptor|troll|ogre|orc|goblin|"
                       r"werewolf|vampire|ghoul|skeleton|demon)s?\b", re.I)
_RUNS = re.compile(r"\b(flees?|runs? (?!at\b|after\b|towards?\b|up\b|beside\b)|escapes?|(?:trots?|walks?|moves?) away|hides?|panics?|scatters?)", re.I)


def hunters(items: list) -> list[str]:
    """The roles of everybody whom the background runs from: who hunts, and whom others of the cast flee."""
    rows = [item for item in items if isinstance(item, dict) and item.get("role")]
    fled = " ".join(str(item.get("notices") or "") for item in rows if _RUNS.search(str(item.get("does") or ""))
                    and not _PREDATOR.search(f"{item.get('name')} {item['role']}")).lower()
    out = []
    for item in rows:
        name, about = str(item.get("name") or item["role"]), str(item.get("about") or "")
        if is_dangerous(item):
            out.append(str(item["role"]))
        elif not _TAME.search(about) and not _YOU.search(about) and _PREDATOR.search(f"{name} {item['role']}".replace("-", " ")):
            out.append(str(item["role"]))
        elif not _TAME.search(about) and not _YOU.search(about) and re.search(rf"\b{re.escape(name.lower())}\b", fled):
            out.append(str(item["role"]))
    return out


# ---------------------------------------------------------------------------
# How big it is asked for
# ---------------------------------------------------------------------------

_BIG = re.compile(r" (big|large|huge|giant|gigantic|enormous|tall|massive|towering|heavy) ")
_SMALL = re.compile(r" (small|little|tiny|mini|miniature|toy) ")
_TOY = re.compile(r" (tiny|mini|miniature|toy|model) ")
BIG_THING = 0.6              # metres: a "big egg" is no egg for breakfast


def asked_big(*texts: str) -> bool:
    """Whether the name or the first words about it say that it is big."""
    said = " ".join(" ".join(phrase(text).split()[:9]) for text in texts)
    return bool(_BIG.search(f" {said} ")) and not _SMALL.search(f" {said} ")


def asked_small(*texts: str) -> float:
    """0 = of its real size; 0.6 = "a small cottage" may be that much smaller; 1 = "a toy car" has any size."""
    said = " " + " ".join(" ".join(phrase(text).split()[:9]) for text in texts) + " "
    return 1.0 if _TOY.search(said) else 0.6 if _SMALL.search(said) else 0.0


# ---------------------------------------------------------------------------
# Who is never seen
# ---------------------------------------------------------------------------

# "Not seen, only a pile of chips": whom one plays has no body, so there is nothing to look for and nobody is missing.
NO_BODY = re.compile(r"\b(?:not|never|nicht|nie|nirgends) (?:\w+ ){0,2}(?:seen|shown|visible|zu sehen|sichtbar|gezeigt)\b|\bno(?:body| one| person| figure| player)? (?:is |are )?(?:ever )?(?:seen|shown|visible)\b|"
                     r"\b(?:invisible|unseen|unsichtbar)\b|\bwithout a (?:body|figure)\b|\bno (?:body|figure) (?:of your own|to see)\b|\bonly (?:your |the |a |two |one )?(?:hands?|voice|cursor|pointer)\b|"
                     r"\b(?:you|the player) (?:will |can )?never sees? (?:yourself|themselves|themself|your own (?:body|face|figure))\b|\bman sieht sich (?:selbst )?nie\b|"
                     r"^\W*(?:only|just|nur) |\bkeine? (?:person|figur|körper)\b", re.I)
_NO_FIGURE = re.compile(r"\bno (?:figure|body|model|person) is (?:needed|shown)\b|\b(?:only|just) (?:a |the |his |her )?(?:voice|narrator)\b|\bnever (?:seen|shows? (?:himself|herself|itself))\b|"
                        r"\bkeine figur\b|\bnur (?:eine |die |seine |ihre )?stimme\b|\bis (?:only|just) heard\b|\b(?:mouse )?(?:cursor|pointer)\b", re.I)
_VOICE = re.compile(r"^\W*(?:(?:the|a|your|die|der|eine?) )?(?:[\w-]+ )?(?:narrator|voice(?: over)?|cursor|pointer|announcer|radio voice|erzähler(?:in)?|stimme|mauszeiger)\W*$", re.I)
_SEEN_LATER = re.compile(r"\b(?:until|before|except|without|at first|later|when|sometimes|unless|at night|in the dark)\b", re.I)


# "Nobody", "No people at all", "No crew": that is a line about who is not there.
_NONE = re.compile(r"^\W*(?:nobody|no[- ]one|none|niemand|keiner|(?:no|keine?|without(?: any)?|ohne) (?:other |more |living )?(?:people|persons?|humans?|crew|villagers?|characters?|figures?|enem(?:y|ies)|animals?|"
                   r"menschen|leute|personen|figuren|gegner|tiere|mannschaft|besatzung))\b", re.I)
# "No people at all. Only animals live here.", but not "No people die in this game".
_EMPTY = re.compile(r"\b(?:no|without(?: any)?|keine?|ohne) (?:other |living )?(?:people|humans?|human beings?|persons|villagers|menschen|leute|personen)\b"
                    r"(?=\s*(?:$|[.,;:!)]|(?:at all|anywhere|in (?:it|this|the) |in dies|live\b|lives\b|are (?:there|in)|walk|besides|except|only|and no|and|überhaupt|im spiel)))", re.I)


def no_people(template: dict) -> bool:
    """Whether the owner wants a world without people: then nobody walks about in the background either."""
    world, idea = template.get("world") or {}, template.get("idea") or {}
    said = [*((template.get("limits") or {}).get("items") or []), world.get("setting"), *(world.get("life") or []), idea.get("pitch"), idea.get("one_line"),
            *(item.get("name") for item in (template.get("cast") or {}).get("items") or [] if isinstance(item, dict))]
    return any(_EMPTY.search(str(text or "")) for text in said)


def unseen(item: dict) -> bool:
    """Whether the plan says that no figure of it is ever seen: the player at a card table, a voice, a cursor."""
    look, about, name = (str(item.get(key) or "").strip() for key in ("look", "about", "name"))
    if _NONE.match(name) or item.get("count") == 0 or re.match(r"\W*(?:you|the player) (?:will )?never sees? (?:any |other )*(?:people|persons?|anyone|anybody|them|him|her|it|crews?|faces)\b(?! again| without)", look, re.I):
        return True
    found = NO_BODY.search(look)
    if found and re.match(r"\W*(?:only|just|nur) $", found[0], re.I) and not re.search(r"\bno (?:body|hands|face|figure|person)\b", look, re.I) and not _YOU.search(about):
        found = None                                 # "Just a wooden crate" is seen well enough
    said = [(look, found), *((text, _NO_FIGURE.search(text)) for text in (about, look))]
    if any(hit and not _SEEN_LATER.search(text[max(hit.start() - 40, 0):hit.end() + 60]) for text, hit in said):
        return True                                  # "never seen without his hat" is seen
    return bool(_VOICE.search(name)) and not re.search(r"\b(?:man|woman|boy|girl|frau|mann|with|mit) \b", look, re.I)
