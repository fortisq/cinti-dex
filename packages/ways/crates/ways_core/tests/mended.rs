//! What was wrong in 0.3.0 and is not any more. Each of these failed with it; its numbers stand beside the limits.
mod common;
use common::overhead::*;
use common::*;
use ways_core::*;

/// Seconds until the last of them stands, at most `most`.
fn go(run: &mut Run, who: &[Id], to: V2, most: f32) -> f32 {
    let from = run.clock();
    run.ways.send(who, to);
    while run.clock() - from < most && who.iter().any(|id| busy(&run.ways, *id)) {
        run.frame();
    }
    run.clock() - from
}

/// Beside the wrecked plane the net saw a place in a corner that no tank can really drive into: from three sides of four it
/// tried for ever.
#[test]
fn a_tank_reaches_the_point_beside_the_wreck() {
    for to in [v2(26.5, 8.5), v2(25.3, 8.8), v2(27.4, 8.5), v2(24.0, 8.0)] {
        for side in 0..8 {
            let mut ways = overhead(&AIRFIELD);
            let from = V2::from_angle(side as f32 * 0.785) * 60.0;
            let from = ways.place(&battle_tank(), from, from, &[]).unwrap();
            let id = ways.join(battle_tank(), 1, from, 0.0);
            let mut run = Run::new("beside the wreck", ways);
            run.pass(0.3);
            let took = go(&mut run, &[id], to, 60.0);
            let far = run.ways.at(id).unwrap().dist(to);
            assert!(took < 60.0 && far < 11.0, "from {from:?} to {to:?}: {took:.0} s, {far:.0} m beside it, {}", run.ways.explain(id));
        }
    }
}

/// So close together that the last ones could not get between the first: 60 s for twenty, now 26.
#[test]
fn twenty_on_an_open_field_settle() {
    let (mut took, mut times) = (0.0, 0);
    for luck in 0..3 {
        LUCK.set(luck);
        let mut ways = Ways::square(200.0);
        let who = block(&mut ways, &battle_tank(), 1, 20, v2(0.0, -55.0), 0.0, 12.0);
        let mut run = Run::new("an open field", ways);
        run.pass(0.3);
        for to in [v2(10.0, 40.0), v2(-50.0, 20.0), v2(45.0, -20.0), v2(0.0, 40.0)] {
            took += go(&mut run, &who, to, 180.0);
            times += 1;
            let far = who.iter().map(|id| run.ways.at(*id).unwrap().dist(to)).sum::<f32>() / 20.0;
            assert!(far < 24.0, "{far} m from the point");
        }
    }
    LUCK.set(0);
    assert!(took / (times as f32) < 40.0, "{} s", took / times as f32);
}

/// The deepest of three is called out of a dead end while the others are parked before it: 92 s, and two of twelve never. Now 42.
#[test]
fn the_deepest_gets_out_of_the_alley() {
    let mut whole = 0.0;
    for luck in 0..8u32 {
        LUCK.set(luck);
        let mut ways = Ways::square(200.0);
        for x in [-3.5, 3.5] {
            wall(&mut ways, v2(x, 0.0), v2(x, 44.0), 0.6);
        }
        wall(&mut ways, v2(-3.5, 44.0), v2(3.5, 44.0), 0.6);
        let mut chance = Chance::new(luck as u64 + 7);
        let head = if luck % 2 == 0 { 0.0 } else { std::f32::consts::PI };
        let who: Vec<Id> = (0..3).map(|n| ways.join(battle_tank(), 1, v2(chance.range(-1.0, 1.0), 37.0 - 12.0 * n as f32), head)).collect();
        let mut run = Run::new("a dead end", ways);
        run.pass(0.5);
        let took = go(&mut run, &who[..1], v2(0.0, -40.0), 150.0);
        assert!(took < 150.0, "start {luck}: {}", run.ways.explain(who[0]));
        whole += took / 8.0;
    }
    LUCK.set(0);
    assert!(whole < 62.0, "{whole} s");
}

/// A tank on it closes the bridge. The one that lies a little slanted was not noticed.
#[test]
fn nobody_fits_on_a_narrow_bridge() {
    let mut ways = overhead(&RIVER);
    for (x, z, turn) in RIVER.bridges {
        for along in -6..=5 {
            let at = v2(*x, *z) + v2(0.0, along as f32).turned(*turn);
            assert!(!ways.fits(&battle_tank(), at), "{along} m from the middle of the bridge at {x} {z}");
        }
    }
}

/// Sent to the edge of the map all of them stood with an end up to 2.4 metres outside.
#[test]
fn a_tank_at_the_edge_stays_on_the_map() {
    let mut ways = Ways::square(150.0);
    let id = ways.join(battle_tank(), 1, V2::ZERO, 0.0);
    let mut run = Run::new("the edge", ways);
    run.pass(0.3);
    for n in 0..16 {
        let way = V2::from_angle(n as f32 * 2.4);
        let to = way * (74.5 / way.x.abs().max(way.z.abs()));
        assert!(go(&mut run, &[id], to, 60.0) < 60.0);
        run.pass(1.0);
        let out = corners(&run.ways, id).iter().map(|p| p.x.abs().max(p.z.abs()) - 75.0).fold(f32::MIN, f32::max);
        assert!(out < 0.2 && run.ways.at(id).unwrap().dist(to) < 9.0, "{out} m outside at {to:?}");
    }
}

/// What `place` answers has to fit: of 2025 points 124, 84 and 30 got one that `fits` refuses.
#[test]
fn place_and_fits_agree() {
    for map in [&CITY, &RIVER, &AIRFIELD] {
        let mut ways = overhead(map);
        let from = v2(map.tanks[0].0, map.tanks[0].1);
        let mut bad = 0;
        for z in -22..=22 {
            for x in -22..=22 {
                let at = ways.place(&battle_tank(), v2(x as f32 * 3.1, z as f32 * 3.1), from, &[]).unwrap();
                bad += usize::from(!ways.fits(&battle_tank(), at));
            }
        }
        assert!(bad < 15, "{}: {bad} of 2025", map.name);
    }
}

/// A question costs as much on a map of a kilometre as on a small one: it was fifty times as much, 2 to 3 ms, and that for every
/// tank that looked for another place in the middle of a game.
#[test]
fn a_large_map_makes_no_question_dear() {
    let time = |size: f32| {
        let mut ways = Ways::square(size);
        ways.ground.add(Shape::Box { half: v2(4.0, 4.0) }, v2(10.0, 10.0), 0.3);
        ways.place(&battle_tank(), v2(10.0, 10.0), V2::ZERO, &[]);
        let mut best = f32::MAX;
        for n in 0..60 {
            let begun = std::time::Instant::now();
            assert!(ways.place(&battle_tank(), v2(n as f32 * 0.7 - 20.0, 10.0), V2::ZERO, &[]).is_some());
            best = best.min(begun.elapsed().as_secs_f32() * 1000.0);
        }
        best
    };
    let (small, large) = (time(150.0), time(1000.0));
    assert!(large < small * 6.0 + 0.1, "{large} ms on a large map, {small} on a small one");
}
