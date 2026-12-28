//! The connection to Bevy, without a window: orders, obstacles that come and go, riding, teleports.
use bevy::prelude::*;
use bevy::time::TimeUpdateStrategy;
use dex_ways::*;
use std::time::Duration;

fn app(size: f32) -> App {
    let mut app = App::new();
    app.add_plugins((MinimalPlugins, TransformPlugin, WaysPlugin::square(size)))
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)));
    app
}
fn run(app: &mut App, seconds: f32) {
    (0..(seconds * 60.0) as usize).for_each(|_| app.update());
}
fn at(app: &App, who: Entity) -> Vec3 {
    app.world().get::<Transform>(who).unwrap().translation
}
fn doing(app: &App, who: Entity) -> Doing {
    app.world().get::<Mover>(who).unwrap().doing
}
fn send(app: &mut App, who: &[Entity], to: Vec3) {
    app.world_mut().resource_mut::<Ways>().send(who, to);
}
fn tank() -> Mover {
    Mover::new(Kind::tank(3.4, 6.5), 1)
}
fn wall(app: &mut App, x: f32, from: f32, to: f32) -> Entity {
    app.world_mut().spawn((Transform::from_xyz(x, 0.0, (from + to) * 0.5), Solid::boxed(1.0, to - from))).id()
}

#[test]
fn round_a_house_and_told_when_there() {
    let mut app = app(100.0);
    app.world_mut().spawn((Transform::from_xyz(0.0, 0.0, 0.0), Solid::boxed(10.0, 16.0)));
    let who = app.world_mut().spawn((Transform::from_xyz(-25.0, 0.7, 0.0), tank())).id();
    send(&mut app, &[who], Vec3::new(25.0, 9.0, 0.0));
    app.update();
    assert_eq!(doing(&app, who), Doing::Going);
    let (mut near, mut told) = (f32::MAX, 0);
    let mut fast = 0.0f32;
    for _ in 0..1200 {
        app.update();
        let p = at(&app, who);
        let gap = Vec2::new((p.x.abs() - 5.0).max(0.0), (p.z.abs() - 8.0).max(0.0)).length();
        near = near.min(gap);
        fast = fast.max(app.world().get::<Mover>(who).unwrap().speed);
        let news = app.world_mut().resource_mut::<Messages<WaysNews>>().drain().collect::<Vec<_>>();
        told += news.iter().filter(|one| **one == WaysNews::Arrived(who)).count();
    }
    assert!(at(&app, who).distance(Vec3::new(25.0, 0.7, 0.0)) < 1.0, "{}", at(&app, who));
    assert!(near > 1.6, "it scraped along the house: {near}");
    assert!(fast > 7.0 && told == 1, "{fast} m/s, told {told} times");
    assert_eq!(doing(&app, who), Doing::Arrived);
}

#[test]
fn a_gate_opens_and_a_wreck_goes() {
    let mut app = app(60.0);
    wall(&mut app, 0.0, -30.0, -3.0);
    wall(&mut app, 0.0, 3.0, 30.0);
    let gate = wall(&mut app, 0.0, -3.0, 3.0);
    let who = app.world_mut().spawn((Transform::from_xyz(-15.0, 0.0, 0.0), tank())).id();
    send(&mut app, &[who], Vec3::new(15.0, 0.0, 0.0));
    run(&mut app, 8.0);
    assert!(at(&app, who).x < 0.0, "it went through the gate");
    app.world_mut().entity_mut(gate).remove::<Solid>();
    send(&mut app, &[who], Vec3::new(15.0, 0.0, 0.0));
    run(&mut app, 12.0);
    assert!(at(&app, who).x > 14.0, "{} {:?}", at(&app, who), doing(&app, who));
    // The gate is there again, but moved aside with its entity; and it goes when the entity goes.
    app.world_mut().entity_mut(gate).insert(Solid::boxed(1.0, 6.0));
    app.update();
    assert!(app.world().resource::<Ways>().room_at(Vec3::ZERO) < 0.0);
    app.world_mut().get_mut::<Transform>(gate).unwrap().translation.z = 20.0;
    app.update();
    assert!(app.world().resource::<Ways>().room_at(Vec3::ZERO) > 1.0);
    app.world_mut().get_mut::<Transform>(gate).unwrap().translation.z = 0.0;
    app.update();
    app.world_mut().despawn(gate);
    app.update();
    assert!(app.world().resource::<Ways>().room_at(Vec3::ZERO) > 1.0);
}

#[test]
fn riding_teleports_and_leaving() {
    let mut app = app(80.0);
    let bus = app.world_mut().spawn((Transform::from_xyz(0.0, 0.0, 0.0), Mover::new(Kind::car(2.4, 7.0), 1))).id();
    let man = app.world_mut().spawn((Transform::from_xyz(3.0, 0.0, 0.0), Mover::new(Kind::person(), 1))).id();
    run(&mut app, 0.5);
    // On board: it moves with the bus and is in nobody's way.
    app.world_mut().entity_mut(man).insert((ChildOf(bus), Transform::from_xyz(0.0, 1.0, 0.0)));
    send(&mut app, &[bus], Vec3::new(0.0, 0.0, 30.0));
    run(&mut app, 12.0);
    assert!(at(&app, bus).z > 28.0 && at(&app, man) == Vec3::new(0.0, 1.0, 0.0));
    app.world_mut().entity_mut(man).remove::<ChildOf>().insert(Transform::from_xyz(4.0, 0.0, 30.0));
    send(&mut app, &[man], Vec3::new(20.0, 0.0, 30.0));
    run(&mut app, 8.0);
    assert!(at(&app, man).x > 19.0);
    // Somewhere else at once, and from there on.
    app.world_mut().get_mut::<Transform>(man).unwrap().translation = Vec3::new(-30.0, 0.0, -30.0);
    send(&mut app, &[man], Vec3::new(-20.0, 0.0, -30.0));
    run(&mut app, 6.0);
    assert!(at(&app, man).distance(Vec3::new(-20.0, 0.0, -30.0)) < 0.5);
    app.world_mut().despawn(man);
    app.update();
    assert_eq!(app.world_mut().resource_mut::<Ways>().core().everybody().count(), 1);
    app.world_mut().get_mut::<Mover>(bus).unwrap().active = false;
    app.update();
    assert_eq!(app.world_mut().resource_mut::<Ways>().core().everybody().count(), 0);
}

#[test]
fn orders_in_the_moment_of_spawning() {
    fn begin(mut commands: Commands, mut ways: ResMut<Ways>) {
        let squad: Vec<Entity> = (0..8)
            .map(|n| commands.spawn((Transform::from_xyz(n as f32 - 20.0, 0.0, 0.0), Mover::new(Kind::person(), 1))).id())
            .collect();
        ways.send(squad, Vec3::new(20.0, 0.0, 10.0));
    }
    let mut app = app(80.0);
    app.add_systems(Update, begin.after(WaysSet).run_if(run_once));
    run(&mut app, 18.0);
    let world = app.world_mut();
    let places: Vec<Vec3> = world.query_filtered::<&Transform, With<Mover>>().iter(world).map(|place| place.translation).collect();
    assert!(places.iter().all(|p| p.distance(Vec3::new(20.0, 0.0, 10.0)) < 3.0), "{places:?}");
    for (n, one) in places.iter().enumerate() {
        assert!(places[n + 1..].iter().all(|other| other.distance(*one) > 0.55), "two in one place: {places:?}");
    }
}

#[test]
fn follows_and_is_the_same_every_time() {
    let play = || {
        let mut app = app(80.0);
        app.world_mut().spawn((Transform::from_xyz(2.0, 0.0, 3.0).with_scale(Vec3::splat(2.0)), Solid::round(2.0)));
        let hero = app.world_mut().spawn((Transform::from_xyz(-20.0, 0.0, 0.0), Mover::new(Kind::person().speed(4.0), 1))).id();
        let dog = app.world_mut().spawn((Transform::from_xyz(-22.0, 0.0, 0.0), Mover::new(Kind::animal(0.4, 0.9).speed(5.0), 1))).id();
        app.world_mut().resource_mut::<Ways>().follow([dog], hero, 2.0);
        send(&mut app, &[hero], Vec3::new(25.0, 0.0, 4.0));
        run(&mut app, 16.0);
        (at(&app, hero), at(&app, dog))
    };
    let (hero, dog) = play();
    assert!(hero.x > 24.5 && dog.distance(hero) < 3.5, "{hero} {dog}");
    assert_eq!((hero, dog), play());
}

#[test]
fn another_kind_another_map_and_height() {
    let mut app = App::new();
    app.add_plugins((MinimalPlugins, TransformPlugin, WaysPlugin::square(60.0).height(|x, _| x * 0.1)))
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)));
    app.world_mut().resource_mut::<Ways>().strip(WATER, &[Vec3::new(0.0, 0.0, -30.0), Vec3::new(0.0, 0.0, 30.0)], 6.0);
    let who = app.world_mut().spawn((Transform::from_xyz(-15.0, 0.0, 0.0), Mover::new(Kind::person(), 1))).id();
    send(&mut app, &[who], Vec3::new(15.0, 0.0, 0.0));
    run(&mut app, 8.0);
    let p = at(&app, who);
    assert!(p.x < -3.0 && (p.y - p.x * 0.1).abs() < 1e-4, "it is in the water: {p}");
    // It learns to swim.
    app.world_mut().get_mut::<Mover>(who).unwrap().kind = Kind::person().surface(WATER, 2.0);
    send(&mut app, &[who], Vec3::new(15.0, 0.0, 0.0));
    run(&mut app, 14.0);
    assert!(at(&app, who).x > 14.0, "{}", at(&app, who));
    app.world_mut().resource_mut::<Ways>().new_map(Vec2::splat(-100.0), Vec2::splat(100.0));
    send(&mut app, &[who], Vec3::new(-15.0, 0.0, 80.0));
    run(&mut app, 45.0);
    assert!(at(&app, who).z > 79.0, "{}", at(&app, who));
}

#[test]
fn a_gate_that_slides_and_a_hero_moved_by_hand() {
    let mut app = app(60.0);
    let gate = wall(&mut app, 0.0, -3.0, 3.0);
    let hero = app.world_mut().spawn((Transform::from_xyz(-10.0, 0.0, 0.0), Mover::by_hand(Kind::person(), 1))).id();
    let friend = app.world_mut().spawn((Transform::from_xyz(-12.0, 0.0, 1.0), Mover::new(Kind::person().speed(4.5), 1))).id();
    app.world_mut().resource_mut::<Ways>().follow([friend], hero, 2.0);
    for _ in 0..360 {
        let from = at(&app, hero);
        let to = app.world().resource::<Ways>().slide(hero, from, from + Vec3::X * (3.0 / 60.0));
        app.world_mut().get_mut::<Transform>(hero).unwrap().translation = to;
        app.update();
        assert_eq!(at(&app, hero), to, "the ways moved him");
    }
    let hero_at = at(&app, hero);
    assert!((hero_at.x + 0.8).abs() < 0.02, "the gate does not hold him: {hero_at}");
    assert!(at(&app, friend).distance(hero_at) < 3.2);
    // It slides open in three seconds; soon after, the way is free where it was.
    for _ in 0..180 {
        app.world_mut().get_mut::<Transform>(gate).unwrap().translation.z += 9.0 / 180.0;
        app.update();
    }
    run(&mut app, 0.5);
    let ways = app.world().resource::<Ways>();
    assert!(ways.room_at(Vec3::ZERO) > 2.5 && ways.room_at(Vec3::new(0.0, 0.0, 9.0)) < 0.0);
}

/// Mistakes a game makes easily: one order for each unit in a loop, the same order in every frame, very many at once.
#[test]
fn orders_one_by_one_and_again_and_again() {
    let mut app = app(160.0);
    let mut who = Vec::new();
    for n in 0..120 {
        let at = Vec3::new(-60.0 + (n % 12) as f32 * 1.5, 0.0, -20.0 + (n / 12) as f32 * 1.5);
        who.push(app.world_mut().spawn((Transform::from_translation(at), Mover::new(Kind::person(), 1))).id());
    }
    let mut arrived = 0;
    for step in 0..40 * 60 {
        for (n, one) in who.iter().enumerate() {
            // Two thirds to one place, the others each to one of their own.
            let to = if n % 3 > 0 { Vec3::new(20.0, 0.0, 0.0) } else { Vec3::new(30.0, 0.0, n as f32 - 60.0) };
            send(&mut app, &[*one], to);
        }
        app.update();
        let news = app.world_mut().resource_mut::<Messages<WaysNews>>().drain().collect::<Vec<_>>();
        arrived += news.iter().filter(|one| matches!(one, WaysNews::Arrived(_))).count();
        if step == 60 {
            let going = who.iter().filter(|one| doing(&app, **one) != Doing::Idle).count();
            assert_eq!(going, who.len(), "somebody still waits for his order after a second");
        }
    }
    assert!((120..160).contains(&arrived), "{arrived} times somebody arrived");
    for (n, one) in who.iter().enumerate() {
        let to = if n % 3 > 0 { Vec3::new(20.0, 0.0, 0.0) } else { Vec3::new(30.0, 0.0, n as f32 - 60.0) };
        assert!(at(&app, *one).distance(to) < 12.0, "{n}: {} {:?}", at(&app, *one), doing(&app, *one));
    }
    // A newer order counts, whatever waits: all of them stop.
    for one in &who {
        send(&mut app, &[*one], Vec3::new(-40.0, 0.0, 10.0));
    }
    app.world_mut().resource_mut::<Ways>().stop(&who);
    run(&mut app, 2.0);
    assert!(who.iter().all(|one| doing(&app, *one) == Doing::Idle));
}

/// What the macro makes of a model: name, kind and size are those of finished models.
#[test]
fn every_large_model_is_an_obstacle() {
    let made = |kind: &str, role: &str, name: &str, size: [f32; 3]| solid_for(kind, role, name, Vec3::from(size), Vec3::ONE);
    // A word in a name ("track", "floor", "road", "rug", "flag") does not open a wreck, a stall, a wall or a tank.
    for (kind, role, name, size) in [
        ("prop", "tank-wreck", "Burnt-out battle tank, turret askew, track thrown", [6.22, 2.96, 9.96]),
        ("building", "market-stall", "Market stall with cloth roof and wooden floor", [2.758, 4.21, 6.009]),
        ("building", "house", "Apartment block of concrete panels, five floors", [38.44, 16.49, 13.44]),
        ("vehicle", "tank", "Battle tank, green and brown camouflage", [3.67, 4.32, 9.81]),
        ("prop", "barrier", "Concrete road barrier", [1.696, 1.001, 0.625]),
        ("building", "shelter", "Open shelter with a corrugated roof", [5.966, 3.92, 2.904]),
        ("building", "gatehouse", "House by the bridge", [8.0, 6.0, 7.0]),
        ("prop", "pillar", "Bridge pillar", [1.0, 4.0, 1.0]),
    ] {
        assert_eq!(made(kind, role, name, size), Some(Solid::boxed(size[0], size[2])), "{name}");
    }
    // A broad oak is no road, and only its trunk stands in the way.
    let oak = made("nature", "tree", "Oak, broad", [12.1, 14.35, 11.8]).expect("the oak is no obstacle");
    assert!(matches!(oak.shape, Shape::Round { radius } if radius > 0.3 && radius < 0.7), "{oak:?}");
    // One goes over or through these.
    for (kind, role, name, size) in [
        ("building", "stone-bridge-2", "Old stone thing", [6.0, 3.0, 20.0]),
        ("prop", "crossing", "Wooden bridge over a stream", [4.0, 1.4, 12.0]),
        ("nature", "gate", "Sandstone rock arch, 21 m", [21.05, 13.067, 15.402]),
        ("prop", "floor", "Plank platform, 5.4 m", [5.394, 0.247, 2.636]),
        ("prop", "rug", "Long worn carpet", [3.898, 0.015, 1.681]),
        ("character", "soldier", "Soldier", [0.8, 1.8, 0.5]),
        ("nature", "bush", "Bush", [2.2, 1.6, 2.3]),
    ] {
        assert_eq!(made(kind, role, name, size), None, "{name}");
    }
}

/// The same for every finished model on this computer, when they are there: what is higher than a metre stands in the way.
#[test]
fn every_finished_model_is_an_obstacle() {
    let folder = std::env::var("DEX_GAME_READY_ROOT").unwrap_or("G:/GameReady".into());
    let Ok(sets) = std::fs::read_dir(folder) else { return };
    let (mut count, mut open) = (0, Vec::new());
    for set in sets.flatten() {
        let Ok(text) = std::fs::read_to_string(set.path().join("index.json")) else { continue };
        for part in text.split("\"file\":").skip(1) {
            let word = |key: &str| part.split(&format!("\"{key}\":")).nth(1).and_then(|rest| rest.split('"').nth(1)).unwrap_or("");
            let size = part.split("\"size\":").nth(1).and_then(|rest| rest.split(['[', ']']).nth(1)).unwrap_or("");
            let size: Vec<f32> = size.split(',').filter_map(|number| number.trim().parse().ok()).collect();
            let &[wide, high, long] = &size[..] else { continue };
            count += 1;
            let (kind, name) = (word("kind"), word("name"));
            let role = word("file").trim_end_matches(".glb").to_string();
            let large = high > 1.0 && f32::max(wide, long) > 0.25 && matches!(kind, "building" | "vehicle" | "prop");
            if large && solid_for(kind, &role, name, Vec3::new(wide, high, long), Vec3::ONE).is_none() {
                open.push(format!("{role}: {name}, {wide} x {long} m, {high} m high"));
            }
        }
    }
    println!("{count} finished models looked at");
    assert!(open.is_empty(), "one walks through these:\n{}", open.join("\n"));
}

/// The four behaviours take one or many, as `send` does.
#[test]
fn behaviours_for_many() {
    let mut app = app(120.0);
    let world = app.world_mut();
    let mut squad = |x: f32, z: f32, side: u8, kind: Kind| -> Vec<Entity> {
        (0..4).map(|n| world.spawn((Transform::from_xyz(x + n as f32 * 1.2, 0.0, z), Mover::new(kind.clone(), side))).id()).collect()
    };
    let (guards, strollers, friends, shy) =
        (squad(-40.0, 0.0, 1, Kind::person()), squad(0.0, 40.0, 0, Kind::person()), squad(0.0, -8.0, 1, Kind::person().speed(6.0)), squad(6.0, 3.0, 0, Kind::person()));
    let tank = world.spawn((Transform::from_xyz(0.0, 0.0, 0.0), tank())).id();
    let mut ways = world.resource_mut::<Ways>();
    ways.patrol(&guards, &[Vec3::new(-40.0, 0.0, 25.0), Vec3::new(-40.0, 0.0, -25.0)]);
    ways.wander(&strollers, Vec3::new(0.0, 0.0, 40.0), 10.0, 1.0);
    ways.follow(&friends, tank, 3.0);
    ways.avoid(&shy, tank, 15.0);
    ways.send([tank], Vec3::new(40.0, 0.0, 0.0));
    let (mut north, mut south, mut walked) = (false, false, 0.0);
    let mut last: Vec<Vec3> = strollers.iter().map(|who| at(&app, *who)).collect();
    for _ in 0..60 * 60 {
        app.update();
        north |= guards.iter().all(|who| at(&app, *who).z > 20.0);
        south |= guards.iter().all(|who| at(&app, *who).z < -20.0);
        for (who, last) in strollers.iter().zip(&mut last) {
            let now = at(&app, *who);
            assert!(now.distance(Vec3::new(0.0, 0.0, 40.0)) < 13.0, "{now}");
            walked += now.distance(*last);
            *last = now;
        }
    }
    assert!(north && south, "the guards do not go to and fro");
    assert!(walked > 60.0, "they stroll {walked} m");
    assert!(at(&app, tank).x > 39.0);
    assert!(friends.iter().all(|who| at(&app, *who).distance(at(&app, tank)) < 11.0), "they did not follow");
    assert!(shy.iter().all(|who| at(&app, *who).distance(at(&app, tank)) > 14.0), "they did not run off");
}

/// Somebody who strolls and is afraid of a side: he runs, and strolls again when it is quiet.
#[test]
fn afraid_and_back_again() {
    let mut app = app(120.0);
    let who = app.world_mut().spawn((Transform::from_xyz(0.0, 0.0, 10.0), Mover::new(Kind::person().speed(1.4), 0).fears(2, 12.0))).id();
    let enemy = app.world_mut().spawn((Transform::from_xyz(0.0, 0.0, -45.0), Mover::new(Kind::tank(3.4, 6.5), 2))).id();
    app.world_mut().resource_mut::<Ways>().wander([who], Vec3::new(0.0, 0.0, 10.0), 6.0, 1.0);
    run(&mut app, 5.0);
    send(&mut app, &[enemy], Vec3::new(0.0, 0.0, 8.0));
    let (mut fast, mut near) = (0.0f32, f32::MAX);
    for _ in 0..20 * 60 {
        app.update();
        fast = fast.max(app.world().get::<Mover>(who).unwrap().velocity.length());
        near = near.min(at(&app, who).distance(at(&app, enemy)));
    }
    assert!(fast > 2.4 && near > 4.0, "he went {fast} m/s, {near} m from the tank");
    send(&mut app, &[enemy], Vec3::new(0.0, 0.0, -45.0));
    run(&mut app, 40.0);
    assert!(at(&app, who).distance(Vec3::new(0.0, 0.0, 10.0)) < 8.0, "he does not come back: {}", at(&app, who));
}

/// The figure the player steers stops at a tank, and the questions of the game have plain answers.
#[test]
fn the_figure_stops_at_a_tank() {
    let mut app = app(80.0);
    let hero = app.world_mut().spawn((Transform::from_xyz(-10.0, 0.0, 0.0), Mover::by_hand(Kind::person(), 1))).id();
    let enemy = app.world_mut().spawn((Transform::from_xyz(0.0, 0.0, 0.0), Mover::new(Kind::tank(3.4, 6.5), 2))).id();
    for _ in 0..300 {
        let from = at(&app, hero);
        let to = app.world().resource::<Ways>().slide(hero, from, from + Vec3::X * (4.0 / 60.0));
        app.world_mut().get_mut::<Transform>(hero).unwrap().translation = to;
        app.update();
    }
    let place = at(&app, hero);
    assert!(place.x < -1.95 && place.x > -2.6, "through the tank: {place}");
    let ways = app.world().resource::<Ways>();
    assert_eq!(ways.room_at(Vec3::new(20.0, 0.0, 20.0)), 4.0);
    // A goal in the middle of a lake: they go to its shore, and the game sees how far that is from the point.
    app.world_mut().resource_mut::<Ways>().area(WATER, Vec3::new(20.0, 0.0, 0.0), 24.0, 24.0, 0.0);
    send(&mut app, &[enemy], Vec3::new(20.0, 0.0, 0.0));
    run(&mut app, 12.0);
    assert_eq!(doing(&app, enemy), Doing::Arrived);
    let off = app.world().resource::<Ways>().off(enemy);
    assert!(off > 11.0 && off < 20.0, "{off}");
}

/// Standing on the way to shoot: slowed down to nothing the order stays, and afterwards he goes on without a new one. Told once.
#[test]
fn a_pause_keeps_the_order() {
    let mut app = app(100.0);
    let who = app.world_mut().spawn((Transform::from_xyz(-30.0, 0.0, 0.0), tank())).id();
    send(&mut app, &[who], Vec3::new(30.0, 0.0, 0.0));
    run(&mut app, 3.0);
    app.world_mut().get_mut::<Mover>(who).unwrap().pace = Some(0.0);
    run(&mut app, 3.0);
    let stands = at(&app, who);
    run(&mut app, 12.0);
    assert!(at(&app, who).distance(stands) < 0.1 && stands.x < 0.0, "{stands}");
    assert!(app.world().get::<Mover>(who).unwrap().under_way(), "the order is gone");
    app.world_mut().get_mut::<Mover>(who).unwrap().pace = None;
    let mut told = 0;
    for _ in 0..12 * 60 {
        app.update();
        let news = app.world_mut().resource_mut::<Messages<WaysNews>>().drain().collect::<Vec<_>>();
        told += news.iter().filter(|one| **one == WaysNews::Arrived(who)).count();
    }
    assert!(at(&app, who).distance(Vec3::new(30.0, 0.0, 0.0)) < 1.0 && told == 1, "{}, told {told} times", at(&app, who));
}

/// A game that gives out the places itself asks; it needs no map of its own for that.
#[test]
fn questions_about_places() {
    let mut app = app(100.0);
    wall(&mut app, 0.0, -50.0, -1.5);
    wall(&mut app, 0.0, 1.5, 50.0);
    app.update();
    let (man, tank) = (Kind::person(), Kind::tank(3.4, 6.5));
    let (west, east) = (Vec3::new(-20.0, 0.0, 0.0), Vec3::new(20.0, 0.0, 0.0));
    let mut ways = app.world_mut().resource_mut::<Ways>();
    assert!(ways.fits(&tank, west) && !ways.fits(&tank, Vec3::new(1.5, 0.0, 20.0)) && ways.fits(&man, Vec3::new(1.5, 0.0, 20.0)));
    assert!(ways.reaches(&man, west, east) && !ways.reaches(&tank, west, east), "the door is for people");
    let first = ways.place(&tank, west, west, &[]).unwrap();
    let second = ways.place(&tank, west, west, &[(first, 4.0)]).unwrap();
    assert!(first.distance(west) < 1.0 && second.distance(first) > 7.0 && second.x < -2.0, "{first} {second}");
}
