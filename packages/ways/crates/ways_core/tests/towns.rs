//! Random towns with armies that cross each other: how it looks. The first version failed all three.
mod common;
use common::FRAME;
use std::collections::BTreeMap;
use std::sync::OnceLock;
use ways_core::*;

const SIZE: f32 = 75.0;
const HOUSES: usize = 14;

#[derive(Default, Clone)]
struct Sums {
    sent: usize,
    there: usize,
    /// Of every town the longest time somebody under way stood about and did not say why.
    silent: Vec<f32>,
    /// Seconds vehicles drove, and of these the ones in which they slid to the side.
    drove: f32,
    slid: f32,
    /// The same faster than anybody can overlook; and seconds in which one moved and its tracks stood still.
    hard: f32,
    dead: f32,
    /// Seconds in which vehicles did nothing but turn their noses to and fro.
    shakes: f32,
}
struct Eye {
    at: V2,
    head: f32,
    anchor: V2,
    looks: f32,
    still: f32,
    ring: Vec<(V2, f32)>,
}

fn wrap(angle: f32) -> f32 {
    (angle + std::f32::consts::PI).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI
}

/// `restless`: for half a minute somebody gets another order in every second.
fn town(seed: u64, restless: bool, sums: &mut Sums) {
    let mut chance = Chance::new(seed * 31 + 7);
    let mut ways = Ways::square(SIZE);
    for _ in 0..HOUSES {
        let at = v2(chance.range(-SIZE * 0.46, SIZE * 0.46), chance.range(-SIZE * 0.46, SIZE * 0.46));
        ways.ground.add(Shape::Box { half: v2(chance.range(1.5, 6.0), chance.range(1.5, 6.0)) }, at, chance.range(0.0, 3.0));
    }
    let kinds = [Kind::person(), Kind::tank(3.5, 7.0), Kind::car(1.9, 4.5), Kind::person(), Kind::car(2.5, 8.0)];
    let mut spots: Vec<V2> = Vec::new();
    let mut groups: Vec<Vec<Id>> = Vec::new();
    for group in 0..4 {
        let mut who = Vec::new();
        for n in 0..9 {
            let kind = &kinds[(group + n) % kinds.len()];
            for _ in 0..200 {
                let at = v2(chance.range(-SIZE * 0.46, SIZE * 0.46), chance.range(-SIZE * 0.46, SIZE * 0.46));
                if spots.iter().all(|spot| spot.dist(at) > 7.0) && ways.ground.gap(at).0 > 4.5 {
                    spots.push(at);
                    who.push(ways.join(kind.clone(), 1, at, chance.range(-3.0, 3.0)));
                    break;
                }
            }
        }
        ways.send(&who, v2(chance.range(-SIZE * 0.4, SIZE * 0.4), chance.range(-SIZE * 0.4, SIZE * 0.4)));
        sums.sent += who.len();
        groups.push(who);
    }
    let mut eyes: BTreeMap<Id, Eye> = BTreeMap::new();
    let mut longest = 0.0f32;
    for frame in 0..(80.0 / FRAME) as usize {
        if restless && frame % 60 == 30 && frame < 1800 {
            ways.send(&groups[frame / 60 % 4], v2(chance.range(-SIZE * 0.4, SIZE * 0.4), chance.range(-SIZE * 0.4, SIZE * 0.4)));
        }
        ways.step(FRAME);
        for id in ways.everybody() {
            let (at, head) = (ways.at(id).unwrap(), ways.head(id).unwrap());
            let eye = eyes.entry(id).or_insert(Eye { at, head, anchor: at, looks: head, still: 0.0, ring: Vec::new() });
            let walks = ways.kind(id).unwrap().walks;
            let far = at - eye.at;
            if !walks && far.len() > 0.002 {
                let aside = far.dot(V2::from_angle(eye.head + wrap(head - eye.head) * 0.5).right()).abs();
                sums.drove += FRAME;
                if aside > 0.3 * FRAME {
                    sums.slid += FRAME;
                }
                if aside > 0.8 * FRAME {
                    sums.hard += FRAME;
                }
                if far.len() > 0.5 * FRAME && ways.motion(id).0.abs() < 0.1 {
                    sums.dead += FRAME;
                }
            }
            (eye.at, eye.head) = (at, head);
            let quiet = matches!(ways.state(id), Some(State::Going | State::Aside));
            if !quiet || !ways.under_way(id) || eye.anchor.dist(at) > if walks { 1.0 } else { 1.5 } || wrap(eye.looks - head).abs() > 0.5 {
                (eye.anchor, eye.looks, eye.still) = (at, head, 0.0);
            } else {
                eye.still += FRAME;
                longest = longest.max(eye.still);
            }
            if walks || frame % 6 != 0 {
                continue;
            }
            eye.ring.push((at, head));
            if eye.ring.len() < 80 {
                continue;
            }
            // The last eight seconds.
            let (mut spun, mut flips) = (0.0f32, 0);
            for two in eye.ring.windows(2) {
                let by = wrap(two[1].1 - two[0].1);
                if by.abs() > 0.05 {
                    flips += usize::from(spun * by < 0.0);
                    spun = by;
                }
            }
            if flips >= 12 && eye.ring.iter().all(|(one, _)| one.dist(at) < 2.0) {
                sums.shakes += 0.1;
            }
            eye.ring.remove(0);
        }
    }
    sums.silent.push(longest);
    sums.there += ways.everybody().filter(|id| !ways.under_way(*id)).count();
}

fn play(restless: bool) -> Sums {
    let mut sums = Sums::default();
    (1..=24).for_each(|seed| town(seed, restless, &mut sums));
    sums.silent.sort_by(f32::total_cmp);
    println!(
        "{}/{} there after 80 s | silent: middle {:.1} s, longest {:.1} s | vehicles drove {:.0} s, slid {:.1} s, of these fast {:.1} s, tracks stood {:.1} s, shook their heads {:.1} s",
        sums.there, sums.sent, sums.silent[12], sums.silent[23], sums.drove, sums.slid, sums.hard, sums.dead, sums.shakes
    );
    sums
}
fn calm() -> &'static Sums {
    static CALM: OnceLock<Sums> = OnceLock::new();
    CALM.get_or_init(|| play(false))
}

/// Nobody stands about for long without a word.
#[test]
fn nobody_is_silent_for_long() {
    let sums = calm();
    assert!(sums.silent[23] < 15.0, "{:?}", sums.silent);
}
/// Vehicles go where they look and as their tracks turn: they do not glide.
#[test]
fn vehicles_do_not_glide() {
    let sums = calm();
    assert!(sums.hard < 4.0 && sums.dead < 10.0, "{} s to the side, {} s with tracks that stood", sums.hard, sums.dead);
}
/// Nor do they stand and turn their noses to and fro, whatever they are told.
#[test]
fn vehicles_do_not_shake() {
    let sums = play(true);
    assert!(sums.shakes < 10.0, "{} s", sums.shakes);
}
