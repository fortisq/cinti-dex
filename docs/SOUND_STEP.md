# The sounds of a game

DEX chooses the sounds of a Bevy game by **what was recorded**, never by the nearest word. What nobody
recorded stays silent, and the report says so by name. No AI, no download and no money is used for this.

## The way of a sound

| Step | File |
|---|---|
| Which recordings make a sound (its *recipe*), and why | `server/sound_bank_war.py`, `server/sound_bank_life.py`, `server/sound_bank_small.py` (clicks, taps, knocks, bells and beeps, also counted: `knock/two`) |
| What the words of a template mean ("cow" -> no recording, "tank" -> tank engine, tank gun) | `server/sound_words.py` |
| What a sound is made of, how big it is, how often it strikes and where; and what the words of a wish say about that | `server/sound_traits.py` |
| Reads the game and joins them | `server/sound_finder.py` |
| Another recording, or one that was not found, when a review names a fault | `server/sound_mend.py` |
| Cuts, layers, measures, and names faults | `server/sound_files.py` |
| Which packs may be used, and by which licence | `server/sound_data.py` |
| Film with letters, and the owner's choice | `server/sound_audition.py` |
| Plays them: distance, echo, making room, loudness | `server/bevy_templates/sound.rs.tmpl` |

`sound_finder.sounds_for(template, "bevy", assets=...)` gives the blueprint entries,
`sound_finder.gaps(template, assets)` the sentences about what is missing. The planner and the coder read
both lists: they may only use names that exist, and leave the rest silent.

## Rules

1. A sound is what the recording is. Weapons, explosions, vehicles and animals are never made of menu
   sounds, film trailer effects, household things, toys or synthesisers.
2. No honest recording: silence, and a line in the report.
3. Big sounds have layers and three files: near, middle, far.
4. War has no music until there is some that fits.
5. What a figure is said to be counts before its name: "Walker, a slow zombie" is a zombie. Who attacks and has no
   sound is named in the report.
6. In space and behind walls there is no open air, in an old time no car, no drill and no modern rifle, and in an empty
   world no traffic. A near relative (a shotgun for a musket) says in the report that it is one.
7. The surroundings are where the picture is: `cast_world.surrounds` says which map has a roof and which lies under water. There is no
   town square, no wind and no far battle in a crypt, no waves on the bottom of the sea, and where snow lies no bird, cricket or
   rooster. A map without surroundings of its own is silent; it never hears those of another map.
8. Versions, pitch and start of an engine come from `DexNumber`, never from an `Entity`: a film made twice sounds the same twice.
9. A sentence "nobody recorded it" is only written after the wish was compared with the words of all sounds.

10. The words of a wish count: material, size, number and place. "A wooden click" is never the metal lever of the menus, and "two knocks" knock twice.
    `sound_traits.nearest` looks for a better one of the same kind before the first one is taken. When there is none, `differs` says in plain words what
    is not as asked ("it is metal, not wood"), and that stands in the report and before the reviewer.
    A place makes no sound and says nothing about the thing: "birds in the woods" break no wood, and "coins on a wooden table" are metal. Only a knock, a
    fall and a step sound like what they are on (`sound_traits.thing`, `Wanted.on`, `Wanted.around`). The moment ("before the door opens") and what a wish
    does not want ("but no thunder") choose nothing either. Words that belong together may reach into the place: "boots on gravel".
11. A name in the word lists that begins with "~" plays and stands in for something nobody recorded; the report says for what.
    No recording holds more than three strokes. For "five knocks" there is one, and the writer of the code reads "play it 5 times, 0.3 seconds apart".
12. A tap, a click or a knock is over at once. `sound_traits.longest` gives the most seconds, and the proof stops a longer one ("a small tap" was water that ran for six).

## From the plan to the moment it plays

Every sound of a wish carries the words of the plan (`x-wish`) and how loud it is meant (`x-level`: quiet or far away is softer).
`sound_finder.trace(template, assets)` gives one row for each wish: the sounds in the game with their recording, what is not as asked, a better one that is
there now, and what nobody recorded. The list of promises (`quality.py`), the reviewer and the repair all read these rows, so they cannot say different things:
"the recording ... played 14 times", "it is in the game, and the game never plays it", or "it plays, but it is metal, not wood". Games from before have no
`x-wish`; their sounds are compared by what they are.

## When a sound is wrong

Sounds are the fourth place of a repair, beside screen, models and code ([`QUALITY_STEP.md`](QUALITY_STEP.md), rule 21). `sound_mend.mend` chooses again:

- The name stays and the file changes: no code is written.
- The game needs a name it does not have yet, or nothing plays the one it has: the writer gets the name and the moment, and hears when one play holds two knocks.
- What the owner chose by ear (`sound-choice.json`) is never exchanged.
- A version that is thrown away takes its sounds along, and their files.
- The new recording is made before anything changes (`BevyAdapter.sounds_away`). When it cannot be, because the drive is away, the game keeps the sound it
  has, with its file and its credits; the log says why, no code is asked for, and the fault stays in the report. A name that does not come in at the import
  gets its old sound back.
- A complaint is only put aside (`sound_mend.not_so`) when it says flatly "never heard" in the words of the wish, the sound was counted, and it is there for
  this one wish. "Not when I lose", "not at the third mark" or "only for Nell" is kept: a count does not know who and when.
- A German wish is recognised by its own words, by what stands in brackets and by its English version.

Seen in a running game on 2026-12-25 (cardgame, the same test of six minutes twice): before, one click of metal for the mark, pots for each knock and no tap;
after, one wooden click, two times two knocks on wood and one tap. The three lines of code were changed by hand as the order for the writer says; no AI took part.
It also showed that a sound that plays for another moment counts as heard: the "kitchen sounds" were only the pots of the knocks.

## Choosing by ear

    python server/sound_audition.py <project folder> film.mp4
    python server/sound_audition.py <project folder> cannon=B rifle=A

A game of an old time gets only versions of its time (names ending in "/old" or "/plain"), without letters if there is one.

The first line makes the film. The second keeps the letters in `<project folder>/sound-choice.json`; every
later import of this project uses them. A letter always means the same version.

## Changing something

* A new recording: add or change a recipe in a bank, then run `python tests/prove_sounds.py`. It builds what
  changed, measures it and writes `tests/sound_proof.json`. The tests stop when a recipe was changed and not
  built again, or has a fault. It needs the drive with the recordings.
  A recording that can be the wrong one gets a row in `server/sound_traits.py`; a test names those without.
* A new wish that DEX does not understand: add a row to `server/sound_words.py`. The first row that fits wins, so a word that only stands beside the
  sound ("an *electric* drill", "crumpled into a *ball*") needs its row above the one it would fall into.
* Then: `python -m unittest tests.test_sound_finder tests.test_sound_traits tests.test_sound_mend tests.test_sound_audition tests.test_bevy_sound tests.test_film_sound`

Built sounds are kept in `cache/sounds` (or `DEX_SOUND_CACHE`); all of both banks need about 2 GB there.

## Licences that somebody still has to confirm

`sound_data.UNCONFIRMED` names two music packs (Alexander Ehlers' Free Music Pack, Crystal Cave). The list on the asset drive
calls them CC0, other places do not agree. Until somebody has opened their pages, CREDITS.txt says "Not confirmed".
Four more pieces of music and one sound pack (RPG Sound Pack) have no proof but that list; `proof` says so. Look at them before a game is sold.

## Known and not repaired

- Cards that are dealt, slid and turned over share one recording. A count cannot tell them apart, so nothing is said against a complaint about one of them.
- A thing the word lists do not know ("a crane motor", "a zipper") is silent and named, even when a fitting recording is there. The lists grow only by hand.
- A German wish without English words beside it is only understood as far as `cast_languages` knows its words.

## How big battles stay clear

Two cannons or explosions within 1.2 seconds are full, the next ones stand behind them; the echo of one makes room for the next.
When the effects of the last seconds together are louder than -18.2 LUFS, all of them are turned down slowly: small ones
more than big ones. The numbers stand at the top of `sound.rs.tmpl` (`FULL` to `CROWD_SECONDS`).

## How often the choice is right

Counted on 2026-12-25, by name, kind and material; "right" is also silence that is said, or a stand-in that is said.

| Wishes | Before | Now |
|---|---|---|
| 176 out of eleven plans and nine own ones. The word lists were made with them and the answers written down afterwards, so this only shows that nothing slips back | 59% | 98% |
| 60 new ones, the answers written down before the first try | 45% | 73% |
| 60 more, after the faults of the first 60 were repaired | 55% | 72% |

A place, a moment or a "not" in the wish was the most common reason for a wrong sound. After that repair, counted on the same day, and only the first sound of
each wish: 64 new wishes about places, sealed before the first try, went from 48 to 50 right; a list of 128 that somebody else wrote to break it from 82 to
100, but the repairs were made with that list in view. In it 5 wishes had a sound too many, now 1.

So about seven of ten wishes nobody has tried are right at once. Of the rest half are silent and named, half are a wrong sound; those are for the review and the
repair. Repairing 60 wishes did not make the next 60 better: more rows in the lists will not get much further.

## What the measures cannot say

They find sounds that are too short, thin, dull, narrow, too wide, without an echo, clipped, late or not loud enough, blasts that
are only a deep rumble, surroundings with a sudden knock, and steady tones that can be heard as a beep. They do not know whether something sounds good. Only a listener does.
