//! Many vehicles between houses, all across each other, some of them parked: nobody may be left over. With bodies that have
//! corners such knots do not undo themselves: somebody has to drive out of the way for the others, one after the other.
mod common;
use common::{overlap, corners, FRAME};
use ways_core::*;

struct End {
    sent: usize,
    left: Vec<String>,
    longest: f32,
    deepest: f32,
}

fn town(seed: u64, seconds: f32) -> End {
    let size = 70.0;
    let mut chance = Chance::new(seed * 77 + 5);
    let mut ways = Ways::square(size);
    for _ in 0..9 {
        let at = v2(chance.range(-size * 0.4, size * 0.4), chance.range(-size * 0.4, size * 0.4));
        ways.ground.add(Shape::Box { half: v2(chance.range(2.0, 6.0), chance.range(2.0, 6.0)) }, at, chance.range(0.0, 3.0));
    }
    let kinds = [Kind::tank(4.0, 10.0), Kind::tank(3.5, 7.0), Kind::car(2.5, 8.0), Kind::tank(2.0, 3.0), Kind::car(1.9, 4.5)];
    let mut spots: Vec<V2> = Vec::new();
    let mut everybody = Vec::new();
    for group in 0..4 {
        let mut who = Vec::new();
        for n in 0..6 {
            let kind = &kinds[(group + n) % kinds.len()];
            for _ in 0..300 {
                let at = v2(chance.range(-size * 0.44, size * 0.44), chance.range(-size * 0.44, size * 0.44));
                if spots.iter().all(|spot| spot.dist(at) > 10.8) && ways.ground.gap(at).0 > 5.0 {
                    spots.push(at);
                    who.push(ways.join(kind.clone(), 1, at, chance.range(-3.0, 3.0)));
                    break;
                }
            }
        }
        let goal = (0..500).map(|_| v2(chance.range(-size * 0.36, size * 0.36), chance.range(-size * 0.36, size * 0.36)));
        let goal = goal.into_iter().find(|goal| ways.ground.gap(*goal).0 > 6.0);
        if let Some(goal) = goal {
            ways.send(&who, goal);
            everybody.extend(who);
        }
    }
    let mut end = End { sent: everybody.len(), left: Vec::new(), longest: 0.0, deepest: 0.0 };
    for frame in 0..(seconds / FRAME) as usize {
        ways.step(FRAME);
        if everybody.iter().all(|id| !ways.under_way(*id)) {
            end.longest = frame as f32 * FRAME;
            break;
        }
        if frame % 20 == 0 {
            for (n, one) in everybody.iter().enumerate() {
                for other in &everybody[..n] {
                    if ways.at(*one).unwrap().dist(ways.at(*other).unwrap()) < 11.0 {
                        end.deepest = end.deepest.max(overlap(&corners(&ways, *one), &corners(&ways, *other)));
                    }
                }
            }
        }
    }
    end.left = everybody.iter().filter(|id| ways.under_way(**id)).map(|id| ways.explain(*id)).collect();
    end
}

#[test]
fn every_knot_comes_undone() {
    let (mut sent, mut left, mut longest, mut deepest) = (0, Vec::new(), 0.0f32, 0.0f32);
    for seed in 1..=60 {
        // The fullest towns take time: of 3,600 vehicles in 180 other towns the last one was there after 274 s.
        let end = town(seed, 300.0);
        sent += end.sent;
        longest = longest.max(end.longest);
        deepest = deepest.max(end.deepest);
        left.extend(end.left.into_iter().map(|one| format!("town {seed}: {one}")));
    }
    println!("{}/{sent} there, the last one after {longest:.0} s, {deepest:.2} m in each other at most", sent - left.len());
    assert!(left.is_empty(), "{left:#?}");
    assert!(deepest < 0.12, "{deepest} m in each other");
}
