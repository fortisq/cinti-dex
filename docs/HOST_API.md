# What the Bevy host gives to game code

For whoever writes `src/game.rs` and `src/game/*.rs`, and for whoever changes the host
(`server/bevy_templates/`). Bevy 0.20; crates for games: `bevy` and `serde_json`. Everything below is
reached as `crate::...`. The coder's short version is `server/coder_prompts.py`, a small game that
uses it all is `server/coder_examples/bevy/`. Change them together with this page.

Old projects keep working: without `takeover` or `play_rounds` the demo scene, `DexGame` and `update_dex_gameplay` are as before.

## 1. By itself, never do it twice

- Window, loading (the game clock waits for it), one camera, sun, sky, fog, shadows, photos, films, test bridge.
- The window opens on the whole first screen, without a border; F11 or the switch `full_screen` makes it a window that fits, and back. The icon,
  the number of the build in the corner of the main menu, and a friendly sentence when half of the folder is missing or damaged (`program.rs`).
- Something goes wrong in the middle of a game: one plain sentence instead of a window that vanishes, what was remembered is still written down,
  and `crash.txt` beside the saved values says what, where and in which version (`guard.rs`). Started a second time, the game that already
  runs comes to the front.
- The log (`journal.rs`): `log.txt` beside the saved values, `log-2.txt` and `log-3.txt` for the two times before, at most 1 MB each. Every
  `warn!` and `error!` of the game stands in it with its time. When the last time had no end, the next start says so. A test writes into its own
  folder (`DEX_LOG_DIR`); photos and films write none.
- All files of `assets` lie in one closed file (`closed.rs`). `AssetServer::load("...")` finds them as always. `std::fs` does not: a list of
  your own is read with `crate::closed::read_text(&crate::closed::folder().join("name.json"))`.
- People and animals: idle, look about, walk, run, sprint from how fast their `Transform` moves; out of step with each other.
- Vehicles: wheels, tracks, rotors, steering, leaning; dust, snow or spray behind them, by ground and weather.
- Every `burst`: light, camera shake by distance, a mark on the ground, its sound, `DexLoud`.
- Around the play area: hills, woods and roads that run on, the horizon of the map in the fog.
- On the ground near the camera (`growth.rs`): tufts, flowers, stones, dry stalks or clods of snow by the kind of ground, never on
  asphalt, roads or under a model; worn earth around houses, stalls and beds. It blocks nobody and has no entity you need to know.
- Whoever has a weapon or tool in the template ("knight with a sword", "woodcutter") holds it, when the packs have it.
- Billboards of the packs get a drawn poster instead of the colour palette they come with.
- Weather: grey sky, closer fog, wet or white ground, splashes, wind. It arrives within seconds.
- When it gets dark, windows, lamps, headlights and signs of the models shine (where the pack has a picture of them).
- Sound: steps on this ground (none under water), attacks, hits, falls, engines by speed, calls of animals, effects, weather, clicks,
  `music-play` and the surroundings of the map when the game chose none. Big sounds have a near, a middle and a far file, and come later from
  far away. A crypt hears no birds, no wind and no war from outside, the bottom of the sea only water. What nobody recorded stays silent and is
  in `LACKS`. Without sound files all is silent and every call is `false`. Which recordings, and why: docs/SOUND_STEP.md.
- Trees and bushes from `GameReady/ez-trees` sway in the wind of `DexWeather`, their shadows too: a breath on a clear day, much in a
  storm, still when `wind` is zero. This goes for every surface whose material is called `wind_...`.
- Far away a model changes to its simpler shape, where nobody sees it: `far_points` was measured for each model, and the host reckons with the
  real camera and window (`Reach` in `actors.rs`). A long lens keeps the full shape longer.
- A realistic game asks the graphics card how much room it has left, chooses the size of the models' pictures by it and presses them (`card.rs`,
  `press.rs`; a line `DEX_CARD` in the log says what it chose). When the room runs out all the same it begins once more with smaller pictures by
  itself; if even that does not fit, the player reads one plain sentence. `DEX_PICTURES=256` tries the smallest size.
  A simple game keeps the pictures of its models as they are; only when all of them together need more than 768 MB does the build write a
  smaller width into `places.rs` (`WIDEST`). It says the same sentence when the card is full.
- One always sees what one plays with: night is blue and not black, rain is grey but light, the shade under clouds is soft. Night is night on
  snow and sand too, and shadows do not go out when the camera comes down or far away. A blast over snow lights the ground less, so its fire stays orange.
- Roads that end in the open get lost in the land, roads that meet another one end at its edge.
- A role with several looks ("house", "house-2"...) shows another one than its neighbours, always the same at the same place.

## 2. Take over: the way through the game

```rust
play_rounds(app, new_round).fresh::<Score>();      // in GamePlugin::build, once
```

`flow.rs` then owns where the player is: title, round, pause, any page opened from either, the question before a loss, the result. Buttons,
keys and gamepad do the same everywhere: start, resume, restart, settings, the list of keys, back, main menu, try again, next, quit. What a button
does stands in one table, `DEEDS` in `flow.rs`, by its id; DEX reads the same table (`server/host_flow.py`), so nobody asks the game for it.

| the game gives | how |
|---|---|
| how a round starts | `new_round`: a system, or several, that build one round from nothing. It runs behind the title, at every start and restart, for the next map, for a test and a film |
| how a round ended | `ResMut<DexFlow>`: `won(line)`, `lost(line)`, `over(line)` (a day, a score). The first word counts, a second one is not heard. A game that goes on for ever says nothing |
| how it is cleared away | nothing, for things in the world: what came since the round began goes, with its sounds and marks, also what was laid on something that stays (a child, an observer). What `Startup` made stays. Numbers go into resources that are named with `.fresh::<T>()` |

- **Levels are data, and the host keeps them** (`levels.rs`, the page is `hud_levels.rs`). The plan names them under `[kind] levels`; a plan without them has as
  many as it has maps (`server/game_levels.py`, written to `src/places.rs`). `flow.level()` is the one of this round: `name`, `map`, `goal`, `about`, `news`
  (what is new in it), `strength` (1 to 5) and `data`. `flow.map()` is the name of its map, `flow.number()` its number from 0. Its light is there before
  `new_round` runs, also on a map that stands there for good.
- Thirty small ones: `play_rounds(app, new_round).levels(&[("Two stones", "S..#..E"), ..])`, one line each, and `flow.level().data` is the second word. A game
  that is given one line, or none and has one map, has no levels: no page for them, no button to it and no "Next".
- The first level is open. `flow.won` or `flow.over` ends a level, opens the next one and writes it down at once, `flow.lost` changes nothing, and nothing ever
  closes again. "Next" leads to the next one, and after the last one to what still waits; when nothing waits it is grey and says so. When
  the plan says that all are open from the start, they are. "Erase my progress" leaves the first one, and the ending comes again.
- What is kept about a level is kept under its name. When an update of the game calls it something else, the host finds it again by its `data`, else by its place
  between two that kept their names: it stays done, and its best result stays when the level itself is the same.
- The quests of a farm or of a large world are no levels: they lie in one long state, which the host keeps (`saves`, below). The lands of a large world are.
- The page to choose shows as many as there are: up to twelve as cards, with the small map of the place when they lie at different places and with large numbers
  otherwise, more as tiles with a number that roll. Closed ones say what opens them. The arrows, the wheel, the mouse and a gamepad all work. A plan without such a page gets one, and a button on the title.
- **Best results:** `flow.record("Time", seconds, DexBest::Fastest)` before the round ends, or in every frame, the last word counts. `Fastest` and `Fewest`: less is
  better, and it counts only when the level is won or over. `Longest` and `Most`: more is better, and it counts after a loss too. Times read as 1:21, or as 1:21.35 when it is about being fast and the game said it that exactly. The answer is whether it
  beats everything before; the page of the result says "New best!", the card has the best. A game without levels has its best results as well: they stand under "Start". A number that is a new best is not said a second time beside it.
- **The moment after it** is the host's (`moment.rs`, `hud_moment.rs`): one to three seconds between the last stroke and the page of the result. Time slows
  softly, the panels go, the camera leaves what it did and looks at what decided it, the music steps back for one sound ("win" or "lose" of the game, when it has
  them), the people of the player's side cheer when their model can, and confetti or sparks fly. A loss is darker, quieter and shorter, and a grave story has neither.
  The kind of game decides how long it lasts and what flies (`server/endings.py`, written to `src/places.rs` as `ENDING`): a card round is over in about a second. Any key
  or button goes on. The result is decided before it begins: nothing the game does while it runs can change it, and the level is kept already. A key that was
  hammered until the last stroke skips nothing and presses no button of the result; one that has rested does. A win told in the picture in which a page opened counts too. The next round has
  its ordinary clock, camera and music again. "Shaking" and "Flashes" in the settings are heeded: whoever turned them off gets a still camera and calm paper.
- `flow.look_at(place)`: where this round is decided, said at any time before its end. Without it the host looks where something fell, burst or was hit last, and
  when nothing did, only a little nearer. A round that ends every few seconds: `play_rounds(..).no_moment()`, and the page of the result comes at once.
- **The page of the result** has one marked button, the right one: the next level with its name under it, another try after a loss, the ending when everything is won. After a
  loss it has one friendly line about what one could try: `flow.hint("Go round the hill")`, else a first step the player has never done, else what this level is about.
- **The ending of the whole game** (`ending.rs`, `hud_ending.rs`): after the last level the marked button leads to it. A last look over the place while the camera travels
  slowly, two or three sentences of what became of everyone, the names out of the credits rolling over it, "Thank you for playing", the title. A key or a click goes on to the
  next part, the arrow up or the wheel holds the names. It comes once by itself; "See the ending again" stands on the page of the levels and on that of the credits, from
  the title. The sentences are those of the template (`[kind] ending`); when it says nothing they are made from the number of levels, the goal and the people,
  without an AI. A farm year or a story without levels has it after the round that is won. When only the game can know that the whole of it is through, a
  whole evening of cards, it says `flow.the_end("Tom has all the coins")` instead of `flow.won`; the brief asks for that line only then. When the
  template names several endings, the line of the last `flow.won` is the first sentence. An endless game has none, and no page for winning either.
- **Playing on after the win:** when the template says so ("afterwards you can keep farming"), the page of the result has the button "Keep playing" (`play_on`).
  The first time the ending comes between, its last button says "Keep playing" too, and then the round goes on as it stands; a second `flow.won` is not heard. Continue finds it the next day.
- For a test: the state has `level`, `level_number`, `levels` (name, open, done, best) and `records`, on the title `continue` (line, number, own, page), and `first_steps`
  (of, done, shown, and of the one that is shown now, text, keys, seen, slot). `phase` is "moment" until the page of the result is there, with `result` set
  already, and "ending" while the ending runs; `ending` says there, comes, reached, seen, owed and part. `win_now` ends the round as won, by the way every
  round ends; only the door for testers hears it, and only a game with `play_rounds`. So do `lose_now`, `last_now` (everything but the last level is done, and that
  one begins) and `end_now` (as `flow.the_end`). `server/level_test.py` wins two levels with it, closes the game, opens
  it again with the same folder and looks whether everything is as it was. A film never opens or closes a level.
- Every round begins with a clock that runs at its ordinary speed, whatever the game did to `Time<Virtual>` before.
- Whoever looks at another window finds the game in its pause. The pointer is free on every page; in play it is caught and hidden when hud.json
  says that the mouse turns the view and the camera does not look down from above (`pointer.rs`). So read `AccumulatedMouseMotion` for the view,
  not the place of the pointer. A test and a film never catch it and never pause by themselves.
- `.run_if(playing)`: a round goes on and no page is open. Most systems need it not: while a page is open `Time` stands still, and keys, clicks and
  test actions do not reach the game. So count with `time.delta_secs()`, never with pictures or `Time<Real>`.
- **Continue** stands first and marked on the title as soon as there is something to go on with, and is not there at all before (`carry_on.rs`). In a game with
  levels it leads to the next one that is open and not done, and its name stands under it; after the last one it leads to the page of the levels. The host does
  all of it. "Start" makes room for it then: from level to level both would lead to the same place. Beside a long state of the game's own it says "New game" and
  begins with the first level.
- **A long game saves itself** (`long.rs`, roadmap item 49): a farm, a journey, a story, a town. One line hands it over, `play_rounds(app, new_round).saves(1)`, and
  `Reflect` stands in the derive of every `Component` and `Resource` of the game and of the types inside them. The host packs all of them by itself, so nobody can keep the money and forget the plants.
  - `new_round` always builds the beginning, whether somebody goes on or not. What it built finds itself again by its place at the start and gets its state; what the player has made since is made again,
    with its model, shape, paint and light; what he has cut down goes. Of what was built, also that somebody has painted it, given it another shape (`Assets::get_mut`), turned on a lamp that was
    built with it or written another `Name` on it.
  - A system that sees something new (`Added<Guest>`) sees all of them once more, and gives each a second hat. So a few pictures after "Continue" the host puts everything back once more as it was left,
    and whoever came twice is there once. `Added<..>` may do what it does for a new guest. Only what a system makes for them later than in the first pictures has to look first whether it is there.
  - `flow.saved_at("Day 5")`: these words stand under Continue, and it is a good moment to save. Without a word it is the level or the time played. `flow.saved_at("")`: nothing is left to go on with.
  - It saves on opening the pause, after a level or a day, every three minutes when nothing was loud for a while (after five in any case), with the button `save_game`, on leaving by the menu, the cross of the
    window or Alt+F4, and when Windows shuts down or the person signs off (`session.rs`). A small sign in a free corner shows it for a moment. Three states of this game are kept, and the last one of up to
    three other games: "New game" asks once, and the settings, group Help, lead back to each of them, with the day it is and how long it was played. When a fourth comes, the one that was played least goes.
  - A new state is written beside the old ones and gets its name only when it lies whole on the disk. One that is broken is put aside, the one before it is opened, and the title says so in one sentence.
    One that another program holds (a virus scanner, a cloud folder) is waited for; the title says so and opens it as soon as it is free.
  - When the disk takes nothing, a sign stays in the corner for as long as that is so, the host tries again every half minute, and whoever leaves is asked each time.
  - Who loses goes on from a state half a minute older or more, when there is one, also after closing the game. What came later than that goes. `.saves(1).one_life()`: losing is the end, and its states go. A
    win without "Keep playing" ends it too.
  - In a story the card of the chapter one is in goes on there. Any other card begins that chapter with what one had when it began the first time, as a new game beside the old one.
  - `.forgets::<Ways>()`: this need not be kept, it is worked out anew. Of a thing the host keeps its place, model, shape, paint, light, name and what stands on it, whoever put it there, and the parts that
    are types of the game. What a package of the shelf puts on it as a part of its own, or an observer, is not kept: a system gives it to each that has none.
  - A new field in an update needs no word: it gets the value a new game gives it, and in something no new game has, such as a bought cow, nothing or 0. A type or a field that has another NAME needs one:
    `.saves(1).renamed("Farm.bag", "Farm.purse").renamed("House", "Building")`, and `""` as the new name when it was taken out on purpose; these lines stay for good. The check before compiling asks for them: it
    compares with what the version before kept (`face/saved.json`, written when a package is made). When something that is kept MEANS something else than before: `.saves(2).translate(|state, form| ..)` makes a new
    state (JSON) out of an old one; `false`, or no `translate`, puts it aside with one honest sentence. A state of a newer version is left alone. When a part of an old state does not fit and nobody has said
    anything about it, the player reads so on the title, and the old state stays beside the new ones as it was (`update-..`).
  - Not kept: a `Local`, a `static`, a `State` of the engine, a type without `Reflect`, a field with `#[reflect(ignore)]` (the log says "DEX_SAVES this is not kept", the test names it), a `Material` of the game's own,
    a shape that comes from a file and was changed (files that were bought never go open onto a disk), animation in the middle of a step.
    Going back within one session does not turn the clock back: what is noted by `time.elapsed_secs()` comes earlier then. Count in a field instead.
  - Where everything lies: `saved/` in the folder of the game, one file each, whose first line says whose it is, form, line, level, seconds played. A film, a photo and a test never write there.
- A game that keeps a state of its own with `remember(..)`, as they did before: `flow.saved_at("Day 5")` after it, and Continue leads back there. `flow.continued()` in `new_round`: build what `recall` knows. A game
  with `.saves(..)` needs neither.
- **The first steps** of `play.first_steps` are shown by the host (`first_steps.rs`, `hud_steps.rs`), one at a time, with the key drawn as a sign, above the slot they are about or near
  the lower middle. They go in the moment in which they are done, with a tick and two words. What the host can see it counts itself: moving, looking around, the wheel,
  a first stroke, a slot of the screen. The rest is one call, from anywhere and as often as it happens: `did("send")`, with the name from `places::STEPS`. A step
  that was done early never comes. Whoever does nothing is reminded once and then left in peace. It is remembered; "Show the first steps again" in the settings,
  group Help, brings them back. None over a page, a talk or a dark picture, none in a film or a photo, none in a game whose plan has none.
- `flow.begin(n)`: a button of the game's own begins round `n`, and `flow.number()` in `new_round` says which one it is, from 0 (`flow.round` is the host's own). A page the game opens with `hud.screen("market")` is a page like any other:
  the time waits, and Back or Escape leads to where one came from. From page to page it stays dark behind them. `DexRoundCleared` is an event for whoever keeps something outside the world.
- The question comes at restart, main menu, quit, the cross of the window and Alt+F4, only when a round has gone on for ten seconds and is not saved.
- `dice.new_round()`, `offer_maps` and `start_map` are not needed then: DEX does both.
- The page of settings is the host's too (`hud_settings.rs` what stands on it, `settings.rs` what it does): sound, picture, controls, help, each line only
  where it applies, done at once and kept in `settings.json` beside what the game remembers. So no volume, no full screen and no speed of the mouse in game code:
  `DexVolume`, `DexFeel` and the movement of the mouse are set before the game reads them. A line of the game's own on that page ("Rain", its own speed of the
  camera) stays, in the group "Game", and arrives as a `HudClick` as ever. Only the lines that were changed are written, so two copies of a game do not
  undo each other, and when the file cannot be written the page says so. A game without a 3D camera shows no line for brightness and shaking. `DexCalm { shaking, flashes, blood }` says what the player wants gentler.
- "Erase my progress" forgets all that `remember` kept and begins at the title with fresh `.fresh::<T>()` resources. So `recall` belongs into `new_round` or into the
  `Default` of such a resource, not into a system that runs once.
- hud.json says `"settings": {"view": .., "blood": ..}`: does the mouse turn a view, did the owner want blood. The credits page is filled when the game is packed.
- All words of these pages stand in `words.rs`, English and German, by the language of hud.json. The planner writes the pages of a German game in German with the
  same table (`server/page_words.py`). A page that hud.json does not have is added.
- The first minute (`title.rs`, `title_view.rs`): the window opens when the page of the loading can be drawn (after 5 seconds at the latest), with the picture the
  owner liked best or one in the colours and with the sign of the game, a line that counts models, pictures and shaders, one line of `controls`, and the
  maker when the owner gave one. Until it is on the screen the files of the game wait and no camera and no light sees anything (`RenderLayers::none()` on them, if the
  game has set none): else the few shaders of the page stand in line behind those of a whole world. A picture or model asked for in `Startup` just comes a moment later.
  Everything is drawn once behind the page, so nothing appears late (at most 20 seconds). Then it melts into the title: the name first, the
  buttons after it, 1.5 seconds, once; any key ends that and does nothing else. The same page stands between two rounds while files of the next one are missing.
- The name on the title is the lettering of `server/game_title.py` (assets/title), when the title of `main_menu` says the same words. A game that writes
  another title there gets plain letters.
- Behind the title and the pages opened from it the camera goes slowly round the landmark of the place that `new_round` has built; a board or a table, a view without
  perspective and a cellar only drift a little. It looks brighter there at night and in the rain. The game does not notice: before its systems run the camera is back
  where the game had it. So build the place in `new_round` or `Startup` and leave the camera of the title alone.
- `Time` stands still for the game behind the title, but the host's own work in `PostUpdate` (movements, wind, water, smoke) and the people and animals of
  `spawn_life` go on. No rings, marks and bars are shown there. `music-menu` plays there, or the music of the game, softly and already while it loads.

A game from before says `app.world_mut().resource_mut::<DexInput>().takeover = true;` instead and turns its pages, stops its time and clears its rounds
itself. No system of `flow.rs` runs in it.

## 3. Models

`scene::MODELS: &[DexModel]`: `role, name, kind` ("character" "vehicle" "building" "prop" "nature"), `height, width, length`
in metres, `animated`, and for the host `look_of, used, map, moves, armed, clips`.

| call | what |
|---|---|
| `spawn_model(&mut Commands, role: &str, Transform) -> Option<Entity>` | real size, textured, `crate::scene::DexActor { role, name }`; `None`: no such model |
| `model(role: &str) -> Option<&'static DexModel>` | sizes of the first look |
| `chosen_look(role: &str, place: Vec3) -> Option<&'static DexModel>` | the look that stands or will stand there: real obstacles |

The pivot is the middle of the base (y = 0 stands), models face +Z: `Quat::from_rotation_y(dir.x.atan2(dir.z))`.

Insert on an actor:

| component | what |
|---|---|
| `DexSwing` | strikes or shoots once; who walks goes on walking; soldiers aim along +Z. The host removes it |
| `DexHit` | winces, at a table only with the upper half; a vehicle jolts. The host removes it |
| `DexFall` | INSTEAD of `despawn()`. The game's components leave at once. People and animals fall and lie 8 s (when more than 40 lie, the oldest go first, one by one), vehicles are wrecks for 14 s and burn for the first 5, what flies drops, trees topple, buildings collapse |
| `DexAct::{Duck, Look, Talk, Wave, Work, Dig, Cheer, Eat, Sit, Down}` | goes on until changed or removed; who moves walks (with `Duck` bent low) |
| `DexAim(Vec3)` | the turret turns to this point; remove it to rest |
| `DexTint(Color)` | multiplies the texture; remove it to undo |
| `DexQuiet` | the host makes no sound for this actor |
| `crate::bodies::DexAloft` | it flies, climbs, swims or hangs there on purpose: no test asks for the ground below it |

What the acts look like on a person (the height of the head is measured in every movement when a figure is brought in, `postures.py`; a
movement that lies down never shows an upright act, and without a fitting one he stands quietly):

| act | what one sees |
|---|---|
| `Work` | upright, both hands busy just over the table, the counter or the car he faces; a child at a high table has them before the chest. The host looks what stands within half a body's height before him. **On open ground with nothing before him he bends down to it, like `Dig`** |
| `Dig` | on one knee, hands at the ground: hoeing, planting, harvesting, picking up, repairing a wheel. Before a table it is shown as `Work` |
| `Sit` | legs bent, seat at about a quarter of the body's height: 0.45 m for a grown-up of 1.8 m, 0.27 m for a child of 1.1 m. Put `translation.y` higher by what the seat is higher. The hips come down a little behind his place, so put that at the front edge of the seat. Nothing puts a chair there |
| `Duck` | low on both feet, head at two thirds |
| `Look`, `Talk`, `Wave`, `Cheer`, `Eat` | upright |
| `Down` | lies |

`DexLoud { at: Vec3, radius: f32 }` is a message, sent for swings (vehicle 60 m, rifle 45, else 12), falls (vehicle and
building 40, tree 20, else 12) and bursts (explosion 25 x size). Read it with `MessageReader`, send your own with
`commands.write_message(..)`.

`spawn_life(&mut Commands, area: Rect)` once: passers-by, animals and birds of the cast live in this rectangle (x, z). They stand
together and talk, work, walk, step out of the way of vehicles, flee from what is loud and near (from far away some stay and look) and
from everybody in `places::DANGERS` (roles whom the template lets hunt: wolf, robber, zombie), and come back after about 10 to 20 s.
They never stop on a road; `dice.new_round()` puts them back to their places. At most 26 people (4 with one face), 24 animals,
5 birds; no `DexActor`s. `clear_life(&mut Commands)`.

## 4. Places, light, weather

| call | what |
|---|---|
| `spawn_map(&mut Commands, name: &str, size: f32) -> Entity` | one map of the template: ground, horizon, light, weather; despawn it to leave. Wrecks, bodies, smoke and burnt ground of the round before are gone when a map comes |
| `spawn_ground(&mut Commands, size: f32, tint: Color) -> Entity` | the main ground without light and weather |
| `spawn_ground_of(&mut Commands, name: &str, size: f32, tint: Color) -> Entity` | "snow", "sand" or the name of a map |
| `spawn_road(&mut Commands, points: &[Vec3], width: f32, kind: &str) -> Entity` | asphalt, dirt, stone, snow. An end at the edge of the map runs on, one inside frays out |

The play area is flat at y = 0, middle at 0. `places::{MAPS, GROUNDS}` list what there is.

`DexMap.around` says what is over a map, read from its name and text: `""` the open sky; `"indoors"` (cellar, crypt, cave, hall): no
sky, no hills, no weather, 7 m walls around the edge that are only seen from inside, and the floor ends at them (as soon as a game puts
one model or one wall of its own on the ground behind them, it goes on there); dark when it is a crypt or a cave or the
text says so, then give it lamps (`PointLight`, `DexEmitter::new("fire", ..)`), else lit; `"under water"`: blue, one sees 85 m.
Inside, `DexSky` only decides between dark and lit. `DexMap.life` = the roles that `spawn_life` uses there.

`places::LACKS`: one sentence for everything the template asks for that is missing or only nearly right. Also in the import answer.
What no game on this host has: slopes, stairs and upper floors; water (the open sea comes with the package `ocean`); ready-made rooms; climbing, swimming, riding, sitting on
chairs, carrying people (`cast_lacks.LIMITS`, which the planner reads).

`DexSky` (resource): `day() dawn() sunset() overcast() night()`, `named("low evening sun")`, fields `top horizon ground sun:
Color, sun_lux, sun_direction, clouds, fog_start, fog_end`. A new sky glides in within about 3 seconds, a new map has its
light at once. The day goes by with `*sky = DexSky::day().towards(&DexSky::sunset(), part);`, `part` 0 to 1.

`DexWeather` (resource): `clear() rain(s) snow(s) fog(s) dust(s) leaves(s) fireflies(s)`, `named("light snow")`; fields of the same names,
`storm` (lightning and thunder), `wet`, 0 to 1, and `wind: Vec2`. The game's `DexSky` stays as it is under the weather.

The camera is `Query<&mut Transform, With<DexCamera>>`; no second `Camera3d` for the main view, no second sun (`DexSun`).

`DexOwnSky` (resource): `app.insert_resource(DexOwnSky)` in the plugin of the game, for the whole game, when a system paints sun, sky, clouds, fog and
exposure itself. Today that is only the ocean with `OceanPlugin { light: OceanLight::Ocean }`. The host then makes no sun, no sky and no fog and
dresses no camera. `DexSky` follows the brightest `DirectionalLight` by itself, for lamps, effects, sounds and films; the game does not set it, and
`DexWeather` still rains but does not change that sky. The time of day is set in one place only, `OceanSky`. Such a sun is as strong as the real one: lamps,
`PointLight`s and glowing things made for the light of the host look dark beside it by day.

A system that sets `Msaa` at a camera, as the ocean does with either light, takes the averaging of pictures of the realistic look away there, and the host
removes what belongs to it.

## 5. Effects

- `burst(&mut Commands, name: &str, place: Vec3, size: f32) -> bool`, `size` = metres across: grenade 2, tank 5, house 12.
- `burst_towards(&mut Commands, name: &str, place: Vec3, direction: Vec3, size: f32) -> bool`: muzzle, sparks off a wall.
- Names: `explosion fire smoke dust sparks muzzle splash magic heal pickup leaves debris wood snow poof blood lightning poison holy shadow`. Similar words work;
  an unknown one shows dust and answers `false`. A burst whose sound the game has no file for is silent; `LACKS` names those.
- Smoke thins out right before the camera.
- `DexEmitter::new(name: &str, size: f32)`: a component, goes on while the entity lives: smoke, fire, sparks, magic, dust, splash, leaves, snow,
  lightning, poison, holy, shadow.
- `mark(&mut Commands, name: &str, place: Vec3, size: f32)`: scorch, crack, puddle, blood, ash; fades after a minute.
- `shake(&mut Commands, place: Vec3, strength: f32)`: 0 to 1, only for things without a burst.
- `DexFeel { shake: f32, blood: bool }` (resource): how it is meant in this game; blood is off, then it is dust. What the player turned off (`DexCalm`) comes on top.
- Rings on the ground, in a game whose screen DEX draws: `hud.ring(key, Ring::new(place, metres).tone("good"))` every frame, `place` = where it stands, not its middle; see docs/HUD_STEP.md.

## 6. Sound

`play_at(&mut Commands, name: &str, place: Vec3)`, `play_sound(&mut Commands, name: &str)` (for the player, both ears),
`play_music(..name)`, `play_ambience(..name)` (one at a time, cross-faded), all `-> bool`; `stop_music(&mut Commands)`.
`DexLoop(&'static str)` on an entity: a loop that follows it. `DexVolume { all, effects, music, ambience, voices, menu }`: 0 to 1;
after `play_rounds` the settings set it.
Names are those of `scene::SOUNDS` without the version number. A name that none of them fits word by word is silent, `false` and a line in the
log: another sound in its place would be a wrong one. Surroundings of a map end in its name ("ambience-frozen-river"); `spawn_map` starts them.
`music-menu` is for the title screen: after `play_rounds` the host plays it there, else it only plays when asked for. The music steps back while much happens; `win` and `lose` last 4.5 s.
`DexEars` (resource) says where one hears from; without a word from the game it is near what the camera looks at.

## 7. Chance and memory

- `DexDice` (resource): `new_round()`, `lineup(3) -> usize` (never the one of the round before), `roll()`, `range(0.5, 2.0)`, `whole(1, 6)`,
  `chance(0.3)`, `pick(&list)` (ends the game when the list is empty), `pick_or_none(&list) -> Option`, `shuffle(&mut list)`, `round() -> u64`.
  New in play, always the same in tests and films.
- `remember(name: &str, value)`, `recall(name: &str) -> Option<serde_json::Value>`, `forget(name: &str)`: outlive the program
  (`%APPDATA%/cinti-dex games/`, elsewhere with `DEX_SAVE_DIR`); in tests and films in memory only. A game with a new name takes its folder along: a small file in it has the id of the project. A value over 1 MB is refused (the
  log says so). A save that fails is tried again; two copies of a game keep each other's values.

## 8. Tested and filmed

- `DexPlaytest { state: String, actions: Vec<(String, String)>, inbox: Vec<String> }`: every frame the truth as a JSON object, what a
  player can do now, and what the tester picked. Keys, mouse and `inbox` go through the same code. A button of the drawn screen
  (`hud:<button>`) never lies in `inbox`: the host presses it, and it arrives as a `HudClick` like the click of a person.
- With `play_rounds` the host tells `phase`, `round`, `result`, `map`, `round_things` (how many things this round has in the world: the tester starts
  a map several times and sees whether it grows) and `pointer` ("free", "caught", "hidden") by itself.
- A game with `.saves(..)` tells `saves`: `last` (things, bytes, `ms` the picture waited), `left` (types that cannot be kept), `back` (after Continue: `found`, `made`, `went`, `odd`, `differs`, `lacks`, `twice`), `news`.
  `server/save_test.py` plays, does some of what the game offers, pulls the plug, opens the game again and compares. When nothing had changed before, it says so and praises nothing.
- Put the open page into the state (`hud.screen` does it for a drawn screen) and a clock of the round (`seconds`, `time_left`): by
  them a test sees that a page opened, and that the round goes on after a pause.
- The state is told in `Last`, after everything of this picture has happened. POST /act answers `{"ok", "action", "number"}`; GET
  /handled answers `{"frames", "accepted", "handled", "left"}`: the told state shows all that the actions up to number `handled` did,
  `left` are names the game has not taken out of `inbox` yet. It counts pictures and not seconds, so it is true while the game is
  paused or slow. When 128 actions are waiting, the next one is refused with `"ok": false`.
- `DexFilm { filming: bool, focus: Option<Vec3>, radius: Option<f32> }`: while `filming` nobody sits there: no title, the player's
  side acts by itself. `focus` and `radius`: the most interesting place now.
- A film made twice is the same film: while the models load the game stands still, then the clock begins at 0.1 s, systems run one after
  the other, and `DexDice` begins the same. Keep it so: no `HashMap` whose order matters, no clock of the computer, no `Entity` as a
  seed (`actors::DexNumber(u32)` counts the models as they are spawned).
- While it is filmed the game writes `story.json` beside the pictures (`witness.rs`): every change of `DexPlaytest.state`, every effect
  of `fx`, who strikes, is hit and falls, who is in the picture and how large, where the largest things are (`boxes`: left, top, right,
  bottom, and 1 when it moves), what the player does (with the words of `play.actions`, so write those as a player
  would say them), and which parts of the picture the panels take. You do nothing for
  it. The words of the trailer may only speak of what stands there, so give facts the names a player would use (`zones_held`,
  `eggs_collected`, `gate_open`).
- `DexHeard { counts, most_at_once, music, ambience }`: what was to be heard; also GET /sounds of the bridge.
- `offer_maps(app, &["Ruined City", "Frozen River"], start_map)`: with `fn start_map(world: &mut World, name: &str)` a test or a film
  begins any map at once (`start_map:<name>` as an action, GET /maps lists them). Nobody can call it in a game that is played.
- `DexGoal(Vec3)` on whoever is under way; who has one and stays on one spot for 8 seconds is counted as stuck.
- GET /census (`census.rs`, read by `server/census.py`): what stands, moves, bursts and is heard, where the ground is bare, who is stuck.
  `around` is "" under the sky, "indoors" or "under water": there bare ground and a quiet minute are meant. `cast_moving_share` leaves out
  the passers-by and animals of `spawn_life`. It counts only under the bridge and in films (`census.json` beside the frames); in a normal game it does nothing.
- GET /program (`program.rs`): the number of the build, whether it is a window, its size, how large the screen draws everything, the icon.
  Under a test, in films and for photos it stays a window of the size that was asked for. `DEX_WINDOW=full` shows a test what a player sees,
  `DEX_WINDOW=full@1.5` the same on a screen set to 150 percent, `DEX_WINDOW=window` keeps a window also without the bridge. Nothing ever
  waits for a click there: what a player would read in a box stands in the log behind `DEX_SAYS`, and the program ends with code 3, or with 101
  when it fell over.
- `picture:<name>` as an action writes one picture into the folder `DEX_PICTURE_DIR` (`photo.rs`), only under the bridge. `DEX_PICTURE_FIRST=8` takes ten a
  second of the first eight seconds: the name says after how many milliseconds, and whether the window was open ("at-01240-open.jpg").
- Under the bridge the pointer stays 0.6 s where the tester pointed last, although the real mouse lies elsewhere (`photo.rs`).

## 9. Robust

A command for an entity that is gone is a line in the log. Conflicting queries (B0001, B0002), a missing resource and `unwrap()` on
nothing end the program with exit code 101; the log names system and component. So does `dice.pick()` with an empty list.

# Behind it: how the parts hand over

template -> `cast_finder.assets_for` -> blueprint -> `BevyAdapter.import_assets` -> `src/scene.rs`, `src/places.rs` -> host -> game

- **Template** (`game_template.py`, `template_life.py`): `cast.items[*].calm, notices, does, gives_up`, `world.life`, `world.maps[*].weather`, `play.beats`,
  `play.first_steps`. `game_template.filled(template)` gives an older one all of them, without an AI.
- **Plan** (`build_agents.py`): every job names its `sounds`, `effects` and `reacts` (or `["none: why"]`).
- **Finder** (`cast_finder.py`, `cast_world.py`, `cast_places.py`, `sound_finder.py`): entries with optional `x-` keys: `x-role`, `x-looks-of` (another look of this role),
  `x-map` / `x-maps` (none = everywhere), `x-use` ("life", "backdrop"), `x-animal` with `x-moves, x-body, x-clips` (`animal_models.py` makes it),
  `x-ground` and `x-brightness`, and for sounds `x-sound, x-when, x-who, x-clip, x-wish` (the words of the plan it answers) and `x-level` (softer than usual). `missing(template, assets)` lists what DEX has no model for:
  better none than a wrong one. `cast_lacks.lines` says it in sentences (also what is only nearly right, `x-note`). A template in German,
  Spanish, French, Italian, Portuguese or Russian is read through `cast_languages.in_english`; its `english` fields win. Colours that the
  template asks for choose the palette picture (`cast_colour.py`), `x-holds` is the weapon (`cast_hands.py`).
  How somebody is made to fit the words ([`CAST.md`](CAST.md)): `x-wears` hair and face, `x-dye` painted clothes, `x-size`, `x-long`, `x-lay` sizes and flat things, `x-line` one of several in a line;
  what is left to tell: `x-seen, x-differs, x-asked, x-instead, x-shape`. Fetched for one thing a place names: `x-fetched, x-called, x-put` (floor, on, wall, ceiling, flat), `x-where, x-count, x-place, x-rests` (how high things stand on it, as a part of its height, when its back is higher: the hob of a stove). The first-named kind of place decides the ground of a map ("farm village, a wood behind" is a farm).
- **Import** (`bevy_adapter.py`): `night_lights.py` puts the light picture of a pack beside its colour picture (`glow` in the manifest, `scene::GLOWS`).
  When `scene.rs` gets new data, raise `SCENE_FORMAT` in `bevy_adapter.py` and `scene.rs.tmpl`; an old project gets it from its last manifest.
- **Finished models** (`ready_models.py`): a folder of `GameReady` with an `index.json` (`cinti-dex.game-ready/1`). An entry whose `dex.pack_id`
  is that folder and `dex.member_path` the file goes into the game as it is, without Blender: its own materials (`texture: ""`), its real
  size, its far shape (`far`). `tools/trees` makes such a folder.
- **The program** (`game_face.py`, `windows_program.py`): before each build `Bevy/build.rs` and `Bevy/face/` are written: icon, name, number
  (`DEX_GAME_VERSION`, read as `program::VERSION`) and language. After it DEX reads out of the finished program which files it needs from Windows,
  and writes over the name of whoever built it: the compiler leaves the paths of its folders in there.
- **The file for the player** (`game_package.py`): one folder "Example Game 3" with "Example Game.exe". `assets/parts.txt` lists its files
  with their sizes and a sum over eight places of each; the program looks at that when it starts, for two seconds at the most. A file that
  was changed between those places is not noticed. Without the list, as in a project folder, it only asks for `assets`.
- **Lock file**: a project whose `Cargo.lock` names another Bevy than the shared cache takes the shared one at the next build and keeps
  its own beside it as `Cargo.lock.before`; otherwise the engine would be compiled once more.
- **Films** (`film.py`): `film(.., kind="fly" | "play", frames, fps, out_dir, size, actions)` writes `frame-00001.png`... and `sounds.json`; `film.encode(frames_dir, out)` mixes the sound.
  `rehearse(.., actions, seconds)` plays the same round without drawing (`--film-until S`; about 40 s for a minute of play) and returns its
  `story` and `settled`, the second from which on everybody stands in his place. `film_shots(.., shots, actions)` films several pieces of
  that round in one run (`--film-shots FILE`), each `{from, seconds, view, at, size, way}` into a folder `take-01`... of its own with its
  own `sounds.json` and `story.json`. `view`: `game` (the whole screen), `clean` (the game's camera without its panels), `near` (a
  camera beside `at`, where the view is free; with `way`, `[[second, x, y, z], ...]`, it goes along there) or `fly`. The same actions
  and pictures a second give the same round, so what the rehearsal saw at a second is in the film at that second. `crowd`
  (`film_scenes.foreseen` fills it from the rehearsal) tells `near` and `fly` who will stand where and what is moved (a flag that is
  raised, a ship of the game's own shapes that flies), four times a second and each with a number of its own, so that nothing gets in front of
  the camera at any moment and it goes through nothing. Both tries of a film that breaks off together have the time of one. A game that falls over while it is filmed ends by
  itself after `FELL_OVER_SECONDS`.
- **Which flight** (`film.rs`, `views.rs`): over an open world `fly` is one wide flight. Where there is no way for one, it is two or three calm views
  from near instead, cut one after the other: the first is nearly what the player sees, the others go to faces, a lamp, what lies on
  the table. That is decided by the place and not by the kind of game: indoors, a hall whose own walls and ceiling hide nearly everybody from outside, everybody close
  together and the game's own camera near, a level seen from the side; without a
  ground (space, the sea) the wide flight is taken only when it shows no more nothing than the game itself. Every place for the camera is tried with rays of sight against the real
  shapes: nothing in the way, no wall near, no more of the bare nothing than in the game's own picture. Whoever walks is found again by the rehearsal (`crowd`),
  and the camera goes along with him, also with a ship or a ball of the game's own shapes; one of the views goes along with the player just as the game's own camera does.
  A view without anybody counts little when the game itself shows somebody, least of all in space, and a crate that no lamp reaches is not gone to. In a level from the side somebody is shown whole,
  with the steps around him. Where there is nothing else to see, one view goes on instead of a cut to the same. `looks` (also from `foreseen`) says how the game itself
  looked at its world in the rehearsal (first the look at the second the shot begins, never one of the first second, and only as long as its camera does not jump to another room), `show` names roles to go to first, `cut` the second at which the piece for the trailer begins, and `turn: 1` asks for another
  film than the one before. `film.json` tells under `flights` what each view shows, how much of it is `bare` and how many people are in it (`folk`; `own_folk` in the game's own picture), and `seen`: how large a part of the people can be seen from outside, 0 to 1.
  Below 0.2 (`HIDDEN` in `views.rs`) the place counts as a closed hall and is filmed from near.
- **A film that breaks off**: `film_shots` keeps the pieces that are whole and films only the rest once more; `broke` in its answer says why the game ended. Every run keeps a log of
  its own in `evidence/bevy` (`bevy-film-*.log`, the last ten). Without a window nobody waits for the graphics card, so the host does it itself while it films (`wait_for_the_card`): else
  the pictures lie in the memory until it is full, and the game ends with exit code 1.
- Run a game yourself only with `DEX_BRIDGE_PORT` set or as a film: otherwise it plays on the loudspeakers of this PC.
- `DEX_CARGO_CACHE`: the compiled Bevy all projects share (default `%LOCALAPPDATA%/cinti-dex/bevy-build`, "off" = one per project).
