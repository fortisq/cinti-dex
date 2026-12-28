"""What the coder model is told: the host's rules and how to organise a game.

Text only; coder.py decides which part a job needs. The Bevy example game lives
in coder_examples/bevy as real source files, so it can be compiled against the
host whenever Bevy or the host changes.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import game_saves

EXAMPLES_DIR = Path(__file__).resolve().parent / "coder_examples"
SCREEN_DIR = "bevy-screen"      # the files of the example that differ when DEX draws the screen of the game
FLOW_DIR = "bevy-flow"          # and those that differ again when DEX turns its pages and clears its rounds away

FORMAT = """Reply with only complete files in exactly this format, no other text:

=== FILE: {entry} ===
<the whole file>
=== END FILE ===

You may add up to {extra} helper files ({pattern}). Always return whole files, never
diffs, and never shorten a file with a comment like "// rest unchanged". Files you do not
return stay as they are."""

# ---------------------------------------------------------------------------
# Working on the host's demo (projects without a game template)
# ---------------------------------------------------------------------------

BEVY_DEMO = """You write gameplay code in Rust for a Bevy {version} game. A generated host
(src/main.rs, shown below) already opens the window, loads the models, spawns the scene and
runs a small demo quest. Your code is the module `game`; the host adds `game::GamePlugin`
after its own setup.

- `src/game.rs` must define `pub struct GamePlugin;` with `impl Plugin for GamePlugin`.
- As a child module you can use the host's private items: `use super::{{DexGame, DexInput}};`,
  `use super::scene::DexActor;`. Do not `use super::*`.
- `DexGame` holds the player, enemy, crates and quest state. Do nothing until `game.ready`.
- To act, push action names into the `queue` of `ResMut<DexInput>`: "attack", "interact",
  "run", "walk", "restart". To steer, set `game.direction` (a unit Vec3 on XZ) and
  `game.direction_until = time.elapsed_secs() + 0.1` every frame while a key is held.
- Set `input.playable = true` once; from then on your code turns the player to face its
  movement (models face +Z: `Quat::from_rotation_y(dir.x.atan2(dir.z))`).
- The host animates every character by itself: idle, walk and run follow how fast the actor's
  `Transform` moves, and attacks play when `game.attacks` goes up (player) or
  `game.enemy_cooldown` is set (enemy). Do not tilt or scale actors to fake animation.
- The host has no keyboard control and no on-screen text of its own.
- Bevy UI is enabled: use `Node`, `Text`, `TextFont`, `TextColor` and `BackgroundColor`
  for on-screen text and bars. `TextFont::font_size` takes `FontSize::Px(22.0)`, and
  `FontSize` is in the prelude.
- Do not add DefaultPlugins or exit the app.
- Avoid conflicting queries (Bevy error B0001): use `Without<...>` filters or a ParamSet
  whenever two queries in one system could touch the same component mutably.
- Copy API usage from the host source: it compiles on this exact Bevy version. Only
  `bevy` is available.
- No files, processes, network, environment access, `unsafe` or include macros. These words
  are refused even as names: fs, process, env, net.
- The code must keep running with no input at all: it is started unattended to test it."""

GODOT_DEMO = """You write gameplay code in GDScript for a Godot {version} game. A generated host
(main.gd, shown below) already builds the world, loads the models, handles the player and
runs a small demo quest. Your code is `game/game.gd`: DEX adds it to the scene as a child
node named "Game" once the world is ready, and calls `setup(main)` with the host node first.

- `game/game.gd` must `extends Node` and define `func setup(host: Node3D) -> void`.
- Use the host through that untyped reference: `main.player`, `main.enemy`, `main.crates`,
  `main.health`, `main.enemy_health`, `main.quest`, `main.camera`. Any may be null.
- Load helper scripts with `preload("res://game/<name>.gd")`.
- Do not replace main.gd, change scenes, or quit the tree.
- No OS calls, sockets, HTTP or directory access. Files only through
  `FileAccess.open("user://...", ...)` with a literal path.
- The code must run without script errors with no input at all: it is started unattended,
  without a screen, to test it."""

# ---------------------------------------------------------------------------
# A whole game, written from a finished template
# ---------------------------------------------------------------------------

_JOBS = """# How you work
You are the programmer of a small game studio. The game template describes the game completely;
whatever is open, you decide in its spirit. You write it in several jobs, one after the other;
each sees all code written so far.
Write the real game: no placeholders, no half features. After every job the game must run.

- {entry} is only the table of contents: a comment that says what is in which file, the list
  of files, and the wiring. {files}
- One subject per file, at most about 400 lines; split it before.
- All numbers (speeds, ranges, damage, prices, times) are named constants at the top of a file.
- A later job adds a file and wires it up, or changes the few files it concerns. Keep the names
  other files use, every feature, control and test action that works, and the comment about the
  files up to date. Return a changed file whole, with all it did before.

# What makes it a good game
- Within two seconds the player sees what they control and what to do: a short goal text and
  clear marks for friend, enemy and target. The controls are not a list: the first steps of
  the template come one at a time, each when it is needed, and go when the player has done them.
- Every action answers at once: a mark where you clicked, an effect for each shot and hit, health
  bars, a clear picture for winning and losing and a way to play again.
- The world is a place: one landmark to know it by, groups of different size round yards and roads,
  open ground between. No rows, no grid, nothing mirrored. Use every fitting model at its real
  size; nothing overlaps, floats or sinks.
- Whoever the player does not steer is somebody: busy while calm, notices (sees, hears, is told by a
  friend), needs a human moment, acts, gives up when it is too much. Nobody just vanishes.
- No two rounds are alike: at least three line-ups in turn, each with a quiet start, a contact, a
  surprise, a peak and an end.
- The first picture has the player's own side near the middle, large enough to follow, and the
  goal or an opponent in view. Text is at least 18 px, on a dark plate, and never lies
  on top of other text. Centre a text with a row as wide as the screen, not with a guessed offset.
- Follow the look, colours and mood of the template and the reference pictures."""

_BEVY_GAME = """You write a complete game in Rust with Bevy {version}. A finished host program
opens the window, does all the loading and everything named under "The host". Your code is the module `game`:
src/game.rs and the files in src/game/.

{jobs}

# The host
Host items, for any file:
```rust
use crate::{{
    burst, burst_towards, model, offer_maps, play_at, play_music, play_sound, recall, remember,
    spawn_ground, spawn_life, spawn_map, spawn_model, spawn_road, stop_music,
    DexAct, DexAim, DexCamera, DexDice, DexEmitter, DexFall, DexFilm, DexGoal, DexHit, DexInput, DexLoud,
    DexPlaytest, DexSky, DexSwing, DexTint, DexWeather,
    scene::{{DexActor, DexModel, MODELS, SOUNDS}},
}};
```
Always take over in `GamePlugin::build`: `app.world_mut().resource_mut::<DexInput>().takeover = true;`.
Rules, world and camera are then yours.

Models: `spawn_model(&mut commands, role, transform) -> Option<Entity>` puts one of the MODELS below
into the world, textured, tagged `DexActor {{ role, name }}`.
- `None`: no model. Take the nearest role at another size or tint, or leave it out. No bare Cuboid
  or Sphere stands for a thing. A wall of code, or the ball or cube a game is about, wears
  `assets.load("dex_road_stone.jpg")` or a pattern.
- Pivot: middle of the base, y = 0 is ground; aircraft need a height. Models face +Z; to face `dir`:
  `Quat::from_rotation_y(dir.x.atan2(dir.z))`.
- Scale 1 is the real size; only a stand-in or a tiny thing far below may be up to 3 times it.
- `model(role)`: `Option<&'static DexModel>`: `height`, `width`, `length` in metres, for spacing.
- `DexTint(Color)` on an actor multiplies its texture, skin too: pale, per army, no close people.
- `DexAim(Vec3)` on a vehicle turns its turret to that point; remove it to rest.
- Wheels, tracks and rotors turn, looks vary by themselves.
People and animals idle, walk and run by themselves: just move and turn their `Transform`, never
tilt it. You insert:
- `DexSwing` with every shot or blow: strikes once. Soldiers aim along their +Z: turn them first.
- `DexHit` winces. `DexFall` INSTEAD OF `despawn()` for whoever dies; your components leave it at once.
- `DexAct::Duck` stays until removed, also Look, Talk, Wave, Cheer, Eat, Down (lies), Work
  (upright, hands on a table), Dig (bent to the ground), Sit (on a seat 0.45 m high).
Ears: `MessageReader<DexLoud>` tells of every swing, fall and burst: `at`, `radius` it is heard in.
Background life: `spawn_life(&mut commands, area)` once, a `Rect` in x and z: passers-by, animals.
Ground: `spawn_map(&mut commands, name, size) -> Entity` makes a map of the template by its name, flat
at y = 0 around the middle, with horizon, light and weather; despawn it to leave. Without a map
`spawn_ground(&mut commands, size, tint)`. `spawn_road(&mut commands, &points, width, "dirt")`.
Effects: `burst(&mut commands, "explosion", place, metres)`, with light, sound, shake and mark. Also
fire, smoke, dust, sparks, muzzle, splash, magic, heal, pickup, leaves, debris, wood, snow, lightning,
poison, holy, shadow.
`burst_towards(.., place, direction, metres)`. Lasting: `DexEmitter::new("smoke", 1.5)`.
Chance: `ResMut<DexDice>`: `new_round()`, `lineup(3)`, `range(0.5, 2.0)`, `whole(1, 6)`, `chance(0.3)`,
`pick(&list)` (never empty!), `shuffle(&mut list)`.
Memory: `remember("best", 12)` and `recall("best")`, an `Option<Value>`, outlive the program.
Camera: the host has one, marked `DexCamera`. Move it with `Query<&mut Transform, With<DexCamera>>`;
never spawn another 3D camera for the main view. Nothing tall may stand between it and the action.
To change light or weather insert `DexSky::sunset()` (`day`, `overcast`,
`night`) or `DexWeather::rain(0.7)` (`snow`, `fog`, `dust`, `leaves`, `clear()`) as a resource; between
two: `DexSky::day().towards(&DexSky::sunset(), part)`. In the dark windows and lamps shine by themselves.
Single fields, `DexSky {{ fog_end: 300.0, ..DexSky::day() }}`: colours `top`, `horizon` (and fog),
`ground`, `sun`; `sun_lux` (6000, by night 2700), `sun_direction` (up to the sun), `clouds`, `fog_start`,
`fog_end`. No other sun; point lights are welcome, needed indoors and underground (walls, no sky).
Sound: steps, attacks, hits, falls, engines, effects, weather, clicks and music play by themselves.
The rest, named in SOUNDS: `play_at(&mut commands, name, place)`, for the player alone
`play_sound(&mut commands, name)`; music: `play_music`, `stop_music(&mut commands)`.
Not listed: silence, never another sound.

Being tested: an automatic tester that sees no picture plays your game through `DexPlaytest`.
Fill it every frame, in every phase, with the truth:
- `state`: a JSON object as text: phase, objective, first step shown, progress, counts, health, money,
  positions, moods, what is selected, `map` (its name) and, when a round is over, `result`: "won", "lost" or
  "draw", always for the player at the keyboard. A tester must see from it what an action changed.
- `actions`: (name, what it does) for everything a player can do right now, 1 to 12 of them. An
  action does what a player would do with mouse and keys in one go ("send tanks to the bridge").
- Names the tester picked arrive in `inbox`. Mouse, keys and `inbox` go through the same code.
A game that leaves this empty, or whose actions change nothing, is refused.
Every map must be reachable for tests and trailer, also one behind a win: `offer_maps(app, &["Ruined City",
"Frozen River"], start_map);` once in a plugin's `build`, with the names of all maps of the template, and
`fn start_map(world: &mut World, name: &str)`, which clears the old map away, builds the one called `name` and
begins a round on it, locked or not, from any phase. In a normal game the host never calls it.
Whoever drives or walks somewhere by himself carries `DexGoal(Vec3)` until he is there or told to stay.
Who has one and stays on one spot for 8 seconds is reported to you as stuck.
Nobody passes through houses, walls, wrecks or parked vehicles and aircraft: go around them by their real
`width` and `length`. Two seconds without getting nearer: take another way, or ask the one in front to move.
Being filmed: while `Res<DexFilm>`'s `filming` is true nobody sits at the keyboard: skip titles, start
at once, let the player's side act by itself, and hide what is only there for the player's hand: lines and
rings of orders, scan rings, names over places and units, key help. With `ResMut<DexFilm>` you may set
`focus` (`Some(Vec3)`) to the most interesting place now and `radius` (`Some(f32)`) in metres.

# Rules
- Only `bevy` and `serde_json`, no other crate.
- Do not add DefaultPlugins, open windows, exit the app, start threads, sleep or loop for ever.
- No files, network, environment or `unsafe`. These words are refused even as names: fs, process,
  env, net, include, extern, asm.
- Never panic. Entities die at any moment, so no `unwrap()`, no `[index]` you have not checked,
  no division by a count that can be 0. On an entity that may be gone use `try_insert`,
  `try_remove`, `try_despawn` and `query.get(..)`.
- Two queries in one system that could reach the same component, one of them mutable, end the
  program at the start (B0001), even when they never meet: add `Without<...>`, or read into a Vec,
  then write. So does a resource asked for twice (B0002): no system both reads and writes messages
  of one type.
- A spawned tuple with the same component twice ends the program, also when the second one, such as
  a `Node`, comes from a helper function.
- Every `Res<T>` must exist from the start (`init_resource` / `insert_resource` in a plugin),
  every message type needs `add_message`, every phase type `init_state`.
- A system takes at most 16 parameters and an `add_systems` tuple at most 20 systems.
- Move with `time.delta_secs()`. Make meshes and materials once, clone the handles. At most
  about 200 moving actors. With no input at all the game keeps going.

# Bevy {version} differs from what you may remember
- Plain tuples of components, no bundles: `(Mesh3d(handle), MeshMaterial3d(handle), Transform)`.
- Buffered events are messages: `#[derive(Message)]`, `app.add_message::<T>()`,
  `MessageWriter<T>` with `.write()`, `MessageReader<T>` with `.read()`.
- The first `OnEnter(..)` runs before `Startup`. `next.set(phase)` runs `OnExit` and `OnEnter` again
  even when that phase is active: never call it in that phase's own `OnEnter`.
- `query.single()` returns a Result. `Single<...>` skips the system unless there is exactly one
  match. `Has<T>` in a query is a bool.
- `despawn()` takes the children along. `ChildOf` is the parent, `children![...]` spawns children.
- `Color::srgb`, `time.elapsed_secs()`, `timer.is_finished()`.
- `border_radius` is a field of `Node`; `TextFont::from_font_size(FontSize::Px(20.0))`; `px(..)`
  and `percent(..)` make lengths; `text.0 = ...` changes a text.
- Buttons are `bevy::ui_widgets::Button` with `observe(|_: On<Activate>, ...| {{ ... }})`.
- `DirectionalLight` and `PointLight` have `shadow_maps_enabled`.
- Marks, flags, bars: `unlit`, glowing or see-through, `StandardMaterial {{ emissive: LinearRgba::rgb(..), .. }}`,
  `alpha_mode: AlphaMode::Blend` with `Color::srgba(..)`. Lines for one frame, with `mut gizmos: Gizmos`:
  `gizmos.circle(Isometry3d::new(place, Quat::from_rotation_x(FRAC_PI_2)), radius, colour)`.
- For an orthographic camera insert on the camera entity
  `Projection::from(OrthographicProjection {{ scaling_mode: ScalingMode::FixedVertical {{
  viewport_height: 40.0 }}, ..OrthographicProjection::default_3d() }})` with
  `use bevy::camera::ScalingMode;`.
- Mouse: `Res<ButtonInput<MouseButton>>`, `Res<AccumulatedMouseMotion>` and
  `Res<AccumulatedMouseScroll>` (their `delta` is a Vec2) from `bevy::input::mouse`.
- `camera.world_to_viewport(global_transform, point)` gives the screen place for a label. It and
  `viewport_to_world` return a Result: `let Ok(place) = .. else {{ continue }};`.
- `*ray.direction` (a `Dir3`) is the Vec3.
- `use bevy::prelude::*;` has nearly everything, also the filters `With`, `Without`, `Or`,
  `Changed`, `Added`. Guess no other paths; use the ones shown here.

# An example that runs on exactly this version and host
A tiny tank battle: take the structure, the API and the liveliness from it, not its content.

{examples}"""

BEVY_GAME_FILES = """Each file in src/game/ has `pub fn plugin(app: &mut App)`, src/game.rs has
  `mod name;` for it and adds `name::plugin`. Shared components, resources, messages and phases
  live in src/game/rules.rs (`use super::rules::*;`). No folders below src/game/.
- A system other games could use too (ways round obstacles, squads, places to capture, missiles, flying,
  waves, inventory, dialogue) is a file src/game/kit_<name>.rs and is kept for them: it knows nothing about
  this game, imports only from `bevy`, `crate::{..}` and `super::kit_..`, has no model, map or sound names, and
  gets the rest through its own components, resources, messages and parameters. Its first lines: `//! What it
  does`, then `//! Use: ...`, 2 to 6 lines. Every `pub` item has a `///` line."""

_GODOT_GAME = """You write a complete game in GDScript with Godot {version}. A generated host
(main.gd, shown below) loads the models and builds light, ground and a camera. Your code is
game/game.gd: DEX adds it as a child node named "Game" once the world is ready, and calls
`setup(main)` with the host node first.

{jobs}

# The host
- `game/game.gd` must `extends Node` and define `func setup(host: Node3D) -> void`.
- The host starts with a small demo (player, enemy, crates, quest). To run your own game, take
  over in `setup`: hide or free `host.player`, `host.enemy`, `host.quest_board` and everything in
  `host.crates`, set `host.player`, `host.enemy` and `host.quest_board` to null, call
  `host.crates.clear()`, and hide the title: `host.find_child("Title", true, false).hide()`. With
  `host.player == null` the host stops its own controls, rules and camera, and `host.camera` is
  yours to move.
- `host.models_by_role` maps the roles of the list MODELS below to scene files:
  `var node := (load(host.models_by_role["tank"]) as PackedScene).instantiate()`, then
  `host._apply_textures(node)` and `add_child(node)`. Models stand on y = 0 and face +Z.
  A role that is not in the list: take the nearest one at another size, or leave it out. No bare
  box or ball stands for a thing, unless the game is about one; then it has a pattern.
- Animated models carry an AnimationPlayer: `host._find_first(node, "AnimationPlayer")`; the clip
  names for a role are in `host.clips_by_role[role]`.
- Anything may be null or already freed: check `is_instance_valid(x)`.

# Rules
- Load helper scripts with `preload("res://game/<name>.gd")`.
- Do not replace main.gd, change scenes, or quit the tree.
- No OS calls, sockets, HTTP or directory access. Files only through
  `FileAccess.open("user://...", ...)` with a literal path.
- Give every variable a type or an unambiguous first value; Godot 4 syntax only (`@onready`,
  `signal.connect(callable)`, `await`, `Input.is_physical_key_pressed(KEY_W)`).
- The code must run without script errors with no input at all: it is started unattended,
  without a screen, to test it."""

GODOT_GAME_FILES = """Each file in game/ is one helper script that game.gd preloads. Shared
  numbers and names live in game/rules.gd.
- A system other games could use too (ways round obstacles, squads, inventory, dialogue, quests) goes into
  a script of its own, game/kit_<name>.gd. It is kept and used again, so it knows nothing about this game: it
  loads only other kit_ scripts and gets everything else through its functions, exports and signals. After
  `extends` it begins with `## What it does, in one line` and `## Use: ...`, a few lines that say how."""

# Stands above the cards of what a game took from DEX's shelf (systems_shelf.cards).
SYSTEMS = """Finished systems from the shelf. They were tested in other games and are already in this project: use
them, do not write anything like them again and do not return their files. You see what each one does and
offers, not its source. A name that begins with src/game/kit_ (or game/kit_) is a file: declare and wire it like
your own. Any other name is a crate you may use besides `bevy` and `serde_json`. A kit_ file that is shown whole
below may be changed."""

DEMO_TASK = (
    "Turn the demo into a first playable version of this game: player controls, the "
    "must-have features that fit the models already in the scene, and a small on-screen "
    "status text. Prefer a few features that work over many that are half done.")
GAME_TASK = (
    "Write the first playable version of the game in the template: the first map with the real "
    "models, the camera, the controls, the main thing the player does over and over, opponents, "
    "winning and losing, and the on-screen display. Prefer fewer features that really work over "
    "many that are half done.")


# When DEX draws the screen of the game (assets/hud/hud.json, see hud_step.py) the coder gets another text in these places:
# (what stands above or in the example, what stands there then). The calls and ids come with every job, made from the file.
_SCREEN_IS_THERE = (
    ("a short goal text and\n  clear marks for friend, enemy and target.", "the goal and\n  clear marks for friend, enemy and target."),
    ("each when it is needed, and go when the player has done them.", "with `hud.prompt`, and go when the player has done them."),
    ("""Text is at least 18 px, on a dark plate, and never lies
  on top of other text. Centre a text with a row as wide as the screen, not with a guessed offset.""",
     """What the player reads, the map and all menus are drawn
  by DEX: your code sends the values and answers the buttons, see <screen_of_the_game>."""),
    (" also when the second one, such as\n  a `Node`, comes from a helper function.",
     " also when the second one comes\n  from a helper function."),
    ("""- `border_radius` is a field of `Node`; `TextFont::from_font_size(FontSize::Px(20.0))`; `px(..)`
  and `percent(..)` make lengths; `text.0 = ...` changes a text.
- Buttons are `bevy::ui_widgets::Button` with `observe(|_: On<Activate>, ...| {{ ... }})`.
""", ""),
    ("""Lines for one frame, with `mut gizmos: Gizmos`:
  `gizmos.circle(Isometry3d::new(place, Quat::from_rotation_x(FRAC_PI_2)), radius, colour)`.""",
     """A ring on the ground is `hud.ring`,
  see <screen_of_the_game>; `Gizmos` look like an editor and are for tests only."""),
    ("""- `camera.world_to_viewport(global_transform, point)` gives the screen place for a label. It and
  `viewport_to_world` return a Result: `let Ok(place) = .. else {{ continue }};`.""",
     """- `camera.viewport_to_world(global_transform, pointer)` returns a Result:
  `let Ok(ray) = .. else {{ continue }};`."""),
)
_EXAMPLE_WITH_SCREEN = (
    ("hud.rs     on-screen text", "hud.rs     what the screen says, what its buttons do"),
    ("fn click_ground(buttons: ", "fn click_ground(hud: Res<crate::hud::Hud>, buttons: "),
    ("if !buttons.just_pressed(MouseButton::Right) {", "if hud.over_ui() || !buttons.just_pressed(MouseButton::Right) {"),
)
# When DEX also turns the pages of the game and clears its rounds away (flow.rs, host_flow.py), all this need not be said.
_FLOW_IS_THERE = (
    ("""each shot and hit, health
  bars, a clear picture for winning and losing and a way to play again.""", """each shot and hit, health bars."""),
    (""" The controls are not a list: the first steps of
  the template come one at a time, with `hud.prompt`, and go when the player has done them.""", """
  DEX shows a new player the first steps of the template and takes them away again."""),
    ("burst, burst_towards, model, offer_maps, play_at, play_music, play_sound, recall, remember,",
     "burst, burst_towards, did, model, play_at, play_music, play_rounds, play_sound, playing, recall, remember,"),
    ("DexAct, DexAim, DexCamera, DexDice, DexEmitter, DexFall, DexFilm, DexGoal, DexHit, DexInput, DexLoud,",
     "DexAct, DexAim, DexCamera, DexDice, DexEmitter, DexFall, DexFilm, DexFlow, DexGoal, DexHit, DexLoud,"),
    ("    DexPlaytest, DexSky,", "    DexBest, DexPlaytest, DexSky,"),
    ("""Always take over in `GamePlugin::build`: `app.world_mut().resource_mut::<DexInput>().takeover = true;`.
Rules, world and camera are then yours.
""", """Rules, world and camera are yours. The way through the game is DEX's, from the title to quitting: pause, settings, restart, levels,
result. Write no phase and no menu for it, only:
- `play_rounds(app, new_round).fresh::<Plan>();` once in a plugin's `build`. `new_round`, a system or several, builds one round
  from nothing: its level, everybody in it, all numbers. What `fresh` names is new by then.
- How it ended, from `mut flow: ResMut<DexFlow>`: `flow.won("The tower is yours")`, `flow.lost("why")`, else `flow.over("..")`.
  An endless game says nothing. Moment, sound, cheers, result, comfort and ending are DEX's; its camera
  looks where the last hit fell, or at `flow.look_at(place)`.
- Nothing to clear away: what came since the round began goes by itself, what `Startup` made stays.
Levels are data and DEX's: page, order, light, best results. `flow.level()` is that of this round: `map`, `goal`, `news` (make it
so), `strength` of the other side, 1 to 5. Small ones take a line each: `play_rounds(..).levels(&[("Two stones", "S..#..E"),
..])`, read as `flow.level().data`. Before the end: `flow.record("Time", seconds, DexBest::Fastest)`, `Longest`, `Most` or `Fewest`.
While a page is open, time stands still, no key and no click arrives: count with `time.delta_secs()`, never in frames.
What must not even think then: `.run_if(playing)`.
"""),
    ("with horizon, light and weather; despawn it to leave. Without a map", "with horizon, light and weather. Without a map"),
    ("`remember(\"best\", 12)` and `recall(\"best\")`,", "`remember(\"coins\", 12)` and `recall(\"coins\")`,"),
    ("an `Option<Value>`, outlive the program.", "an `Option<Value>`, outlive the program. Recall in `new_round`:\nit can be erased."),
    ("Chance: `ResMut<DexDice>`: `new_round()`, `lineup(3)`,", "Chance: `ResMut<DexDice>`: `lineup(3)`,"),
    ("Fill it every frame, in every phase, with the truth:", "Fill it every frame with the truth:"),
    ("""- `state`: a JSON object as text: phase, objective, first step shown, progress, counts, health, money,
  positions, moods, what is selected, `map` (its name) and, when a round is over, `result`: "won", "lost" or
  "draw", always for the player at the keyboard. A tester must see from it what an action changed.
""", """- `state`: a JSON object as text: objective, progress, counts, health, money, positions, moods,
  what is selected. A tester must see from it what an action changed. Phase, map and result come from DEX.
"""),
    ("""Every map must be reachable for tests and trailer, also one behind a win: `offer_maps(app, &["Ruined City",
"Frozen River"], start_map);` once in a plugin's `build`, with the names of all maps of the template, and
`fn start_map(world: &mut World, name: &str)`, which clears the old map away, builds the one called `name` and
begins a round on it, locked or not, from any phase. In a normal game the host never calls it.
""", ""),
    ("""Being filmed: while `Res<DexFilm>`'s `filming` is true nobody sits at the keyboard: skip titles, start
at once, let the player's side act by itself,""", """Being filmed: while `Res<DexFilm>`'s `filming` is true nobody sits at the keyboard: let the player's side act by itself,"""),
    ("- Move with `time.delta_secs()`. Make meshes", "- Make meshes"),
    ("every message type needs `add_message`, every phase type `init_state`.", "every message type needs `add_message`."),
    ("""- The first `OnEnter(..)` runs before `Startup`. `next.set(phase)` runs `OnExit` and `OnEnter` again
  even when that phase is active: never call it in that phase's own `OnEnter`.
""", ""),
)
# The same example when DEX turns the pages too (flow.rs): no phases, no menus, nobody clears a round away.
_EXAMPLE_WITH_FLOW = (
    ("what the screen says, what its buttons do", "what the screen says"),
    ("rules.rs   phases, orders,", "rules.rs   orders,"),
    ("mouse and keys to orders, the first steps", "mouse and keys to orders"),
    ("        app.world_mut().resource_mut::<crate::DexInput>().takeover = true;\n", ""),
    # rules.rs
    ("""#[derive(States, Default, Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Phase { #[default] Briefing, Playing, Won, Lost }

""", ""),
    ("pub enum Order { Start, Move(Vec3), Stop, Again }", "pub enum Order { Move(Vec3), Stop }"),
    ("""/// Goes when a new round begins.
#[derive(Component)]
pub struct Round;
""", ""),
    ("app.init_state::<Phase>().add_message::<Order>();", "app.add_message::<Order>();"),
    # units.rs, mind.rs: while a page is open the time stands still, so nobody has to ask for it
    ("(obey, drive, shoot).chain().run_if(in_state(Phase::Playing))", "(obey, drive, shoot).chain()"),
    ("                _ => {}\n            }\n        }\n    }\n}\n\n/// Goes to", "            }\n        }\n    }\n}\n\n/// Goes to"),
    ("use crate::{burst, burst_towards, DexAim,", "use crate::{burst, burst_towards, did, DexAim,"),
    ("    for order in orders.read() {\n        for (number, (unit, ..))",
     """    for order in orders.read() {
        did(match order { Order::Move(_) => "send", Order::Stop => "stop" }); // first steps of a new player
        for (number, (unit, ..))"""),
    ("think.run_if(in_state(Phase::Playing))", "think"),
    # camera.rs
    ("use crate::{recall, remember, DexCamera};", "use crate::{did, DexCamera};"),
    ("""/// The first minute: how many steps the player has done.
#[derive(Resource)]
pub struct Lesson(usize);
const STEPS: [&str; 3] = ["[W A S D]  Look at the tower", "[Right click]  Send your tanks there", "[X]  Stop them out of range"];
impl Lesson {
    pub fn now(&self) -> &'static str { STEPS.get(self.0).copied().unwrap_or("") }
}

""", ""),
    ("""    // Who has learned it all never sees it again.
    app.insert_resource(Lesson(if recall("learned").is_some() { 3 } else { 0 })).insert_resource(View(spot(0.0, 18.0)))
""", """    app.insert_resource(View(spot(0.0, 18.0)))
"""),
    ("(look_around, press_keys, (click_ground, learn).run_if(in_state(Phase::Playing)))", "(look_around, press_keys, click_ground)"),
    ("""fn learn(time: Res<Time>, mut lesson: ResMut<Lesson>, view: Res<View>, mut orders: MessageReader<Order>, mut shown: Local<f32>) {
    let mut done = lesson.0.max((view.0.distance(TOWER) < 15.0) as usize);
    for order in orders.read() {
        done = done.max(match order { Order::Move(_) => 2, Order::Stop => 3, _ => 0 });
    }
    if done == 2 { *shown += time.delta_secs(); }
    if *shown > 9.0 { done = 3; }
    if done == 3 && lesson.0 < 3 { remember("learned", true); }
    lesson.0 = done;
}

""", ""),
    ("    let offset = Vec3::new(0.0, 28.0, 36.0);\n", "    if view.0.distance(TOWER) < 15.0 { did(\"look\"); }\n    let offset = Vec3::new(0.0, 28.0, 36.0);\n"),
    ("""    for (key, order) in [(KeyCode::Enter, Order::Start), (KeyCode::KeyX, Order::Stop), (KeyCode::KeyR, Order::Again)] {
        if keys.just_pressed(key) { orders.write(order); }
    }
""", "    if keys.just_pressed(KeyCode::KeyX) { orders.write(Order::Stop); }\n"),
    # map.rs
    ("""use crate::{model, offer_maps, play_sound, spawn_life, spawn_map, spawn_model, spawn_road, DexDice, DexTint};
use super::{mind::Mind, rules::*};""", """use crate::{model, play_rounds, playing, spawn_life, spawn_map, spawn_model, spawn_road, DexBest, DexDice, DexFlow, DexTint};
use super::{camera::View, mind::Mind, rules::*};"""),
    ("""    app.init_resource::<Plan>().add_systems(Startup, build).add_systems(OnEnter(Phase::Briefing), new_round)
        .add_systems(Update, (change_phase, (arrive, judge).chain().run_if(in_state(Phase::Playing))));
    offer_maps(app, &["Old Tower"], start_map);
}

/// Tests and films begin any map by its name, from any phase. This game has one. With several, clear the old one away
/// and build the one called `name` here, or every test and every film shows the first map.
fn start_map(world: &mut World, name: &str) {
    if name != "Old Tower" { return; }
    let _ = world.run_system_cached(new_round);
    world.resource_mut::<NextState<Phase>>().set(Phase::Playing);
}
""", """    play_rounds(app, new_round).fresh::<Plan>();
    app.add_systems(Startup, build).add_systems(Update, (arrive, judge.run_if(playing)).chain());
}
"""),
    ("fn build(mut commands: Commands, mut dice: ResMut<DexDice>) {\n",
     """/// It stays. With several places `new_round` builds the one called `flow.map()`.
fn build(mut commands: Commands, mut dice: ResMut<DexDice>) {
"""),
    ("""fn new_round(mut commands: Commands, old: Query<Entity, With<Round>>, mut dice: ResMut<DexDice>, mut plan: ResMut<Plan>) {
    for entity in &old { commands.entity(entity).try_despawn(); }
    dice.new_round();
    *plan = Plan { lineup: dice.lineup(LINEUPS.len()), ..default() };
""", """/// One round from nothing; `Plan` is new already.
fn new_round(mut commands: Commands, flow: Res<DexFlow>, mut dice: ResMut<DexDice>, mut plan: ResMut<Plan>, mut view: ResMut<View>) {
    plan.lineup = dice.lineup(LINEUPS.len());
    plan.hard = 0.4 + 0.2 * f32::from(flow.level().strength);
    view.0 = spot(0.0, 18.0);
"""),
    ("pub seconds: f32, pub come: usize }", "pub seconds: f32, pub come: usize, pub hard: f32 }"),
    ("insert((Round, side, ", "insert((side, "),
    ("place(&mut commands, &TANK, Side::Mine, at);", "place(&mut commands, &TANK, Side::Mine, at, 1.0);"),
    ("side: Side, at: Vec3) -> Entity", "side: Side, at: Vec3, hard: f32) -> Entity"),
    ("health: kind.health, reload: 1.0 }", "health: kind.health * hard, reload: 1.0 }"),
    ("place(&mut commands, kind, Side::Enemy, spot(x, z));", "place(&mut commands, kind, Side::Enemy, spot(x, z), plan.hard);"),
    ("""fn change_phase(mut orders: MessageReader<Order>, phase: Res<State<Phase>>, mut next: ResMut<NextState<Phase>>) {
    for order in orders.read() {
        match (phase.get(), order) {
            (Phase::Briefing, Order::Start) => next.set(Phase::Playing),
            (Phase::Won | Phase::Lost, Order::Again) => next.set(Phase::Briefing),
            _ => {}
        }
    }
}

""", ""),
    ("fn judge(mut commands: Commands, units: Units, plan: Res<Plan>, mut next: ResMut<NextState<Phase>>) {", "fn judge(units: Units, plan: Res<Plan>, mut flow: ResMut<DexFlow>) {"),
    ("""    let (phase, sound) = if none(Side::Mine) { (Phase::Lost, "lose") }
        else if none(Side::Enemy) && plan.come == LINEUPS[plan.lineup].len() { (Phase::Won, "win") } else { return };
    next.set(phase);
    play_sound(&mut commands, sound);
""", """    if none(Side::Mine) {
        flow.lost("The tower is still theirs");
    } else if none(Side::Enemy) && plan.come == LINEUPS[plan.lineup].len() {
        flow.record("Time", plan.seconds, DexBest::Fastest);
        flow.won("The road is free");
    }
"""),
)


# The same example for a long game (game_saves.py): what it takes to be saved stands where it belongs, and nothing is explained twice.
_EXAMPLE_THAT_SAVES = (
    ("play_rounds(app, new_round).fresh::<Plan>();", "play_rounds(app, new_round).fresh::<Plan>().saves(1);"),
    ("seconds between two shots.\npub struct Kind", "seconds between two shots.\n#[derive(Clone, Copy, Reflect)]\npub struct Kind"),
    ("#[derive(Component, Clone, Copy, PartialEq, Eq)]\npub enum Side", "#[derive(Component, Clone, Copy, PartialEq, Eq, Reflect)]\npub enum Side"),
    ("#[derive(Component)]\npub struct Unit { pub kind: &'static Kind,", "#[derive(Component, Reflect)]\npub struct Unit { pub kind: Kind,"),
    ("Unit { kind, health", "Unit { kind: *kind, health"),
    ("#[derive(Resource)]\npub struct View", "#[derive(Resource, Reflect)]\npub struct View"),
    ("#[derive(Resource, Default)]\npub struct Plan", "#[derive(Resource, Default, Reflect)]\npub struct Plan"),
    ("#[derive(Default, Clone, Copy, PartialEq)]\npub enum Mood", "#[derive(Default, Clone, Copy, PartialEq, Reflect)]\npub enum Mood"),
    ("#[derive(Component, Default)]\npub struct Mind", "#[derive(Component, Default, Reflect)]\npub struct Mind"),
)


def _instead(text: str, places: tuple[tuple[str, str], ...]) -> str:
    for old, new in places:
        text = text.replace(old, new)
    return text


def example_files(engine: str, *, screen: bool = False, flow: bool = False, saves: bool = False) -> dict[str, str]:
    """The example game of an engine as {path in the project: source}. ``screen``: DEX draws its screen. ``flow``: DEX also
    turns its pages and clears its rounds away. ``saves``: and it saves the whole of it."""
    out = {}
    for name in (engine, *([SCREEN_DIR] if screen else []), *([FLOW_DIR] if flow else [])) if engine == "bevy" else (engine,):
        folder = EXAMPLES_DIR / name
        out.update({"src/" + p.relative_to(folder).as_posix(): p.read_text(encoding="utf-8")
                    for p in folder.rglob("*.rs")})
    if screen:
        out = {name: _instead(text, _EXAMPLE_WITH_SCREEN) for name, text in out.items()}
    if flow:
        out = {name: _instead(text, _EXAMPLE_WITH_FLOW) for name, text in out.items()}
    if flow and saves:
        out = {name: _instead(text, _EXAMPLE_THAT_SAVES) for name, text in out.items()}
    return {name: out[name] for name in sorted(out, key=lambda n: (n.count("/"), not n.endswith("/rules.rs"), n))}


@lru_cache(maxsize=None)
def _bevy_examples(screen: bool = False, flow: bool = False, saves: bool = False) -> str:
    return "\n\n".join(f"```rust\n// {name}\n{text.rstrip()}\n```"
                       for name, text in example_files("bevy", screen=screen, flow=flow, saves=saves).items())


def rules(engine: str, version: str, *, whole_game: bool, screen: bool = False, flow: bool = False, saves: bool = False) -> str:
    """The system text for one engine. ``screen``: DEX draws the screen of this game. ``flow``: it turns its pages too. ``saves``: and it
    saves the game, which is a long one."""
    if not whole_game:
        return (BEVY_DEMO if engine == "bevy" else GODOT_DEMO).format(version=version)
    if engine == "bevy":
        jobs, game = _JOBS, _BEVY_GAME
        if screen:
            jobs, game = _instead(jobs, _SCREEN_IS_THERE), _instead(game, _SCREEN_IS_THERE)
        if flow:
            jobs, game = _instead(jobs, _FLOW_IS_THERE), _instead(game, _FLOW_IS_THERE)
        if flow and saves:
            long = game_saves.FOR_THE_CODER.replace("{", "{{").replace("}", "}}")
            game = _instead(game, (("\nWhile a page is open, time stands still", long + "While a page is open, time stands still"), (game_saves.NOT_FOR_IT, "")))
        jobs = jobs.format(entry="src/game.rs", files=BEVY_GAME_FILES)
        return game.format(version=version, jobs=jobs, examples=_bevy_examples(screen, flow, saves))
    jobs = _JOBS.format(entry="game/game.gd", files=GODOT_GAME_FILES)
    return _GODOT_GAME.format(version=version, jobs=jobs)
