# The shelf of systems

What a game had to write by hand is paid for once. `server/systems_shelf.py` keeps it, and the next game
takes it ready-made.

## Two kinds

| Kind | What it is | Where it comes from |
| --- | --- | --- |
| One file | A general system of 50 to 400 lines: ways round obstacles, squads, places to capture | A build writes it as `src/game/kit_<name>.rs` (Godot: `game/kit_<name>.gd`) |
| Package | A large system made with care outside a game: an ocean, a sky, a forest | A person or a session puts it there with one command |

On disk: `<DEX>/systems/<engine>/<name>/system.json`, beside it the source or `package/`, older versions in `old/`.
`DEX_SYSTEMS_ROOT` moves the whole shelf. Nothing is ever deleted there.

## What happens in a build

1. **Plan.** The planner sees one line for each system of the same Bevy generation (0.20.x) under SYSTEMS ON THE SHELF
   and names in each job what it uses (`"systems"`), or which new general system the job writes. When a game that is
   finished does the same by hand, the planner sees that as a fact and chooses one of two ways: see "Repair or exchange".
2. **Before the first job** DEX copies what the plan picked into the project, with everything it is built on.
   `Bevy/systems.json` notes the version. A package goes to `Bevy/systems/<name>`, its pictures to
   `Bevy/assets/systems/<name>`, and its crate into `Cargo.toml`. Then the game is compiled once: a package that does
   not build here goes out again before anybody pays for code, and the job writes a small system of its own. When DEX is
   stopped during that, the package counts as untried (`"untried"` in `systems.json`) and is tried again.
   When the game already has another version of something a system is built on, that system is not taken.
3. **Writing.** The AI that writes the code gets a card for each (what it does, how to use it, everything it offers)
   and not the source. It sees a file whole when a message of the compiler points at it or the job says
   "Change kit_<name>", and all of them when it repairs what the test found, because the tester knows no files.
4. **After every part** DEX counts whether each system is really used (`server/shelf_use.py`). See "Used, or out again".
5. **After the last part** DEX looks at what the game wrote itself. A file that knows nothing of this game becomes a `kit_` file
   without an AI, is compiled, and is judged by the test like everything else. A game's own list of numbers (ten or more public
   ones: where its well stands, what things cost) is no system and stays where it is. For one that does a general thing but hangs
   on the game, the writer gets one more job, when half of the time and of the money is left. What stays lying is written
   into `<DEX>/systems/<engine>/wishes.json` with the game and the file; `python server/systems_shelf.py wishes` prints it.
6. **After the test**, when the game starts and has no big problem, its `kit_` files go onto the shelf. No AI is asked for
   that. A file only goes there together with everything it is built on, and `Bevy/systems.json` notes it, so this game can
   bring a better version later. A system whose own subject has an open fault ("units stop on the way", way finding) stays
   out.

The report of a build has one line for it: "Ready from earlier work, 5,210 lines nobody had to write: ... Kept for your next
games, 240 lines: ...". Lines are counted without comments, empty lines and tests.

## Used, or out again

That a package lies in the project and compiles says nothing: a game once heard "this was ready from earlier work" while its
writer wrote 795 lines of the same by hand. So nothing is believed, everything is counted:

- **In the code.** The plugin of a package is added to the app, and the game's own files call its types and functions, under
  whatever name they gave it (`use dex_ways as w`, a shared file that hands it on). Comments, texts, lonely `use` lines, tests and
  functions nobody calls do not count. A `kit_` file has its `mod` line, its plugin and a caller.
- **In the running game.** During a test a package writes one line into the log whenever its numbers change:
  `DEX_USED ways movers=14 sent=9 arrived=7 stuck=0 asked=3`. Any package may do that: the name, then words with a whole number,
  only when `DEX_BRIDGE_PORT` is set. All zero, or no line at all from one that writes such lines, means that nobody gave it anything
  to do. This only counts when a round was really played: the short test goes into one first, and tries the menus afterwards. One
  that never writes such a line is judged by the code alone.

What is missing goes to the writer at once, in the same part, with the files in which the game does the same thing
by hand: once for "nobody uses it" and once for "it had nothing to do". When it is still not used after that, it leaves the project again, and nobody claims anything. A plugin that was
added and never called goes too; only code that really calls something keeps it in, and then the log says what is missing. The owner hears "ready
from earlier work" after the part that uses it, with the name for people.

## Repair or exchange

A game that is changed may do by hand what the shelf has. The planner then sees which files do it, how long they are, whether
the system of the shelf is used there already, and which of their names the rest of the code calls. Each job goes one way:

- **Repair**: something small is wrong in one place. The shelf stays out of it.
- **Exchange**: the system of the shelf takes over and the old files go. This is the rule when somebody does not get along now:
  units stop, stand in each other's way, drive through houses. A wish for something else (faster tanks, a new sky) never sets it off,
  also when an earlier repair was for that.

An exchange does not touch the many files that use the old ones. One thin file, `src/game/<name>_names.rs`, has the names they
call and passes on to the package, and `use ways_names as nav;` in `src/game.rs` keeps `super::nav::..` working. The writer
cannot delete files, so DEX deletes an old one as soon as `src/game.rs` has no `mod` line for it. When the exchange does not
work after all tries, the second, smaller try repairs the own code without the shelf. The same happens at once when the package
does not build with this game or the drive with the shelf is away: an exchange without its package is never ordered.

An exchange has to be one. DEX looks at the draft and sends it back when an old file is still there, when its lines stand in a
file with another name, or when a new file does the same by hand beside the package. The thin file may have a third of the lines
that go, at most 250; more is said once, and only more than half of all that went is refused.

A game may already have an older copy of the package lying in it that nothing uses. The one of today takes its place before the
writer begins. A copy the game really uses stays as it is.

What that saved on 2026-12-25, with the same fault ("units stop on the way") in the same game and the same writer:

| | Before | Repaired by hand | Exchanged |
| --- | --- | --- | --- |
| Lines written, old lines gone | - | 795, 0 | 641, 1,308 |
| Tokens the writer wrote | - | 100,463 | 66,202 |
| Tanks still under way after 130 seconds | 0 of 140 | 16 of 128 | 0 of 140 |
| Tanks that gave up more than 50 m before the place | 4 | 0 | 0 |
| Tanks that stood still for more than 8 seconds | 0 | 15 | 8 |
| Longest standstill | 7 s | 120 s | 23 s |

Measured on all three maps, in a fight and with two halves of the army changing places. All soldiers arrived in all three versions but
one. Tanks stood still longer after the exchange than before it, and nobody at DEX noticed.

**Version 0.2.0 of the package** came from that. Two long vehicles pass each other wherever there is just room, whoever pauses
closes no street, and a knot in which nothing moves is taken apart after seven seconds. A pause is `mover.pace = Some(0.0)`: the
order goes on, nothing is planned again.

On 2026-12-26 DEX's own planner and writer made the exchange in the drone game as it is today, from the wish "some of my units
still stop on the way, tanks most of all". The planner named all five old files by itself. The writer wrote 748 lines and took 1,963
away, in four tries. Then the same fight was played in the game before and after:

| Ruined City, the fight | Its own steering | Exchanged by DEX |
| --- | --- | --- |
| Rounds of orders played | 6 | 6 |
| Tanks that arrived | 19 of 24 | 23 of 24 |
| Each tank stood still on its way | 12.7 s | 1.7 s |
| Tanks that stood longer than 6 s at a time | 4 | 0 |
| The most one tank stood on one way, all together | 82 s | 7 s |
| Soldiers that arrived | 54 of 54 | 98 of 98 |

On the Frozen River it was 13 of 16 tanks before (24 s of standing for each, one of them 58 s without a break) and 10 of 12 after it
(2.5 s, never more than 3 s without a break), in four rounds of orders before and three after. The two missing ones had carried out
their order and were 37 and 42 m from the bridge when the round of orders ended; why they had left their place again was not looked
into. Before the exchange all three missing ones were still on their way. The Desert Airfield and the two halves of the army changing
places were not played with this pair.

**Versions 0.3.0 and 0.3.1 of the package** came from the next thing the owner saw: everybody arrives, but the tanks stop far beside
the point. The package had asked for room to turn in all directions, about 11 m for a tank. Now a place is good when the tank fits
there in one direction, gets in and out again and closes no street. Several stand side by side at the point, and a row that sets off
leaves one after the other. 0.3.1 repairs what an attack on 0.3.0 found: a place beside a wreck that nobody could drive into, large
groups that hindered each other at the point, slow ways out of dead ends, tanks with an end outside the map and stutter on large
maps. `ways_core/tests/mended.rs` holds a test for each. Played on 2026-12-26 in the drone game, two fights on each map, orders to
tanks (0.3.0 and 0.3.1 with the old movement of the game simply exchanged):

| Map | Version | Within 32 m | Middle distance | Still on the way | Stood still, each |
| --- | --- | --- | --- | --- | --- |
| Ruined City | Its own steering | 46 of 48 | 8 m | 2 | 5.4 s |
| | 0.2.0 | 43 of 48 | 18 m | 0 | 2.9 s |
| | 0.3.0 | 44 of 48 | 16 m | 0 | 2.6 s |
| | 0.3.1 | 47 of 48 | 12 m | 0 | 3.9 s |
| Frozen River | Its own steering | 35 of 48 | 9 m | 11 | 17.1 s |
| | 0.2.0 | 38 of 48 | 22 m | 0 | 4.3 s |
| | 0.3.0 | 44 of 48 | 19 m | 0 | 6.2 s |
| | 0.3.1 | 44 of 48 | 16 m | 0 | 7.4 s |
| Desert Airfield | Its own steering | 38 of 44 | 8 m | 4 | 7.6 s |
| | 0.2.0 | 44 of 48 | 20 m | 0 | 1.4 s |
| | 0.3.0 | 45 of 48 | 12 m | 0 | 4.1 s |
| | 0.3.1 | 43 of 44 | 12 m | 0 | 3.2 s |

So they stand nearer and nobody is on the way at the end, but the old steering brought those that arrived closer still, the river
stays at 16 m, and they stand longer than with 0.2.0: that is the price of standing close, they wait for each other at the point.
Two fights differ by a few metres from chance alone: in 120 fights without the game 0.3.0 and 0.3.1 end equally near, 16 m in the
middle. A part of the distance is the game's own: while they hold a place it sends tanks on towards enemies.

Known and not repaired: a bus of 12 m alone in a town needs longer than with 0.2.0, about one order in ten in the Ruined City is not
done after two minutes; at the edge of the map it stands with an end outside in about one order of three. The deepest of three tanks
in a dead end needs 35 to 55 s. With 100 tanks on a kilometre single steps still take up to 16 ms.

What still waits: a tank for its turn at a bridge or in a place for one. In an earlier trial with this version one tank of 48 stood
for 13 seconds between houses. A game that stops and sends its units again for each pause lets them stand somewhat longer than before.

A new game takes it from the start. On the same day a small farm (three helpers, four animals, a stream with one bridge, four
beds with a fence and one opening each) was planned from nothing: the plan named `ways` in all four parts by itself. The first
part was written in one answer (74,731 tokens, 2,007 lines, none of them for finding the way), was right at the first compile,
and in the drawn game all 21 orders ended where they should, none stuck. Its other three parts were not written.

## A package that changes what DEX promises

Most packages are offered to the plan and no more. The package `table` (a whole game at a table from its rules alone) also changes the talk, the plan and the screen, because with it
a card game is no longer something DEX cannot build. All of that is in one file, `server/table_game.py`, and in `"with"` and `"package"` of `server/game_systems.json`:
what somebody hears in the talk, which systems of the list the package stands for, the two parts of the work, the plates of the screen it fills by itself. The plan takes the package once,
however many systems it stands for. Take it off the shelf and every game is planned as before. A second package of that kind gets a file of its own beside this one.

## Rules for a `kit_` file (checked by DEX before it compiles)

- It begins with `//! What it does` and `//! Use: ...`.
- It imports only from `bevy`, `crate::{..}` (what the host offers) and `super::kit_..`, never from the rules of its game.
- It has no names of models, maps or sounds in it (`spawn_model(.., "tank", ..)`): another game has other ones. It takes
  them as parameters.
- Everything a game needs is `pub`, with a `///` line.

A better version replaces the one on the shelf only when it began as that one and still has every public name. When
another system on the shelf is built on it and is not in this game, everything it offers must also keep its form (the
same parameters and fields), because nobody has compiled the two together. A system with the same name written from
nothing stays out; the log of the build says so. Only what was made for an older Bevy generation makes room for any
system of that name. A game of an older generation never replaces a newer one.

What uses the crate of a package notes that package, and the next game gets both. It only goes onto the shelf when the
package there is the version this game has. When something a system is built on is missing or damaged, nobody is offered
the system.

## Putting a package on the shelf

A folder with

```
dex-system.json   {"name": "ocean", "what": "one sentence", "crate": "open_ocean",
                   "called": {"en": "a sea with waves", "de": "ein Meer mit Wellen"},
                   "crate_path": "crates/open_ocean", "licence": "Own work", "look": "realistic"}
USE.md            how a game adds and uses it, 300 to 9,000 characters; the only thing the coder sees.
                  Its last part, "## A game that already has its own", is up to 5,000 characters more
crates/...        the crates, with a workspace of their own if they like
assets/...        pictures and sounds; the game finds them at systems/<name>/...
```

and then

```
python server/systems_shelf.py add <folder>
```

The folder `packages/` of this repository holds what was made for the shelf. It does not go there by itself: after DEX is
installed anew, `python server/systems_shelf.py add packages/ways` puts the way finding onto the shelf of that DEX, once, and again
after each new version of it.

**Other code needs another version.** All games share what is compiled, and there a package is known by its name, its place in the
game and the version in its `Cargo.toml`. With two copies of one version a game can get the compiled code of the other. So `add`
refuses a package whose code has changed since it went onto the shelf while its version has not.

It says what is missing. `called` is the short name for people, in both languages: the owner never reads "ways". A `kit_` file
and an old entry without one get it from the table `WORK` in `server/shelf_use.py`, or from their own name.

**Every package needs the part "A game that already has its own".** Only a game that makes the exchange sees it, so it costs
the others nothing. It says what goes and what stays in the old code, has a table of how the old names map to the new ones,
shows the thin file, and says how one sees that it is right. Write it from the code of a real game, as
`packages/ways/USE.md` does. A package without this part or without `called` goes onto the shelf all the same, but its entry
says so under `lacks`, and the command prints it.

The crate must

- be a **library** (`src/lib.rs`) with a plugin that a game adds with `app.add_plugins(..)`, not a program;
- be made for the Bevy generation DEX uses (now 0.20);
- open no window and add no `DefaultPlugins`; use the camera that is there (the host's is marked `DexCamera`), or
  say in USE.md which component a game puts on it;
- set light, fog and sky only through one resource or switch that USE.md names, because the host sets them too;
- load its pictures from `systems/<name>/...` or carry them inside (`embedded_asset!`).

Before it goes there, somebody has to have built and looked at a small game with it: DEX checks the form, and in each game
whether it compiles, not the quality.
