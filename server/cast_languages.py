"""Templates that are not written in English, read by an English catalogue.

The finder, the light of a map and the sounds know English words only. The director writes English
helper words beside every text (`english` in the template); this module puts them where the readers
look, and for templates without them translates the most common words of six languages. What it does
not know stays as it is: then nothing is found, and nothing wrong either.
"""

from __future__ import annotations

import re
import unicodedata
from copy import deepcopy

# english | German | Spanish | French | Italian | Portuguese | Russian (beginnings are enough)
_TABLE = """
farmer | bauer landwirt | granjero campesino | fermier paysan | contadino | fazendeiro agricultor | фермер крестьян
farm | bauernhof hof | granja | ferme | fattoria | fazenda | ферм
farmer woman | baeuerin bauerin | granjera campesina | fermiere paysanne | contadina | fazendeira | фермерш крестьянк
knight | ritter | caballero | chevalier | cavaliere | cavaleiro | рыцар
soldier | soldat | soldado | soldat | soldato | soldado | солдат
enemy | feind gegner | enemigo enemiga | ennemi ennemie | nemico nemica | inimigo | враг враж
wizard | zauberer magier | mago hechicero | sorcier magicien | mago stregone | feiticeiro mago | волшебник маг колдун
witch | hexe | bruja | sorciere | strega | bruxa | ведьм
king | koenig konig | rey | roi | re | rei | король
queen | koenigin konigin | reina | reine | regina | rainha | королев
villager | dorfbewohner | aldeano aldeana | villageois villageoise | abitante paesano | aldeao | житель деревенск
merchant | haendler handler verkaeufer verkaufer | mercader vendedor | marchand vendeur | mercante venditore | comerciante vendedor | торгов продав
blacksmith | schmied | herrero | forgeron | fabbro | ferreiro | кузнец
hunter | jaeger jager | cazador cazadora | chasseur | cacciatore | cacador | охотник
fisherman | fischer angler | pescador | pecheur | pescatore | pescador | рыбак
doctor | arzt aerztin arztin | medico doctora | medecin docteur | medico dottore | medico | врач доктор
nurse | krankenschwester pfleger | enfermera | infirmiere | infermiera | enfermeira | медсестр
policeman | polizist polizistin | policia | policier | poliziotto | policial | полицейск
thief | dieb raeuber rauber | ladron | voleur | ladro | ladrao | вор разбойник
pirate | pirat | pirata | pirate | pirata | pirata | пират
woman | frau | mujer | femme | donna | mulher | женщин
man | mann | hombre | homme | uomo | homem | мужчин
boy | junge | nino chico | garcon | ragazzo | menino | мальчик
girl | maedchen madchen | nina chica | fille | ragazza | menina | девочк девушк
child | kind kinder | hijo ninos | enfant enfants | bambino bambini | crianca criancas | ребенок дети
skeleton | skelett skelette | esqueleto | squelette | scheletro | esqueleto | скелет
zombie | untoter | zombi | zombi | zombi | zumbi | зомби
ghost | geist gespenst | fantasma | fantome | fantasma | fantasma | призрак привидени
robot | roboter | robot | robot | robot | robo | робот
alien | ausserirdischer | extraterrestre | extraterrestre | alieno | alienigena | инопланет пришел
dragon | drache drachen | dragon | dragon | drago | dragao | дракон
monster | monster ungeheuer | monstruo | monstre | mostro | monstro | чудовищ монстр
driver | fahrer | conductor piloto | conducteur | autista pilota | motorista | водител
cow | kuh kuehe kuhe | vaca | vache | mucca | vaca | коров
chicken | huhn huehner huhner henne | gallina pollo | poule poulet | gallina pollo | galinha | куриц кур
sheep | schaf schafe | oveja ovejas | mouton moutons | pecora pecore | ovelha | овц овеч
pig | schwein schweine | cerdo cerdos | cochon | maiale | porco | свинь поросен
horse | pferd pferde | caballo caballos | cheval chevaux | cavallo cavalli | cavalo | лошад конь
dog | hund hunde | perro perros | chien | cane | cachorro cao | собак пес
cat | katze katzen | gato gatos | chat | gatto | gato | кошк кот
wolf | wolf woelfe wolfe | lobo lobos | loup loups | lupo lupi | lobo | волк волч
bear | baer bar | oso | ours | orso | urso | медвед
fox | fuchs | zorro | renard | volpe | raposa | лис
rat | ratte ratten | rata ratas | rat | ratto topo | rato | крыс
bat | fledermaus fledermaeuse | murcielago | chauve-souris | pipistrello | morcego | летуч
bird | vogel voegel | pajaro pajaros | oiseau oiseaux | uccello uccelli | passaro | птиц
raven | rabe raben kraehe krahe | cuervo | corbeau | corvo | corvo | ворон
deer | reh hirsch | ciervo | cerf biche | cervo | veado | олен
fish | fisch fische | pez peces pescado | poisson | pesce | peixe | рыб
tank | panzer kampfpanzer | tanque | char blinde | carro armato | tanque | танк
car | auto wagen | coche auto | voiture | macchina automobile | carro | машин автомобил
sports car | sportwagen rennwagen | deportivo | bolide | bolide | esportivo | гоночн
truck | lastwagen lkw laster | camion | camion | camion | caminhao | грузовик
police car | streifenwagen | patrulla | patrouille | volante | viatura | патрульн
tractor | traktor trecker | tractor | tracteur | trattore | trator | трактор
boat | boot kahn | barco bote | bateau barque | barca | barco | лодк
ship | schiff | nave buque | navire vaisseau | nave | navio | корабл
submarine | u-boot unterseeboot | submarino | sous-marin | sottomarino | submarino | подводн
diver | taucher taucherin | buceador buzo | plongeur | sommozzatore | mergulhador | водолаз
helicopter | hubschrauber | helicoptero | helicoptere | elicottero | helicoptero | вертолет
plane | flugzeug | avion | avion | aereo | aviao | самолет
spaceship | raumschiff | astronave | vaisseau-spatial | astronave | espaconave | звездолет
train | zug lokomotive | tren | train | treno | trem | поезд паровоз
cart | karren fuhrwerk | carreta | charrette | carretto | carroca | телег повозк
house | haus haeuser hauser | casa casas | maison maisons | casa case | casa casas | дом изб
castle | burg schloss | castillo | chateau | castello | castelo | замок замк
tower | turm tuerme | torre torres | tour | torre | torre | башн
church | kirche | iglesia | eglise | chiesa | igreja | церк
barn | scheune stall | granero establo | grange etable | fienile stalla | celeiro | амбар сарай
shop | laden geschaeft geschaft | tienda | boutique magasin | negozio | loja | магазин лавк
tavern | wirtshaus gasthaus schenke | taberna posada | taverne auberge | taverna locanda | taverna | таверн трактир
hospital | krankenhaus | hospital | hopital | ospedale | hospital | больниц госпитал
bridge | bruecke brucke | puente | pont | ponte | ponte | мост
well | brunnen | pozo | puits | pozzo | poco | колодец колодц
fence | zaun | valla cerca | cloture | recinto staccionata | cerca | забор ограда
gate | tor | puerta porton | portail porte | cancello | portao | ворот
wall | mauer | muro muralla | mur | muro | muro muralha | стен
tent | zelt | tienda-de-campana carpa | tente | tenda | barraca | палатк шатер
market stall | marktstand | puesto | etal | bancarella | barraca-de-mercado | прилав
hay bale | heuballen heu | paca heno | botte foin | balla fieno | fardo feno | сено стог
scarecrow | vogelscheuche | espantapajaros | epouvantail | spaventapasseri | espantalho | пугал
tree | baum baeume baume | arbol arboles | arbre arbres | albero alberi | arvore arvores | дерев
pine tree | tanne tannen kiefer fichte | pino pinos | sapin sapins pin | pino abete | pinheiro | сосн елк ель
rock | felsen fels stein steine | roca piedra rocas | rocher pierre roche | roccia pietra | rocha pedra | камен камн скал
crystal | kristall kristalle | cristal | cristal | cristallo | cristal | кристалл
flower | blume blumen | flor flores | fleur fleurs | fiore fiori | flor flores | цвет
bush | busch strauch | arbusto | buisson | cespuglio | arbusto | куст
crate | kiste kisten | caja cajas | caisse caisses | cassa casse | caixa caixas | ящик
barrel | fass faesser | barril | tonneau baril | barile botte | barril | бочк
chest | truhe schatztruhe | cofre | coffre | forziere scrigno | bau | сундук
torch | fackel fackeln | antorcha | torche flambeau | torcia | tocha | факел
lamp | lampe laterne | farol lampara | lampe lanterne | lampada lanterna | lampiao lanterna | фонар ламп
campfire | lagerfeuer | hoguera fogata | feu-de-camp | falo | fogueira | костер костр
sword | schwert | espada | epee | spada | espada | меч
anvil | amboss | yunque | enclume | incudine | bigorna | наковальн
coffin | sarg | ataud | cercueil | bara | caixao | гроб
gravestone | grabstein grab | tumba lapida | tombe | tomba lapide | tumulo | могил надгроб
table | tisch | mesa | table | tavolo | mesa | стол
chair | stuhl | silla | chaise | sedia | cadeira | стул
bench | bank sitzbank | banco | banc | panchina | banco | скамь лавоч
village | dorf | pueblo aldea | village | villaggio paese | aldeia vila | деревн село посел
city | stadt grossstadt | ciudad | ville | citta | cidade | город
street | strasse gasse | calle | rue | strada via | rua | улиц
road | weg landstrasse | camino carretera | route chemin | sentiero | estrada | дорог
harbour | hafen | puerto | port | porto | porto | порт гаван
forest | wald | bosque | foret bois | bosco foresta | floresta | лес
meadow | wiese weide | prado | prairie pre | prato | prado | луг
field | feld acker | campo | champ | campo | campo | поле
mountains | berg berge gebirge | montana montanas | montagne montagnes | montagna montagne | montanha montanhas | гор
desert | wueste wuste | desierto | desert | deserto | deserto | пустын
beach | strand | playa | plage | spiaggia | praia | пляж берег
island | insel | isla | ile | isola | ilha | остров
sea | meer see | mar | mer | mare | mar | море
river | fluss | rio | riviere fleuve | fiume | rio | река речк
cave | hoehle hohle | cueva | grotte caverne | grotta | caverna | пещер
crypt | gruft krypta | cripta | crypte | cripta | cripta | склеп
dungeon | verlies kerker | mazmorra calabozo | donjon cachot | segrete prigione | masmorra | подземел темниц
cellar | keller | sotano | cave-a-vin sous-sol | cantina | porao | подвал
underground | unterirdisch unterirdische | subterraneo subterranea | souterrain souterraine | sotterraneo sotterranea | subterraneo | подземн
graveyard | friedhof | cementerio | cimetiere | cimitero | cemiterio | кладбищ
school | schule | escuela | ecole | scuola | escola | школ
space station | raumstation | estacion-espacial | station-spatiale | stazione-spaziale | estacao-espacial | космическ
planet | planet | planeta | planete | pianeta | planeta | планет
snow | schnee verschneit verschneites verschneite | nieve nevado nevada | neige enneige | neve innevato | neve | снег снеж заснеж
rain | regen regnerisch | lluvia lluvioso | pluie pluvieux | pioggia | chuva | дожд
storm | sturm gewitter | tormenta | tempete orage | tempesta | tempestade | бур гроз шторм
fog | nebel neblig | niebla | brouillard brume | nebbia | nevoeiro neblina | туман
sun | sonne sonnig sonniger | sol soleado | soleil ensoleille | sole soleggiato | sol ensolarado | солн
night | nacht nachts | noche | nuit | notte | noite | ноч
evening | abend sonnenuntergang | tarde atardecer | soir crepuscule | sera tramonto | entardecer | вечер закат
winter | winter | invierno | hiver | inverno | inverno | зим
wind | wind windig | viento | vent | vento | vento | ветер ветр
dark | dunkel dunkle finster | oscuro oscura | sombre obscur | buio scuro oscuro | escuro escura | темн
medieval | mittelalter mittelalterlich mittelalterliche mittelalterliches | medieval | medieval medievale | medievale | medieval | средневек
old | alt alte alter altes | viejo vieja antiguo | vieux vieille ancien | vecchio vecchia antico | velho velha antigo | стар древн
big | gross grosse grosser grosses riesig | grande enorme | grand grande enorme | grande enorme | grande enorme | больш огромн
small | klein kleine kleiner kleines | pequeno pequena | petit petite | piccolo piccola | pequeno pequena | мал маленьк
wooden | holz hoelzern holzern | madera | bois-de | legno | madeira | деревян
stone | steinern steinerne | de-piedra | en-pierre | di-pietra | de-pedra | каменн
red | rot rote roter rotes | rojo roja | rouge | rosso rossa | vermelho vermelha | красн
blue | blau blaue blauer blaues | azul | bleu bleue | blu azzurro | azul | син голуб
green | gruen gruene grun grune gruener | verde | vert verte | verde | verde | зелен
black | schwarz schwarze schwarzer schwarzes | negro negra | noir noire | nero nera | preto preta | черн
white | weiss weisse weisser weisses | blanco blanca | blanc blanche | bianco bianca | branco branca | бел
yellow | gelb gelbe gelber | amarillo amarilla | jaune | giallo gialla | amarelo amarela | желт
brown | braun braune brauner braunes | marron | brun brune | marrone | marrom castanho | коричн
music | musik | musica | musique | musica | musica | музык
steps | schritte | pasos | pas | passi | passos | шаг
war | krieg | guerra | guerre | guerra | guerra | войн
race | rennen | carrera | course | corsa gara | corrida | гонк
"""

LANGUAGES = ("de", "es", "fr", "it", "pt", "ru")
# Small words that tell the language; none of them is an English word with a meaning of its own.
_SMALL = {
    "de": "der das und ein eine einen einem einer ist nicht mit auf den dem sie er im zum zur von vom fuer fur du bist dein deine wird aus bei nach ueber uber unter",
    "es": "el los las una y es con por para del que se su tu eres esta en al desde cuando sobre",
    "fr": "le les une et est avec pour dans du des que qui se sa son tu es ton ta au aux sur il elle vous sont",
    "it": "il lo gli una e con per nel della del che si suo tua sei dei sul alla di da sono quando",
    "pt": "o os as uma e com por para do da dos das que se seu tua voce em no na ao sobre quando",
    "ru": "и в на с по из к у не что это он она они ты как для за от под над",
}


def _fold(text: str) -> str:
    """Lower case without accents; "baeuerin" and "bäuerin" are found both ways through the table."""
    text = unicodedata.normalize("NFKD", text.lower().replace("ß", "ss").replace("ё", "е"))
    return "".join(letter for letter in text if not unicodedata.combining(letter))


def _load() -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {language: {} for language in LANGUAGES}
    for line in _TABLE.strip().splitlines():
        english, *columns = [part.strip() for part in line.split("|")]
        for language, says in zip(LANGUAGES, columns, strict=True):
            for word in says.split():
                out[language].setdefault(_fold(word).replace("-", " "), english)
    return out


def english_words() -> list[str]:
    """The English words of the table: things everybody has a name for."""
    return [line.split("|")[0].strip() for line in _TABLE.strip().splitlines()]


_WORDS = _load()
_SMALL_WORDS = {language: frozenset(map(_fold, words.split())) for language, words in _SMALL.items()}
_ENGLISH = frozenset("the and of with is are you your it to that who an when from for they".split())
_TOKEN = re.compile(r"[^\W\d_]+")


def language_of(text: str) -> str | None:
    """The language of a text when it is one of the six and clearly not English."""
    tokens = [_fold(token) for token in _TOKEN.findall(text)]
    if sum(any("а" <= letter <= "я" for letter in token) for token in tokens) * 3 > len(tokens) > 0:
        return "ru"
    if len(tokens) < 4:
        return None
    english = sum(token in _ENGLISH for token in tokens)
    counts = {language: sum(token in small for token in tokens) for language, small in _SMALL_WORDS.items()}
    best = max(counts, key=lambda language: counts[language])
    return best if counts[best] > 1.5 * english and counts[best] * 14 >= len(tokens) else None


def _one(token: str, language: str) -> str | None:
    """One word in English, or None. Endings may differ, and a German compound is read from its end."""
    known, word = _WORDS[language], _fold(token)
    if word in known:
        return known[word]
    if word in _SMALL_WORDS[language]:
        return None
    least = 3 if language == "ru" else 5
    begun = max((stem for stem in known if len(stem) >= least and word.startswith(stem)
                 and len(word) - len(stem) <= (6 if language == "ru" else 2)), key=len, default=None)
    if begun:
        return known[begun]
    if language == "de" and len(word) > 6:
        last = max((stem for stem in known if len(stem) >= 4 and word.endswith(stem) and len(word) - len(stem) >= 3),
                   key=len, default=None)
        if last:
            before = _one(word[:-len(last)].rstrip("s"), language) if len(word) - len(last) >= 4 else None
            return f"{before} {known[last]}" if before else known[last]
    return None


def translated(text: str, language: str) -> str:
    """The words of a text that are known, in English and in their order."""
    text = _fold(text)
    for phrase in (key for key in _WORDS[language] if " " in key):
        text = re.sub(rf"\b{re.escape(phrase)}\b", lambda _: f" {_WORDS[language][phrase]} ", text)
    out: list[str] = []
    for token in _TOKEN.findall(text):
        found = _one(token, language) or (token if token in _WORDS[language].values() else None)
        if found and (not out or out[-1] != found):
            out.append(found)
    return " ".join(out)


_ROWS = {"cast": ("about", "look", "behaviour", "calm", "notices", "does"), "maps": ("about", "layout", "objective", "weather")}


def in_english(template: dict) -> dict:
    """The template as the finder, the light and the sounds read it.

    English helper words come first in every text they belong to. A cast member with a name in
    another language keeps it under "title"; its "name" is then what it is in English. A map keeps
    its name, and has the English one under "called".
    """
    template = template or {}
    world, idea = template.get("world") or {}, template.get("idea") or {}
    items = [item for item in (template.get("cast") or {}).get("items") or [] if isinstance(item, dict)]
    maps = [row for row in world.get("maps") or [] if isinstance(row, dict)]
    whole = " . ".join(str(text or "") for text in (
        idea.get("one_line"), idea.get("pitch"), world.get("setting"), *(row.get("about") for row in maps),
        *(item.get("about") for item in items)))
    language = language_of(whole)
    helped = bool(world.get("english") or any(row.get("english") for row in [*items, *maps]))
    if language is None and not helped:
        return template
    out = deepcopy(template)

    def read(text: object) -> str:
        return translated(str(text or ""), language) if language else str(text or "")

    world, idea = out.setdefault("world", {}), out.setdefault("idea", {})
    helper = str(world.get("english") or "") or ". ".join(str(row["english"]) for row in maps if row.get("english"))
    if language:
        for key in ("one_line", "pitch"):
            if idea.get(key):
                idea[key] = read(idea[key])
        world["life"] = [_both(line, language) for line in world.get("life") or []]
        sound = out.get("sound") or {}
        sound["effects"] = [_both(line, language) for line in sound.get("effects") or []]
        if sound.get("music"):
            sound["music"] = _both(sound["music"], language)
    world["setting"] = ". ".join(text for text in (helper, read(world.get("setting"))) if text)
    for kind, rows in (("cast", (out.get("cast") or {}).get("items") or []), ("maps", world.get("maps") or [])):
        for row in rows:
            if not isinstance(row, dict):
                continue
            own = str(row.get("english") or "")
            if language:
                shown = str(row.get("name") or "")
                role = str(row.get("role") or "").replace("-", " ")
                name = read(shown)
                if kind == "cast" and language_of(role) is None and role.isascii():
                    name = name or role                      # the role is written in English
                if kind == "cast":
                    row["title"], row["name"] = shown, name or own or shown
                else:
                    row["called"] = name                     # the game asks for a map by its own name
                for key in _ROWS[kind]:
                    if row.get(key):
                        row[key] = _both(row[key], language) if key == "weather" else read(row[key])
            if own:
                row["about"] = ". ".join(text for text in (own, str(row.get("about") or "")) if text)
    return out


_HELPER = re.compile(r"\(([^()]*[A-Za-z][^()]*)\)\W*$")


def _both(line: object, language: str) -> str:
    """A line with its English words in brackets behind it, or as far as it can be translated."""
    helper = _HELPER.search(str(line))
    return helper[1] if helper else translated(str(line), language) or str(line)


def title(row: dict) -> str:
    """The name as the person wrote it."""
    return str(row.get("title") or row.get("name") or row.get("role") or "")
