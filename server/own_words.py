"""What DEX says itself, in the language of the talk.

The AI answers in the language somebody writes in, and DEX puts sentences of its own beside it: a question before the
yes, what is smaller than they asked, the headings of the page. Inside DEX all of that stays English, so that every
part can go on reading it. ``shown`` translates on the way to the page and ``heard`` turns a button that was pressed
back into the words DEX knows. A sentence that is not in the table stays as it is.

German is the one language that is there. No AI, no files, no state.
"""

from __future__ import annotations

import functools
import re
from typing import Any

import cast_languages

SPOKEN = ("de",)

# Whole names: headings, buttons, what stands before a colon. A name in the middle of a sentence is left alone.
_NAMES = {
    # buttons and headings of the page
    "You decide this one": "Entscheide du das", "Give me three ideas": "Gib mir drei Ideen", "I've tapped my favourites": "Ich habe meine Lieblinge angetippt",
    "Yes, draw them": "Ja, zeichne sie", "No pictures": "Keine Bilder", "Check the template": "Dein Spiel durchlesen", "Yes, build it": "Ja, bau es", "Keep building": "Weiterbauen",
    "Keep going": "Weitermachen", "Try again": "Noch einmal versuchen", "Go on with the free AI": "Mit der kostenlosen KI weitermachen", "Play it": "Spielen", "Build the rest": "Den Rest bauen",
    "Try to fix it": "Versuchen, es zu reparieren", "Make this change": "Diese Änderung machen", "Leave it as it is": "So lassen",
    "Talk it through": "Durchsprechen", "DEX builds it": "DEX baut es", "Your new game": "Dein neues Spiel",
    "The idea": "Die Idee", "How you play": "So spielst du", "The world": "Die Welt", "Who and what is in it": "Wer und was vorkommt", "What it can do": "Was es kann",
    "What you see on screen": "Was du auf dem Bildschirm siehst", "The look": "Das Aussehen", "Sound": "Klang", "Trailer and fly-through": "Trailer und Rundflug", "Not in this version": "Nicht in dieser Version",
    "How it's built": "Wie es gebaut wird", "Decisions": "Entscheidungen", "The rules": "Die Regeln", "The story": "Die Geschichte", "What things cost": "Was die Dinge kosten", "How hard it is": "Wie schwer es ist",
    "The rounds": "Die Runden", "The battles": "Die Schlachten", "The chapters": "Die Kapitel", "The nights": "Die Nächte", "The stretches": "Die Strecken", "The tracks": "Die Rennstrecken", "The tables": "Die Tische",
    "The puzzles": "Die Rätsel", "The seasons": "Die Jahreszeiten", "The goals": "Die Ziele", "The goal": "Das Ziel", "How it ends": "Wie es endet",
    "Reading your idea": "Ich lese deine Idee", "Thinking": "Ich denke nach", "Reading the template through once more": "Ich lese alles noch einmal durch", "Making it a first chapter": "Ich mache ein erstes Kapitel daraus",
    "Thinking up pictures": "Ich denke mir Bilder aus", "Looking at your pictures": "Ich sehe mir deine Bilder an", "Reading what you brought": "Ich lese, was du mitgebracht hast",
    "Looking for the models, sounds and music of your game": "Ich suche Modelle, Klänge und Musik für dein Spiel", "I'm drawing the screen of your game": "Ich zeichne den Bildschirm deines Spiels",
    # the look
    "Realistic, like a big film": "Realistisch, wie ein großer Film", "Realistic sky, water and light, simpler models": "Himmel, Wasser und Licht realistisch, die Modelle einfacher", "Low poly: clean, simple shapes": "Low Poly: klare, einfache Formen",
    "Warm, real light and simple figures": "Warmes, echtes Licht und einfache Figuren",
    # answers to the questions before the yes
    "Yes, running and dodging": "Ja, rennen und ausweichen", "No, another kind of game": "Nein, eine andere Art von Spiel", "Yes, the first chapter": "Ja, das erste Kapitel", "No, all of it at once": "Nein, alles auf einmal",
    "Yes, show me my game": "Ja, zeig mir mein Spiel", "Read it again first": "Lies es zuerst noch einmal", "Yes, take that": "Ja, nimm das", "Yes, you choose": "Ja, such du aus", "No, something else": "Nein, etwas anderes",
    "Yes, next version": "Ja, in der nächsten Version", "No, it has to be in": "Nein, das muss hinein", "No, they have to be in": "Nein, die müssen hinein", "Yes, take it out": "Ja, nimm es heraus", "No, keep it": "Nein, es bleibt",
    "Yes, go by that": "Ja, geh danach", "Look at it once more": "Sieh es dir noch einmal an",
    # what somebody asked for and got smaller
    "An online world with many players": "Eine Online-Welt mit vielen Spielern", "Playing with other people": "Mit anderen Leuten spielen", "Playing with two people at one PC": "Zu zweit an einem PC spielen", "Fishing": "Angeln",
    "Sailing": "Segeln", "Swimming and diving": "Schwimmen und Tauchen", "Jumping": "Springen", "Going from room to room": "Von Raum zu Raum gehen", "Climbing": "Klettern", "Riding or getting in": "Reiten oder Einsteigen",
    "Talking with people about anything you like": "Mit Leuten über alles Mögliche reden", "Hearing people speak": "Leute sprechen hören", "One huge open world": "Eine riesige offene Welt", "Seeing through your own eyes": "Mit eigenen Augen sehen",
    "Hiding parts of the map": "Teile der Karte verbergen", "Saving in the middle of a round": "Mitten in der Runde speichern", "Playing with a controller": "Mit dem Controller spielen", "Playing on another device": "Auf einem anderen Gerät spielen",
    "A card game": "Ein Kartenspiel", "A casino": "Ein Casino", "Everything at once": "Alles auf einmal", "Some of the models": "Manche Modelle", "Some of the sounds": "Manche Klänge",
    # what DEX decided
    "Being hit": "Getroffen werden", "What your people do alone": "Was deine Leute allein tun", "What there is to do": "Was es zu tun gibt", "When you fall": "Wenn du fällst", "When it goes wrong": "Wenn es schiefgeht",
    "Your best result": "Dein bestes Ergebnis", "When you are caught": "Wenn du erwischt wirst", "How it goes on": "Wie es weitergeht", "A race": "Ein Rennen", "Your best times": "Deine besten Zeiten",
    "Playing for real money": "Um echtes Geld spielen", "Playing with others over the internet": "Mit anderen übers Internet spielen", "How long a round takes": "Wie lange eine Runde dauert", "Where the table stands": "Wo der Tisch steht",
    "How strong the computer plays": "Wie stark der Computer spielt", "Time and taking back": "Zeit und Zurücknehmen", "Time": "Zeit", "The money": "Das Geld", "How many puzzles": "Wie viele Rätsel", "Mistakes": "Fehler",
    "How long it is": "Wie lang es ist", "How it is told": "Wie es erzählt wird", "How long it goes on": "Wie lange es dauert", "A day": "Ein Tag", "The start": "Der Anfang", "When the money is gone": "Wenn das Geld weg ist",
}

# What the page writes itself, in studioChatWord of studio-chat.js.
PAGE = {
    "I build all of this, the closed parts too, and ask nothing more after your yes.": "Ich baue alles davon, auch die zugeklappten Teile, und frage nach deinem Ja nichts mehr.",
    "What you do": "Was du tust", "How it looks": "Wie es aussieht", "Different from what you asked": "Anders, als du wolltest", "What I decided alone": "Was ich allein entschieden habe",
    "And {0} more": "Und noch {0}", "{0} things": "{0} Dinge", "Good to know": "Gut zu wissen",
    "The full template": "Dein ganzes Spiel", "Open all parts": "Alle Teile öffnen", "Close all parts": "Alle Teile schließen", "Changed": "Geändert", "Look closer": "Näher ansehen",
    "Change this:": "Ändere das:", "Change": "Ändern", "Written by": "Geschrieben von", "Nobody writes the game yet": "Noch schreibt niemand das Spiel", "Choose an AI": "Eine KI aussuchen",
    "Change who writes the game": "Ändern, wer das Spiel schreibt", "What does this cost?": "Was kostet das?", "Spend at most": "Höchstens ausgeben", "The most I may spend, in dollars": "So viel darf ich höchstens ausgeben, in Dollar",
    "One moment…": "Einen Moment…", "Check again": "Noch einmal prüfen", "Talking with": "Du sprichst mit", "Choose another AI": "Eine andere KI aussuchen", "Spent": "Ausgegeben:",
    "Tell me your idea…": "Erzähl mir deine Idee…", "Tell me what to change…": "Was soll anders werden?", "Ask me anything while I build…": "Frag mich ruhig etwas, während ich baue…", "Write anything…": "Schreib, was du willst…",
    "All games": "Alle Spiele", "More": "Mehr", "Archive this game": "Dieses Spiel archivieren", "Delete this game": "Dieses Spiel löschen", "New message": "Neue Nachricht",
    "Progress": "Fortschritt", "Your game template": "Dein Spiel",
}

# Sentences, wherever they stand. {0} is any text, {0:list} several things, {0:name} one of the names above, {0:names} several of them.
_SAYS = (
    # the end of the talk
    ("That's everything I need. Your game is on paper now: read it through, and if it feels right, I'll build it.", "Das ist alles, was ich brauche. Dein Spiel steht jetzt auf Papier: Lies es durch, und wenn es sich richtig anfühlt, baue ich es."),
    ("This first version does one thing differently from what you asked:", "Eine Sache ist in dieser ersten Version anders, als du sie wolltest:"),
    ("This first version does some things differently from what you asked:", "Manches ist in dieser ersten Version anders, als du es wolltest:"),
    ("{0} more small things stand on the page, under Different from what you asked.", "Noch {0} kleinere Dinge stehen auf der Seite, unter: Anders, als du wolltest."),
    ("If it matters to you, tell me and we'll change it.", "Wenn dir das wichtig ist, sag es mir, und wir ändern es."),
    ("If one of them matters to you, tell me and we'll change it.", "Wenn dir etwas davon wichtig ist, sag es mir, und wir ändern es."),
    ("Almost there. One thing is still open: ", "Fast geschafft. Eines ist noch offen: "), ("What do you say?", "Was meinst du?"),
    ("One last thing: tap the pictures that look most like your game, at least three of them.", "Noch etwas: Tippe die Bilder an, die am meisten nach deinem Spiel aussehen, mindestens drei."),
    ("Which ones are your game?", "Welche sind dein Spiel?"), ("How should your game look?", "Wie soll dein Spiel aussehen?"), ("How should the table and everything on it look?", "Wie sollen der Tisch und alles darauf aussehen?"),
    ("Before I build it, you should know this:", "Bevor ich es baue, solltest du das wissen:"), ("If that is fine with you, press the button once more.", "Wenn das für dich in Ordnung ist, drücke den Knopf noch einmal."),
    ("Take your time with it. If something isn't right, just tell me here and I'll change it.", "Lass dir Zeit damit. Wenn etwas nicht stimmt, sag es mir einfach hier, und ich ändere es."),
    ("Sure, let's keep talking.", "Klar, reden wir weiter."), ("What would you like to be different?", "Was soll anders werden?"), ("Read everything once before DEX builds it.", "Lies alles einmal, bevor DEX es baut."),
    ("I'm drawing these now.", "Ich zeichne sie jetzt."), ("Here come some more.", "Hier kommen noch ein paar."), ("All right, no pictures.", "Gut, keine Bilder."), ("While I draw:", "Während ich zeichne:"),
    ("I'm on it. You don't have to do anything now.", "Ich bin dran. Du musst jetzt nichts tun."),
    ("Welcome back! I kept everything we worked out{0}. Press Keep going and I'll pick up from there.", "Willkommen zurück! Ich habe alles aufgehoben, was wir besprochen haben{0}. Drücke Weitermachen, dann geht es dort weiter."),
    ("I'll read what we had and take it from there.", "Ich lese, was wir hatten, und mache dort weiter."), ("It reads everything we had and takes over. You can switch back any time.", "Sie liest alles, was wir hatten, und übernimmt. Du kannst jederzeit zurückwechseln."),
    # what is not possible
    ("Not possible yet: {0:names}. Before you say yes you see what you get instead.", "Das geht noch nicht: {0:names}. Bevor du Ja sagst, siehst du, was du stattdessen bekommst."),
    ("{0:name} is not possible yet.", "{0:name} geht noch nicht."),
    ("You get the same world for you alone, full of other adventurers the computer plays.", "Du bekommst dieselbe Welt für dich allein, voller anderer Abenteurer, die der Computer spielt."),
    ("You play alone, and the computer plays the others.", "Du spielst allein, und die anderen spielt der Computer."),
    ("There is no water in this version, so nobody fishes; other things are found and collected on land.", "In dieser Version gibt es kein Wasser, also angelt niemand. Andere Dinge findest und sammelst du an Land."),
    ("There is no water in this version: it happens on dry land.", "In dieser Version gibt es kein Wasser: Alles spielt an Land."),
    ("Nobody swims or dives in this version: one goes on foot, or steers something.", "In dieser Version schwimmt und taucht niemand: Man geht zu Fuß oder steuert etwas."),
    ("Nobody jumps in this version: one runs and finds the way on flat ground.", "In dieser Version springt niemand: Man rennt und sucht den Weg auf flachem Boden."),
    ("One runs and dodges instead, nobody jumps in this version.", "Man rennt und weicht aus, in dieser Version springt niemand."),
    ("It happens on one open floor with walls around it, without separate rooms and doors.", "Es spielt auf einer offenen Fläche mit Wänden drum herum, ohne einzelne Räume und Türen."),
    ("The ground is flat in this version, and nobody climbs.", "Der Boden ist in dieser Version flach, und niemand klettert."),
    ("Nobody rides or gets in yet: one goes on foot, or is the car or the animal from the start.", "Noch reitet niemand und steigt niemand ein: Man geht zu Fuß oder ist von Anfang an das Auto oder das Tier."),
    ("People answer with many lines that were written for them, not with words made up on the spot.", "Die Leute antworten mit vielen Sätzen, die für sie geschrieben wurden, nicht mit eigenen Worten im Augenblick."),
    ("What they say stands on the screen as text.", "Was sie sagen, steht als Text auf dem Bildschirm."),
    ("You get up to three places, each with its own goal.", "Du bekommst bis zu drei Orte, jeder mit einem eigenen Ziel."), ("You see yourself from close behind for now.", "Vorerst siehst du dich selbst von dicht dahinter."),
    ("The whole map is in sight from the start.", "Die ganze Karte ist von Anfang an zu sehen."),
    ("It remembers what you opened and your best results, but not the middle of a round.", "Es merkt sich, was du freigespielt hast, und deine besten Ergebnisse, aber nicht die Mitte einer Runde."),
    ("It saves by itself, and Continue is the first button.", "Es speichert von selbst, und Weiterspielen ist der erste Knopf."),
    ("It saves by itself, but there is only one life: who loses it begins anew.", "Es speichert von selbst, aber es gibt nur ein Leben: Wer es verliert, fängt neu an."),
    ("It is played with mouse and keyboard.", "Gespielt wird mit Maus und Tastatur."), ("It runs on a Windows PC, with mouse and keyboard.", "Es läuft auf einem Windows-PC, mit Maus und Tastatur."),
    ("It comes after this first chapter.", "Das kommt nach diesem ersten Kapitel."), ("It is not in this version yet.", "Das ist in dieser Version noch nicht dabei."), ("It did not find a place in this version.", "Dafür war in dieser Version kein Platz."),
    ("It is a lot for one go. What does not get finished is named at the end and can be built after that.", "Das ist viel auf einmal. Was nicht fertig wird, sage ich dir am Ende, und es kann danach gebaut werden."),
    ("It is played by the nearest model I have: {0}.", "Das übernimmt das ähnlichste Modell, das ich habe: {0}."), ("I choose somebody else who fits, because there is no model of it.", "Ich nehme jemand anderen, der passt, weil es davon kein Modell gibt."),
    ("Made with Bevy, because only there I can write, test and film the whole game.", "Gebaut mit Bevy, weil ich nur damit das ganze Spiel schreiben, testen und filmen kann."),
    ("This version has {0}: {1} and {2}.", "Diese Version hat {0}: {1} und {2}."),
    ("There is none for {0:list}, so the nearest I have stands in, or the game does without.", "Dafür habe ich keins: {0:list}. Das ähnlichste, das ich habe, springt ein, oder das Spiel kommt ohne aus."),
    ("I am not done looking for all of them yet. Where I have none, the nearest one stands in, and I tell you which.", "Ich suche noch nicht alles fertig durch. Wo ich keins habe, springt das ähnlichste ein, und ich sage dir, welches."),
    ("the music as you described it", "die Musik, wie du sie beschrieben hast"), ("the music you want", "die Musik, die du wolltest"),
    ("^No model for {0:list}.$", "Kein Modell für: {0:list}."), ("^No recording for {0:list}.$", "Keine Aufnahme für: {0:list}."),
    ("I have no recording for {0:list}, so that stays silent.", "Dafür habe ich keine Aufnahme: {0:list}. Das bleibt still."),
    ("I have no recording yet for this: {0:list}. It stays silent, you hear the others.", "Dafür habe ich noch keine Aufnahme: {0:list}. Das bleibt still, alles andere hörst du."),
    ("I have no recording yet for this: {0:list}. These stay silent, you hear the others.", "Dafür habe ich noch keine Aufnahme: {0:list}. Das bleibt still, alles andere hörst du."),
    # the questions before the yes
    ("One thing right away: ", "Eines gleich vorweg: "), ("One thing before you read it: ", "Eines, bevor du es liest: "),
    ("nobody can jump in my games yet, and yours is about jumping. I'd build it as a game about running and dodging in the same places.",
     "In meinen Spielen kann noch niemand springen, und in deinem geht es ums Springen. Ich würde daraus ein Spiel ums Rennen und Ausweichen an denselben Orten machen."),
    ("Shall I do it like that?", "Soll ich es so machen?"),
    ("This is more than I can build well in one go. I'd build a complete first chapter now, with the {0} most important parts. {1:list} would come after that.",
     "Das ist mehr, als ich auf einmal gut bauen kann. Ich würde jetzt ein vollständiges erstes Kapitel bauen, mit den {0} wichtigsten Teilen. Danach kämen: {1:list}."),
    ("Shall I start with that first chapter?", "Soll ich mit diesem ersten Kapitel anfangen?"), ("I could not read everything through one last time.", "Ich konnte nicht alles ein letztes Mal durchlesen."),
    ("Shall I show you your game now anyway?", "Soll ich dir dein Spiel trotzdem jetzt zeigen?"), ("The AI did not answer.", "Die KI hat nicht geantwortet."),
    ("I looked for {0} and don't have a model of that.", "Ich habe nach {0} gesucht und habe davon kein Modell."), ("The nearest I have is this: {0}.", "Das Ähnlichste, das ich habe, ist das: {0}."),
    ("I have nothing that comes close, so I'd build the game around somebody else from the cast.", "Ich habe nichts, was dem nahekommt, also würde ich das Spiel um jemand anderen herum bauen."),
    ("Shall I take that?", "Soll ich das nehmen?"), ("Shall I choose somebody I have?", "Soll ich jemanden aussuchen, den ich habe?"),
    ("One wish of yours did not find a place in the game yet: {0:list}. I'd leave it for the next version.", "Ein Wunsch von dir hat noch keinen Platz im Spiel gefunden: {0:list}. Ich würde ihn für die nächste Version aufheben."),
    ("Some wishes of yours did not find a place in the game yet: {0:list}. I'd leave them for the next version.", "Ein paar Wünsche von dir haben noch keinen Platz im Spiel gefunden: {0:list}. Ich würde sie für die nächste Version aufheben."),
    ("Is that all right?", "Ist das in Ordnung?"),
    ("Two things do not fit together: this version leaves out {0}, but {1:list} is in the game.", "Zwei Dinge passen nicht zusammen: Das ist in dieser Version nicht dabei: {0}. Aber {1:list} ist im Spiel."),
    ("Two things do not fit together: this version leaves out {0}, but {1:list} are in the game.", "Zwei Dinge passen nicht zusammen: Das ist in dieser Version nicht dabei: {0}. Aber {1:list} sind im Spiel."),
    ("Your game has changed since this page was opened, so I did not start. Read it once more, and press the button again if it is right.",
     "Dein Spiel hat sich geändert, seit diese Seite geöffnet wurde, also habe ich noch nicht angefangen. Lies es noch einmal durch und drücke wieder auf den Knopf, wenn alles stimmt."),
    ("I told you that {0:list} is out, but the plan of your game still has it.", "Ich habe dir gesagt, dass {0:list} nicht mehr dabei ist, aber im Plan deines Spiels steht es noch."),
    ("I told you that {0:list} are out, but the plan of your game still has them.", "Ich habe dir gesagt, dass {0:list} nicht mehr dabei sind, aber im Plan deines Spiels stehen sie noch."),
    ("I also took {0:list} out of the plan, because I had told you that this is out. If you want it back, just say so.", "Ich habe auch {0:list} aus dem Plan genommen, weil ich dir gesagt hatte, dass das nicht mehr dabei ist. Wenn du es zurückhaben willst, sag es einfach."),
    ("I also took {0:list} out of the plan, because I had told you that they are out. If you want them back, just say so.", "Ich habe auch {0:list} aus dem Plan genommen, weil ich dir gesagt hatte, dass sie nicht mehr dabei sind. Wenn du sie zurückhaben willst, sag es einfach."),
    ("Shall I take it out?", "Soll ich es herausnehmen?"), ("Shall I take them out?", "Soll ich sie herausnehmen?"),
    ("Two lines in the plan of your game still do not fit together. I'd go by what is in the list of places and in the list of features, because the game is built from those.",
     "Zwei Zeilen im Plan deines Spiels passen noch nicht zusammen. Ich würde mich an die Liste der Orte und an die Liste dessen halten, was es kann, denn daraus wird das Spiel gebaut."),
    # what DEX decided for a kind of game
    ("I decided this, and a word from you changes it: ", "Das habe ich entschieden, und ein Wort von dir ändert es: "),
    ("There is one round in each place, and each one is a bit harder than the one before.", "An jedem Ort gibt es eine Runde, und jede ist etwas schwerer als die davor."),
    ("Whoever is hit simply falls, without blood, and you start again after a few seconds.", "Wer getroffen wird, fällt einfach um, ohne Blut, und du fängst nach ein paar Sekunden neu an."),
    ("There is one battle in each place, and each has a goal of its own.", "An jedem Ort gibt es eine Schlacht, und jede hat ein eigenes Ziel."),
    ("You give the orders, and your people defend themselves without being told.", "Du gibst die Befehle, und deine Leute wehren sich von selbst."),
    ("There is one main task, with two or three smaller ones on the side.", "Es gibt eine große Aufgabe und nebenbei zwei oder drei kleinere."),
    ("When you fall, you start again near by and keep what you have.", "Wenn du fällst, fängst du in der Nähe wieder an und behältst, was du hast."),
    ("When it goes wrong, you start again at the last safe place.", "Wenn es schiefgeht, fängst du am letzten sicheren Ort wieder an."), ("The game remembers your best result.", "Das Spiel merkt sich dein bestes Ergebnis."),
    ("When something catches you, you start again at the last safe spot.", "Wenn dich etwas erwischt, fängst du an der letzten sicheren Stelle wieder an."),
    ("Each place has a few short stretches that slowly get harder.", "Jeder Ort hat ein paar kurze Strecken, die langsam schwerer werden."),
    ("You drive three laps against five others.", "Du fährst drei Runden gegen fünf andere."), ("The game remembers your best times.", "Das Spiel merkt sich deine besten Zeiten."),
    ("The computer plays against you in three strengths and starts in the middle.", "Der Computer spielt gegen dich, in drei Stärken, und fängt mit der mittleren an."),
    ("The computer plays in three strengths, easy, middle and strong, and starts in the middle.", "Der Computer spielt in drei Stärken, leicht, mittel und stark, und fängt mit der mittleren an."),
    ("There is no clock, and you can take a move back.", "Es gibt keine Uhr, und du kannst einen Zug zurücknehmen."), ("There is no clock, so you can think as long as you like.", "Es gibt keine Uhr, du kannst überlegen, so lange du willst."),
    ("It is all play money: you start with 1000 chips, and new ones are free.", "Es ist alles Spielgeld: Du fängst mit 1000 Chips an, und neue sind umsonst."), ("Nobody hurries you at the tables.", "An den Tischen drängt dich niemand."),
    # at the finished table (table_game.py)
    ("A round takes about {0} minutes, and there is no clock.", "Eine Runde dauert etwa {0} Minuten, und es gibt keine Uhr."), ("A round takes about {0} minutes, and nobody hurries you.", "Eine Runde dauert etwa {0} Minuten, und niemand drängt dich."),
    ("The table stands in a warm room, with a lamp above it.", "Der Tisch steht in einem warmen Zimmer, mit einer Lampe darüber."),
    ("One game at one table: against people the computer plays, or two of you who take turns at this PC.", "Ein Spiel an einem Tisch: gegen Leute, die der Computer spielt, oder zu zweit abwechselnd an diesem PC."),
    ("One game at one table, with your cards in your hand: against people the computer plays, or two of you who take turns at this PC.",
     "Ein Spiel an einem Tisch, mit deinen Karten in der Hand: gegen Leute, die der Computer spielt, oder zu zweit abwechselnd an diesem PC."),
    ("One hall with two or three games in it, by their real rules and with their true odds, and only play money.", "Eine Halle mit zwei oder drei Spielen darin, nach ihren echten Regeln und mit ihren wahren Chancen, und nur Spielgeld."),
    ("Two of you can take turns at one PC, and the computer plays the others.", "Ihr könnt euch zu zweit an einem PC abwechseln, und die anderen spielt der Computer."),
    ("When you leave in the middle of a round, it goes on the next time.", "Wenn du mitten in einer Runde aufhörst, geht sie beim nächsten Mal weiter."),
    ("Playing for real money is never part of my games.", "Um echtes Geld geht es in meinen Spielen nie."),
    ("It is all play money: new chips are free, and nothing can be bought or paid out.", "Es ist alles Spielgeld: Neue Chips sind umsonst, und nichts kann gekauft oder ausgezahlt werden."),
    # what a build has found out about the rules and the menus (game_tests.py, table_proof.py, dead_buttons.py, hud_info.py)
    ("The game checks its own rules, and something did not pass at first. Now all {0} checks do.", "Das Spiel prüft seine Regeln selbst, und am Anfang stimmte etwas nicht. Jetzt sind alle {0} Prüfungen bestanden."),
    ("The game checks its own rules, and {0} things did not pass at first. Now all {1} checks do.", "Das Spiel prüft seine Regeln selbst, und am Anfang stimmten {0} Dinge nicht. Jetzt sind alle {1} Prüfungen bestanden."),
    ("The game checks its own rules. That did not pass at first, and now it does.", "Das Spiel prüft seine Regeln selbst. Am Anfang stimmte das nicht, und jetzt stimmt es."),
    ("\"Rules\" is a page of its own now. You open it from the start page and from the pause.", "\"Regeln\" ist jetzt eine eigene Seite. Du öffnest sie auf der Startseite und in der Pause."),
    ("\"How to play\" is a page of its own now. You open it from the start page and from the pause.", "\"So geht es\" ist jetzt eine eigene Seite. Du öffnest sie auf der Startseite und in der Pause."),
    ("\"The story so far\" is a page of its own now. You open it from the start page and from the pause.", "\"Was bisher geschah\" ist jetzt eine eigene Seite. Du öffnest sie auf der Startseite und in der Pause."),
    ("There are about ten puzzles to start with, and they slowly get harder.", "Zum Anfang gibt es etwa zehn Rätsel, und sie werden langsam schwerer."), ("You can take back every step, and nobody can lose.", "Du kannst jeden Schritt zurücknehmen, und niemand kann verlieren."),
    ("It has five short chapters, and nobody can lose.", "Es hat fünf kurze Kapitel, und niemand kann verlieren."), ("What the others say, you read in short lines.", "Was die anderen sagen, liest du in kurzen Zeilen."),
    ("It lasts one year with a goal, and after that you can play on.", "Es dauert ein Jahr mit einem Ziel, und danach kannst du weiterspielen."), ("A day takes about ten minutes, and nobody can lose.", "Ein Tag dauert etwa zehn Minuten, und niemand kann verlieren."),
    ("You start small, with enough money for the first buildings.", "Du fängst klein an, mit genug Geld für die ersten Gebäude."), ("When the money is gone, it slowly comes back, so nobody gets stuck.", "Wenn das Geld weg ist, kommt es langsam zurück, so bleibt niemand stecken."),
    ("It is a complete first chapter in up to three places, not a story of many hours.", "Es ist ein vollständiges erstes Kapitel an bis zu drei Orten, keine Geschichte von vielen Stunden."),
    ("It happens outdoors or in one open hall, because rooms with doors are not possible yet.", "Es spielt draußen oder in einer offenen Halle, weil Räume mit Türen noch nicht gehen."),
    ("A real jump and run is not possible yet, because nobody can jump in my games.", "Ein echtes Jump and Run geht noch nicht, weil in meinen Spielen niemand springen kann."),
    ("I'd make it about running and dodging in the same places.", "Ich würde daraus ein Spiel ums Rennen und Ausweichen an denselben Orten machen."),
    ("There are up to three tracks, and they are flat, without bridges or hills.", "Es gibt bis zu drei Rennstrecken, und sie sind flach, ohne Brücken und Hügel."),
    ("I write the rules of every board game anew, so one game at one table is what I can do well.", "Ich schreibe die Regeln jedes Brettspiels neu, also kann ich ein Spiel an einem Tisch gut machen."),
    ("Card games are new for me, so I'd keep this one small: one table, one game against the computer, and your cards lie open in front of you.",
     "Kartenspiele sind neu für mich, also würde ich es klein halten: ein Tisch, ein Spiel gegen den Computer, und deine Karten liegen offen vor dir."),
    ("One table and one game against the computer. Your cards lie open in front of you, because holding them in your hand is not possible yet.",
     "Ein Tisch und ein Spiel gegen den Computer. Deine Karten liegen offen vor dir, weil man sie noch nicht in der Hand halten kann."),
    ("Casino games are new for me, so I'd keep it small: one hall with a few games in it, and only play money.", "Casinospiele sind neu für mich, also würde ich es klein halten: eine Halle mit ein paar Spielen darin, und nur Spielgeld."),
    ("One hall with a few games in it, for play money only.", "Eine Halle mit ein paar Spielen darin, nur um Spielgeld."), ("It starts with about ten puzzles, not with hundreds.", "Es fängt mit etwa zehn Rätseln an, nicht mit Hunderten."),
    ("It is a quiet walk or flight with short texts to read.", "Es ist ein ruhiger Spaziergang oder Flug mit kurzen Texten zum Lesen."), ("There is one farm with one field, a few crops and a market.", "Es gibt einen Bauernhof mit einem Feld, ein paar Pflanzen und einem Markt."),
    ("There are a few kinds of buildings on one piece of land, not a whole country.", "Es gibt ein paar Arten von Gebäuden auf einem Stück Land, kein ganzes Land."),
    ("An online world with many players is not possible yet.", "Eine Online-Welt mit vielen Spielern geht noch nicht."),
    ("I have no way of my own for this sport yet. The nearest is a race: one track, others beside you, and the best time counts.", "Für diesen Sport habe ich noch keinen eigenen Weg. Am nächsten kommt ein Rennen: eine Strecke, andere neben dir, und die beste Zeit zählt."),
    ("I have no way of my own for this sport yet. The nearest is a puzzle game: one small task after another, each a little harder than the one before.",
     "Für diesen Sport habe ich noch keinen eigenen Weg. Am nächsten kommt ein Rätselspiel: eine kleine Aufgabe nach der anderen, jede etwas schwerer als die davor."),
    ("I have no way of my own for sports yet. The nearest is an action game: one field, two sides and quick rounds.", "Für Sport habe ich noch keinen eigenen Weg. Am nächsten kommt ein Actionspiel: ein Feld, zwei Seiten und schnelle Runden."),
    ("A quiz comes closest to a puzzle game for me: one question after another, and they slowly get harder.", "Ein Quiz kommt bei mir einem Rätselspiel am nächsten: eine Frage nach der anderen, und sie werden langsam schwerer."),
    ("A music game comes closest to a puzzle game for me: short rounds, in which you press the right key at the right moment.", "Ein Musikspiel kommt bei mir einem Rätselspiel am nächsten: kurze Runden, in denen du im richtigen Augenblick die richtige Taste drückst."),
    # what is still open
    ("The rules are not written down yet: ", "Die Regeln stehen noch nicht da: "), ("The rules of {0} do not say ", "Die Regeln von {0} sagen noch nicht, "), ("how it begins", "wie es anfängt"), ("what you do when it is your turn", "was du tust, wenn du dran bist"),
    ("what is allowed", "was erlaubt ist"), ("when it is over and who has won", "wann es vorbei ist und wer gewonnen hat"), ("what happens when nobody wins", "was passiert, wenn niemand gewinnt"),
    (" and what you do when it is your turn", " und was du tust, wenn du dran bist"), (" and what is allowed", " und was erlaubt ist"), (" and when it is over and who has won", " und wann es vorbei ist und wer gewonnen hat"),
    (" and what happens when nobody wins", " und was passiert, wenn niemand gewinnt"),
    ("{0:name} are not written down yet: what each one is called and what is new in it.", "{0:name} stehen noch nicht da: wie sie heißen und was in ihnen neu ist."),
    ("Nobody knows yet what the story is about.", "Noch weiß niemand, worum es in der Geschichte geht."), ("It is not decided yet how the story ends.", "Noch steht nicht fest, wie die Geschichte endet."),
    ("It is not decided yet what you start with and what the games pay.", "Noch steht nicht fest, womit du anfängst und was die Spiele auszahlen."), ("It is not decided yet what things cost and what they bring in.", "Noch steht nicht fest, was die Dinge kosten und was sie einbringen."),
    ("It is not decided yet how strong the computer plays.", "Noch steht nicht fest, wie stark der Computer spielt."), ("Nothing says yet that it is for play money only.", "Noch steht nirgends, dass es nur um Spielgeld geht."),
    ("The game has no name yet.", "Das Spiel hat noch keinen Namen."), ("The game in one line is missing.", "Das Spiel in einem Satz fehlt noch."), ("The short description of the game is missing.", "Die kurze Beschreibung des Spiels fehlt noch."),
    ("How the camera looks at the game is not decided.", "Noch steht nicht fest, von wo man auf das Spiel schaut."), ("How the player wins is not decided.", "Noch steht nicht fest, wie man gewinnt."),
    ("It is not decided whether there is a goal, or whether it goes on for ever.", "Noch steht nicht fest, ob es ein Ziel gibt oder ob es immer weitergeht."), ("How the player loses is not decided.", "Noch steht nicht fest, wie man verliert."),
    ("There is no map or place yet.", "Es gibt noch keinen Ort."), ("No map says what the player has to do there.", "Noch sagt kein Ort, was man dort tun soll."), ("The kind of music is not decided.", "Noch steht nicht fest, welche Musik es gibt."),
    (": at least {0} needed, {1} so far.", ": mindestens {0}, bisher {1}."), ("The steps the player does over and over, in order", "Was man im Spiel immer wieder tut"), ("What each key or button does", "Was jede Taste tut"),
    ("Who and what is in the game", "Wer und was im Spiel vorkommt"), ("Things the game can do", "Was das Spiel kann"), ("What is shown on screen while playing", "Was man beim Spielen auf dem Bildschirm sieht"),
    # trouble
    ("The AI gave me a muddled answer. Nothing is lost, let's try that again.", "Die KI hat mir eine wirre Antwort gegeben. Nichts ist verloren, versuchen wir es noch einmal."),
    ("The AI took too long to answer. Nothing is lost, let's try again.", "Die KI hat zu lange gebraucht. Nichts ist verloren, versuchen wir es noch einmal."), ("I couldn't reach the AI. Nothing is lost, let's try again.", "Ich konnte die KI nicht erreichen. Nichts ist verloren, versuchen wir es noch einmal."),
    ("Something went wrong inside DEX. Nothing is lost, let's try again.", "In DEX ist etwas schiefgegangen. Nichts ist verloren, versuchen wir es noch einmal."),
    ("The AI is very busy right now. Nothing is lost. Give it a minute and try again.", "Die KI hat gerade sehr viel zu tun. Nichts ist verloren. Warte eine Minute und versuch es noch einmal."),
    ("Your Claude plan has reached its limit for now{0}.", "Dein Claude-Plan ist für den Moment am Ende{0}."), ("Nothing is lost.", "Nichts ist verloren."), ("DEX was restarted while I was thinking.", "DEX wurde neu gestartet, während ich nachgedacht habe."),
    # the big button
    ("Writing the game runs on your Claude plan and costs nothing extra.", "Das Schreiben des Spiels läuft über deinen Claude-Plan und kostet nichts extra."),
    ("Writing the change runs on your Claude plan and costs nothing extra.", "Das Schreiben der Änderung läuft über deinen Claude-Plan und kostet nichts extra."),
    ("Writing the rest of the game runs on your Claude plan and costs nothing extra.", "Das Schreiben des restlichen Spiels läuft über deinen Claude-Plan und kostet nichts extra."),
    ("The AI that writes {0} is free, but weaker at it than Claude, so it may come out simpler.", "Die KI, die das schreibt, ist kostenlos, aber darin schwächer als Claude. Es kann also einfacher werden."),
    ("Writing {0} costs about {1} to {2}. This amount covers that and testing and the trailer's music.", "Das Schreiben kostet etwa {1} bis {2}. Dieser Betrag deckt das ab, dazu das Testen und die Musik des Trailers."),
    ("Writing {0} costs about {1} to {2}. This amount covers that and testing.", "Das Schreiben kostet etwa {1} bis {2}. Dieser Betrag deckt das ab, dazu das Testen."),
    ("This amount is only for testing.", "Dieser Betrag ist nur für das Testen."), ("This amount is only for testing and the trailer's music.", "Dieser Betrag ist nur für das Testen und die Musik des Trailers."),
    ("This amount is only for planning, testing.", "Dieser Betrag ist nur für das Planen und das Testen."), ("This amount is only for planning, testing and the trailer's music.", "Dieser Betrag ist nur für das Planen, das Testen und die Musik des Trailers."),
    ("With extra usage switched on, Claude can charge you for one answer more when your plan runs out.", "Ist bei Claude Zusatznutzung eingeschaltet, kann Claude dir noch eine Antwort berechnen, wenn dein Plan zu Ende geht."),
    ("If the plan runs out in the middle of an answer and you switched on extra usage in your Claude account, Claude charges you there for that answer.", "Geht der Plan mitten in einer Antwort zu Ende und du hast in deinem Claude-Konto Zusatznutzung eingeschaltet, berechnet Claude dir dort diese Antwort."),
    ("After it I wait until your plan has room again.", "Danach warte ich, bis dein Plan wieder Platz hat."), ("Apart from that I never spend more than this amount.", "Davon abgesehen gebe ich nie mehr als diesen Betrag aus."),
    ("I never spend more than this amount.", "Mehr als diesen Betrag gebe ich nie aus."),
    ("If it runs out first, I finish what works and you can have the rest built after that.", "Ist er vorher aufgebraucht, mache ich fertig, was läuft, und du kannst den Rest danach bauen lassen."),
    (" Your plan is at its limit and works again at about {0}, so I begin as soon as it has room again.", " Dein Plan ist gerade am Limit und geht etwa um {0} wieder, also fange ich dann an."),
    (" Your plan is at its limit{0}, so I begin as soon as it has room again.", " Dein Plan ist gerade am Limit{0}, also fange ich an, sobald er wieder Platz hat."),
    ("^on your Claude plan, nothing extra$", "über deinen Claude-Plan, ohne Aufpreis"), ("^free, but weaker at writing games$", "kostenlos, aber schwächer beim Spieleschreiben"), ("^costs money$", "kostet Geld"),
    ("^about {0} to {1} for a game this size$", "etwa {0} bis {1} für ein Spiel dieser Größe"), ("^about {0} to {1} for this change$", "etwa {0} bis {1} für diese Änderung"),
    ("I won't ask you anything until it's finished.", "Bis es fertig ist, frage ich dich nichts mehr."),
    # the first messages of a build, and what stops it
    ("I'm on it. You don't have to do anything now. ", "Ich fange an. Du musst jetzt nichts mehr tun. "),
    ("A whole game usually takes a few hours. ", "Ein ganzes Spiel dauert meistens ein paar Stunden. "),
    ("I'll show you here how it's coming along. You can close this page and come back any time, but leave the DEX PC on.",
     "Hier zeige ich dir, wie es vorangeht. Du kannst die Seite schließen und jederzeit wiederkommen, aber lass den PC mit DEX an."),
    ("I found models for {0:list}.", "Ich habe Modelle gefunden für: {0:list}."), ("I found models for your game.", "Ich habe Modelle für dein Spiel gefunden."),
    ("For {0:list} there is no ready model, so the nearest thing I have stands in, or the game does without it.",
     "Kein fertiges Modell habe ich dafür: {0:list}. Da springt das ähnlichste ein, oder das Spiel kommt ohne aus."),
    ("There is no realistic model for {0:list} yet, so you get a simpler one.", "Noch kein realistisches Modell habe ich dafür: {0:list}. Du bekommst ein einfacheres."),
    ("I found no sounds for this game, so it stays silent for now.", "Ich habe keine Klänge für dieses Spiel gefunden, also bleibt es vorerst still."),
    ("I couldn't design the screen for playing yet: no AI answered, and I wasn't sure what your lines about it mean. The game will show nothing there until you ask me for it, "
     "for example with: show the goal at the top left.",
     "Den Bildschirm beim Spielen konnte ich noch nicht gestalten: Keine KI hat geantwortet, und ich war nicht sicher, was deine Zeilen dazu bedeuten. Dort steht also nichts, "
     "bis du mich darum bittest, zum Beispiel mit: Zeig oben links das Ziel."),
    ("Paused. Everything that was finished is safe.", "Angehalten. Alles, was fertig war, ist sicher."),
    ("I've paused the build. Everything that was finished is safe. Press Keep building and I'll go on from here.",
     "Ich habe den Bau angehalten. Alles, was fertig war, ist sicher. Drück auf Weiterbauen, dann mache ich hier weiter."),
    ("Your Claude plan needs a break until about {0}. I go on by myself then.", "Dein Claude-Plan braucht eine Pause bis etwa {0}. Danach mache ich von selbst weiter."),
    ("Your Claude plan has reached its limit for now. I look every {0} minutes and go on by myself.",
     "Dein Claude-Plan ist gerade am Limit. Ich sehe alle {0} Minuten nach und mache von selbst weiter."),
    ("Your Claude plan needs a new sign-in, so I've paused the build. Everything that was finished is safe. On the DEX PC, open a terminal and run: claude auth login. "
     "Then press Keep building and I'll go on from here.",
     "Dein Claude-Plan muss neu angemeldet werden, deshalb habe ich den Bau angehalten. Alles, was fertig war, ist sicher. Öffne auf dem PC mit DEX ein Terminal und "
     "gib ein: claude auth login. Drück danach auf Weiterbauen, dann mache ich hier weiter."),
    # while a change is made, and the last words after it
    ("I know what to do: ", "Ich weiß, was zu tun ist: "), ("^Part {0} of {1} is written: {2}.", "Teil {0} von {1} ist geschrieben: {2}."), ("^The change is written.", "Die Änderung ist geschrieben."),
    ("This is how the game looks now.", "So sieht das Spiel jetzt aus."), ("^This is how it looks after the repair.$", "So sieht es nach der Reparatur aus."), ("^This is how it looks now.$", "So sieht es jetzt aus."),
    ("I found new models for {0:list}.", "Ich habe neue Modelle gefunden für: {0:list}."),
    ("The flags in the game show made-up signs, no real country. Name a country in the chat when you want its flag.",
     "Die Flaggen im Spiel zeigen erfundene Zeichen, kein echtes Land. Nenn mir hier ein Land, wenn du seine Flagge willst."),
    ("One thing will be missing on the screen: ", "Eines wird auf dem Bildschirm fehlen: "), ("Some things will be missing on the screen: ", "Ein paar Dinge werden auf dem Bildschirm fehlen: "),
    ("One thing is missing on the screen: ", "Eines fehlt auf dem Bildschirm: "), ("Some things are missing on the screen: ", "Ein paar Dinge fehlen auf dem Bildschirm: "),
    ("The rest of the change goes on.", "Der Rest der Änderung geht weiter."),
    ("The picture stays as it is, because this happens while you play. I noted it, and your game will do it.",
     "Das Bild bleibt, wie es ist, weil das erst beim Spielen passiert. Ich habe es mir notiert, und dein Spiel macht es so."),
    ("Jev, the test player, has played your game.", "Jev, der Testspieler, hat dein Spiel gespielt."), ("Jev, the test player, in the middle of playing it.", "Jev, der Testspieler, mitten im Spiel."),
    ("{0} things already work well.", "{0} Dinge laufen schon gut."), ("1 thing needs fixing.", "Eines muss noch repariert werden."), ("{0} things need fixing.", "{0} Dinge müssen noch repariert werden."),
    ("Nothing serious needs fixing.", "Es ist nichts Ernstes zu reparieren."), ("Your change broke nothing.", "Deine Änderung hat nichts kaputt gemacht."),
    ("^I'm fixing this now:", "Das repariere ich jetzt:"), ("^That is fixed.", "Das ist repariert."), ("^That is still there.", "Das ist noch da."),
    ("^The test could not show whether that is fixed.", "Der Test konnte nicht zeigen, ob das repariert ist."),
    ("This has taken long enough. I'll test, film and pack what is finished now.", "Das hat lange genug gedauert. Ich teste, filme und packe jetzt, was fertig ist."),
    ("^The fly-through over your game world$", "Der Rundflug über deine Spielwelt"), ("^The trailer$", "Der Trailer"),
    ("^The change is in.", "Die Änderung ist drin."), ("^Most of the change is in, but not this: ", "Das meiste der Änderung ist drin, aber das nicht: "),
    ("^I couldn't get this change to work, so your game is as it was before.", "Diese Änderung habe ich nicht hinbekommen, also ist dein Spiel so, wie es vorher war."),
    ("^I made the change, but it isn't right yet: ", "Ich habe die Änderung gemacht, aber sie stimmt noch nicht ganz: "),
    ("I repaired something after the first test, and nobody could see whether it is right now: ", "Nach dem ersten Test habe ich etwas repariert, und niemand konnte sehen, ob es jetzt stimmt: "),
    ("Please have a look at that yourself.", "Sieh es dir bitte selbst an."), ("If it is still wrong, press Try to fix it.", "Wenn es noch nicht stimmt, drück auf: Versuchen, es zu reparieren."),
    ("^I've made the change, but it has a big problem: ", "Ich habe die Änderung gemacht, aber es gibt einen großen Fehler: "),
    ("One older problem is still there; it is listed below. Press Try to fix it and I'll work on it.",
     "Ein älterer Fehler ist noch da; er steht unten. Drück auf: Versuchen, es zu reparieren. Dann kümmere ich mich darum."),
    ("Some older problems are still there; they are listed below. Press Try to fix it and I'll work on them.",
     "Ein paar ältere Fehler sind noch da; sie stehen unten. Drück auf: Versuchen, es zu reparieren. Dann kümmere ich mich darum."),
    ("Press Try to fix it if you want me to work on that.", "Drück auf: Versuchen, es zu reparieren, wenn ich daran arbeiten soll."),
    ("This file is for you alone, not yet for friends: models and pictures that were bought lie open in it.",
     "Diese Datei ist nur für dich, noch nicht für Freunde: Gekaufte Modelle und Bilder liegen offen darin."),
    ("Before you sell this game, please check ", "Bevor du dieses Spiel verkaufst, kläre bitte das: "),
    ("one list says it is free of any duty, other places do not agree", "eine Liste sagt, dass man es frei benutzen darf, andere Stellen sagen etwas anderes"),
    ("nobody wrote down what its licence allows", "niemand hat aufgeschrieben, was seine Lizenz erlaubt"),
    ("its licence wants the maker named, and nobody wrote down who that is", "seine Lizenz will, dass der Name des Machers genannt wird, und niemand hat ihn aufgeschrieben"),
    ("what is written down about the licence does not allow selling", "nach dem, was über die Lizenz aufgeschrieben ist, darf man es nicht verkaufen"),
    ("an AI made this in a free preview, and nobody has checked whether such things may be sold", "eine KI hat das in einer kostenlosen Vorschau gemacht, und niemand hat geprüft, ob man so etwas verkaufen darf"),
    ("I couldn't read who made this and what its licence allows", "ich konnte nicht lesen, wer das gemacht hat und was die Lizenz erlaubt"),
    ("; and the rest of the list in the report", "; und der Rest der Liste steht im Bericht"),
    ("^\"{0}\" didn't work, even in a smaller version. I left it out so the rest of the game stays in one piece.",
     "„{0}“ hat nicht geklappt, auch nicht kleiner. Ich habe es weggelassen, damit der Rest des Spiels heil bleibt."),
    ("^{0} is ready to play.", "{0} ist fertig, du kannst es spielen."), ("^You can play {0}, but it isn't complete yet.", "Du kannst {0} spielen, aber es ist noch nicht vollständig."),
    ("^I've built {0}, but it has a big problem: ", "Ich habe {0} gebaut, aber es gibt einen großen Fehler: "),
    ("^{0} is built and it runs, but the test couldn't prove that everything in it works.", "{0} ist gebaut und läuft, aber der Test konnte nicht zeigen, dass alles darin funktioniert."),
    ("And this isn't right yet: ", "Und das stimmt noch nicht: "), ("And it has a big problem: ", "Und es gibt einen großen Fehler: "),
    ("^I made the change, but I can't say whether it works.", "Ich habe die Änderung gemacht, kann aber nicht sagen, ob sie funktioniert."),
    ("I repaired {0} things after the first test, and nobody could see whether they are right now. The biggest one: ",
     "Nach dem ersten Test habe ich {0} Dinge repariert, und niemand konnte sehen, ob sie jetzt stimmen. Das größte: "),
    ("^This short message never comes: ", "Diese kurze Meldung kommt nie: "), ("^These short messages never come: ", "Diese kurzen Meldungen kommen nie: "),
    # what comes from the shelf and what goes there
    ("This was ready from earlier work, and your game uses it now: {0:systems}. Nobody had to write that again.",
     "Das war aus früherer Arbeit schon fertig, und dein Spiel benutzt es jetzt: {0:systems}. Das musste niemand noch einmal schreiben."),
    ("I kept these parts of the game for your next games, so nobody has to write them again: {0:systems}.",
     "Diese Teile des Spiels habe ich für deine nächsten Spiele aufgehoben, damit sie niemand noch einmal schreiben muss: {0:systems}."),
    ("^Trying out what is ready from earlier work$", "Ich probiere aus, was aus früherer Arbeit schon fertig ist"),
    ("^Tidying up a piece that your next games can use too$", "Ich räume ein Stück auf, das auch deine nächsten Spiele brauchen können"),
    ("^Keeping something for your next games: {0}$", "Ich hebe etwas für deine nächsten Spiele auf: {0}"),
    # labels inside the page
    ("^You win: ", "Du gewinnst: "), ("^You lose: ", "Du verlierst: "), ("^Camera: ", "Kamera: "), ("^Feels like: ", "Fühlt sich an wie: "), ("^A round, part {0}: ", "Eine Runde, Teil {0}: "), ("^First minute, step {0}: ", "Erste Minute, Schritt {0}: "),
    ("^Lives there: ", "Lebt dort: "), (" Your goal: ", " Dein Ziel: "), (" Light and weather: ", " Licht und Wetter: "), ("^Menu: ", "Menü: "), ("^You asked for: ", "Du wolltest: "), (" Looks like: ", " Sieht aus wie: "), (" Reacts: ", " Reagiert: "),
    (" (if there is time)", " (wenn Zeit bleibt)"), (" ({0} of them): ", " ({0} davon): "), ("^Kind of look: ", "Art des Aussehens: "),
    ("^Kind of look: realistic$", "Art des Aussehens: realistisch"), ("^Kind of look: low poly, clean and simple$", "Art des Aussehens: Low Poly, klar und einfach"),
    ("^Kind of look: realistic sky, water and light with simpler models$", "Art des Aussehens: Himmel, Wasser und Licht realistisch, die Modelle einfacher"), ("^Style: ", "Stil: "), ("^Mood: ", "Stimmung: "), ("^Light: ", "Licht: "), ("^Colours: ", "Farben: "), ("^Pictures you like: ", "Bilder, die dir gefallen: "),
    ("^Music: ", "Musik: "), ("^Sounds: ", "Klänge: "), ("^Music for the trailer: ", "Musik für den Trailer: "), ("^Opens with: ", "Fängt an mit: "), ("^Ends with: ", "Endet mit: "), ("^Fly-through: ", "Rundflug: "),
    ("^Made with: {0}, a tool for making games", "Gebaut mit: {0}, einem Werkzeug zum Spielemachen"), ("Runs on: a Windows PC, with mouse and keyboard", "Läuft auf: einem Windows-PC, mit Maus und Tastatur"),
    ("Nobody can lose this game.", "In diesem Spiel kann niemand verlieren."), ("^You decided: ", "Du hast entschieden: "), ("^DEX decided: ", "DEX hat entschieden: "),
    ("^What happens: ", "Was passiert: "), ("^How it ends: ", "Wie es endet: "), ("^How hard it is: ", "Wie schwer es ist: "),
    ("^realistic sky, water and light with simpler models$", "Himmel, Wasser und Licht realistisch, die Modelle einfacher"), ("^One player$", "Ein Spieler"),
    ("^Seen from above at an angle$", "Schräg von oben gesehen"), ("^Seen straight from above$", "Genau von oben gesehen"), ("^Seen from the side$", "Von der Seite gesehen"), ("^Seen from close behind$", "Von dicht dahinter gesehen"),
    ("^Seen from high above, like a strategy game$", "Von weit oben gesehen, wie in einem Strategiespiel"), ("^Seen through your own eyes$", "Mit eigenen Augen gesehen"), ("^More than one point of view$", "Mehr als ein Blickwinkel"),
    ("^Its own kind of view$", "Ein eigener Blickwinkel"),
)


def _of_names(text: str, names: dict[str, str]) -> str:
    """Several names in one sentence: "jumping, fishing and sailing"."""
    for name in sorted(names, key=len, reverse=True):       # "swimming and diving" is one of them
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", lambda _found, name=name: names[name], text, flags=re.I)
    return _listed(text)


def _of_systems(text: str) -> str:
    """What `shelf_use.told` says, in German: "den Weg finden (8.509 Zeilen) und 2 kleinere Teile"."""
    text = re.sub(r"\((\d[\d,]*) (line|lines)\)", lambda found: f"({found[1].replace(',', '.')} {'Zeile' if found[2] == 'line' else 'Zeilen'})", _listed(text))
    return re.sub(r"\ba smaller piece\b", "ein kleineres Teil", re.sub(r"\b(\d+) smaller pieces\b", r"\1 kleinere Teile", text))


def _listed(text: str) -> str:
    return re.sub(r" and (\d+) more\b", r" und \1 weitere", text).replace(" and ", " und ")


@functools.lru_cache(maxsize=1)
def _table() -> tuple[tuple[str, re.Pattern, str], ...]:
    """(words that must be there, what is looked for, what is said instead), the longest first."""
    any_name = "|".join(sorted(map(re.escape, _NAMES), key=len, reverse=True))
    out = []
    for says, german in sorted(_SAYS, key=lambda pair: len(pair[0]), reverse=True):
        inner = says.strip("^$")
        parts = re.split(r"(\{\d(?::\w+)?\})", inner)
        find = "".join(rf"(?P<h{part[1]}>{any_name})" if part.endswith(":name}") else rf"(?P<h{part[1]}>[^\n]+?)" if re.fullmatch(r"\{\d(?::\w+)?\}", part) else re.escape(part) for part in parts)
        find = ("^" if says.startswith("^") else "") + find + ("$" if says.endswith("$") else "")
        solid = max((part for part in parts if not part.startswith("{")), key=len)
        out.append((solid, re.compile(find, re.M), german))
    return tuple(out)


def language(session: dict) -> str | None:
    """The language of a talk when DEX has its own words in it: what they write counts, and the AI's answers when that is too short to tell."""
    messages = session.get("messages") or []
    theirs = " \n".join(str(message.get("text") or "") for message in messages if message.get("role") == "user" and message.get("text") not in _NAMES)
    found = cast_languages.language_of(theirs)
    if not found and len(re.findall(r"\w+", theirs)) < 12:
        said = [str(message.get("text") or "") for message in messages if message.get("role") == "assistant" and not message.get("topic")]
        found = cast_languages.language_of(" \n".join(said[1:4]))       # not the greeting
    return found if found in SPOKEN else None


@functools.lru_cache(maxsize=4096)
def say(text: str, spoken: str | None) -> str:
    """One text of DEX in their language. What the AI or they themselves wrote in it stays as it is."""
    if spoken not in SPOKEN or not text or not text.strip():
        return text
    if whole := _NAMES.get(text.strip()):
        return whole

    def instead(found: re.Match, german: str) -> str:
        out = german
        for hole in re.findall(r"\{\d(?::\w+)?\}", german):
            value = found[f"h{hole[1]}"]
            out = out.replace(hole, _NAMES.get(value, value) if hole.endswith(":name}") else _of_names(value, _NAMES) if hole.endswith(":names}") else _listed(value) if hole.endswith(":list}") else _of_systems(value) if hole.endswith(":systems}") else value)
        return out

    for solid, find, german in _table():
        if solid in text:
            text = find.sub(lambda found, german=german: instead(found, german), text)
    return re.sub(r"(?m)^(- |(?:Du hast|DEX hat) entschieden: |)([^:\n?]{3,60})(?=: )", lambda found: found[1] + _NAMES.get(found[2], found[2]), text)


_NOTE = re.compile(r" \((?=(?:[^()]* ){2})([a-z][a-z ,;:'-]*)\)")


def _without_notes(line: str) -> str:
    """A sound or an animal in their language without the English words behind it, which only the search needs."""
    def note(found: re.Match) -> str:
        words = set(re.findall(r"[a-z]+", found[1]))
        theirs = words & {"der", "die", "das", "den", "dem", "und", "oder", "mit", "bei", "beim", "im", "am", "auf", "aus", "von", "zu", "zum", "zur", "ein", "eine", "wie", "nur", "nicht", "nach", "wenn", "sehr", "etwa"}
        return found[0] if theirs or not set(cast_languages.translated(found[1], "de").split()) <= words else ""

    return _NOTE.sub(note, line)


def heard(text: str, spoken: str | None) -> str:
    """A button they pressed, in the words DEX knows. Anything else stays what they wrote."""
    return _back().get(text.strip().lower(), text) if spoken in SPOKEN else text


@functools.lru_cache(maxsize=1)
def _back() -> dict[str, str]:
    return {german.lower(): name for name, german in _NAMES.items()}


def shown(view: dict, spoken: str | None) -> dict:
    """The whole page in their language. While the game is built and after that the page speaks English as before."""
    if spoken not in SPOKEN:
        return view

    def texts(row: Any, *keys: str) -> Any:
        return {**row, **{key: say(row[key], spoken) for key in keys if isinstance(row.get(key), str)}} if isinstance(row, dict) else row

    def message(row: dict) -> dict:
        out = texts(row, "text") if row.get("role") == "assistant" else {**row, "text": _NAMES.get(row.get("text") or "", row.get("text"))}
        if isinstance(out.get("ask"), dict):
            out["ask"] = texts(out["ask"], "text")
            if isinstance(out["ask"].get("options"), list):
                out["ask"]["options"] = [say(option, spoken) for option in out["ask"]["options"]]
        elif isinstance(out.get("ask"), str):
            out["ask"] = say(out["ask"], spoken)
        if isinstance(out.get("options"), list):
            out["options"] = [say(option, spoken) for option in out["options"]]
        return out

    def short(page: dict) -> dict:
        rows = {key: [texts(row, "asked", "now", "question", "answer", "about", "title") for row in page[key]] for key in ("smaller", "also", "missing", "decided")}
        return {**page, **rows, "goal": texts(page["goal"], "label"), "names": [say(name, spoken) for name in page["names"]], "good": [say(line, spoken) for line in page["good"]]}

    template = {**view["template"], "sections": [{**section, "title": say(section["title"], spoken), "lines": [say(_without_notes(line) if section["key"] in ("world", "sound") else line, spoken) for line in section["lines"]]} for section in view["template"]["sections"]]}
    if template.get("short"):
        template["short"] = short(template["short"])
    writer = texts(view.get("writer"), "cost", "problem")
    if isinstance(writer, dict) and writer.get("choices"):
        writer["choices"] = [texts(row, "cost", "problem") for row in writer["choices"]]
    main = texts(view.get("main"), "label", "note", "cost")
    if isinstance(main, dict) and main.get("secondary"):
        main["secondary"] = texts(main["secondary"], "label", "note")
    return {**view, "name": say(view["name"], spoken), "messages": [message(row) for row in view["messages"]], "options": [say(option, spoken) for option in view["options"]],
            "steps": [texts(step, "label") for step in view["steps"]], "you_pick": _NAMES["You decide this one"], "main": main, "working": texts(view["working"], "label"), "error": texts(view["error"], "text"),
            "template": template, "writer": writer, "words": PAGE}
