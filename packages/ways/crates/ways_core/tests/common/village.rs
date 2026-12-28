//! A village with a river and one bridge: a convoy is sent over it and called back while others come the other way. The
//! same places and orders as in a game made from the card, in which one tank stood on the bridge for 27 seconds.
use ways_core::*;

/// x, z, turned by, width, length.
const HOUSES: [(f32, f32, f32, f32, f32); 42] = [
    (-14.0, -30.0, 1.57, 8.46, 6.45), (-14.0, -42.0, 1.57, 7.65, 5.68), (14.0, -30.0, -1.57, 8.02, 6.04),
    (14.0, -42.0, -1.57, 9.73, 5.3), (-14.0, -72.0, 1.57, 7.14, 4.77), (-14.0, -84.0, 1.57, 6.75, 7.78),
    (14.0, -72.0, -1.57, 8.46, 6.45), (14.0, -84.0, -1.57, 8.02, 6.04), (-32.0, -42.0, 0.0, 8.02, 6.04),
    (-34.0, -70.0, 3.14, 9.18, 6.87), (-50.0, -43.0, 0.0, 9.73, 5.3), (-52.0, -69.0, 3.14, 8.46, 6.45),
    (32.0, -42.0, 0.0, 6.75, 7.78), (33.0, -70.0, 3.14, 7.65, 5.68), (50.0, -44.0, 0.0, 9.82, 8.51),
    (52.0, -70.0, 3.14, 7.14, 4.77), (-17.0, 32.0, 1.57, 7.14, 4.77), (-18.0, 47.0, 1.57, 6.75, 7.78),
    (18.0, 34.0, -1.57, 7.65, 5.68), (17.0, 50.0, -1.57, 9.73, 5.3), (36.0, 40.0, 0.0, 8.46, 6.45),
    (12.0, -50.5, 0.4, 2.97, 3.14), (9.5, -49.5, 0.0, 0.69, 0.68), (10.3, -49.2, 0.0, 0.69, 0.68),
    (-8.0, -63.0, 0.0, 0.69, 0.68), (-30.0, 14.0, 0.5, 1.02, 1.11), (24.0, 17.0, 1.0, 1.02, 1.11),
    (44.0, 24.0, 2.0, 1.02, 1.11), (-46.0, 30.0, 0.2, 1.02, 1.11), (-28.0, -18.0, 0.9, 1.02, 1.11),
    (30.0, -20.0, 1.9, 1.02, 1.11), (-25.0, 40.0, 1.57, 3.42, 0.15), (-25.0, 43.4, 1.57, 3.42, 0.15),
    (-25.0, 46.8, 1.57, 3.42, 0.15), (26.5, 30.0, 0.0, 3.42, 0.15), (29.9, 30.0, 0.0, 3.42, 0.15),
    (33.3, 30.0, 0.0, 3.42, 0.15), (6.5, 88.0, 0.0, 1.6, 0.12), (6.5, 62.0, 0.0, 1.6, 0.12),
    (6.5, 22.0, 0.0, 1.6, 0.12), (6.5, -20.0, 0.0, 1.6, 0.12), (6.5, -92.0, 0.0, 1.6, 0.12),
];
const DT: f32 = 1.0 / 30.0;

pub struct Called {
    /// Seconds from the last order until all six are there, the longest time one of them stood still, and the longest time
    /// one waited for its turn before the bridge.
    pub all: f32,
    pub still: f32,
    pub queue: f32,
    pub who: String,
    /// The same, but only as long as the game was told nothing about it.
    pub silent: f32,
}

pub fn town() -> Ways {
    let mut ways = Ways::square(200.0);
    let line = |a: V2, b: V2, half| Shape::Line { points: vec![a, b], half };
    let mut lay = |surface, shape| ways.ground.lay(surface, shape, V2::ZERO, 0.0);
    lay(WATER, line(v2(-100.0, 0.0), v2(100.0, 0.0), 5.0));
    lay(BRIDGE, Shape::Box { half: v2(3.0, 7.0) });
    lay(ROAD, line(v2(0.0, 100.0), v2(0.0, 7.0), 4.0));
    lay(ROAD, line(v2(0.0, -7.0), v2(0.0, -100.0), 4.0));
    lay(ROAD, line(v2(-100.0, -56.0), v2(100.0, -56.0), 4.0));
    for (x, z, turn, wide, long) in HOUSES {
        ways.ground.add(Shape::Box { half: v2(wide * 0.5, long * 0.5) }, v2(x, z), turn);
    }
    ways
}

/// Four tanks go over the bridge, are sent home and, `again` seconds after the beginning, are called back a second time.
pub fn called_back(again: f32) -> Called {
    let mut ways = town();
    let south = std::f32::consts::PI;
    let tank = || Kind::tank(3.67, 9.81);
    let green: Vec<Id> = (0..4)
        .map(|n| ways.join(tank(), 1, v2(if n % 2 == 0 { -4.0 } else { 4.0 }, 66.0 + (n / 2) as f32 * 14.0), south))
        .collect();
    let sand: Vec<Id> = (0..4)
        .map(|n| ways.join(tank(), 2, v2(62.0 + (n % 2) as f32 * 14.0, -59.0 + (n / 2) as f32 * 6.0), -south * 0.5))
        .collect();
    let mut squad = |x: f32, z: f32, side: u8| -> Vec<Id> {
        (0..10).map(|n| ways.join(Kind::person(), side, v2(x + (n % 5) as f32 * 1.6 - 3.2, z + (n / 5) as f32 * 1.8), south)).collect()
    };
    let (behind, rifles, guards, runners) = (squad(-12.0, 66.0, 1), squad(12.0, 66.0, 1), squad(-6.0, -58.0, 2), squad(40.0, -56.0, 2));
    let square = v2(0.0, -56.0);
    let six: Vec<Id> = green.iter().chain(&sand[2..]).copied().collect();
    let mut out = Called { all: 999.0, still: 0.0, queue: 0.0, who: String::new(), silent: 0.0 };
    let mut stood = vec![(0.0f32, 0.0f32, 0.0f32); six.len()];
    let mut done = 0;
    for n in 0..(200.0 / DT) as usize {
        let now = n as f32 * DT;
        if done == 0 && now > 1.0 {
            done = 1;
            ways.send(&green, square);
            behind.iter().for_each(|one| ways.follow(*one, green[0], 2.5));
            ways.send_facing(&rifles, v2(0.0, -24.0), Some(south));
            guards.iter().for_each(|one| ways.wander(*one, square, 14.0));
            ways.send(&runners, v2(-40.0, -56.0));
            sand[..2].iter().for_each(|one| ways.patrol(*one, &[v2(-60.0, -56.0), v2(-24.0, -90.0), v2(60.0, -56.0)]));
        }
        if done == 1 && now > 30.0 {
            done = 2;
            ways.send(&runners, v2(30.0, 18.0));
        }
        if done == 2 && now > 40.0 {
            done = 3;
            ways.send_together(&green, v2(0.0, 74.0));
            ways.send(&rifles, v2(0.0, 60.0));
        }
        if done == 3 && now > again - 2.0 {
            done = 4;
            ways.send(&sand[2..], v2(-4.0, 50.0));
        }
        if done == 4 && now > again {
            done = 5;
            ways.send(&green, v2(0.0, -30.0));
        }
        ways.step(DT);
        if let Ok(from) = std::env::var("WAYS_FROM") {
            if done == 5 && n % 30 == 0 && now >= from.parse().unwrap() {
                for id in &six {
                    println!("      {now:.0} {id:?} {:.2} {}", ways.head(*id).unwrap(), ways.explain(*id));
                }
            }
        }
        for (id, stood) in six.iter().zip(&mut stood) {
            let (speed, turn) = ways.motion(*id);
            if !ways.under_way(*id) || speed.abs() > 0.1 || turn.abs() > 0.05 || ways.velocity(*id).len() > 0.1 {
                *stood = (0.0, 0.0, 0.0);
                continue;
            }
            if ways.state(*id) == Some(State::Waiting) {
                stood.2 += DT;
                out.queue = out.queue.max(if done == 5 { stood.2 } else { 0.0 });
                continue;
            }
            stood.0 += DT;
            stood.1 = if matches!(ways.state(*id), Some(State::Stuck(_))) { 0.0 } else { stood.1 + DT };
            if done == 5 && stood.0 > out.still {
                (out.still, out.who) = (stood.0, format!("{now:.0} s: {}", ways.explain(*id)));
            }
            out.silent = out.silent.max(if done == 5 { stood.1 } else { 0.0 });
        }
        if done == 5 && six.iter().all(|id| ways.state(*id) == Some(State::Arrived)) {
            out.all = now - again;
            break;
        }
    }
    out
}
