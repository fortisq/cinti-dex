//! The situations in which movers get stuck, each one played through and measured.
use super::*;

/// Water with one bridge over it, from south to north.
fn bridge(size: f32, wide: f32, long: f32) -> Ways {
    let mut ways = Ways::square(size);
    ways.ground.lay(WATER, Shape::Box { half: v2(size, long * 0.5) }, V2::ZERO, 0.0);
    ways.ground.lay(BRIDGE, Shape::Box { half: v2(wide * 0.5, long * 0.5 + 0.6) }, V2::ZERO, 0.0);
    ways
}

pub fn bridge_for_one_20_against_20() -> Report {
    let mut ways = bridge(80.0, 1.0, 12.0);
    let south = block(&mut ways, &Kind::person(), 1, 20, v2(0.0, -20.0), 0.0, 1.3);
    let north = block(&mut ways, &Kind::person(), 2, 20, v2(0.0, 20.0), 3.14, 1.3);
    ways.send(&south, v2(0.0, 22.0));
    ways.send(&north, v2(0.0, -22.0));
    let mut run = Run::new("bridge for one, 20 against 20", ways);
    run.go(180.0);
    run.done()
}

pub fn bridge_for_one_with_tanks_6_against_6() -> Report {
    let mut ways = bridge(160.0, 5.0, 18.0);
    let tank = Kind::tank(3.6, 7.5);
    let south = block(&mut ways, &tank, 1, 6, v2(0.0, -45.0), 0.0, 11.0);
    let north = block(&mut ways, &tank, 2, 6, v2(0.0, 45.0), 3.14, 11.0);
    ways.send(&south, v2(0.0, 48.0));
    ways.send(&north, v2(0.0, -48.0));
    let mut run = Run::new("bridge for one, tanks 6 against 6", ways);
    run.go(240.0);
    run.done()
}

pub fn door_60_people() -> Report {
    let mut ways = Ways::square(60.0);
    wall(&mut ways, v2(-30.0, 0.0), v2(-0.6, 0.0), 0.4);
    wall(&mut ways, v2(0.6, 0.0), v2(30.0, 0.0), 0.4);
    let who = block(&mut ways, &Kind::person(), 1, 60, v2(0.0, -12.0), 0.0, 1.1);
    ways.send(&who, v2(0.0, 14.0));
    let mut run = Run::new("a door, 60 people", ways);
    run.go(180.0);
    run.done()
}

pub fn door_from_both_sides() -> Report {
    let mut ways = Ways::square(60.0);
    wall(&mut ways, v2(-30.0, 0.0), v2(-0.6, 0.0), 0.4);
    wall(&mut ways, v2(0.6, 0.0), v2(30.0, 0.0), 0.4);
    let south = block(&mut ways, &Kind::person(), 1, 25, v2(0.0, -12.0), 0.0, 1.2);
    let north = block(&mut ways, &Kind::person(), 1, 25, v2(0.0, 12.0), 3.14, 1.2);
    ways.send(&south, v2(0.0, 14.0));
    ways.send(&north, v2(0.0, -14.0));
    let mut run = Run::new("a door, 25 from both sides", ways);
    run.go(180.0);
    run.done()
}

pub fn crowd_crossing_a_square() -> Report {
    let mut ways = Ways::square(80.0);
    for (x, z) in [(-28.0, -28.0), (28.0, -28.0), (-28.0, 28.0), (28.0, 28.0)] {
        ways.ground.add(Shape::Box { half: v2(12.0, 12.0) }, v2(x, z), 0.0);
    }
    ways.ground.add(Shape::Round { radius: 2.5 }, V2::ZERO, 0.0);
    for (from, side) in [(v2(0.0, -28.0), 1), (v2(0.0, 28.0), 2), (v2(-28.0, 0.0), 3), (v2(28.0, 0.0), 4)] {
        let who = block(&mut ways, &Kind::person(), side, 40, from, (-from).angle(), 1.3);
        ways.send(&who, -from);
    }
    let mut run = Run::new("four crowds of 40 cross a square", ways);
    run.go(120.0);
    run.done()
}

pub fn dead_end() -> Report {
    let mut ways = Ways::square(80.0);
    // A lane closed at its end: the goal lies right behind the wall.
    wall(&mut ways, v2(-5.0, -10.0), v2(-5.0, 12.0), 0.6);
    wall(&mut ways, v2(5.0, -10.0), v2(5.0, 12.0), 0.6);
    wall(&mut ways, v2(-5.0, 12.0), v2(5.0, 12.0), 0.6);
    let feet = block(&mut ways, &Kind::person(), 1, 8, v2(-2.8, 8.0), 0.0, 1.0);
    let car = ways.join(Kind::car(1.9, 4.4), 1, v2(2.0, 8.0), 0.0);
    let mut all = feet.clone();
    all.push(car);
    let tank = ways.join(Kind::tank(3.4, 6.5), 1, v2(0.0, -2.0), 0.0);
    all.push(tank);
    ways.send(&all, v2(0.0, 24.0));
    let mut run = Run::new("out of a dead end", ways);
    run.go(90.0);
    run.done()
}

pub fn spiral() -> Report {
    let mut ways = Ways::square(80.0);
    // Four turns of wall, a lane of three metres.
    let points: Vec<V2> = (0..=160).map(|n| {
        let angle = n as f32 * std::f32::consts::TAU / 40.0;
        V2::from_angle(angle) * (4.0 + angle * 0.6)
    }).collect();
    ways.ground.add(Shape::Line { points, half: 0.25 }, V2::ZERO, 0.0);
    let who = block(&mut ways, &Kind::person(), 1, 12, v2(30.0, -30.0), 0.0, 1.2);
    ways.send(&who, V2::ZERO);
    let mut run = Run::new("into a spiral", ways);
    run.go(180.0);
    run.done()
}

pub fn everybody_to_one_point() -> Report {
    let mut ways = Ways::square(160.0);
    let mut all = Vec::new();
    for n in 0..8 {
        let from = V2::from_angle(n as f32 * 0.785) * 60.0;
        all.extend(block(&mut ways, &Kind::person(), 1, 12, from, 0.0, 1.3));
        let tank = V2::from_angle(n as f32 * 0.785 + 0.4) * 60.0;
        all.push(ways.join(if n % 2 == 0 { Kind::tank(3.6, 7.0) } else { Kind::car(2.0, 4.5) }, 1, tank, n as f32));
    }
    ways.send(&all, v2(5.0, 5.0));
    let mut run = Run::new("everybody to one point", ways);
    run.go(120.0);
    run.done()
}

pub fn a_wreck_in_the_way_of_a_convoy() -> Report {
    let mut ways = Ways::square(200.0);
    // A street between two rows of houses.
    for n in 0..9 {
        for x in [-14.0, 14.0] {
            ways.ground.add(Shape::Box { half: v2(6.0, 9.0) }, v2(x, -80.0 + n as f32 * 20.0), 0.0);
        }
    }
    let tank = Kind::tank(3.6, 7.0);
    let who: Vec<Id> = (0..6).map(|n| ways.join(tank.clone(), 1, v2(0.0, -90.0 + n as f32 * 11.0), 0.0)).collect();
    ways.send(&who, v2(0.0, 80.0));
    let mut run = Run::new("a wreck before a convoy", ways);
    run.pass(4.0);
    let first = run.ways.at(who[5]).unwrap();
    run.ways.ground.add(Shape::Box { half: v2(1.8, 3.5) }, first + v2(-1.5, 14.0), 0.5);
    run.go(120.0);
    run.done()
}

pub fn a_gate_that_closes_and_opens() -> Report {
    let mut ways = Ways::square(100.0);
    // A wall with a gate in the middle and a longer way round in the east.
    wall(&mut ways, v2(-50.0, 0.0), v2(-3.0, 0.0), 1.0);
    wall(&mut ways, v2(3.0, 0.0), v2(38.0, 0.0), 1.0);
    let who = block(&mut ways, &Kind::person(), 1, 16, v2(0.0, -30.0), 0.0, 1.3);
    let tank = ways.join(Kind::tank(3.4, 6.5), 1, v2(-10.0, -34.0), 0.0);
    let mut all = who.clone();
    all.push(tank);
    ways.send(&all, v2(0.0, 25.0));
    let mut run = Run::new("a gate closes before them", ways);
    run.pass(8.0);
    wall(&mut run.ways, v2(-3.0, 0.0), v2(3.0, 0.0), 1.0);
    run.go(120.0);
    run.done()
}

/// The same without another way: they say so, and go on when it opens.
pub fn a_gate_that_closes_for_good() -> Report {
    let mut ways = Ways::square(100.0);
    wall(&mut ways, v2(-50.0, 0.0), v2(-3.0, 0.0), 1.0);
    wall(&mut ways, v2(3.0, 0.0), v2(50.0, 0.0), 1.0);
    let who = block(&mut ways, &Kind::person(), 1, 9, v2(0.0, -30.0), 0.0, 1.3);
    ways.send(&who, v2(0.0, 25.0));
    let mut run = Run::new("a gate closes, no other way", ways);
    run.pass(5.0);
    let gate = wall(&mut run.ways, v2(-3.0, 0.0), v2(3.0, 0.0), 1.0);
    run.pass(5.0);
    let all = who.iter().all(|id| run.ways.state(*id) == Some(State::Stuck(Reason::NoWay)));
    run.expect(all && run.report.told == 9, "not everybody said that there is no way");
    run.ways.ground.remove(gate);
    run.go(60.0);
    run.done()
}

pub fn parked_friends_before_the_goal() -> Report {
    let mut ways = Ways::square(120.0);
    // A yard with one entrance, six metres wide, and friends parked right in it.
    wall(&mut ways, v2(-20.0, 0.0), v2(-3.0, 0.0), 1.0);
    wall(&mut ways, v2(3.0, 0.0), v2(20.0, 0.0), 1.0);
    wall(&mut ways, v2(-20.0, 0.0), v2(-20.0, 40.0), 1.0);
    wall(&mut ways, v2(20.0, 0.0), v2(20.0, 40.0), 1.0);
    wall(&mut ways, v2(-20.0, 40.0), v2(20.0, 40.0), 1.0);
    let tank = Kind::tank(3.6, 7.0);
    let parked = ways.join(tank.clone(), 1, v2(0.0, 0.0), 1.57 * 0.0);
    let feet: Vec<Id> = (0..5).map(|n| ways.join(Kind::person(), 1, v2(-2.0 + n as f32, -6.0), 0.0)).collect();
    let who = block(&mut ways, &tank, 1, 3, v2(0.0, -35.0), 0.0, 10.0);
    ways.send(&who, v2(0.0, 22.0));
    let mut run = Run::new("parked friends in the entrance", ways);
    run.go(90.0);
    // Those who made room are back.
    run.pass(20.0);
    for (id, home) in [(parked, v2(0.0, 0.0)), (feet[0], v2(-2.0, -6.0)), (feet[4], v2(2.0, -6.0))] {
        let at = run.ways.at(id).unwrap();
        run.expect(at.dist(home) < 5.0, &format!("who made room at {home:?} is now at {at:?}"));
    }
    run.done()
}

pub fn a_goal_inside_a_house() -> Report {
    let mut ways = Ways::square(80.0);
    // Four walls and a door in the south.
    wall(&mut ways, v2(-6.0, 5.0), v2(6.0, 5.0), 0.4);
    wall(&mut ways, v2(-6.0, -5.0), v2(-6.0, 5.0), 0.4);
    wall(&mut ways, v2(6.0, -5.0), v2(6.0, 5.0), 0.4);
    wall(&mut ways, v2(-6.0, -5.0), v2(-0.6, -5.0), 0.4);
    wall(&mut ways, v2(0.6, -5.0), v2(6.0, -5.0), 0.4);
    let who = block(&mut ways, &Kind::person(), 1, 10, v2(0.0, 30.0), 3.14, 1.2);
    let tank = ways.join(Kind::tank(3.4, 6.5), 1, v2(20.0, 25.0), 3.14);
    let mut all = who.clone();
    all.push(tank);
    ways.send(&all, v2(0.0, 0.0));
    let mut run = Run::new("a goal inside a house", ways);
    run.go(60.0);
    let inside = who.iter().filter(|id| run.ways.at(**id).is_some_and(|at| at.x.abs() < 6.0 && at.z.abs() < 5.0)).count();
    run.expect(inside == 10, &format!("{inside} of 10 are in the house"));
    let tank = run.ways.at(tank).unwrap();
    run.expect(tank.len() > 6.0 && tank.len() < 18.0, &format!("the tank stands at {tank:?}"));
    run.done()
}

pub fn people_run_from_vehicles() -> Report {
    let mut ways = Ways::square(120.0);
    let folk = block(&mut ways, &Kind::person(), 0, 40, V2::ZERO, 0.0, 2.5);
    let tanks: Vec<Id> = (0..3).map(|n| ways.join(Kind::tank(3.6, 7.0), 1, v2(-9.0 + 9.0 * n as f32, -45.0), 0.0)).collect();
    ways.send(&tanks, v2(0.0, 45.0));
    let mut run = Run::new("tanks through a crowd that stands", ways);
    run.go(40.0);
    run.pass(8.0);
    let last = run.report.last;
    run.expect(last < 25.0, &format!("they were held up: {last} s"));
    let _ = folk;
    run.done()
}

pub fn an_enemy_blocks_the_only_way() -> Report {
    let mut ways = Ways::square(80.0);
    wall(&mut ways, v2(-40.0, 0.0), v2(-2.5, 0.0), 1.0);
    wall(&mut ways, v2(2.5, 0.0), v2(40.0, 0.0), 1.0);
    let foe = ways.join(Kind::tank(3.6, 7.0), 2, V2::ZERO, 0.0);
    let who = ways.join(Kind::tank(3.6, 7.0), 1, v2(0.0, -25.0), 0.0);
    ways.send(&[who], v2(0.0, 25.0));
    let mut run = Run::new("an enemy in the only way", ways);
    run.pass(25.0);
    let told = run.ways.state(who) == Some(State::Stuck(Reason::Enemy));
    run.expect(told, "it did not say that an enemy is in the way");
    let stays = run.ways.at(foe).unwrap().len() < 0.8;
    run.expect(stays, "the enemy made room");
    run.ways.leave(foe);
    run.go(30.0);
    run.done()
}

/// The street of the first small game that was made with this: houses on both sides, a river with one bridge, things that
/// lie about, tanks 4 m wide and 10 m long. Two armies go past each other, a tank is hit in the narrowest place and lies
/// there for 20 seconds; after a minute all of them are sent back, half of them into a house.
pub fn a_street_with_a_bridge_and_a_wreck() -> Report {
    let mut ways = Ways::square(150.0);
    let river = vec![v2(-75.0, -6.0), v2(-20.0, 0.0), v2(20.0, 0.0), v2(75.0, 8.0)];
    ways.ground.lay(ROAD, Shape::Line { points: vec![v2(0.0, 75.0), v2(0.0, -75.0)], half: 4.5 }, V2::ZERO, 0.0);
    ways.ground.lay(WATER, Shape::Line { points: river, half: 5.5 }, V2::ZERO, 0.0);
    ways.ground.lay(BRIDGE, Shape::Box { half: v2(3.25, 7.0) }, V2::ZERO, 0.0);
    let mut put = |wide: f32, long: f32, x: f32, z: f32, turn: f32| {
        ways.ground.add(Shape::Box { half: v2(wide * 0.5, long * 0.5) }, v2(x, z), turn);
    };
    for (n, z) in [22.0f32, 36.0, 50.0, -22.0, -50.0].into_iter().enumerate() {
        put(9.1, 12.84, -14.0, z, 1.57 + 0.1 * n as f32);
        let (wide, long) = if n % 2 == 0 { (8.07, 6.95) } else { (7.78, 8.0) };
        put(wide, long, 13.0, z + 2.0, 0.15 * n as f32);
    }
    for side in [-3.35, 3.35] {
        put(0.2, 14.0, side, 0.0, 0.0);
    }
    for (wide, long, x, z, turn) in [
        (2.19, 5.0, 2.5, 24.0, 0.5), (3.41, 1.22, -3.0, 40.0, 0.2), (3.41, 1.22, 3.2, -18.0, 1.3), (0.83, 0.83, -5.0, 16.0, 0.3),
        (0.83, 0.83, -5.9, 16.3, 0.9), (2.22, 1.84, 6.0, -34.0, 0.0), (3.51, 0.65, -5.0, -36.0, 0.1), (0.96, 0.96, -9.0, -12.0, 0.4),
        (2.91, 3.9, 9.0, -11.0, 0.0),
    ] {
        put(wide, long, x, z, turn);
    }
    let mut army = |kind: Kind, z: f32, look: f32| -> Vec<Id> {
        let head = if look > 0.0 { 0.0 } else { std::f32::consts::PI };
        let tanks = (0..4).map(|n| (kind.clone(), v2(-8.0 + (n % 2) as f32 * 9.0, z - (n / 2) as f32 * look * 13.0)));
        let feet = (0..12).map(|n| (Kind::person().speed(3.6), v2(8.0 + (n % 4) as f32 * 1.4, z - look * (n / 4) as f32 * 1.5)));
        tanks.chain(feet).collect::<Vec<_>>().into_iter().map(|(kind, at)| ways.join(kind, 1, shaken(at, 0.5), head)).collect()
    };
    let blue = army(Kind::tank(4.04, 9.98), 60.0, -1.0);
    let red = army(Kind::tank(3.77, 10.55), -60.0, 1.0);
    for n in 0..8 {
        let who = ways.join(Kind::person().speed(1.4), 1, v2(-3.0 + n as f32, 30.0), 0.0);
        ways.wander(who, v2(0.0, 30.0), 14.0);
    }
    ways.send(&blue, v2(0.0, -34.0));
    ways.send(&red, v2(0.0, 34.0));
    let mut run = Run::new("a street with a bridge and a wreck", ways);
    let mut hit = None;
    while run.clock() < 200.0 && hit.is_none() {
        run.frame();
        hit = blue[..4].iter().copied().find(|id| run.ways.at(*id).unwrap().z < -14.0);
    }
    let Some(hit) = hit else { return run.done() };
    let (at, turn) = (run.ways.at(hit).unwrap(), run.ways.head(hit).unwrap());
    run.ways.leave(hit);
    let wreck = run.ways.ground.add(Shape::Box { half: v2(2.02, 4.99) }, at, turn);
    run.pass(20.0);
    run.ways.ground.remove(wreck);
    let blue: Vec<Id> = blue.into_iter().filter(|id| *id != hit).collect();
    let all: Vec<Id> = blue.iter().chain(&red).copied().collect();
    run.round_of("past each other", &all, 300.0);
    run.ways.send(&blue, v2(-14.0, 50.0));
    run.ways.send(&red, v2(30.0, -40.0));
    run.round_of("and back", &all, 300.0);
    run.done()
}

/// Long tanks parked close along the walls of a yard and at the edge of the map, some half outside: there they cannot
/// turn, and still all of them get out.
pub fn parked_along_a_wall() -> Report {
    let mut ways = Ways::square(120.0);
    for (from, to) in [((-25.0, -15.0), (-25.0, 15.0)), ((-25.0, 15.0), (15.0, 15.0)), ((-25.0, -15.0), (15.0, -15.0)),
                       ((15.0, -15.0), (15.0, -4.0)), ((15.0, 4.0), (15.0, 15.0))] {
        wall(&mut ways, v2(from.0, from.1), v2(to.0, to.1), 0.5);
    }
    let tank = Kind::tank(4.0, 10.0);
    let quarter = std::f32::consts::FRAC_PI_2;
    let who: Vec<Id> = [(-22.6, 0.0, 0.0), (-8.0, 12.6, quarter), (4.0, 12.6, quarter), (-8.0, -12.6, -quarter),
                        (-20.0, 58.0, 0.0), (0.0, 57.5, quarter), (-58.0, -30.0, 0.0), (57.0, 57.0, 0.0)]
        .into_iter().map(|(x, z, head)| ways.join(tank.clone(), 1, shaken(v2(x, z), 0.15), head)).collect();
    ways.send(&who, v2(30.0, -40.0));
    let mut run = Run::new("parked along a wall and at the edge", ways);
    run.go(120.0);
    let near = who.iter().all(|id| run.ways.at(*id).unwrap().dist(v2(30.0, -40.0)) < 40.0);
    run.expect(near, "somebody ended far from where he was sent");
    run.done()
}

pub fn who_is_put_into_a_house_comes_out() -> Report {
    let mut ways = Ways::square(80.0);
    ways.ground.add(Shape::Box { half: v2(6.0, 6.0) }, V2::ZERO, 0.2);
    let man = ways.join(Kind::person(), 1, v2(1.0, 2.0), 0.0);
    let tank = ways.join(Kind::tank(3.4, 6.5), 1, v2(4.0, -5.0), 0.0);
    let mut run = Run::new("who is put into a house comes out", ways);
    run.pass(10.0);
    let ground = &run.ways.ground;
    let mut free = ground.gap(run.ways.at(man).unwrap()).0 > 0.28;
    let (at, dir) = (run.ways.at(tank).unwrap(), V2::from_angle(run.ways.head(tank).unwrap()));
    for along in [-1.5, 0.0, 1.5] {
        free &= ground.gap(at + dir * along).0 > 1.6;
    }
    run.expect(free, "somebody still stands in the house");
    // They were put into it: that is not their fault.
    run.report.in_solid = 0.0;
    run.done()
}

/// All of them.
pub const ALL: &[(&str, fn() -> Report)] = &[
    ("bridge_for_one_20_against_20", bridge_for_one_20_against_20),
    ("bridge_for_one_with_tanks_6_against_6", bridge_for_one_with_tanks_6_against_6),
    ("door_60_people", door_60_people),
    ("door_from_both_sides", door_from_both_sides),
    ("crowd_crossing_a_square", crowd_crossing_a_square),
    ("dead_end", dead_end),
    ("spiral", spiral),
    ("everybody_to_one_point", everybody_to_one_point),
    ("a_wreck_in_the_way_of_a_convoy", a_wreck_in_the_way_of_a_convoy),
    ("a_gate_that_closes_and_opens", a_gate_that_closes_and_opens),
    ("a_gate_that_closes_for_good", a_gate_that_closes_for_good),
    ("parked_friends_before_the_goal", parked_friends_before_the_goal),
    ("a_goal_inside_a_house", a_goal_inside_a_house),
    ("people_run_from_vehicles", people_run_from_vehicles),
    ("an_enemy_blocks_the_only_way", an_enemy_blocks_the_only_way),
    ("parked_along_a_wall", parked_along_a_wall),
    ("a_street_with_a_bridge_and_a_wreck", a_street_with_a_bridge_and_a_wreck),
    ("who_is_put_into_a_house_comes_out", who_is_put_into_a_house_comes_out),
];
