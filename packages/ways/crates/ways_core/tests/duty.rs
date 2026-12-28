//! The ready behaviours: follow, avoid, wander, patrol.
mod common;
use common::*;
use ways_core::*;

/// A little town of sixteen houses with streets between them.
fn town() -> Ways {
    let mut ways = Ways::square(100.0);
    for x in 0..4 {
        for z in 0..4 {
            let at = v2(x as f32 * 20.0 - 30.0, z as f32 * 20.0 - 30.0);
            ways.ground.add(Shape::Box { half: v2(5.0, 6.0) }, at, (x + z) as f32 * 0.1);
        }
    }
    ways
}
fn solid(ways: &Ways, id: Id) -> f32 {
    ways.kind(id).unwrap().half() - ways.ground.gap(ways.at(id).unwrap()).0
}

#[test]
fn a_companion_follows() {
    let mut ways = town();
    let hero = ways.join(Kind::person().speed(4.0), 1, v2(-40.0, -40.0), 0.0);
    let dog = ways.join(Kind::animal(0.4, 0.9).speed(4.5), 1, v2(-42.0, -40.0), 0.0);
    ways.follow(dog, hero, 2.5);
    let mut run = Run::new("a companion follows", ways);
    let (mut most, mut sum, mut count) = (0.0f32, 0.0, 0);
    for goal in [v2(40.0, 40.0), v2(40.0, -40.0), v2(0.0, 0.0), v2(-40.0, 20.0)] {
        run.ways.send(&[hero], goal);
        while run.ways.under_way(hero) {
            run.frame();
            let far = run.ways.at(hero).unwrap().dist(run.ways.at(dog).unwrap());
            (most, sum, count) = (most.max(far), sum + far, count + 1);
            assert!(run.clock() < 200.0, "the leader did not arrive");
        }
        run.pass(4.0);
        let far = run.ways.at(hero).unwrap().dist(run.ways.at(dog).unwrap());
        assert!(far < 4.5, "it waits {far} m away");
        let still = run.ways.velocity(dog).len();
        assert!(still < 0.1, "it does not come to rest: {still} m/s");
    }
    println!("      companion: {:.1} m behind on average, {most:.1} m at most", sum / count as f32);
    assert!(most < 9.0 && sum / (count as f32) < 5.0, "it fell back {most} m");
}

#[test]
fn a_squad_follows_a_tank_and_zombies_hunt() {
    let mut ways = town();
    let tank = ways.join(Kind::tank(3.4, 6.5).speed(3.5), 1, v2(-40.0, -20.0), 0.0);
    let squad = block(&mut ways, &Kind::person(), 1, 6, v2(-40.0, -30.0), 0.0, 1.5);
    for one in &squad {
        ways.follow(*one, tank, 7.0);
    }
    let prey = ways.join(Kind::person().speed(2.0), 3, v2(30.0, 40.0), 0.0);
    let zombies = block(&mut ways, &Kind::zombie().speed(2.4), 2, 8, v2(42.0, 20.0), 0.0, 1.5);
    for one in &zombies {
        ways.follow(*one, prey, 1.0);
    }
    let mut run = Run::new("a squad and zombies", ways);
    run.ways.send(&[tank], v2(40.0, 0.0));
    run.ways.send(&[prey], v2(-40.0, 40.0));
    run.pass(60.0);
    for one in &squad {
        let far = run.ways.at(*one).unwrap().dist(run.ways.at(tank).unwrap());
        assert!(far < 13.0, "a soldier is {far} m from his tank: {}", run.ways.explain(*one));
    }
    let near = zombies.iter().filter(|one| run.ways.at(**one).unwrap().dist(run.ways.at(prey).unwrap()) < 3.0).count();
    assert!(near >= 6, "only {near} of 8 zombies are there");
    let report = run.done();
    assert!(report.in_solid < 0.05 && report.run_over < 0.1, "solid {} under the tank {}", report.in_solid, report.run_over);
}

#[test]
fn sheep_keep_away_from_a_wolf() {
    let mut ways = Ways::square(60.0);
    for (at, half) in [(v2(0.0, 0.0), v2(4.0, 2.0)), (v2(-15.0, 12.0), v2(2.0, 6.0)), (v2(14.0, -12.0), v2(5.0, 1.0))] {
        ways.ground.add(Shape::Box { half }, at, 0.4);
    }
    let wolf = ways.join(Kind::animal(0.5, 1.2).speed(2.5), 2, v2(-25.0, -25.0), 0.0);
    let sheep = block(&mut ways, &Kind::animal(0.6, 1.1).speed(4.5), 1, 10, v2(-10.0, -10.0), 0.0, 1.6);
    for one in &sheep {
        ways.avoid(*one, wolf, 9.0);
    }
    let mut run = Run::new("sheep and a wolf", ways);
    let (mut near, mut count, mut least) = (0, 0, f32::MAX);
    for goal in [v2(-5.0, -8.0), v2(20.0, 20.0), v2(-20.0, 20.0), v2(20.0, -20.0), v2(0.0, 10.0)] {
        run.ways.send(&[wolf], goal);
        for _ in 0..900 {
            run.frame();
            for one in &sheep {
                let far = run.ways.at(*one).unwrap().dist(run.ways.at(wolf).unwrap());
                least = least.min(far);
                (near, count) = (near + usize::from(far < 4.5), count + 1);
                assert!(solid(&run.ways, *one) < 0.05, "in the wall");
            }
        }
    }
    let share = near as f32 / count as f32;
    println!("      sheep: nearer than half the distance {:.1} % of the time, {least:.1} m at least", share * 100.0);
    assert!(share < 0.03 && least > 1.0, "{share} of the time too near, {least} m at least");
}

#[test]
fn townspeople_wander_and_guards_patrol() {
    let mut ways = town();
    let mut folk = Vec::new();
    let mut chance = Chance::new(3);
    for _ in 0..40 {
        let who = ways.join(Kind::person().speed(1.4), 0, v2(chance.range(-45.0, 45.0), -20.0), 0.0);
        ways.wander(who, V2::ZERO, 35.0);
        folk.push(who);
    }
    let points = [v2(-20.0, -45.0), v2(-20.0, 45.0), v2(20.0, 45.0), v2(20.0, -45.0)];
    let guard = ways.join(Kind::person(), 1, points[3], 0.0);
    ways.patrol(guard, &points);
    let mut run = Run::new("a town", ways);
    let mut walked = vec![0.0f32; folk.len()];
    let mut far = 0.0f32;
    let mut seen = Vec::new();
    for _ in 0..150 * 60 {
        run.frame();
        for (one, walked) in folk.iter().zip(&mut walked) {
            *walked += run.ways.velocity(*one).len() * FRAME;
            if run.clock() > 60.0 {
                far = far.max(run.ways.at(*one).unwrap().len());
            }
        }
        let at = run.ways.at(guard).unwrap();
        if let Some(point) = points.iter().position(|point| point.dist(at) < 1.0) {
            if seen.last() != Some(&point) {
                seen.push(point);
            }
        }
    }
    let least = walked.iter().copied().fold(f32::MAX, f32::min);
    println!("      town: everybody walked at least {least:.0} m, the guard was at {seen:?}");
    assert!(least > 40.0, "somebody walked only {least} m");
    assert!(far < 36.5, "somebody left the circle: {far} m");
    assert!(seen.len() >= 5, "the guard was only at {seen:?}");
    assert!(seen.windows(2).all(|two| two[1] == (two[0] + 1) % 4), "the wrong order: {seen:?}");
    let report = run.done();
    assert!(report.still < 4.0, "somebody stood {} s", report.still);
}

#[test]
fn an_order_ends_a_behaviour() {
    let mut ways = town();
    let who = ways.join(Kind::person(), 1, v2(-20.0, 0.0), 0.0);
    ways.wander(who, V2::ZERO, 30.0);
    for _ in 0..300 {
        ways.step(FRAME);
    }
    ways.send(&[who], v2(20.0, 40.0));
    assert_eq!(ways.duty(who), Some(&Duty::None));
    for _ in 0..1800 {
        ways.step(FRAME);
    }
    assert!(ways.at(who).unwrap().dist(v2(20.0, 40.0)) < 0.5, "{:?}", ways.at(who));
}

/// The player steers his own figure through a crowd that is at rest and is never moved; a friend keeps up with him, and
/// he does not get into a house.
#[test]
fn a_figure_moved_by_hand() {
    let mut ways = Ways::square(80.0);
    ways.ground.add(Shape::Box { half: v2(4.0, 4.0) }, v2(0.0, 0.0), 0.3);
    let hero = ways.join(Kind::person(), 1, v2(-25.0, 0.0), 0.0);
    ways.by_hand(hero, true);
    let friend = ways.join(Kind::person().speed(5.0), 1, v2(-27.0, 1.0), 0.0);
    ways.follow(friend, hero, 2.5);
    let crowd: Vec<_> = (0..12).map(|n| ways.join(Kind::person(), 2, v2(-12.0 + (n % 3) as f32, n as f32 - 6.0), 0.0)).collect();
    assert_eq!(ways.send(&[hero], v2(9.0, 9.0)).sent, 0);
    let mut at = v2(-25.0, 0.0);
    let (mut far, mut deep) = (0.0f32, f32::MAX);
    for step in 0..1140 {
        // He holds the key to the right for sixteen seconds.
        let to = if step < 960 { at + v2(3.5 / 60.0, 0.0) } else { at };
        at = ways.ground.slide(at, to, 0.35);
        ways.put(hero, at, 1.57);
        ways.step(1.0 / 60.0);
        assert_eq!(ways.at(hero), Some(at), "somebody else moved him");
        if step == 60 {
            assert!((ways.motion(hero).0 - 3.5).abs() < 0.05, "legs at {:?}", ways.motion(hero));
        }
        far = far.max(ways.at(friend).unwrap().dist(at));
        deep = deep.min(ways.ground.gap(at).0);
        for one in &crowd {
            assert!(ways.at(*one).unwrap().dist(at) > 0.2, "he stands in somebody");
        }
    }
    println!("he came to {:.1} {:.1}; the friend was {far:.1} m behind at most; {deep:.2} m to the house", at.x, at.z);
    assert!(at.x > 6.0, "he did not slide past the house: {at:?}");
    assert!(deep > 0.34 && far < 7.0);
    ways.by_hand(hero, false);
    assert_eq!(ways.send(&[hero], v2(-20.0, 20.0)).sent, 1);
    (0..1200).for_each(|_| ways.step(1.0 / 60.0));
    assert!(ways.at(hero).unwrap().dist(v2(-20.0, 20.0)) < 1.0);
}

/// People stroll about; soldiers of side 2 come through: they run from them and stroll on afterwards.
#[test]
fn townspeople_fear_a_side() {
    let mut ways = town();
    let folk = block(&mut ways, &Kind::person().speed(1.4), 0, 12, v2(0.0, 0.0), 0.0, 2.0);
    for one in &folk {
        ways.wander(*one, V2::ZERO, 25.0);
        ways.fear(*one, Some((2, 10.0)));
    }
    let friend = ways.join(Kind::person(), 1, v2(-40.0, 0.0), 0.0);
    let soldier = ways.join(Kind::person().speed(2.0), 2, v2(40.0, 0.0), 0.0);
    let mut run = Run::new("people who fear soldiers", ways);
    run.pass(10.0);
    run.ways.send(&[soldier], v2(-40.0, 2.0));
    let (mut fast, mut near, mut count) = (0.0f32, 0, 0);
    while run.ways.under_way(soldier) {
        run.frame();
        assert!(run.clock() < 90.0);
        let at = run.ways.at(soldier).unwrap();
        for one in &folk {
            let far = run.ways.at(*one).unwrap().dist(at);
            (near, count) = (near + usize::from(far < 4.0), count + 1);
            fast = fast.max(run.ways.velocity(*one).len());
        }
    }
    assert!((near as f32) < count as f32 * 0.04, "{near} of {count} times nearer than 4 m");
    assert!(fast > 2.5, "they only walk: {fast} m/s");
    run.ways.send(&[friend], v2(40.0, 0.0));
    run.pass(20.0);
    let slow = folk.iter().map(|one| run.ways.velocity(*one).len()).fold(0.0, f32::max);
    assert!(slow < 1.5, "they still run: {slow} m/s");
    let moves = folk.iter().filter(|one| run.ways.under_way(**one)).count();
    assert!(moves >= 3, "only {moves} stroll on");
}
