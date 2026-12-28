//! What two readers broke in the first version, one test for each: all of these failed before.
mod common;
use common::*;
use ways_core::*;

fn news(ways: &mut Ways) -> (usize, usize) {
    let (mut arrived, mut stuck) = (0, 0);
    for one in ways.take_news() {
        match one {
            News::Arrived(_) => arrived += 1,
            News::Stuck(..) => stuck += 1,
            _ => {}
        }
    }
    (arrived, stuck)
}
fn kinds() -> [(&'static str, Kind); 5] {
    [
        ("person", Kind::person()),
        ("animal", Kind::animal(0.8, 2.0)),
        ("small tank", Kind::tank(2.0, 3.0)),
        ("tank", Kind::tank(3.5, 7.0)),
        ("car", Kind::car(1.9, 4.5)),
    ]
}
fn pass(ways: &mut Ways, seconds: f32) {
    for _ in 0..(seconds / FRAME) as usize {
        ways.step(FRAME);
    }
}

/// A house is built where somebody is just going to: he gets another place beside it.
#[test]
fn a_house_is_built_on_the_goal() {
    let mut bad = Vec::new();
    for (name, kind) in kinds() {
        for size in [2.0f32, 4.0, 8.0, 16.0] {
            for seed in 1..=4 {
                let mut chance = Chance::new(seed * 7 + 11);
                let mut ways = Ways::square(80.0);
                let who = ways.join(kind.clone(), 1, v2(-20.0, 0.0), 1.57);
                let goal = v2(15.0, chance.range(-10.0, 10.0));
                ways.send(&[who], goal);
                pass(&mut ways, 1.0);
                let at = goal + v2(chance.range(-0.3, 0.3), chance.range(-0.3, 0.3)) * size;
                ways.ground.add(Shape::Box { half: v2(size * 0.5, size * 0.5) }, at, chance.range(-1.5, 1.5));
                pass(&mut ways, 40.0);
                let far = ways.at(who).unwrap().dist(goal);
                if ways.under_way(who) || far > size + 12.0 {
                    bad.push(format!("{name}, house {size}, {seed}: {far:.1} m off, {}", ways.explain(who)));
                }
            }
        }
    }
    assert!(bad.is_empty(), "{} do not get there:\n{}", bad.len(), bad.join("\n"));
}

/// Whatever is built on top of somebody, standing or on the way: he comes out, and does not shiver in there.
#[test]
fn out_of_whatever_is_built_on_top() {
    let mut bad = Vec::new();
    for (name, kind) in kinds() {
        for parts in [1, 2, 3, 9] {
            for goes in [false, true] {
                for seed in 1..=4 {
                    let mut chance = Chance::new(seed * 13 + parts as u64);
                    let mut ways = Ways::square(100.0);
                    let who = ways.join(kind.clone(), 1, V2::ZERO, chance.range(-3.0, 3.0));
                    pass(&mut ways, 1.0);
                    if goes {
                        ways.send(&[who], v2(35.0, 0.0));
                        pass(&mut ways, 1.0);
                    }
                    let at = ways.at(who).unwrap();
                    let (size, turn) = (if parts == 9 { 40.0 } else { 8.0 }, chance.range(-3.0, 3.0));
                    for part in 0..if parts == 9 { 1 } else { parts } {
                        let off = [2.5, -2.5, 0.0][part % 3] + chance.range(-0.5, 0.5);
                        let to = if part == 2 { v2(0.0, 2.5) } else if parts == 9 { V2::ZERO } else { v2(off, chance.range(-2.0, 2.0)) };
                        ways.ground.add(Shape::Box { half: v2(size * 0.5, size * 0.5) }, at + to.turned(turn), turn);
                    }
                    let (mut shivers, mut last) = (0, 0.0);
                    for _ in 0..(45.0 / FRAME) as usize {
                        ways.step(FRAME);
                        let turns = ways.motion(who).1;
                        if turns * last < 0.0 && turns.abs() > 0.3 {
                            shivers += 1;
                        }
                        last = turns;
                    }
                    let gap = ways.ground.gap(ways.at(who).unwrap()).0;
                    if gap < 0.0 || shivers > 12 {
                        bad.push(format!("{name}, {parts} boxes, {goes}, {seed}: {gap:.1}, {shivers} turns, {}", ways.explain(who)));
                    }
                }
            }
        }
    }
    assert!(bad.is_empty(), "{} are still in there:\n{}", bad.len(), bad.join("\n"));
}

/// A gap as wide as the card promises is taken, wherever it lies and however the wall is turned.
#[test]
fn gaps_the_card_promises() {
    let mut bad = Vec::new();
    for (name, kind, wide) in [
        ("person", Kind::person(), 0.7),
        ("tank", Kind::tank(3.6, 7.0), 4.2),
        ("long tank", Kind::tank(3.67, 9.81), 4.3),
        ("car", Kind::car(1.9, 4.5), 2.5),
    ] {
        for size in [80.0, 160.0] {
            for n in 0..24 {
                // The wall lies a little beside the net each time; half of them are turned.
                let turn = if n < 12 { 0.0 } else { (n - 11) as f32 * 0.13 };
                let off = n as f32 * 0.083;
                let mut ways = Ways::square(size);
                let out = |x: f32, z: f32| v2(x, z).turned(turn) + v2(off, off * 0.7);
                for side in [-1.0f32, 1.0] {
                    let long = size;
                    let middle = out(side * (wide * 0.5 + long * 0.5), 0.0);
                    ways.ground.add(Shape::Box { half: v2(long * 0.5, 0.25) }, middle, turn);
                }
                let who = ways.join(kind.clone(), 1, out(6.0, -22.0), turn);
                let goal = out(-5.0, 20.0);
                ways.send(&[who], goal);
                pass(&mut ways, 40.0);
                let at = ways.at(who).unwrap();
                if at.dist(goal) > kind.length * 0.5 + 1.0 {
                    bad.push(format!("{name}, gap {wide}, map {size}, wall {n}: {:.1} m off, {}", at.dist(goal), ways.explain(who)));
                }
            }
        }
    }
    assert!(bad.is_empty(), "{} do not go through:\n{}", bad.len(), bad.join("\n"));
}

/// The body is the model with its corners: neither in a house nor in another vehicle.
#[test]
fn corners_stay_out_of_houses_and_of_each_other() {
    let mut bad = Vec::new();
    for seed in 1..=10u64 {
        let mut chance = Chance::new(seed);
        let mut ways = Ways::square(110.0);
        for _ in 0..16 {
            let at = v2(chance.range(-50.0, 50.0), chance.range(-50.0, 50.0));
            ways.ground.add(Shape::Box { half: v2(chance.range(1.5, 6.0), chance.range(1.5, 6.0)) }, at, chance.range(0.0, 3.0));
        }
        let mut who = Vec::new();
        for n in 0..14 {
            let kind = [Kind::tank(3.5, 7.0), Kind::tank(3.67, 9.81), Kind::car(1.9, 4.5), Kind::car(2.5, 8.0)][n % 4].clone();
            // Not on top of each other and of the houses: that would be another question.
            for _ in 0..200 {
                let (at, head) = (v2(chance.range(-46.0, 46.0), chance.range(-46.0, 46.0)), chance.range(-3.0, 3.0));
                let free = who.iter().all(|id| ways.at(*id).unwrap().dist(at) > 12.0) && ways.ground.gap(at).0 > 5.5;
                if free {
                    who.push(ways.join(kind.clone(), 1, at, head));
                    break;
                }
            }
        }
        let mut run = Run::new("corners", ways);
        for _ in 0..3 {
            for team in who.chunks(5) {
                let to = v2(chance.range(-40.0, 40.0), chance.range(-40.0, 40.0));
                run.ways.send(team, to);
            }
            run.pass(14.0);
        }
        let report = run.done();
        if report.corner > 0.12 || report.hulls > 0.12 {
            bad.push(format!("{seed}: corner {:.2} m in a house, hulls {:.2} m in each other", report.corner, report.hulls));
        }
    }
    assert!(bad.is_empty(), "{}", bad.join("\n"));
}

/// Two columns over a bridge that is nearly wide enough for two.
#[test]
fn both_ways_over_a_bridge_nearly_wide_enough() {
    let mut bad = Vec::new();
    for wide in [5.5f32, 7.0, 8.0, 9.0, 10.0, 11.0, 13.0, 16.0] {
        for seed in 1..=2u64 {
            let mut chance = Chance::new(seed * 77 + 3);
            let mut ways = Ways::square(120.0);
            ways.ground.lay(WATER, Shape::Line { points: vec![v2(-70.0, 0.0), v2(70.0, 0.0)], half: 6.0 }, V2::ZERO, 0.0);
            ways.ground.lay(BRIDGE, Shape::Box { half: v2(wide * 0.5, 9.0) }, V2::ZERO, 0.0);
            for side in [-1.0f32, 1.0] {
                let who: Vec<Id> = (0..6)
                    .map(|n| {
                        let at = v2((n % 3) as f32 * 9.0 - 9.0 + chance.range(-1.0, 1.0), side * (28.0 + (n / 3) as f32 * 13.0 + chance.range(-1.0, 1.0)));
                        ways.join(Kind::tank(3.5, 7.0), 1, at, if side < 0.0 { 0.0 } else { 3.14 })
                    })
                    .collect();
                ways.send(&who, v2(chance.range(-10.0, 10.0), -side * 42.0));
            }
            let mut run = Run::new("a bridge nearly wide enough", ways);
            run.go(240.0);
            let report = run.done();
            println!("{wide} m wide, {seed}: {} of {}, {:.0} s, still {:.0}", report.arrived, report.sent, report.last, report.still);
            if report.arrived < report.sent || report.last > 90.0 {
                bad.push(format!("{wide} m wide, {seed}: {} of {}, {:.0} s", report.arrived, report.sent, report.last));
            }
        }
    }
    assert!(bad.is_empty(), "{}", bad.join("\n"));
}

/// The edge of the map holds vehicles too.
#[test]
fn nobody_leaves_the_map() {
    let mut worst = (0.0f32, String::new());
    for seed in 1..=40u64 {
        for kind in [Kind::tank(3.5, 7.0), Kind::car(1.9, 4.5), Kind::car(2.5, 8.0)] {
            let mut chance = Chance::new(seed);
            let mut ways = Ways::square(80.0);
            let at = v2(-40.0 + chance.range(4.5, 7.0), chance.range(-30.0, 30.0));
            let who = ways.join(kind.clone(), 1, at, chance.range(-3.1, 3.1));
            ways.send(&[who], v2(-40.0 + chance.range(4.0, 20.0), chance.range(-34.0, 34.0)));
            for _ in 0..1200 {
                ways.step(FRAME);
                let at = ways.at(who).unwrap();
                let out = at.x.abs().max(at.z.abs()) - 40.0;
                if out > worst.0 {
                    worst = (out, format!("{}x{} seed {seed}", kind.width, kind.length));
                }
            }
        }
    }
    assert!(worst.0 <= 0.0, "{:.1} m over the edge: {}", worst.0, worst.1);
}

/// Nobody is told to be stuck in a crowd because he is slow; who got no place hears about it.
#[test]
fn slow_ones_and_those_without_a_place() {
    for kind in [Kind::person(), Kind::tank(3.5, 7.0), Kind::car(1.9, 4.5)] {
        for speed in [0.1f32, 0.2, 0.3, 0.5] {
            let mut ways = Ways::square(80.0);
            let who = ways.join(kind.clone().speed(speed), 1, v2(-6.0, 0.0), 1.57);
            ways.send(&[who], V2::ZERO);
            pass(&mut ways, 90.0);
            let (arrived, stuck) = news(&mut ways);
            assert_eq!((arrived, stuck), (1, 0), "{speed} m/s, {}", ways.explain(who));
        }
    }
    // The bridge goes while they are on it: whoever stands in deep water gets out of it, or the game hears of it at
    // every order.
    let mut ways = Ways::square(100.0);
    ways.ground.lay(WATER, Shape::Box { half: v2(60.0, 7.0) }, V2::ZERO, 0.0);
    let bridge = ways.ground.lay(BRIDGE, Shape::Box { half: v2(3.0, 10.0) }, V2::ZERO, 0.0);
    let who: Vec<Id> = (0..5).map(|n| ways.join(Kind::person(), 1, v2(0.0, n as f32 - 2.0), 0.0)).collect();
    ways.send(&who, v2(0.0, 30.0));
    pass(&mut ways, 0.2);
    ways.ground.lift(bridge);
    pass(&mut ways, 20.0);
    ways.take_news();
    let answer = ways.send(&who, v2(0.0, 30.0));
    pass(&mut ways, 25.0);
    let (arrived, stuck) = news(&mut ways);
    assert_eq!(arrived + stuck, 5, "sent {}, {}", answer.sent, ways.explain(who[0]));
}

/// A number that is nonsense does no harm.
#[test]
fn nonsense_does_no_harm() {
    let mut ways = Ways::square(100.0);
    let far = ways.join(Kind::person(), 1, v2(1e20, -1e20), 0.0);
    let car = ways.join(Kind::car(1.9, 4.5), 1, v2(-1e9, 3.0), 0.0);
    let other = ways.join(Kind::person(), 1, v2(0.0, 0.0), 0.0);
    ways.send(&[far, car, other], v2(10.0, 0.0));
    ways.put(other, v2(4e30, 0.0), 0.0);
    pass(&mut ways, 60.0);
    for id in [far, car, other] {
        let at = ways.at(id).unwrap();
        assert!(ways.ground.inside(at) && !ways.under_way(id), "{at:?} {}", ways.explain(id));
    }
}

/// Ten men behind a tank that has stopped: each finds a place and stands there. The game is not told each time.
#[test]
fn who_follows_stands_when_the_leader_stands() {
    for (leader, metres, men) in [
        (Kind::tank(3.67, 9.81), 2.5, 1),
        (Kind::tank(3.67, 9.81), 2.5, 10),
        (Kind::tank(3.67, 9.81), 5.0, 10),
        (Kind::car(2.4, 6.5), 2.5, 4),
        (Kind::person(), 2.5, 10),
    ] {
        let mut ways = Ways::square(200.0);
        let first = ways.join(leader.clone(), 1, v2(-20.0, 60.0), 0.0);
        let who: Vec<Id> = (0..men).map(|n| ways.join(Kind::person(), 1, v2(-30.0 + n as f32 * 1.6, 72.0), 0.0)).collect();
        ways.send(&[first], v2(-20.0, 20.0));
        who.iter().for_each(|id| ways.follow(*id, first, metres));
        pass(&mut ways, 25.0);
        ways.take_news();
        let from: Vec<V2> = who.iter().map(|id| ways.at(*id).unwrap()).collect();
        let mut turned = 0.0;
        let mut heads: Vec<f32> = who.iter().map(|id| ways.head(*id).unwrap()).collect();
        for _ in 0..1200 {
            ways.step(FRAME);
            for (id, head) in who.iter().zip(&mut heads) {
                let now = ways.head(*id).unwrap();
                turned += wrap(now - *head).abs();
                *head = now;
            }
        }
        let walked = who.iter().zip(&from).map(|(id, from)| ways.at(*id).unwrap().dist(*from)).fold(0.0, f32::max);
        let (arrived, _) = news(&mut ways);
        assert!(turned < 0.2 && walked < 0.2 && arrived == 0, "{men} behind {leader:?}: turned {turned:.1}, moved {walked:.1} m, {arrived} times arrived");
        // Near him, not in him, and each at a place of his own.
        let (at, head) = (ways.at(first).unwrap(), V2::from_angle(ways.head(first).unwrap()));
        for id in &who {
            let to = ways.at(*id).unwrap() - at;
            let (x, z) = (to.dot(head.right()).abs() - leader.width * 0.5, to.dot(head).abs() - leader.length * 0.5);
            let gap = v2(x.max(0.0), z.max(0.0)).len() + x.max(z).min(0.0);
            assert!(gap > 0.2 && gap < metres + 5.0, "{gap:.1} m from {leader:?}");
        }
    }
}
/// Who strolls or patrols arrives again and again: the game hears only of those it has sent.
#[test]
fn strollers_do_not_tell_that_they_arrive() {
    let mut ways = Ways::square(100.0);
    let who = ways.join(Kind::person(), 1, V2::ZERO, 0.0);
    let guard = ways.join(Kind::person(), 1, v2(10.0, 0.0), 0.0);
    ways.wander(who, V2::ZERO, 10.0);
    ways.patrol(guard, &[v2(10.0, 10.0), v2(10.0, -10.0)]);
    pass(&mut ways, 60.0);
    assert_eq!(news(&mut ways).0, 0);
}

/// A convoy that is called back while it is on the bridge, and others who come the other way: whenever that happens, they
/// sort it out, and whoever stands says why.
#[test]
fn a_convoy_is_called_back_on_the_bridge() {
    let mut bad = Vec::new();
    for n in 0..16 {
        let again = 56.0 + n as f32 * 0.5;
        let called = common::village::called_back(again);
        let text = format!(
            "called back at {again:.1} s: all there after {:.0} s, one stood {:.1} s ({:.1} s silent), queue {:.1} s, {}",
            called.all, called.still, called.silent, called.queue, called.who
        );
        println!("{text}");
        if called.all > 90.0 || called.still > 8.0 || called.silent > 6.0 || called.queue > 20.0 {
            bad.push(text);
        }
    }
    assert!(bad.is_empty(), "{}", bad.join("\n"));
}

/// Somebody on foot who is caught between two tanks that have parked round him, or between one and a house,
/// gets out and goes on.
#[test]
fn caught_between_two_parked_tanks() {
    let mut bad = Vec::new();
    for n in 0..24 {
        // One stands in front of him, one behind him, closer than he is thick; the house closes one side.
        let (turn, less) = (n as f32 * 0.26, 0.1 + (n % 4) as f32 * 0.05);
        let mut ways = Ways::square(80.0);
        let out = |x: f32, z: f32| v2(x, z).turned(turn);
        let tank = Kind::tank(3.6, 7.0);
        let gap = 0.6 - less;
        ways.ground.add(Shape::Box { half: v2(4.0, 1.0) }, out(0.0, -1.35), turn);
        let who = ways.join(Kind::person(), 1, V2::ZERO, turn);
        ways.send(&[who], out(3.0, 25.0));
        pass(&mut ways, 0.2);
        for side in [-1.0f32, 1.0] {
            ways.join(tank.clone(), 1, out(side * (1.8 + gap * 0.5), 3.3), out(0.0, 1.0).angle());
        }
        // A third one shuts the lane between the two.
        ways.join(Kind::car(2.0, 4.0), 1, out(0.0, 9.0), out(1.0, 0.0).angle());
        pass(&mut ways, 40.0);
        let at = ways.at(who).unwrap();
        if at.dist(out(3.0, 25.0)) > 1.5 {
            bad.push(format!("{n}: {}", ways.explain(who)));
        }
    }
    assert!(bad.is_empty(), "{} never got out:\n{}", bad.len(), bad.join("\n"));
}

/// A gate opens and in the same moment they are sent through it: they go through, and not to the nearest place on this side.
#[test]
fn sent_through_a_gate_that_opens_just_now() {
    let mut bad = Vec::new();
    for (name, kind) in [("person", Kind::person()), ("tank", Kind::tank(3.4, 6.5)), ("car", Kind::car(2.0, 4.5))] {
        for late in 0..3 {
            let mut ways = Ways::square(60.0);
            ways.ground.add(Shape::Box { half: v2(0.5, 13.5) }, v2(0.0, -16.5), 0.0);
            ways.ground.add(Shape::Box { half: v2(0.5, 13.5) }, v2(0.0, 16.5), 0.0);
            let gate = ways.ground.add(Shape::Box { half: v2(0.5, 3.0) }, V2::ZERO, 0.0);
            // One of them stands right before the gate, where the order would leave him.
            let who = ways.join(kind.clone(), 1, v2([-15.0, -5.0, -2.5][late], 0.0), 0.0);
            pass(&mut ways, 1.0);
            // The order comes some steps before the gate opens, or with it.
            for _ in 0..late % 2 {
                ways.send(&[who], v2(15.0, 0.0));
                ways.step(FRAME);
            }
            ways.ground.remove(gate);
            if late != 1 {
                ways.send(&[who], v2(15.0, 0.0));
            }
            pass(&mut ways, 14.0);
            if ways.at(who).unwrap().dist(v2(15.0, 0.0)) > 1.0 {
                bad.push(format!("{name}, {late}: {}", ways.explain(who)));
            }
        }
    }
    assert!(bad.is_empty(), "{}", bad.join("\n"));
}

/// A game that sends its units anew all the time does not hide that they do not get on: they still say so, and not all the time;
/// and when the way is free the game hears of that too.
#[test]
fn orders_all_the_time_do_not_hide_who_is_stuck() {
    for (name, kind, wide) in [("car", Kind::car(1.9, 4.5), 2.8), ("tank", Kind::tank(3.6, 7.0), 4.6)] {
        for every in [1usize, 6, 30] {
            let mut ways = Ways::square(80.0);
            let half = 40.0 - wide * 0.5;
            for side in [-1.0, 1.0] {
                ways.ground.add(Shape::Box { half: v2(half * 0.5, 0.5) }, v2(side * (half * 0.5 + wide * 0.5), 0.0), 0.0);
            }
            // An enemy stands in the only gap.
            let plug = ways.join(kind.clone(), 2, V2::ZERO, 0.0);
            let who = ways.join(kind.clone(), 1, v2(0.0, -20.0), 0.0);
            let (mut told, mut said, mut freed) = (0, f32::MAX, 0);
            for frame in 0..(60.0 / FRAME) as usize {
                if frame % every == 0 {
                    ways.send(&[who], v2((frame / every % 5) as f32 * 0.3, 20.0));
                }
                if frame == (40.0 / FRAME) as usize {
                    ways.leave(plug);
                }
                ways.step(FRAME);
                for one in ways.take_news() {
                    match one {
                        News::Stuck(id, _) if id == who => {
                            told += 1;
                            said = said.min(frame as f32 * FRAME);
                        }
                        News::Free(id) if id == who => freed += 1,
                        _ => {}
                    }
                }
            }
            println!("{name}, sent every {every} steps: told {told} times, first after {said:.1} s, free {freed}");
            assert!(said < 35.0 && told <= 2 && freed == told, "{name} {every}: {said} s, {told}, {freed}, {}", ways.explain(who));
            assert!(ways.at(who).unwrap().z > 15.0, "{name} {every}: {}", ways.explain(who));
        }
    }
}

/// Twelve people before a gap between the end of one wall and another wall: whether they fit through it or not, all of them get
/// there, through it or round it. Where it is narrower than their shoulders they go through sideways.
#[test]
fn people_before_a_gap_as_wide_as_themselves() {
    let mut bad = Vec::new();
    for wide in [0.6f32, 0.9] {
        for part in [0.7f32, 0.75, 0.8, 0.85, 0.9, 1.0, 1.2] {
            for n in 0..6 {
                let (gap, turn, off) = (wide * part, n as f32 * 0.52, n as f32 * 0.166);
                let mut ways = Ways::square(80.0);
                let out = |x: f32, z: f32| v2(x, z).turned(turn) + v2(off, off * 0.7);
                ways.ground.add(Shape::Box { half: v2(8.0, 0.6) }, out(6.0, 0.0), turn);
                let lean = turn + 0.8;
                ways.ground.add(Shape::Box { half: v2(10.0, 0.6) }, out(-2.0 - gap, 0.0) + v2(-10.6, 0.0).turned(lean), lean);
                let who: Vec<Id> = (0..12)
                    .map(|i| {
                        let mut kind = Kind::person();
                        (kind.width, kind.length) = (wide, wide);
                        ways.join(kind, 1, out(-2.0 + (i % 4) as f32, -7.0 - (i / 4) as f32 * 1.5), turn)
                    })
                    .collect();
                ways.send(&who, out(-3.0, 9.0));
                pass(&mut ways, 45.0);
                let there = who.iter().filter(|id| ways.state(**id) == Some(State::Arrived)).count();
                if there < 12 {
                    bad.push(format!("{wide} m wide, gap {gap:.2} m, wall {n}: {there} of 12"));
                }
            }
        }
    }
    assert!(bad.is_empty(), "{} jams:\n{}", bad.len(), bad.join("\n"));
}

/// Houses are built on parked and driving vehicles, close beside others: whoever comes out of a house may come out in
/// another one. They do not stay in each other.
#[test]
fn nobody_stays_in_another_one() {
    let (mut whole, mut worst) = (0.0f32, (0.0f32, 0));
    for world in 0..80 {
        let mut luck = Chance::new(world * 7 + 3);
        let mut chance = |low: f32, high: f32| luck.range(low, high);
        let mut ways = Ways::square(56.0);
        for _ in 0..5 {
            let size = v2(chance(2.0, 5.0), chance(2.0, 5.0));
            ways.ground.add(Shape::Box { half: size }, v2(chance(-24.0, 24.0), chance(-24.0, 24.0)), chance(0.0, 3.0));
        }
        let all: Vec<Id> = (0..14)
            .map(|n| {
                let kind = if n % 2 == 0 { Kind::tank(4.0, 10.0) } else { Kind::car(2.2, 5.0) };
                ways.join(kind, 1, v2(chance(-25.0, 25.0), chance(-25.0, 25.0)), chance(-3.0, 3.0))
            })
            .collect();
        ways.send(&all[..5], v2(chance(-20.0, 20.0), chance(-20.0, 20.0)));
        pass(&mut ways, 5.0);
        for n in [0, 2, 5, 8, 11] {
            let at = ways.at(all[n]).unwrap() + v2(chance(-1.5, 1.5), chance(-1.5, 1.5));
            ways.ground.add(Shape::Box { half: v2(chance(2.0, 4.0), chance(2.0, 4.0)) }, at, chance(0.0, 3.0));
        }
        pass(&mut ways, 12.0);
        // So long it may take to drive out. Then nobody is in anybody.
        let mut seconds = 0.0;
        for _ in 0..200 {
            pass(&mut ways, 0.1);
            let hulls: Vec<[V2; 4]> = all.iter().map(|id| corners(&ways, *id)).collect();
            let deep = (0..hulls.len()).any(|a| (0..a).any(|b| overlap(&hulls[a], &hulls[b]) > 0.25));
            seconds += if deep { 0.1 } else { 0.0 };
        }
        whole += seconds;
        if seconds > worst.0 {
            worst = (seconds, world);
        }
    }
    println!("in each other for {whole:.1} s in 1600 s, worst {:.1} s in world {}", worst.0, worst.1);
    assert!(whole < 25.0 && worst.0 < 10.0, "vehicles stay in each other: {whole:.1} s, {:.1} s of it in world {}", worst.0, worst.1);
}

/// Whose turn it is at a door gets to it, also along the wall and past those who wait on its other side: else everybody
/// waits for him for ever. How much is searched in a step changes only who comes first.
#[test]
fn whose_turn_it_is_gets_to_the_door() {
    let mut bad = Vec::new();
    for world in 0..48u64 {
        let mut chance = Chance::new(world * 11 + 5);
        let half = [0.5, 0.6, 0.8][world as usize % 3];
        let mut ways = Ways::square(60.0);
        ways.work = [900, 1_300, 1_600, 2_000][world as usize / 3 % 4];
        for side in [-1.0, 1.0] {
            ways.ground.add(Shape::Box { half: v2(15.0 - half * 0.5, 0.2) }, v2(side * (15.0 + half * 0.5), 0.0), 0.0);
        }
        let mut all = Vec::new();
        for side in [-1.0, 1.0] {
            let who = block(&mut ways, &Kind::person(), 1, 25, v2(chance.range(-6.0, 6.0), side * 12.0), 0.0, 1.2);
            ways.send(&who, v2(chance.range(-6.0, 6.0), side * -14.0));
            all.extend(who);
        }
        pass(&mut ways, 150.0);
        let there = all.iter().filter(|id| ways.state(**id) == Some(State::Arrived)).count();
        if there < all.len() {
            let one = all.iter().find(|id| ways.state(**id) != Some(State::Arrived)).unwrap();
            bad.push(format!("door {:.1} m, {world}: {there} of {}, {}", half * 2.0, all.len(), ways.explain(*one)));
        }
    }
    assert!(bad.is_empty(), "{} doors are blocked:\n{}", bad.len(), bad.join("\n"));
}

/// Two metres further, but on the other side of a wall: that is another way from the start, not a point that moves a little.
#[test]
fn a_goal_behind_the_wall_is_another_way() {
    for (kind, beside) in [(Kind::person(), 1.0), (Kind::car(1.9, 4.5), 1.4)] {
        let mut ways = Ways::square(120.0);
        // The only way round it is far on the left.
        ways.ground.add(Shape::Box { half: v2(45.0, 0.1) }, v2(15.0, 0.0), 0.0);
        let who = ways.join(kind, 1, v2(-20.0, 8.0), std::f32::consts::FRAC_PI_2);
        ways.send(&[who], v2(20.0, beside));
        pass(&mut ways, 2.5);
        let (from, mut most) = (ways.at(who).unwrap().x, f32::MIN);
        assert!(from > -19.0, "it goes to the right first: {from}");
        ways.send(&[who], v2(20.0, -beside));
        for _ in 0..3600 {
            ways.step(FRAME);
            most = most.max(ways.at(who).unwrap().x);
            if ways.at(who).unwrap().z < -0.5 {
                break;
            }
        }
        let on = most - from;
        println!("behind the wall: it goes on for {on:.1} m on the wrong side, then {}", ways.explain(who));
        assert!(ways.at(who).unwrap().z < -0.5 && on < 13.0, "{on:.1} m in vain, {}", ways.explain(who));
    }
}

/// A game that runs at four frames a second: each frame is cut into five parts, and each part searches as much as a whole
/// step (at sixty frames these are fifteen steps). Before, all five together searched as much as one.
#[test]
fn slow_frames_do_not_stop_the_search() {
    let seconds = |frame: f32| {
        let mut chance = Chance::new(77);
        let mut ways = Ways::square(200.0);
        for _ in 0..70 {
            let half = v2(chance.range(2.0, 6.0), chance.range(2.0, 6.0));
            ways.ground.add(Shape::Box { half }, v2(chance.range(-90.0, 90.0), chance.range(-70.0, 70.0)), chance.range(0.0, 3.0));
        }
        let who: Vec<Id> = (0..30).map(|n| ways.join(Kind::car(1.9, 4.5), 1, v2(n as f32 * 6.0 - 87.0, -92.0), 0.0)).collect();
        ways.step(frame);
        for id in &who {
            ways.send(&[*id], v2(chance.range(-90.0, 90.0), 90.0));
        }
        let mut time = 0.0;
        while time < 30.0 && who.iter().any(|id| ways.way(*id).is_empty()) {
            ways.step(frame);
            time += frame;
        }
        time
    };
    let (fast, slow) = (seconds(FRAME), seconds(0.25));
    println!("30 ways are there after {fast:.2} s at 60 frames a second, after {slow:.2} s at 4");
    assert!(slow < fast * 3.5, "{slow:.2} s instead of {fast:.2} s");
}

/// A house is built on vehicles that stand side by side, and there are more houses round it. They do not come out at the
/// same place: whoever is led somewhere counts where he will stand.
#[test]
fn two_out_of_one_house_get_two_places() {
    let mut bad = Vec::new();
    for world in 0..150u64 {
        let mut chance = Chance::new(world * 5 + 1);
        let mut ways = Ways::square(60.0);
        let who: Vec<Id> = (0..3).map(|n| ways.join(Kind::car(1.9, 4.5), 1, v2(n as f32 * 2.3 - 2.3, chance.range(-0.5, 0.5)), 0.0)).collect();
        pass(&mut ways, 1.0);
        ways.ground.add(Shape::Box { half: v2(4.5, 4.0) }, v2(0.0, 0.0), 0.0);
        for n in 0..7 {
            let at = V2::from_angle(n as f32 * 0.9 + chance.range(-0.2, 0.2)) * chance.range(10.0, 12.0);
            ways.ground.add(Shape::Box { half: v2(chance.range(2.0, 4.5), chance.range(2.0, 4.5)) }, at, chance.range(0.0, 3.0));
        }
        pass(&mut ways, 11.0);
        let hulls: Vec<[V2; 4]> = who.iter().map(|id| corners(&ways, *id)).collect();
        let deep = [(0, 1), (0, 2), (1, 2)].iter().map(|(a, b)| overlap(&hulls[*a], &hulls[*b])).fold(0.0, f32::max);
        if deep > 0.25 {
            bad.push(format!("{world}: {deep:.2} m in each other"));
        }
    }
    println!("{} of 150 houses: still in each other", bad.len());
    assert!(bad.is_empty(), "{} of 150:\n{}", bad.len(), bad.join("\n"));
}

/// Things are put on both sides of somebody and leave him less room than he needs: he is not pushed to and fro between
/// them for ever, he comes out.
#[test]
fn nobody_is_pushed_to_and_fro_in_a_gap() {
    for (gap, sent) in [(0.2, false), (0.3, false), (0.4, false), (0.2, true), (0.35, true)] {
        let mut ways = Ways::square(60.0);
        let who = ways.join(Kind::person(), 1, v2(0.0, 0.0), 0.0);
        if sent {
            ways.send(&[who], v2(0.05, 0.1));
        }
        pass(&mut ways, 1.0);
        for side in [-1.0, 1.0] {
            ways.ground.add(Shape::Box { half: v2(2.0, 3.0) }, v2(side * (2.0 + gap * 0.5), 0.0), 0.0);
        }
        pass(&mut ways, 8.0);
        let mut path = 0.0;
        for _ in 0..300 {
            let before = ways.at(who).unwrap();
            ways.step(FRAME);
            path += ways.at(who).unwrap().dist(before);
        }
        let room = ways.ground.gap(ways.at(who).unwrap()).0;
        println!("a gap of {gap} m: {path:.1} m in five seconds, {room:.2} m from the next wall");
        assert!(path < 1.0 && room > 0.25, "a gap of {gap} m: {path:.1} m in five seconds, {room:.2} m from the next wall");
    }
}

/// Houses are built on parked vehicles again and again. Whoever only has to turn where he has come out before comes out
/// this time as well: nobody stays in a house while there is room beside it, and nobody stays in one in silence.
#[test]
fn out_of_the_second_house_too() {
    let mut bad = Vec::new();
    for world in 0..24u64 {
        let mut chance = Chance::new(world * 13 + 2);
        let mut ways = Ways::square(70.0);
        let who: Vec<Id> = (0..8)
            .map(|n| {
                let kind = if n % 2 == 0 { Kind::car(2.5, 8.0) } else { Kind::tank(3.5, 7.0) };
                ways.join(kind, 1, v2((n % 4) as f32 * 14.0 - 21.0, (n / 4) as f32 * 20.0 - 10.0), chance.range(-3.0, 3.0))
            })
            .collect();
        pass(&mut ways, 1.0);
        let mut last: Vec<Option<(SolidId, [V2; 4])>> = vec![None; who.len()];
        for _ in 0..5 {
            for (n, id) in who.iter().enumerate() {
                if let Some((old, _)) = last[n].take() {
                    ways.ground.remove(old);
                }
                let at = ways.at(*id).unwrap() + v2(chance.range(-3.5, 3.5), chance.range(-3.5, 3.5));
                let (half, turn) = (v2(chance.range(1.0, 3.0), chance.range(1.0, 3.0)), chance.range(0.0, 3.0));
                let (ahead, right) = (V2::from_angle(turn) * half.z, V2::from_angle(turn).right() * half.x);
                let sides = [at - right - ahead, at + right - ahead, at + right + ahead, at - right + ahead];
                last[n] = Some((ways.ground.add(Shape::Box { half }, at, turn), sides));
            }
            pass(&mut ways, 9.0);
        }
        pass(&mut ways, 6.0);
        for id in &who {
            let deep = last.iter().flatten().map(|house| overlap(&house.1, &corners(&ways, *id))).fold(0.0, f32::max);
            if deep > 0.3 {
                bad.push(format!("{world}: {deep:.2} m in a house, {}", ways.explain(*id)));
            }
        }
    }
    println!("{} of 192 stay in a house", bad.len());
    assert!(bad.is_empty(), "{} stay in a house:\n{}", bad.len(), bad.join("\n"));
}

/// A wreck closes the bridge before two groups under way, and another bridge is far away: one search does for all of a
/// group, nobody stands there until all the others have got their new way one after the other.
#[test]
fn a_closed_bridge_does_not_make_all_wait() {
    let mut ways = Ways::square(300.0);
    ways.ground.lay(WATER, Shape::Line { points: vec![v2(-170.0, 0.0), v2(170.0, 0.0)], half: 7.0 }, V2::ZERO, 0.0);
    for x in [0.0, 120.0] {
        ways.ground.lay(BRIDGE, Shape::Box { half: v2(4.5, 10.0) }, v2(x, 0.0), 0.0);
    }
    let mut all = Vec::new();
    for side in [-1.0, 1.0] {
        let tanks: Vec<Id> = (0..10)
            .map(|n| ways.join(Kind::tank(3.6, 8.0), 1, v2((n % 5) as f32 * 7.0 - 14.0, side * (62.0 + (n / 5) as f32 * 12.0)), if side < 0.0 { 0.0 } else { 3.14 }))
            .collect();
        ways.send(&tanks, v2(0.0, side * -70.0));
        all.extend(tanks);
    }
    pass(&mut ways, 4.0);
    ways.ground.add(Shape::Box { half: v2(6.0, 1.5) }, v2(0.0, 0.0), 0.1);
    let (mut longest, mut sum, mut since) = (0.0f32, 0.0, vec![0.0f32; all.len()]);
    for _ in 0..1200 {
        ways.step(FRAME);
        for (id, since) in all.iter().zip(&mut since) {
            *since = if ways.explain(*id).contains("waits for a way") { *since + FRAME } else { 0.0 };
            longest = longest.max(*since);
            sum += if *since > 0.0 { FRAME } else { 0.0 };
        }
    }
    println!("longest wait for a new way {longest:.1} s, {sum:.0} s all together");
    assert!(longest < 3.0, "{longest:.1} s");
}

/// A street of 120 m, too narrow for two. Two tanks drive through all of it; a third one comes out of a side street near
/// its beginning and wants to go the same way. It waits until they are past, not until they are out at the far end.
#[test]
fn a_long_street_is_free_behind_who_drives_through() {
    let mut ways = Ways::square(200.0);
    let house = |ways: &mut Ways, x: (f32, f32), z: (f32, f32)| {
        let (low, high) = (v2(x.0, z.0), v2(x.1, z.1));
        ways.ground.add(Shape::Box { half: (high - low) * 0.5 }, (low + high) * 0.5, 0.0);
    };
    // West side without a gap, east side with a side street 14 m wide from z = -48 to -34.
    house(&mut ways, (-12.0, -3.5), (-60.0, 60.0));
    house(&mut ways, (3.5, 30.0), (-60.0, -48.0));
    house(&mut ways, (3.5, 30.0), (-34.0, 60.0));
    house(&mut ways, (30.0, 34.0), (-60.0, 60.0));
    let kind = Kind::tank(3.6, 8.0);
    let first: Vec<Id> = (0..2).map(|n| ways.join(kind.clone(), 1, v2(0.0, -72.0 - n as f32 * 11.0), 0.0)).collect();
    let third = ways.join(kind, 1, v2(22.0, -40.5), -1.57);
    ways.send(&first, v2(0.0, 82.0));
    // They are in the street and have not come to the corner yet.
    let mut steps = 0;
    while ways.at(first[0]).unwrap().z < -56.0 {
        ways.step(FRAME);
        steps += 1;
        assert!(steps < 1800, "the first one does not get in");
    }
    ways.send(&[third], v2(20.0, 82.0));
    let (mut past, mut turned, mut out) = (None, None, None);
    for step in 0..60 * 90 {
        ways.step(FRAME);
        let now = step as f32 * FRAME;
        let last = ways.at(first[1]).unwrap();
        if past.is_none() && last.z > -30.0 {
            past = Some(now);
        }
        if out.is_none() && last.z > 64.0 {
            out = Some(now);
        }
        if turned.is_none() && ways.at(third).unwrap().x < 2.5 {
            turned = Some(now);
        }
    }
    println!("{}", ways.explain(third));
    println!("both past the corner after {past:?} s, out after {out:?} s, the third one in the street after {turned:?} s");
    let (past, turned) = (past.expect("past the corner"), turned.expect("in the street"));
    assert!(turned < past + 6.0, "waited {:.1} s behind them", turned - past);
    assert!(ways.at(third).unwrap().dist(v2(20.0, 82.0)) < 6.0, "arrives");
}

/// Two tanks of 4 x 10 m are called back in a street hardly wider than they are long, with barriers in it, and people walk
/// past. One that hangs on a corner while it turns is helped at once: those who walk past before it are no queue.
#[test]
fn who_hangs_on_a_corner_is_helped_while_people_walk_past() {
    let mut bad = Vec::new();
    for seed in [8u64, 44, 63, 315] {
        let mut chance = Chance::new(seed * 131 + 7);
        let mut ways = Ways::square(160.0);
        let wide = chance.range(5.6, 7.0);
        for n in 0..12 {
            let z = -66.0 + n as f32 * 12.0;
            for side in [-1.0f32, 1.0] {
                let x = side * (wide + 4.0 + chance.range(0.0, 1.0));
                ways.ground.add(Shape::Box { half: v2(4.0, 5.0) }, v2(x, z), chance.range(-0.1, 0.1));
            }
            if n % 2 == 0 {
                let x = chance.range(wide - 2.2, wide - 1.0) * if chance.range(0.0, 1.0) < 0.5 { -1.0 } else { 1.0 };
                ways.ground.add(Shape::Box { half: v2(0.5, 1.6) }, v2(x, z + chance.range(-3.0, 3.0)), chance.range(-0.4, 0.4));
            }
        }
        let tanks: Vec<Id> = (0..2).map(|n| ways.join(Kind::tank(4.04, 9.98), 1, v2(0.0, -66.0 + n as f32 * 14.0), 0.0)).collect();
        let people: Vec<Id> = (0..14).map(|n| ways.join(Kind::person(), 1, v2(chance.range(-3.0, 3.0), -40.0 + n as f32 * 3.0), 0.0)).collect();
        pass(&mut ways, 0.5);
        ways.send(&tanks, v2(0.0, 60.0));
        ways.send(&people, v2(0.0, 40.0));
        pass(&mut ways, chance.range(5.0, 9.0));
        ways.send(&tanks, v2(0.0, -70.0));
        ways.send(&people, v2(0.0, -50.0));
        for id in &tanks {
            assert!(ways.at(*id).is_some());
        }
        let mut still = [0.0f32; 2];
        let mut worst = (0.0f32, String::new());
        for _ in 0..(90.0 / FRAME) as usize {
            let before = [0, 1].map(|n| (ways.at(tanks[n]).unwrap(), ways.head(tanks[n]).unwrap()));
            ways.step(FRAME);
            for n in 0..2 {
                let (at, head) = (ways.at(tanks[n]).unwrap(), ways.head(tanks[n]).unwrap());
                let moves = at.dist(before[n].0) > 0.1 * FRAME || (head - before[n].1).abs() > 0.05 * FRAME;
                // "wants 3.02 m/s": nobody is in its way, and it is its turn.
                let words = ways.explain(tanks[n]);
                let wants: f32 = words.split("wants ").nth(1).and_then(|rest| rest.split(' ').next()).and_then(|one| one.parse().ok()).unwrap_or(0.0);
                still[n] = if moves || wants < 0.3 { 0.0 } else { still[n] + FRAME };
                if still[n] > worst.0 {
                    worst = (still[n], words);
                }
            }
        }
        println!("{seed}: hung for {:.1} s: {}", worst.0, worst.1);
        if worst.0 > 3.0 {
            bad.push(format!("{seed}: {:.1} s", worst.0));
        }
    }
    assert!(bad.is_empty(), "{}", bad.join(", "));
}
