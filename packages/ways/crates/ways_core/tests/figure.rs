//! Whoever the game moves by itself: the figure of the player.
use ways_core::*;

const FRAME: f32 = 1.0 / 60.0;

/// The figure the player steers walks through nobody: it goes along a tank and squeezes past people.
#[test]
fn the_players_figure_stops_at_vehicles_and_people() {
    let walk = |ways: &mut Ways, hero: Id, to: V2, seconds: f32| {
        let mut path = Vec::new();
        for _ in 0..(seconds / FRAME) as usize {
            let from = ways.at(hero).unwrap();
            let step = to - from;
            let next = ways.slide_past(hero, from, from + step.norm_or(V2::ZERO) * step.len().min(4.0 * FRAME));
            assert!(next.dist(from) <= 4.0 * FRAME * 1.06, "thrown from {from:?} to {next:?}");
            let people = ways.everybody().filter(|other| *other != hero && ways.kind(*other).unwrap().walks);
            let nearest = people.map(|other| ways.at(other).unwrap().dist(next)).fold(f32::MAX, f32::min);
            assert!(nearest > 0.38, "through somebody, {nearest} m");
            ways.put(hero, next, 0.0);
            ways.step(FRAME);
            path.push(next);
        }
        path
    };
    let hero = |ways: &mut Ways, at: V2| {
        let id = ways.join(Kind::person(), 1, at, 0.0);
        ways.by_hand(id, true);
        id
    };
    // Straight at the side of a tank of another side, which stands there: 1.8 m to its middle.
    let mut ways = Ways::square(60.0);
    let tank = ways.join(Kind::tank(3.6, 7.0), 2, v2(0.0, 0.0), 0.0);
    let who = hero(&mut ways, v2(-10.0, 0.4));
    let path = walk(&mut ways, who, v2(10.0, 0.4), 6.0);
    assert!(path.iter().all(|at| at.x < -2.05), "in the tank: {:?}", path.last());
    // Slantwise he gets along it and round it.
    let path = walk(&mut ways, who, v2(-1.0, 12.0), 6.0);
    assert!(path.last().unwrap().dist(v2(-1.0, 12.0)) < 0.2 && ways.at(tank).unwrap().len() < 0.1, "{:?}", path.last());
    // Who gets out of a car stands in it for a moment: he comes out of it, with steps of his own.
    ways.put(who, v2(1.0, 0.0), 0.0);
    let path = walk(&mut ways, who, v2(8.0, 0.0), 3.0);
    assert!(path.last().unwrap().dist(v2(8.0, 0.0)) < 0.2, "he does not get out: {:?}", path.last());

    // A loose row of people: he gets through without going through anybody. A wall behind them is still a wall.
    let mut ways = Ways::square(60.0);
    ways.ground.add(Shape::Box { half: v2(0.5, 20.0) }, v2(5.0, 0.0), 0.0);
    for n in 0..9 {
        ways.join(Kind::person(), 1, v2(0.0, n as f32 * 0.9 - 3.6), 0.0);
    }
    let who = hero(&mut ways, v2(-6.0, 0.1));
    assert!(walk(&mut ways, who, v2(8.0, 0.1), 7.0).iter().all(|at| at.x < 4.21), "in the wall");
    assert!(ways.at(who).unwrap().x > 4.0, "the row held him: {:?}", ways.at(who));
}
