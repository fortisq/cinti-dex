"""The pages of a German game speak German. The planner (hud_plan.py) writes them in English; what the host has a word for comes from the one
table of the host (bevy_templates/words.rs.tmpl), and only what the planner calls by itself stands here.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path

_ROW = re.compile(r'^\s*\("\w+", \["((?:[^"\\]|\\.)*)",\s*"((?:[^"\\]|\\.)*)"\]\)', re.M)
_OWN = {
    "Maps": "Karten", "Levels": "Level", "Tracks": "Strecken", "Boards": "Bretter", "Tables": "Tische", "Places": "Orte", "Loadout": "Ausrüstung", "Upgrades": "Verbesserungen",
    "Shop": "Laden", "Bag": "Tasche", "Craft": "Herstellen", "Journal": "Tagebuch", "How to play": "So geht es", "Keys": "Tasten", "Restart": "Neu beginnen",
    "Victory": "Sieg", "Defeat": "Niederlage", "Finish": "Im Ziel", "Solved": "Gelöst", "Well done": "Gut gemacht", "You made it": "Geschafft", "You won": "Gewonnen",
    "Well played": "Gut gespielt", "The end": "Ende", "Game over": "Verloren", "Out of moves": "Keine Züge mehr", "Caught": "Erwischt", "Lost this time": "Diesmal verloren",
    "Out of chips": "Keine Chips mehr", "Time": "Zeit", "Units lost": "Verluste", "Waves": "Wellen", "Lives left": "Leben übrig", "Enemies": "Gegner", "Place": "Platz",
    "Moves": "Züge", "Score": "Punkte", "Days": "Tage", "Earned": "Verdient", "Rounds": "Runden", "Rounds won": "Gewonnene Runden", "Chapters": "Kapitel", "People": "Leute",
    "Coins": "Münzen", "Money": "Geld", "Pause": "Pause",
}
_PLAYING = {       # what the planner calls things on the screen while one plays, and the words of its examples
    "Health": "Leben", "Armour": "Rüstung", "Stamina": "Ausdauer", "Energy": "Energie", "Hunger": "Hunger", "Thirst": "Durst", "Warmth": "Wärme", "Air": "Luft", "Fuel": "Sprit",
    "Light": "Licht", "Battery": "Batterie", "Nerves": "Nerven", "Noise": "Lärm", "Boost": "Turbo", "Experience": "Erfahrung", "Heat": "Hitze", "Progress": "Fortschritt",
    "Ammo": "Munition", "Supplies": "Vorräte", "Resources": "Rohstoffe", "Lap": "Runde", "Speed": "Tempo", "Wave": "Welle", "Combo": "Serie", "Lives": "Leben", "Level": "Level",
    "Day": "Tag", "Night": "Nacht", "Height": "Höhe", "Stars": "Sterne", "Wind": "Wind", "Compass": "Kompass", "Goal": "Ziel", "Orders": "Bestellungen", "Quest": "Auftrag",
    "Chips": "Chips", "Bet": "Einsatz", "Your bet": "Einsatz", "Pot": "Topf", "Chapter": "Kapitel", "Cards in the deck": "Karten im Stapel", "Population": "Einwohner",
    "Your turn": "Du bist dran", "Place your bet": "Mach deinen Einsatz", "Enemy near": "Gegner in der Nähe", "Look here": "Schau hier", "Next wave": "Nächste Welle",
    "Capturing": "Wird erobert", "Enemy": "Gegner", "Open": "Offen", "Done": "Geschafft", "Selected": "Gewählt", "Attack": "Angreifen", "Move": "Gehen", "Build": "Bauen",
    "Gather": "Sammeln", "Guard": "Bewachen", "Hold": "Halten", "On the way": "Unterwegs", "Backup drones": "Ersatzdrohnen", "Wanted": "Gesucht",
}
_ONE = {        # one level of each kind of game (game_systems.json), and what several of them are called
    "map": ("Karte", "Karten"), "level": ("Level", "Level"), "round": ("Runde", "Runden"), "battle": ("Schlacht", "Schlachten"), "chapter": ("Kapitel", "Kapitel"),
    "night": ("Nacht", "Nächte"), "stretch": ("Abschnitt", "Abschnitte"), "track": ("Strecke", "Strecken"), "table": ("Tisch", "Tische"), "puzzle": ("Rätsel", "Rätsel"),
    "season": ("Jahreszeit", "Jahreszeiten"), "goal": ("Ziel", "Ziele"), "place": ("Ort", "Orte"), "board": ("Brett", "Bretter"), "day": ("Tag", "Tage"), "race": ("Rennen", "Rennen"),
}


@functools.cache
def _of_the_host() -> dict[str, str]:
    text = (Path(__file__).resolve().parent / "bevy_templates/words.rs.tmpl").read_text(encoding="utf-8")
    return {english: german for english, german in reversed(_ROW.findall(text)) if "{}" not in english}


def german(text: str) -> str:
    """The German for a word the planner put on a page; a word of the owner stays as it is."""
    if found := _PLAYING.get(text):
        return found
    if found := _OWN.get(text) or _of_the_host().get(text):
        return found
    if found := re.fullmatch(r"Next (\w+)", text):
        return "Weiter" if found[1] in _ONE else text
    if (found := re.fullmatch(r"Choose (?:a|the) (\w+)", text)) and found[1] in _ONE:
        return f"{_ONE[found[1]][0]} wählen"
    if (found := re.fullmatch(r"(\w+) done", text)) and found[1].lower() in _ONE:
        return f"{_ONE[found[1].lower()][0]} geschafft"
    if found := re.fullmatch(r"(Win|Solve|Finish) (.+) first", text):
        return {"Win": "Gewinne", "Solve": "Löse", "Finish": "Schaffe"}[found[1]] + f" zuerst: {found[2]}"
    if found := re.fullmatch(r"The names of everybody whose work is in (.+)", text):
        return f"Die Namen aller, deren Arbeit in {found[1]} steckt"
    if found := re.fullmatch(r"(.*)\bday (\d+)", text, re.I):
        return f"{found[1]}Tag {found[2]}"
    return next((many for one, many in _ONE.values() if text.lower() in (f"{key}s" for key, row in _ONE.items() if row == (one, many)) or text == "Stretches" and one == "Abschnitt"), text)


def speak_german(spec: dict) -> dict:
    """The same screen with its menus in German, and with the word for it that the host asks for."""
    def turned(entry: dict) -> dict:
        return {key: german(value) if key in ("title", "line", "text", "under") and isinstance(value, str) else value for key, value in entry.items()}
    screens = {name: {**turned(page), "items": [turned(item) for item in page.get("items") or []]} for name, page in spec["screens"].items()}
    said = ("title", "name", "note", "text", "state")

    def played(value: object, key: str = "") -> object:
        if isinstance(value, dict):
            return {name: played(part, name) if name != "state" or "tone" in value else part for name, part in value.items()}      # "ready" of a slot is no word
        if isinstance(value, list):
            return [played(part, "text" if key == "orders" else "") for part in value]
        return german(value) if isinstance(value, str) and key in said else value
    return {**spec, "language": "de", "screens": screens, "play": [played(widget) for widget in spec.get("play") or []]}
