# ways: everybody gets where they were sent

Moves units, people, animals and vehicles: finds the way, keeps them apart, queues at bridges and doors, makes friends step
aside, gets out when stuck. **Write no path finding, steering or pushing apart of your own, never set
the `Transform` of a `Mover` in every frame.**

## One example

```rust
use bevy::prelude::*;
use dex_ways::*;
use crate::{model, spawn_model};

pub fn plugin(app: &mut App) {
    app.add_plugins(WaysPlugin::square(160.0)); // once: size of the map in metres, middle at 0, 0
    dex_ways::solids_from_models!(app);         // once: every house, rock, crate, stall, tree trunk, wreck blocks now
    app.add_systems(Startup, build).add_systems(Update, (click.before(WaysSet), listen.after(WaysSet)));
}

#[derive(Component)]
struct Mine;

fn build(mut commands: Commands, mut ways: ResMut<Ways>) {
    // What is laid later lies on top: first the river, then the bridge.
    ways.strip(WATER, &[Vec3::new(-80.0, 0.0, 0.0), Vec3::new(80.0, 0.0, 0.0)], 12.0);
    ways.area(BRIDGE, Vec3::ZERO, 9.0, 16.0, 0.0); // middle, width (x), length (z), turn
    ways.strip(ROAD, &[Vec3::new(0.0, 0.0, 80.0), Vec3::new(0.0, 0.0, 9.0)], 8.0);
    spawn_model(&mut commands, "house", Transform::from_xyz(12.0, 0.0, 30.0)); // blocks by the macro
    commands.spawn((Transform::from_xyz(-10.0, 0.0, 20.0), Solid::boxed(12.0, 0.4))); // for a mesh of your own
    let size = model("tank").map_or((3.5, 7.0), |model| (model.width, model.length));
    for n in 0..4 {
        let at = Transform::from_xyz(n as f32 * 8.0 - 12.0, 0.0, 50.0);
        let Some(tank) = spawn_model(&mut commands, "tank", at) else { continue };
        commands.entity(tank).insert((Mine, Mover::new(Kind::tank(size.0, size.1), 1))); // 1: its side
    }
}

fn click(mut ways: ResMut<Ways>, buttons: Res<ButtonInput<MouseButton>>, mine: Query<Entity, With<Mine>>) {
    if buttons.just_pressed(MouseButton::Right) {
        ways.send(&mine, Vec3::new(0.0, 0.0, -40.0)); // where the player clicked. ONE call for the whole group
    }
}

fn listen(mut news: MessageReader<WaysNews>) {
    for one in news.read() {
        match one {
            WaysNews::Arrived(who) => info!("{who} is there"), // only after a `send..`, once
            WaysNews::Stuck(who, reason) => info!("{who}: {reason:?}"), // it goes on trying
            WaysNews::Free(who) => info!("{who} gets on again"),
        }
    }
}
```

## Kinds

`Kind::person()` 3 m/s, `Kind::zombie()` 1.1, `Kind::animal(width, length)` 3.5, `Kind::tank(width, length)` 8, turns on the spot,
`Kind::car(width, length)` 12, has a turning circle, likes roads. Metres of the real model. Change what differs:
`Kind::person().speed(5.0)`, `.gain(..)`, `.brake(..)`, `.turn(radians per second)`, `.circle(radius)`,
`.surface(MUD, 3.0)` (1 usual, 0.5 liked, 3 avoided), `.never(ROAD)`, `.surface(WATER, 1.0)` (a boat, a swimmer).
Surfaces: `OPEN ROAD GRASS MUD SHALLOW ICE WATER BRIDGE`. Nobody goes into `WATER`; vehicles do not go onto `ICE`.

**Sides** are numbers (`u8`). Those of one number step aside for each other, all others block the way: there is no neutral
side. Give townspeople and animals the side of whoever has to get past them. Everybody on foot runs from vehicles.

## Orders (`mut ways: ResMut<Ways>`)

`who` is always one or many: `[entity]`, a `Vec<Entity>` or a `&Query<Entity, ..>`. `whom` is one `Entity` with a `Mover`.

| Call | What happens |
| --- | --- |
| `send(who, point)` | right to the point, several side by side; if it is in a house, in water or off the map, the nearest good place |
| `send_facing(who, point, direction)` | the same, and they look that way at the end |
| `send_together(who, point)` | all as fast as the slowest |
| `stop(who)` | stand still; also ends the four below |
| `follow(who, whom, 2.5)` | a companion, a squad behind a tank; they stand when he stands. With 1.0 a hunter or zombie |
| `avoid(who, whom, 12.0)` | runs off when he comes nearer, does nothing else |
| `wander(who, middle, radius, 4.0)` | strolls about, stands up to 4 s in between |
| `patrol(who, &points)` | round and round |

Give an order **once**, when it changes, also in the system that spawns the unit; the last one counts. Never send again
whoever stands: he waits his turn.
To stroll **and** run from a danger: `wander` plus `Mover::new(kind, 0).fears(2, 12.0)` (everybody of side 2 within 12 m).
They stroll at their full speed, slower with `mover.pace = Some(1.3)`; from a danger they run.
With `Stuck` for `Enemy` or `NoWay` the game decides: shoot, another goal, `stop`. When nobody can get to the point they go as
near as they can and `Arrived` comes too: `ways.off(who)` is how many metres beside it that is.

## Reading a `Mover`

`mover.doing`: `Doing::Idle, Going, Waiting` (its turn comes), `Aside` (makes room, comes back, but not into a dead end), `Arrived`, `Stuck(Reason)` with
`NoWay, Crowd, Enemy, Wedged`. `mover.speed: f32` (m/s, below 0 in reverse) and `mover.turning: f32` for
wheels, tracks, engine sound; `mover.velocity: Vec3`; `mover.rest: f32` (metres to go); `mover.goal: Option<Vec3>`;
`mover.under_way() -> bool`; `mover.stuck() -> Option<Reason>`. Walk animations fit by themselves.
Yours to set: `mover.pace = Some(1.5)` (m/s; `None`: as its kind), `mover.side`, `mover.kind`, `mover.fears`,
`mover.active = false` (rides, flies: in nobody's way), `mover.by_hand`.

**Standing to shoot:** `mover.pace = Some(0.0)`, later `None`: the order goes on. **Teleport:** set the `Transform` once. **Death:** insert
`DexFall` or despawn; a dead vehicle blocks until it is gone. **Getting in:** send him to the car, when near
`active = false` and `Visibility::Hidden`; getting out: his `Transform` beside the car, `active = true`.

## The figure the player steers

The game moves it; `ways.slide` stops it at walls, tanks and people:

```rust
use bevy::prelude::*;
use dex_ways::*;

#[derive(Component)]
pub struct Hero;

pub fn begin(mut commands: Commands, mut ways: ResMut<Ways>) {
    let hero = commands.spawn((Hero, Transform::default(), Mover::by_hand(Kind::person(), 1))).id();
    let dog = commands.spawn((Transform::from_xyz(-2.0, 0.0, 0.0), Mover::new(Kind::animal(0.4, 1.0), 1))).id();
    ways.follow([dog], hero, 2.0);
}

pub fn walk(time: Res<Time>, keys: Res<ButtonInput<KeyCode>>, ways: Res<Ways>, hero: Single<(Entity, &mut Transform), With<Hero>>) {
    let (who, mut hero) = hero.into_inner();
    let held = |key| keys.pressed(key) as i32 as f32;
    let way = Vec3::new(held(KeyCode::KeyD) - held(KeyCode::KeyA), 0.0, held(KeyCode::KeyS) - held(KeyCode::KeyW));
    let from = hero.translation;
    hero.translation = ways.slide(who, from, from + way.normalize_or_zero() * 4.0 * time.delta_secs());
    if way != Vec3::ZERO {
        hero.rotation = Quat::from_rotation_y(way.x.atan2(way.z)); // he looks where he goes
    }
}
```

## While the game runs

- Obstacles come and go with their entity: `commands.entity(gate).remove::<Solid>()` opens a gate, `insert` closes it.
  `ways.lift(area)` takes back what `area`, `strip`, `outline` gave.
- `Solid::boxed(width, length)`, `round(radius)`, `polygon(&points)`, `wall(&points, thick)`; the `Transform` turns and scales them.
- The macro leaves out bridges, arches, bushes, children of other entities, what is lower than 45 cm or hangs in the air, and
  what you mark `Passable` (a tent, an open gate). The log names large ones; if one should block, insert a `Solid`.
- Hills: `WaysPlugin::square(160.0).height(ground_height)`, a `fn(x: f32, z: f32) -> f32`, sets `translation.y`.
- Next map: despawn all, `ways.new_map(low: Vec2, high: Vec2)`, areas, spawn. `ways.paused = true` stops all.
- Maps up to 1,500 m. On 2,000 m a door has to be 2 m wide.
- Questions: `ways.fits(&kind, at) -> bool` (he can stand there and closes no street), `ways.reaches(&kind, from, to) -> bool`, `ways.place(&kind, near,
  from, &[(at, radius)]) -> Option<Vec3>` (the next free place he reaches), `ways.sees(from, to, width) -> bool` (line of sight),
  `ways.room_at(point) -> f32` (metres to a solid, at most 4), `ways.way(who) -> Vec<Vec3>`.

## Mistakes

- `send` to a point that moves: use `follow`.
- A loop with a point for each unit of a group: they cross. One call for all finds the places.
- Passages too narrow: a person needs 0.7 m, a car 1.9 m wide 2.5, a tank 3.6 m wide 4.2. Two who meet need twice that, else one
  side waits. Leave streets of 9 m and a clear place of 15 m before a bridge.
- Units spawned in a house: ask `ways.place`.
- A `Mover` on a child: it belongs on the topmost entity. `DexGoal`: the macro sets it.
- Somebody does something else? `info!("{}", ways.explain(who))` says why.

## Changing it

In `systems/ways/crates/ways_core/src`: `kind.rs`, `duty.rs` (follow, avoid, wander, patrol and new behaviours),
`places.rs` (places at the goal), `help.rs` (who steps aside, when the game is told). `cargo test --test scenes` there
fails when somebody no longer arrives.

## A game that already has its own

It found ways and drove by hand until now. That goes, and `dex_ways` does it. Repair nothing in the old code.

**Goes:** the grid and the search, following a way, speeding up, braking and turning, keeping apart, timers for "stuck", asking
others for room, pushing wrecks aside, the plugins of those files. **Stays:** who may be sent where, the orders, the game's own `Mover` as
a list of wishes (`goal`, `top`, `halt`, `speed` to read), and one place per unit when the game picks them itself.

The names other files use come into one thin file, `src/game/ways_names.rs`, with the same parameters as before:

| Before, by hand | Now |
|---|---|
| `struct Solid { at, half, turn }`, the list a map hands over | keep the struct; `lay` spawns `(Transform, dex_ways::Solid::boxed(half.x * 2.0, half.y * 2.0))` for each |
| ice, water, bridges of a map | `ways.strip(ICE, &line, width)`, then `ways.area(BRIDGE, at, wide, long, turn)` |
| `nav.build(..)` for the next map | despawn the old solids, `ways.new_map(low, high)`, lay all of it again |
| `nav.open(class, at)` | `core.fits` of a `ways_core::Ways` of its own, see below: true where a vehicle fits in one direction and closes no street; it turns that way by itself. No grid any more |
| `nearest_open`, `free_spot`, `region_near` | `core.place_on(.., land, &[])`, `core.place_on(.., land, &taken)`, `core.land`. `taken`: middle and radius of what stands there, for a tank half its length. The first unit gets the point itself |
| `nav.route(class, from, to, ..)` for somebody the game moves itself | `ways.path(&Kind::person(), from, to)`: the corners; ask once when he sets out |
| `mover.go(to, top, ..)`, `path`, `ask`, `tries`, `best` | the wish stays, `sent = false`; `guide` calls `ways.send([who], goal)` once |
| `mover.stay()` | `ways.stop([who])` once |
| a slower pace (`top`), standing still to shoot (`halt`) | `walker.pace = Some(top)`; `Some(0.0)` while it stands. No `stop`: the order goes on |
| `arrive()` | `WaysNews::Arrived(who)`: do there what it did (duty, post, take the goal off) |
| dead, in a carrier, on a roof | `walker.active = false`; take `Mover` off whoever is no unit any more |
| a wreck in the street | take `Mover` off, insert `Solid::boxed(w * 0.8, l * 0.8)`: the ways go round it |
| the numbers of a unit | `Kind::tank(wide, long).speed(..).gain(..).brake(..).turn(..)`, `Kind::person()` the same way: the game's old numbers |

```rust
use dex_ways::{ways_core::{self, v2, Shape}, Kind as Build, Mover as Walker, Solid as Block, *};
// Places are asked for before the solids are spawned, by systems that have only `Res<Nav>`: `Nav { core: Mutex<ways_core::Ways>, .. }`.
// build(): core = ways_core::Ways::new(v2(low.x, low.y), v2(high.x, high.y), 0.0), or ways_core::Ways::square(size); for each solid
// core.ground.add(Shape::Box { half: v2(half.x, half.y) }, v2(at.x, at.z), turn); ice and bridges with core.ground.lay(ICE, shape, v2(..), turn).
// open(): self.core.lock().unwrap().fits(&build(class), v2(at.x, at.z)). The same kinds as the units have, so the answers are the same.
// What a `pub` system asks for (the mark of a wreck in `leave`) is `pub` too.
app.add_systems(Update, ((lay, leave, guide).chain().before(WaysSet), arrive.after(WaysSet)));

fn guide(mut commands: Commands, mut ways: ResMut<Ways>, mut units: Query<(Entity, &Unit, &mut Mover, Option<&mut Walker>, Has<Foe>)>) {
    for (who, unit, mut mover, walker, foe) in &mut units {
        let Some(mut walker) = walker else {
            commands.entity(who).try_insert(Walker::new(build(unit.kind), foe as u8));
            continue;
        };
        walker.pace = if mover.halt > 0.0 { Some(0.0) } else { (mover.top > 0.0).then_some(mover.top) };
        match mover.goal {
            Some(goal) if !mover.sent => { ways.send([who], goal); mover.sent = true; }
            None if mover.sent => { ways.stop([who]); mover.sent = false; }
            _ => {}
        }
    }
}
```

In `src/game.rs`: `mod ways_names;`, `use ways_names as nav;` (and so for each old file others name), the plugin `ways_names::plugin`, and no
`mod nav;` any more. Set `ways.paused` while no round is played. Right when the test log shows `DEX_USED ways` with movers, sent and arrived.
