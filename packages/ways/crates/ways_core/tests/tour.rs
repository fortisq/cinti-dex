//! A whole army on tour as a strategy game sends it: all to one place, then all to the next, the others coming towards them,
//! everybody sent for himself, stopped to shoot and sent on. Counts how long vehicles stand on the way.
mod common;
use common::orders::*;
use common::overhead::*;
use common::*;
use ways_core::*;

struct One {
    id: Id,
    foe: bool,
    tank: bool,
    goal: V2,
    there: bool,
    next: f32,
    pause: f32,
    best: f32,
    vain: f32,
    still: f32,
}

#[derive(Default, Clone, Copy, Debug)]
struct Sum {
    legs: usize,
    sent: usize,
    there: usize,
    /// Seconds in which vehicles stood on the way, how often one stood longer than six, the longest, and seconds on the way.
    stood: f32,
    long: usize,
    worst: f32,
    took: f32,
}

fn tour(map: &Map, sum: &mut Sum) {
    let mut ways = overhead(map);
    let mut chance = Chance::new(5 + LUCK.get() as u64);
    let mut all: Vec<One> = Vec::new();
    for (who, (x, z)) in armies(map) {
        let foe = matches!(who, Who::FoeTank(_) | Who::FoeSquad(_));
        let (kind, count) = match who {
            Who::Tank(_) | Who::FoeTank(_) => (battle_tank(), 1),
            Who::Carrier(_) => (carrier(), 1),
            _ => (soldier(), SQUAD),
        };
        for id in block(&mut ways, &kind, if foe { 2 } else { 1 }, count, v2(x, z), 0.0, 1.4) {
            all.push(One { id, foe, tank: !kind.walks, goal: V2::ZERO, there: true, next: 3.0, pause: 0.0, best: f32::MAX, vain: 0.0, still: 0.0 });
        }
    }
    (0..60).for_each(|_| ways.step(FRAME));
    for leg in 0..6 {
        for one in &mut all {
            let goal = map.goals[if one.foe { (leg + 1) % 3 } else { leg % 3 }];
            (one.goal, one.there, one.best, one.vain, one.pause, one.still) = (v2(goal.0, goal.1), false, f32::MAX, 0.0, 0.0, 0.0);
            one.next = chance.range(3.0, 20.0);
            ways.send(&[one.id], one.goal);
        }
        sum.legs += 1;
        sum.sent += all.iter().filter(|one| one.tank).count();
        for _ in 0..(75.0 / FRAME) as usize {
            for one in all.iter_mut().filter(|one| !one.there) {
                if one.pause > 0.0 {
                    one.pause -= FRAME;
                    if one.pause <= 0.0 {
                        ways.send(&[one.id], one.goal);
                        (one.best, one.vain) = (f32::MAX, 0.0);
                    }
                    continue;
                }
                one.next -= FRAME;
                if one.next < 0.0 {
                    (one.next, one.pause) = (chance.range(8.0, 25.0), chance.range(1.5, 3.6));
                    ways.stop(&[one.id]);
                    one.still = 0.0;
                    continue;
                }
                let rest = ways.rest(one.id);
                if rest > 0.0 && (rest < one.best - 1.0 || rest > one.best + 4.0) {
                    (one.best, one.vain) = (rest, 0.0);
                    continue;
                }
                one.vain += FRAME;
                if one.vain >= 3.0 {
                    one.vain = 0.0;
                    if ways.at(one.id).unwrap().dist(one.goal) < if one.tank { 14.0 } else { 6.0 } {
                        one.there = true;
                        ways.stop(&[one.id]);
                    } else {
                        ways.send(&[one.id], one.goal);
                    }
                }
            }
            ways.step(FRAME);
            for news in ways.take_news() {
                if let News::Arrived(id) = news {
                    all.iter_mut().filter(|one| one.id == id).for_each(|one| one.there = true);
                }
            }
            for one in all.iter_mut().filter(|one| one.tank && !one.there && one.pause <= 0.0) {
                sum.took += FRAME;
                if ways.velocity(one.id).len() < 0.2 {
                    sum.long += usize::from(one.still < 6.0 && one.still + FRAME >= 6.0);
                    (one.still, sum.stood) = (one.still + FRAME, sum.stood + FRAME);
                    sum.worst = sum.worst.max(one.still);
                    if (one.still % 0.5) < FRAME && std::env::var("WAYS_SAY").is_ok() {
                        println!("      leg {leg} still {:.1} {:?} {}", one.still, one.id, ways.explain(one.id));
                    }
                } else {
                    one.still = 0.0;
                }
            }
        }
        sum.there += all.iter().filter(|one| one.tank && ways.at(one.id).unwrap().dist(one.goal) < 32.0).count();
    }
}

/// Nobody drives into anybody here, so somebody has to wait at times. But a vehicle that only just has room beside another one must
/// not wait for the whole length of a street: before that was so it was 9.2 s for each, and 11 of 100 stood longer than six.
/// Since 0.3.0 they stand side by side at the point and not eleven metres apart. So they are nearer to it and closer together, and it
/// takes them longer to get in and to leave again: from six starts 8.8 s for each and 6 of 100 longer than six, before that 7.1 and 2.
#[test]
fn vehicles_do_not_stand_about_on_the_way() {
    let lucks = std::env::var("WAYS_LUCKS").ok().and_then(|text| text.parse().ok()).unwrap_or(2);
    let mut whole = Sum::default();
    for map in [&CITY, &RIVER, &AIRFIELD] {
        let mut sum = Sum::default();
        for luck in 0..lucks {
            LUCK.set(luck);
            tour(map, &mut sum);
        }
        println!("TOUR {:<16} {} legs, there {}/{}, stood {:.0} s, {} longer than 6 s", map.name, sum.legs, sum.there, sum.sent, sum.stood, sum.long);
        whole = Sum {
            legs: whole.legs + sum.legs, sent: whole.sent + sum.sent, there: whole.there + sum.there, stood: whole.stood + sum.stood,
            long: whole.long + sum.long, worst: whole.worst.max(sum.worst), took: whole.took + sum.took,
        };
    }
    println!("TOUR all: there {}/{}, stood {:.2} s for each vehicle and leg, {} longer than 6 s, worst {:.0}, on the way {:.1} s",
        whole.there, whole.sent, whole.stood / whole.sent as f32, whole.long, whole.worst, whole.took / whole.sent as f32);
    assert!(whole.stood < 9.5 * whole.sent as f32, "{} s for each", whole.stood / whole.sent as f32);
    assert!(whole.long * 100 < whole.sent * 9, "{} of {} stood longer than six seconds", whole.long, whole.sent);
    assert!(whole.there * 100 >= whole.sent * 80, "only {} of {} came near", whole.there, whole.sent);
}
